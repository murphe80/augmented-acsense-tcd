"""Idempotent GTFS archive aggregation; GCS finalized CloudEvent entry point."""
import json
import math
import os
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

STATE = 'stats/transport-delays/state.json'
SUMMARY = 'stats/transport-delays/summary.json'

def field(obj, snake, camel=None, default=None):
    return obj.get(snake, obj.get(camel, default))

def cutoff(now):
    return (now.astimezone(ZoneInfo('Europe/Dublin')).date() - timedelta(days=27)).strftime('%Y%m%d')

def observations(document):
    """Accept full feeds and both deployed processed archive formats."""
    if 'stops' in document:
        entities = [e for s in document['stops'].values() for e in s.get('matchingTripUpdates', [])]
    else:
        entities = document.get('entity', document.get('matching_trip_updates', []))
    fallback = document.get('feed_header', document.get('header', {})).get('timestamp', 0)
    for entity in entities:
        update = field(entity, 'trip_update', 'tripUpdate', {})
        trip = update.get('trip', {})
        date = field(trip, 'start_date', 'startDate')
        trip_id = field(trip, 'trip_id', 'tripId')
        route = field(trip, 'route_id', 'routeId')
        if not date or not trip_id or not route:
            continue
        stamp = float(update.get('timestamp', fallback) or 0)
        if not math.isfinite(stamp) or stamp <= 0:
            continue
        direction = field(trip, 'direction_id', 'directionId', '')
        trip_status = str(field(trip, 'schedule_relationship', 'scheduleRelationship', 'SCHEDULED')).upper()
        if trip_status in ('CANCELED', 'CANCELLED', '3', 'DELETED', '7'):
            key = json.dumps([date, trip_id, field(trip, 'start_time', 'startTime', ''), '*', '*'], separators=(',', ':'))
            yield key, {'date':date, 'timestamp':stamp, 'group':None, 'delay':None, 'cancelled':True}
        for stop in field(update, 'stop_time_update', 'stopTimeUpdate', []):
            sid = field(stop, 'stop_id', 'stopId')
            sequence = field(stop, 'stop_sequence', 'stopSequence')
            if not sid or sequence is None:
                continue
            status = str(field(stop, 'schedule_relationship', 'scheduleRelationship', 'SCHEDULED')).upper()
            delay = stop.get('departure', {}).get('delay', stop.get('arrival', {}).get('delay'))
            valid = (not field(entity, 'is_deleted', 'isDeleted', False)
                     and trip_status in ('SCHEDULED', '0') and status in ('SCHEDULED', '0')
                     and isinstance(delay, (int, float)) and not isinstance(delay, bool)
                     and math.isfinite(delay) and delay >= 0)
            key = json.dumps([date, trip_id, field(trip, 'start_time', 'startTime', ''), sid, sequence], separators=(',', ':'))
            group = json.dumps([sid, route, str(direction)], separators=(',', ':'))
            # Keep invalid latest observations too, so a later early/skipped run
            # removes an older eligible contribution rather than leaving it behind.
            yield key, {'date': date, 'timestamp': stamp, 'group': group, 'delay': delay if valid else None}

def merge(runs, incoming, now):
    today = now.astimezone(ZoneInfo('Europe/Dublin')).strftime('%Y%m%d')
    result = {k:v for k,v in runs.items() if cutoff(now) <= v['date'] <= today}
    for key, value in incoming:
        if not cutoff(now) <= value['date'] <= today:
            continue
        old = result.get(key)
        # Deterministic tie break makes overlapping raw/processed uploads commute.
        if old is None or (value['timestamp'], json.dumps(value, sort_keys=True)) > (old['timestamp'], json.dumps(old, sort_keys=True)):
            result[key] = value
    return result

def summarize(runs, now):
    days = {}
    active = merge(runs, [], now)
    cancellations = {tuple(json.loads(k)[:3]):v['timestamp'] for k,v in active.items() if v.get('cancelled')}
    for key, value in active.items():
        if cancellations.get(tuple(json.loads(key)[:3]), -1) >= value['timestamp']:
            continue
        if value['delay'] is None:
            continue
        group = days.setdefault(value['date'], {}).setdefault(value['group'], {'count':0, 'totalSeconds':0})
        group['count'] += 1
        group['totalSeconds'] += value['delay']
    return {'version':1, 'windowDays':28, 'generatedAt':now.isoformat(), 'days':days}

def read_json(bucket, name):
    from google.api_core.exceptions import NotFound
    blob = bucket.blob(name)
    try:
        blob.reload(timeout=30)
        generation = int(blob.generation)
        return json.loads(blob.download_as_bytes(if_generation_match=generation, timeout=30)), generation
    except NotFound:
        return {}, 0

def publish(bucket):
    from google.api_core.exceptions import PreconditionFailed
    for _ in range(12):
        try:
            _, generation = read_json(bucket, SUMMARY)
            state, _ = read_json(bucket, STATE)
            summary = summarize(state.get('runs', {}), datetime.now(timezone.utc))
            bucket.blob(SUMMARY).upload_from_string(json.dumps(summary), content_type='application/json', if_generation_match=generation, timeout=30)
            return summary
        except PreconditionFailed:
            continue
    raise RuntimeError('Summary contention; retry event')

def process(bucket, incoming):
    from google.api_core.exceptions import PreconditionFailed
    incoming = list(incoming)
    for _ in range(12):
        try:
            state, generation = read_json(bucket, STATE)
            now = datetime.now(timezone.utc)
            runs = merge(state.get('runs', {}), incoming, now)
            bucket.blob(STATE).upload_from_string(json.dumps({'version':1, 'runs':runs}), content_type='application/json', if_generation_match=generation, timeout=30)
            return publish(bucket)
        except PreconditionFailed:
            continue
    raise RuntimeError('State contention; retry event')

def transport_delays(event):
    from google.cloud import storage
    data = event.data
    name = data['name']
    if data['bucket'] != os.environ['GCS_BUCKET'] or not eligible(name):
        return
    bucket = storage.Client().bucket(data['bucket'])
    blob = bucket.blob(name, generation=int(data['generation']))
    document = json.loads(blob.download_as_bytes(timeout=30))
    process(bucket, observations(document))

def eligible(name):
    return name.startswith(('processed/gtfs_realtime/', 'raw/gtfs_realtime/')) and name.endswith('.json') and not name.endswith('.metadata.json')

# Importing pure aggregation helpers does not require the cloud runtime.
try:
    import functions_framework
    transport_delays = functions_framework.cloud_event(transport_delays)
except ImportError:
    pass

if __name__ == '__main__':
    import argparse
    from google.cloud import storage
    parser = argparse.ArgumentParser()
    parser.add_argument('--bucket', required=True)
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    bucket = storage.Client().bucket(args.bucket)
    now = datetime.now(timezone.utc)
    rows = []
    files = 0
    for prefix in ('raw/gtfs_realtime/', 'processed/gtfs_realtime/'):
        for blob in bucket.list_blobs(prefix=prefix):
            if not eligible(blob.name):
                continue
            date = ''.join(blob.name.split('/')[2:5])
            if date < cutoff(now):
                continue
            rows.extend(observations(json.loads(blob.download_as_bytes(timeout=30))))
            files += 1
    summary = summarize(merge({}, rows, now), now) if args.dry_run else process(bucket, rows)
    print(json.dumps({'files':files, 'observations':len(rows), 'summary':summary} if args.dry_run else {'files':files, 'observations':len(rows), 'summary_uri':f'gs://{args.bucket}/{SUMMARY}'}))
