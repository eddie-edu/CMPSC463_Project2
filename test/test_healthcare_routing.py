#JASON BAFFOUR
# Manual toy-example checks and automated verification for Member 1
import copy
import json
import math
import unittest
import sys
from pathlib import Path

# Tests live in test/; the modules and dataset live in src/.
SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))

from healthcare_routing import (build_graph, dijkstra, bfs, get_path,
                                earliest_appointment, compare_clinics)


class TestHealthcareRouting(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads((SRC / "healthcare_dataset.json").read_text())

    def test_seven_vertex_graph(self):
        # The seven-vertex graph used for manual verification
        roads = [('H','P',4,10), ('P','Q',5,12), ('Q','R',6,14),
                 ('R','B',5,12), ('H','X',18,18), ('X','A',17,17), ('Q','A',22,53)]
        graph = {vertex: [] for vertex in 'HPQRBXA'}
        for a,b,miles,minutes in roads:
            graph[a].append((b,miles,minutes))
            graph[b].append((a,miles,minutes))
        dist, prev = dijkstra(graph, 'H', 'miles')
        self.assertEqual({v:dist[v] for v in ['P','Q','R','X','B','A']},
                         {'P':4,'Q':9,'R':15,'X':18,'B':20,'A':31})
        self.assertEqual(get_path(prev, 'H', 'A'), ['H','P','Q','A'])
        times, prev_time = dijkstra(graph, 'H', 'minutes')
        self.assertEqual({v:times[v] for v in ['P','X','Q','A','R','B']},
                         {'P':10,'X':18,'Q':22,'A':35,'R':36,'B':48})
        self.assertEqual(get_path(prev_time, 'H', 'A'), ['H','X','A'])
        hops, _ = bfs(graph, 'H')
        self.assertEqual((hops['A'],hops['B']), (2,4))

    def test_reachable_unreachable_and_cap(self):
        routes = {r['town']:r for r in compare_clinics(self.data, 'Maple Hollow', max_miles=40)}
        self.assertEqual(routes['Aspen Cove']['status'], 'unreachable')
        self.assertTrue(math.isinf(routes['Aspen Cove']['miles']))
        self.assertEqual(routes['Cedar Falls']['status'], 'eligible')
        self.assertEqual(routes['Cedar Falls']['miles'], 25)
        self.assertEqual(routes['Willow Creek']['status'], 'over travel cap')

    def test_appointment_feasibility(self):
        data = copy.deepcopy(self.data)
        data['patients'] = [{
            'id':'TEST', 'start_town':'Maple Hollow', 'requested_service':'primary_care',
            'earliest_departure':'2027-01-11T08:30',
            'availability_windows':[{'start':'2027-01-11T08:00','end':'2027-01-11T10:30'}]
        }]
        data['slots'] = [
            {'id':'EARLY','clinic_id':'C01','service':'primary_care',
             'start':'2027-01-11T09:00','duration_minutes':45,'capacity':1,'booked':0},
            {'id':'LATER','clinic_id':'C01','service':'primary_care',
             'start':'2027-01-11T10:00','duration_minutes':45,'capacity':1,'booked':0}]
        # Travel takes 60 min; 09:00 requires leaving before 08:30
        self.assertIsNone(earliest_appointment(data, 'TEST'))
        data['patients'][0]['availability_windows'][0]['end'] = '2027-01-11T12:00'
        self.assertEqual(earliest_appointment(data, 'TEST')['slot_id'], 'LATER')
        data['slots'][1]['booked'] = 1
        self.assertIsNone(earliest_appointment(data, 'TEST'))

    def test_unknown_patient(self):
        with self.assertRaises(ValueError):
            earliest_appointment(self.data, 'NONEXISTENT')


if __name__ == '__main__':
    unittest.main()
