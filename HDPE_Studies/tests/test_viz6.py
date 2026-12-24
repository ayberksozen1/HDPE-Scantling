"""M4 plotting, rule coverage and backward-compatible field export."""
import itertools
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import viz


def row(pair='BB', area='inshore', **more):
    data = dict(case_id=('O-' if area == 'offshore' else '')+'20-09D500-'+pair,
                model='NL', mesh=4, area=area, L_m=9, speed_kn=20, s_mm=500,
                zone='bottom', pair=pair, p_kPa=8.4, t_mm=10., w_mid_mm=4.3,
                max_abs_by_MPa=5.5)
    return {**data, **more}


class Viz6Tests(unittest.TestCase):
    def test_distinct_areas_and_sources_are_not_pooled(self):
        rows = [row(), row('BI',w_mid_mm=2.), row('TB',p_kPa=11.,w_mid_mm=6.),
                row('BB','offshore',p_kPa=10.,t_mm=12.,w_mid_mm=3.),
                row('TB','offshore',p_kPa=11.,model='QLV',w_mid_mm=3.5),
                row('LB','offshore',p_kPa=12.,zone='side'),
                row('BB',speed_kn=30,p_kPa=90.), row('BB',s_mm=400,p_kPa=91.)]
        loads = viz._area_table(rows,False)
        self.assertEqual(loads[0,0,1,1],8.4)
        self.assertEqual(loads[1,0,1,1],10.)
        self.assertEqual(loads[1,1,3,1],12.)
        self.assertTrue(np.isnan(loads[0,:,3,:]).all())
        values = viz._area_table(rows,True)
        self.assertEqual(values[0,0,1,1],4.3)
        self.assertEqual(values[0,0,1,2],2.)
        self.assertEqual(values[0,0,2,1],6.)
        self.assertEqual(values[1,1,2,1],3.5)
        self.assertTrue(np.isnan(values[1,:,:,0]).all())
        with self.assertRaisesRegex(ValueError,'Conflicting'):
            viz._area_table([row(),row('BI',p_kPa=9.2)],False)

    def test_pilot_and_speed_rows_are_inshore_m4(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            field = root/'field.npz'
            field.touch()
            rows = [row('RR'), row(), row('BB','offshore'), row('BB',mesh=3), row(model='QLV')]
            files = {r['case_id']:field for r in rows}
            with patch.object(viz,'_load',side_effect=lambda r,p,f:(r,None,None)), \
                 patch.object(viz,'_maps') as maps, patch.object(viz,'_speed') as speed, \
                 patch.object(viz,'_areas') as areas:
                viz.generate(root,rows,[],files)
            self.assertEqual([r[0] for r in maps.call_args.args[2]],rows[:2])
            self.assertEqual(speed.call_args.args[1],rows[:2])
            self.assertEqual(areas.call_args.args[1],rows[:3]+rows[4:])
            self.assertEqual(areas.call_count,2)

    def test_vtk_name_and_header_follow_mesh(self):
        nodes = np.array([p for p in itertools.product((-1,0,1),repeat=3) if p.count(0)<=1])
        sample = dict(X=nodes,U=np.zeros_like(nodes),conn=np.arange(20)[None,:],
                      sigma=np.zeros((1,8,3,3)))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for level in (3,4):
                case = row(mesh=level)
                viz._vtk(root,case,sample)
                target = root/'vtk'/f'20-09D500-BB_M{level}_NL.vtk'
                self.assertIn(f'NL M{level} quarter',target.read_text(encoding='ascii'))
            with self.assertRaises(ValueError):
                viz._mesh_label([row(mesh=3),row(mesh=4)])

    def test_one_area_skips_comparison_and_cleans_stale_views(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'plots').mkdir()
            for name in ('cross_response.pdf','pressure_sources.png'):
                (root/'plots'/name).touch()
            with patch.object(viz,'_save') as save:
                self.assertEqual(viz.generate(root,[row()],[],{}),[])
                save.assert_not_called()


if __name__ == '__main__':
    unittest.main()
