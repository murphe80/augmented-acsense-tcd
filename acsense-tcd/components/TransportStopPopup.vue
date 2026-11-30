<template>
    <section class="transport-popup" aria-label="Live departures">
        <div class="departure-board" role="table" :aria-label="`Next departures from ${stop.name}`">
            <div v-for="(departure, i) in rows" :key="i" class="departure-row" role="row">
                <template v-if="departure">
                    <strong role="cell">{{ departure.route }}</strong>
                    <span role="cell" class="destination">{{ departure.destination }}</span>
                    <span role="cell" class="wait">{{ waitTime(departure) }}</span>
                    <span role="cell" class="history">Avg delay: {{ averageDelay(departure) }}</span>
                </template>
                <span v-else class="empty-row">{{ i === 0 ? message : '—' }}</span>
            </div>
            <div class="board-footer"><span>{{ stop.name }}</span><time>{{ currentTime }}</time></div>
        </div>
        <div class="board-controls">
            <span role="status">{{ failed ? 'Live update failed. Please retry.' : loading ? 'Updating…' : 'Live departures · ' + (stop.code || stop.id) }}</span>
            <button type="button" :disabled="loading" @click="refreshStop(stop.id)">Refresh</button>
        </div>
    </section>
</template>

<script setup>
import { computed, ref, onMounted, onUnmounted } from 'vue';
const props = defineProps({ stop: {type:Object,required:true}, state:{type:Object,required:true}, refreshStop:{type:Function,required:true} });
const clock = ref(Date.now());
let ticker, refreshTimer;
onMounted(() => {
    ticker = setInterval(() => { clock.value = Date.now(); }, 1000);
    refreshTimer = setInterval(() => props.refreshStop(props.stop.id), 60000);
    if (!result.value || Date.now() - Date.parse(result.value.receivedAt) > 60000) props.refreshStop(props.stop.id);
});
onUnmounted(() => { clearInterval(ticker); clearInterval(refreshTimer); });
const result = computed(() => props.state.results[props.stop.id]);
const loading = computed(() => props.state.loading || !!props.state.refreshing[props.stop.id]);
const failed = computed(() => props.state.failures[props.stop.id] ?? props.state.initialFailed);
const departures = computed(() => (result.value?.departures || [])
    .filter(d => d.status === 'expected' && d.expectedTime != null && d.expectedTime >= clock.value/1000 - 30)
    .sort((a,b) => a.expectedTime-b.expectedTime).slice(0,3));
const rows = computed(() => Array.from({length:3}, (_,i) => departures.value[i]));
const message = computed(() => loading.value ? 'Loading departures…' : failed.value ? 'Live departures unavailable' : 'No live departures reported');
const currentTime = computed(() => new Intl.DateTimeFormat('en-IE', {timeZone:'Europe/Dublin',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}).format(clock.value));
function averageDelay(departure) {
    return departure.historicalDelaySeconds == null ? '—' : `${(departure.historicalDelaySeconds / 60).toFixed(1)} min`;
}
function waitTime(departure) {
    const minutes = Math.ceil((departure.expectedTime-clock.value/1000)/60);
    return minutes <= 0 ? 'Due' : `${minutes} min`;
}
</script>

<style scoped>
.transport-popup { width: min(440px, calc(100vw - 64px)); color: #ffad32; }
.departure-board { background: #08090b; border: 5px solid #202126; border-radius: 9px; padding: 13px 12px 9px; box-shadow: inset 0 0 12px #000; font-family: 'Courier New', monospace; font-size: 16px; font-weight: 700; line-height: 1.4; text-shadow: 0 0 5px #ff920055; }
.departure-row { display: grid; grid-template-columns: 4.5ch minmax(0, 1fr) 7ch; gap: 10px; min-height: 42px; align-items: center; padding: 5px 0; border-bottom: 1px solid #ffad3218; }
.destination { overflow-wrap: anywhere; }
.wait { text-align: right; white-space: nowrap; }
.history { grid-column: 2 / -1; text-align: right; font-size: 12px; color: #ffe0b0; }
.empty-row { grid-column: 1 / -1; font-size: 14px; }
.board-footer { display: flex; align-items: baseline; justify-content: space-between; gap: 12px; padding-top: 10px; font-size: 14px; }
.board-footer span { overflow-wrap: anywhere; }
.board-footer time { white-space: nowrap; }
.board-controls { display: flex; justify-content: space-between; align-items: center; gap: 10px; padding: 8px 2px 0; font: 12px/1.4 sans-serif; color: #ffe0b0; }
.board-controls button { background: #171719; border: 1px solid #ffad32; border-radius: 4px; color: #ffad32; padding: 5px 9px; }
.board-controls button:disabled { opacity: .5; }
@media (max-width: 420px) { .departure-board { font-size: 14px; padding: 8px; } .departure-row { gap: 6px; grid-template-columns: 4ch minmax(0, 1fr) 6ch; } }
</style>
<style>
.transport-board-popup .leaflet-popup-content-wrapper, .transport-board-popup .leaflet-popup-tip { background: #101114; }
.transport-board-popup .leaflet-popup-content { margin: 22px 12px 12px; width: auto !important; }
.transport-board-popup a.leaflet-popup-close-button { color: #ffad32; }
</style>
