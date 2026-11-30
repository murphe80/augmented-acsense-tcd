import json
from pathlib import Path
import unittest
from utils.data_collection.pedestrian_routing import PedestrianGrid

ROOT = Path(__file__).resolve().parents[1]


class PedestrianRoutingTests(unittest.TestCase):
    def test_path_routes_around_obstacle_and_never_cuts_corners(self):
        grid = PedestrianGrid.__new__(PedestrianGrid)
        grid.width, grid.height = 7, 7
        cells = bytearray([1]*49)
        for y in range(1,6):
            cells[y*7+3] = 0
        grid.cells = bytes(cells)
        self.assertFalse(grid.visible((1,3),(5,3)))
        route = grid.route((1,3),(5,3))
        self.assertGreater(len(route), 2)
        self.assertEqual(route[0], (1,3))
        self.assertEqual(route[-1], (5,3))
        for a, b in zip(route, route[1:]):
            self.assertTrue(grid.visible(a,b))

    def test_actual_recording_is_one_continuous_walkable_path(self):
        grid = PedestrianGrid(ROOT / 'data/map')
        data = json.loads((ROOT/'acsense-tcd/public/data/surface-paths.geojson').read_text())
        self.assertEqual(len(data['features']), 1)
        feature = data['features'][0]
        self.assertEqual(feature['geometry']['type'], 'LineString')
        coordinates = feature['geometry']['coordinates']
        self.assertEqual(len(coordinates), len(feature['properties']['zScores']))
        cells = [tuple(round(v) for v in grid.project(c)) for c in coordinates]
        for a,b in zip(cells,cells[1:]):
            self.assertTrue(grid.visible(a,b), (a,b))
        self.assertGreater(data['metadata']['routing']['snappedFixes'], 0)
        self.assertGreater(data['metadata']['routing']['routedDetours'], 0)


if __name__ == '__main__':
    unittest.main()
