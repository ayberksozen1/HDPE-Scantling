"""Independent plate-theory and material benchmarks for the panel solver.

python benchmarks.py [--quick] [--out BENCHMARKS]

Writes benchmarks.csv and BENCHMARKS.md. The reference values are published
solutions and measurements, not results of this code:

1. Linear centre deflection of uniformly loaded rectangular plates,
   Timoshenko & Woinowsky-Krieger, Theory of Plates and Shells (1959):
   Table 35 (all edges built in) and Table 8 (simply supported).
2. Large-deflection centre deflection of a clamped plate with b/a = 1.5,
   Levy & Greenman (1942), NACA TN-853, Table 6 (nu = 0.316).
3. Short-term modulus ratio versus temperature used by engine.temperature_factor,
   compared with tensile moduli of Shahin et al. (2020) Table 1 (10 mm/min) and
   Ryu et al. (2024) Table 1 (50 mm/min).
Research use only. Results may contain errors. Do not use for production or construction.
"""
import argparse
import csv
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import engine

PLATE = {  # alpha in w = alpha q b^4 / D, b the short side
    'clamped': {1.0: 0.00126, 1.2: 0.00172, 1.5: 0.00220},
    'simple': {1.0: 0.00406, 1.2: 0.00564, 1.5: 0.00772},
}
# Levy & Greenman (1942) Table 6, P = p a^4 / (E h^4), a short side, w/h at centre.
LEVY = ((4.93, .1143), (10.0, .2283), (21.4, .4508), (35.6, .6654), (53.2, .864),
        (74.5, 1.066), (104., 1.263), (137., 1.441), (178., 1.632), (282., 1.972))
SHAHIN_E = {23: 1002., 40: 746., 60: 490., 80: 268.}
RYU_E = {25: 1320., 40: 1120., 55: 910., 65: 660., 75: 530.}
TOLERANCE_PCT = {'plate': 2.0, 'levy': 2.0}


def plate_rows(quick=False):
    rows = []
    E, nu, p, t = 950., .45, 10., 10.
    D = E * t**3 / (12 * (1 - nu**2))
    mesh = 3 if quick else 4
    with tempfile.TemporaryDirectory() as tmp:
        for support, table in PLATE.items():
            for ratio, alpha in table.items():
                s = round(600 / ratio)
                info = engine.compute(s, t, p, mesh, 'LIN', 1, Path(tmp) / f'{support}{s}',
                                      material=dict(fem_support=support))
                ref = alpha * p * 1e-3 * s**4 / D
                rows.append(dict(benchmark='plate_' + support, parameter=f'b/a={ratio}', mesh=f'M{mesh}',
                                 reference=ref, fem=info['w_mid_mm'], unit='mm',
                                 difference_pct=100 * (info['w_mid_mm'] / ref - 1),
                                 source='Timoshenko & Woinowsky-Krieger 1959, Tables 35 and 8'))
    return rows


def levy_rows(quick=False):
    rows = []
    E, nu, a, h = 950., .316, 400., 4.
    points = LEVY[1::4] if quick else LEVY
    with tempfile.TemporaryDirectory() as tmp:
        for P, ref in points:
            p_kpa = P * E * h**4 / a**4 * 1000.
            info = engine.compute(a, h, p_kpa, 4, 'NL', 10, Path(tmp) / f'P{P}', 600.,
                                  material=dict(fem_E_mpa=E, fem_nu=nu))
            fem = info['w_mid_mm'] / h
            rows.append(dict(benchmark='levy_1942_clamped_1.5', parameter=f'P={P:g}', mesh='M4',
                             reference=ref, fem=fem, unit='w/h', difference_pct=100 * (fem / ref - 1),
                             source='Levy & Greenman 1942, NACA TN-853, Table 6'))
    return rows


def temperature_rows():
    rows = []
    for name, data, base in (('shahin_2020_tensile', SHAHIN_E, 23), ('ryu_2024_tensile', RYU_E, 25)):
        for T, E in data.items():
            measured = E / data[base]
            model = engine.temperature_factor(T) / engine.temperature_factor(base)
            rows.append(dict(benchmark=name, parameter=f'T={T} C', mesh='', reference=measured, fem=model,
                             unit=f'E(T)/E({base} C)', difference_pct=100 * (model / measured - 1),
                             source='Shahin et al. 2020 Table 1' if 'shahin' in name else 'Ryu et al. 2024 Table 1'))
    return rows


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    cli.add_argument('--quick', action='store_true', help='M3 plates and three Levy points')
    cli.add_argument('--out', default='BENCHMARKS')
    args = cli.parse_args(argv)
    out = ROOT / args.out
    out.mkdir(exist_ok=True)
    rows = plate_rows(args.quick) + levy_rows(args.quick) + temperature_rows()
    with (out / 'benchmarks.csv').open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    failed = [r for r in rows if r['benchmark'].startswith(('plate', 'levy'))
              and abs(r['difference_pct']) > TOLERANCE_PCT['levy' if 'levy' in r['benchmark'] else 'plate']]
    lines = ['# Solver benchmarks', '', 'Research use only. Results may contain errors. Do not use for production or construction.',
             '', '| Benchmark | Case | Mesh | Reference | FEM / model | Unit | Difference % |', '|---|---|---|---|---|---|---|']
    for r in rows:
        lines.append(f"| {r['benchmark']} | {r['parameter']} | {r['mesh']} | {r['reference']:.4g} | {r['fem']:.4g} | {r['unit']} | {r['difference_pct']:+.2f} |")
    lines += ['', f"Plate and Levy cases outside ±{TOLERANCE_PCT['plate']:g}%: {len(failed)}.",
              'Temperature rows compare the short-term modulus ratio of the model with tensile tests. They are a plausibility check, not a pass criterion.']
    (out / 'BENCHMARKS.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print('\n'.join(lines))
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
