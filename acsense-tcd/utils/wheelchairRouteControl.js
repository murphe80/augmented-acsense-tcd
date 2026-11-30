import L from 'leaflet';
import { surfaceStrokes, surfaceDistances, surfaceColour } from './surfacePaths.js';

export function addWheelchairRouteControl(map) {
    if(!map.getPane('wheelchairRoute'))map.createPane('wheelchairRoute').style.zIndex=470;
    // Keep casing, surface strokes and endpoints on one renderer: Leaflet stacks SVG above canvas.
    const renderer=L.canvas({padding:.5,pane:'wheelchairRoute'});
    const control=L.control({position:'topleft'}),layer=L.featureGroup().addTo(map);
    let accessible=false;
    const surfaceLayers = [], surfaceSwatches = [];
    function updatePalette(event) {
        accessible=event.enabled;
        for(const {line, score} of surfaceLayers)line.setStyle({color:surfaceColour(score, accessible)});
        for(const {swatch, score} of surfaceSwatches)swatch.style.backgroundColor=surfaceColour(score, accessible);
    }
    map.on('palettechange',updatePalette);
    let drawing=false,start=null,down=null,preview=null,request=null,disposed=false,suppressClick=false;
    const savedHandlers=new Map(),container=map.getContainer();
    const panel=L.DomUtil.create('section','wheelchair-routing leaflet-bar');
    panel.setAttribute('aria-label','Wheelchair route planner');
    const button=document.createElement('button');button.type='button';button.className='route-draw-button';button.textContent='Draw wheelchair route';
    const status=document.createElement('p');status.className='route-status';status.setAttribute('role','status');status.textContent='Find a wheelchair-accessible path';
    const clear=document.createElement('button');clear.type='button';clear.className='route-clear-button';clear.textContent='Clear route';clear.hidden=true;
    const roughness=document.createElement('section');roughness.className='route-roughness';roughness.hidden=true;
    roughness.setAttribute('aria-label','Surface roughness on recommended route');
    const labels={smooth:'Smooth',slight:'Slightly rough',severe:'Severely rough',unknown:'Unknown'};
    panel.append(button,status,roughness,clear);L.DomEvent.disableClickPropagation(panel);L.DomEvent.disableScrollPropagation(panel);
    control.onAdd=()=>panel;control.addTo(map);
    function drawingMode(enabled) {
        drawing=enabled;container.classList.toggle('drawing-wheelchair-route',enabled);
        button.textContent=enabled?'Cancel drawing':'Draw wheelchair route';button.setAttribute('aria-pressed',String(enabled));
        for(const name of ['dragging','doubleClickZoom','boxZoom']) {
            const handler=map[name];if(!handler)continue;
            if(enabled) {savedHandlers.set(name,handler.enabled());handler.disable();}
            else if(savedHandlers.get(name))handler.enable();
        }
        if(!enabled) {savedHandlers.clear();down=null;}
    }
    function clearRoute() {
        surfaceLayers.length=0;surfaceSwatches.length=0;
        request?.abort();request=null;layer.clearLayers();start=null;preview=null;clear.hidden=true;roughness.hidden=true;roughness.replaceChildren();
    }
    function endpoint(latlng,label) {
        return L.circleMarker(latlng,{renderer,pane:'wheelchairRoute',radius:7,color:'#112f51',weight:3,fillColor:'#fff',fillOpacity:1,interactive:false})
            .bindTooltip(label,{permanent:true,direction:'top',className:'route-endpoint-label'}).addTo(layer);
    }
    function chooseStart(latlng) {
        start=latlng;endpoint(start,'A');clear.hidden=false;
        preview=L.polyline([start,start],{renderer,pane:'wheelchairRoute',color:'#225da8',weight:3,dashArray:'6 7',interactive:false}).addTo(layer);
        status.textContent='Choose the destination. Escape cancels.';
    }
    async function finish(end) {
        if(!start)return;
        const origin=start;drawingMode(false);if(preview)layer.removeLayer(preview);preview=null;
        endpoint(end,'B');status.textContent='Finding a route using measured surfaces…';
        request?.abort();const controller=new AbortController();request=controller;
        try {
            const response=await fetch('/api/routing/route',{method:'POST',headers:{'Content-Type':'application/json'},
                body:JSON.stringify({start:[origin.lng,origin.lat],end:[end.lng,end.lat]}),signal:controller.signal});
            const feature=await response.json();
            if(!response.ok)throw new Error(feature.statusMessage||'The route could not be calculated. Please try again.');
            if(disposed||controller.signal.aborted)return;
            layer.clearLayers();const points=feature.geometry.coordinates.map(c=>[c[1],c[0]]);
            L.polyline(points,{renderer,pane:'wheelchairRoute',color:'#153c70',weight:11,opacity:.9,interactive:false}).addTo(layer);
            L.polyline(points,{renderer,pane:'wheelchairRoute',color:'#fff',weight:8,opacity:1,interactive:false}).addTo(layer);
            surfaceLayers.length=0;surfaceSwatches.length=0;
            for(const stroke of surfaceStrokes(feature)) {
                const line=L.polyline(stroke.points,{renderer,pane:'wheelchairRoute',color:accessible ? surfaceColour(stroke.score,true) : stroke.color,weight:5,opacity:1})
                    .bindTooltip(stroke.label,{sticky:true}).bindPopup(stroke.label).addTo(layer);
                surfaceLayers.push({line,score:stroke.score});
            }
            const distances=surfaceDistances(feature,(a,b)=>L.latLng(a[1],a[0]).distanceTo(L.latLng(b[1],b[0])));
            const title=document.createElement('strong');title.textContent='Surface roughness';roughness.replaceChildren(title);
            for(const [label,score] of [['smooth',-1],['slight',0],['severe',1],['unknown',null]]) {
                const row=document.createElement('div');row.className='route-roughness-row';
                const swatch=document.createElement('span');swatch.className='route-roughness-swatch';swatch.style.backgroundColor=surfaceColour(score, accessible);surfaceSwatches.push({swatch,score});swatch.setAttribute('aria-hidden','true');
                const text=document.createElement('span');text.textContent=labels[label];
                const value=document.createElement('span');value.className='route-roughness-distance';
                value.textContent=distances[label]>0&&distances[label]<1?'<1 m':`${Math.round(distances[label])} m`;
                row.append(swatch,text,value);roughness.append(row);
            }
            roughness.hidden=false;
            endpoint(points[0],'A');endpoint(points.at(-1),'B');
            const p=feature.properties;status.textContent=`${p.distanceMetres} m · ${Math.round(p.severeMetres)} m on severe surfaces`+
                (p.entrances.length?` · Via ${p.entrances.join(' and ')}`:'');
            if(p.startSnapMetres>5||p.endSnapMetres>5)status.textContent+=' · Endpoints placed on the nearest paths.';
            map.fitBounds(L.latLngBounds(points),{padding:[55,80],maxZoom:19});
        } catch(error) {
            if(error.name!=='AbortError'&&!disposed) {layer.clearLayers();roughness.hidden=true;status.textContent=error.message;}
        } finally {if(request===controller)request=null;}
    }
    button.addEventListener('click',()=> {
        if(drawing){drawingMode(false);clearRoute();status.textContent='Drawing cancelled.';return;}
        clearRoute();map.closePopup();drawingMode(true);status.textContent='Click two places or drag a line. Escape cancels.';container.focus();
    });
    clear.addEventListener('click',()=> {drawingMode(false);clearRoute();status.textContent='Find a wheelchair accessible path';});
    const isControl=e=>e.target instanceof Element&&!!e.target.closest('.leaflet-control');
    function pointerDown(e) {
        if(!drawing||isControl(e)||e.button>0)return;
        e.preventDefault();e.stopImmediatePropagation();down={point:map.mouseEventToContainerPoint(e),latlng:map.mouseEventToLatLng(e),pointerId:e.pointerId,hadStart:!!start};
        container.setPointerCapture?.(e.pointerId);
    }
    function pointerMove(e) {
        if(!drawing||isControl(e))return;
        e.stopImmediatePropagation();
        if(down&&!start&&map.mouseEventToContainerPoint(e).distanceTo(down.point)>6)chooseStart(down.latlng);
        if(start&&preview)preview.setLatLngs([start,map.mouseEventToLatLng(e)]);
    }
    function pointerUp(e) {
        if(!drawing||!down||e.pointerId!==down.pointerId)return;
        e.preventDefault();e.stopImmediatePropagation();suppressClick=true;
        const gesture=down;down=null;container.releasePointerCapture?.(e.pointerId);
        const end=map.mouseEventToLatLng(e),dragged=map.mouseEventToContainerPoint(e).distanceTo(gesture.point)>6;
        if(gesture.hadStart||dragged) {if(!start)chooseStart(gesture.latlng);finish(end);}
        else if(!start)chooseStart(end);
    }
    function click(e) {if(isControl(e)){suppressClick=false;return;}if((drawing&&!isControl(e))||suppressClick){suppressClick=false;e.preventDefault();e.stopImmediatePropagation();}}
    function key(e) {
        if(e.key==='Escape'&&drawing){e.preventDefault();drawingMode(false);clearRoute();status.textContent='Drawing cancelled.';}
        if(e.key==='Enter'&&drawing&&e.target===container){e.preventDefault();start?finish(map.getCenter()):chooseStart(map.getCenter());}
    }
    function cancelPointer(){down=null;}
    const listeners=[['pointerdown',pointerDown],['pointermove',pointerMove],['pointerup',pointerUp],['pointercancel',cancelPointer],['click',click],['dblclick',click],['keydown',key]];
    for(const [event,fn] of listeners)container.addEventListener(event,fn,true);
    return ()=> {map.off('palettechange',updatePalette);disposed=true;request?.abort();drawingMode(false);for(const [event,fn] of listeners)container.removeEventListener(event,fn,true);map.removeControl(control);map.removeLayer(layer);map.removeLayer(renderer);};
}
