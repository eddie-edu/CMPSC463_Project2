# Eddie Heller
# Healthcare Provider Finder
# Batch appointment allocation: many patients compete for a limited number
# of appointment slots.

# Algorithm: capacitated Gale-Shapley (the "hospitals/residents" problem),
# patient-proposing. Patients rank slots with Kim's weighted score
# (cost, distance, wait); each clinic ranks patients by urgency, breaking
# ties by distance to that clinic. Baseline: first-come-first-served (FCFS).
#
# Matching is done on SLOTS, not on whole clinics: a slot is a fixed service
# at a fixed time, so every match is guaranteed to be a real appointment the
# patient can travel to and finish inside their availability window.
#
# All data is fictional. Uses Jason's routing (through Kim's cost module).

import copy
import heapq
import json
import random
import sys
from collections import deque
from datetime import datetime, timedelta
from pathlib import Path
from statistics import mean

from healthcare_cost import DEFAULT_WEIGHTS, feasible_slot_options, score_options

URGENT = 4  # urgency >= 4 (on a 1-5 scale) counts as an urgent patient


# --------------------------------------------------------------------------
# Building the matching problem from the dataset
# --------------------------------------------------------------------------

def build_allocation_problem(data, max_miles=40, weights=DEFAULT_WEIGHTS,
                             require_budget=True):
    # Turn the dataset into the four inputs of a matching problem.
    #
    # Input:  dataset, travel cap (miles), ranking weights, and whether slots
    #         over the patient's budget are left off their list.
    # Output: dict with
    #   preferences {patient: [slot, ...]}       best first
    #   priority    {slot: {patient: rank}}      0 = clinic's top patient
    #   capacity    {slot: open places}
    #   options     {(patient, slot): details}   cost, miles, wait, ...
    #   urgency     {patient: 1-5}
    #
    # Time: O(P * (S log S + V log V)) for P patients, S slots and V towns
    # (two Dijkstra runs and one sort of feasible slots per patient), plus
    # O(L log L) to rank applicants, where L = total preference-list length.

    preferences, options = {}, {}
    applicants = {}  # slot -> [(priority key, patient)]
    urgency = {p["id"]: p.get("urgency", 1) for p in data["patients"]}

    for patient in data["patients"]:
        pid = patient["id"]
        slot_options = feasible_slot_options(data, pid, max_miles)
        if require_budget:
            slot_options = [o for o in slot_options if o["within_budget"]]
        score_options(slot_options, max_miles, weights)
        slot_options.sort(key=lambda o: (o["weighted_score"],
                                         o["appointment_start"], o["appointment_id"]))
        preferences[pid] = [o["appointment_id"] for o in slot_options]
        for o in slot_options:
            options[(pid, o["appointment_id"])] = o
            # Clinic priority: most urgent first, then nearest, then ID.
            key = (-urgency[pid], o["distance_miles"], pid)
            applicants.setdefault(o["appointment_id"], []).append((key, pid))

    priority = {slot: {pid: rank for rank, (_, pid) in enumerate(sorted(people))}
                for slot, people in applicants.items()}
    capacity = {s["id"]: s["capacity"] - s["booked"] for s in data["slots"]}
    return {"preferences": preferences, "priority": priority,
            "capacity": capacity, "options": options, "urgency": urgency}


# --------------------------------------------------------------------------
# Algorithms
# --------------------------------------------------------------------------

def gale_shapley_capacitated(preferences, priority, capacity, trace=None):
    # Patient-proposing deferred acceptance with slot capacities.
    #
    # Input:  preferences {patient: [slot, ...]} best first,
    #         priority {slot: {patient: rank}} (smaller rank = preferred),
    #         capacity {slot: places}.
    # Output: matching {patient: slot or None}. The result is STABLE: no
    #         patient and slot would both rather be matched to each other.
    #
    # Each free patient proposes to the next slot on their list. The slot
    # keeps its best `capacity` proposers so far (a max-heap on rank, so the
    # worst held patient is on top) and rejects the rest. A rejected patient
    # moves on to their next choice.
    #
    # Time: every patient proposes to each slot at most once, so there are at
    # most L proposals (L = total preference-list length <= P * S). Each one
    # costs O(log c) heap work for slot capacity c: O(L log c) in total,
    # which is O(P * S) when every slot has capacity 1.
    #
    # If `trace` is a list, one (proposal, result, holds) row is appended per
    # step so the run can be printed and compared with a hand trace.

    def log(proposal, result):
        if trace is not None:
            holds = {s: [p for _, p in sorted(held[s], reverse=True)] for s in held}
            trace.append((proposal, result, holds))

    next_choice = {p: 0 for p in preferences}
    held = {s: [] for s in capacity}  # slot -> heap of (-rank, patient)
    matching = {p: None for p in preferences}
    free = deque(sorted(preferences))

    while free:
        patient = free.popleft()
        if next_choice[patient] >= len(preferences[patient]):
            log(patient, "list used up, stays unmatched")
            continue  # list exhausted: patient stays unmatched
        slot = preferences[patient][next_choice[patient]]
        next_choice[patient] += 1
        rank = priority[slot][patient]
        heap = held[slot]

        if len(heap) < capacity[slot]:
            heapq.heappush(heap, (-rank, patient))
            matching[patient] = slot
            log(patient + " -> " + slot, slot + " has room")
        elif heap and -heap[0][0] > rank:
            # Slot is full but prefers this patient to its worst held one.
            _, bumped = heapq.heapreplace(heap, (-rank, patient))
            matching[patient] = slot
            matching[bumped] = None
            free.append(bumped)
            log(patient + " -> " + slot, "%s is full, prefers %s, bumps %s" % (slot, patient, bumped))
        else:
            free.append(patient)  # rejected: try the next slot
            log(patient + " -> " + slot, slot + " is full, rejects " + patient)
    return matching


def first_come_first_served(preferences, capacity, arrival_order, trace=None):
    # Baseline: patients arrive one at a time and book their best slot that
    # still has room. Ignores urgency entirely.
    #
    # Input:  preferences, capacity, and the order patients arrive in.
    # Output: matching {patient: slot or None}.
    # Time:   O(L), one pass over each preference list at most.
    # If `trace` is a list, one (patient, booked, places left) row is
    # appended per arrival.

    load = {s: 0 for s in capacity}
    matching = {p: None for p in preferences}
    for patient in arrival_order:
        for slot in preferences[patient]:
            if load[slot] < capacity[slot]:
                load[slot] += 1
                matching[patient] = slot
                break
        if trace is not None:
            left = {s: capacity[s] - load[s] for s in capacity}
            trace.append((patient, matching[patient] or "nothing", left))
    return matching


def blocking_pairs(matching, preferences, priority, capacity):
    # All (patient, slot) pairs that would both rather be together: the
    # patient prefers the slot to their current match (or is unmatched), and
    # the slot either has a free place or holds a lower-priority patient.
    # A matching with no blocking pairs is stable.
    #
    # Time: O(L) after one O(L) pass to find each slot's worst held patient.

    load = {s: 0 for s in capacity}
    worst = {}
    for patient, slot in matching.items():
        if slot is not None:
            load[slot] += 1
            worst[slot] = max(worst.get(slot, -1), priority[slot][patient])

    pairs = []
    for patient, prefs in preferences.items():
        current = matching[patient]
        for slot in prefs:
            if slot == current:
                break  # only slots the patient likes MORE than their match
            if load[slot] < capacity[slot] or worst.get(slot, -1) > priority[slot][patient]:
                pairs.append((patient, slot))
    return pairs


# --------------------------------------------------------------------------
# Measuring a matching (report section 6)
# --------------------------------------------------------------------------

def allocation_metrics(problem, matching):
    # Summary numbers for one matching. Raw weighted scores are NOT averaged
    # across patients, because each patient's scores are normalized
    # separately; we report the rank of the slot they got instead.
    preferences, urgency = problem["preferences"], problem["urgency"]
    matched = [p for p, s in matching.items() if s is not None]
    details = [problem["options"][(p, matching[p])] for p in matched]
    ranks = [preferences[p].index(matching[p]) + 1 for p in matched]
    # Urgent patients with at least one feasible slot. Those with none are
    # unmatched under ANY algorithm, so they are counted in no_feasible_slot.
    urgent = [p for p in preferences if urgency[p] >= URGENT and preferences[p]]

    def average(values):
        return round(mean(values), 2) if values else 0.0

    return {
        "patients": len(preferences),
        "matched": len(matched),
        "unmatched": len(preferences) - len(matched),
        "no_feasible_slot": sum(1 for p in preferences if not preferences[p]),
        "urgent_patients": len(urgent),
        "urgent_unmatched": sum(1 for p in urgent if matching[p] is None),
        "blocking_pairs": len(blocking_pairs(matching, preferences,
                                             problem["priority"], problem["capacity"])),
        "first_choice": sum(1 for r in ranks if r == 1),
        "avg_choice_rank": average(ranks),
        "avg_cost": average([d["estimated_cost"] for d in details]),
        "avg_miles": average([d["distance_miles"] for d in details]),
        "avg_wait_hours": average([d["wait_hours"] for d in details]),
    }


def fcfs_average_metrics(problem, seeds=range(20)):
    # FCFS depends on arrival order, so average its metrics over several
    # seeded random orders instead of trusting a single lucky/unlucky one.
    runs = []
    for seed in seeds:
        order = sorted(problem["preferences"])
        random.Random(seed).shuffle(order)
        matching = first_come_first_served(problem["preferences"],
                                           problem["capacity"], order)
        runs.append(allocation_metrics(problem, matching))
    return {key: round(mean(run[key] for run in runs), 2) for key in runs[0]}


def run_batch(data, max_miles=40, weights=DEFAULT_WEIGHTS, seed=0):
    # Convenience wrapper for the app: both algorithms on the same problem.
    problem = build_allocation_problem(data, max_miles, weights)
    order = sorted(problem["preferences"])
    random.Random(seed).shuffle(order)
    gs = gale_shapley_capacitated(problem["preferences"], problem["priority"],
                                  problem["capacity"])
    fcfs = first_come_first_served(problem["preferences"], problem["capacity"], order)
    return {"problem": problem, "gale_shapley": gs, "fcfs": fcfs,
            "fcfs_order": order}


# --------------------------------------------------------------------------
# Hand-worked toy example (report section 5)
# --------------------------------------------------------------------------

# Slot A has 2 places and slot B has 1. Both clinics rank patients by
# urgency: P1 (5) > P4 (4) > P3 (2) > P2 (1). Everyone prefers A to B,
# except P4, who can only reach A. The unit tests use the same example.
TOY_PREFS = {"P1": ["A", "B"], "P2": ["A", "B"], "P3": ["A", "B"], "P4": ["A"]}
TOY_ORDER = {"P1": 0, "P4": 1, "P3": 2, "P2": 3}
TOY_PRIORITY = {"A": dict(TOY_ORDER), "B": {p: TOY_ORDER[p] for p in ("P1", "P2", "P3")}}
TOY_CAPACITY = {"A": 2, "B": 1}
TOY_ARRIVAL = ["P2", "P3", "P1", "P4"]


def print_toy_example():
    # Print both algorithms' step-by-step runs on the toy example, in the
    # same layout as the hand traces in the report.
    trace = []
    gs = gale_shapley_capacitated(TOY_PREFS, TOY_PRIORITY, TOY_CAPACITY, trace)
    print("GALE-SHAPLEY on the toy example (A: 2 places, B: 1 place)")
    print("{:<6}{:<10}{:<34}{:<10}{}".format("step", "proposal", "result", "A holds", "B holds"))
    for step, (proposal, result, holds) in enumerate(trace, 1):
        print("{:<6}{:<10}{:<34}{:<10}{}".format(step, proposal, result,
                                                  ", ".join(holds["A"]), ", ".join(holds["B"])))
    print("matching:", gs)
    print("blocking pairs:", blocking_pairs(gs, TOY_PREFS, TOY_PRIORITY, TOY_CAPACITY))

    trace = []
    fcfs = first_come_first_served(TOY_PREFS, TOY_CAPACITY, TOY_ARRIVAL, trace)
    print()
    print("FCFS on the toy example, arrival order " + ", ".join(TOY_ARRIVAL))
    print("{:<9}{:<9}{:<9}{:<8}{}".format("arrival", "patient", "books", "A left", "B left"))
    for step, (patient, booked, left) in enumerate(trace, 1):
        print("{:<9}{:<9}{:<9}{:<8}{}".format(step, patient, booked, left["A"], left["B"]))
    print("matching:", fcfs)
    print("blocking pairs:", blocking_pairs(fcfs, TOY_PREFS, TOY_PRIORITY, TOY_CAPACITY))


# --------------------------------------------------------------------------
# Demand-surge scenario
# --------------------------------------------------------------------------

def build_surge_scenario(data, n_patients=60, seed=7, day="2027-01-11"):
    # The shared dataset spreads 20 patients over 5 days, so almost nobody
    # competes for the same slot. This returns a COPY of the data whose
    # patients are replaced by n_patients new (fictional) ones who all need
    # care on the same day. The original data is never modified.
    rng = random.Random(seed)
    towns = [town["name"] for town in data["towns"]]
    plans = data["insurance_plans"]
    first = datetime.fromisoformat(day)

    patients = []
    for i in range(n_patients):
        plan = rng.choice(plans)
        start = first.replace(hour=8) + timedelta(minutes=30 * rng.randint(0, 4))
        end = first.replace(hour=rng.choice([15, 16, 17]))
        patients.append({
            "id": "B%03d" % (i + 1),
            "start_town": rng.choice(towns),
            "plan_id": plan["id"],
            "requested_service": rng.choice(data["services"]),
            "budget": rng.randrange(120, 321, 20),
            "urgency": rng.randint(1, 5),
            "deductible_remaining": rng.randrange(0, plan["deductible"] + 1, 50),
            "earliest_departure": start.isoformat(timespec="minutes"),
            "availability_windows": [{
                "start": start.isoformat(timespec="minutes"),
                "end": end.isoformat(timespec="minutes"),
            }],
        })
    surge = copy.deepcopy(data)
    surge["patients"] = patients
    return surge


def main():
    if sys.argv[1:] == ["toy"]:
        print_toy_example()
        return
    dataset = Path(__file__).with_name("healthcare_dataset.json")
    data = json.loads(dataset.read_text(encoding="utf-8"))
    surge = build_surge_scenario(data, n_patients=60, seed=7)
    result = run_batch(surge, seed=0)
    problem = result["problem"]
    gs = allocation_metrics(problem, result["gale_shapley"])
    fcfs = allocation_metrics(problem, result["fcfs"])
    fcfs_avg = fcfs_average_metrics(problem)

    print("DEMAND SURGE: 60 patients, one day, 40-mile cap")
    print("{:<18}{:>14}{:>14}{:>18}".format("metric", "Gale-Shapley",
                                             "FCFS (seed 0)", "FCFS (20 seeds)"))
    for key in gs:
        print("{:<18}{:>14}{:>14}{:>18}".format(key, gs[key], fcfs[key], fcfs_avg[key]))


if __name__ == "__main__":
    main()
