"""Standalone screening regression. Run with python -B test_dual_deadline.py."""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import dual
from independent_area import enumerate_ideals, indexed_problem


def unit_chains(n):
    return {
        'regions': [[0, 0, 1, 1]],
        'blocks': [dict(entries=1, width=1, height=1) for _ in range(n)],
        'initial': dict(done=0, active=[]),
        'predecessor_masks': [v for i in range(n) for v in (0, 1 << (2*i))],
    }


class ScreeningDeadline(unittest.TestCase):
    def test_independent_3200(self):
        result = dual.screen(unit_chains(3200), 1.5)
        self.assertIn(result['status'], ('UNKNOWN', 'RELAXED_FIT'))
        if result['status'] == 'RELAXED_FIT':
            self.assertEqual(result['attained_peak'], 1)

    def test_expired_clock(self):
        model = unit_chains(1)
        with patch.object(dual, 'perf_counter', return_value=0.0) as clock:
            self.assertEqual(dual.screen(model, 1.5)['status'], 'RELAXED_FIT')
        # Expire at each clock read after entry, through projection, the greedy
        # word, assembly, and final delivery. The first trace is [0.0, 1.51].
        for on_time_reads in range(1, clock.call_count):
            with self.subTest(on_time_reads=on_time_reads):
                with patch.object(dual, 'perf_counter', side_effect=[0.0]*on_time_reads + [1.51]):
                    result = dual.screen(model, 1.5)
                self.assertEqual(result['status'], 'UNKNOWN')
                self.assertEqual(result['seconds'], 1.51)
                self.assertNotIn('release_order', result)

    def test_single_chain(self):
        result = dual.screen(unit_chains(1), 1.5)
        self.assertEqual((result['status'], result['attained_peak'], result['release_order']),
                         ('RELAXED_FIT', 1, [0]))

    def test_random_handoff_n80_s0(self):
        fixture = dual.ROOT / 'fixtures/random_handoff_n80_s0.json'
        model = json.loads(fixture.read_text())['model']
        # Build the archived source for the local host without replacing its frozen Linux binary.
        with tempfile.TemporaryDirectory() as tmp:
            solver = Path(tmp) / 'peak_area'
            subprocess.run(['c++', '-std=c++20', '-O3', str(dual.ROOT / 'native/peak_area.cpp'),
                            '-o', str(solver)], check=True)
            with patch.object(dual, 'PEAK_SOLVER', solver):
                result = dual.screen(model, 1.5)
        self.assertEqual((result['status'], result['minimum_peak_area'], result['capacity']),
                         ('NO', 19, 18))
        core = result['owners']
        self.assertEqual(len(set(core)), 15)
        def peak(owners):
            return enumerate_ideals(owners, *indexed_problem(model, owners))['minimum_peak_area']
        self.assertEqual(peak(core), 19)
        for i in range(len(core)):
            self.assertLessEqual(peak(core[:i]+core[i+1:]), 18)


if __name__ == '__main__':
    unittest.main(verbosity=2)
