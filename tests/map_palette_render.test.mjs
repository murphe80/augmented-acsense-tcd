import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {chromium} from '../acsense-tcd/node_modules/playwright-core/index.mjs';
const read=p=>readFileSync(new URL(p,import.meta.url),'utf8');
const browser=await chromium.launch({executablePath:process.env.CHROME_PATH||'/usr/bin/chromium',args:['--no-sandbox','--headless=new']});
try {
    const page=await browser.newPage({viewport:{width:1000,height:700}});
    await page.goto('about:blank');
    await page.setContent('<div id="map" style="width:1000px;height:700px"></div>');
    await page.addStyleTag({content:read('../acsense-tcd/assets/css/leaflet.css')});
    await page.addStyleTag({content:read('../acsense-tcd/components/OverworldMap.client.vue').split('<style>')[1].split('</style>')[0]});
    await page.addScriptTag({content:read('../acsense-tcd/node_modules/leaflet/dist/leaflet.js')});
    for(const file of ['mapPalette','campusOverlay','surfacePaths','wheelchairRouteControl']) {
        await page.addScriptTag({content:read(`../acsense-tcd/utils/${file}.js`).replace(/^import .*;\n/gm,'').replaceAll('export function','function').replaceAll('export const','const')});
    }
    await page.addScriptTag({content: 'const markRaw=x=>x; window.component='+read('../acsense-tcd/components/OverworldMap.client.vue').split('<script>')[1].split('</script>')[0].replace(/^import .*\n/gm,'').replace('export default','')});
    await page.evaluate(source=>{
        window.vm={...component.data(),isDarkMode:false,spaceStyles:[{category:'Quiet',styled_label:'Quiet',icon:'data:image/svg+xml,<svg xmlns="http://www.w3.org/2000/svg"/>'}],studentSpaces:[{name:'Quiet space',type:'Quiet',location:[53.344,-6.255]}],buildings:[], $emit:()=>{}};
        for(const [name,method] of Object.entries(component.methods))vm[name]=method.bind(vm);
        vm.map=L.map('map',{zoomAnimation:false}).setView([53.344,-6.255],17);
        vm.buildings_objects=L.geoJSON().addTo(vm.map);
        vm.addStudentSpaces();
        const bounds=[[53.342,-6.26],[53.346,-6.25]];
        const overlay=campusSvgOverlay(source,bounds).addTo(vm.map);
        overlay.paletteUrls=[overlay._url,campusSvgOverlay(accessibleCampusSvg(source),bounds)._url];
        vm.overlays_objects.push(overlay);
        window.original=overlay._url;
        window.fetch=async()=>({ok:true,json:async()=>({geometry:{coordinates:[[-6.258,53.344],[-6.255,53.344],[-6.252,53.344]]},properties:{zScores:[-1,0,1],distanceMetres:400,severeMetres:100,entrances:[],startSnapMetres:0,endSnapMetres:0}})});
        window.dispose=addWheelchairRouteControl(vm.map);
    },read('../data/map/campus.svg'));
    await page.locator('.leaflet-control-layers').hover();
    const toggle=page.getByRole('switch',{name:'Colour-blind-friendly palette'});
    assert.equal(await toggle.isChecked(),false);
    await page.getByRole('checkbox',{name:'Quiet',exact:true}).uncheck();
    await page.getByRole('button',{name:'Draw wheelchair route'}).click();
    await page.locator('#map').press('Enter');await page.locator('#map').press('Enter');
    await page.locator('.route-roughness').waitFor({state:'visible'});
    await page.locator('.leaflet-control-layers').hover();
    const before=await page.evaluate(()=>({center:vm.map.getCenter(),zoom:vm.map.getZoom()}));
    await toggle.focus();
    await toggle.press('Space');
    assert.equal(await toggle.isChecked(),true);
    // Late overlay registration must not replace or reset the switch.
    await page.evaluate(()=>vm.layerControl.addOverlay(L.layerGroup(), 'Transport stops'));
    assert.equal(await toggle.isChecked(),true);
    assert.equal(await page.getByRole('checkbox',{name:'Transport stops',exact:true}).count(),1);
    assert.equal(await page.getByRole('checkbox',{name:'1 · Quiet',exact:true}).isChecked(),false);
    assert.deepEqual(await page.evaluate(()=>({center:vm.map.getCenter(),zoom:vm.map.getZoom()})),before);
    assert.ok(await page.evaluate(()=>vm.overlays_objects[0]._url!==original));
    assert.deepEqual(await page.locator('.route-roughness-swatch').evaluateAll(els=>els.map(e=>e.style.backgroundColor)),['rgb(30, 136, 229)','rgb(255, 193, 7)','rgb(216, 27, 96)','rgb(105, 117, 134)']);
    await page.getByRole('checkbox',{name:'1 · Quiet',exact:true}).check();
    assert.equal(await page.locator('.accessible-space-symbol b').textContent(),'1');
    await page.screenshot({path:'/tmp/colour-blind-map.png'});
    await toggle.uncheck();
    assert.ok(await page.evaluate(()=>vm.overlays_objects[0]._url===original));
    assert.equal(await page.locator('.accessible-space-symbol').count(),0);
    assert.equal(await page.locator('.route-roughness-swatch').first().evaluate(e=>e.style.backgroundColor),'rgb(26, 152, 80)');
    await page.evaluate(()=>{dispose();component.beforeUnmount.call(vm);});
    console.log('PASS: palette toggle, hidden layers, viewport, existing route, original restoration and cleanup.');
} finally {await browser.close();}
