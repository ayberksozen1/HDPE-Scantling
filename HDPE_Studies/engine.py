"""Symmetric, fully clamped rectangular plate under a uniform follower pressure.

The axes of the solved quadrant start at the panel centre. x follows the long
span (length), y the short span (s), and z runs from the underside to the
loaded surface. Dimensions are mm, pressure kPa, stress MPa, force N, time s.

field.npz stores element-major Gauss fields so they remain compatible with
quadratic-hexahedron VTK exports. Index a field by gp_order to recover ascending
physical x, y, z. Principal values are ascending and strain is dimensionless.
"""
import csv
from functools import partial
import json
import math
import os
from pathlib import Path
import sys
import time

for v in ('OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'OMP_NUM_THREADS'):
    os.environ[v] = '1'
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'fe'))
import numpy as np
import law, fem, panel, fast_panel, solve

LEVELS = {1:(6,2), 2:(12,4), 3:(18,4), 4:(24,4), 5:(18,6), 6:(18,2)}
CUSTOM_LEVEL = 7
MATERIAL_DEFAULTS = dict(fem_E_mpa=950., fem_nu=.45, fem_qlv_scale=1., fem_yield_mpa=22.,
                         fem_temp_c=23., fem_support='clamped')
SUPPORTS = ('clamped', 'simple')
# Temperature. The QLV fit and E = 950 MPa refer to 23 C. Short-term stiffness
# at another panel temperature follows the instantaneous-modulus law of
# Yan et al. (2025), Constr. Build. Mater. 482, 141736, Eq. (7) with the PE100
# constants of Table 2: E0 ~ exp(-C T/Tg), C = 3.213, Tg = 153 K. Only the ratio
# to 23 C is used, so the strain term of Eq. (7) cancels. The time-temperature
# shift of the same paper (Eq. 17) is not applied to the 5 s ramp: Yan's E0(T)
# is already the response at the start of relaxation at T, and adding the
# shift halves the 60 C short-term modulus relative to Shahin et al. (2020),
# Polym. Test. 91, 106800, Table 1. See TEMPERATURE.md.
T_REFERENCE_C = 23.
TEMP_RANGE_C = (0., 80.)
YAN_C, YAN_TG_K = 3.213, 153.
# Tensile yield of HDPE versus temperature, least-squares line through the
# averages of Shahin et al. (2020) Table 1 (23, 40, 60, 80 C). Used only to
# move the reference yield marker with temperature.
SHAHIN_YIELD = (30.639, -.25398)


def temperature_factor(temp_c):
    """Short-term modulus at temp_c relative to 23 C (1 at 23 C exactly)."""
    return math.exp(-YAN_C * (float(temp_c) - T_REFERENCE_C) / YAN_TG_K)


def yield_factor(temp_c):
    """Tensile yield at temp_c relative to 23 C from the Shahin et al. line."""
    a, b = SHAHIN_YIELD
    return (a + b * float(temp_c)) / (a + b * T_REFERENCE_C)
GRID_LIMITS = ((8,96), (8,48), (2,8))
MAX_FULL_ELEMENTS = 4 * LEVELS[4][0]**2 * LEVELS[4][1]


def csvsave(path, rows):
    with open(path, 'w', encoding='utf-8', newline='') as h:
        writer = csv.DictWriter(h, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


def _positive(value, label):
    try:
        valid = (not isinstance(value, (bool, np.bool_)) and
                 isinstance(value, (int, float, np.integer, np.floating)) and
                 math.isfinite(value) and float(value) > 0)
    except OverflowError:
        valid = False
    if not valid:
        raise ValueError(f'{label} must be a positive finite number.')
    return float(value)


def material_values(options=None):
    """Validate actual constitutive inputs and the independent yield marker."""
    if options is None:
        options = {}
    if not isinstance(options,dict) or set(options).difference(MATERIAL_DEFAULTS):
        raise ValueError('Check the FEM material fields.')
    values = {**MATERIAL_DEFAULTS, **options}
    for key,label in (('fem_E_mpa','Elastic modulus'), ('fem_qlv_scale','QLV amplitude scale'),
                      ('fem_yield_mpa','Reference yield stress')):
        values[key] = _positive(values[key],label)
    if not math.isfinite(values['fem_qlv_scale'] * law.par['E_initial_tangent_MPa']):
        raise ValueError('Reduce the QLV amplitude scale.')
    nu = values['fem_nu']
    if (isinstance(nu, (bool, np.bool_)) or
            not isinstance(nu,(int,float,np.integer,np.floating)) or not 0. <= nu <= .49):
        raise ValueError("Use a Poisson ratio from 0 to 0.49.")
    values['fem_nu'] = float(nu)
    temp = values['fem_temp_c']
    if (isinstance(temp, (bool, np.bool_)) or not isinstance(temp, (int, float, np.integer, np.floating))
            or not math.isfinite(temp) or not TEMP_RANGE_C[0] <= temp <= TEMP_RANGE_C[1]):
        raise ValueError('Use a panel temperature from 0 to 80 °C, the range of the PE100 relaxation data.')
    values['fem_temp_c'] = float(temp)
    if values['fem_support'] not in SUPPORTS:
        raise ValueError('Choose clamped or simply supported panel edges.')
    # A finite E alone is insufficient. The diagonal component of the
    # constrained tangent can overflow before the first equilibrium solve.
    nu = values['fem_nu']
    normal = (1.-nu)/((1.+nu)*(1.-2.*nu))
    for label, stiffness in (('Elastic', values['fem_E_mpa']),
                             ('QLV', values['fem_qlv_scale'] * law.par['E_initial_tangent_MPa'])):
        if not math.isfinite(stiffness*normal):
            raise ValueError(f'{label} stiffness exceeds numerical range. Check material units and Poisson ratio.')
    return values


def custom_counts(counts):
    """Convert full-panel element counts to symmetric quarter counts."""
    if not isinstance(counts,(tuple,list)) or len(counts)!=3:
        raise ValueError('Enter full-panel element counts X, Y and Z for the custom mesh.')
    for axis,n,(lo,hi) in zip('XYZ',counts,GRID_LIMITS):
        if (isinstance(n, (bool,np.bool_)) or not isinstance(n, (int,np.integer))
                or not lo <= n <= hi or n%2):
            raise ValueError(f'Custom mesh {axis} needs an even integer from {lo} to {hi}.')
    x,y,z = map(int,counts)
    if x*y*z > MAX_FULL_ELEMENTS:
        raise ValueError(f'Custom mesh exceeds {MAX_FULL_ELEMENTS:,} full-panel elements. Reduce X, Y or Z.')
    return x//2,y//2,z


def mesh_counts(length, s, m, *, custom=None):
    """Quarter counts. Preserve the reference grid up to aspect ratio 2.

    For slender panels, hold at least half the base count in y and double
    the x count at most. This bounds the element count by the square-panel
    budget at the same mesh level. Beyond aspect 4, report elongated cells.
    """
    length = _positive(length, 'Panel length')
    s = _positive(s, 'Panel width')
    if length < s:
        raise ValueError('Panel length must be at least the panel width.')
    if isinstance(m, bool) or not isinstance(m, (int, np.integer)):
        raise ValueError('Unknown mesh level.')
    if m == CUSTOM_LEVEL:
        return custom_counts(custom)
    if m not in LEVELS:
        raise ValueError('Unknown mesh level.')
    n, nz = LEVELS[m]
    ratio = length / s
    if not math.isfinite(ratio):
        raise ValueError('Panel aspect ratio is outside floating-point range.')
    ny = max(n // 2, round(n / ratio))
    nx = n if ratio <= 2 else round(min(2 * n, ny * ratio))
    return nx, ny, nz


def mesh(s, h, m, kind, length=600., *, material=None, custom=None):
    """Create the three-dimensional model. All spans are full spans.

    material['fem_support'] selects the outer-edge restraint. 'clamped' fixes
    every node of the two outer faces of the quarter (the published batch
    condition). 'simple' fixes only the mid-thickness line of those faces in
    all three directions: a hinged, in-plane immovable edge that is free to
    rotate. Real stiffener restraint lies between the two.
    """
    nx, ny, nz = mesh_counts(length, s, m, custom=custom)
    h = _positive(h, 'Plate thickness')
    if kind not in ('LIN', 'NL', 'QLV'):
        raise ValueError('Select LIN, NL or QLV.')
    parameters = material_values(material)
    factor = temperature_factor(parameters['fem_temp_c'])
    # At 23 C the factor is exactly 1, so default results are unchanged.
    mat = (law.Material(parameters['fem_nu'], scale=parameters['fem_qlv_scale'] * factor) if kind=='QLV'
           else law.StVK(parameters['fem_E_mpa'] * factor, parameters['fem_nu']))
    axes = [np.linspace(0, x, n + 1)
            for x, n in zip((length / 2, s / 2, h), (nx, ny, nz))]
    b = fem.Body(axes, mat)
    b.material_parameters = parameters
    b.fixed[b.tags[:, 0] == 0, 0] = True
    b.fixed[b.tags[:, 1] == 0, 1] = True
    edge = (b.tags[:, 0] == 2 * nx) | (b.tags[:, 1] == 2 * ny)
    if parameters['fem_support'] == 'simple':
        edge &= b.tags[:, 2] == nz
    b.fixed[edge, :] = True
    b.support = parameters['fem_support']
    b.center = 3 * b.ids[0, 0, nz] + 2
    b.case = 'P'
    b.prepare()
    b.load = panel.Top(b)
    if not np.isclose(b.V.sum(), length * s * h / 4, atol=0, rtol=1e-10):
        raise ArithmeticError('Quarter volume check failed.')
    return b


def _dense(values, ids):
    """Node values with missing 8-node face centres evaluated at xi=eta=0."""
    buffer = values[np.maximum(ids, 0)].copy()
    a = buffer[::2, ::2]
    b = buffer[1::2, ::2]
    c = buffer[::2, 1::2]
    buffer[1::2, 1::2] = (
        .5 * (b[:, 1:] + b[:, :-1] + c[1:] + c[:-1])
        - .25 * (a[:-1, :-1] + a[1:, :-1] + a[:-1, 1:] + a[1:, 1:])
    )
    return buffer


def field(b, U, h, kind):
    """Cauchy stress and reference-thickness bending moments at the last step.

    r is the energy norm of infinitesimal strain (LIN), Green-Lagrange
    strain (NL), or Biot strain (QLV). principal_strain uses stretch minus 1
    for both finite-strain laws. LIN uses infinitesimal principal strain and
    its first-order approximation to stretch.
    """
    grad = (b.G.reshape(len(b.ed), b.ng * 9, -1) @ U[b.ed, None]).reshape(-1, 3, 3)
    if kind == 'LIN':
        # Form the infinitesimal strain directly. Adding and subtracting I
        # erases small diagonal terms and breaks linear load scaling.
        strain = .5 * (grad + grad.swapaxes(1, 2))
        flat = strain.reshape(-1, 9)
        transformed = flat @ b.mat.D
        sig = (b.mat.E * transformed).reshape(-1, 3, 3)
        r = np.sqrt(np.maximum(np.sum(flat * transformed, axis=1), 0.))
        principal_strain = np.linalg.eigvalsh(strain)
        stretches = principal_strain + 1.
    else:
        F = grad + np.eye(3)
        # At committed state prior(dt=0) reproduces the converged stress.
        P, _, _, r, stretches = b.mat.response(F, *b.mat.prior(b.state, 0.), tan=False)
        sig = (P.reshape(-1, 3, 3) @ F.swapaxes(1, 2)) / np.linalg.det(F)[:, None, None]
        principal_strain = stretches - 1.
    if not np.isfinite(sig).all() or np.max(abs(sig - sig.swapaxes(1, 2))) >= 1e-7:
        raise ArithmeticError('Non-finite or asymmetric Cauchy stress.')
    principal = np.linalg.eigvalsh(sig)
    vm = np.sqrt(.5 * np.sum((principal - np.roll(principal, 1, axis=1))**2, axis=1))
    nx, ny, nz = b.n
    order = np.arange(len(sig)).reshape(nx, ny, nz, 2, 2, 2)
    order = order.transpose(0, 3, 1, 4, 2, 5).reshape(nx * 2, ny * 2, nz * 2)
    gp = b.coord.reshape(-1, 3)
    x, y, z = [gp[:, k][order] for k in range(3)]

    def bend(A):
        # 6/t^2 * integral sigma (Z - t/2) dZ with equal Gauss weights.
        return 6 * np.mean((z / h - .5) * A[order], axis=2)

    mid_ids = b.ids[:, :, nz]
    return dict(x_gp=x[:, 0, 0], y_gp=y[0, :, 0], z_gp=z[0, 0, :],
                by=bend(sig[:, 1, 1]), bx=bend(sig[:, 0, 0]), sigma=sig,
                gp=gp, gp_order=order, principal_stress=principal,
                von_mises=vm, r=r, stretches=stretches, principal_strain=principal_strain,
                mid_ids=mid_ids, top_ids=b.ids[:, :, -1], bottom_ids=b.ids[:, :, 0],
                X_mid_dense=_dense(b.X, mid_ids), U_mid_dense=_dense(U.reshape(-1, 3), mid_ids))


def compute(s, h, p, m, kind, steps, path, length=600., *, material=None, custom=None):
    """Solve a panel and write summary, fields and load history."""
    length = _positive(length, 'Panel length')
    s = _positive(s, 'Panel width')
    h = _positive(h, 'Plate thickness')
    p = _positive(p, 'Pressure')
    if isinstance(steps, bool) or not isinstance(steps, int) or steps < 1:
        raise ValueError('Load steps must be a positive integer.')
    target = length * s * p * .001
    if not math.isfinite(target) or target <= 0. or p*.001 == 0.:
        raise ValueError('Panel force is outside numerical range. Check pressure in kPa and dimensions in mm.')
    path = Path(path)
    path.mkdir(parents=True, exist_ok=True)
    tag = f'{length:g}x{s:g}_M{m}_{kind}_{steps}'
    t0 = time.perf_counter()
    b = mesh(s, h, m, kind, length, material=material, custom=custom)
    fd = b.fid
    solver_stats = []
    panel_solver = partial(fast_panel.banded, record=solver_stats)
    if kind == 'LIN':
        U = np.zeros(b.ndof)
        f, K, *_ = b.solvefe(U, b.mat.prior(b.state, 1))
        g, _, force, _ = b.load.apply(U, p, False)
        U[fd] = panel_solver(K.tocsc(), -g[fd])
        r = K @ U[fd] + g[fd]
        # Reaction on loaded edge nodes includes their constrained loads.
        grad = (b.G.reshape(len(b.ed), b.ng * 9, -1) @ U[b.ed, None]).reshape(-1, 3, 3)
        sigma = b.mat.E * (.5 * (grad + grad.swapaxes(1, 2))).reshape(-1, 9) @ b.mat.D
        weights = np.einsum('gif,gi->gf', b.G, sigma * b.V.reshape(-1, 1))
        fi = np.bincount(b.ed.ravel(), weights=weights.reshape(len(b.ed), b.ng, -1).sum(axis=1).ravel(),
                         minlength=b.ndof)
        bal = abs(4 * (fi + g).reshape(-1, 3)[b.fixed[:, 2], 2].sum() - target)
        res = float(np.max(abs(r)))
        maxq = None
        if not math.isclose(force * 4, target, rel_tol=1e-11, abs_tol=1e-6):
            raise ArithmeticError('Vertical pressure resultant mismatch.')
        csvsave(path / 'history.csv', [dict(t_s=5., load=p, kind='static',
                w_mm=-U[b.center], F_N=target, iter=1, residual_N=res,
                imbalance_N=bal, projected_error_N=abs(force * 4 - target))])
    else:
        sim = solve.Sim(b, linear_solver=panel_solver)
        for t in np.linspace(0, 5, steps + 1)[1:]:
            sim.advance(t, p * t / 5, 'ramp')
        U = sim.U
        maxq = sim.maxq
        res = max(q['residual_N'] for q in sim.log)
        bal = max(q['imbalance_N'] for q in sim.log)
        csvsave(path / 'history.csv', sim.log)
    if (not math.isfinite(bal) or not math.isfinite(res) or bal > .01 or res > 1.01e-4
            or np.any(U.reshape(-1, 3)[b.fixed] != 0)):
        raise ArithmeticError(f'Equilibrium or boundary condition check failed in {tag}.')
    # Absolute tolerances alone can accept a residual larger than the whole
    # load when finite-strain terms approach machine precision. This is a
    # numerical rejection screen, not an engineering acceptance criterion.
    if max(bal, res) > .01*target:
        raise ArithmeticError('Equilibrium error exceeds 1% of the full applied force. '
                              'Check pressure units and numerical resolution.')
    dat = field(b, U, h, kind)
    nx, ny, nz = map(int, b.n)
    u = U.reshape(-1, 3)
    w = -u[b.ids[0, 0, [0, nz, 2 * nz]], 2]
    by, bx = dat['by'], dat['bx']
    ratios = (length / (2 * nx), s / (2 * ny), h / nz)
    shape_ratio = max(ratios) / min(ratios)
    notes = []
    if length / s > 4:
        notes.append('Panel aspect ratio exceeds 4. Check elongated cells by mesh refinement.')
    if shape_ratio > 20:
        notes.append('Element dimension ratio exceeds 20. Check mesh sensitivity.')
    if h >= s:
        notes.append('Thickness reaches the short span. Plate formulae may be outside their scope.')
    if kind == 'LIN' and w[1] >= h:
        notes.append('Linear centre deflection reaches the plate thickness. '
                     'Check large-displacement effects with NL.')
    info = dict(case=tag, length_mm=length, spacing_mm=s, model=kind, mesh=m, steps_nominal=steps,
                aspect_ratio=length/s, element_dimension_ratio=shape_ratio, mesh_warning=' '.join(notes),
                nx=nx, ny=ny, nz=nz, quarter_elements=len(b.con), t_mm=h, p_kPa=p, force_N=target,
                w_mid_mm=w[1], w_bottom_mm=w[0], w_top_mm=w[2], w_over_s_pct=100*w[1]/s,
                max_abs_by_MPa=float(abs(by).max()), max_abs_bx_MPa=float(abs(bx).max()),
                abs_by_center_gp_MPa=float(abs(by[0, 0])), r_max_pct=None if maxq is None else float(100*maxq),
                max_residual_N=res, max_imbalance_N=bal, max_displacement_mm=float(np.linalg.norm(u, axis=1).max()),
                max_von_mises_MPa=float(dat['von_mises'].max()),
                min_principal_MPa=float(dat['principal_stress'][:, 0].min()),
                max_principal_MPa=float(dat['principal_stress'][:, -1].max()),
                min_principal_strain_pct=float(100*dat['principal_strain'][:, 0].min()),
                max_principal_strain_pct=float(100*dat['principal_strain'][:, -1].max()),
                final_max_r_pct=float(100*dat['r'].max()))
    info.update(elapsed_sec=round(time.perf_counter()-t0, 4), nodes_quarter=len(b.X), free_dof=len(fd),
                iterations=1 if kind=='LIN' else int(sum(int(r['iter']) for r in sim.log)),
                steps_accepted=1 if kind=='LIN' else len(sim.log),
                peak_gp_r_band='elastic' if kind!='QLV' else ('below_1pct' if maxq<.01 else 'above_4pct' if maxq>.04 else 'peak_in_1_to_4pct'),
                stiffness_solver='banded' if all(x[0]=='band' for x in solver_stats) else 'sparse_or_mixed')
    if info['w_mid_mm'] <= 0 or not np.isfinite(u).all() or not all(np.isfinite(v).all() for v in dat.values()):
        raise ArithmeticError('Invalid displacement or field value.')
    if material is not None or m==CUSTOM_LEVEL:
        # Keep legacy batch summaries unchanged. The yield marker is used only
        # after convergence and never changes the constitutive law.
        info.update(b.material_parameters)
        info.update(nx_full=2*nx, ny_full=2*ny, nz_full=nz,
                    fem_effective_E_mpa=float(law.k*b.mat.cs.sum()) if kind=='QLV' else b.mat.E,
                    fem_temperature_factor=temperature_factor(info['fem_temp_c']),
                    fem_yield_at_T_mpa=info['fem_yield_mpa']*yield_factor(info['fem_temp_c']),
                    peak_vm_over_yield=info['max_von_mises_MPa']/(info['fem_yield_mpa']*yield_factor(info['fem_temp_c'])))
        if not math.isfinite(info['peak_vm_over_yield']):
            raise ValueError('Peak stress ratio exceeds numerical range. Check reference yield stress in MPa.')
    summary = json.dumps(info, indent=2, allow_nan=False)
    np.savez_compressed(path / 'field.npz', X=b.X, U=u, conn=b.con, mid=b.ids[::2, ::2, nz], **dat)
    (path / 'summary.json').write_text(summary, encoding='utf-8')
    return info
