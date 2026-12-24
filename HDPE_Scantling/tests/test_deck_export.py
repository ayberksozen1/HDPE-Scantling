"""Abaqus and Nastran input files must describe the mesh, supports and load that engine.py solved."""
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import deck_export
import engine

LENGTH = 600.


def solve(folder, kind, material, *, s=400., h=12., p=14., custom=(12, 8, 2)):
    return engine.compute(s, h, p, engine.CUSTOM_LEVEL, kind, 1 if kind == 'LIN' else 4, folder, LENGTH,
                          material=material, custom=custom)


def abaqus_sets(text):
    """Node coordinates, elements and named node sets of an Abaqus input file."""
    nodes, elements, sets, key, pending = {}, [], {}, None, []
    for line in text.splitlines():
        if line.startswith('**'):
            continue
        if line.startswith('*'):
            key = line
            continue
        values = [v for v in line.split(',') if v.strip()]
        if key == '*NODE':
            nodes[int(values[0])] = tuple(map(float, values[1:]))
        elif key.startswith('*ELEMENT,'):
            pending += [int(v) for v in values]
            if len(pending) == 21:
                elements.append(pending[1:])
                pending = []
        elif key.startswith('*NSET'):
            sets.setdefault(key.split('=')[1], []).extend(int(v) for v in values)
    return nodes, elements, sets


def nastran_cards(text):
    """GRID coordinates, CHEXA connectivity, SPC1 and PLOAD4 entries of a free and large-field bulk section."""
    grids, hexas, spc, loads, lines = {}, [], [], [], text.splitlines()
    i = lines.index('BEGIN BULK') + 1
    while i < len(lines):
        line = lines[i]
        if line.startswith('GRID*'):
            node = int(line[8:24])
            grids[node] = (float(line[40:56]), float(line[56:72]), float(lines[i + 1][8:24]))
            i += 2
            continue
        fields = line.split(',')
        while i + 1 < len(lines) and lines[i + 1].startswith('+'):
            i += 1
            fields += lines[i].split(',')[1:]
        if fields[0] == 'CHEXA':
            hexas.append([int(v) for v in fields[3:]])
        elif fields[0] == 'SPC1':
            spc.append((fields[2], [int(v) for v in fields[3:]]))
        elif fields[0] == 'PLOAD4':
            loads.append((int(fields[2]), float(fields[3]), int(fields[7]), int(fields[8])))
        i += 1
    return grids, hexas, spc, loads


class DeckExport(unittest.TestCase):
    def check_against_engine(self, kind, material):
        with tempfile.TemporaryDirectory() as tmp:
            info = solve(Path(tmp), kind, material)
            written = deck_export.write(tmp, info)
            self.assertEqual(written, deck_export.FILES)
            inp = (Path(tmp) / 'panel_abaqus.inp').read_text(encoding='ascii')
            dat = (Path(tmp) / 'panel_nastran.dat').read_text(encoding='ascii')
        body = engine.mesh(400., 12., engine.CUSTOM_LEVEL, kind, LENGTH, material=material, custom=(12, 8, 2))
        where = {tuple(np.round(x, 9)): n for n, x in enumerate(body.X)}
        nodes, elements, sets = abaqus_sets(inp)
        self.assertEqual(len(nodes), len(body.X))
        self.assertEqual(len(elements), len(body.con))
        # Every exported node exists in the solved mesh and carries the same constraints.
        fixed = np.zeros_like(body.fixed)
        for name, components in (('EDGE', (0, 1, 2)), ('XSYM', (0,)), ('YSYM', (1,))):
            for node in sets[name]:
                fixed[where[tuple(np.round(nodes[node], 9))], list(components)] = True
        self.assertTrue(np.array_equal(fixed, body.fixed))
        # Mid-edge nodes lie midway between their corners (Abaqus order).
        pairs = [(0, 1), (1, 2), (2, 3), (3, 0), (4, 5), (5, 6), (6, 7), (7, 4), (0, 4), (1, 5), (2, 6), (3, 7)]
        for e in elements:
            x = np.array([nodes[n] for n in e])
            for k, (a, b) in enumerate(pairs):
                self.assertTrue(np.allclose(x[8 + k], (x[a] + x[b]) / 2, atol=1e-9))
        # Centre nodes are the three centre-line nodes of the solver.
        self.assertEqual([nodes[n] for n in sets['CTR']], [(0., 0., 0.), (0., 0., 6.), (0., 0., 12.)])
        # Nastran: same nodes, mid-edge order corners, bottom, vertical, top, and the full quarter load.
        grids, hexas, spc, loads = nastran_cards(dat)
        self.assertEqual(set(grids), set(nodes))
        for n in nodes:
            self.assertTrue(np.allclose(grids[n], nodes[n], atol=1e-7))
        nastran_pairs = pairs[:4] + pairs[8:] + pairs[4:8]
        for e in hexas:
            x = np.array([grids[n] for n in e])
            for k, (a, b) in enumerate(nastran_pairs):
                self.assertTrue(np.allclose(x[8 + k], (x[a] + x[b]) / 2, atol=1e-7))
        constrained = {}
        for components, group in spc:
            for n in group:
                constrained.setdefault(n, set()).update(components)
        self.assertEqual({n for n, c in constrained.items() if c == set('123')}, set(sets['EDGE']))
        force = 0.
        for element, pressure, g1, g3 in loads:
            a, b = np.array(grids[g1]), np.array(grids[g3])
            self.assertEqual((a[2], b[2]), (12., 12.))          # both on the loaded face
            force += pressure * abs((b[0] - a[0]) * (b[1] - a[1]))
        self.assertAlmostEqual(4 * force, info['force_N'], places=6)
        return info, inp, dat

    def test_nonlinear_clamped(self):
        info, inp, dat = self.check_against_engine('NL', {})
        self.assertIn('*STEP,NLGEOM', inp)
        self.assertIn('TOP,P2,0.014', inp)
        self.assertIn('SOL 401', dat)
        self.assertIn('PARAM,LGDISP,1', dat)
        self.assertIn('TSTEP1,1,1.0,4,4', dat)
        self.assertIn(f"{info['w_mid_mm']:.6f} mm", inp)
        self.assertIn(f"{info['w_mid_mm']:.6f} mm", dat)

    def test_linear_uses_small_displacement_solutions(self):
        _, inp, dat = self.check_against_engine('LIN', {})
        self.assertNotIn('NLGEOM', inp)
        self.assertIn('SOL 101', dat)
        self.assertNotIn('LGDISP', dat)
        self.assertNotIn('TSTEP', dat)

    def test_simple_support_and_temperature_reach_the_files(self):
        material = dict(fem_support='simple', fem_temp_c=60., fem_nu=.4)
        info, inp, dat = self.check_against_engine('NL', material)
        modulus = 950. * engine.temperature_factor(60.)
        self.assertAlmostEqual(info['fem_effective_E_mpa'], modulus)
        self.assertIn(f'*ELASTIC\n{modulus:.12g},0.4\n', inp)
        self.assertIn('MAT1,1,' + deck_export._number(modulus) + ',,0.4', dat)
        # Only the mid-thickness line of the outer faces is held.
        nodes, _, sets = abaqus_sets(inp)
        self.assertEqual({nodes[n][2] for n in sets['EDGE']}, {6.})

    def test_qlv_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            info = solve(Path(tmp), 'QLV', {})
            self.assertEqual(deck_export.write(tmp, info), ())
            self.assertFalse((Path(tmp) / 'panel_abaqus.inp').exists())

    def test_files_are_plain_ascii_within_nastran_line_length(self):
        with tempfile.TemporaryDirectory() as tmp:
            deck_export.write(tmp, solve(Path(tmp), 'NL', {}))
            for name in deck_export.FILES:
                data = (Path(tmp) / name).read_bytes()
                data.decode('ascii')
            for line in (Path(tmp) / 'panel_nastran.dat').read_text().splitlines():
                # Large-field GRID entries are fixed 80-column lines. Everything else stays in 72.
                self.assertLessEqual(len(line), 80 if line.startswith(('GRID*', '*')) else 72)

    def test_mismatched_summary_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            info = dict(solve(Path(tmp), 'NL', {}), nodes_quarter=1)
            with self.assertRaises(ArithmeticError):
                deck_export.write(tmp, info)


if __name__ == '__main__':
    unittest.main()
