import L from 'leaflet';
import { createApp, reactive } from 'vue';
import TransportStopPopup from '~/components/TransportStopPopup.vue';

export async function addTransportLayer(map, control, signal) {
    const response = await fetch('/data/transport-stops.json', {signal});
    if (!response.ok) throw new Error('Static transport stops unavailable');
    const { stops } = await response.json();
    if (signal.aborted) return () => {};
    const state = reactive({ results:{}, failures:{}, refreshing:{}, loading:true, initialFailed:false });
    const layer = L.layerGroup().addTo(map);
    const apps = new Set();
    const hoverTimers = new Set();
    async function refreshStop(id) {
        if (state.refreshing[id] || signal.aborted) return;
        state.refreshing[id] = true;
        try {
            const response = await fetch(`/api/transport/stops/${encodeURIComponent(id)}/refresh`, {method:'POST',signal});
            if (!response.ok) throw new Error('Refresh failed');
            const result = await response.json();
            if (result.stop) state.results[id] = result.stop;
            state.failures[id] = !!result.refreshFailed;
        } catch (error) {
            if (error.name !== 'AbortError') state.failures[id] = true;
        } finally { state.refreshing[id] = false; }
    }
    for (const stop of stops) {
        const mode = stop.modes.includes('rail') ? 'rail' : stop.modes.includes('tram') ? 'tram' : 'bus';
        const colour = {bus:'#1769aa',tram:'#8b3d97',rail:'#ff0000'}[mode];
        const letter = {bus:'B',tram:'L',rail:'R'}[mode];
        const icon = L.divIcon({ className:'transport-stop-marker', iconSize:[22,22], iconAnchor:[11,11],
            html:`<span style="display:flex;align-items:center;justify-content:center;width:22px;height:22px;border:2px solid white;border-radius:50%;--accessible-colour:${{bus:'#004D40',tram:'#D81B60',rail:'#1E88E5'}[mode]};background:${colour};color:white;font:bold 11px sans-serif;box-shadow:0 1px 4px #444">${letter}</span>` });
        const container = document.createElement('div');
        const marker = L.marker([stop.lat,stop.lon], { icon, alt:`${mode} stop: ${stop.name}` })
            .bindPopup(container,{maxWidth:480, className:'transport-board-popup'}).addTo(layer);
        let app, hoverTimer;
        const cancelHover = () => { clearTimeout(hoverTimer);hoverTimers.delete(hoverTimer); };
        marker.on('mouseover', () => {
            cancelHover();
            hoverTimer = setTimeout(() => { hoverTimers.delete(hoverTimer);if (!signal.aborted) marker.openPopup(); }, 1000);
            hoverTimers.add(hoverTimer);
        });
        marker.on('mouseout', cancelHover);
        marker.on('remove', cancelHover);
        marker.on('popupopen', () => {
            cancelHover();
            if (app) return;
            app = createApp(TransportStopPopup,{stop,state,refreshStop});app.mount(container);apps.add(app);
        });
        marker.on('popupclose', () => { if (app) { app.unmount();apps.delete(app);app=null; } });
    }
    control.addOverlay(layer, '<span class="position-relative">' +
        '<span aria-hidden="true" class="transport-layer-swatch position-absolute top-50 start-0 translate-middle ms-3 p-2 border border-dark rounded-circle"></span>' +
        '<span class="ms-1 ps-4">Transport stops</span></span>');
    // Fire independently of marker creation: map interaction never waits on NTA.
    fetch('/api/transport/live',{signal}).then(async response => {
        if (!response.ok) throw new Error('Realtime load failed');
        const result = await response.json();
        state.results = {...(result.stops || {}), ...state.results};
        state.initialFailed = !!result.refreshFailed;
    }).catch(error => { if (error.name !== 'AbortError') state.initialFailed = true; })
        .finally(() => { state.loading = false; });
    return () => { for (const timer of hoverTimers) clearTimeout(timer);hoverTimers.clear();for (const app of apps) app.unmount();apps.clear();control.removeLayer(layer);map.removeLayer(layer); };
}
