"""Extract a self-contained campus transport dataset from static GTFS files."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CENTRE = (53.34371, -6.25458)
RADIUS = 1000


def distance(lat, lon, centre=CENTRE):
    a, b = map(math.radians, (lat, centre[0]))
    h = math.sin((a-b)/2)**2 + math.cos(a)*math.cos(b)*math.sin(math.radians(lon-centre[1])/2)**2
    return 6371000*2*math.asin(min(1, math.sqrt(h)))


def rows(path):
    with path.open(encoding='utf-8-sig', newline='') as handle:
        yield from csv.DictReader(handle)


def build(folder, output=ROOT/'acsense-tcd/public/data/transport-stops.json', index_output=ROOT/'acsense-tcd/server/data/transport-index.json'):
    stops = {}
    for row in rows(folder/'stops.txt'):
        if row.get('location_type') not in ('', '0'):
            continue
        try:
            lat, lon = float(row['stop_lat']), float(row['stop_lon'])
        except ValueError:
            continue
        metres = distance(lat, lon)
        if not math.isfinite(metres) or metres > RADIUS:
            continue
        stops[row['stop_id']] = {'id': row['stop_id'], 'code': row['stop_code'],
            'name': row['stop_name'], 'lat':lat, 'lon':lon, 'distanceMetres':round(metres,2),
            'wheelchairBoarding':row.get('wheelchair_boarding',''), 'routes':[], 'modes':[]}
    # Read the large stop_times file once, retaining only trips serving selected stops.
    trip_stops = {}
    stop_times = {}
    for row in rows(folder/'stop_times.txt'):
        if row['stop_id'] in stops:
            trip_stops.setdefault(row['trip_id'], set()).add(row['stop_id'])
            stop_times.setdefault(row['trip_id'], {})[row['stop_sequence']] = {
                'stopId': row['stop_id'], 'time': row.get('departure_time') or row.get('arrival_time'),
                'destination': row.get('stop_headsign', '')}
    routes = {r['route_id']:{'id':r['route_id'], 'name':r.get('route_short_name') or r.get('route_long_name') or r['route_id'],
        'longName':r.get('route_long_name',''), 'type':r['route_type']} for r in rows(folder/'routes.txt')}
    trips, used_routes, stop_routes = {}, set(), {key:set() for key in stops}
    for row in rows(folder/'trips.txt'):
        if row['trip_id'] not in trip_stops:
            continue
        trips[row['trip_id']] = {'routeId':row['route_id'], 'destination':row.get('trip_headsign',''), 'stopTimes':stop_times[row['trip_id']]}
        used_routes.add(row['route_id'])
        for stop in trip_stops[row['trip_id']]:
            stop_routes[stop].add(row['route_id'])
    def mode(kind):
        return {'0':'tram','1':'metro','2':'rail','3':'bus','4':'ferry'}.get(kind,'other')
    for key, stop in stops.items():
        stop['routes'] = sorted(stop_routes[key])
        stop['modes'] = sorted({mode(routes[r]['type']) for r in stop['routes'] if r in routes}) or ['other']
    metadata = {'centre':{'lat':CENTRE[0],'lon':CENTRE[1]}, 'radiusMetres':RADIUS,
        'distanceMethod':'Haversine, Earth radius 6371000 m', 'count':len(stops),
        'feedInfo':list(rows(folder/'feed_info.txt')),
        'stopsSha256':hashlib.sha256((folder/'stops.txt').read_bytes()).hexdigest()}
    for path, content in [(output, {'metadata':metadata,'stops':sorted(stops.values(),key=lambda s:(s['name'],s['id']))}),
                          (index_output, {'routes':{r:routes[r] for r in sorted(used_routes)},'trips':trips})]:
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(json.dumps(content,separators=(',',':'),ensure_ascii=False)+'\n')
    print(f'{len(stops)} stops, {len(trips)} trips, {len(used_routes)} routes')


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input-dir',type=Path,required=True)
    args=parser.parse_args()
    build(args.input_dir)
