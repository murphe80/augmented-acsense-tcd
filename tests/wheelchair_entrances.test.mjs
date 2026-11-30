import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createWheelchairRouter} from '../acsense-tcd/server/utils/wheelchair-routing.js';

const read = path => JSON.parse(readFileSync(new URL(path,import.meta.url),'utf8'));
const network = read('../acsense-tcd/server/data/wheelchair-network.json');
const configured = read('../data/map/campus-entrances.json');
const router = createWheelchairRouter(network);

test('every configured entrance connects streets and campus in both directions',()=>{
    assert.equal(network.entrances.length,configured.length);
    for(const entry of configured) {
        const entrance=network.entrances.find(e=>e.id===entry.id);
        assert.ok(entrance,entry.name);
        for(const reverse of [false,true]) {
            const ends=[entrance.coordinates[0],entrance.coordinates.at(-1)];
            if(reverse)ends.reverse();
            const route=router.route(...ends);
            assert.ok(route.properties.entrances.includes(entry.name),entry.name);
            assert.ok(route.properties.zScores.includes(null),'Unmeasured gate surfaces stay unknown');
        }
    }
});
