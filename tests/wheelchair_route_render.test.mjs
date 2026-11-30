// Browser regression: node tests/wheelchair_route_render.test.mjs
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { chromium } from '../acsense-tcd/node_modules/playwright-core/index.mjs';

const read = path => readFileSync(new URL(path, import.meta.url), 'utf8');
const browser = await chromium.launch({executablePath: process.env.CHROME_PATH || '/usr/bin/chromium', headless:true, args:['--no-sandbox','--headless=new']});
try {
    const page = await browser.newPage({viewport:{width:1000,height:700}});
    await page.setContent('<div id="map" style="width:1000px;height:700px"></div>');
    await page.addStyleTag({content:read('../acsense-tcd/node_modules/leaflet/dist/leaflet.css')});
    await page.addStyleTag({content:read('../acsense-tcd/components/OverworldMap.client.vue').split('<style>')[1].split('</style>')[0]});
    await page.addScriptTag({content:read('../acsense-tcd/node_modules/leaflet/dist/leaflet.js')});
    await page.addScriptTag({content:read('../acsense-tcd/utils/surfacePaths.js').replaceAll('export function','function')});
    await page.addScriptTag({content:read('../acsense-tcd/utils/wheelchairRouteControl.js').replace(/^import .*;\n/gm,'').replace('export function','function')});
    await page.evaluate(() => {
        window.map=L.map('map',{zoomAnimation:false,fadeAnimation:false}).setView([53.344,-6.255],17);
        window.fetch=async()=>({ok:true,json:async()=>({
            geometry:{coordinates:[[-6.258,53.344],[-6.256,53.344],[-6.254,53.344],[-6.252,53.344]]},
            properties:{zScores:[-1,-1,1,1],distanceMetres:400,severeMetres:100,entrances:[],startSnapMetres:0,endSnapMetres:0}
        })});
        window.dispose=addWheelchairRouteControl(map);
    });
    for(let attempt=0;attempt<2;attempt++) {
        await page.getByRole('button',{name:'Draw wheelchair route'}).click();
        await page.locator('#map').press('Enter');
        await page.locator('#map').press('Enter');
        await page.locator('.route-roughness').waitFor({state:'visible'});
        assert.equal(await page.locator('.leaflet-surfacePaths-pane').count(),0);
        const tooltips=await page.evaluate(()=>Object.values(map._layers).filter(l=>l.options.pane==='wheelchairRoute'&&l.getTooltip?.()&&!l.getTooltip().options.permanent).map(l=>l.getTooltip().getContent()));
        assert.ok(tooltips.length>0);
        assert.ok(tooltips.every(label=>['smooth','slight','severe','unknown'].includes(label)));
        await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
        const rendered=await page.evaluate(()=>{
            const pane=map.getPane('wheelchairRoute'),canvas=pane.querySelector('canvas');
            const pixels=canvas.getContext('2d').getImageData(0,0,canvas.width,canvas.height).data;
            let green=0,red=0;
            for(let i=0;i<pixels.length;i+=4) {
                if(pixels[i]===26&&pixels[i+1]===152&&pixels[i+2]===80&&pixels[i+3]===255)green++;
                if(pixels[i]===215&&pixels[i+1]===48&&pixels[i+2]===39&&pixels[i+3]===255)red++;
            }
            return {canvases:pane.querySelectorAll('canvas').length,svgs:pane.querySelectorAll('svg').length,green,red};
        });
        assert.equal(rendered.canvases,1,'Reuse one renderer when redrawing');
        assert.equal(rendered.svgs,0,'No SVG casing may cover the coloured canvas');
        assert.ok(rendered.green>100,'Smooth surface must be visible');
        assert.ok(rendered.red>100,'Severe surface must be visible');
        await page.getByRole('button',{name:'Clear route'}).click();
    }
    await page.evaluate(()=>dispose());
    assert.equal(await page.locator('.leaflet-wheelchairRoute-pane canvas').count(),0);
    console.log('PASS: roughness colours visible on draw/redraw; renderer cleaned up.');
} finally {
    await browser.close();
}
