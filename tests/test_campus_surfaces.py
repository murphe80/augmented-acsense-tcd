import json
from pathlib import Path
import unittest
from utils.routing.build_network import clip_to_campus, inside
from utils.data_collection.pedestrian_routing import PedestrianGrid
from utils.routing.build_network import MeasuredSurface

ROOT = Path(__file__).resolve().parents[1]


class CampusSurfaceTests(unittest.TestCase):
    def test_clips_crossing_segment_even_when_both_endpoints_are_outside(self):
        boundary = [[0,0],[2,0],[2,2],[0,2]]
        self.assertEqual(clip_to_campus([[-1,1],[3,1]], boundary), [[[0.,1.],[2.,1.]]])
        self.assertEqual(clip_to_campus([[-1,-1],[3,-1]], boundary), [])

    def test_splits_at_concave_boundary_without_bridging_outside(self):
        boundary = [[0,0],[3,0],[3,3],[2,3],[2,1],[1,1],[1,3],[0,3]]
        runs = clip_to_campus([[0.5,2],[2.5,2]], boundary)
        self.assertEqual(runs, [[[0.5,2.],[1.,2.]],[[2.,2.],[2.5,2.]]])

    def test_generated_paths_stay_on_light_path_mask_and_only_measured_cells_have_scores(self):
        grid = PedestrianGrid(ROOT/'data/map')
        boundary = json.loads((ROOT/'data/map/walking-streets.json').read_text())['campusBoundary']
        data = json.loads((ROOT/'acsense-tcd/public/data/routing-surfaces.geojson').read_text())
        self.assertGreater(len(data['features']), 0)
        for feature in data['features']:
            self.assertNotEqual(feature['properties']['kind'], 'street')
            for a,b in zip(feature['geometry']['coordinates'],feature['geometry']['coordinates'][1:]):
                for t in [0.001,0.25,0.5,0.75,0.999]:
                    self.assertTrue(inside([a[i]+(b[i]-a[i])*t for i in (0,1)], boundary), (a,b,t))
        network = json.loads((ROOT/'acsense-tcd/server/data/wheelchair-network.json').read_text())
        self.assertTrue(all(z is None for z in network['street']['scores']))
        measured = json.loads((ROOT/'acsense-tcd/public/data/surface-paths.geojson').read_text())
        field = MeasuredSurface(measured['features'], grid)
        self.assertTrue(any(z is None for z in network['grid']['scores']))
        self.assertTrue(any(z is not None for z in network['grid']['scores']))
        for i,z in zip(network['grid']['cells'], network['grid']['scores']):
            cell = (i%grid.width,i//grid.width)
            self.assertTrue(grid.walkable(cell))
            self.assertEqual(z,field.scores.get(cell))
        for feature in [*data['features'],*measured['features']]:
            cells=[tuple(round(v) for v in grid.project(c)) for c in feature['geometry']['coordinates']]
            for a,b in zip(cells,cells[1:]):
                self.assertTrue(grid.visible(a,b), (a,b))
        configured=json.loads((ROOT/'data/map/campus-entrances.json').read_text())
        self.assertEqual({e['id'] for e in network['entrances']},{e['id'] for e in configured})
        for entrance in network['entrances']:
            self.assertTrue(all(z is None for z in entrance['zScores']))
            cell=entrance['cell']
            self.assertTrue(grid.walkable((cell%grid.width,cell//grid.width)))



if __name__ == '__main__':
    unittest.main()
