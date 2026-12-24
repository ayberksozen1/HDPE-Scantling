"""Input files for Abaqus/Standard (also CalculiX) and Simcenter Nastran that repeat a solved panel.

The files describe the same quarter model as engine.py: 20-node hexahedra on the
same structured grid, two symmetry planes, clamped or simply supported outer
edges and a uniform pressure on the face Z = t. Units are N, mm and MPa.

LIN is written as a small-displacement static step (Abaqus *STATIC without
NLGEOM, Nastran SOL 101). NL is written as a large-displacement step with a
follower pressure (NLGEOM, Nastran SOL 401 with PARAM,LGDISP,1). QLV has no
equivalent in a standard material library, so no file is written for it.

Differences to expect. The NL model here is a St Venant-Kirchhoff solid. With
NLGEOM, Abaqus applies *ELASTIC to logarithmic strain, and SOL 401 chooses its
own element integration, so the other codes do not reproduce the deflection to
the last digit. CalculiX uses the same material and element as this program.
Research use only. Results may contain errors. Do not use for production or construction.
"""
from pathlib import Path
import textwrap

FILES = ('panel_abaqus.inp', 'panel_nastran.dat')
MODELS = ('LIN', 'NL')
_CORNERS = [(0, 0, 0), (2, 0, 0), (2, 2, 0), (0, 2, 0), (0, 0, 2), (2, 0, 2), (2, 2, 2), (0, 2, 2)]
_BOTTOM = [(0, 1), (1, 2), (2, 3), (3, 0)]
_TOP = [(4, 5), (5, 6), (6, 7), (7, 4)]
_VERTICAL = [(0, 4), (1, 5), (2, 6), (3, 7)]


def _mid(pairs):
    return [tuple((a + b) // 2 for a, b in zip(_CORNERS[u], _CORNERS[v])) for u, v in pairs]


# Abaqus and CalculiX order: corners, bottom edges, top edges, vertical edges.
_ABAQUS_ORDER = _CORNERS + _mid(_BOTTOM) + _mid(_TOP) + _mid(_VERTICAL)


def build(length, width, thickness, nx, ny, nz, support):
    """Quarter grid with the node and element numbering shared by both files.

    X runs along the length and Y along the width, both from the panel centre.
    Z runs from the underside (0) to the loaded face (thickness).
    """
    if support not in ('clamped', 'simple'):
        raise ValueError('Choose clamped or simply supported panel edges.')
    ids, xyz = {}, []
    for k in range(2 * nz + 1):
        for j in range(2 * ny + 1):
            for i in range(2 * nx + 1):
                if i % 2 + j % 2 + k % 2 > 1:
                    continue
                xyz.append((i * length / (4 * nx), j * width / (4 * ny), k * thickness / (2 * nz)))
                ids[i, j, k] = len(xyz)
    edge, xsym, ysym = [], [], []
    for (i, j, k), node in ids.items():
        outer = i == 2 * nx or j == 2 * ny
        if outer and (support == 'clamped' or k == nz):
            edge.append(node)
            continue
        if i == 0:
            xsym.append(node)
        if j == 0:
            ysym.append(node)
    elements = [[ids[2 * i + a, 2 * j + b, 2 * k + c] for a, b, c in _ABAQUS_ORDER]
                for k in range(nz) for j in range(ny) for i in range(nx)]
    return dict(xyz=xyz, elements=elements, edge=edge, xsym=xsym, ysym=ysym,
                centre=[ids[0, 0, k] for k in (0, nz, 2 * nz)],
                top=range((nz - 1) * nx * ny + 1, nz * nx * ny + 1),
                column=[k * nx * ny + 1 for k in range(nz)])


def _rows(values, n):
    values = list(values)
    return [values[i:i + n] for i in range(0, len(values), n)]


def _number(x):
    """Nastran real: at most nine significant digits and always a decimal point."""
    text = f'{x:.9g}'
    return text if '.' in text or 'e' in text else text + '.'


def _facts(case):
    kind = 'large displacement, follower pressure' if case['model'] == 'NL' else 'small displacement'
    return [f"HDPE Scantling panel {case['length_mm']:g} x {case['width_mm']:g} x {case['thickness_mm']:.6g} mm",
            f"Pressure {case['pressure_kpa']:.6g} kPa on the face Z = t, {case['support']} edges, {kind}",
            f"E = {case['E_mpa']:.6g} MPa, nu = {case['nu']:.4g}. Units N, mm, MPa. Quarter model, symmetry at X = 0 and Y = 0",
            f"Centre nodes (underside, mid-thickness, loaded face): {', '.join(map(str, case['grid']['centre']))}",
            f"HDPE Scantling mid-thickness centre deflection for comparison: {case['w_mid_mm']:.6f} mm (downward, -Z)",
            'Research use only. Results may contain errors. Do not use for production or construction.']


def abaqus(case):
    g = case['grid']
    d = ['*HEADING', f"HDPE Scantling panel, {case['model']}, {case['support']} edges, N-mm-MPa"]
    d += ['** ' + line for line in _facts(case)]
    d.append('*NODE')
    d += [f'{n},{x:.12g},{y:.12g},{z:.12g}' for n, (x, y, z) in enumerate(g['xyz'], 1)]
    d.append('*ELEMENT,TYPE=C3D20R,ELSET=SOLID')
    for n, e in enumerate(g['elements'], 1):
        d += [','.join(map(str, [n] + e[:15])) + ',', ','.join(map(str, e[15:]))]
    for name, nodes in (('EDGE', g['edge']), ('XSYM', g['xsym']), ('YSYM', g['ysym']), ('CTR', g['centre'])):
        d.append('*NSET,NSET=' + name)
        d += [','.join(map(str, r)) for r in _rows(nodes, 12)]
    d += ['*ELSET,ELSET=TOP,GENERATE', f"{g['top'][0]},{g['top'][-1]},1",
          '*ELSET,ELSET=COLUMN', ','.join(map(str, g['column'])),
          '*MATERIAL,NAME=PE', '*ELASTIC', f"{case['E_mpa']:.12g},{case['nu']:.12g}",
          '*SOLID SECTION,ELSET=SOLID,MATERIAL=PE',
          '*BOUNDARY', 'EDGE,1,3', 'XSYM,1,1', 'YSYM,2,2']
    if case['model'] == 'NL':
        step = 1 / case['steps']
        d += ['*STEP,NLGEOM,INC=200', '*STATIC', f'{step:.12g},1.0,1.e-6,{step:.12g}']
    else:
        d += ['*STEP', '*STATIC']
    d += ['*DLOAD', f"TOP,P2,{case['pressure_kpa'] * .001:.12g}",
          '*NODE PRINT,NSET=CTR', 'U',
          '*OUTPUT,FIELD,FREQUENCY=1', '*NODE OUTPUT', 'U,RF', '*ELEMENT OUTPUT', 'S,LE',
          '*END STEP']
    return d


def _card(name, *fields):
    """Free-field bulk entry, eight data fields per line."""
    out = []
    for i, row in enumerate(_rows([str(x) for x in fields], 8)):
        out.append(','.join([name if i == 0 else '+'] + row))
    return out


def _grid(node, x, y, z):
    """Large-field GRID, so that coordinates keep nine digits."""
    f = lambda v: f'{_number(v):>16s}'
    return [f'{"GRID*":<8s}{node:>16d}{"":>16s}{f(x)}{f(y)}{"*":<8s}', f'{"*":<8s}{f(z)}']


def nastran(case):
    g = case['grid']
    nonlinear = case['model'] == 'NL'
    # Nastran reads 72 columns of a line. Keep the comments inside them.
    d = ['$ ' + part for line in _facts(case) for part in textwrap.wrap(line, 68)]
    d += ['SOL 401' if nonlinear else 'SOL 101', 'CEND',
          f"TITLE = HDPE Scantling panel {case['model']} {case['support']}", 'ECHO = NONE',
          'SET 1 = ' + ','.join(map(str, g['centre'])), 'SUBCASE 1']
    if nonlinear:
        d += ['  ANALYSIS = STATICS', '  TSTEP = 1']
    d += ['  SPC = 1', '  LOAD = 1', '  DISPLACEMENT(SORT1,PRINT,PUNCH) = 1',
          '  SPCFORCES(SORT1,PLOT) = ALL', '  STRESS(PLOT,CORNER) = ALL', 'BEGIN BULK']
    if nonlinear:
        d += ['PARAM,LGDISP,1', f"TSTEP1,1,1.0,{case['steps']},{case['steps']}"]
    d += ['PARAM,POST,-1', f"MAT1,1,{_number(case['E_mpa'])},,{_number(case['nu'])}", 'PSOLID,1,1']
    for n, p in enumerate(g['xyz'], 1):
        d += _grid(n, *p)
    for n, e in enumerate(g['elements'], 1):
        # Nastran order: corners, bottom edges, vertical edges, top edges.
        d += _card('CHEXA', n, 1, *(e[:12] + e[16:20] + e[12:16]))
    for components, nodes in ((123, g['edge']), (1, g['xsym']), (2, g['ysym'])):
        for row in _rows(nodes, 6):
            d += _card('SPC1', 1, components, *row)
    for n in g['top']:
        e = g['elements'][n - 1]
        # G1 and G3 are diagonally opposite corners of the loaded face. Positive pressure acts into the solid.
        d.append(f"PLOAD4,1,{n},{case['pressure_kpa'] * .001:.9g},,,,{e[4]},{e[6]}")
    d.append('ENDDATA')
    return d


def case_from_summary(info):
    """Collect what the files need from an engine summary. Returns None for QLV."""
    if info['model'] not in MODELS:
        return None
    support = info.get('fem_support', 'clamped')
    grid = build(info['length_mm'], info['spacing_mm'], info['t_mm'], info['nx'], info['ny'], info['nz'], support)
    if len(grid['xyz']) != info['nodes_quarter'] or len(grid['elements']) != info['quarter_elements']:
        raise ArithmeticError('Exported mesh does not match the solved mesh.')
    return dict(model=info['model'], support=support, grid=grid, steps=int(info['steps_nominal']),
                length_mm=info['length_mm'], width_mm=info['spacing_mm'], thickness_mm=info['t_mm'],
                pressure_kpa=info['p_kPa'], w_mid_mm=info['w_mid_mm'],
                E_mpa=info.get('fem_effective_E_mpa', 950.), nu=info.get('fem_nu', .45))


def write(folder, info):
    """Write both input files beside a solved case. Returns the file names written."""
    case = case_from_summary(info)
    if case is None:
        return ()
    folder = Path(folder)
    for name, lines in zip(FILES, (abaqus(case), nastran(case))):
        (folder / name).write_text('\n'.join(lines) + '\n', encoding='ascii')
    return FILES
