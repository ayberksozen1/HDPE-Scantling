"""Run from the package directory with python -m unittest discover -s tests."""
import json
import struct
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import cpu_map as cm


def record(cpu, group=0, flags=0):
    return struct.pack('<IIIHBB3xB12x', 32, 0, 1000+group*64+cpu, group, cpu, cpu//2, flags)


class CoreMapTests(unittest.TestCase):
    def test_epyc_groups(self):
        for sizes in [(48, 48), (64, 32)]:
            data = b''.join(record(cpu, g) for g, n in enumerate(sizes) for cpu in range(n))
            rec = list(cm._records(data))
            with patch.object(cm.sys, 'platform', 'win32'), patch.object(cm, '_windows', return_value=rec):
                selected = cm.plan(40)
                self.assertEqual(cm.capacity(), 48)
            self.assertEqual(len(selected), 40)
            self.assertEqual(len({(v['group'], v['core']) for v in selected}), 40)
            self.assertEqual({v['group'] for v in selected}, {0, 1})
            self.assertEqual(json.loads(json.dumps(selected)), selected)

    def test_small_pc(self):
        data = b''.join(record(cpu) for cpu in range(8))
        with patch.object(cm.sys, 'platform', 'win32'), patch.object(cm, '_windows', return_value=list(cm._records(data))):
            self.assertEqual(cm.capacity(), 4)
            self.assertEqual([x['cpu'] for x in cm.plan(4)], [0, 2, 4, 6])
            self.assertEqual(cm.plan(40)[4:], [None]*36)

    @unittest.skipUnless(cm.C.sizeof(cm.C.c_void_p) == 8, "64-bit ctypes required")
    def test_windows_topology_api(self):
        from unittest.mock import MagicMock
        data = b''.join(record(i, g) for g in (0, 1) for i in range(48))
        api = MagicMock()
        def query(buf, size, count, process, flags):
            count._obj.value = len(data)
            if buf is None:
                return False
            self.assertEqual(len(data), size)
            cm.C.memmove(buf, data, size)
            return True
        def groups(process, n, gs):
            n._obj.value = 2
            gs[0], gs[1] = 0, 1
            return True
        def thread(thread, target):
            target._obj.mask = (1 << 48)-1
            target._obj.group = 0
            return True
        def masks(process, pm, sm):
            pm._obj.value = sm._obj.value = (1<<48)-1
            return True
        def job(process, job, flag):
            flag._obj.value = 1
            return True
        def limits(job, info, arr, size, actual):
            self.assertEqual(info, 14)
            arr[0].group = 0
            arr[0].mask = (1<<42)-1
            arr[1].group = 1
            arr[1].mask = (1<<38)-1
            actual._obj.value = cm.C.sizeof(cm._Affinity) * 2
            return True
        api.GetSystemCpuSetInformation.side_effect = query
        api.GetProcessGroupAffinity.side_effect = groups
        api.GetThreadGroupAffinity.side_effect = thread
        api.GetProcessAffinityMask.side_effect = masks
        api.IsProcessInJob.side_effect = job
        api.QueryInformationJobObject.side_effect = limits
        with patch.object(cm.sys, 'platform', 'win32'), patch.object(cm.C, 'WinDLL', return_value=api, create=True):
            self.assertEqual(cm.capacity(), 40)
            self.assertEqual(len({t['id'] for t in cm.plan(40)}), 40)
            self.assertEqual(cm.plan(41)[-1], None)
            api.IsProcessInJob.side_effect = None
            self.assertEqual(cm.capacity(), 48)

    def test_constraints(self):
        data = struct.pack('<II', 8, 77) + b''.join(record(i, flags=f)
                    for i, f in enumerate((0, 1, 2, 6, 8, 0, 0, 0)))
        rec = list(cm._records(data))
        self.assertEqual([r['cpu'] for r in rec], [0, 3, 5, 6, 7])
        r = cm._eligible(rec, {0}, 0, 0xfe, {0:0xfb}, {1003,1005,1006}, {1005,1007})
        self.assertEqual([v['cpu'] for v in r], [5])
        self.assertEqual(cm._choose(r, 2), [r[0], None])
        self.assertFalse(cm._eligible(rec, {1}, 0, 0xff, {}, set(), set()))
        with self.assertRaises(ValueError):
            list(cm._records(record(0)[:-1]))

    def test_fallback(self):
        with patch.object(cm.sys, 'platform', 'win32'), patch.object(cm, '_windows', side_effect=OSError):
            self.assertEqual(cm.plan(40), [None]*40)
            self.assertEqual(cm.capacity(), 0)
            with patch.object(cm.mp, 'parent_process', return_value=object()):
                self.assertIn('FALLBACK', cm.pin({'cpu': 2}))
        self.assertEqual(cm.pin(None), 'OS_SCHEDULED')
        with patch.object(cm.mp, 'parent_process', return_value=None):
            self.assertEqual(cm.pin({'cpu': 2}), 'OS_SCHEDULED')

    def test_thread_only(self):
        from unittest.mock import MagicMock
        rec = list(cm._records(record(62, 1)))
        api = MagicMock()
        api.SetThreadGroupAffinity.return_value = 1
        with patch.object(cm.sys, 'platform', 'win32'), patch.object(cm.mp, 'parent_process', return_value=object()), \
             patch.object(cm, '_windows', return_value=rec), patch.object(cm.C, 'WinDLL', return_value=api, create=True):
            self.assertEqual(cm.pin(rec[0]), 'PIN_GROUP_1_CORE_31_CPU_62')
            t = api.SetThreadGroupAffinity.call_args.args[1]._obj
            self.assertEqual((t.group,t.mask), (1,1<<62))
            api.SetProcessAffinityMask.assert_not_called()


if __name__ == '__main__':
    unittest.main()
