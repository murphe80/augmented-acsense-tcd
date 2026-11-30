"""Build continuous pedestrian-aligned paths from GPS and gravity-free acceleration.

Roughness is RMS acceleration magnitude between consecutive GPS timestamps.
Population z-scores use all valid segments across every input date/session,
not a separate scale per recording. Colours interpolate green/yellow/red at
z = -1/0/+1 (clamped outside that range). Missing scores remain unknown;
connections route within the cached campus pedestrian mask. No cloud access is needed.
"""
from __future__ import annotations

import argparse
from bisect import bisect_left
from collections import defaultdict
import hashlib
import json
import math
from pathlib import Path
import statistics
import sys

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from utils.data_collection.recording import session_key, epoch_ns
from utils.data_collection.pedestrian_routing import PedestrianGrid

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_INPUT = ROOT / 'data/collected/filtered'
DEFAULT_OUTPUT = ROOT / 'acsense-tcd/public/data/surface-paths.geojson'
MAX_GAP_SECONDS = 3
MAX_SPEED_MPS = 15
MIN_COVERAGE = 0.8


def finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def colour(z):
    """Piecewise linear RGB interpolation; shared anchors with the UI legend."""
    anchors = ((26, 152, 80), (255, 255, 0), (215, 48, 39))
    t = max(-1, min(1, z)) + 1
    left = 0 if t <= 1 else 1
    fraction = t - left
    rgb = [round(a + (b-a)*fraction) for a, b in zip(anchors[left], anchors[left+1])]
    return '#' + ''.join(f'{v:02x}' for v in rgb)


def distance(a, b):
    lat1, lat2 = math.radians(a[1]), math.radians(b[1])
    dlat, dlon = lat2-lat1, math.radians(b[0]-a[0])
    h = math.sin(dlat/2)**2 + math.cos(lat1)*math.cos(lat2)*math.sin(dlon/2)**2
    return 6371000 * 2 * math.asin(min(1, math.sqrt(h)))


def groups(entries):
    result = defaultdict(list)
    for entry in entries:
        record = entry['record']
        try:
            timestamp = epoch_ns(record.get('time'))
        except (ValueError, TypeError):
            continue
        result[session_key(entry)].append((timestamp, record))
    return {key: sorted(value, key=lambda pair: pair[0]) for key, value in result.items()}


def coordinate(record):
    v = record.get('values', {})
    lat, lon = v.get('latitude'), v.get('longitude')
    if record.get('uncertain') or not finite(lat) or not finite(lon):
        return None
    if abs(lat) > 90 or abs(lon) > 180:
        return None
    return [lon, lat]


def make_segments(accelerometer, locations, day):
    accel_groups, gps_groups = groups(accelerometer), groups(locations)
    features = []
    for key, gps in gps_groups.items():
        samples = []
        for time, record in accel_groups.get(key, []):
            v = record.get('values', {})
            xyz = [v.get(axis) for axis in ('x', 'y', 'z')]
            if not record.get('uncertain') and all(finite(x) for x in xyz):
                samples.append((time, sum(x*x for x in xyz)))
        times = [sample[0] for sample in samples]
        # Retain invalid GPS fixes in the sequence so they break, not bridge, paths.
        for (start, a), (end, b) in zip(gps, gps[1:]):
            seconds = (end-start)/1e9
            ca, cb = coordinate(a), coordinate(b)
            if not ca or not cb or not 0 < seconds <= MAX_GAP_SECONDS:
                continue
            metres = distance(ca, cb)
            if metres < 0.1 or metres / seconds > MAX_SPEED_MPS:
                continue
            left, right = bisect_left(times, start), bisect_left(times, end)
            window = samples[left:right]
            if len(window) < max(2, seconds * 100 * MIN_COVERAGE):
                continue
            # Do not colour intervals across large missing accelerometer stretches.
            boundaries = [start, *(s[0] for s in window), end]
            if max(y-x for x, y in zip(boundaries, boundaries[1:])) > 250_000_000:
                continue
            rms = math.sqrt(statistics.fmean(s[1] for s in window))
            features.append({
                'type': 'Feature',
                'geometry': {'type': 'LineString', 'coordinates': [ca, cb]},
                'properties': {'date': day, 'roughness': rms, 'samples': len(window),
                               'durationSeconds': seconds, '_session': key, '_time': (start+end)//2, '_start':start, '_end':end},
            })
    return features


def surface_label(z):
    return 'smooth' if z < -0.5 else 'severe' if z >= 0.5 else 'slight'


def continuous_paths(recordings, measurements, grid):
    result, snapped, moved_max, routed_detours = [], 0, 0, 0
    for day, locations in recordings:
        for key, gps in groups(locations).items():
            intervals = {(f['properties']['_start'],f['properties']['_end']):f['properties']['zScore']
                         for f in measurements if f['properties']['date']==day and f['properties']['_session']==key}
            if not intervals: continue
            fixes = [(time, coordinate(record)) for time, record in gps]
            fixes = [(time, c) for time, c in fixes if c is not None]
            if len(fixes) < 2:
                continue
            vertices, zscores = [], []
            cells = []
            for time, c in fixes:
                cell = grid.nearest(c)
                move = distance(c, grid.coordinate(cell))
                if not grid.walkable(tuple(round(v) for v in grid.project(c))):
                    snapped += 1
                moved_max = max(moved_max, move)
                cells.append((time, cell))
            for (start, a), (end, b) in zip(cells, cells[1:]):
                if a == b:
                    continue
                route = grid.route(a, b)
                routed_detours += len(route) > 2
                for i, cell in enumerate(route):
                    c = grid.coordinate(cell)
                    z = intervals.get((start,end))
                    if vertices and c == vertices[-1] and zscores[-1] == z:
                        continue
                    vertices.append(c); zscores.append(round(z,6) if z is not None else None)
            if len(vertices) >= 2:
                result.append({'type':'Feature', 'geometry':{'type':'LineString','coordinates':vertices},
                    'properties':{'date':day, 'zScores':zscores, 'interpolated':False}})
    return result, {'snappedFixes':snapped, 'maxSnapMetres':round(moved_max,2), 'routedDetours':routed_detours}


def build(input_dir, map_dir=ROOT / 'data/map'):
    features, sources, dates, recordings = [], [], [], []
    for day in sorted(input_dir.iterdir()):
        if not day.is_dir() or not (day / 'sensors/accelerometer.json').exists():
            continue
        documents = {}
        for sensor in ('accelerometer', 'location'):
            path = day / 'sensors' / f'{sensor}.json'
            raw = path.read_bytes()
            documents[sensor] = json.loads(raw)['records']
            sources.append({'file': path.relative_to(input_dir).as_posix(),
                            'sha256': hashlib.sha256(raw).hexdigest(), 'records': len(documents[sensor])})
        features.extend(make_segments(documents['accelerometer'], documents['location'], day.name))
        recordings.append((day.name, documents['location']))
        dates.append(day.name)
    if not features:
        raise ValueError('No usable surface segments; check GPS, session IDs and accelerometer coverage')
    values = [feature['properties']['roughness'] for feature in features]
    mean, std = statistics.fmean(values), statistics.pstdev(values)
    for feature in features:
        props = feature['properties']
        z = (props['roughness'] - mean) / std if std else 0
        props.update(zScore=round(z, 6), color=colour(z))
        props['roughness'] = round(props['roughness'], 6)
    grid = PedestrianGrid(map_dir)
    samples = []
    for feature in features:
        a, b = feature['geometry']['coordinates']
        midpoint = [(a[i]+b[i])/2 for i in range(2)]
        samples.append([*grid.coordinate(grid.nearest(midpoint)), feature['properties']['zScore']])
    paths, routing = continuous_paths(recordings, features, grid)
    if not paths:
        raise ValueError('No continuous paths could be generated')
    return {'type': 'FeatureCollection', 'metadata': {
        'dates': dates, 'metric': 'RMS of gravity-free acceleration magnitude per GPS interval',
        'normalization': 'Population z-score across all valid intervals in all input dates/sessions',
        'mean': mean, 'standardDeviation': std, 'segmentCount': len(features),
        'surfaceSamples': samples,
        'pathCount':len(paths), 'routing':routing,
        'interpolation':'None across unmeasured intervals; missing surface roughness is null',
        'labels':{'smooth':'z < -0.5','slight':'-0.5 <= z < 0.5','severe':'z >= 0.5'},
        'colourAnchors': {'green': -1, 'yellow': 0, 'red': 1},
        'maxGapSeconds': MAX_GAP_SECONDS, 'maxSpeedMps': MAX_SPEED_MPS,
        'minAccelerometerCoverage': MIN_COVERAGE, 'sources': sources,
    }, 'features': paths}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input-dir', type=Path, default=DEFAULT_INPUT)
    parser.add_argument('--output', type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    data = build(args.input_dir)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output.with_suffix('.tmp')
    temporary.write_text(json.dumps(data, separators=(',', ':'), allow_nan=False) + '\n')
    temporary.replace(args.output)
    print(f"Built {len(data['features'])} continuous surface paths -> {args.output}")


if __name__ == '__main__':
    main()
