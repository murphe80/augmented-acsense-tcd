import test from 'node:test';
import assert from 'node:assert/strict';
import {createWheelchairRouter,edgeCost} from '../acsense-tcd/server/utils/wheelchair-routing.js';

function network(scores,edges=[[0,1,false],[1,3,false],[0,2,false],[2,3,false]]) {
    return {bounds:[-0.1,-0.1,0.1,0.1],campusBoundary:[[.05,.05],[.06,.05],[.06,.06],[.05,.06]],
        grid:{width:1,height:1,cells:[],scores:[],bounds:[[.05,.05],[.06,.06]]},
        street:{coordinates:[[0,0],[.0001,0],[.0001,.001],[.0002,0]],scores,edges},entrances:[]};
}
const route=data=>createWheelchairRouter(data).route(data.street.coordinates[0],data.street.coordinates[3]);

test('a longer measured path wins over an unknown shortcut, even if measurements are severe',()=>{
    const data=network([1,null,1,1]);
    const result=route(data);
    assert.deepEqual(result.geometry.coordinates,[data.street.coordinates[0],data.street.coordinates[2],data.street.coordinates[3]]);
    assert.equal(result.properties.unknownMetres,0);
    assert.ok(result.properties.severeMetres>0);
});

test('unknown paths remain usable when no measured connection exists',()=>{
    const data=network([null,null,null,null]);
    const result=route(data);
    assert.deepEqual(result.geometry.coordinates,[data.street.coordinates[0],data.street.coordinates[1],data.street.coordinates[3]]);
    assert.ok(result.properties.unknownMetres>0);
    assert.equal(result.properties.severeMetres,0);
});

test('among fully measured alternatives, avoid severe surfaces before minimising length',()=>{
    const data=network([-1,1,-1,-1]);
    assert.deepEqual(route(data).geometry.coordinates,[data.street.coordinates[0],data.street.coordinates[2],data.street.coordinates[3]]);
});

test('mixed measured and unknown segments account for unknown exposure separately',()=>{
    assert.deepEqual(edgeCost(10,null,-1),[10,0,10]);
    assert.deepEqual(edgeCost(10,-1,-1),[0,0,10]);
    assert.deepEqual(edgeCost(10,1,1),[0,10,25]);
});

function campusNetwork(blocked=[]) {
    const width=9,height=7;
    const cells=Array.from({length:width*height},(_,i)=>i).filter(i=>!blocked.includes(i));
    return {bounds:[-.001,-.001,.001,.001],campusBoundary:[[-.001,-.001],[.001,-.001],[.001,.001],[-.001,.001]],
        grid:{width,height,cells,scores:cells.map(i=>Math.floor(i/width)===2?-1:null),bounds:[[0,0],[.000063,.000081]]},
        street:{coordinates:[],scores:[],edges:[]},entrances:[]};
}
function cellPoint(data,x,y) {
    const g=data.grid,top=Math.log(Math.tan(Math.PI/4+g.bounds[1][0]*Math.PI/360));
    return [(x+.5)/g.width*g.bounds[1][1],(2*Math.atan(Math.exp(top*(1-(y+.5)/g.height)))-Math.PI/2)*180/Math.PI];
}
test('endpoints slightly beside a recording follow the measured path with no unknown detour',()=>{
    const data=campusNetwork(),router=createWheelchairRouter(data);
    const result=router.route(cellPoint(data,1,3),cellPoint(data,7,3));
    assert.equal(result.properties.unknownMetres,0);
    assert.ok(result.properties.zScores.every(z=>z===-1));
});
test('nearby measurements across a blocked row cannot attract endpoint snapping',()=>{
    const data=campusNetwork(Array.from({length:9},(_,x)=>3*9+x));
    const router=createWheelchairRouter(data),point=cellPoint(data,4,4);
    const snapped=router.snap(point);
    assert.equal(data.grid.scores[snapped.id],null);
});
test('distant unmeasured endpoints remain unknown',()=>{
    const data=campusNetwork(),router=createWheelchairRouter(data);
    const snapped=router.snap(cellPoint(data,4,6));
    assert.equal(data.grid.scores[snapped.id],null);
});
