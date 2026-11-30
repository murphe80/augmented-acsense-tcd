// Ported from sensor-data-collection/scripts/fetch_gtfs_realtime.py:
// accept both protobuf JSON conventions and select exact GTFS stop IDs.
const field = (object, snake, camel) => object?.[snake] ?? object?.[camel];
const relation = value => String(value ?? '').toUpperCase();
const number = value => value !== null && value !== '' && Number.isFinite(Number(value)) ? Number(value) : null;

// GTFS service time is measured from local noon minus 12 hours, including DST days.
export function scheduledEpoch(date, time) {
    if (!/^\d{8}$/.test(date || '') || !/^\d+:\d{2}:\d{2}$/.test(time || '')) return null;
    const noon = Date.UTC(+date.slice(0,4), +date.slice(4,6)-1, +date.slice(6,8), 12);
    const localHour = +new Intl.DateTimeFormat('en-GB', {timeZone:'Europe/Dublin',hour:'2-digit',hourCycle:'h23'}).format(noon);
    const [h,m,s] = time.split(':').map(Number);
    return noon/1000 - (localHour-12)*3600 - 43200 + h*3600 + m*60 + s;
}

export function readFeed(feed) {
    if (!feed || typeof feed !== 'object' || !feed.header || !Array.isArray(feed.entity ?? [])) {
        throw new Error('Malformed NTA feed');
    }
    return feed;
}

export function selectStops(feed, stopIds, index, receivedAt) {
    readFeed(feed);
    const results = Object.fromEntries(stopIds.map(id => [id, {
        stopId: id, receivedAt, feedTimestamp: number(feed.header.timestamp),
        departures: [], matchingTripUpdates: [],
    }]));
    for (const entity of feed.entity ?? []) {
        const update = field(entity, 'trip_update', 'tripUpdate');
        if (!update || field(entity, 'is_deleted', 'isDeleted')) continue;
        const trip = update.trip ?? {};
        const tripId = String(field(trip, 'trip_id', 'tripId') ?? '');
        const known = index.trips[tripId];
        const routeId = String(field(trip, 'route_id', 'routeId') ?? known?.routeId ?? '');
        const route = index.routes[routeId];
        const updates = field(update, 'stop_time_update', 'stopTimeUpdate') ?? [];
        if (!Array.isArray(updates)) continue;
        const matches = new Map();
        for (const stop of updates) {
            const stopId = String(field(stop, 'stop_id', 'stopId') ?? '');
            const result = results[stopId];
            if (!result) continue;
            if (!matches.has(stopId)) matches.set(stopId, []);
            matches.get(stopId).push(stop);
            const tripRelation = relation(field(trip, 'schedule_relationship', 'scheduleRelationship'));
            const stopRelation = relation(field(stop, 'schedule_relationship', 'scheduleRelationship'));
            const cancelled = ['CANCELED', 'CANCELLED', '3'].includes(tripRelation);
            const skipped = ['SKIPPED', '1'].includes(stopRelation);
            const noData = ['NO_DATA', '2'].includes(stopRelation);
            const scheduled = known?.stopTimes?.[String(field(stop, 'stop_sequence', 'stopSequence'))];
            const baseTime = scheduled?.stopId === stopId ? scheduledEpoch(field(trip, 'start_date', 'startDate'), scheduled.time) : null;
            const absoluteTime = number(stop.departure?.time ?? stop.arrival?.time);
            const delaySeconds = number(stop.departure?.delay ?? stop.arrival?.delay);
            const time = absoluteTime ?? (baseTime !== null && delaySeconds !== null ? baseTime + delaySeconds : null);
            result.departures.push({ tripId, routeId, directionId: field(trip, 'direction_id', 'directionId') ?? known?.directionId ?? '', route: route?.name || routeId || 'Route unavailable',
                destination: scheduled?.destination || known?.destination || 'Destination unavailable',
                expectedTime: noData ? null : time, delaySeconds,
                status: cancelled ? 'cancelled' : skipped ? 'skipped' : noData ? 'no-data' : 'expected',
                stopSequence: number(field(stop, 'stop_sequence', 'stopSequence')) });
        }
        for (const [stopId, stops] of matches) {
            const stopKey = 'stop_time_update' in update ? 'stop_time_update' : 'stopTimeUpdate';
            const updateKey = 'trip_update' in entity ? 'trip_update' : 'tripUpdate';
            results[stopId].matchingTripUpdates.push({ ...entity, [updateKey]: { ...update, [stopKey]: stops } });
        }
    }
    for (const result of Object.values(results)) {
        result.departures.sort((a,b) => (a.expectedTime ?? Infinity) - (b.expectedTime ?? Infinity));
    }
    return results;
}

export function publicResult(result) {
    const { matchingTripUpdates, ...publicData } = result;
    return publicData;
}

export function createTransportService({ stopIds, index, fetchFeed, archive, now = Date.now, ttl = 60000 }) {
    const allowed = new Set(stopIds);
    const cache = new Map();
    let feedRequest = null;
    let warmRequest = null;
    const stopRequests = new Map();
    const pendingArchives = new Set();
    function load() {
        if (!feedRequest) {
            feedRequest = Promise.resolve().then(fetchFeed).then(readFeed).finally(() => { feedRequest = null; });
        }
        return feedRequest;
    }
    function saveArchive(results, reason) {
        const task = Promise.resolve().then(() => archive({ received_at_utc: new Date(now()).toISOString(), reason, stops: results }))
            .catch(() => { console.error('Transport archive failed; check GCS configuration and availability.'); })
            .finally(() => pendingArchives.delete(task));
        pendingArchives.add(task);
    }
    async function update(ids, reason) {
        const feed = await load();
        const stamp = now();
        const selected = selectStops(feed, ids, index, new Date(stamp).toISOString());
        for (const [id,result] of Object.entries(selected)) cache.set(id, { result:publicResult(result), time:stamp });
        saveArchive(selected, reason);
    }
    function snapshot() {
        return Object.fromEntries([...cache].map(([id, value]) => [id, value.result]));
    }
    return {
        pendingArchives,
        async all() {
            if (!stopIds.every(id => cache.has(id) && now() - cache.get(id).time < ttl)) {
                if (!warmRequest) warmRequest = update(stopIds, 'startup').finally(() => { warmRequest = null; });
                try { await warmRequest; }
                catch { return { stops:snapshot(), refreshFailed:true }; }
            }
            return { stops:snapshot(), refreshFailed:false };
        },
        async refresh(id) {
            if (!allowed.has(id)) throw new Error('Unknown transport stop');
            if (!stopRequests.has(id)) stopRequests.set(id, update([id], 'manual-stop-refresh').finally(() => stopRequests.delete(id)));
            try { await stopRequests.get(id); }
            catch { return { stop:cache.get(id)?.result ?? null, refreshFailed:true }; }
            return { stop:cache.get(id).result, refreshFailed:false };
        },
        hasStop: id => allowed.has(id),
    };
}
