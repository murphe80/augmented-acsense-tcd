import { Storage } from '@google-cloud/storage';
import { randomUUID } from 'node:crypto';
import stops from '../../public/data/transport-stops.json';
import { attachHistory } from './transport-history.js';
import { createTransportService } from './transport-core.js';

let service;
export async function getTransportService(config) {
    if (service) return service;
    const index = await useStorage('assets:transport').getItem('transport-index.json');
    if (service) return service;
    if (!index?.trips) throw new Error('Transport timetable asset unavailable');
    let storage;
    const bucket = () => {
        if (!config.gcsBucket || config.gcsBucket.includes('/')) throw new Error('Invalid GCS bucket');
        if (!storage) storage = new Storage({
            ...(config.gcsCredentialsJson ? {credentials:JSON.parse(config.gcsCredentialsJson)}
                : config.gcsKeyFile ? {keyFilename:config.gcsKeyFile} : {}),
            retryOptions:{autoRetry:false},
        });
        return storage.bucket(config.gcsBucket);
    };
    let history = null, historyExpires = 0, historyRequest;
    async function loadHistory() {
        if (Date.now() < historyExpires) return history;
        if (!historyRequest) historyRequest = (async () => {
            try {
                const [body] = await bucket().file('stats/transport-delays/summary.json').download({timeout:3000});
                history = JSON.parse(body.toString());
            } catch { /* History is optional; preserve live departures. */ }
            historyExpires = Date.now() + 60000;
            return history;
        })().finally(() => { historyRequest = null; });
        return historyRequest;
    }
    const core = createTransportService({
        stopIds: stops.stops.map(stop => stop.id), index,
        async fetchFeed() {
            if (!config.gtfsKey) throw new Error('GTFS_KEY is not configured');
            const response = await fetch('https://api.nationaltransport.ie/gtfsr/v2/TripUpdates?format=json', {
                headers: { 'x-api-key':config.gtfsKey, Accept:'application/json' },
                signal:AbortSignal.timeout(20000), redirect:'error',
            });
            if (!response.ok) throw new Error(`NTA HTTP ${response.status}`);
            return await response.json();
        },
        async archive(selection) {
            const date = selection.received_at_utc.slice(0,10).replaceAll('-', '/');
            const name = `processed/gtfs_realtime/${date}/selection_${randomUUID()}.json`;
            await bucket().file(name).save(JSON.stringify(selection), {
                contentType:'application/json', resumable:false,
                preconditionOpts:{ifGenerationMatch:0}, timeout:10000,
            });
            console.info(`Transport archive saved (${Object.keys(selection.stops).length} stops): ${name}`);
        },
    });
    service = {
        ...core,
        async all() {
            const [result, summary] = await Promise.all([core.all(), loadHistory()]);
            return {...result, stops:Object.fromEntries(Object.entries(result.stops).map(([id, stop]) => [id, attachHistory(stop, summary)]))};
        },
        async refresh(id) {
            const [result, summary] = await Promise.all([core.refresh(id), loadHistory()]);
            return {...result, stop:attachHistory(result.stop, summary)};
        },
    };
    return service;
}
