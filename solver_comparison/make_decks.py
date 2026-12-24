"""Write Abaqus and Simcenter Nastran input files for the six comparison panels.

Same quarter model as HDPE Scantling and HDPE Studies 1.0: 20-node hexahedra, M4 mesh, two symmetry
planes, clamped or simply supported edges, follower pressure on the top face,
E = 950 MPa, nu = 0.45. Units N, mm, MPa. Python 3, no extra packages.
Reads panels.csv and writes abaqus/models/*.inp and nastran/models/*.dat.
Research use only.
"""
import csv
from pathlib import Path

HERE = Path(__file__).resolve().parent
L, E, NU, STEPS = 600., 950., .45, 10
SUPPORTS = ('clamped', 'simple')
CORNERS = [(0,0,0),(2,0,0),(2,2,0),(0,2,0),(0,0,2),(2,0,2),(2,2,2),(0,2,2)]
BOTTOM = [(0,1),(1,2),(2,3),(3,0)]
TOP = [(4,5),(5,6),(6,7),(7,4)]
VERT = [(0,4),(1,5),(2,6),(3,7)]


def panels():
    with (HERE/'panels.csv').open(encoding='utf-8', newline='') as f:
        return [dict(q, s_mm=float(q['s_mm']), t_mm=float(q['t_mm']), p_kPa=float(q['p_kPa']))
                for q in csv.DictReader(f)]


def counts(s):
    n = 24                                   # M4
    ny = max(n//2, round(n/(L/s)))
    return n, ny, 4


def build(s, t, support):
    nx, ny, nz = counts(s)
    ids, xyz = {}, []
    for k in range(2*nz+1):
        for j in range(2*ny+1):
            for i in range(2*nx+1):
                if i % 2 + j % 2 + k % 2 > 1:
                    continue
                xyz.append((i*L/(4*nx), j*s/(4*ny), (k-nz)*t/(2*nz)))
                ids[i, j, k] = len(xyz)
    edge, xsym, ysym = [], [], []
    for (i, j, k), n in ids.items():
        outer = i == 2*nx or j == 2*ny
        if outer and (support == 'clamped' or k == nz):
            edge.append(n)
            continue
        if i == 0: xsym.append(n)
        if j == 0: ysym.append(n)
    mid = lambda pairs: [tuple((a+b)//2 for a, b in zip(CORNERS[u], CORNERS[v])) for u, v in pairs]
    grid = CORNERS + mid(BOTTOM) + mid(TOP) + mid(VERT)
    elems = [[ids[2*i+a, 2*j+b, 2*k+c] for a, b, c in grid]
             for k in range(nz) for j in range(ny) for i in range(nx)]
    return dict(xyz=xyz, elems=elems, edge=edge, xsym=xsym, ysym=ysym, nx=nx, ny=ny, nz=nz,
                centre=[ids[0, 0, k] for k in (0, nz, 2*nz)],
                top=range((nz-1)*nx*ny+1, nz*nx*ny+1),
                column=[k*nx*ny+1 for k in range(nz)])


def rows(v, n):
    v = list(v)
    return [v[i:i+n] for i in range(0, len(v), n)]


def abaqus(name, q, support, m):
    d = ['*HEADING', f'{name} | {L:g}x{q["s_mm"]:g}x{q["t_mm"]:.4f} mm | {q["p_kPa"]:.4f} kPa | {support} | N,mm,MPa', '*NODE']
    d += [f'{n},{x:.12g},{y:.12g},{z:.12g}' for n, (x, y, z) in enumerate(m['xyz'], 1)]
    d.append('*ELEMENT,TYPE=C3D20R,ELSET=SOLID')
    for n, e in enumerate(m['elems'], 1):
        d += [','.join(map(str, [n]+e[:15]))+',', ','.join(map(str, e[15:]))]
    for key, v in (('EDGE', m['edge']), ('XSYM', m['xsym']), ('YSYM', m['ysym']), ('CTR', m['centre'])):
        d.append(f'*NSET,NSET={key}')
        d += [','.join(map(str, r)) for r in rows(v, 12)]
    d += ['*ELSET,ELSET=TOP,GENERATE', f'{m["top"][0]},{m["top"][-1]},1',
          '*ELSET,ELSET=COLUMN', ','.join(map(str, m['column'])),
          '*MATERIAL,NAME=PE', '*ELASTIC', f'{E},{NU}',
          '*SOLID SECTION,ELSET=SOLID,MATERIAL=PE',
          '*BOUNDARY', 'EDGE,1,3', 'XSYM,1,1', 'YSYM,2,2',
          '*STEP,NLGEOM,INC=200', '*STATIC', f'{1/STEPS},1.0,1.e-6,{1/STEPS}',
          '*DLOAD', f'TOP,P2,{q["p_kPa"]*.001:.12g}',
          '*NODE PRINT,NSET=CTR', 'U',
          '@OUTPUT@', '*END STEP']
    return d


ABAQUS_OUTPUT = ['*OUTPUT,FIELD,FREQUENCY=1', '*NODE OUTPUT', 'U,RF', '*ELEMENT OUTPUT', 'S,LE']


def card(*fields):
    """Free-field bulk card with continuation lines, eight data fields per line."""
    head, data = fields[0], [str(x) for x in fields[1:]]
    out = []
    for i, r in enumerate(rows(data, 8)):
        out.append(','.join([head if i == 0 else '+']+r))
    return out


def num(x):
    """At most 8 characters is not required in free field, but Nastran needs a decimal point."""
    s = f'{x:.9g}'
    return s if '.' in s or 'e' in s else s+'.'


def grid_card(n, x, y, z):
    """Large field, so that coordinates keep nine digits."""
    f = lambda v: f'{num(v):>16s}'
    return [f'{"GRID*":<8s}{n:>16d}{"":>16s}{f(x)}{f(y)}{"*":<8s}', f'{"*":<8s}{f(z)}']


def nastran(name, q, support, m):
    ctr = ','.join(map(str, m['centre']))
    d = ['SOL 401', 'CEND', f'TITLE = {name} {support}', 'ECHO = NONE', f'SET 1 = {ctr}',
         'SUBCASE 1', '  ANALYSIS = STATICS', '  TSTEP = 1', '  SPC = 1', '  LOAD = 1',
         '  DISPLACEMENT(SORT1,PLOT,PUNCH) = ALL', '  SPCFORCES(SORT1,PLOT) = ALL',
         '  STRESS(PLOT,CORNER) = ALL',
         'BEGIN BULK', 'PARAM,LGDISP,1', 'PARAM,POST,-1',
         f'TSTEP1,1,1.0,{STEPS},{STEPS}',
         f'MAT1,1,{num(E)},,{num(NU)}', 'PSOLID,1,1']
    for n, p in enumerate(m['xyz'], 1):
        d += grid_card(n, *p)
    for n, e in enumerate(m['elems'], 1):
        # Nastran: corners, bottom edges, VERTICAL edges, top edges.
        d += card('CHEXA', n, 1, *(e[:12]+e[16:20]+e[12:16]))
    for comp, v in ((123, m['edge']), (1, m['xsym']), (2, m['ysym'])):
        for r in rows(v, 6):
            d += card('SPC1', 1, comp, *r)
    for n in m['top']:
        e = m['elems'][n-1]
        d.append(f'PLOAD4,1,{n},{q["p_kPa"]*.001:.9g},,,,{e[4]},{e[6]}')
    d.append('ENDDATA')
    return d


def main():
    for solver in ('abaqus', 'nastran'):
        (HERE/solver/'models').mkdir(parents=True, exist_ok=True)
    for q in panels():
        for support in SUPPORTS:
            name = f'{q["panel"]}_{support}'
            m = build(q['s_mm'], q['t_mm'], support)
            deck = '\n'.join(abaqus(name, q, support, m)).replace('@OUTPUT@', '\n'.join(ABAQUS_OUTPUT))
            (HERE/'abaqus'/'models'/f'{name}.inp').write_text(deck+'\n', encoding='ascii')
            (HERE/'nastran'/'models'/f'{name}.dat').write_text('\n'.join(nastran(name, q, support, m))+'\n', encoding='ascii')
            print(name, 'nodes', len(m['xyz']), 'elements', len(m['elems']))


if __name__ == '__main__':
    main()
