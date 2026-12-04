# Eddie Heller
# Healthcare Provider Finder
# Manual toy-example checks and automated verification for batch allocation.

import copy
import json
import random
import sys
import unittest
from datetime import datetime
from pathlib import Path

# Tests live in test/; the modules and dataset live in src/.
SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))

from healthcare_allocation import (
    allocation_metrics, blocking_pairs, build_allocation_problem,
    build_surge_scenario, first_come_first_served, gale_shapley_capacitated,
    run_batch
)
from healthcare_cost import slot_fits

# Hand-worked toy example (report section 5).
# Slot A has 2 places and slot B has 1. Both clinics rank patients by
# urgency: P1 (5) > P4 (4) > P3 (2) > P2 (1). Everyone prefers A to B,
# except P4, who can only reach A.
TOY_PREFS = {"P1": ["A", "B"], "P2": ["A", "B"], "P3": ["A", "B"], "P4": ["A"]}
TOY_ORDER = {"P1": 0, "P4": 1, "P3": 2, "P2": 3}
TOY_PRIORITY = {"A": dict(TOY_ORDER), "B": {p: TOY_ORDER[p] for p in ("P1", "P2", "P3")}}
TOY_CAPACITY = {"A": 2, "B": 1}


def serial_dictatorship(preferences, order, capacity):
    # Test oracle: when every slot ranks patients in the SAME order, the
    # unique stable matching lets patients pick in that order.
    return first_come_first_served(preferences, capacity, order)


def random_problem(rng, patients=12, slots=6, shared_order=False):
    names = ["P%02d" % i for i in range(patients)]
    slot_ids = ["S%d" % i for i in range(slots)]
    preferences = {p: rng.sample(slot_ids, rng.randint(0, slots)) for p in names}
    global_order = rng.sample(names, len(names))
    priority = {}
    for s in slot_ids:
        applicants = [p for p in names if s in preferences[p]]
        ranked = ([p for p in global_order if p in applicants] if shared_order
                  else rng.sample(applicants, len(applicants)))
        priority[s] = {p: r for r, p in enumerate(ranked)}
    capacity = {s: rng.randint(0, 3) for s in slot_ids}
    return preferences, priority, capacity, global_order


class TestToyExample(unittest.TestCase):
    def test_gale_shapley_by_hand(self):
        # Trace (free queue P1, P2, P3, P4; bumped patients rejoin at the back):
        # P1->A held; P2->A held; P3->A bumps P2 (A: P1, P3);
        # P4->A bumps P3 (A: P1, P4); P2->B held; P3->B bumps P2;
        # P2 has no slots left and stays unmatched.
        matching = gale_shapley_capacitated(TOY_PREFS, TOY_PRIORITY, TOY_CAPACITY)
        self.assertEqual(matching, {"P1": "A", "P4": "A", "P3": "B", "P2": None})
        self.assertEqual(blocking_pairs(matching, TOY_PREFS, TOY_PRIORITY, TOY_CAPACITY), [])

    def test_fcfs_by_hand(self):
        # Arrival P2, P3, P1, P4: the two least urgent fill A, P1 settles for
        # B, and the urgent P4 is left with nothing.
        matching = first_come_first_served(TOY_PREFS, TOY_CAPACITY, ["P2", "P3", "P1", "P4"])
        self.assertEqual(matching, {"P2": "A", "P3": "A", "P1": "B", "P4": None})
        self.assertEqual(
            sorted(blocking_pairs(matching, TOY_PREFS, TOY_PRIORITY, TOY_CAPACITY)),
            [("P1", "A"), ("P4", "A")])


class TestAlgorithmProperties(unittest.TestCase):
    def check_valid(self, matching, preferences, capacity):
        load = {}
        for patient, slot in matching.items():
            if slot is not None:
                self.assertIn(slot, preferences[patient])
                load[slot] = load.get(slot, 0) + 1
        for slot, count in load.items():
            self.assertLessEqual(count, capacity[slot])

    def test_random_problems_are_stable_and_within_capacity(self):
        rng = random.Random(463)
        for _ in range(300):
            prefs, priority, capacity, _ = random_problem(rng)
            matching = gale_shapley_capacitated(prefs, priority, capacity)
            self.check_valid(matching, prefs, capacity)
            self.assertEqual(blocking_pairs(matching, prefs, priority, capacity), [])

    def test_shared_ranking_matches_serial_dictatorship(self):
        rng = random.Random(7)
        for _ in range(300):
            prefs, priority, capacity, order = random_problem(rng, shared_order=True)
            self.assertEqual(gale_shapley_capacitated(prefs, priority, capacity),
                             serial_dictatorship(prefs, order, capacity))

    def test_empty_lists_and_zero_capacity(self):
        matching = gale_shapley_capacitated({"P1": [], "P2": ["A"]},
                                            {"A": {"P2": 0}}, {"A": 0})
        self.assertEqual(matching, {"P1": None, "P2": None})


class TestOnDataset(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads((SRC / "healthcare_dataset.json").read_text(encoding="utf-8"))
        cls.surge = build_surge_scenario(cls.data, n_patients=60, seed=7)

    def test_input_data_not_modified(self):
        before = copy.deepcopy(self.data)
        surge = build_surge_scenario(self.data, n_patients=40, seed=1)
        run_batch(surge, seed=3)
        self.assertEqual(self.data, before)

    def test_every_assignment_is_a_real_appointment(self):
        result = run_batch(self.surge, seed=0)
        patients = {p["id"]: p for p in self.surge["patients"]}
        slots = {s["id"]: s for s in self.surge["slots"]}
        clinics = {c["id"]: c for c in self.surge["clinics"]}
        for algorithm in ("gale_shapley", "fcfs"):
            for pid, sid in result[algorithm].items():
                if sid is None:
                    continue
                patient, slot = patients[pid], slots[sid]
                option = result["problem"]["options"][(pid, sid)]
                self.assertIn(patient["plan_id"], clinics[slot["clinic_id"]]["accepted_plan_ids"])
                self.assertLessEqual(option["estimated_cost"], patient["budget"])
                self.assertLessEqual(option["distance_miles"], 40)
                self.assertIsNotNone(slot_fits(slot, patient, patient["requested_service"],
                                               option["travel_minutes"]))

    def test_clinic_priority_urgency_then_distance(self):
        problem = build_allocation_problem(self.surge)
        for slot, ranks in problem["priority"].items():
            ordered = sorted(ranks, key=ranks.get)
            keys = [(-problem["urgency"][p], problem["options"][(p, slot)]["distance_miles"])
                    for p in ordered]
            self.assertEqual(keys, sorted(keys))

    def test_gale_shapley_beats_fcfs_on_surge(self):
        result = run_batch(self.surge, seed=0)
        gs = allocation_metrics(result["problem"], result["gale_shapley"])
        fcfs = allocation_metrics(result["problem"], result["fcfs"])
        self.assertEqual(gs["blocking_pairs"], 0)
        self.assertGreater(fcfs["blocking_pairs"], 0)
        self.assertLessEqual(gs["urgent_unmatched"], fcfs["urgent_unmatched"])

    def test_surge_patients_share_one_day(self):
        days = {datetime.fromisoformat(p["earliest_departure"]).date()
                for p in self.surge["patients"]}
        self.assertEqual(len(days), 1)
        self.assertEqual(len(self.surge["patients"]), 60)


if __name__ == "__main__":
    unittest.main()
