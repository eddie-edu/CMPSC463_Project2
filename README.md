# Healthcare Provider Finder

An algorithms capstone project (CMPSC 463, Penn State Abington) on **healthcare
affordability and access**. A patient enters their location, insurance plan,
budget and the service they need. The app finds clinics they can actually
reach and afford, ranks them, and books the earliest appointment that fits
their schedule. A batch mode then shares a limited number of appointment slots
among many patients at once, giving priority to urgent cases.

> All towns, roads, clinics, prices, insurance plans and patients are
> **fictional**. Cost estimates use a simplified insurance rule and are not
> real quotes.

 
## Application Demonstration

Videos: Demonstrate the usage and functionality of your application (1–2 minutes).

[Watch the Application Demonstration Video](https://1drv.ms/f/c/5e8cad9126f3c715/IgAvZgYyDy65QryJHDJyMTOPASZ_YyYhExkfrr7KWgpdQ1w?e=2sln9f)

## Live Application (Web Hosting)

Healthcare Provider Finder is deployed using Streamlit Community Cloud. Users can access the application directly through the following link without installing or running the program locally.

**Live Application:** https://cmpsc463project2.streamlit.app

## Project Report

[Read the project report (Google Docs)](https://docs.google.com/document/d/143b8IgeSc0z_MiVZvFFO1CxZk5vaKbzGDyEZvESQpnA/edit?usp=sharing)

## Team and responsibilities

| Member | Algorithms | Shared duty | Main files |
|---|---|---|---|
| **Jason Baffour** | Routing and slot search: Dijkstra on the county road graph (BFS hop-count baseline), earliest feasible appointment slot | The fictional dataset and its generator | `healthcare_routing.py`, `healthcare_data.py`, `healthcare_analysis.py`, `healthcare_dataset.json` |
| **Kim Tran-Pham** | Cost estimation and ranking: out-of-pocket cost model, weighted top-k clinic ranking (cost-only and distance-only baselines) | Streamlit UI and the demo video | `healthcare_cost.py`, `app.py` |
| **Eddie Heller** | Batch appointment allocation: capacitated Gale-Shapley (first-come-first-served baseline) | GitHub repo, README and integrating the modules | `healthcare_allocation.py`, `app.py` (batch tab) |

Each member wrote the unit tests for their own algorithms in `test/`,
including the hand-worked toy examples used in the report.

### Report responsibilities

| Report section | Responsibility |
|---|---|
| 1. Description, 2. Significance | All, with Kim editing |
| 3. Code structure | Eddie |
| 4. Algorithms, 5. Verification | Each member for their own algorithms (toy example + unit test) |
| 6. Results and analysis | Each member writes and compiles their own algorithm results and analysis, including the operational implications. |
| 7. Conclusions | Eddie |
| 8. AI usage | Each member logs their own use; Kim compiles it |

## How it works

1. **Patient input:** starting town, insurance plan, budget, service, and the
   time window they are available.
2. **Routing:** Dijkstra finds the shortest road distance and travel time
   from the patient to every clinic town.
3. **Filtering:** only keep clinics that offer the service, accept the plan, lie
   within the travel cap, and have an open slot the patient can reach and
   finish inside their availability window.
4. **Cost:** estimate out-of-pocket cost from the deductible, copay and coinsurance.
5. **Ranking:** compute a weighted score (50% cost, 30% distance, 20% wait)
   and select the top-k clinics with a heap.
6. **Batch allocation:** many patients compete for the same slots. Patients
   rank slots by their weighted score, and clinics rank patients by urgency
   (ties broken by distance). Capacitated Gale-Shapley produces a stable
   matching.

## Algorithms

V = towns, E = roads, S = slots, n = candidate clinics, k = results shown,
P = patients, L = total length of all patient preference lists (L ≤ P·S),
c = slot capacity.

| Algorithm | File | Time | Baseline it is compared with |
|---|---|---|---|
| Dijkstra (binary heap) | `healthcare_routing.py` | O((V + E) log V) | BFS by hop count |
| Earliest feasible appointment | `healthcare_routing.py`, `healthcare_cost.py` | O(S log S) | Earliest slot ignoring travel time |
| Out-of-pocket cost estimate | `healthcare_cost.py` | O(1) per clinic | n/a |
| Weighted top-k ranking | `healthcare_cost.py` | O(n log k) | Sort by cost only / distance only |
| Capacitated Gale-Shapley | `healthcare_allocation.py` | O(L log c) | First-come-first-served, O(L) |
| Blocking-pair (stability) check | `healthcare_allocation.py` | O(L) | n/a |

## Getting started

Requires Python 3.10 or newer.

```bash
git clone https://github.com/eddie-edu/CMPSC463_Project2.git
cd CMPSC463_Project2
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### Run the web app

```bash
streamlit run src/app.py
```

Streamlit opens the app at <http://localhost:8501>. If that port is already in
use, add `--server.port 8502`. The app has two tabs:

- **Find a clinic:** pick an example patient or enter your own details to see
  the weighted top-k clinics next to the cost-only and distance-only rankings.
- **Batch allocation:** run Gale-Shapley and first-come-first-served on the
  same patients and compare matched patients, urgent patients left
  unmatched, blocking pairs and average choice rank. The default "demand
  surge" scenario gives 60 patients appointments on one busy day.

### Run the tests

```bash
python -m pytest test              # or: python -m unittest discover -s test
```

### Run the command-line demos

```bash
python src/healthcare_routing.py      # Dijkstra vs. BFS for each clinic
python src/healthcare_analysis.py     # appointment baseline comparison
python src/healthcare_cost.py         # cost and ranking for one patient
python src/healthcare_allocation.py   # Gale-Shapley vs. FCFS on the surge scenario
python src/healthcare_allocation.py toy   # step-by-step runs on the report's toy example
```

`python src/healthcare_data.py` regenerates `healthcare_dataset.json` from a
fixed seed. Running it overwrites the dataset file.

## Repository structure

```
CMPSC463_Project2/
├── README.md
├── requirements.txt
├── src/
│   ├── app.py                     # Streamlit web app (both tabs)
│   ├── healthcare_routing.py      # Dijkstra, BFS, earliest appointment
│   ├── healthcare_data.py         # seeded fictional dataset generator
│   ├── healthcare_dataset.json    # generated dataset (25 towns, 9 clinics, 120 slots, 20 patients)
│   ├── healthcare_analysis.py     # routing / appointment baseline analysis
│   ├── healthcare_cost.py         # cost model, feasible slots, weighted top-k ranking
│   └── healthcare_allocation.py   # Gale-Shapley, FCFS, stability check, surge scenario
├── test/                          # unit tests, including report toy examples
│   ├── test_healthcare_routing.py
│   ├── test_healthcare_analysis.py
│   ├── test_healthcare_cost.py
│   └── test_healthcare_allocation.py
└── screenshots/                   # screenshots of the web app
```
