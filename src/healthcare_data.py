#JASON BAFFOUR
import json
import math
import random
from datetime import datetime, timedelta
from pathlib import Path

# Fictional towns and their coordinates in miles
towns = {
    "Maple Hollow": (10, 10), "Oak Ridge": (13, 12),
    "Sumac Ridge": (17, 15), "Hazel Run": (21, 18),
    "Cedar Falls": (24, 22), "Birch Landing": (35, 10),
    "Elm Junction": (37, 20), "Pine Crossing": (14, 20),
    "Holly Springs": (18, 30), "Dogwood Flats": (35, 28),
    "Laurel Bend": (30, 36), "Spruce Mills": (44, 30),
    "Willow Creek": (47, 14), "Rowan Ford": (50, 6),
    "Linden Park": (58, 14), "Hickory Gap": (54, 26),
    "Ash Grove": (12, 40), "Walnut Springs": (4, 48),
    "Chestnut Run": (22, 48), "Sycamore Heights": (38, 46),
    "Poplar Point": (50, 42), "Fern Valley": (28, 56),
    "Juniper Bluff": (12, 58), "Aspen Cove": (56, 54),
    "Cypress Bend": (60, 46)
}

# Each road class has a circuity factor and speed in mph
road_classes = {
    "highway": {"circuity": 1.15, "mph": 60},
    "local": {"circuity": 1.30, "mph": 25}
}
local_radius = 13.0

# Geographic barriers for this fictional map
def crosses(p, q, a, b):
    def ccw(A, B, C):
        return (C[1] - A[1]) * (B[0] - A[0]) > (B[1] - A[1]) * (C[0] - A[0])

    return ccw(p, a, b) != ccw(q, a, b) and ccw(p, q, a) != ccw(p, q, b)


def blocked(p, q):
    # River has an opening for a bridge between x=18 and x=20
    barriers = [((0, 16), (18, 16)), ((20, 16), (22, 16)),
                ((54, 40), (54, 64))]
    return any(crosses(p, q, a, b) for a, b in barriers)


highways = [
    ("Maple Hollow", "Birch Landing"),
    ("Birch Landing", "Willow Creek"),
    ("Elm Junction", "Spruce Mills"),
    ("Cedar Falls", "Dogwood Flats"),
    ("Laurel Bend", "Chestnut Run"),
    ("Laurel Bend", "Sycamore Heights"),
    ("Hickory Gap", "Poplar Point"),
    ("Holly Springs", "Laurel Bend")
]


def create_road(a, b, road_class):
    values = road_classes[road_class]
    distance = math.dist(towns[a], towns[b])
    miles = math.ceil(distance * values["circuity"])
    minutes = round(miles / values["mph"] * 60)
    return {"from": a, "to": b, "class": road_class,
            "miles": miles, "minutes": minutes}


def build_roads():
    roads = {}
    names = list(towns)

    for i, a in enumerate(names):
        for b in names[i + 1:]:
            if math.dist(towns[a], towns[b]) <= local_radius and not blocked(towns[a], towns[b]):
                roads[frozenset((a, b))] = create_road(a, b, "local")

    for a, b in highways:
        if blocked(towns[a], towns[b]):
            raise ValueError("Highway crosses a barrier: " + a + " to " + b)
        roads[frozenset((a, b))] = create_road(a, b, "highway")

    return list(roads.values())


# All service prices are fictional estimates in USD
services = ["primary_care", "dental_exam", "physical_therapy"]
insurance_plans = [
    {"id": "PLAN_A", "name": "Maple Basic", "copay": 25,
     "deductible": 500, "coinsurance": 0.20},
    {"id": "PLAN_B", "name": "Willow Plus", "copay": 40,
     "deductible": 1000, "coinsurance": 0.15},
    {"id": "PLAN_C", "name": "Cedar Choice", "copay": 20,
     "deductible": 250, "coinsurance": 0.25}
]

clinic_specs = [
    ("C01", "Cedar Falls", ["primary_care", "dental_exam"], ["PLAN_A", "PLAN_C"], 3),
    ("C02", "Elm Junction", ["primary_care", "physical_therapy"], ["PLAN_A", "PLAN_B"], 3),
    ("C03", "Pine Crossing", ["dental_exam", "physical_therapy"], ["PLAN_B", "PLAN_C"], 2),
    ("C04", "Spruce Mills", services, ["PLAN_A", "PLAN_B", "PLAN_C"], 3),
    ("C05", "Ash Grove", ["primary_care", "dental_exam"], ["PLAN_A", "PLAN_C"], 2),
    ("C06", "Poplar Point", ["primary_care", "physical_therapy"], ["PLAN_B", "PLAN_C"], 3),
    ("C07", "Chestnut Run", services, ["PLAN_A", "PLAN_B"], 3),
    ("C08", "Willow Creek", ["primary_care", "dental_exam"], ["PLAN_A", "PLAN_B", "PLAN_C"], 3),
    ("C09", "Aspen Cove", ["primary_care", "physical_therapy"], ["PLAN_A", "PLAN_C"], 2)
]

base_prices = {"primary_care": 120, "dental_exam": 160, "physical_therapy": 210}


def build_clinics(rng):
    clinics = []
    for clinic_id, town, clinic_services, plans, capacity in clinic_specs:
        prices = {service: base_prices[service] + rng.randrange(-20, 61, 10)
                  for service in clinic_services}
        clinics.append({
            "id": clinic_id,
            "name": town + " Health Center",
            "town": town,
            "services": list(clinic_services),
            "service_prices": prices,
            "accepted_plan_ids": list(plans),
            "daily_capacity": capacity
        })
    return clinics


# Slots are spread over five days and never exceed each clinic's daily capacity
def build_slots(clinics, rng):
    slots = []
    first_day = datetime(2027, 1, 11)
    for clinic in clinics:
        for day in range(5):
            date = first_day + timedelta(days=day)
            hours = rng.sample([9, 10, 11, 13, 14, 15], clinic["daily_capacity"])
            for hour in sorted(hours):
                service = rng.choice(clinic["services"])
                start = date.replace(hour=hour, minute=0)
                slots.append({
                    "id": "S%04d" % (len(slots) + 1),
                    "clinic_id": clinic["id"],
                    "service": service,
                    "start": start.isoformat(timespec="minutes"),
                    "duration_minutes": 45 if service != "physical_therapy" else 60,
                    "capacity": 1,
                    "booked": 0
                })
    return slots


# A patient is available for travel and the full appointment in one window
def build_patients(rng):
    locations = ["Maple Hollow", "Oak Ridge", "Holly Springs", "Walnut Springs",
                 "Rowan Ford", "Sycamore Heights", "Chestnut Run", "Aspen Cove"]
    patients = []
    for i in range(20):
        day = datetime(2027, 1, 11) + timedelta(days=i % 5)
        start = day.replace(hour=8 + (i % 3), minute=0)
        end = day.replace(hour=16 + (i % 2), minute=0)
        plan = rng.choice(insurance_plans)
        patients.append({
            "id": "P%03d" % (i + 1),
            "start_town": locations[i % len(locations)],
            "plan_id": plan["id"],
            "requested_service": services[i % len(services)],
            "budget": rng.randrange(60, 301, 20),
            "urgency": rng.randint(1, 5),
            "deductible_remaining": rng.randrange(0, plan["deductible"] + 1, 50),
            "earliest_departure": start.isoformat(timespec="minutes"),
            "availability_windows": [{
                "start": start.isoformat(timespec="minutes"),
                "end": end.isoformat(timespec="minutes")
            }]
        })
    return patients


def validate(data):
    town_names = {town["name"] for town in data["towns"]}
    clinic_ids = {clinic["id"] for clinic in data["clinics"]}
    plan_ids = {plan["id"] for plan in data["insurance_plans"]}
    clinic_by_id = {clinic["id"]: clinic for clinic in data["clinics"]}

    assert len(town_names) == 25
    assert len(data["roads"]) > 0
    assert len(clinic_ids) == 9
    assert len(data["patients"]) == 20
    assert len({slot["id"] for slot in data["slots"]}) == len(data["slots"])

    for road in data["roads"]:
        assert road["from"] in town_names and road["to"] in town_names
        assert road["miles"] > 0 and road["minutes"] > 0

    for clinic in data["clinics"]:
        assert clinic["town"] in town_names
        assert set(clinic["services"]) == set(clinic["service_prices"])
        assert set(clinic["accepted_plan_ids"]).issubset(plan_ids)

    slot_count = {}
    for slot in data["slots"]:
        assert slot["clinic_id"] in clinic_ids
        assert slot["service"] in clinic_by_id[slot["clinic_id"]]["services"]
        assert slot["booked"] <= slot["capacity"]
        key = (slot["clinic_id"], slot["start"][:10])
        slot_count[key] = slot_count.get(key, 0) + slot["capacity"]
    for (clinic_id, _), count in slot_count.items():
        assert count <= clinic_by_id[clinic_id]["daily_capacity"]

    for patient in data["patients"]:
        assert patient["start_town"] in town_names
        assert patient["plan_id"] in plan_ids
        assert patient["requested_service"] in services
        assert 1 <= patient["urgency"] <= 5
        assert patient["availability_windows"]
        for window in patient["availability_windows"]:
            assert window["start"] < window["end"]


def main():
    # Same seed gives the same dataset every time
    rng = random.Random(463)
    roads = build_roads()
    clinics = build_clinics(rng)
    data = {
        "metadata": {
            "description": "Synthetic healthcare provider finder testing data",
            "fictional": True,
            "seed": 463,
            "coordinates_unit": "miles on a fictional grid",
            "roads_bidirectional": True,
            "travel_assumption": "one-way travel",
            "availability_rule": "availability covers departure, travel, and full appointment",
            "date_range": "2027-01-11 to 2027-01-15",
            "urgency_scale": "1=low, 5=high",
            "insurance_note": "simplified fictional plans, not actual insurance estimates"
        },
        "towns": [{"name": name, "x": x, "y": y} for name, (x, y) in towns.items()],
        "roads": roads,
        "road_classes": road_classes,
        "local_radius": local_radius,
        "services": services,
        "clinics": clinics,
        "insurance_plans": insurance_plans,
        "slots": build_slots(clinics, rng),
        "patients": build_patients(rng)
    }
    validate(data)
    output = Path(__file__).with_name("healthcare_dataset.json")
    output.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    print("Created", output.name)
    for key in ["towns", "roads", "clinics", "insurance_plans", "slots", "patients"]:
        print(key, len(data[key]))
    print("All data references passed validation")


if __name__ == "__main__":
    main()
