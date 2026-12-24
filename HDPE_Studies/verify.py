"""Recompute solver checks. This is not experimental panel validation."""
import csv
import json
import math
import os
import re
import sys
from pathlib import Path

for var in ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS'):
    os.environ[var] = '1'

import numpy as np
from scipy.integrate import quad

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT/'fe'))
import fem
import law
import panel
from fast_panel import banded


def _patch(out=None):
    """Unconfined uniform compression. Symmetry planes remove only rigid motions."""
    E, nu, pkPa = 950., .45, 14.
    axes = [np.array([0., .41*x, x]) for x in (8., 6., 3.)]
    b = fem.Body(axes, law.StVK(E, nu))
    b.fixed[:] = (b.tags == 0)
    b.prepare()
    u = np.zeros(b.ndof)
    _, K, *_ = b.solvefe(u, b.mat.prior(b.state, 1.))
    g, _, force, _ = panel.Top(b).apply(u, pkPa, False)
    u[b.fid] = banded(K.tocsc(), -g[b.fid])
    exact = b.X * np.array([nu, nu, -1.]) * (pkPa * .001 / E)
    err = float(np.max(np.abs(u.reshape(-1, 3) - exact)))
    load_err = float(abs(force - pkPa * .001 * 8 * 6))
    residual = float(np.max(np.abs(K @ u[b.fid] + g[b.fid])))
    if out is not None:
        columns = ('x_mm','y_mm','z_mm','ux_fe_mm','uy_fe_mm','uz_fe_mm',
                   'ux_exact_mm','uy_exact_mm','uz_exact_mm')
        with (out / 'patch.csv').open('w', encoding='utf-8', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(columns)
            writer.writerows(np.column_stack((b.X, u.reshape(-1, 3), exact)))
    return dict(elements=len(b.con), nodes=len(b.X), max_abs_u_error_mm=err,
                force_error_N=load_err, residual_N=residual,
                passed=err < 1e-10 and load_err < 1e-10 and residual < 1e-10)


def _ccx_readings(path):
    """Parse only declared CTR nodes, preserving the load factor for each block."""
    blocks = re.split(r'displacements .*?for set CTR and time\s+',
                      path.read_text(encoding='ascii'), flags=re.I)[1:]
    selected = {'1': 'bottom', '1913': 'mid', '3825': 'top'}
    readings = {}
    for block in blocks:
        factor = float(block.split()[0])
        if not 0. < factor <= 1. or factor in readings:
            raise ValueError(f'Invalid or duplicate load factor in {path}')
        values = {}
        for line in block.splitlines()[1:]:
            fields = line.split()
            if len(fields) != 4 or fields[0] not in selected:
                continue
            location, w = selected[fields[0]], -float(fields[3])
            if location in values or not math.isfinite(w) or w <= 0:
                raise ValueError(f'Invalid CTR displacement in {path}')
            values[location] = w
        if set(values) != set(selected.values()):
            raise ValueError(f'Missing CTR node in {path}')
        readings[factor] = values
    if 1. not in readings:
        raise ValueError(f'No final CTR block at load factor 1 in {path}')
    return readings


def _ccx_mid(path):
    return _ccx_readings(path)[1.]['mid']


def _crosscheck(root, out, kind, name, steps):
    from engine import compute
    readings = _ccx_readings(root/'reference'/'ccx'/(name+'.dat'))
    expected = {1.} if kind == 'LIN' else {.25, .5, .75, 1.}
    if set(readings) != expected:
        raise ValueError(f'Unexpected CalculiX load factors for {kind}')
    directory = out/kind
    directory.mkdir(exist_ok=True, parents=True)
    data = compute(400, 10.080059098016706, 14., 3, kind, steps, directory)
    with (directory/'history.csv').open(encoding='utf-8', newline='') as stream:
        history = list(csv.DictReader(stream))
    comparisons = []
    for factor, values in sorted(readings.items()):
        if factor == 1.:
            calculated = {location:float(data[f'w_{location}_mm']) for location in values}
        else:
            # Direct comparison at matched loads, without interpolation.
            match = [float(r['w_mm']) for r in history
                     if math.isclose(float(r['load']), factor*14., rel_tol=1e-10)]
            if len(match) != 1:
                raise ValueError(f'Expected one {kind} result at {factor*14.:g} kPa')
            calculated = {'mid':match[0]}
        for loc, value in calculated.items():
            err = abs(value-values[loc])
            comparisons.append(dict(load_factor=factor, position=loc, p_kPa=14.*factor,
                                    w_python_mm=value, w_ccx_reference_mm=values[loc],
                                    abs_error_mm=err, relative_error_pct=100*err/values[loc]))
    mid = next(r for r in comparisons if r['position']=='mid' and r['load_factor']==1.)
    peak = max(r['abs_error_mm'] for r in comparisons)
    return dict(reference_file=name+'.dat', **mid, comparisons=comparisons,
                max_abs_error_mm=peak, passed=all(r['abs_error_mm']<=1e-4 for r in comparisons))


def _bending():
    """Prescribe a compatible quadratic displacement and check stress recovery."""
    from engine import mesh, field
    E, nu, h, kappa = 950., .45, 10., .0005
    b = mesh(400., h, 7, 'LIN', custom=(12,8,4))
    x, _, z = b.X.T
    U = np.column_stack((kappa*(z-h/2)*x, np.zeros_like(x), -.5*kappa*x*x))
    dat = field(b, U.ravel(), h, 'LIN')
    mu = E/(2*(1+nu))
    lam = 2*mu*nu/(1-2*nu)
    e = kappa*(b.coord.reshape(-1,3)[:,2]-h/2)
    exact = np.zeros((len(e),3,3))
    exact[:,0,0], exact[:,1,1], exact[:,2,2] = (lam+2*mu)*e, lam*e, lam*e
    errors = dict(stress=float(np.max(abs(dat['sigma']-exact))),
                  von_mises=float(np.max(abs(dat['von_mises']-2*mu*np.abs(e)))),
                  bx=float(np.max(abs(dat['bx']-(lam+2*mu)*kappa*h/2))),
                  by=float(np.max(abs(dat['by']-lam*kappa*h/2))))
    return dict(n_gauss_points=len(e), errors_MPa=errors, max_abs_error_MPa=max(errors.values()),
                passed=all(v<1e-9 for v in errors.values()))


def _rotation():
    """Zero stress in rigid motion and frame indifference after preloading."""
    angle = .61
    c,s = math.cos(angle),math.sin(angle)
    R = np.array([[c,0,s],[0,1,0],[-s,0,c]])
    F = np.array([[1.01,.008,.001],[.001,.996,.005],[0,.002,.995]])
    errs = {}
    for name,mat in [('NL',law.StVK(950.,.45)), ('QLV',law.Material(.45))]:
        state = (np.zeros((1,9)), np.zeros((1,3,9)))
        def stress(A):
            return mat.response(A[None], *mat.prior(state,3.), tan=False)[0].reshape(3,3)
        errs[name+'_rigid'] = float(np.max(abs(stress(R))))
        y = mat.response(F[None], *mat.prior(state,2.),tan=False)[2]
        state = mat.commit(state,y,2.)
        errs[name+'_rotated_stress'] = float(np.max(abs(stress(R@F)-R@stress(F))))
    return dict(errors_MPa=errs,max_abs_error_MPa=max(errs.values()),
                passed=all(v<1e-9 for v in errs.values()))


def _creep(root):
    """Check the coupled QLV prism against a non-recursive, scalar history sum."""
    import solve
    from scipy.optimize import brentq
    par = json.loads((root/'fe'/'fit23.json').read_text(encoding='utf-8'))
    nu, height = .45, 3.
    b = fem.Body([np.array([0.,.41*x,x]) for x in (8.,6.,height)],law.Material(nu))
    b.fixed[:] = (b.tags == 0)
    b.prepare()
    b.case = 'compression'
    b.center = 3*b.ids[0,0,-1]+2
    b.load = panel.Top(b)
    sim = solve.Sim(b,linear_solver=banded)

    # Independent scalar convolution: assume a linear spring-response change
    # on each accepted interval and integrate the exponential kernel directly.
    def weight(t, a, z):
        return par['c_MPa'][0] + sum(c*tau*math.exp(-(t-z)/tau)*(-math.expm1(-(z-a)/tau))/(z-a)
            for c,tau in zip(par['c_MPa'][1:],par['tau_s']))
    intervals, history = [], []
    prev_t, prev_y = 0.,0.
    for time in [i*.5 for i in range(1,11)]+[10.,20.,60.,120.,300.,1000.]:
        start = len(sim.log)
        sim.advance(time,4000.*min(time/5.,1.),'ramp' if time<=5. else 'hold')
        if len(sim.log)==start or sim.log[-1]['t_s']!=time:
            raise ArithmeticError('QLV prism missed a scheduled time')
        for row in sim.log[start:]:
            t = float(row['t_s'])
            p = 4.*min(t/5.,1.)
            if t<=prev_t or not math.isclose(row['load']*.001,p,rel_tol=1e-12):
                raise ArithmeticError('Unexpected pressure history in QLV prism')
            prior = sum(dy*weight(t,a,z) for a,z,dy in intervals)
            current = weight(t,prev_t,t)
            def balance(e):
                # P33 = -p times the deformed lateral area ratio.
                return prior+(math.expm1(par['k']*e)-prev_y)*current + p*(1.-nu*e)**2
            e = brentq(balance,-.03999,0.,xtol=1e-15)
            y = math.expm1(par['k']*e)
            intervals.append((prev_t,t,y-prev_y))
            prev_t, prev_y = t,y
        reference = b.X*np.array([-nu*e,-nu*e,e])
        history.append(dict(t_s=time, p_MPa=p, w_fe_mm=float(-sim.U[b.center]),
                            w_scalar_mm=-e*height,
                            max_abs_u_error_mm=float(np.max(abs(sim.U.reshape(-1,3)-reference)))))
    peak = max(r['max_abs_u_error_mm'] for r in history)
    return dict(history=history, n_increments=len(intervals), max_abs_u_error_mm=peak,
                passed=all(r['max_abs_u_error_mm']<1e-7 for r in history))


def _integral(k, c, tau, target, ramp, t):
    """Integrate the scalar relaxation convolution, independent of FE state updates."""
    u = min(t, ramp)
    a = k * target / ramp
    def integrand(v):
        modulus = c[0] + sum(w*math.exp(-(t-v)/z) for w,z in zip(c[1:],tau))
        return a * math.exp(-a*v) * modulus
    return quad(integrand, 0., u, epsabs=1e-11, epsrel=1e-11)[0]


def _errors(group):
    """Descriptive errors on points along a history, without refitting."""
    residuals = [r['signed_error_MPa'] for r in group]
    n = len(group)
    return dict(n_points=n, MAE_MPa=sum(abs(x) for x in residuals)/n,
                MAPE_pct=sum(r['data_abs_error_pct'] for r in group)/n,
                bias_MPa=sum(residuals)/n, RMSE_MPa=math.sqrt(sum(x*x for x in residuals)/n),
                max_abs_error_MPa=max(abs(x) for x in residuals))


def _relax(root, out):
    with (root/'reference'/'validation'/'yan23.csv').open(encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f))
    counts = {'fit_5s': 52, 'holdout_5s': 13, 'holdout_120s': 19}
    if len(rows) != sum(counts.values()) or any(sum(r['group'] == k for r in rows) != v for k,v in counts.items()):
        raise ValueError('Yan reference rows missing or mislabeled')
    par = json.loads((root/'fe'/'fit23.json').read_text(encoding='utf-8'))
    mat = law.Material(nu=.45)
    curves = {}
    expected = {(.01,5.):'fit_5s', (.02,5.):'fit_5s', (.03,5.):'fit_5s', (.04,5.):'fit_5s',
                (.015,5.):'holdout_5s', (.04,120.):'holdout_120s'}
    for r in rows:
        key = (float(r['target_pct'])/100., float(r['ramp_s']))
        if expected.get(key) != r['group']:
            raise ValueError('Inconsistent Yan strain, ramp or data split')
        if not all(0 < float(r[col]) < math.inf for col in ('obs_MPa','t_s')):
            raise ValueError('Yan observations and times must be positive and finite')
        curves.setdefault(key, []).append(r)
    if set(curves)!=set(expected):
        raise ValueError('Missing Yan history')
    for (target,ramp), series in curves.items():
        state = (np.zeros((1,9)), np.zeros((1,3,9)))
        obs_at = {float(r['t_s']):r for r in series}
        if len(obs_at)!=len(series) or len(series)!=(13 if ramp==5. else 19):
            raise ValueError('Duplicate or missing Yan reading')
        if ramp == 120. and (sum(t<ramp for t in obs_at)!=7 or sum(t>ramp for t in obs_at)!=12):
            raise ValueError('Check the loading and hold times of the 120 s coupon')
        times = sorted(set(np.linspace(0., ramp, 257)[1:]).union(obs_at))
        old = 0.
        for t in times:
            eps = target * min(t / ramp, 1.)
            F = np.diag([1.+eps, 1.-.45*eps, 1.-.45*eps])[None,:,:]
            dt = t - old
            P, _, y, *_ = mat.response(F, *mat.prior(state, dt), tan=False)
            state = mat.commit(state, y, dt)
            old = t
            if t not in obs_at:
                continue
            r = obs_at[t]
            exact = _integral(par['k'],par['c_MPa'],par['tau_s'],target,ramp,t)
            r['law_MPa'] = float(P[0,0])
            r['quadrature_MPa'] = exact
            r['numerical_abs_error_MPa'] = abs(exact - r['law_MPa'])
            r['phase'] = 'loading' if t<ramp else ('ramp_end' if t==ramp else 'hold')
            r['signed_error_MPa'] = r['law_MPa'] - float(r['obs_MPa'])
            r['data_abs_error_MPa'] = abs(r['signed_error_MPa'])
            r['data_abs_error_pct'] = 100*r['data_abs_error_MPa']/float(r['obs_MPa'])
    with (out/'relaxation.csv').open('w',newline='',encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    metrics = {}
    for key in counts:
        group = [r for r in rows if r['group']==key]
        metrics[key] = _errors(group)
        metrics[key]['by_phase'] = {phase:_errors([r for r in group if r['phase']==phase])
                                    for phase in sorted({r['phase'] for r in group})}
        metrics[key]['by_strain_pct'] = {f'{pct:g}':_errors([r for r in group if float(r['target_pct'])==pct])
                                         for pct in sorted({float(r['target_pct']) for r in group})}
    maxerr = max(r['numerical_abs_error_MPa'] for r in rows)
    return dict(max_abs_error_vs_quadrature_MPa=maxerr, passed=maxerr<=1e-4), metrics


def run(root: Path, out: Path, *, progress=None):
    root, out = Path(root).resolve(), Path(out).resolve()
    out.mkdir(exist_ok=True, parents=True)
    checks = {}
    def record(key, label, check):
        checks[key] = check
        if progress:
            progress(len(checks), 7, label, check['passed'])

    record('patch', 'Analytical patch', _patch(out))
    qlv, readings = _relax(root, out)
    record('qlv_integration', 'QLV integration', qlv)
    record('LIN', 'CalculiX linear comparison', _crosscheck(root, out, 'LIN', 'linear', 1))
    record('NL', 'CalculiX nonlinear comparison', _crosscheck(root, out, 'NL', 'nonlinear_p2', 12))
    record('bending', 'Bending', _bending())
    record('rotation', 'Rotation', _rotation())
    record('qlv_creep', 'QLV creep', _creep(root))
    result = dict(passed=all(test['passed'] for test in checks.values()), **checks,
                  numerical_checks=list(checks), structural_panel_validation='NOT_ESTABLISHED',
                  yan23_data=readings, ccx_reference='stored CalculiX 2.20 .dat files',
                  scope='Numerical solver checks only. Coupon errors are descriptive.')
    (out/'verification.json').write_text(json.dumps(result, indent=2, allow_nan=False), encoding='utf-8')
    return result


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=ROOT/'verification')
    report = run(ROOT, parser.parse_args().out)
    print(json.dumps(report, indent=2, allow_nan=False))
    sys.exit(0 if report['passed'] else 1)
