import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {accessibleCampusSvg, categoryColour} from '../acsense-tcd/utils/mapPalette.js';
import {surfaceColour, surfaceStrokes} from '../acsense-tcd/utils/surfacePaths.js';

test('palette recolours light and dark campus paint without touching geometry or IDs',()=>{
    for(const name of ['Overworld_1.svg','Overworld_1_dark.svg','trinity_halls.svg']) {
        const source=readFileSync(new URL('../supabase/seed_files/overlays/'+name,import.meta.url),'utf8');
        const result=accessibleCampusSvg(source);
        assert.notEqual(result,source);
        assert.deepEqual(result.match(/\bd="[^"]*"/g),source.match(/\bd="[^"]*"/g));
        assert.ok(result.includes('#004D40'));
        assert.ok(result.includes('#A6A6A6'));
        assert.ok(!result.includes('#1E88E5'));
        assert.ok(!result.includes('#FFC107'));
    }
    assert.equal(accessibleCampusSvg('<path id="x" fill="#0087a2" stroke="url(#396)"/>'),'<path id="x" fill="#A6A6A6" stroke="url(#396)"/>');
    assert.equal(categoryColour(4),categoryColour(0));
});
test('accessible roughness uses labelled categories, preserving default continuous colours',()=>{
    assert.equal(surfaceColour(-1),'#1a9850');
    assert.equal(surfaceColour(-1,true),'#1E88E5');
    assert.equal(surfaceColour(0,true),'#FFC107');
    assert.equal(surfaceColour(1,true),'#D81B60');
    assert.equal(surfaceColour(null,true),'#697586');
    const feature={geometry:{coordinates:[[0,0],[1,1]]},properties:{zScores:[-1,1]}};
    const original=surfaceStrokes(feature),accessible=surfaceStrokes(feature,true);
    assert.deepEqual(accessible.map(s=>[s.points,s.label]),original.map(s=>[s.points,s.label]));
    assert.equal(new Set(accessible.map(s=>s.color)).size,3);
});
