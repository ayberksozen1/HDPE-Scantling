"""HDPE Studies launcher: study selection, preview, progress, archive check and process-tree cancellation."""
from __future__ import annotations

import argparse
from collections import deque
from dataclasses import dataclass
import json
import os
from pathlib import Path
import queue
import sys
import threading
import time
import traceback

ROOT = Path(__file__).resolve().parent
STUDIES = {
    'all': ('Run all', 'All three studies',
            'Run validation, mesh convergence and the fine-mesh parametric study together. '
            'Matching inputs share a single solve.',
            'RESULTS.zip'),
    'all-simple': ('Run all, simply supported', 'All studies  /  simply supported edges',
                   'Repeat validation, mesh convergence and the parametric study with every outer edge '
                   'hinged on its mid-thickness line. Run the clamped study first in this folder: the '
                   'archive then pairs each panel with its clamped result.',
                   'RESULTS_SIMPLE.zip'),
    'matrix': ('Parametric study', 'Parametric study  /  M4',
               'Run both material models on the fine mesh only. The fixed matrix includes '
               'inshore and offshore workboats, bottom and side panels, and four speeds.',
               'MATRIX_RESULTS.zip'),
    'mesh': ('Mesh convergence', 'Mesh convergence',
             'Compare M2, M3 and M4 on selected panels. Check sensitivity to the number '
             'of layers and the load time step separately.',
             'MESH_RESULTS.zip'),
    'sensitivity': ('Sensitivity', 'Temperature and edge support',
                    'Re-solve the representative panels at 23, 40 and 60 °C with clamped and simply '
                    'supported edges, both material models, on the fine mesh. The main matrix is unchanged.',
                    'SENSITIVITY_RESULTS.zip'),
    'validation': ('Validation', 'Validation and verification',
                   'Run the numerical reference checks and the material comparison. '
                   'These checks do not establish experimental validation of a full PE100 panel.',
                   'VALIDATION_RESULTS.zip'),
}


def preview_plan(mode):
    # Load the numerical stack only when a preview is needed. Never run FEM here.
    if mode == 'sensitivity':
        import sensitivity
        return sensitivity.preview()
    from study import preview
    base, _, support = mode.partition('-')
    return preview(base, support or 'clamped')


PHASES = {'preview': 'Reading study plan', 'ready': 'Ready to start', 'validation': 'Checking references',
          'planning': 'Preparing study', 'checking': 'Checking saved solves',
          'verifying': 'Verifying solver', 'solving': 'Solving panels',
          'packaging': 'Building results ZIP', 'complete': 'Study complete',
          'stopping': 'Stopping workers', 'stopped': 'Study stopped', 'failed': 'Study incomplete'}
PREFIX = '@HDPE '


@dataclass
class Progress:
    phase: str = 'planning'
    total: int = 0
    rows: int = 0
    cached: int = 0
    done: int = 0
    failed: int = 0
    active: int = 0
    workers: int | None = None
    checked: int = 0
    checks_done: int = 0
    checks_total: int = 0
    message: str = ''
    last: str = ''
    running: tuple = ()
    archive: str = ''
    finished: bool = False
    success: bool = False
    stopping: bool = False

    def update(self, event):
        """Only apply structured messages. Terminal state also requires process exit."""
        if self.finished or not isinstance(event, dict):
            return
        if not self.stopping and event.get('phase') in PHASES:
            self.phase = event['phase']
        for field in ('total', 'rows', 'cached', 'done', 'failed', 'active', 'workers', 'checked', 'checks_done', 'checks_total'):
            value = event.get(field)
            if type(value) is int and value >= 0:
                setattr(self, field, value)
        jobs = event.get('running')
        if not self.active:
            self.running = ()
        elif isinstance(jobs,list) and all(isinstance(item,str) for item in jobs):
            self.running = tuple(jobs)
        for field in ('message', 'archive', 'last'):
            if isinstance(event.get(field), str):
                setattr(self, field, event[field])

    @property
    def percent(self):
        if self.success:
            return 100.
        if not self.total and self.checks_total:
            # Standalone verification counts the report and archive as two more steps.
            completed = min(self.checks_done, self.checks_total) + int(self.phase in ('packaging','complete'))
            return 100*completed/(self.checks_total+2)
        # Leave room for final file checks and publication, even on a fully cached rerun.
        return min(99.99, (10000*self.done//self.total)/100) if self.total else 0.

    @property
    def label(self):
        if self.phase == 'complete' and not self.finished:
            return 'Finishing archive'
        return PHASES[self.phase]

    def finish(self, code, archive_path):
        self.finished = True
        self.active = 0
        self.running = ()
        if self.stopping:
            self.phase = 'stopped'
            self.message = ('Validation stopped. Press Start to repeat the checks.' if archive_path.name=='VALIDATION_RESULTS.zip'
                            else 'Run stopped. Resume checks saved solves and repeats unfinished work.')
            return 130
        if (code == 0 and self.phase == 'complete' and (self.total > 0 or archive_path.name == 'VALIDATION_RESULTS.zip')
                and self.done == self.total and not self.failed
                and self.archive == archive_path.name and archive_path.is_file()):
            self.phase = 'complete'
            self.success = True
            self.message = f'Saved {self.archive} in the application folder. Review the evidence in the ZIP.'
            return 0
        if self.phase != 'failed' or not self.message:
            self.message = 'The run ended without a confirmed complete ZIP. Review the log before restarting.'
        self.phase = 'failed'
        return 4


def elapsed(seconds):
    m, s = divmod(max(0, int(seconds)), 60)
    h, m = divmod(m, 60)
    return f'{h:02d}:{m:02d}:{s:02d}'


def estimate_remaining(state, seconds):
    """Rough solve time, excluding verification, cached hits, retries and ZIP creation."""
    completed=state.done-state.cached
    pending=state.total-state.done
    if state.phase!='solving' or state.failed or pending<=0 or seconds<10 or completed<max(8,state.active):
        return ''
    return elapsed(max(1,round(seconds*pending/completed)))


def read_output(pipe, inbox):
    """The reader thread never touches the Tk interpreter."""
    try:
        with pipe:
            for raw in pipe:
                line = raw.rstrip('\r\n')
                if line.startswith(PREFIX):
                    try:
                        event = json.loads(line[len(PREFIX):])
                        if isinstance(event, dict):
                            inbox.put(('update', event))
                            continue
                    except ValueError:
                        pass
                if line:
                    inbox.put(('log', line))
    except (OSError, ValueError) as exc:
        inbox.put(('log', str(exc)))
    finally:
        inbox.put(('eof', None))


def command(args):
    base, _, support = args.mode.partition('-')
    opts = [sys.executable, '-u', str(ROOT/'run.py'), base, '--monitored',
            '--workers', str(args.workers)]
    if support:
        opts += ['--support', support]
    if args.no_pin:
        opts.append('--no-pin')
    return opts


VERSION = '1.0'
RULE_EDITIONS = 'LR-RU-005 July 2026  ·  TL July 2019  ·  PE100 0–80 °C'

# Calm desktop palette: neutral chrome, one steel-blue accent, status colours only where needed.
BG, PANEL, BORDER = '#f0f0f0', '#ffffff', '#c6c6c6'
INK, MUTED, ACCENT = '#1e1e1e', '#5c5c5c', '#2b5797'
OK, WARN, ERR = '#2e7d32', '#9a5b00', '#b21220'

# Phase steps shown under the progress bar. Validation-only runs skip the cache and solve steps.
STEPS = (('verify', 'Verify solver'), ('cache', 'Check saved solves'), ('solve', 'Solve panels'),
         ('package', 'Build ZIP'), ('done', 'Done'))
STEP_OF = {'validation': 'verify', 'verifying': 'verify', 'planning': 'cache', 'checking': 'cache',
           'solving': 'solve', 'packaging': 'package', 'complete': 'done'}


def machine_info():
    """Detected cores and free memory, with the worker cap the scheduler would apply."""
    import execution
    import cpu_map
    physical = cpu_map.capacity()
    logical = getattr(os, 'process_cpu_count', os.cpu_count)() or 1
    free = execution.memory_gib()
    lim = execution.limits(46, 10**6, physical, logical, free)
    cap = lim['worker_cap']
    # The scheduler also admits jobs by their memory allowance. A fine M4 solve
    # needs more than the generic per-worker estimate, so apply the same rule
    # run_jobs uses: net allowance (weight - 0.22 GiB) within working - 0.22 * workers.
    net = execution.memory_weight((0, 0, 0, 4, 'NL', 10)) - .22
    budget = max(0., lim['working_GiB'] - .22*cap)
    m4 = max(1, min(cap, int(budget // net)))
    return dict(physical=physical, logical=logical, free=free, cap=cap, m4=m4)


def archive_summary(path):
    """Read the acceptance fields from a finished archive without extracting it.

    Returns a list of (label, value, state) rows, where state is True (pass),
    False (fail) or None (information or review). Returns None when no archive
    or no readable record exists.
    """
    import zipfile
    path = Path(path)
    if not path.is_file():
        return None
    try:
        with zipfile.ZipFile(path) as z:
            names = set(z.namelist())
            if 'run.json' in names:
                data = json.loads(z.read('run.json'))
            elif 'verification.json' in names:
                ver = json.loads(z.read('verification.json'))
                data = dict(complete=bool(ver.get('passed')),
                            verification_status='PASS' if ver.get('passed') else 'FAIL', errors=[])
            else:
                return None
    except (OSError, ValueError, KeyError, zipfile.BadZipFile):
        return [('Archive', 'Unreadable. Run the study again.', False)]
    stamp = time.strftime('%Y-%m-%d %H:%M', time.localtime(path.stat().st_mtime))
    rows = [('Archive saved', stamp, None),
            ('complete', str(data.get('complete')).lower(), data.get('complete') is True)]
    status = data.get('verification_status')
    if status is not None:
        rows.append(('verification_status', status,
                     True if status == 'PASS' else None if status == 'SKIPPED_BY_DESIGN' else False))
    errors = data.get('errors')
    if isinstance(errors, list):
        rows.append(('errors', str(len(errors)), not errors))
    if data.get('lr_edition') is not None:  # a validation archive has no pressure source
        rows.append(('lr_edition', str(data.get('lr_edition')), data.get('lr_edition') == '2026-07'))
    series = data.get('unique_series')
    if isinstance(series, dict):
        review = sum(int(v.get('review', 0)) + int(v.get('incomplete', 0))
                     for v in series.values() if isinstance(v, dict))
        rows.append(('Series marked CHECK or INCOMPLETE', str(review), True if review == 0 else None))
    return rows


class BatchWindow:
    def __init__(self, root, args, folder=ROOT, factory=None, previewer=preview_plan, machine=machine_info):
        import tkinter as tk
        from tkinter import ttk
        if factory is None:
            from batch_process import BatchProcess as factory
        self.tk = tk
        self.ttk = ttk
        self.root = root
        self.factory = factory
        self.folder = Path(folder)
        self.args = args
        self.previewer = previewer
        self.previews = queue.SimpleQueue()
        self.preview_token = 0
        self.preview_pending = None
        self.preview_busy = False
        self.launcher = 'HDPE Studies'
        self.plan = None
        self.proc = None
        self.log_dialog = self.log_box = None
        self.job_dialog = self.job_list = self.job_count = None
        self.last_list = None
        self.closing = False
        self.returncode = 0
        self.log = deque(maxlen=400)
        self.state = Progress()
        self.started = time.monotonic()
        self.solve_started = None
        self.machine = None
        self.machines = queue.SimpleQueue()
        root.title(f'HDPE Studies {VERSION}')
        root.protocol('WM_DELETE_WINDOW', self.close)
        root.configure(bg=BG)
        root.withdraw()
        screen_w, screen_h = root.winfo_screenwidth(), root.winfo_screenheight()
        # Pixel font sizes follow the display DPI but never exceed a small laptop screen.
        self.scale = min(max(1., root.winfo_fpixels('1i')/96.), (screen_w-24)/800, (screen_h-80)/690)
        self.font = 'Segoe UI' if sys.platform == 'win32' else 'DejaVu Sans'
        self._style()
        self._layout()
        self.select(args.mode)
        self._probe_machine(machine)
        root.update_idletasks()
        w, h = root.winfo_reqwidth(), root.winfo_reqheight()
        # Position only. The window keeps its natural size as wrapped text grows.
        root.geometry(f'+{max(0,(screen_w-w)//2)}+{max(0,(screen_h-h)//2-40)}')
        root.resizable(False, False)
        root.deiconify()

    # ----------------------------------------------------------------- styling
    def px(self, n):
        return max(1, round(n*self.scale))

    def face(self, n, bold=False):
        return (self.font, -self.px(n), 'bold' if bold else 'normal')

    def _style(self):
        ttk = self.ttk
        style = self.style = ttk.Style(self.root)
        try:
            names = tuple(style.theme_names())
        except TypeError:
            names = ()
        # Native look on Windows; 'clam' elsewhere gives consistent flat controls.
        for theme in ('vista', 'clam'):
            if theme in names:
                style.theme_use(theme)
                break
        base = self.face(12)
        style.configure('.', font=base, background=BG, foreground=INK)
        style.configure('TLabelframe', background=BG, bordercolor=BORDER)
        style.configure('TLabelframe.Label', font=self.face(12, True), foreground=INK, background=BG)
        style.configure('TButton', font=base, padding=(self.px(10), self.px(3)))
        style.configure('Accent.TButton', font=self.face(12, True))
        style.configure('TRadiobutton', font=base, background=BG)
        style.map('TRadiobutton', background=[('disabled', BG), ('active', BG)])
        style.configure('TCombobox', font=base)
        style.configure('Treeview', font=base, rowheight=self.px(20))
        style.configure('Treeview.Heading', font=self.face(12, True))

    def _label(self, parent, text='', size=12, bold=False, fg=INK, bg=BG, wrap=0, anchor='w'):
        return self.tk.Label(parent, text=text, font=self.face(size, bold), fg=fg, bg=bg, anchor=anchor,
                             justify='left', bd=0, padx=0, pady=0, wraplength=self.px(wrap) if wrap else 0)

    # ------------------------------------------------------------------ layout
    def _layout(self):
        tk, ttk, p = self.tk, self.ttk, self.px
        root = self.root
        root.columnconfigure(0, weight=1)

        # Header strip: product name, scope and rule editions.
        head = tk.Frame(root, bg=PANEL, highlightthickness=0, bd=0)
        head.grid(row=0, column=0, sticky='ew')
        head.columnconfigure(0, weight=1)
        self._label(head, 'HDPE Studies', 15, True, bg=PANEL).grid(row=0, column=0, sticky='w', padx=p(14), pady=(p(9), 0))
        self._label(head, 'Parametric panel FEM for sheet-built HDPE monohulls, 6–24 m', 12, fg=MUTED,
                    bg=PANEL).grid(row=1, column=0, sticky='w', padx=p(14), pady=(0, p(9)))
        self._label(head, f'Version {VERSION}', 12, fg=MUTED, bg=PANEL, anchor='e').grid(
            row=0, column=1, sticky='e', padx=p(14), pady=(p(9), 0))
        self._label(head, RULE_EDITIONS, 12, fg=MUTED, bg=PANEL, anchor='e').grid(
            row=1, column=1, sticky='e', padx=p(14), pady=(0, p(9)))
        tk.Frame(root, bg=BORDER, height=1).grid(row=1, column=0, sticky='ew')

        body = tk.Frame(root, bg=BG)
        body.grid(row=2, column=0, sticky='nsew', padx=p(12), pady=(p(10), 0))
        body.columnconfigure(0, minsize=p(250))
        body.columnconfigure(1, weight=1, minsize=p(490))

        # Study selection as plain radio buttons. self.tabs keeps the original name.
        pick = ttk.LabelFrame(body, text=' Study ', padding=(p(10), p(6)))
        pick.grid(row=0, column=0, sticky='nsew', padx=(0, p(10)))
        self.mode_var = tk.StringVar(value=self.args.mode)
        self.tabs = {}
        for mode, (caption, *_rest) in STUDIES.items():
            rb = ttk.Radiobutton(pick, text=caption, value=mode, variable=self.mode_var,
                                 command=lambda k=mode: self.select(k))
            rb.pack(anchor='w', pady=p(3))
            self.tabs[mode] = rb

        about = ttk.LabelFrame(body, text=' Description ', padding=(p(10), p(6)))
        about.grid(row=0, column=1, sticky='nsew')
        about.columnconfigure(0, weight=1)
        self.heading = self._label(about, '', 13, True)
        self.heading.grid(row=0, column=0, sticky='w')
        self.archive_label = self._label(about, '', 12, fg=MUTED, anchor='e')
        self.archive_label.grid(row=0, column=1, sticky='e')
        self.description = self._label(about, '', 12, fg=INK, wrap=460)
        self.description.grid(row=1, column=0, columnspan=2, sticky='nw', pady=(p(4), 0))

        # Progress group: stage, percent, bar and the phase steps.
        prog = ttk.LabelFrame(body, text=' Progress ', padding=(p(10), p(6)))
        prog.grid(row=1, column=0, columnspan=2, sticky='ew', pady=(p(8), 0))
        prog.columnconfigure(0, weight=1)
        self.stage = self._label(prog, '', 13, True)
        self.stage.grid(row=0, column=0, sticky='w')
        self.percent = self._label(prog, '', 13, True, anchor='e')
        self.percent.grid(row=0, column=1, sticky='e')
        self.bar = tk.Canvas(prog, bg='#e4e4e4', height=p(14), highlightthickness=1,
                             highlightbackground=BORDER, bd=0)
        self.bar.grid(row=1, column=0, columnspan=2, sticky='ew', pady=(p(5), p(4)))
        self.fill = self.bar.create_rectangle(0, 0, 0, p(14), fill=ACCENT, outline='')
        self.amount = self._label(prog, '', 12, fg=MUTED)
        self.amount.grid(row=2, column=0, columnspan=2, sticky='w')
        steps = tk.Frame(prog, bg=BG)
        steps.grid(row=3, column=0, columnspan=2, sticky='w', pady=(p(4), 0))
        self.step_labels = {}
        for index, (key, text) in enumerate(STEPS):
            if index:
                self._label(steps, '  ›  ', 12, fg='#9a9a9a').pack(side='left')
            self.step_labels[key] = self._label(steps, text, 12, fg='#9a9a9a')
            self.step_labels[key].pack(side='left')

        # Plan or run figures as a two-column property grid.
        figures = ttk.LabelFrame(body, text=' Plan ', padding=(p(10), p(6)))
        self.figures = figures
        figures.grid(row=2, column=0, sticky='nsew', pady=(p(8), 0), padx=(0, p(10)))
        self.metric_titles, self.metrics = [], []
        for i in range(4):
            t = self._label(figures, '', 12, fg=MUTED)
            v = self._label(figures, '', 12, True, anchor='e')
            t.grid(row=i, column=0, sticky='w', pady=p(1))
            v.grid(row=i, column=1, sticky='e', padx=(p(18), 0), pady=p(1))
            self.metric_titles.append(t)
            self.metrics.append(v)

        # Computer group: worker limit and detected resources.
        comp = ttk.LabelFrame(body, text=' Computer ', padding=(p(10), p(6)))
        comp.grid(row=2, column=1, sticky='nsew', pady=(p(8), 0))
        comp.columnconfigure(1, weight=1)
        self._label(comp, 'Parallel workers', 12).grid(row=0, column=0, sticky='w')
        start = 'Auto' if self.args.workers == 'auto' else str(self.args.workers)
        self.worker_var = tk.StringVar(value=start)
        self.worker_box = ttk.Combobox(comp, textvariable=self.worker_var, width=6, state='readonly',
                                       values=['Auto', *map(str, range(1, 47))])
        self.worker_box.grid(row=0, column=1, sticky='w', padx=(p(10), 0))
        self.worker_box.bind('<<ComboboxSelected>>', self.set_workers)
        self.machine_label = self._label(comp, 'Detecting processor and memory…', 12, fg=MUTED, wrap=450)
        self.machine_label.grid(row=1, column=0, columnspan=2, sticky='w', pady=(p(6), 0))
        self.explain = self._label(comp, '', 12, fg=MUTED, wrap=450)
        self.explain.grid(row=2, column=0, columnspan=2, sticky='w', pady=(p(4), 0))

        # Messages: current detail and the last solve.
        notes = ttk.LabelFrame(body, text=' Messages ', padding=(p(10), p(6)))
        notes.grid(row=3, column=0, columnspan=2, sticky='ew', pady=(p(8), 0))
        notes.columnconfigure(0, weight=1)
        self.detail = self._label(notes, '', 12, wrap=740)
        self.detail.grid(row=0, column=0, sticky='w')
        self.recent = self._label(notes, '', 12, fg=MUTED, wrap=740)
        self.recent.grid(row=1, column=0, sticky='w', pady=(p(3), 0))

        # Archive acceptance check, read from run.json inside the ZIP.
        check = ttk.LabelFrame(body, text=' Result archive check ', padding=(p(10), p(6)))
        check.grid(row=4, column=0, columnspan=2, sticky='ew', pady=(p(8), 0))
        self.check_frame = check
        self.check_rows = []
        for i in range(7):
            name = self._label(check, '', 12, fg=MUTED)
            value = self._label(check, '', 12)
            mark = self._label(check, '', 12, True)
            name.grid(row=i // 2, column=(i % 2)*3, sticky='w', pady=p(1))
            value.grid(row=i // 2, column=(i % 2)*3+1, sticky='w', padx=(p(10), p(4)), pady=p(1))
            mark.grid(row=i // 2, column=(i % 2)*3+2, sticky='w', padx=(0, p(34)), pady=p(1))
            self.check_rows.append((name, value, mark))

        # Command row. Start/Stop pairs share a slot and swap with grid_remove.
        bar = tk.Frame(root, bg=BG)
        bar.grid(row=3, column=0, sticky='ew', padx=p(12), pady=(p(12), p(10)))
        bar.columnconfigure(3, weight=1)
        self.log_btn = ttk.Button(bar, text='View log…', command=self.open_log)
        self.jobs_btn = ttk.Button(bar, text='Active solves…', command=self.open_jobs)
        self.folder_btn = ttk.Button(bar, text='Open folder', command=self.open_folder)
        self.log_btn.grid(row=0, column=0, padx=(0, p(6)))
        self.jobs_btn.grid(row=0, column=1, padx=(0, p(6)))
        self.folder_btn.grid(row=0, column=2)
        self.close_btn = ttk.Button(bar, text='Close', command=self.close)
        self.stop_btn = ttk.Button(bar, text='Stop', command=self.stop)
        self.start_btn = ttk.Button(bar, text='Start', command=self.start, style='Accent.TButton', default='active')
        self.exit_btn = ttk.Button(bar, text='Stop and close', command=self.close)
        self.exit_btn.bind('<Double-Button-1>', lambda e: 'break')
        for b in (self.close_btn, self.stop_btn):
            b.grid(row=0, column=4, sticky='e', padx=(0, p(6)))
        for b in (self.start_btn, self.exit_btn):
            b.grid(row=0, column=5, sticky='e')
        root.bind('<Return>', lambda e: self.start() if self.proc is None else None)

        # Status bar with the research notice.
        tk.Frame(root, bg=BORDER, height=1).grid(row=4, column=0, sticky='ew')
        status = tk.Frame(root, bg='#e9e9e9')
        status.grid(row=5, column=0, sticky='ew')
        for text, bold in (('Research use only.', True), (' Results may contain errors. ', False),
                           ('Do not use for production or construction.', True)):
            tk.Label(status, text=text, font=self.face(11, bold), fg=ERR, bg='#e9e9e9', bd=0,
                     padx=0, pady=p(4)).pack(side='left', padx=(p(12) if bold and text.startswith('Research') else 0, 0))
        tk.Label(status, text='2026', font=self.face(11), fg=MUTED, bg='#e9e9e9', bd=0).pack(side='right', padx=p(12))

    # ------------------------------------------------------------- resources
    def _probe_machine(self, machine):
        if machine is None:
            return
        def read():
            try:
                self.machines.put(machine())
            except Exception:
                self.machines.put(None)
        threading.Thread(target=read, daemon=True).start()
        self.root.after(150, self._check_machine)

    def _check_machine(self):
        if self.closing:
            return
        try:
            info = self.machines.get_nowait()
        except queue.Empty:
            self.root.after(150, self._check_machine)
            return
        self.machine = info
        self.show_machine()

    def show_machine(self):
        info = self.machine
        if not info:
            self.machine_label.configure(text='Processor and memory could not be detected. The scheduler checks them at start.')
            return
        cores = f"{info['physical']} physical cores" if info.get('physical') else f"{info['logical']} logical processors"
        free = f"{info['free']:.0f} GB free memory" if info.get('free') is not None else 'free memory unknown'
        self.machine_label.configure(text=f"This computer: {cores}, {free}. "
                                          f"Expected now: up to {info.get('m4', info['cap'])} fine-mesh (M4) solves at a time.")

    def set_workers(self, _event=None):
        value = self.worker_var.get()
        self.args.workers = 'auto' if value == 'Auto' else int(value)
        if self.state.phase in ('preview', 'ready'):
            self.show()

    def worker_limit(self):
        return 46 if self.args.workers == 'auto' else self.args.workers

    # --------------------------------------------------------------- controls
    def controls(self, running):
        for mode, tab in self.tabs.items():
            tab.configure(state='disabled' if running else 'normal')
        self.worker_box.configure(state='disabled' if running else 'readonly')
        self.start_btn.configure(state='disabled' if running or self.plan is None else 'normal')
        self.close_btn.configure(state='disabled' if running else 'normal')
        self.jobs_btn.configure(state='normal' if running and self.args.mode != 'validation' else 'disabled')
        self.stop_btn.configure(state='normal' if running else 'disabled', text='Stop')
        self.exit_btn.configure(state='normal' if running else 'disabled', text='Stop and close')
        shown, hidden = ((self.stop_btn, self.exit_btn), (self.close_btn, self.start_btn)) if running else \
                        ((self.close_btn, self.start_btn), (self.stop_btn, self.exit_btn))
        for b in hidden:
            b.grid_remove()
        for b in shown:
            b.grid()

    def select(self, mode):
        if self.closing or self.proc is not None:
            return
        self.args.mode = mode
        self.mode_var.set(mode)
        _, self.title, self.desc, self.target = STUDIES[mode]
        self.heading.configure(text=self.title)
        self.description.configure(text=self.desc)
        self.archive_label.configure(text='Output  ' + self.target)
        self.plan = None
        self.state = Progress(phase='preview')
        self.start_btn.configure(text='Start', command=self.start)
        self.controls(False)
        self.preview_token += 1
        self.preview_pending = (self.preview_token, mode)
        self.show()
        self.show_archive()
        self.next_preview()

    def next_preview(self):
        # Serialize read-only previews. Rapid study changes only queue the newest choice.
        if self.preview_busy or not self.preview_pending or self.closing:
            return
        token, mode = self.preview_pending
        self.preview_pending = None
        self.preview_busy = True
        def read():
            try:
                data = self.previewer(mode)
                self.previews.put((token, data, None))
            except Exception:
                self.previews.put((token, None, traceback.format_exc()))
        threading.Thread(target=read, daemon=True).start()
        self.root.after(70, self.check_preview)

    def check_preview(self):
        if self.closing:
            return
        try:
            token, data, error = self.previews.get_nowait()
        except queue.Empty:
            self.root.after(70, self.check_preview)
            return
        self.preview_busy = False
        if token == self.preview_token:
            if error:
                self.note(error)
                self.state = Progress(phase='failed', finished=True,
                                      message='Could not prepare this study. Review the log and retry the preview.')
                self.start_btn.configure(state='normal', text='Retry preview', command=lambda: self.select(self.args.mode))
            else:
                self.plan = data
                self.state = Progress(phase='ready')
                self.start_btn.configure(state='normal')
                if self.args.mode == 'validation':
                    self.note(self.title+' / '+data['note'])
                else:
                    self.note(f"{self.title}  /  {data['total']:,} unique FEM jobs. "+data['pressures']+' '+data['note'])
            self.show()
        self.next_preview()

    def note(self, text):
        self.log.append(text)
        if self.log_box is not None:
            self.log_box.configure(state='normal')
            self.log_box.insert('end', text+'\n')
            if int(self.log_box.index('end-1c').split('.')[0]) > 401:
                self.log_box.delete('1.0', '2.0')
            self.log_box.see('end')
            self.log_box.configure(state='disabled')

    # ---------------------------------------------------------------- dialogs
    def open_jobs(self):
        if self.job_dialog is not None:
            self.job_dialog.deiconify()
            self.job_dialog.lift()
            return
        tk, ttk, p = self.tk, self.ttk, self.px
        win = self.job_dialog = tk.Toplevel(self.root)
        win.title('Active solves  |  '+self.launcher)
        win.configure(bg=BG)
        win.transient(self.root)
        def dismiss():
            self.job_list = self.job_dialog = self.job_count = None
            win.destroy()
        win.protocol('WM_DELETE_WINDOW', dismiss)
        self.job_count = self._label(win, '', 12, True)
        self.job_count.pack(anchor='w', padx=p(12), pady=(p(10), p(6)))
        frame = tk.Frame(win, bg=BG)
        frame.pack(fill='both', expand=True, padx=p(12))
        columns = ('n', 'model', 'mesh', 'panel', 'thickness', 'pressure', 'steps')
        heads = ('#', 'Model', 'Mesh', 'Panel', 'Thickness', 'Pressure', 'Load steps')
        widths = (34, 60, 54, 130, 96, 90, 86)
        tree = self.job_list = ttk.Treeview(frame, columns=columns, show='headings', height=12)
        for key, text, width in zip(columns, heads, widths):
            tree.heading(key, text=text, anchor='w')
            tree.column(key, width=p(width), anchor='w', stretch=key == 'panel')
        scroll = ttk.Scrollbar(frame, orient='vertical', command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right', fill='y')
        tree.pack(side='left', fill='both', expand=True)
        self._label(win, 'NL = nonlinear elastic,  QLV = quasi-linear viscoelastic. '
                         'Closing this list leaves the study running.', 11, fg=MUTED).pack(
            anchor='w', padx=p(12), pady=(p(6), p(10)))
        self.last_list = None
        self.refresh_jobs()

    def refresh_jobs(self):
        s = self.state
        if self.job_dialog is None or self.last_list == (s.running, s.phase):
            return
        self.last_list = (s.running, s.phase)
        self.job_count.configure(text=f'{len(s.running)} active solves   ·   {s.label}')
        tree = self.job_list
        tree.delete(*tree.get_children())
        for index, desc in enumerate(s.running):
            # Labels look like "QLV · M4 · 600 × 400 mm · t 10 mm · 27.5 kPa · 10 steps".
            parts = [x.strip() for x in desc.replace(' / ', ' · ').split(' · ')]
            parts = (parts + ['']*6)[:6]
            tree.insert('', 'end', values=(f'{index+1}', *parts))

    def open_log(self):
        if self.log_dialog is not None:
            self.log_dialog.deiconify()
            self.log_dialog.lift()
            return
        from tkinter.scrolledtext import ScrolledText
        tk, ttk, p = self.tk, self.ttk, self.px
        win = self.log_dialog = tk.Toplevel(self.root)
        win.title('Run log  |  '+self.launcher)
        win.configure(bg=BG)
        win.transient(self.root)
        def dismiss():
            self.log_box = self.log_dialog = None
            win.destroy()
        win.protocol('WM_DELETE_WINDOW', dismiss)
        mono = 'Consolas' if sys.platform == 'win32' else 'DejaVu Sans Mono'
        text = self.log_box = ScrolledText(win, wrap='word', font=(mono, -p(12)), width=92, height=22,
                                          bd=1, relief='solid', padx=p(8), pady=p(6), bg=PANEL, fg=INK)
        text.pack(fill='both', expand=True, padx=p(10), pady=(p(10), p(6)))
        text.insert('end', '\n'.join(self.log)+'\n')
        text.see('end')
        text.configure(state='disabled')
        row = tk.Frame(win, bg=BG)
        row.pack(fill='x', padx=p(10), pady=(0, p(10)))
        ttk.Button(row, text='Copy all', command=self.copy_log).pack(side='left')
        ttk.Button(row, text='Save as…', command=self.save_log).pack(side='left', padx=(p(6), 0))
        ttk.Button(row, text='Close', command=dismiss).pack(side='right')

    def copy_log(self):
        self.root.clipboard_clear()
        self.root.clipboard_append('\n'.join(self.log))

    def save_log(self):
        from tkinter import filedialog
        name = filedialog.asksaveasfilename(parent=self.log_dialog or self.root, defaultextension='.txt',
                                            initialdir=str(self.folder), initialfile='HDPE_run_log.txt',
                                            filetypes=[('Text file', '*.txt')])
        if name:
            try:
                Path(name).write_text('\n'.join(self.log)+'\n', encoding='utf-8')
            except OSError as exc:
                self.note(str(exc))

    # -------------------------------------------------------------- rendering
    def bar_width(self):
        try:
            width = int(self.bar.winfo_width())
        except (TypeError, ValueError):
            width = 0
        return width if width > 2 else self.px(740)

    def paint_bar(self, percent, colour=ACCENT):
        self.bar.itemconfigure(self.fill, fill=colour)
        self.bar.coords(self.fill, 0, 0, self.bar_width()*percent/100, self.px(14))

    def paint_steps(self):
        s = self.state
        current = STEP_OF.get(s.phase)
        if s.success:
            current = 'done'
        order = [key for key, _ in STEPS]
        reached = order.index(current) if current in order else -1
        for index, key in enumerate(order):
            label = self.step_labels[key]
            if current is None:
                label.configure(fg='#9a9a9a', font=self.face(12))
            elif index < reached or (key == 'done' and s.success):
                label.configure(fg=OK if s.success else INK, font=self.face(12))
            elif index == reached:
                label.configure(fg=ACCENT, font=self.face(12, True))
            else:
                label.configure(fg='#9a9a9a', font=self.face(12))

    def stage_colour(self):
        s = self.state
        if s.success:
            return OK
        if s.phase == 'failed':
            return ERR
        if s.phase in ('stopping', 'stopped'):
            return WARN
        return INK

    def show_archive(self):
        rows = archive_summary(self.folder/self.target) if hasattr(self, 'target') else None
        if not rows:
            rows = [('Archive', f'No {getattr(self, "target", "archive")} in the application folder yet.', None)]
        for i, (name, value, mark) in enumerate(self.check_rows):
            if i < len(rows):
                label, text, state = rows[i]
                name.configure(text=label)
                value.configure(text=text)
                mark_text = {True: '✓', False: '✗', None: ''}[state]
                if state is None and label.startswith('Series') and text != '0':
                    mark_text = 'review'
                mark.configure(text=mark_text, fg={True: OK, False: ERR, None: WARN}[state])
                for widget in (name, value, mark):
                    widget.grid()
            else:
                for widget in (name, value, mark):
                    widget.configure(text='')
                    widget.grid_remove()

    def show_preview(self):
        loading = self.plan is None
        data = self.plan or {}
        val = self.args.mode == 'validation'
        total = data.get('total', 0)
        cached = data.get('cached', 0)
        self.root.title(f'HDPE Studies {VERSION}')
        self.figures.configure(text=' Plan ')
        self.stage.configure(text=self.state.label, fg=self.stage_colour())
        self.percent.configure(text='0 %')
        self.paint_bar(0)
        self.paint_steps()
        self.amount.configure(text='Checking inputs and available results…' if loading else
                              'Press Start to run the reference checks.' if val else
                              'Press Start to run. Saved solves are verified before reuse.')
        if val:
            titles = ('Reference checks', 'Material data', 'Panel sweep', 'Output')
            values = ('Included', 'Included', 'Excluded', 'ZIP')
        else:
            titles = ('FEM output links', 'Unique solves', 'Already saved', 'To solve')
            values = tuple(f'{i:,}' for i in (data.get('outputs', 0), total, cached, max(0, total-cached)))
        for label, value, title, number in zip(self.metric_titles, self.metrics, titles, values):
            label.configure(text=title)
            value.configure(text='–' if loading else number)
        self.detail.configure(text=data.get('note', 'No analysis has started.'))
        sources = data.get('pressures', '')
        self.recent.configure(text='Pressure sources:  '+sources if sources and not val else
                              'The validation suite runs independently of the parametric matrix.' if val else '')
        self.explain.configure(text=f'Requested limit: {self.worker_limit()}. Free memory, physical cores and '
                                    'pending solves set the actual number.')

    def show(self):
        s = self.state
        self.refresh_jobs()
        if s.phase in ('preview', 'ready'):
            self.show_preview()
            return
        self.figures.configure(text=' Run ')
        self.stage.configure(text=s.label, fg=self.stage_colour())
        self.paint_steps()
        validation = self.args.mode == 'validation'
        if s.phase == 'solving' and self.solve_started is None:
            self.solve_started = time.monotonic()
        eta = estimate_remaining(s, time.monotonic()-self.solve_started) if self.solve_started else ''
        suffix = ('   ·   about '+eta+' of solving left') if eta else (f'   ·   {s.rows:,} study pairs' if s.rows else '')
        self.amount.configure(text=(f'{s.done:,} of {s.total:,} unique solves ready'+suffix
                                    if s.total else ('Reference checks complete' if s.success else
                                        'Study ended' if s.finished else 'Checking numerical and material references' if validation
                                        else 'Reading study inputs')))
        pct = ('…' if validation and not s.checks_total and not s.finished else f'{s.percent:.2f}'.rstrip('0').rstrip('.')+' %')
        self.percent.configure(text=pct, fg=self.stage_colour())
        colour = OK if s.success else ERR if s.phase == 'failed' else WARN if s.stopping else ACCENT
        self.paint_bar(s.percent, colour)
        self.root.title(f'{pct.replace(" ", "")} – HDPE Studies {VERSION}' if not s.finished else f'HDPE Studies {VERSION}')
        limit = s.workers if s.workers else '–'
        titles = (('Checks complete', 'Material data', 'Panel sweep', 'Elapsed time') if validation else
                  ('Active workers / cap', 'Reused solves', 'Failed solves', 'Elapsed time'))
        for label, title in zip(self.metric_titles, titles):
            label.configure(text=title)
        duration = elapsed(time.monotonic()-self.started)
        values = (f'{s.active} / {limit}', f'{s.cached:,}', f'{s.failed:,}') if not validation else (
            f'{s.checks_done} / {s.checks_total}' if s.checks_total else '–', 'Included', 'Excluded')
        for widget, value in zip(self.metrics, (*values, duration)):
            widget.configure(text=value)
        self.metrics[2].configure(fg=ERR if s.failed and not validation else INK)
        detail = s.message or 'Preparing the study and checking available resources.'
        if s.stopping and not s.finished:
            detail = 'Stopping this batch and its workers. Completed solves are kept for reuse.'
        elif s.phase == 'checking' and s.total:
            detail = f'Checked {s.checked:,} of {s.total:,} saved job locations. Only verified results are reused.'
        elif s.phase == 'solving':
            detail = 'Each worker solves one panel at a time.'
            if s.failed:
                detail = f'{s.failed} solves failed. Other solves continue. Review the errors in the log.'
        self.detail.configure(text=detail, fg=ERR if s.phase == 'failed' else INK)
        if s.finished and s.phase == 'stopped':
            recent = 'Choose Resume to reuse saved solves. Keep the work folder.' if not validation else 'Choose Start to repeat validation.'
        elif s.success:
            recent = 'The final ZIP is ready. Check the archive summary below, then use Open folder.'
        elif s.phase == 'failed':
            recent = 'Check the log for details. An earlier ZIP may still be in the folder.'
        elif s.last:
            recent = 'Last solve:  '+s.last
        elif s.running:
            recent = 'Running:  '+s.running[0]
        elif validation:
            recent = 'Validation and verification are independent of the parametric sweep.'
        else:
            recent = 'Models: nonlinear elastic (NL) and quasi-linear viscoelastic (QLV).'
        self.recent.configure(text=recent)
        if s.finished:
            hint = 'Select a study to refresh its plan. Review the archive before using its results.'
        elif s.phase == 'packaging' or (s.total and s.done == s.total):
            hint = 'Progress reaches 100 % after the ZIP is verified. Closing now cancels the remaining work.'
        else:
            hint = 'Stop keeps this window open. Closing the window also stops all workers for this run.'
        self.explain.configure(text=hint)

    def start(self):
        if self.proc is not None or self.closing or self.plan is None:
            return
        self.state=Progress()
        self.started=time.monotonic()
        self.solve_started=None
        self.inbox=queue.SimpleQueue()
        self.eof=False
        self.controls(True)
        self.note('Starting '+self.title)
        self.show()
        try:
            self.proc=self.factory(command(self.args), self.folder)
            reader=threading.Thread(target=read_output,args=(self.proc.proc.stdout,self.inbox),daemon=True)
            reader.start()
        except Exception as exc:
            self.note(traceback.format_exc())
            self.state.update(dict(phase='failed',message='Could not start the batch. '+str(exc)))
            self.cleanup()
            self.finish(4)
            return
        self.root.after(70,self.tick)

    def tick(self):
        for _ in range(500):
            try:
                kind, data = self.inbox.get_nowait()
            except queue.Empty:
                break
            if kind=='eof':
                self.eof=True
            elif kind=='update':
                self.state.update(data)
                if data.get('checks_done') and data.get('message'):
                    self.note(data['message'])
            else:
                self.note(data)
        code=self.proc.proc.poll()
        if code is not None:
            # Release the last Windows job handle before waiting for stdout EOF.
            self.proc.close()
        if code is not None and self.eof:
            self.proc=None
            self.finish(code)
            return
        self.show()
        self.root.after(125,self.tick)

    def finish(self, code):
        self.returncode=self.state.finish(code,self.folder/self.target)
        self.note(self.state.message)
        if self.closing:
            self.root.destroy()
            return
        self.show()
        self.show_archive()
        self.controls(False)
        self.start_btn.configure(text='Run again' if self.state.success else 'Start' if self.args.mode=='validation'
                                 else 'Resume' if self.state.stopping else 'Retry',command=self.start)

    def stop(self):
        if self.state.stopping or self.state.finished:
            return
        if self.proc is None:
            return
        if self.proc.proc.poll() is None:
            self.state.stopping=True
            self.state.phase='stopping'
            self.stop_btn.configure(state='disabled')
            self.exit_btn.configure(text='Close')
            self.note('Stop requested. Waiting for the batch processes to exit.')
            self.show()
            self.proc.stop()

    def close(self):
        self.closing=True
        if self.proc is None:
            self.root.destroy()
        else:
            self.stop()

    def cleanup(self):
        if self.proc is not None:
            if self.proc.proc.poll() is None:
                self.proc.stop()
            self.proc.close()
            self.proc=None

    def open_folder(self):
        try:
            if os.name=='nt':
                os.startfile(str(self.folder))
            else:
                import subprocess
                subprocess.Popen(['open' if sys.platform=='darwin' else 'xdg-open',str(self.folder)])
        except OSError as exc:
            self.note(str(exc))
            self.detail.configure(text='Archive saved. Open the application folder manually.')


def parse_args(argv=None):
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('mode',nargs='?',choices=tuple(STUDIES),default='all',help='Initial selection only')
    cli.add_argument('--workers',choices=['auto',*map(str,range(1,47))],default='auto')
    cli.add_argument('--no-pin',action='store_true')
    a=cli.parse_args(argv)
    if a.workers!='auto':
        a.workers=int(a.workers)
    return a


def main():
    args=parse_args()
    try:
        import tkinter as tk
        if os.name=='nt':
            import ctypes
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except (OSError,AttributeError):
                pass
        root=tk.Tk()
    except Exception as exc:
        print('Cannot open the batch monitor.',exc)
        print('Install Python with Tcl/Tk support and use a local desktop, or run the console command in README.md.')
        return 2
    app=BatchWindow(root,args)
    try:
        root.mainloop()
    except KeyboardInterrupt:
        return 130
    finally:
        app.cleanup()
    return app.returncode


if __name__=='__main__':
    sys.exit(main())
