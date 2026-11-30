import test from 'node:test';
import assert from 'node:assert/strict';
import { createTransportService, selectStops } from '../acsense-tcd/server/utils/transport-core.js';
const index={routes:{r:{name:'39A'}},trips:{t:{routeId:'r',destination:'City centre'}}};
const feed=(time=100)=>({header:{timestamp:String(time)},entity:[{id:'entity',tripUpdate:{trip:{tripId:'t'},stopTimeUpdate:[
    {stopId:'A',departure:{time:String(time+100)}},{stopId:'B',departure:{time:String(time+200)}}]}}]});

test('matches exact IDs, accepts camelCase, joins route and headsign, archives only selected stop updates',()=>{
    const r=selectStops(feed(),['A','AB'],index,'now');
    assert.equal(r.A.departures[0].route,'39A');
    assert.equal(r.A.departures[0].destination,'City centre');
    assert.equal(r.A.departures[0].expectedTime,200);
    assert.equal(r.A.matchingTripUpdates[0].tripUpdate.stopTimeUpdate.length,1);
    assert.equal(r.A.matchingTripUpdates[0].tripUpdate.stopTimeUpdate[0].stopId,'A');
    assert.deepEqual(r.AB.departures,[]);
});
test('snake_case cancellations, skipped stops and missing times are explicit',()=>{
    const f={header:{timestamp:100},entity:[{trip_update:{trip:{trip_id:'t',schedule_relationship:'CANCELED'},stop_time_update:[{stop_id:'A'}]}},
        {trip_update:{trip:{trip_id:'t'},stop_time_update:[{stop_id:'A',schedule_relationship:'SKIPPED'}]}},
        {trip_update:{trip:{trip_id:'t'},stop_time_update:[{stop_id:'A',schedule_relationship:'NO_DATA',arrival:{time:200}}]}}]};
    const d=selectStops(f,['A'],index,'now').A.departures;
    assert.deepEqual(d.map(x=>x.status),['cancelled','skipped','no-data']);
    assert.ok(d.every(x=>x.expectedTime===null));
});
test('one shared startup request, 60-second TTL, cache hit does not archive again',async()=>{
    let calls=0,clock=1000;const archives=[];
    const service=createTransportService({stopIds:['A','B'],index,now:()=>clock,fetchFeed:async()=>{calls++;return feed();},archive:async value=>archives.push(value)});
    const [a,b]=await Promise.all([service.all(),service.all()]);
    assert.equal(calls,1);assert.deepEqual(a,b);assert.equal(Object.keys(a.stops).length,2);
    await service.all();assert.equal(calls,1);
    await Promise.all([...service.pendingArchives]);assert.equal(archives.length,1);
    assert.equal(a.stops.A.matchingTripUpdates,undefined);
    clock+=60000;await service.all();assert.equal(calls,2);
});
test('manual refresh bypasses TTL, updates only the selected stop, keeps data on failure',async()=>{
    let calls=0,fail=false;
    const service=createTransportService({stopIds:['A','B'],index,fetchFeed:async()=>{calls++;if(fail)throw Error('upstream');return feed(calls*100);},archive:async()=>{}});
    const initial=await service.all();const refreshed=await service.refresh('A');
    assert.equal(calls,2);assert.equal(refreshed.stop.departures[0].expectedTime,300);
    const all=await service.all();assert.deepEqual(all.stops.B,initial.stops.B);
    fail=true;const failed=await service.refresh('A');
    assert.equal(failed.refreshFailed,true);assert.deepEqual(failed.stop,refreshed.stop);
    await assert.rejects(service.refresh('unknown'));assert.equal(calls,3);
});
test('simultaneous refreshes share upstream request and archive per stop',async()=>{
    let calls=0;const archives=[];
    const service=createTransportService({stopIds:['A','B'],index,fetchFeed:async()=>{calls++;return feed();},archive:async r=>archives.push(r)});
    await Promise.all([service.refresh('A'),service.refresh('A'),service.refresh('B')]);
    await Promise.all([...service.pendingArchives]);assert.equal(calls,1);assert.equal(archives.length,2);
});
test('startup failure still returns cache contract and malformed feeds do not poison cache',async()=>{
    const service=createTransportService({stopIds:['A'],index,fetchFeed:async()=>({}),archive:async()=>{}});
    assert.deepEqual(await service.all(),{stops:{},refreshFailed:true});
});

test('joins delay-only updates to the matching scheduled stop sequence',()=>{
    const timetable={routes:index.routes,trips:{t:{routeId:'r',destination:'City centre',stopTimes:{'4':{stopId:'A',time:'25:10:00'}}}}};
    const f={header:{timestamp:100},entity:[{trip_update:{trip:{trip_id:'t',start_date:'20261120'},stop_time_update:[{stop_id:'A',stop_sequence:4,departure:{delay:120}}]}}]};
    const d=selectStops(f,['A'],timetable,'now').A.departures[0];
    assert.equal(d.expectedTime,Date.parse('2026-11-21T01:12:00Z')/1000);
    f.entity[0].trip_update.stop_time_update[0].stop_sequence=5;
    assert.equal(selectStops(f,['A'],timetable,'now').A.departures[0].expectedTime,null);
});
test('service times respect Dublin summer time and absolute predictions win', async()=>{
    const {scheduledEpoch}=await import('../acsense-tcd/server/utils/transport-core.js');
    assert.equal(scheduledEpoch('20260701','13:00:00'),Date.parse('2026-07-01T12:00:00Z')/1000);
    assert.equal(scheduledEpoch(undefined,'13:00:00'),null);
    const f=feed();f.entity[0].tripUpdate.stopTimeUpdate[0].departure.delay=60;
    assert.equal(selectStops(f,['A'],index,'now').A.departures[0].expectedTime,200);
});
