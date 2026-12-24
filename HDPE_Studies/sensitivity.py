"""Temperature and edge-support sensitivity of the representative panels.

The main matrix keeps the published condition: 23 C, all edges clamped. This
module re-solves the representative panels selected for the mesh study at
three panel temperatures and two edge supports with both material models on
the fine M4 mesh, and writes SENSITIVITY_RESULTS.zip.

Temperature changes the short-term stiffness through engine.temperature_factor
(Yan et al. 2025, Table 2). Edge support switches between clamped edges and a
hinged, in-plane immovable mid-thickness line (engine.mesh). Real stiffener
restraint lies between the two, so the pair bounds the panel response.
Research use only. Results may contain errors. Do not use for production or construction.
"""
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor, wait, FIRST_COMPLETED
import csv
import hashlib
import json
import math
import multiprocessing as mp
import os
from pathlib import Path
import platform
import shutil
import statistics
import sys
import tempfile
import time
import traceback
import zipfile

ROOT = Path(__file__).resolve().parent
TEMPS_C = (23., 40., 60.)
SUPPORTS = ('clamped', 'simple')
MODELS = ('NL', 'QLV')
MESH, STEPS, LENGTH = 4, 10, 600.
ARCHIVE = 'SENSITIVITY_RESULTS.zip'
CACHE = ROOT / 'work' / 'sensitivity'
VERSION = '1.0'
NOTICE = 'Research use only. Results may contain errors. Do not use for production or construction.'
# RINA RES27 Pt B Ch 5 Sec 3 [2.1.6]: panel deflection about 2.5% of spacing.
RINA_DEFLECTION_RATIO = .025


def _engine_signature():
    from study import ENGINE
    return ENGINE


def cases():
    """Representative panels of the mesh study, one record per distinct panel."""
    from study import Plan, cases as matrix_cases
    plan = Plan(matrix_cases(), 'mesh')
    rows = {r['case_id']: r for r in plan.rows}
    picked, seen = [], set()
    for case_id, reason in plan.series.items():
        r = rows[case_id]
        key = (r['s_mm'], float(r['t_mm']), float(r['p_kPa']))
        if key in seen:
            continue
        seen.add(key)
        picked.append(dict(case_id=case_id, selection=reason, area=r['area'], zone=r['zone'],
                           L_m=r['L_m'], speed_kn=r['speed_kn'], pair=r['pair'],
                           pressure_source=r['pressure_source'], thickness_source=r['thickness_source'],
                           s_mm=r['s_mm'], t_mm=float(r['t_mm']), p_kPa=float(r['p_kPa'])))
    return picked


def jobs():
    out = {}
    for c in cases():
        for temp in TEMPS_C:
            for support in SUPPORTS:
                for model in MODELS:
                    job = (c['s_mm'], c['t_mm'], c['p_kPa'], MESH, model, STEPS, temp, support)
                    out.setdefault(key(job), job)
    return out


def key(job):
    text = _engine_signature() + json.dumps(['sensitivity', *job], allow_nan=False)
    return hashlib.sha256(text.encode()).hexdigest()[:20]


def preview():
    """Read-only plan for the launcher. Never solves."""
    planned = jobs()
    cached = sum(_load(uid, job) is not None for uid, job in planned.items())
    n = len(cases())
    return dict(outputs=len(planned), total=len(planned), cached=cached,
                pressures='Representative panels of the main matrix',
                note=f'{n} representative panels × 3 temperatures (23, 40, 60 °C) × clamped and '
                     'simply supported edges × NL and QLV, M4. Short-term temperature law of Yan et al. (2025).')


def _load(uid, job):
    folder = CACHE / uid
    try:
        done = json.loads((folder / 'done.json').read_text(encoding='utf-8'))
        if done.get('job') != list(job) or done.get('engine') != _engine_signature():
            return None
        info = json.loads((folder / 'summary.json').read_text(encoding='utf-8'))
        if (info.get('model') != job[4] or info.get('fem_temp_c') != job[6]
                or info.get('fem_support') != job[7] or not info.get('w_mid_mm', 0) > 0):
            return None
        return info
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _solve(job):
    """Worker: one panel solve into the sensitivity cache."""
    import engine
    s, t, p, m, model, steps, temp, support = job
    uid = key(job)
    folder = CACHE / uid
    folder.mkdir(parents=True, exist_ok=True)
    try:
        with tempfile.TemporaryDirectory(dir=folder) as stage:
            info = engine.compute(s, t, p, m, model, steps, Path(stage), LENGTH,
                                  material=dict(fem_temp_c=temp, fem_support=support))
            shutil.copyfile(Path(stage) / 'summary.json', folder / 'summary.json')
        (folder / 'done.json').write_text(json.dumps(dict(job=list(job), engine=_engine_signature())),
                                          encoding='utf-8')
        return True, uid, ''
    except Exception as exc:
        (folder / 'error.json').write_text(json.dumps(dict(message=str(exc), trace=traceback.format_exc())),
                                           encoding='utf-8')
        return False, uid, type(exc).__name__ + ': ' + str(exc)


def _label(job):
    s, t, p, m, model, steps, temp, support = job
    return f'{model} · M{m} · 600 × {s:g} mm · t {t:.4g} mm · {p:.4g} kPa · {temp:g} °C · {support}'


def _workers(requested, pending):
    import execution as ex
    res = ex.resources(requested, max(1, pending))
    cap = res['worker_cap']
    net = ex.memory_weight((0, 0, 0, MESH, 'NL', STEPS)) - .22
    by_memory = int(max(0., res['working_GiB'] - .22 * cap) // net)
    return max(1, min(cap, by_memory)), res


def run(requested=46, progress=None):
    """Solve missing jobs, then build the archive. Returns a process exit code."""
    def event(phase, **data):
        if progress:
            progress(phase, **data)
    CACHE.mkdir(parents=True, exist_ok=True)
    planned = jobs()
    total = len(planned)
    event('checking', total=total, checked=0, done=0, cached=0, failed=0, active=0,
          message='Checking saved sensitivity solves.')
    pending = [job for uid, job in planned.items() if _load(uid, job) is None]
    cached = total - len(pending)
    event('checking', total=total, checked=total, done=cached, cached=cached)
    errors = []
    if pending:
        w, res = _workers(requested, len(pending))
        print(f'Sensitivity: {total} solves, {cached} saved, {len(pending)} to run on {w} workers.', flush=True)
        done = cached
        with ProcessPoolExecutor(max_workers=w, mp_context=mp.get_context('spawn')) as pool:
            queue = list(pending)
            running = {}
            while queue or running:
                while queue and len(running) < w:
                    job = queue.pop(0)
                    running[pool.submit(_solve, job)] = job
                event('solving', total=total, done=done, failed=len(errors), active=len(running), workers=w,
                      running=[_label(j) for j in running.values()], message='Solving sensitivity panels.')
                finished, _ = wait(running, timeout=30, return_when=FIRST_COMPLETED)
                for fu in finished:
                    job = running.pop(fu)
                    ok, uid, msg = fu.result()
                    if ok:
                        done += 1
                        event('solving', total=total, done=done, failed=len(errors), active=len(running),
                              last=_label(job))
                    else:
                        errors.append(uid + ' ' + msg)
                        print('ERROR', uid, msg, flush=True)
                        event('solving', total=total, done=done, failed=len(errors), active=len(running),
                              message='A solve failed. Continuing with the remaining jobs.')
    event('packaging', total=total, done=total - len(errors), failed=len(errors), active=0,
          message='Building the sensitivity archive.')
    complete = _package(planned, errors)
    if complete:
        event('complete', total=total, done=total, failed=0, active=0, archive=ARCHIVE,
              message='Sensitivity study complete. ZIP archive saved.')
        return 0
    event('failed', total=total, done=total - len(errors), failed=len(errors), active=0,
          message='Sensitivity study incomplete. Review SUMMARY.txt in the archive.')
    return 4


def _write_csv(path, rows):
    names = list(dict.fromkeys(k for r in rows for k in r))
    with path.open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=names, lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def tables(results):
    """Pure post-processing. results: list of dicts with case, model, temp, support, w_mid_mm, ..."""
    index = {(r['case_id'], r['model'], r['fem_temp_c'], r['fem_support']): r for r in results}
    ratios = []
    for (case, model, temp, support), r in index.items():
        base = index.get((case, model, 23., 'clamped'))
        same_t = index.get((case, model, temp, 'clamped'))
        if base is None or same_t is None:
            continue
        ratios.append(dict(case_id=case, model=model, fem_temp_c=temp, fem_support=support,
                           w_mid_mm=r['w_mid_mm'],
                           w_over_reference=r['w_mid_mm'] / base['w_mid_mm'],
                           w_over_clamped_same_T=r['w_mid_mm'] / same_t['w_mid_mm'],
                           w_over_RINA_limit=r['w_over_RINA_limit']))
    summary = []
    groups = defaultdict(list)
    for q in ratios:
        groups[(q['model'], q['fem_temp_c'], q['fem_support'])].append(q)
    for (model, temp, support), group in sorted(groups.items()):
        ref = [q['w_over_reference'] for q in group]
        lim = [q['w_over_RINA_limit'] for q in group]
        summary.append(dict(model=model, fem_temp_c=temp, fem_support=support, panels=len(group),
                            w_ratio_median=statistics.median(ref), w_ratio_min=min(ref), w_ratio_max=max(ref),
                            exceed_RINA_limit=sum(x > 1 for x in lim)))
    return ratios, summary


def _package(planned, errors):
    meta = {c['case_id']: c for c in cases()}
    by_panel = defaultdict(list)
    for c in meta.values():
        by_panel[(c['s_mm'], c['t_mm'], c['p_kPa'])].append(c)
    results = []
    for uid, job in planned.items():
        info = _load(uid, job)
        if info is None:
            continue
        s, t, p, m, model, steps, temp, support = job
        for c in by_panel[(s, t, p)]:
            results.append(dict(c, job_id=uid, model=model, mesh=m, fem_temp_c=temp, fem_support=support,
                                temperature_factor=info['fem_temperature_factor'],
                                w_mid_mm=info['w_mid_mm'], w_over_s_pct=info['w_over_s_pct'],
                                w_over_RINA_limit=info['w_mid_mm'] / (RINA_DEFLECTION_RATIO * s),
                                max_abs_by_MPa=info['max_abs_by_MPa'], max_abs_bx_MPa=info['max_abs_bx_MPa'],
                                max_von_mises_MPa=info['max_von_mises_MPa'],
                                yield_at_T_MPa=info['fem_yield_at_T_mpa'],
                                peak_vm_over_yield_at_T=info['peak_vm_over_yield'],
                                final_max_r_pct=info['final_max_r_pct'],
                                max_residual_N=info['max_residual_N'], max_imbalance_N=info['max_imbalance_N']))
    complete = not errors and len({r['job_id'] for r in results}) == len(planned)
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp)
        if results:
            _write_csv(out / 'sensitivity.csv', results)
            ratios, summary = tables(results)
            if ratios:
                _write_csv(out / 'ratios.csv', ratios)
            if summary:
                _write_csv(out / 'summary_by_condition.csv', summary)
        else:
            summary = []
        record = dict(complete=complete, software_version=VERSION, module='sensitivity',
                      temperatures_C=list(TEMPS_C), supports=list(SUPPORTS), models=list(MODELS), mesh=MESH,
                      planned_unique_jobs=len(planned), completed_unique_jobs=len({r['job_id'] for r in results}),
                      panels=len(cases()), errors=errors, verification_status='SKIPPED_BY_DESIGN',
                      temperature_law='Yan et al. 2025 Eq. 7, PE100 Table 2 (C = 3.213, Tg = 153 K), ratio to 23 C',
                      python=sys.version.split()[0], platform=platform.system(), solver_sha256=_engine_signature())
        (out / 'run.json').write_text(json.dumps(record, indent=2, allow_nan=False), encoding='utf-8')
        lines = ['HDPE Studies | temperature and edge-support sensitivity | M4', NOTICE, '',
                 f"Status  {'Complete' if complete else 'Partial output'}",
                 f"Unique solves  {record['completed_unique_jobs']} / {len(planned)}",
                 'Temperatures 23, 40 and 60 C. Short-term modulus ratio from Yan et al. (2025) Eq. 7.',
                 'Yield marker moved with the tensile-yield line of Shahin et al. (2020) Table 1.',
                 'Edges: clamped (main matrix) and simply supported mid-thickness line (bound).',
                 'w_over_reference is w divided by the same panel and model at 23 C with clamped edges.',
                 'w_over_RINA_limit is w divided by 2.5% of the spacing (RINA RES27 Pt B Ch 5 Sec 3 [2.1.6]).', '']
        for q in summary:
            lines.append(f"{q['model']:3s} {q['fem_temp_c']:4.0f} C {q['fem_support']:8s} panels {q['panels']:3d} "
                         f"w ratio median {q['w_ratio_median']:.3f} (min {q['w_ratio_min']:.3f}, max {q['w_ratio_max']:.3f}) "
                         f"above RINA limit {q['exceed_RINA_limit']}")
        if errors:
            lines += ['', 'Errors:'] + errors[:50]
        (out / 'SUMMARY.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')
        for name in ('TEMPERATURE.md',):
            if (ROOT / name).is_file():
                shutil.copyfile(ROOT / name, out / name)
        target = ROOT / ARCHIVE
        partial = target.with_suffix('.tmp')
        with zipfile.ZipFile(partial, 'w', zipfile.ZIP_DEFLATED) as z:
            for path in sorted(out.iterdir()):
                z.write(path, path.name)
        with zipfile.ZipFile(partial) as z:
            if z.testzip() is not None:
                raise OSError('ZIP validation failed')
        partial.replace(target)
    return complete


if __name__ == '__main__':
    sys.exit(run())
