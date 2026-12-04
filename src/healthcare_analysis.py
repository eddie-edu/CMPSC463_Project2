# JASON BAFFOUR
# Compare appointment results and routes using the healthcare dataset
import json
import math
from datetime import datetime, timedelta
from pathlib import Path
from statistics import mean

from healthcare_routing import build_graph, bfs, dijkstra, get_path, earliest_appointment


def baseline_appointment(data, patient):
    # Find the earliest available appointment without considering travel
    # Check the requested service, open slots, and patient availability
    earliest = datetime.fromisoformat(patient['earliest_departure'])
    for slot in sorted(data['slots'], key=lambda s: (s['start'], s['id'])):
        if slot['service'] != patient['requested_service'] or slot['booked'] >= slot['capacity']:
            continue
        start = datetime.fromisoformat(slot['start'])
        end = start + timedelta(minutes=slot['duration_minutes'])
        if start < earliest:
            continue
        if any(datetime.fromisoformat(w['start']) <= start and end <= datetime.fromisoformat(w['end'])
               for w in patient['availability_windows']):
            return slot
    return None


def selected_slot_feasible(data, patient, slot, cap=40):
    # Check if the selected appointment is possible after including travel
    if slot is None:
        return False
    clinic = next(c for c in data['clinics'] if c['id'] == slot['clinic_id'])
    graph = build_graph(data)
    minutes, _ = dijkstra(graph, patient['start_town'], 'minutes')
    miles, _ = dijkstra(graph, patient['start_town'], 'miles')
    town = clinic['town']
    if math.isinf(minutes[town]) or miles[town] > cap:
        return False
    start = datetime.fromisoformat(slot['start'])
    depart = start - timedelta(minutes=minutes[town])
    end = start + timedelta(minutes=slot['duration_minutes'])
    if depart < datetime.fromisoformat(patient['earliest_departure']):
        return False
    return any(datetime.fromisoformat(w['start']) <= depart and end <= datetime.fromisoformat(w['end'])
               for w in patient['availability_windows'])


def appointment_comparison(data, cap=40):
    # Compare the travel-blind result with the actual result for each patient
    records = []
    for patient in data['patients']:
        baseline = baseline_appointment(data, patient)
        actual = earliest_appointment(data, patient['id'], max_miles=cap)
        feasible = selected_slot_feasible(data, patient, baseline, cap)
        records.append({'patient': patient['id'],
                        'baseline_slot': baseline['id'] if baseline else None,
                        'baseline_feasible': feasible,
                        'actual_slot': actual['slot_id'] if actual else None})
    return records


def path_miles(graph, path):
    # Add the miles for each road in the path
    if path is None:
        return math.inf
    total = 0
    for a, b in zip(path, path[1:]):
        total += next(m for neighbor, m, _ in graph[a] if neighbor == b)
    return total


def all_towns_comparison(data):
    # Compare BFS and Dijkstra for each starting town and healthcare clinic
    graph = build_graph(data)
    clinics = data['clinics']
    pairs = []
    nearest_fastest_diff = []
    bfs_nearest_worse = []
    for start in graph:
        miles, _ = dijkstra(graph, start, 'miles')
        minutes, _ = dijkstra(graph, start, 'minutes')
        hops, bfs_prev = bfs(graph, start)
        reachable = [c for c in clinics if math.isfinite(miles[c['town']])]
        if not reachable:
            continue
        # Find the closest clinic, fastest clinic, and clinic with the fewest roads
        nearest = min(reachable, key=lambda c: (miles[c['town']], c['id']))
        fastest = min(reachable, key=lambda c: (minutes[c['town']], c['id']))
        if nearest['id'] != fastest['id']:
            nearest_fastest_diff.append((start, nearest['town'], fastest['town']))
        fewest_hops = min(reachable, key=lambda c: (hops[c['town']], c['id']))
        if miles[fewest_hops['town']] > miles[nearest['town']]:
            bfs_nearest_worse.append((start, fewest_hops['town'], nearest['town']))
        for clinic in reachable:
            town = clinic['town']
            if town == start:
                continue  # Skip the case where the clinic is in the starting town
            bfs_path = get_path(bfs_prev, start, town)
            bfs_miles = path_miles(graph, bfs_path)
            optimal = miles[town]
            pairs.append({'start': start, 'clinic': town, 'bfs_miles': bfs_miles,
                          'dijkstra_miles': optimal, 'extra_miles': bfs_miles - optimal})
    longer = [p['extra_miles'] for p in pairs if p['extra_miles'] > 0]
    return {'towns': len(graph), 'reachable_pairs': len(pairs),
            'bfs_longer_pairs': len(longer),
            'avg_extra_when_longer': mean(longer) if longer else 0,
            'max_extra': max(longer, default=0),
            'nearest_fastest_diff': nearest_fastest_diff,
            'bfs_nearest_worse': bfs_nearest_worse,
            'pairs': pairs}


def main():
    # Run both comparisons and display the results
    data = json.loads(Path(__file__).with_name('healthcare_dataset.json').read_text(encoding='utf-8'))
    appointments = appointment_comparison(data)
    with_baseline = [r for r in appointments if r['baseline_slot'] is not None]
    infeasible = [r for r in with_baseline if not r['baseline_feasible']]
    successful = [r for r in appointments if r['actual_slot'] is not None]
    print('TRAVEL-BLIND APPOINTMENT BASELINE (40-mile cap for actual travel checks)')
    print('Patients:', len(appointments))
    print('Travel-blind baseline selected a slot:', len(with_baseline))
    print('Selected baseline slots infeasible after travel checks:', len(infeasible))
    print('Actual algorithm found feasible slots:', len(successful))
    print('Baseline infeasible patient IDs:', ', '.join(r['patient'] for r in infeasible))
    print('\nALL-START-TOWN ROUTING COMPARISON')
    routing = all_towns_comparison(data)
    print('Starting towns:', routing['towns'])
    print('Reachable town-to-clinic pairs:', routing['reachable_pairs'])
    print('BFS paths longer than Dijkstra in miles:', routing['bfs_longer_pairs'])
    print('Mean excess miles among longer BFS paths: {:.2f}'.format(routing['avg_extra_when_longer']))
    print('Maximum excess miles:', routing['max_extra'])
    print('Starting towns where nearest and fastest clinics differ:', len(routing['nearest_fastest_diff']))
    print('Starting towns where fewest-hop clinic is farther:', len(routing['bfs_nearest_worse']))
    print('Nearest vs fastest examples:', routing['nearest_fastest_diff'])


if __name__ == '__main__':
    main()
