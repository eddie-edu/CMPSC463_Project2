# Kim Tram-Phan
# Healthcare Provider Finder - Member 2
# Insurance cost estimates and weighted top-k clinic recommendations.

# Uses the team's fictional healthcare_dataset.json and Jason's routing module.
# All prices and insurance rules are simplified demonstration assumptions, not
# real insurance quotes.

import heapq
import json
import math
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

from healthcare_routing import build_graph, dijkstra


DEFAULT_WEIGHTS = (0.50, 0.30, 0.20)  # cost, distance, appointment wait


def estimate_patient_cost(price, copay, deductible_remaining, coinsurance):
    # Simplified out-of-pocket estimate for one medical service (USD).

    # Patient pays the remaining deductible first; then the copay; then
    # coinsurance on the amount left after those two payments. The total cannot
    # exceed the service price. Real insurance policies can work differently.

    values = (price, copay, deductible_remaining)
    if any(not math.isfinite(x) or x < 0 for x in values):
        raise ValueError("Price, copay, and deductible must be nonnegative")
    if not math.isfinite(coinsurance) or not 0 <= coinsurance <= 1:
        raise ValueError("Coinsurance must be between 0 and 1")

    deductible_paid = min(price, deductible_remaining)
    remaining = price - deductible_paid
    copay_paid = min(copay, remaining)
    remaining -= copay_paid
    return round(deductible_paid + copay_paid + remaining * coinsurance, 2)


def _earliest_feasible_slot(slots, patient, service, travel_minutes):
    # Find the first clinic slot allowing travel AND the full visit in one window.
    earliest_departure = datetime.fromisoformat(patient["earliest_departure"])
    for slot in slots:  # Already sorted by (start time, slot ID)
        if slot["service"] != service or slot["booked"] >= slot["capacity"]:
            continue
        starts = datetime.fromisoformat(slot["start"])
        departure = starts - timedelta(minutes=travel_minutes)
        finishes = starts + timedelta(minutes=slot["duration_minutes"])
        if departure < earliest_departure:
            continue
        if any(datetime.fromisoformat(window["start"]) <= departure
               and finishes <= datetime.fromisoformat(window["end"])
               for window in patient["availability_windows"]):
            return slot, departure, finishes
    return None


def eligible_clinics(data, patient_id, max_miles=40):
    # Clinics matching service, insurance, travel cap, and a feasible slot.

    # A clinic over the patient's budget is *not* hidden; it is flagged so the
    # patient can compare its cost instead of silently losing the option.

    if max_miles <= 0:
        raise ValueError("Maximum travel distance must be positive")
    patient = next((p for p in data["patients"] if p["id"] == patient_id), None)
    if patient is None:
        raise ValueError("Unknown patient: " + patient_id)
    plan = next((p for p in data["insurance_plans"] if p["id"] == patient["plan_id"]), None)
    if plan is None:
        raise ValueError("Unknown insurance plan: " + patient["plan_id"])

    graph = build_graph(data)
    miles, _ = dijkstra(graph, patient["start_town"], "miles")
    minutes, _ = dijkstra(graph, patient["start_town"], "minutes")
    slots_by_clinic = defaultdict(list)
    for slot in sorted(data["slots"], key=lambda s: (s["start"], s["id"])):
        slots_by_clinic[slot["clinic_id"]].append(slot)

    choices = []
    for clinic in data["clinics"]:
        town = clinic["town"]
        if patient["requested_service"] not in clinic["services"]:
            continue
        if patient["plan_id"] not in clinic["accepted_plan_ids"]:
            continue
        if not math.isfinite(miles[town]) or miles[town] > max_miles:
            continue

        found = _earliest_feasible_slot(
            slots_by_clinic[clinic["id"]], patient,
            patient["requested_service"], minutes[town]
        )
        if found is None:
            continue
        slot, departure, finishes = found
        cost = estimate_patient_cost(
            clinic["service_prices"][patient["requested_service"]],
            plan["copay"], patient["deductible_remaining"], plan["coinsurance"]
        )
        wait_hours = (datetime.fromisoformat(slot["start"]) -
                      datetime.fromisoformat(patient["earliest_departure"])).total_seconds() / 3600
        choices.append({
            "clinic_id": clinic["id"], "clinic_name": clinic["name"],
            "town": town, "estimated_cost": cost,
            "within_budget": cost <= patient["budget"],
            "budget": patient["budget"], "insurance_plan": plan["name"],
            "distance_miles": miles[town], "travel_minutes": minutes[town],
            "wait_hours": round(wait_hours, 2),
            "appointment_id": slot["id"], "appointment_start": slot["start"],
            "depart_at": departure.isoformat(timespec="minutes"),
            "finish_at": finishes.isoformat(timespec="minutes")
        })
    return choices


def _validated_weights(weights):
    if len(weights) != 3 or any(not math.isfinite(w) or w < 0 for w in weights):
        raise ValueError("Provide three nonnegative weights: cost, distance, wait")
    total = sum(weights)
    if total <= 0:
        raise ValueError("At least one ranking weight must be positive")
    return tuple(w / total for w in weights)


def top_k_clinics(candidates, k, score_field="weighted_score"):
    # Keep the k smallest scores using a heap (O(n log k) selection).
    if k < 1:
        raise ValueError("k must be at least 1")
    return heapq.nsmallest(
        k, candidates, key=lambda clinic: (clinic[score_field], clinic["clinic_id"])
    )


def compare_rankings(data, patient_id, k=3, max_miles=40, weights=DEFAULT_WEIGHTS):
    # Weighted, cost-only, and distance-only top-k results on the SAME clinics.

    # All three lists are restricted to clinics that accept insurance and have a
    # feasible appointment. Smaller scores are better. Cost is normalized by the
    # larger of the candidate maximum and the patient's budget, distance by the
    # travel cap, and wait by the longest candidate wait (with a minimum of 1 h).

    if k < 1:
        raise ValueError("k must be at least 1")
    cost_weight, distance_weight, wait_weight = _validated_weights(weights)
    choices = eligible_clinics(data, patient_id, max_miles)
    if not choices:
        return {"eligible_count": 0, "weighted": [], "cost_only": [],
                "distance_only": [], "weights": (cost_weight, distance_weight, wait_weight)}

    largest_cost = max(max(c["estimated_cost"] for c in choices),
                       max(c["budget"] for c in choices), 1)
    largest_wait = max(max(c["wait_hours"] for c in choices), 1)
    for clinic in choices:
        cost_score = clinic["estimated_cost"] / largest_cost
        distance_score = clinic["distance_miles"] / max_miles
        wait_score = clinic["wait_hours"] / largest_wait
        clinic["weighted_score"] = (cost_weight * cost_score +
                                    distance_weight * distance_score +
                                    wait_weight * wait_score)
        clinic["cost_score"] = cost_score
        clinic["distance_score"] = distance_score
        clinic["wait_score"] = wait_score

    return {
        "eligible_count": len(choices),
        "weighted": top_k_clinics(choices, k, "weighted_score"),
        "cost_only": top_k_clinics(choices, k, "estimated_cost"),
        "distance_only": top_k_clinics(choices, k, "distance_miles"),
        "weights": (cost_weight, distance_weight, wait_weight)
    }


def rank_clinics(data, patient_id, k=3, max_miles=40, weights=DEFAULT_WEIGHTS):
    # Return only the weighted top-k list (convenient for the team app).
    return compare_rankings(data, patient_id, k, max_miles, weights)["weighted"]


def main():
    dataset = Path(__file__).with_name("healthcare_dataset.json")
    data = json.loads(dataset.read_text(encoding="utf-8"))
    patient_id = "P019"
    results = compare_rankings(data, patient_id)
    print("Patient:", patient_id, "| Eligible clinics:", results["eligible_count"])
    for approach in ("weighted", "cost_only", "distance_only"):
        print("\n" + approach.upper() + " TOP CLINICS")
        for clinic in results[approach]:
            print("{}: ${:.2f}, {} miles, {:.1f} h wait, slot {}".format(
                clinic["clinic_name"], clinic["estimated_cost"],
                clinic["distance_miles"], clinic["wait_hours"],
                clinic["appointment_id"]))


if __name__ == "__main__":
    main()
