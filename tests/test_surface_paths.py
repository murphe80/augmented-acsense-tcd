import json
import math
from pathlib import Path
import statistics
import tempfile
import unittest

from utils.data_collection.build_surface_paths import build, colour, make_segments

START = 1793547129000000000


def entry(sensor, offset, values, session='one', **flags):
    return {'session_metadata': {'sessionId': session, 'deviceId': 'private-device'},
            'source_file': 'private-source.json',
            'record': {'name': sensor, 'time': START + round(offset * 1e9),
                       'values': values, **flags}}


def recording(strength=1, session='one'):
    accel = [entry('accelerometer', i/100, {'x': strength, 'y': 0, 'z': 0}, session)
             for i in range(100)]
    gps = [entry('location', i, {'latitude': 53.344, 'longitude': -6.256 + i*.00001}, session)
           for i in (0, 1)]
    return accel, gps


class SurfacePathsTests(unittest.TestCase):
    def test_interval_alignment_and_gravity_free_magnitude(self):
        accel, gps = recording(3)
        # A sample exactly at the end belongs to the next interval.
        accel.append(entry('accelerometer', 1, {'x': 1000, 'y': 0, 'z': 0}))
        result = make_segments(accel, gps, '2026-11-01')
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]['properties']['roughness'], 3)
        self.assertEqual(result[0]['properties']['samples'], 100)
        self.assertEqual(result[0]['geometry']['coordinates'][0], [-6.256, 53.344])

    def test_no_cross_session_or_missing_sensor_connections(self):
        accel, gps = recording()
        for point in gps:
            point['session_metadata']['sessionId'] = 'other'
        self.assertEqual(make_segments(accel, gps, 'day'), [])
        accel, gps = recording()
        self.assertEqual(make_segments(accel[:20], gps, 'day'), [])

    def test_gaps_invalid_fixes_and_gps_jumps_are_not_bridged(self):
        accel, gps = recording()
        gps[-1]['record']['time'] += 10_000_000_000
        self.assertEqual(make_segments(accel, gps, 'day'), [])
        accel, gps = recording()
        gps[-1]['record']['values']['longitude'] = -6.0
        self.assertEqual(make_segments(accel, gps, 'day'), [])
        accel, gps = recording()
        gps.insert(1, entry('location', .5, {'latitude': 53.344, 'longitude': -6.256}, uncertain=True))
        self.assertEqual(make_segments(accel, gps, 'day'), [])

    def test_global_population_normalization_and_private_metadata_omitted(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for i, strength in enumerate((1, 2, 6)):
                folder = root / f'2026-11-0{i+1}' / 'sensors'
                folder.mkdir(parents=True)
                for sensor, records in zip(('accelerometer', 'location'), recording(strength)):
                    (folder / f'{sensor}.json').write_text(json.dumps({'records': records}))
            result = build(root)
            scores = [f['properties']['zScores'][0] for f in result['features']]
            self.assertAlmostEqual(statistics.fmean(scores), 0, places=5)
            self.assertAlmostEqual(statistics.pstdev(scores), 1, places=5)
            self.assertEqual(result['metadata']['mean'], 3)
            self.assertNotIn('private-device', json.dumps(result))
            self.assertNotIn('private-source', json.dumps(result))
            self.assertEqual(colour(scores[-1]), '#d73027')

    def test_constant_dataset_has_finite_neutral_scores(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / '2026-11-01/sensors'
            folder.mkdir(parents=True)
            for sensor, records in zip(('accelerometer', 'location'), recording()):
                (folder / f'{sensor}.json').write_text(json.dumps({'records': records}))
            result = build(Path(tmp))
            self.assertEqual(result['features'][0]['properties']['zScores'][0], 0)
            self.assertEqual(colour(result['features'][0]['properties']['zScores'][0]), '#ffff00')

    def test_continuous_colour_anchors_and_clamping(self):
        self.assertEqual(colour(-100), '#1a9850')
        self.assertEqual(colour(0), '#ffff00')
        self.assertEqual(colour(100), '#d73027')
        self.assertNotIn(colour(.5), (colour(-1), colour(0), colour(1)))

    def test_missing_measurements_remain_unknown_on_the_recorded_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)/'2026-11-01/sensors'
            folder.mkdir(parents=True)
            accel,gps = recording()
            gps.append(entry('location',2,{'latitude':53.344,'longitude':-6.25598}))
            for sensor,records in [('accelerometer',accel),('location',gps)]:
                (folder/f'{sensor}.json').write_text(json.dumps({'records':records}))
            result=build(Path(tmp))
            scores=[z for f in result['features'] for z in f['properties']['zScores']]
            self.assertIn(None,scores)
            self.assertIn(0,scores)


if __name__ == '__main__':
    unittest.main()
