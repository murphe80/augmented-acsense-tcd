import test from 'node:test';
import assert from 'node:assert/strict';
import { surfaceStrokes, surfaceLabel, surfaceColour, surfaceDistances } from '../acsense-tcd/utils/surfacePaths.js';

test('hover labels have explicit boundaries', () => {
    assert.equal(surfaceLabel(-0.51), 'smooth');
    assert.equal(surfaceLabel(-0.5), 'slight');
    assert.equal(surfaceLabel(0.49), 'slight');
    assert.equal(surfaceLabel(0.5), 'severe');
});
test('gradient preserves continuous geometry and uses intermediate colours', () => {
    const strokes = surfaceStrokes({geometry:{coordinates:[[1,2],[3,4],[5,6]]},properties:{zScores:[-1,1,0]}});
    assert.deepEqual(strokes[0].points[0], [2,1]);
    assert.deepEqual(strokes.at(-1).points[1], [6,5]);
    for (let i=1;i<strokes.length;i++) assert.deepEqual(strokes[i-1].points[1], strokes[i].points[0]);
    assert.ok(new Set(strokes.map(s=>s.color)).size > 20);
    assert.equal(surfaceColour(-1), '#1a9850');
    assert.equal(surfaceColour(0), '#ffff00');
    assert.equal(surfaceColour(1), '#d73027');
});
test('rejects missing roughness instead of showing misleading colours', () => {
    assert.throws(()=>surfaceStrokes({geometry:{coordinates:[[1,2],[3,4]]},properties:{zScores:[1]}}));
});

test('route distances split interpolated roughness at both boundaries in either direction', () => {
    for (const zScores of [[-1, 1], [1, -1]]) {
        const feature={geometry:{coordinates:[[0,0],[1,0]]},properties:{zScores}};
        assert.deepEqual(surfaceDistances(feature,()=>100),{smooth:25,slight:50,severe:25,unknown:0});
    }
});

test('route distances classify constant boundary scores and weight by segment length', () => {
    const feature={geometry:{coordinates:[[0,0],[10,0],[40,0]]},properties:{zScores:[-0.5,-0.5,0.5]}};
    assert.deepEqual(surfaceDistances(feature,(a,b)=>b[0]-a[0]),{smooth:0,slight:40,severe:0,unknown:0});
    feature.properties.zScores=[0.5,0.5,0.5];
    assert.deepEqual(surfaceDistances(feature,(a,b)=>b[0]-a[0]),{smooth:0,slight:0,severe:40,unknown:0});
    feature.properties.zScores=[NaN,0,0];
    assert.throws(()=>surfaceDistances(feature,()=>100));
});

test('unmeasured external sections remain unknown rather than receiving smooth colours', () => {
    const feature={geometry:{coordinates:[[0,0],[10,0],[30,0]]},properties:{zScores:[null,-1,-1]}};
    assert.equal(surfaceStrokes(feature)[0].label,'unknown');
    assert.equal(surfaceStrokes(feature)[0].color,'#697586');
    assert.deepEqual(surfaceDistances(feature,(a,b)=>b[0]-a[0]),{smooth:20,slight:0,severe:0,unknown:10});
});
