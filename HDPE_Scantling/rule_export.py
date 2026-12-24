"""HDPE Scantling A4 reports and audit archives. Figures use previously computed results."""
import csv
from datetime import date
import io
import json
import threading
import unicodedata
from functools import lru_cache
from math import isclose, isfinite
import zipfile

if __package__:
    from . import class_pressure
    from .panel_rules import KPA_PER_UNIT
else:
    import class_pressure
    from panel_rules import KPA_PER_UNIT

# Generate each PDF on a single thread. The browser can issue concurrent requests.
_PDF_LOCK = threading.Lock()
_NOTICE_PARTS = ('Research use only.', 'Results may contain errors.', 'Do not use for production or construction.')
NOTICE = ' '.join(_NOTICE_PARTS)
_WARNING_RED = '#b91c1c'
_INK, _SOFT, _LIGHT, _LINE = '#181818', '#535353', '#f3f3f3', '#d2d2d2'
_WIDTH, _HEIGHT = 210 * 72 / 25.4, 297 * 72 / 25.4
_BRAND = 'HDPE Scantling'
_CREDIT = '2026'
_SCOPE = ('6–24 m sheet-built HDPE monohulls. Local panel analysis only. '
          'Excludes rotationally moulded boats and whole-hull assessment.')
_MODES = {'manual': 'Common manual pressure', 'both': 'Separate RINA and BV pressures',
          'rina': 'Common RINA pressure', 'bv': 'Common Bureau Veritas pressure',
          'iso': 'Common ISO reference pressure',
          'tl': 'Common Türk Loydu reference pressure',
          'lr': 'Common Lloyd’s Register reference pressure',
          'all': 'Separate RINA and BV pressures with an ISO reference'}


def _project_name(value):
    """Make names printable without interpreting markup or TeX in user text."""
    name = unicodedata.normalize('NFC', str(value or ''))
    name = ''.join(c if c.isprintable() else ' ' for c in name)
    return ' '.join(name.split())[:96].strip()


def _project_date(value):
    """Keep the supplied calendar date distinct from the software credit year."""
    if value in ('', None):
        return ''
    if isinstance(value, str):
        try:
            if date.fromisoformat(value).isoformat() == value:
                return value
        except ValueError:
            pass
    raise ValueError('Enter the project date as YYYY-MM-DD or leave it blank.')


def _metadata(title, project_date):
    return {'Title':title, 'Creator':_BRAND,
            'Subject':_CREDIT + ' · Project date ' + (_project_date(project_date) or 'unspecified')
                      + ' · ' + _SCOPE + ' ' + NOTICE}


def _num(value, digits=2, sign=False):
    """Bound the width in the printed table while retaining full values in CSV."""
    if value is None:
        return '—'
    # Historical project files may carry validated pressure inputs as JSON strings.
    if isinstance(value, str):
        value = float(value)
    if isinstance(value, bool) or not isfinite(value):
        raise ValueError('A numeric result is invalid. Check the saved calculation.')
    show_sign = '+' if sign and value else ''
    if abs(value) >= 1e5 or 0 < abs(value) < 10**(-digits):
        return format(value, show_sign+'.2e')
    return format(value, show_sign+'.'+str(digits)+'f')


def _entered(value, digits=3):
    """Keep the supplied value when rounding would move it onto a table node."""
    if value in ('',None):
        return '—'
    number=float(value)
    text=_num(number,digits)
    return text if float(text)==number else str(number)


def _compared(value, other):
    """Show enough precision to distinguish a result from a nearby limit."""
    if value is None or other is None or value==other:
        return _num(value,3)
    for places in range(3,8):
        text=_num(value,places)
        if text!=_num(other,places):
            return text
    return str(float(value))


class _Pressure:
    """Only convert for display. Loads in saved cases, CSVs and calculations stay in kPa."""
    def __init__(self, inputs=None):
        self.code = (inputs or {}).get('pressure_unit', 'kPa')
        if not isinstance(self.code,str) or self.code not in KPA_PER_UNIT:
            raise ValueError('Unknown pressure display unit.')
        self.unit = self.code.replace('m2', 'm²')
        self.factor = KPA_PER_UNIT[self.code]
        # Retain precision comparable to the original 0.001 kPa display.
        self.places = {'Pa': 0, 'mbar': 2, 'bar': 5, 'kgf/cm2': 5,
                       'psi': 4, 'MPa': 6, 'N/mm2': 6}.get(self.code, 3)

    def __call__(self, kpa, other=None):
        if kpa is None:
            return '—'
        n = float(kpa) / self.factor
        if not isfinite(n):
            raise ValueError('Invalid pressure in the saved calculation.')
        # Do not hide which ISO branch governs if two pressures round to the same text.
        def fmt(value, places):
            if 0 < abs(value) < 10**(-places):
                return f'{value:.5g}'
            return f'{value:.{places}f}'
        for places in range(self.places, self.places+5):
            shown = fmt(n, places)
            if other is None or kpa == other or shown != fmt(float(other) / self.factor, places):
                return shown
        return str(n)

    def label(self, kpa):
        return self(kpa) + ' ' + self.unit


def _iso_tie(d,zone):
    """Two equal candidates are not a tie when only one is applicable."""
    if 'ISO_equal_candidates' in d:
        return bool(d['ISO_equal_candidates'])
    prefix='ISO_PB' if zone=='bottom' else 'ISO_PS'
    label=d.get('ISO_selection','').lower()
    return ('higher ' in label and d.get(prefix+'MD_kPa') is not None
            and d[prefix+'MD_kPa']==d.get(prefix+'MP_kPa'))


def _csv(rows, fields=None):
    target = io.StringIO(newline='')
    writer = csv.DictWriter(target, fieldnames=fields or list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    return target.getvalue().encode('utf-8-sig')


@lru_cache(maxsize=2048)
def _width(text, size, bold=False):
    """Measure physical text width using the PDF typeface, including wide glyphs."""
    from matplotlib.font_manager import FontProperties
    from matplotlib.textpath import TextToPath
    prop = FontProperties(family='DejaVu Sans', size=size, weight='bold' if bold else 'normal')
    return TextToPath().get_text_width_height_descent(text, prop, ismath=False)[0]


def _notice_segments(centre, size):
    """Yield physical left edges for separately weighted phrases on a single line."""
    widths = [_width(text, size, i != 1) for i, text in enumerate(_NOTICE_PARTS)]
    gap = _width(' ', size)
    x = centre - (sum(widths) + 2*gap)/2
    for i, text in enumerate(_NOTICE_PARTS):
        yield x, text, i != 1
        x += widths[i] + gap


def _wrap(text, size=9, maximum=502):
    lines=[]
    line=''
    for word in str(text).split():
        candidate=(line+' '+word).lstrip()
        if _width(candidate,size) <= maximum:
            line=candidate
            continue
        if line:
            lines.append(line)
        line=''
        for character in word:
            if _width(line+character,size)>maximum:
                lines.append(line)
                line=''
            line+=character
    if line:
        lines.append(line)
    return lines


def _value(value, digits=3):
    if isinstance(value, bool):
        return 'Yes' if value else 'No'
    if isinstance(value,int):
        return str(value)
    if isinstance(value,str):
        return value.replace('_', ' ')
    return _num(value, digits)


class _Page:
    """A4 layout in points measured downwards from the top left."""
    def __init__(self, title, caption, *, project='', project_date='', module='Class Rules'):
        from matplotlib.figure import Figure
        from matplotlib.patches import Rectangle
        self.box = Rectangle
        self.fig = Figure(figsize=(_WIDTH/72, _HEIGHT/72), facecolor='white')
        self.ax = self.fig.add_axes([0, 0, 1, 1])
        self.ax.axis('off')
        self.ax.set_xlim(0, _WIDTH)
        self.ax.set_ylim(_HEIGHT, 0)
        self.label(36, 24, _BRAND, 13, True)
        self.label(36, 37.5, _CREDIT, 8.3, False, _SOFT)
        self.label(559, 24, module.upper()+'    /    A4', 9, True, _INK, 'right', 220)
        self.label(559, 37.5, 'Project date    '+(_project_date(project_date) or '—'),
                   8.3, False, _SOFT, 'right', 220)
        self.line(36, 46, 559, 46)
        self.label(36, 58, 'PROJECT', 7.6, True, _SOFT)
        project = _project_name(project) or 'Untitled project'
        if _width(project,8.9,True) <= 460:
            self.label(94,58,project,8.9,True,limit=460)
        else:
            # Allow the full 96-character name to fit even in all capitals.
            cut = len(project)//2
            for y,line in [(53,project[:cut]),(63,project[cut:])]:
                self.label(94,y,line,8.4,True,limit=460)
        self.label(36, 84, title, 22, True, limit=523)
        self.label(36, 105, caption, 10, False, _SOFT, limit=523)
        self.rect(36, 791, 523, 20, '#fff2f2')
        for x, text, bold in _notice_segments(_WIDTH/2, 9.1):
            self.label(x, 801, text, 9.1, bold, _WARNING_RED)
        self.label(36, 819, _SCOPE, 7.8, False, _SOFT, limit=465)
        self.label(36, 830, 'No classification approval or physical validation.', 7.8, False, _SOFT)

    def save(self, pdf, number, total):
        self.label(559, 819, f'{number:02d}  /  {total:02d}', 8, True, _SOFT, 'right')
        pdf.savefig(self.fig)
        self.fig.clear()

    def label(self, x, y, value, size=9.5, bold=False, colour=_INK, align='left', limit=None):
        if limit:
            size *= min(1., limit/max(1.,_width(str(value),size,bold)))
        self.ax.text(x, y, str(value), size=size, color=colour, family='DejaVu Sans',
                     ha=align, va='center', weight='bold' if bold else 'normal', parse_math=False)

    def rect(self, x, y, w, h, fill):
        self.ax.add_patch(self.box((x,y), w,h, linewidth=0, facecolor=fill))

    def line(self, x, y, x1, y1, colour=_LINE, width=.7, style='-'):
        self.ax.plot([x,x1],[y,y1], color=colour, linewidth=width, linestyle=style,
                     solid_capstyle='butt')

    def heading(self, y, title, subtitle=''):
        self.label(36,y,title,12.5,True,limit=523)
        if subtitle:
            self.label(559,y,subtitle,8.5,False,_SOFT,'right',max(20,508-_width(title,12.5,True)))

    def items(self, y, items):
        step=523 / len(items)
        self.rect(36,y,523,53,_LIGHT)
        for i,(name,value) in enumerate(items):
            x=36+i*step
            if i:
                self.line(x,y+9,x,y+44)
            self.label(x+10,y+15,name,7.8,True,_SOFT,limit=step-18)
            self.label(x+10,y+35,value,11.3,True,limit=step-18)


    def pairs(self,top,rows_a,rows_b,step=19,*,pressure=None):
        for x,rows in ((36,rows_a),(308,rows_b)):
            for i,(name,v) in enumerate(rows):
                y=top+step*i
                if pressure and name.endswith(', kPa'):
                    name, v = name[:-3] + pressure.unit, pressure(v)
                val=_value(v)
                value_width=min(99,max(47,_width(val,9.2,True)))
                self.label(x,y,name,9.1,False,_SOFT,limit=244-value_width)
                self.label(x+251,y,val,9.2,True,_INK,'right',limit=value_width)
                self.line(x,y+step*.48,x+251,y+step*.48)


def _comparison(c, project='', project_date=''):
    a, rules = c['inputs'], c['rules']
    unit = _Pressure(a)
    t = a['thickness_mm']
    p = _Page('Local panel thickness', a['zone'].capitalize()+' panel    /    '+_MODES[a['pressure_mode']],
              project=project,project_date=project_date)
    p.items(124, [('Length, mm', _entered(a['length_mm'])), ('Width, mm', _entered(a['width_mm'])),
                  ('Entered t, mm', _entered(t)), ('Material', 'PE100')])
    p.heading(205,'Rule estimates','Margins use unrounded thicknesses.')
    p.rect(36,222,523,25,_LIGHT)
    columns = [(45,'Method','left'),(229,f'p ({unit.unit})','right'),(328,'Required (mm)','right'),
               (422,'Margin (mm)','right'),(549,'Governing','right')]
    for x, name, align in columns:
        p.label(x,234.5,name,8.4,True,_SOFT,align)
    for i,r in enumerate(rules):
        y=263+i*32
        cells = [r['name'], unit(r['pressure_kpa']), _compared(r['thickness_mm'],t),
                 _num(r['margin_mm'],3,True), r['governing'].capitalize()]
        for j,((x,_,align),value) in enumerate(zip(columns,cells)):
            p.label(x,y,value,9.3,j in (0,2),_INK,align,limit=(105,70,91,86,118)[j])
        p.line(36,y+16,559,y+16)
    p.label(36,360,'Margin = entered thickness − required thickness. A negative margin indicates a shortfall.',9,False,_SOFT)
    p.heading(392,'Required thickness','mm')
    start, end = 140, 477
    largest = max([t]+[r['thickness_mm'] for r in rules if r['thickness_mm'] is not None])
    def pos(v):
        return start+(v/largest)*(end-start)
    for i,r in enumerate(rules):
        y=420+i*32
        p.label(36,y,r['name'],9.2)
        p.rect(start,y-6,end-start,12,_LIGHT)
        v=r['thickness_mm']
        if v is not None:
            p.rect(start,y-6,pos(v)-start,12,'#666666')
        p.label(559,y,_compared(v,t),9.2,True,_INK,'right',limit=77)
    x=pos(t)
    p.line(x,404,x,500,'white',3)
    p.line(x,404,x,500,_INK,1.3,'--')
    p.line(36,519,54,519,_INK,1.3,'--')
    p.label(61,519,'Entered thickness   '+_entered(t)+' mm',8.8,True)
    p.label(559,519,'Bars share a zero baseline.',8.8,False,_SOFT,'right')
    r=rules[0]
    p.heading(558,'RINA deflection','Fixed edges at the entered thickness')
    p.items(576,[(f'Pressure, {unit.unit}',unit(r['pressure_kpa'])),
                 ('Deflection, mm',_compared(r['deflection_mm'],r['limit_mm'])),
                 ('Limit, mm',_compared(r['limit_mm'],r['deflection_mm'])),
                 ('Limit − defl., mm',_num(r['limit_mm']-r['deflection_mm'],3,True))])
    p.label(36,648,'The deflection estimate uses the RINA plate formula at the selected pressure.',9,False,_SOFT)
    p.heading(683,'Interpretation')
    route={
        'all': 'The ISO pressure is a third load case. Page 3 documents the ISO reference calculation.',
        'iso': 'ISO supplies the load only. Thickness estimates use the RINA, BV and IRS methods.',
        'tl': 'Türk Loydu supplies the p1 load only. RINA and BV use this same pressure to estimate thickness.',
        'lr': 'Lloyd’s Register supplies the shell load only. RINA and BV use this same pressure to estimate thickness.',
    }.get(a['pressure_mode'],'Each row reports a local thickness estimate under the pressure shown in that row.')
    notes=[route,
        'IRS uses the tabulated factor PF, independent of the selected pressure.',
        ('ISO covers non-reinforced plastic material only for hulls shorter than 6 m. See page 3 for scope.'
         if a['pressure_mode'] in ('iso','all') else
         'A dash means unavailable or inapplicable. See the following pages for assumptions and checks.'),
        'The FEM report contains the calculated displacement and stress fields.'
    ]
    for i,s in enumerate(notes):
        p.label(36,706+18*i,s,9.2,limit=521)
    return p


def _source_notes(c, *, include_terms=True):
    """Identify the actual pressure assumptions, including recorded-only inputs."""
    a,d=c['inputs'],c['details']
    unit=_Pressure(a)
    ids={item['id'] for item in c['loads']}
    notes=[]
    choices = {
        'RINA_notation': class_pressure.RINA_NOTATION,
        'RINA_navigation': class_pressure.RINA_NAVIGATION,
        'RINA_service': class_pressure.RINA_SERVICE,
        'RINA_service_effective': class_pressure.RINA_SERVICE,
        'BV_service': class_pressure.BV_SERVICE,
        'LR_hull': {'hsc':'HSC', 'ldc':'LDC', 'both':'HSC and LDC', 'neither':'Neither'},
        'TL_H_source': {'entered':'user input'},
        'TL_navigation': {'un':'UN','ln_b':'LN-B','ln_c':'LN-C'},
    }
    def setting(key):
        value = str(d.get(key) or a.get(key.lower()) or '—')
        if key=='LR_navigation':
            return value.upper()
        return choices.get(key,{}).get(value, value.replace('_',' '))
    if 'tl' in ids:
        notes.extend([
            'Türk Loydu Ch. 9 (July 2019), midship p1 only. No p2 impact or TL thickness calculation.',
            f"TL service {setting('TL_service')}    /    Navigation {setting('TL_navigation')}    /    Depth H from {setting('TL_H_source')}",
            'Service and navigation identify the case. The midship p1 comparison applies no area reduction.'
        ])
        if include_terms:
            notes.extend([
                f"H {_num(d['TL_H_m'],3)} m    /    z {_num(d['TL_z_m'],3)} m    /    h0 {_num(d['TL_h0_m'],3)} m    /    h1 {_num(d['TL_h1_m'],3)} m    /    a {_num(d['TL_a'],3)}",
                f"Formula {unit.label(d['TL_raw_kPa'])}    /    Floor {unit.label(d['TL_floor_kPa'])}    /    Governing term {setting('TL_governing')}"
            ])
    if 'lr' in ids:
        notes.extend([
            'Lloyd’s Register LR-RU-005 (July 2026), Pt 5. No impact or LR thickness calculation.',
            f"Hull {setting('LR_hull')}    /    Service {setting('LR_service')}    /    Navigation {setting('LR_navigation')}    /    Gf {_num(d.get('LR_Gf'),3)} recorded only",
            'Table 3.3.1. PSP = paired PBP. Plating assumes δf = 1 without a stiffener reduction.'
        ])
        if include_terms:
            notes.extend([
                f"Hf {_num(d['LR_Hf'],3)}    /    ω {_num(d['LR_omega'],3)}    /    Cb {_num(d['LR_Cb'],3)}    /    z {_num(d['LR_z_m'],3)} m    /    Tx {_num(d['LR_Tx_m'],3)} m",
                f"Ph {unit.label(d['LR_Ph_kPa'])}    /    Pp {unit.label(d['LR_Pp_kPa'])}    /    Pm {unit.label(d['LR_Pm_kPa'])}    /    Ps {unit.label(d['LR_Ps_kPa'])}"
            ])
    if 'rina' in ids and 'RINA_service_S' in d:
        notes.extend([
            f"RINA area {setting('RINA_navigation')}    /    Notation {setting('RINA_notation')}    /    Category {setting('RINA_category')}",
            f"RINA service {setting('RINA_service')}    /    Basis {setting('RINA_service_effective')}    /    S {_num(d['RINA_service_S'],3)}"
        ])
    if 'bv' in ids and 'BV_service' in d:
        notes.append(f"BV service {setting('BV_service')}    /    Navigation {setting('BV_navigation')}    /    Factor n {_num(d.get('BV_navigation_n'),3)}")
    return notes


def _basis(c, project='', project_date=''):
    a,d,r=c['inputs'],c['details'],c['rules']
    p=_Page('Pressure case and vessel data', 'Each selected load applies uniformly over the panel.', project=project,project_date=project_date)
    unit = _Pressure(a)
    p.heading(137,'Selected loads',unit.unit)
    labels={'manual':'Manual', 'rina':'RINA', 'bv':'Bureau Veritas','iso':'ISO reference'}
    p.items(154,[(labels.get(q['id'],q['label']),unit(q['pressure_kpa'])) for q in c['loads']])
    p.heading(231,'Vessel and station','Section elevations share one baseline.')
    lwl=a.get('lwl_m')
    if lwl in (None, ''):
        lwl=a.get('vessel_m')
    station=a.get('station_ratio')
    # Optional station data may be text on legacy manual jobs. Numeric data
    # must keep the actual side of each BV station boundary (e.g. 0.69999).
    if isinstance(station,(int,float)):
        station=_entered(station)
    if isinstance(lwl,(int,float)):
        lwl=_entered(lwl)
    left=[('Hull length, m',_entered(a.get('vessel_m'))),('Waterline length, m',lwl),
          ('Service speed, kn',_entered(a.get('speed_kn'))), ('Station from aft, x / LWL',station),
          ('Draft, m',a.get('draft_m')),('Waterline breadth, m',a.get('bwl_m'))]
    right=[('Bottom elevation, m',a.get('z_bottom_m')),('Section bottom, m',a.get('z0_m')),
           ('Side elevation, m',a.get('z_side_m')),('IRS factor PF',d.get('IRS_BKI_PF')),
           ('RINA estimate, kPa',c['empirical'].get('rina')),('BV estimate, kPa',c['empirical'].get('bv'))]
    if a['pressure_mode']=='tl':
        right[-2:]=[('Deck height source',d['TL_H_source']),('Freeboard, m',d['TL_freeboard_m'])]
    elif a['pressure_mode']=='lr':
        right[-2:]=[('Local draft Tx, m',d['LR_Tx_m']),('Relative motion Hrm, m',d['LR_Hrm_m'])]
    p.pairs(255,left,right,pressure=unit)
    if a['pressure_mode']=='tl':
        p.heading(384,'Türk Loydu pressure model','Midship p1 only')
        p.pairs(410,[('Depth H, m',d['TL_H_m']),('Panel elevation z, m',d['TL_z_m']),
                     ('h0, m',d['TL_h0_m']),('h1, m',d['TL_h1_m'])],
                    [('Coefficient a',d['TL_a']),('Formula, kPa',d['TL_raw_kPa']),
                     ('Floor, kPa',d['TL_floor_kPa']),('Governing term',d['TL_governing'])],pressure=unit)
    elif a['pressure_mode']=='lr':
        p.heading(384,'Lloyd’s Register pressure model','PBP = δf × Hf × ω × Ps')
        p.pairs(410,[('Hull factor Hf',d['LR_Hf']),('Service factor ω',d['LR_omega']),
                     ('Plating δf (assumed)',d['LR_delta_f']),('Governing wave term',d['LR_wave_governing'])],
                    [('Ph, kPa',d['LR_Ph_kPa']),('Pp, kPa',d['LR_Pp_kPa']),
                     ('Pm, kPa',d['LR_Pm_kPa']),('Bottom Ps, kPa',d['LR_Ps_kPa'])],pressure=unit)
    else:
        p.heading(384,'Pressure model settings','Separate estimates can differ from the selected loads.')
        override=a.get('rina_acg_g')
        p.pairs(410,[('Block coefficient',a.get('block_coefficient')),
                     ('Entered acceleration, g','Automatic' if override in (None,'') else override),
                     ('RINA acceleration used, g',d.get('RINA_aCG_g')),
                     ('RINA pressure floor, kPa',d.get('RINA_floor_kPa'))],
                    [('BV navigation',a.get('bv_navigation')),
                     ('BV navigation factor',d.get('BV_navigation_n')),
                     ('BV station band',d.get('BV_band')),
                     ('BV bottom estimate, kPa',d.get('BV_bottom_kPa'))],pressure=unit)
    p.heading(508,'Class calculation inputs','Class properties stay fixed when FEM material settings change.')
    p.pairs(533,[('Young’s modulus, MPa',d['E_MPa']),('Yield stress, MPa',d['Reh_MPa']),
                 ('RINA allowable stress, MPa',r[0]['allowable_mpa']),('BV allowable stress, MPa',r[1]['allowable_mpa'])],
                [('RINA thickness by strength, mm',d['RINA_t_strength_mm']),
                 ('RINA thickness by deflection, mm',d['RINA_t_deflection_mm']),
                 ('BV thickness by strength, mm',d['BV_t_strength_mm']),('BV minimum thickness, mm',d['BV_t_min_mm'])])
    p.heading(634,'Rule editions and assumptions')
    notes = [
        'RINA RES27 (2025), Part B, Chapters 2, 3 and 5. BV NR600 (March 2026), Ch. 1–4, and NR546 (November 2022), Sec. 10.',
        'IRS-G-DES-12 (2024), §3.3.2.1, Tables 3.3.2.1(a–b).',
        *_source_notes(c,include_terms=False),
        'Verify service limits and station data. Local quasi-static analysis excludes impact, joint flexibility and long-term creep.'
    ]
    for i,s in enumerate(notes):
        p.label(36,659+18*i,s,9,limit=521)
    return p


def _iso(c, project='', project_date=''):
    a=c['inputs']
    iso=c['iso']
    unit = _Pressure(a)
    p=_Page('ISO reference pressure','ISO 12215-5:2019, corrected 2024-03    /    Motor monohull plating',
            project=project,project_date=project_date)
    p.items(125,[(f'Pressure, {unit.unit}',unit(iso['pressure_kpa'])), ('Panel',a['zone'].capitalize()),
                 ('Design category',a.get('iso_category','—')), ('Duty',str(a.get('iso_duty','—')).capitalize())])
    p.heading(204,'Reference inputs','Blank ISO speed defaults to the service speed.')
    declared=a.get('iso_speed_kn')
    d=iso['details']
    effective=d.get('ISO_speed_kn',a.get('speed_kn') if declared in (None,'') else declared)
    tie=_iso_tie(d,a['zone'])
    p.pairs(230,[('Max. loaded mass, kg',a.get('iso_mass_kg')),('Chine beam at 0.4 LWL, m',a.get('iso_chine_m')),
                 ('Deadrise at 0.4 LWL, °',a.get('iso_beta_deg')),('Max. loaded speed, kn',_entered(effective))],
                [('Max. canoe body depth, m',a.get('iso_tc_m')),
                 ('Side centre above WL, m',d.get('ISO_ZQ_m',a.get('iso_zq_m'))),
                 ('Chine ZC relative to WL, m',d.get('ISO_ZC_m',a.get('iso_zc_m'))),
                 ('Service speed, kn',_entered(a.get('speed_kn')))])
    p.heading(320,'Common-pressure comparison','RINA and BV formulas using the ISO reference load')
    cross=c['rules'][:2] if a['pressure_mode']=='iso' else c.get('iso_cross')
    if cross:
        p.rect(36,331,523,24,_LIGHT)
        columns=[(45,'Method','left'),(229,f'p ({unit.unit})','right'),(328,'Required (mm)','right'),
                 (422,'Margin (mm)','right'),(549,'Governing','right')]
        for x,title,align in columns:
            p.label(x,343,title,8.4,True,_SOFT,align)
        for i,row in enumerate(cross[:2]):
            y=371+28*i
            cells=[row['name'], unit(row['pressure_kpa']), _compared(row['thickness_mm'],a['thickness_mm']),
                   _num(row['margin_mm'],3,True), row['governing'].capitalize()]
            for j,((x,_,align),value) in enumerate(zip(columns,cells)):
                p.label(x,y,value,9.3,j in (0,2),_INK,align,limit=(105,70,91,86,118)[j])
            p.line(36,y+14,559,y+14)
    else:
        p.label(36,350,'ISO reference load only. No common-pressure thickness comparison was supplied.',9)
    p.label(36,435,'The ISO calculation supplies only a reference load. It does not size or certify PE100 plating.',9.2,True,limit=521)
    p.label(36,454,'Non-reinforced plastic material is in scope only below 6 m hull length. Check mass, duty and category.',9,False,_SOFT,limit=521)
    p.heading(484,'Pressure calculation','The ZIP export includes the intermediate values in iso.csv.')
    p.pairs(507,[('Craft mode',d.get('ISO_craft')),('Planing threshold, kn',_compared(d.get('ISO_threshold_kn'),effective)),
                 ('Deadrise used, °',d.get('ISO_beta_used_deg')),('Reference height ZSDT, m',d.get('ISO_ZSDT_m')),
                 ('Panel area, m²',d.get('ISO_area_m2'))],
                [('Category factor kDC',d.get('ISO_kDC')),('Dynamic factor kDYN1',d.get('ISO_kDYN1')),
                 ('Corrected factor kDYN2',d.get('ISO_kDYN2')),('Dynamic factor kDYN',d.get('ISO_kDYN')),
                 ('Pressure branch','Equal pressures' if tie else d.get('ISO_governing'))],step=17)
    p.rect(36,594,523,22,_LIGHT)
    p.label(45,605,'Mode comparison',8.5,True,_SOFT)
    p.label(400,605,'Displacement',8.5,True,_SOFT,'right')
    p.label(549,605,'Planing',8.5,True,_SOFT,'right')
    rows=[('Station factor kL','ISO_kL_D','ISO_kL_P'),('Area factor kAR','ISO_kAR_D','ISO_kAR_P'),
          ('Bottom minimum, kPa','ISO_PBMD_min_kPa','ISO_PBMP_min_kPa'),
          ('Bottom pressure, kPa','ISO_PBMD_kPa','ISO_PBMP_kPa'),
          ('Side minimum, kPa','ISO_PSMD_min_kPa','ISO_PSMP_min_kPa'),
          ('Side pressure, kPa','ISO_PSMD_kPa','ISO_PSMP_kPa')]
    for i,(name,displacement,planing) in enumerate(rows):
        y=628+18*i
        emphasis=i==(3 if a['zone']=='bottom' else 5)
        compare = unit if name.endswith(', kPa') else _compared
        p.label(45,y,name.replace(', kPa', ', '+unit.unit),9,emphasis)
        p.label(400,y,compare(d.get(displacement),d.get(planing)),9,emphasis,_INK,'right',limit=130)
        p.label(549,y,compare(d.get(planing),d.get(displacement)),9,emphasis,_INK,'right',limit=130)
        p.line(36,y+9,559,y+9)
    selection='Equal '+a['zone']+' pressures' if tie else d.get('ISO_selection','Reference pressure')
    p.label(36,748,selection+'   /   '+unit.label(iso['pressure_kpa']),10,True,limit=521)
    p.label(36,769,'Station is measured from the aft end of the waterline. A dash means unavailable or inapplicable.',9,False,_SOFT)
    return p


def _warnings(c):
    notes=list(c.get('warnings',[]))
    for note in (c.get('iso') or {}).get('warnings',[]):
        if note not in notes:
            notes.append(note)
    return notes


def _review(pages,c, project='', project_date=''):
    """Explain the station calculation and paginate long operating warnings."""
    d=c['details']
    notes=_warnings(c)
    if c['rules'][2]['thickness_mm'] is None:
        notes.append('IRS requires an exact table entry at 6–24 m in 3 m steps and 10–45 kn in 5 kn steps.')
    notes=notes or ['No automatic warning for the selected mode. Verify service limits and material data.']
    if d.get('RINA_p_kPa') is not None or d.get('BV_p_kPa') is not None:
        q=_Page('Pressure model review','Station estimates use the vessel inputs on page 2. A dash indicates missing or unused data.',
                project=project,project_date=project_date)
        pages.append(q)
        q.heading(138,'RINA and Bureau Veritas','Intermediate values for the local pressure estimates')
        q.pairs(166,[
            ('RINA minimum acceleration, g',d.get('RINA_aCG_min_g')),
            ('RINA acceleration used, g',d.get('RINA_aCG_g')),
            ('RINA effective block coefficient',d.get('RINA_CB')),
            ('RINA midship S, m',d.get('RINA_S_mid_m')),
            ('RINA forward S, m',d.get('RINA_S_fore_m')),
            ('RINA midship pressure, kPa',d.get('RINA_p_mid_kPa')),
            ('RINA forward pressure, kPa',d.get('RINA_p_fore_kPa')),
            ('RINA forward weight',d.get('RINA_fore_weight')),
            ('RINA station pressure, kPa',d.get('RINA_p_kPa')),
        ],[
            ('BV reference length, m',d.get('BV_Lw_m')),
            ('BV midship h1, m',d.get('BV_h1_mid_m')),
            ('BV forward h1, m',d.get('BV_h1_fore_m')),
            ('BV station h1, m',d.get('BV_h1_m')),
            ('BV side wave term, kPa',d.get('BV_side_wave_kPa')),
            ('BV side roll term, kPa',d.get('BV_side_roll_kPa')),
            ('BV side floor, kPa',d.get('BV_Pdmin_kPa')),
            ('BV side governing term',d.get('BV_side_governing')),
            ('BV station pressure, kPa',d.get('BV_p_kPa')),
        ],step=20,pressure=_Pressure(c['inputs']))
        q.label(36,363,'The side terms are shown for traceability. The selected zone determines the pressure used.',9,False,_SOFT)
        q.heading(398,'Checks for this case')
        y=426
    else:
        q=_Page('Case review','Review these operating and model limitations before interpreting the results.',
                project=project,project_date=project_date)
        pages.append(q)
        y=138
    for note in notes:
        lines=_wrap(note)
        if not lines:
            continue
        if y+14.5*min(len(lines)-1,43)>779:
            q=_Page('Case review','Review these operating and model limitations before interpreting the results.',
                    project=project,project_date=project_date)
            pages.append(q)
            y=138
        q.rect(36,y-2,4,4,_INK)
        for line in lines:
            if y>779:
                q=_Page('Case review','Continued from the preceding page.',project=project,project_date=project_date)
                pages.append(q)
                y=138
            q.label(49,y,line,9)
            y+=14.5
        y+=8


def _report_pages(c, *, project='', project_date=''):
    pages=[_comparison(c,project,project_date),_basis(c,project,project_date)]
    if c.get('iso') and c['inputs']['pressure_mode'] in ('all','iso'):
        pages.append(_iso(c,project,project_date))
    _review(pages,c,project,project_date)
    return pages


def _check_pressures(c):
    """Keep distinct the native class loads and the common ISO comparison."""
    try:
        mode = c['inputs']['pressure_mode']
        expected = {'both':('rina','bv'), 'all':('rina','bv','iso')}.get(mode,(mode,))
        loads = {r['id']:r['pressure_kpa'] for r in c['loads']}
        if (len(loads)!=len(c['loads']) or set(loads)!=set(expected)
                or not all(0 < p < float('inf') for p in loads.values())):
            raise ValueError('The selected pressure sources and loads do not agree.')
        def verify(a,b):
            if not isclose(float(a),float(b),rel_tol=1.e-9):
                raise ValueError('The sizing pressures do not agree with the saved load cases.')
        if mode=='manual':
            verify(loads['manual'],c['inputs']['pressure_kpa'])
        for key in ('rina','bv','tl','lr'):
            if key in loads:
                verify(loads[key],c['empirical'][key])
                if key in ('tl','lr'):
                    verify(loads[key],c['details'][key.upper()+'_p_kPa'])
        if mode=='lr':
            d = c['details']
            if d.get('LR_edition') != '2026-07':
                raise ValueError('Recalculate this LR case with the July 2026 module before export.')
            verify(d['LR_PBP_kPa'],d['LR_PSP_kPa'])
            verify(d['LR_delta_f'],1.)
            verify(d['LR_PBP_kPa'],d['LR_Ps_kPa']*d['LR_delta_f']*d['LR_Hf']*d['LR_omega'])
            verify(loads['lr'],d['LR_PBP_kPa'])
        verify(c['rules'][0]['pressure_kpa'],loads[expected[0]])
        verify(c['rules'][1]['pressure_kpa'],loads['bv'] if 'bv' in loads else loads[expected[0]])
        if 'iso' in loads:
            verify(loads['iso'],c['iso']['pressure_kpa'])
        for row in c.get('iso_cross',[]):
            verify(row['pressure_kpa'],loads['iso'])
    except (IndexError, KeyError, TypeError, OverflowError) as exc:
        raise ValueError('The saved pressure calculation is incomplete.') from exc


def _identity(calculation,project,project_date):
    """Re-exporting calculation.json retains its identity unless explicitly replaced."""
    if project is None:
        project=calculation.get('project','')
    if project_date is None:
        project_date=calculation.get('project_date','')
    return _project_name(project),_project_date(project_date)


def render_report(calculation, *, project=None, project_date=None) -> bytes:
    """Render a panel_rules.preview result as a self-contained portrait A4 PDF."""
    project,project_date=_identity(calculation,project,project_date)
    _check_pressures(calculation)
    # Use the same Matplotlib installation as the existing numerical modules.
    with _PDF_LOCK:
        import matplotlib
        from matplotlib.backends.backend_pdf import PdfPages
        stream=io.BytesIO()
        meta=_metadata(_BRAND+' · Class Rules'+(' · '+project if project else ''), project_date)
        with matplotlib.rc_context({'pdf.fonttype':42,'text.usetex':False,'savefig.bbox':None}):
            with PdfPages(stream,metadata=meta) as pdf:
                pages=_report_pages(calculation,project=project,project_date=project_date)
                for number,page in enumerate(pages,1):
                    page.save(pdf,number,len(pages))
        return stream.getvalue()


def export_bundle(calculation, *, project=None, project_date=None):
    """Return a self-contained rule report ZIP for a panel_rules.preview result."""
    c=dict(calculation,notice=NOTICE)
    project,project_date=_identity(c,project,project_date)
    c.pop('project',None)
    c.pop('project_date',None)
    if project:
        c['project']=project
    if project_date:
        c['project_date']=project_date
    raw=json.dumps(c,ensure_ascii=False,allow_nan=False,indent=2).encode('utf-8')
    buffer=io.BytesIO()
    with zipfile.ZipFile(buffer,'w',zipfile.ZIP_DEFLATED) as z:
        z.writestr('NOTICE.txt', NOTICE+'\n')
        z.writestr('report_metadata.json',json.dumps(
            dict(software=_BRAND,credit=_CREDIT,scope=_SCOPE,notice=NOTICE,
                 project=project,project_date=project_date,
                 pressure_unit=_Pressure(c['inputs']).code,stored_pressure_unit='kPa',
                 pressure_mode=c['inputs']['pressure_mode'],lr_edition=c['details'].get('LR_edition')),ensure_ascii=False,indent=2))
        z.writestr('rule_report.pdf',render_report(c,project=project,project_date=project_date))
        z.writestr('calculation.json',raw)
        z.writestr('inputs.csv',_csv([c['inputs']]))
        z.writestr('rules.csv',_csv(c['rules']))
        z.writestr('loads.csv',_csv(c['loads']))
        z.writestr('details.csv',_csv([c['details']]))
        z.writestr('warnings.csv',_csv([{'warning':s} for s in _warnings(c)],['warning']))
        if c.get('iso'):
            z.writestr('iso.csv',_csv([dict(c['iso']['details'],pressure_kpa=c['iso']['pressure_kpa'])]))
        if c.get('iso_cross'):
            z.writestr('iso_cross.csv',_csv(c['iso_cross']))
    return buffer.getvalue()
