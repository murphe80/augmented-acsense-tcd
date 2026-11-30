import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {chromium} from '../acsense-tcd/node_modules/playwright-core/index.mjs';

const read = path => readFileSync(new URL(path, import.meta.url),'utf8');
const browser = await chromium.launch({executablePath:process.env.CHROME_PATH || '/usr/bin/chromium',args:['--no-sandbox','--headless=new']});
try {
    const page = await browser.newPage({viewport:{width:1200,height:850}});
    await page.setContent('<div id="map" style="width:100%;height:800px"></div>');
    await page.addStyleTag({content:read('../acsense-tcd/assets/css/leaflet.css')});
    await page.addScriptTag({content:read('../acsense-tcd/node_modules/leaflet/dist/leaflet.js')});
    await page.addScriptTag({content:read('../acsense-tcd/utils/campusOverlay.js').replace(/^import .*;\n/gm,'').replace('export function','function')});
    await page.evaluate(({source,bounds})=>{
        window.map=L.map('map',{zoomSnap:0.25}).fitBounds(bounds);
        window.overlay=campusSvgOverlay(source,bounds).addTo(map);
        const svg = new DOMParser().parseFromString(decodeURIComponent(overlay.getElement().src.split(',')[1]),'image/svg+xml').documentElement;
        if (svg.getAttribute('preserveAspectRatio') !== 'none' || !svg.hasAttribute('viewBox')) throw new Error('SVG must fill the geographic viewport without letterboxing');
    },{source:read('../data/map/campus.svg'),bounds:JSON.parse(read('../data/map/pedestrian-grid.json')).bounds});
    for(const width of [1200,760]) {
        await page.setViewportSize({width,height:850});
        await page.evaluate(()=>map.invalidateSize({pan:false}));
        for(const zoom of [16,17.25,18,19,17.25]) {
            await page.evaluate(zoom=>new Promise(resolve=>{
                map.once('zoomend',()=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
                map.setZoom(zoom);
            }),zoom);
            const error=await page.evaluate(()=>{
                const box=overlay.getElement().getBoundingClientRect();
                const container=map.getContainer().getBoundingClientRect();
                return [[box.left,box.top,overlay.getBounds().getNorthWest()],[box.right,box.bottom,overlay.getBounds().getSouthEast()]].map(([x,y,latlng])=>{
                    const expected=map.latLngToContainerPoint(latlng);
                    return Math.hypot(x-container.x-expected.x,y-container.y-expected.y);
                });
            });
            assert.ok(error.every(e=>e<1),`SVG artwork must track map coordinates at width ${width}, zoom ${zoom}: ${error}`);
        }
    }
    console.log('PASS: campus SVG artwork aligns at fractional zooms and after resizing.');
} finally {await browser.close();}
