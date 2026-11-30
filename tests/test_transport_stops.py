import json
from pathlib import Path
import unittest
from utils.gtfs_api.build_stops import distance

ROOT=Path(__file__).resolve().parents[1]

class TransportStopsTests(unittest.TestCase):
    def test_static_snapshot_ids_modes_and_radius(self):
        data=json.loads((ROOT/'acsense-tcd/public/data/transport-stops.json').read_text())
        stops=data['stops'];self.assertEqual(len(stops),data['metadata']['count']);self.assertGreater(len(stops),100)
        self.assertEqual(len({s['id'] for s in stops}),len(stops))
        self.assertEqual({m for s in stops for m in s['modes']},{'bus','tram','rail'})
        for stop in stops:
            self.assertLessEqual(distance(stop['lat'],stop['lon']),1000)
            self.assertTrue(stop['routes'])
    def test_haversine_centre_and_boundary(self):
        self.assertEqual(distance(53.34371,-6.25458),0)
        self.assertGreater(distance(53.36,-6.25458),1000)
