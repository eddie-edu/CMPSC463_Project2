# Kim Tram-Phan
# Healthcare Provider Finder - Member 2
# Streamlit demonstration UI for Healthcare Provider Finder.

# Run with: streamlit run app.py
# Requires healthcare_cost.py, healthcare_routing.py, healthcare_dataset.json
# in the same folder. Works locally; Eddie can integrate this with the team's app.

import json
from datetime import date, datetime, time
from pathlib import Path

import streamlit as st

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


data = load_data()
patient_ids = [p["id"] for p in data["patients"]]
towns = [t["name"] for t in data["towns"]]
services = data["services"]
plans = data["insurance_plans"]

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
