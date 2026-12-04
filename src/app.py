# Kim Tram-Phan, Eddie Heller
# Healthcare Provider Finder - Member 2
# Streamlit demonstration UI for Healthcare Provider Finder.

# Run with: streamlit run app.py
# Requires healthcare_cost.py, healthcare_routing.py, healthcare_dataset.json
# in the same folder. Works locally; Eddie can integrate this with the team's app.

import json
from datetime import date, datetime, time
from pathlib import Path

import streamlit as st

from healthcare_allocation import (allocation_metrics, build_surge_scenario,
                                   fcfs_average_metrics, run_batch)
from healthcare_cost import DEFAULT_WEIGHTS, compare_rankings


st.set_page_config(page_title="Healthcare Provider Finder", page_icon="🏥", layout="wide")
st.title("Healthcare Provider Finder")
st.write("Compare clinics by estimated patient cost, travel distance, and appointment wait time.")
st.caption("Educational demonstration: all locations, costs, insurance plans, and appointments are fictional.")


@st.cache_data
def load_data():
    path = Path(__file__).with_name("healthcare_dataset.json")
    return json.loads(path.read_text(encoding="utf-8"))


def show_results(clinics, *, show_score=False):
    rows = []
    for rank, clinic in enumerate(clinics, start=1):
        row = {
            "Rank": rank,
            "Clinic": clinic["clinic_name"],
            "Estimated cost ($)": clinic["estimated_cost"],
            "Within budget": "Yes" if clinic["within_budget"] else "No",
            "Distance (mi)": clinic["distance_miles"],
            "Travel (min)": clinic["travel_minutes"],
            "Wait (hours)": clinic["wait_hours"],
            "Appointment": clinic["appointment_start"].replace("T", " "),
        }
        if show_score:
            row["Weighted score (lower is better)"] = round(clinic["weighted_score"], 3)
        rows.append(row)
    st.dataframe(rows, use_container_width=True, hide_index=True)


# ---------------- Batch allocation tab (Eddie Heller) ----------------

METRIC_LABELS = {
    "matched": "Patients matched",
    "unmatched": "Patients unmatched",
    "no_feasible_slot": "No feasible slot at all",
    "urgent_patients": "Urgent patients (with a feasible slot)",
    "urgent_unmatched": "Urgent patients left unmatched",
    "blocking_pairs": "Blocking (unstable) pairs",
    "first_choice": "Got their first choice",
    "avg_choice_rank": "Average choice rank (1 = best)",
    "avg_cost": "Average cost ($)",
    "avg_miles": "Average distance (mi)",
    "avg_wait_hours": "Average wait (hours)",
}


def describe(problem, patient, slot):
    if slot is None:
        return "—"
    option = problem["options"][(patient, slot)]
    return "{} @ {}".format(option["clinic_name"],
                            option["appointment_start"].replace("T", " "))


def show_batch_tab(data):
    st.subheader("Allocate limited slots across many patients")
    st.write("Each patient ranks their feasible, affordable slots by the weighted "
             "score. Each clinic ranks patients by urgency, then by distance. "
             "**Gale-Shapley** gives a stable matching. **First-come-first-served** "
             "books patients in arrival order and ignores urgency.")

    with st.form("batch_form"):
        left, middle, right = st.columns(3)
        with left:
            scenario = st.radio("Patients", ["Demand surge (one busy day)",
                                             "Shared dataset (20 patients)"])
            n_patients = st.slider("Surge size (patients)", 20, 150, 60, step=10)
        with middle:
            scenario_seed = st.number_input("Surge seed", min_value=0, value=7, step=1)
            arrival_seed = st.number_input("FCFS arrival-order seed", min_value=0,
                                           value=0, step=1)
        with right:
            batch_miles = st.slider("Maximum travel distance (miles)", 5, 150, 40,
                                    step=5, key="batch_miles")
        run = st.form_submit_button("Run batch allocation", type="primary")

    if not run:
        st.info("Choose a scenario and press **Run batch allocation**.")
        return

    batch_data = (build_surge_scenario(data, n_patients, int(scenario_seed))
                  if scenario.startswith("Demand") else data)
    result = run_batch(batch_data, batch_miles, DEFAULT_WEIGHTS, int(arrival_seed))
    problem = result["problem"]
    gs = allocation_metrics(problem, result["gale_shapley"])
    fcfs = allocation_metrics(problem, result["fcfs"])
    fcfs_avg = fcfs_average_metrics(problem)

    cols = st.columns(4)
    cols[0].metric("Matched (GS)", gs["matched"], gs["matched"] - fcfs["matched"])
    cols[1].metric("Urgent left unmatched (GS)", gs["urgent_unmatched"],
                   gs["urgent_unmatched"] - fcfs["urgent_unmatched"], delta_color="inverse")
    cols[2].metric("Blocking pairs (GS)", gs["blocking_pairs"],
                   gs["blocking_pairs"] - fcfs["blocking_pairs"], delta_color="inverse")
    cols[3].metric("Avg choice rank (GS)", gs["avg_choice_rank"],
                   round(gs["avg_choice_rank"] - fcfs["avg_choice_rank"], 2),
                   delta_color="inverse")
    st.caption("Arrows compare Gale-Shapley with FCFS using the chosen arrival seed.")

    st.dataframe([{"Metric": label, "Gale-Shapley": gs[key],
                   "FCFS (this seed)": fcfs[key], "FCFS (avg of 20 seeds)": fcfs_avg[key]}
                  for key, label in METRIC_LABELS.items()],
                 use_container_width=True, hide_index=True)

    patients = sorted(batch_data["patients"], key=lambda p: (-p.get("urgency", 1), p["id"]))
    rows = []
    for patient in patients:
        pid = patient["id"]
        rows.append({
            "Patient": pid,
            "Urgency": patient.get("urgency", 1),
            "Service": patient["requested_service"],
            "Feasible slots": len(problem["preferences"][pid]),
            "Gale-Shapley": describe(problem, pid, result["gale_shapley"][pid]),
            "FCFS": describe(problem, pid, result["fcfs"][pid]),
        })
    st.subheader("Assignments (most urgent first)")
    st.dataframe(rows, use_container_width=True, hide_index=True)


data = load_data()
patient_ids = [p["id"] for p in data["patients"]]
towns = [t["name"] for t in data["towns"]]
services = data["services"]
plans = data["insurance_plans"]

finder_tab, batch_tab = st.tabs(["Find a clinic", "Batch allocation"])

with batch_tab:
    show_batch_tab(data)

# st.stop() below would also stop anything after it, so this tab comes last.
with finder_tab:
    st.subheader("Patient information")
    patient_choice = st.selectbox(
        "Choose an example patient or enter your own information",
        patient_ids + ["Enter custom information"],
        index=patient_ids.index("P019") if "P019" in patient_ids else 0,
    )


    if patient_choice != "Enter custom information":
        patient = next(p for p in data["patients"] if p["id"] == patient_choice)
        plan = next(p for p in plans if p["id"] == patient["plan_id"])
        st.caption(
            "{} | {} | {} | Budget ${} | Earliest departure {}".format(
                patient["start_town"], patient["requested_service"],
                plan["name"], patient["budget"],
                patient["earliest_departure"].replace("T", " ")
            )
        )

    with st.form("recommendation_form"):
        if patient_choice == "Enter custom information":
            left, right = st.columns(2)
            with left:
                start_town = st.selectbox("Starting town", towns)
                service = st.selectbox("Requested service", services)
                plan_id = st.selectbox(
                    "Insurance plan", [p["id"] for p in plans],
                    format_func=lambda value: next(
                        p["name"] for p in plans if p["id"] == value
                    ),
                )
                budget = st.number_input("Budget ($)", min_value=0, value=200, step=10)
            with right:
                deductible_remaining = st.number_input(
                    "Deductible remaining ($)", min_value=0, value=100, step=10
                )
                start_date = st.date_input("Date", value=date(2027, 1, 11))
                earliest_time = st.time_input("Earliest departure time", value=time(8, 0))
                availability_end = st.time_input("Availability ends", value=time(16, 0))
        col1, col2 = st.columns(2)
        with col1:
            k = st.slider("Number of recommendations (k)", 1, len(data["clinics"]), 3)
        with col2:
            max_miles = st.slider("Maximum travel distance (miles)", 5, 150, 40, step=5)

        st.caption("Weighted score: 50% estimated cost + 30% distance + 20% appointment wait. Lower is better.")
        submitted = st.form_submit_button("Find healthcare clinics", type="primary")

    if submitted:
        if patient_choice == "Enter custom information":
            begins = datetime.combine(start_date, earliest_time)
            ends = datetime.combine(start_date, availability_end)
            if ends <= begins:
                st.error("Availability end must be after the earliest departure time.")
                st.stop()
            # Add temporary patient to a local copy; never modify the saved JSON.
            data = {**data, "patients": list(data["patients"])}
            patient_id = "CUSTOM"
            data["patients"].append({
                "id": patient_id,
                "start_town": start_town,
                "plan_id": plan_id,
                "requested_service": service,
                "budget": float(budget),
                "deductible_remaining": float(deductible_remaining),
                "earliest_departure": begins.isoformat(timespec="minutes"),
                "availability_windows": [{
                    "start": begins.isoformat(timespec="minutes"),
                    "end": ends.isoformat(timespec="minutes"),
                }],
            })
        else:
            patient_id = patient_choice

        results = compare_rankings(
            data, patient_id, k=k, max_miles=max_miles, weights=DEFAULT_WEIGHTS
        )
        st.metric("Eligible clinics with feasible appointments", results["eligible_count"])
        st.caption("Eligibility requires the service, accepted insurance, travel within the cap, "
                   "an open slot, and enough availability to travel and complete the appointment. "
                   "Over-budget clinics are shown but flagged.")

        if results["eligible_count"] == 0:
            st.warning("No clinic meets all the conditions. Try another patient, date, or travel limit.")
        else:
            st.subheader("Weighted top-k recommendations")
            show_results(results["weighted"], show_score=True)
            left, right = st.columns(2)
            with left:
                st.subheader("Cost-only comparison")
                show_results(results["cost_only"])
            with right:
                st.subheader("Distance-only comparison")
                show_results(results["distance_only"])
            st.info("Cost estimates use a simplified fictional deductible → copay → coinsurance "
                    "rule. They are not real insurance or medical price estimates.")
