import test from 'node:test';
import assert from 'node:assert/strict';
import { historicalDelay, attachHistory } from '../acsense-tcd/server/utils/transport-history.js';
test('28-day window expires without uploads; direction is isolated and zero is available',()=>{
    const summary={days:{20261025:{'["s","r","0"]':{count:1,totalSeconds:999}},20261026:{'["s","r","0"]':{count:2,totalSeconds:120}},20261122:{'["s","r","0"]':{count:1,totalSeconds:0}}}};
    assert.equal(historicalDelay(summary,'s',{routeId:'r',directionId:0},new Date('2026-11-22T12:00:00Z')),40);
    assert.equal(historicalDelay(summary,'s',{routeId:'r',directionId:1},new Date('2026-11-22T12:00:00Z')),null);
    assert.equal(historicalDelay(summary,'s',{routeId:'r',directionId:0},new Date('2026-12-20T12:00:00Z')),null);
});
test('missing summary leaves live result intact and history unavailable',()=>{
    const original={stopId:'s',departures:[{routeId:'r',expectedTime:100}]};
    assert.equal(attachHistory(original,null).departures[0].historicalDelaySeconds,null);
    assert.equal(original.departures[0].historicalDelaySeconds,undefined);
});
