"""Verification shown in the application: recompute the solver checks on this computer.

python verification.py [--quick] [--out DIR]

Every reference value is a closed-form solution, a published table, a measurement or
the output of another solver. None of them is a result of this code.

1. Seven numerical checks of verify.py (see VERIFICATION.md).
2. Linear centre deflection of uniformly loaded rectangular plates, Timoshenko and
   Woinowsky-Krieger, Theory of Plates and Shells (1959), Table 35 (all edges built
   in) and Table 8 (simply supported).
3. Large centre deflection of a clamped plate with b/a = 1.5, Levy and Greenman
   (1942), NACA TN-853, Table 6 (nu = 0.316).
4. Descriptive comparisons that carry no pass criterion: PE100 coupon readings of
   Yan et al. (2025) and the short-term modulus ratio against the tensile moduli of
   Shahin et al. (2020) and Ryu et al. (2024).
5. Stored only: twelve study cases solved with CalculiX 2.24, Abaqus/Standard 2025 and
   Simcenter Nastran 2612.

Research use only. Results may contain errors. Do not use for production or construction.
"""
import argparse
import json
import math
import os
import platform
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

for _name in ('OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'OMP_NUM_THREADS'):
    os.environ[_name] = '1'

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
STORE = ROOT / 'reference' / 'verification'
STORED = STORE / 'stored.json'
EXTERNAL = STORE / 'external.json'
NOTICE = 'Research use only. Results may contain errors. Do not use for production or construction.'
SCOPE = ('These checks test the numerical solver against independent solutions. '
         'They are not an experimental validation of a panel, a weld or a hull.')

# key in verify.run, case, reference, measured quantity, result field, unit, limit, strict (<) or inclusive (<=)
NUMERICAL = (
    ('patch', 'Uniform compression of a prism', 'Closed-form solution',
     'Largest displacement error', 'max_abs_u_error_mm', 'mm', 1e-10, True),
    ('LIN', 'Clamped panel, linear', 'CalculiX 2.20, stored output',
     'Largest centre deflection difference', 'max_abs_error_mm', 'mm', 1e-4, False),
    ('NL', 'Clamped panel, geometrically nonlinear', 'CalculiX 2.20, stored output',
     'Largest centre deflection difference', 'max_abs_error_mm', 'mm', 1e-4, False),
    ('bending', 'Stress recovery under prescribed bending', 'Closed-form stress field',
     'Largest stress error', 'max_abs_error_MPa', 'MPa', 1e-9, True),
    ('rotation', 'Rigid rotation, NL and QLV', 'Zero stress and frame indifference',
     'Largest stress error', 'max_abs_error_MPa', 'MPa', 1e-9, True),
    ('qlv_integration', 'QLV relaxation integral', 'Independent numerical quadrature',
     'Largest stress difference', 'max_abs_error_vs_quadrature_MPa', 'MPa', 1e-4, False),
    ('qlv_creep', 'QLV creep of a prism', 'Independent scalar history sum',
     'Largest displacement error', 'max_abs_u_error_mm', 'mm', 1e-7, True),
)
PLATE = {  # alpha in w = alpha q b^4 / D, b the short side
    'clamped': {1.0: 0.00126, 1.2: 0.00172, 1.5: 0.00220},
    'simple': {1.0: 0.00406, 1.2: 0.00564, 1.5: 0.00772},
}
PLATE_NAME = {'clamped': 'All edges clamped', 'simple': 'All edges simply supported'}
PLATE_SOURCE = {'clamped': 'Timoshenko and Woinowsky-Krieger (1959), Table 35',
                'simple': 'Timoshenko and Woinowsky-Krieger (1959), Table 8'}
# Levy and Greenman (1942), Table 6: P = p a^4 / (E h^4) with a the short side, w/h at the centre.
LEVY = ((4.93, .1143), (10.0, .2283), (21.4, .4508), (35.6, .6654), (53.2, .864),
        (74.5, 1.066), (104., 1.263), (137., 1.441), (178., 1.632), (282., 1.972))
LEVY_SOURCE = 'Levy and Greenman (1942), NACA TN-853, Table 6'
SHAHIN_E = {23: 1002., 40: 746., 60: 490., 80: 268.}
RYU_E = {25: 1320., 40: 1120., 55: 910., 65: 660., 75: 530.}
TOLERANCE_PCT = 2.0
COUPON = (('fit_5s', '5 s ramp to 1–4 % strain, used for fitting'),
          ('holdout_5s', '5 s ramp to 1.5 % strain, held out'),
          ('holdout_120s', '120 s ramp to 4 % strain, held out'))


def _levy_points(quick):
    return LEVY[1::4] if quick else LEVY


def total_steps(quick=False):
    """Solver runs reported to the progress callback."""
    return len(NUMERICAL) + sum(map(len, PLATE.values())) + len(_levy_points(quick))


def _row(case, reference_label, quantity, value, unit, *, reference=None, difference_pct=None,
         limit=None, limit_kind=None, passed=None):
    number = lambda x: None if x is None else float(x)      # plain types only, so that the record is valid JSON
    return dict(case=case, source=reference_label, quantity=quantity, reference=number(reference),
                value=float(value), unit=unit, difference_pct=number(difference_pct), limit=number(limit),
                limit_kind=limit_kind, passed=None if passed is None else bool(passed))


def numerical_rows(raw):
    """Rows for the seven numerical checks from the record written by verify.run."""
    rows = []
    for key, case, reference, quantity, field, unit, limit, strict in NUMERICAL:
        value = float(raw[key][field])
        passed = value < limit if strict else value <= limit
        if passed != bool(raw[key]['passed']) and key not in ('patch',):
            # The patch test also screens the load and the residual, so only it may disagree.
            raise ArithmeticError('Verification record is inconsistent for ' + key)
        rows.append(_row(case, reference, quantity, value, unit, limit=limit, limit_kind='abs',
                         passed=bool(raw[key]['passed'])))
    return rows


def coupon_rows(raw):
    rows = []
    for key, label in COUPON:
        stats = raw['yan23_data'][key]
        rows.append(_row(label, 'Yan et al. (2025), digitised coupon readings',
                         f"Mean absolute error over {stats['n_points']} readings",
                         float(stats['MAE_MPa']), 'MPa', difference_pct=float(stats['MAPE_pct'])))
    return rows


def plate_rows(quick=False, step=None, tmp=None):
    import engine
    E, nu, p, t = 950., .45, 10., 10.
    D = E * t**3 / (12 * (1 - nu**2))
    mesh = 3 if quick else 4
    rows = []
    for support, table in PLATE.items():
        for ratio, alpha in table.items():
            s = round(600 / ratio)
            label = f'{PLATE_NAME[support]}, 600 × {s} × {t:g} mm, M{mesh}'
            if step:
                step('Plate theory · ' + label)
            info = engine.compute(s, t, p, mesh, 'LIN', 1, Path(tmp) / f'{support}{s}',
                                  material=dict(fem_support=support))
            ref = alpha * p * 1e-3 * s**4 / D
            diff = 100 * (info['w_mid_mm'] / ref - 1)
            rows.append(_row(label, PLATE_SOURCE[support], 'Centre deflection', float(info['w_mid_mm']), 'mm',
                             reference=ref, difference_pct=diff, limit=TOLERANCE_PCT, limit_kind='pct',
                             passed=abs(diff) <= TOLERANCE_PCT))
    return rows


def levy_rows(quick=False, step=None, tmp=None):
    import engine
    E, nu, a, h = 950., .316, 400., 4.
    rows = []
    for P, ref in _levy_points(quick):
        p_kpa = P * E * h**4 / a**4 * 1000.
        label = f'P = {P:g}  ({p_kpa:.3g} kPa)'
        if step:
            step('Large deflection · ' + label)
        info = engine.compute(a, h, p_kpa, 4, 'NL', 10, Path(tmp) / f'P{P}', 600.,
                              material=dict(fem_E_mpa=E, fem_nu=nu))
        fem = info['w_mid_mm'] / h
        diff = 100 * (fem / ref - 1)
        row = _row(label, LEVY_SOURCE, 'Centre deflection / thickness', float(fem), 'w/h', reference=ref,
                   difference_pct=diff, limit=TOLERANCE_PCT, limit_kind='pct', passed=abs(diff) <= TOLERANCE_PCT)
        row['load'] = P
        rows.append(row)
    return rows


def temperature_rows():
    import engine
    rows = []
    for name, source, data, base in (('Shahin et al. (2020), 10 mm/min', 'Shahin et al. (2020), Table 1', SHAHIN_E, 23),
                                     ('Ryu et al. (2024), 50 mm/min', 'Ryu et al. (2024), Table 1', RYU_E, 25)):
        for T, E in data.items():
            if T == base:
                continue
            measured = E / data[base]
            model = engine.temperature_factor(T) / engine.temperature_factor(base)
            rows.append(_row(f'{name} · {T} °C', source, f'E({T} °C) / E({base} °C)', float(model), '–',
                             reference=measured, difference_pct=100 * (model / measured - 1)))
    return rows


def environment():
    import numpy, scipy
    return dict(python=platform.python_version(), numpy=numpy.__version__, scipy=scipy.__version__,
                system=platform.system(), machine=platform.machine())


def summarise(groups):
    judged = [r for g in groups if g['kind'] == 'criterion' for r in g['rows']]
    return dict(criteria=len(judged), within=sum(bool(r['passed']) for r in judged),
                descriptive=sum(len(g['rows']) for g in groups if g['kind'] != 'criterion'))


def run(out, *, quick=False, progress=None):
    """Recompute every check that needs no other program. Returns the record and writes verification.json."""
    from version import VERSION
    import verify
    out = Path(out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    total, done = total_steps(quick), 0
    started = time.perf_counter()

    def report(label, finished=False):
        if progress:
            progress(done, total, label, finished)

    def before(label):
        report(label)

    def after_numeric(index, count, label, passed):
        nonlocal done
        done = index
        report('Numerical checks · ' + label)

    report('Numerical checks · starting')
    raw = verify.run(ROOT, out / 'numerical', progress=after_numeric)
    solved = []

    def step(label):
        nonlocal done
        if solved:
            done += 1
        solved.append(label)
        report(label)

    plates = plate_rows(quick, step, out / 'plates')
    levy = levy_rows(quick, step, out / 'levy')
    done = total
    groups = [
        dict(id='numerical', kind='criterion', title='Numerical checks',
             note='Seven checks of the element formulation, the nonlinear solver and the time integration. '
                  'The criteria are fixed in VERIFICATION.md.', rows=numerical_rows(raw)),
        dict(id='plates', kind='criterion', title='Linear plate theory',
             note='LIN, E = 950 MPa, ν = 0.45, 10 kPa. The tabulated coefficients assume a thin plate, '
                  'so a solid model is expected to deflect slightly more where shear matters.',
             rows=plates),
        dict(id='levy', kind='criterion', title='Large deflection of a clamped plate',
             note='NL, 600 × 400 × 4 mm, ν = 0.316, mesh M4, follower pressure. '
                  'P = p a⁴ / (E h⁴) with a the short side.', rows=levy),
        dict(id='coupon', kind='descriptive', title='Material law against PE100 coupon readings',
             note='Descriptive errors of the fixed QLV coefficients at 23 °C. No pass criterion. '
                  'The percentage is the mean absolute percentage error.', rows=coupon_rows(raw)),
        dict(id='temperature', kind='descriptive', title='Temperature factor against tensile moduli',
             note='Short-term modulus ratio of the model against tensile tests. A plausibility check, '
                  'not a pass criterion.', rows=temperature_rows()),
    ]
    summary = summarise(groups)
    record = dict(software='HDPE Scantling', version=VERSION, mode='quick' if quick else 'full',
                  computed_utc=datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
                  seconds=round(time.perf_counter() - started, 1), environment=environment(),
                  groups=groups, summary=summary, passed=summary['within'] == summary['criteria'],
                  structural_panel_validation='NOT_ESTABLISHED', notice=NOTICE, scope=SCOPE)
    check_record(record)
    (out / 'verification.json').write_text(json.dumps(record, indent=1, allow_nan=False, ensure_ascii=False),
                                           encoding='utf-8')
    report('Verification complete', True)
    return record


def check_record(record):
    """Reject a damaged or hand-edited record before it is shown."""
    if not isinstance(record, dict) or not isinstance(record.get('groups'), list) or not record['groups']:
        raise ValueError('The verification record is unreadable.')
    for group in record['groups']:
        if group.get('kind') not in ('criterion', 'descriptive') or not group.get('rows'):
            raise ValueError('The verification record is incomplete.')
        for row in group['rows']:
            if not isinstance(row.get('value'), (int, float)) or not math.isfinite(row['value']):
                raise ValueError('The verification record holds a non-numeric value.')
            if group['kind'] == 'criterion' and type(row.get('passed')) is not bool:
                raise ValueError('The verification record lacks a pass flag.')
    summary = summarise(record['groups'])
    if record.get('summary') != summary or record.get('passed') != (summary['within'] == summary['criteria']):
        raise ValueError('The verification summary does not match its rows.')
    return record


_SUPERSCRIPT = str.maketrans('-0123456789', '⁻⁰¹²³⁴⁵⁶⁷⁸⁹')


def _power(value):
    exponent = round(math.log10(value))
    if not math.isclose(value, 10.0**exponent, rel_tol=1e-12):
        return f'{value:g}'
    return '10' + str(exponent).translate(_SUPERSCRIPT)


def annotate(record):
    """Add the criterion of every judged row as text, so that the page states it exactly."""
    for group in record['groups']:
        for index, row in enumerate(group['rows']):
            if group['kind'] != 'criterion':
                row['criterion'] = None
            elif row['limit_kind'] == 'pct':
                row['criterion'] = f"within ± {row['limit']:g} %"
            elif row['limit_kind'] == 'abs_diff':
                row['criterion'] = f"difference ≤ {_power(row['limit'])} {row['unit']}"
            else:
                strict = NUMERICAL[index][7] if group['id'] == 'numerical' else False
                row['criterion'] = f"{'<' if strict else '≤'} {_power(row['limit'])} {row['unit']}"
    return record


def _load(path):
    return annotate(check_record(json.loads(Path(path).read_text(encoding='utf-8'))))


def stored():
    """The record computed for this release, with the stored comparisons against other solvers."""
    record = _load(STORED)
    record['external'] = _load(EXTERNAL)
    return record


def table(record):
    """Flat rows for a CSV download."""
    rows = []
    for group in list(record['groups']) + list(record.get('external', {}).get('groups', [])):
        for row in group['rows']:
            rows.append(dict(group=group['title'], case=row['case'], quantity=row['quantity'],
                             reference=row['reference'], value=row['value'], unit=row['unit'],
                             difference_pct=row['difference_pct'], limit=row['limit'],
                             limit_kind=row['limit_kind'], passed=row['passed'], source=row['source']))
    return rows


def worker(folder, quick=False):
    """Run in a child process and publish progress the same way as a panel solve."""
    from custom_run import writej
    folder = Path(folder)

    def progress(done, total, label, finished):
        writej(folder / 'status.json', dict(status='done' if finished else 'running', message=label,
                                            completed=done, total=total))
        print(label, flush=True)
    try:
        return run(folder, quick=quick, progress=progress)
    except Exception as exc:
        writej(folder / 'status.json', dict(status='failed', message='Verification stopped. ' + (str(exc) or type(exc).__name__)[:260]))
        raise


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    cli.add_argument('--quick', action='store_true', help='M3 plates and three Levy load levels')
    cli.add_argument('--out', type=Path, default=ROOT / 'panel_runs' / 'verification')
    args = cli.parse_args(argv)
    print(NOTICE)
    record = run(args.out, quick=args.quick, progress=lambda d, t, label, f: print(f'[{d}/{t}] {label}', flush=True))
    for group in record['groups']:
        print('\n' + group['title'])
        for row in group['rows']:
            flag = '' if row['passed'] is None else ('  within' if row['passed'] else '  OUTSIDE')
            diff = '' if row['difference_pct'] is None else f"  {row['difference_pct']:+.2f} %"
            print(f"  {row['case']}: {row['value']:.6g} {row['unit']}{diff}{flag}")
    s = record['summary']
    print(f"\n{s['within']} of {s['criteria']} criteria met in {record['seconds']} s. Record: {args.out / 'verification.json'}")
    return 0 if record['passed'] else 2


if __name__ == '__main__':
    sys.exit(main())
