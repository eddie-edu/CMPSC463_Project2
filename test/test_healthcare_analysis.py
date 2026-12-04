# JASON BAFFOUR
# Test the appointment and routing comparisons
import copy
import json
import unittest
import sys
from pathlib import Path

# Tests live in test/; the modules and dataset live in src/.
SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))

from healthcare_analysis import (
    baseline_appointment,
    selected_slot_feasible,
    appointment_comparison,
    all_towns_comparison,
    path_miles
)


class TestHealthcareAnalysis(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads((SRC / "healthcare_dataset.json").read_text())

    def test_baseline_can_pick_infeasible_travel(self):
        # Verify that ignoring travel can select an appointment the patient cannot attend
        patient = next(p for p in self.data['patients'] if p['id'] == 'P003')
        slot = baseline_appointment(self.data, patient)
        self.assertIsNotNone(slot)
        self.assertFalse(selected_slot_feasible(self.data, patient, slot, 40))

    def test_baseline_vs_actual_handles_no_slot(self):
        # Verify that both methods return no appointment when there are no slots
        data = copy.deepcopy(self.data)
        data['slots'] = []
        records = appointment_comparison(data)
        self.assertEqual(len(records), len(data['patients']))
        self.assertTrue(all(r['baseline_slot'] is None and r['actual_slot'] is None for r in records))

    def test_path_miles(self):
        # Check that the total distance is calculated correctly
        graph = {'A': [('B', 3, 7)], 'B': [('A', 3, 7), ('C', 5, 9)], 'C': [('B', 5, 9)]}
        self.assertEqual(path_miles(graph, ['A', 'B', 'C']), 8)
        self.assertEqual(path_miles(graph, ['A']), 0)

    def test_all_towns(self):
        # Verify the number of towns and compare BFS distances with Dijkstra
        result = all_towns_comparison(self.data)
        self.assertEqual(result['towns'], len(self.data['towns']))
        self.assertTrue(all(r['extra_miles'] >= 0 for r in result['pairs']))
        self.assertEqual(result['bfs_longer_pairs'], sum(r['extra_miles'] > 0 for r in result['pairs']))


if __name__ == '__main__':
    unittest.main()

