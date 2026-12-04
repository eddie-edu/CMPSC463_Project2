# JASON BAFFOUR 
#Healthcare Provider Finder: Routing and Appointment Search
import heapq
import json
import math
from collections import deque
from datetime import datetime, timedelta
from pathlib import Path


def build_graph(data):
    # Each road works in both directions, as specified in the dataset
    graph = {town['name']: [] for town in data['towns']}
    for road in data['roads']:
        a, b = road['from'], road['to']
        graph[a].append((b, road['miles'], road['minutes']))
        graph[b].append((a, road['miles'], road['minutes']))
    return graph


def dijkstra(graph, start, weight='miles'):
    # Use the smallest known distance first (binary min heap)
    if start not in graph:
        raise ValueError('Unknown starting town: ' + start)
    if weight not in ('miles', 'minutes'):
        raise ValueError('Weight must be miles or minutes')
    distances = {town: math.inf for town in graph}
    previous = {town: None for town in graph}
    distances[start] = 0
    heap = [(0, start)]

    while heap:
        current_distance, town = heapq.heappop(heap)
        if current_distance > distances[town]:
            continue  # Skip old heap entries after finding a shorter path

        for neighbor, miles, minutes in graph[town]:
            cost = miles if weight == 'miles' else minutes
            new_distance = current_distance + cost
            if new_distance < distances[neighbor]:
                distances[neighbor] = new_distance
                previous[neighbor] = town
                heapq.heappush(heap, (new_distance, neighbor))

    return distances, previous


def bfs(graph, start):
    # BFS minimizes the number of roads, not miles or minutes
    if start not in graph:
        raise ValueError('Unknown starting town: ' + start)
    hops = {start: 0}
    previous = {start: None}
    queue = deque([start])
    while queue:
        town = queue.popleft()
        for neighbor, _, _ in graph[town]:
            if neighbor not in hops:
                hops[neighbor] = hops[town] + 1
                previous[neighbor] = town
                queue.append(neighbor)
    return hops, previous


def get_path(previous, start, destination):
    if destination not in previous:
        return None
    path = []
    town = destination
    while town is not None:
        path.append(town)
        town = previous[town]
    path.reverse()
    return path if path[0] == start else None


def compare_clinics(data, start, max_miles=None):
    graph = build_graph(data)
    miles, mile_prev = dijkstra(graph, start, 'miles')
    minutes, time_prev = dijkstra(graph, start, 'minutes')
    hops, hop_prev = bfs(graph, start)
    results = []
    for clinic in data['clinics']:
        town = clinic['town']
        distance = miles[town]
        status = ('unreachable' if math.isinf(distance) else
                  'over travel cap' if max_miles is not None and distance > max_miles else 'eligible')
        results.append({
            'clinic_id': clinic['id'], 'town': town, 'status': status,
            'hops': hops.get(town), 'miles': distance, 'minutes': minutes[town],
            'bfs_path': get_path(hop_prev, start, town),
            'miles_path': get_path(mile_prev, start, town),
            'minutes_path': get_path(time_prev, start, town)
        })
    return results


def earliest_appointment(data, patient_id, max_miles=None):
    # A valid appointment needs a matching service, an open slot,
    # a reachable clinic, and enough time to travel and attend
    patient = next((p for p in data['patients'] if p['id'] == patient_id), None)
    if patient is None:
        raise ValueError('Unknown patient: ' + patient_id)

    graph = build_graph(data)
    travel_times, _ = dijkstra(graph, patient['start_town'], 'minutes')
    travel_miles, _ = dijkstra(graph, patient['start_town'], 'miles')
    clinics = {clinic['id']: clinic for clinic in data['clinics']}
    earliest_departure = datetime.fromisoformat(patient['earliest_departure'])

    for slot in sorted(data['slots'], key=lambda s: (s['start'], s['id'])):
        clinic = clinics[slot['clinic_id']]
        town = clinic['town']
        if slot['service'] != patient['requested_service']:
            continue
        if slot['booked'] >= slot['capacity']:
            continue
        if math.isinf(travel_times[town]):
            continue
        if max_miles is not None and travel_miles[town] > max_miles:
            continue

        start = datetime.fromisoformat(slot['start'])
        departure = start - timedelta(minutes=travel_times[town])
        end = start + timedelta(minutes=slot['duration_minutes'])
        if departure < earliest_departure:
            continue

        # One entire patient availability window must contain travel + appointment
        for window in patient['availability_windows']:
            free_from = datetime.fromisoformat(window['start'])
            free_until = datetime.fromisoformat(window['end'])
            if free_from <= departure and end <= free_until:
                return {
                    'patient_id': patient_id, 'slot_id': slot['id'],
                    'clinic_id': clinic['id'], 'clinic_name': clinic['name'],
                    'start': slot['start'], 'depart_at': departure.isoformat(timespec='minutes'),
                    'finish_at': end.isoformat(timespec='minutes'),
                    'travel_minutes': travel_times[town], 'travel_miles': travel_miles[town]
                }
    return None


def main():
    data_file = Path(__file__).with_name('healthcare_dataset.json')
    with data_file.open(encoding='utf-8') as file:
        data = json.load(file)

    start = 'Maple Hollow'
    print('Clinic routes from', start, '(maximum 40 miles)')
    for result in compare_clinics(data, start, max_miles=40):
        print('{:<17} {:<16} hops={} miles={} minutes={}'.format(
            result['town'], result['status'], result['hops'],
            result['miles'], result['minutes']))

    for patient_id in ('P001', 'P002', 'P003'):
        print('\nEarliest appointment for', patient_id, ':',
              earliest_appointment(data, patient_id, max_miles=40))


if __name__ == '__main__':
    main()
