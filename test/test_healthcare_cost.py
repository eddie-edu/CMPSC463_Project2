# Kim Tram-Phan
# Healthcare Provider Finder - Member 2
# Checks for Kim's insurance cost estimation and clinic ranking.

import copy
import json
import unittest
import sys
from pathlib import Path

# Tests live in test/; the modules and dataset live in src/.
SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))

from healthcare_cost import (
    estimate_patient_cost, eligible_clinics, top_k_clinics,
    compare_rankings, rank_clinics
)


class TestHealthcareCost(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(
            (SRC / "healthcare_dataset.json").read_text(encoding="utf-8")
        )

    def test_manual_cost_example(self):
        # $200 charge -> $50 deductible + $25 copay + 20% of remaining $125.
        self.assertEqual(estimate_patient_cost(200, 25, 50, 0.20), 100.0)
        self.assertEqual(estimate_patient_cost(100, 25, 200, 0.20), 100.0)
        self.assertEqual(estimate_patient_cost(100, 20, 0, 0.25), 40.0)

    def test_cost_rejects_invalid_values(self):
        with self.assertRaises(ValueError):
            estimate_patient_cost(100, 20, 0, 1.2)

    def test_insurance_and_appointment_feasibility(self):
        patient = next(p for p in self.data["patients"] if p["id"] == "P019")
        results = eligible_clinics(self.data, "P019", 40)
        self.assertTrue(results)
        clinics_by_id = {c["id"]: c for c in self.data["clinics"]}
        for result in results:
            clinic = clinics_by_id[result["clinic_id"]]
            self.assertIn(patient["plan_id"], clinic["accepted_plan_ids"])
            self.assertIn(patient["requested_service"], clinic["services"])
            self.assertLessEqual(result["distance_miles"], 40)
            self.assertLessEqual(result["depart_at"], result["appointment_start"])
            self.assertEqual(result["within_budget"],
                             result["estimated_cost"] <= patient["budget"])

    def test_top_k_uses_smallest_scores(self):
        toy = [
            {"clinic_id": "C03", "weighted_score": .8},
            {"clinic_id": "C02", "weighted_score": .2},
            {"clinic_id": "C01", "weighted_score": .2},
            {"clinic_id": "C04", "weighted_score": .5}
        ]
        self.assertEqual([c["clinic_id"] for c in top_k_clinics(toy, 2)],
                         ["C01", "C02"])

    def test_three_rankings_same_eligible_pool(self):
        results = compare_rankings(self.data, "P019", k=3)
        self.assertEqual(len(results["weighted"]), min(3, results["eligible_count"]))
        self.assertEqual(len(results["cost_only"]), min(3, results["eligible_count"]))
        self.assertEqual(len(results["distance_only"]), min(3, results["eligible_count"]))
        self.assertEqual(results["weighted"], rank_clinics(self.data, "P019", k=3))
        self.assertEqual(results["eligible_count"], 4)
        self.assertNotEqual(results["weighted"][0]["clinic_id"],
                            results["cost_only"][0]["clinic_id"])
        self.assertEqual([c["estimated_cost"] for c in results["cost_only"]],
                         sorted(c["estimated_cost"] for c in results["cost_only"]))
        self.assertEqual([c["distance_miles"] for c in results["distance_only"]],
                         sorted(c["distance_miles"] for c in results["distance_only"]))

    def test_unreachable_patient_and_no_slots(self):
        # P008 requests dental care in an isolated region where it is not offered.
        self.assertEqual(eligible_clinics(self.data, "P008"), [])
        altered = copy.deepcopy(self.data)
        altered["slots"] = []
        self.assertEqual(compare_rankings(altered, "P001")["eligible_count"], 0)

    def test_bad_patient_and_weights(self):
        with self.assertRaises(ValueError):
            eligible_clinics(self.data, "UNKNOWN")
        with self.assertRaises(ValueError):
            compare_rankings(self.data, "P001", weights=(0, 0, 0))
        with self.assertRaises(ValueError):
            compare_rankings(self.data, "P001", k=0)


if __name__ == "__main__":
    unittest.main()
