"""Check the local session boundaries and shared report calculations."""
from pathlib import Path
import json
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import studio
import projects


class WorkspaceFlow(unittest.TestCase):
    def setUp(self):
        cache = patch.object(studio, '_transfers', {})
        cache.start()
        self.addCleanup(cache.stop)
        self.sample = {'a':dict(studio.DEFAULTS), 'workspace':'fem',
                       'id':'demo','view':{'family':'stress', 'dataset':'manual_NL_M3'},
                       'meta':{'name':'Trial · İstanbul'}}

    def test_move_to_tab_once(self):
        token = studio.issue_transfer(self.sample)
        self.assertRegex(token, '^[a-f0-9]{36}$')
        self.assertEqual(studio.receive_transfer(token), self.sample)
        with self.assertRaises(ValueError):
            studio.receive_transfer(token)

    def test_transfer_timeout(self):
        with patch.object(studio.time,'monotonic',return_value=10.):
            key = studio.issue_transfer(self.sample)
        with patch.object(studio.time,'monotonic',return_value=131.):
            with self.assertRaises(ValueError):
                studio.receive_transfer(key)
        self.assertNotIn(key,studio._transfers)

    def test_same_applied_loads(self):
        for method in ('manual','rina','bv','both','iso','all'):
            for zone in ('bottom','side'):
                a = dict(studio.DEFAULTS, pressure_mode=method, zone=zone)
                rule = studio.class_calculation(a)
                fe = studio.check(a)
                self.assertEqual(rule['loads'],fe['loads'])
                self.assertEqual(rule['iso_cross'],fe['iso_cross'])
                self.assertEqual(rule['rules'],fe['rules'])

    def test_illustrative_import(self):
        source=studio.ROOT/'reference'/'Workboat_9m.hdpe.json'
        obj=projects.validate(json.loads(source.read_text('utf-8')))
        self.assertEqual(obj['workspace'],'fem')
        self.assertFalse(obj['run'])
        self.assertEqual([x['id'] for x in studio.check(obj['a'])['loads']],['rina','bv','iso'])
