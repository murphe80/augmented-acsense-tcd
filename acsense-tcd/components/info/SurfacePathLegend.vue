<template>
    <section class="mb-4" aria-labelledby="surface-path-heading">
        <h4 id="surface-path-heading">Wheelchair Accessible Path</h4>
        <p>Connect two endpoints to find a Wheelchair-accessible path</p>
        <p class="small">Grey paths have unknown roughness and only measured sections receive roughness colours. Surface roughness is shown only for your selected route.</p>
        <div class="surface-gradient" :class="{'accessible-gradient': colourBlindMode}" role="img"
            :aria-label="colourBlindMode ? 'Blue: smooth; yellow: slightly rough; magenta: severely rough' : 'Continuous scale: green for smooth, yellow for slight, red for severe surface vibration'"></div>
        <div class="surface-scale">
            <span>Smooth</span>
            <span>Slight</span>
            <span>Severe</span>
        </div>
        <p class="small mt-2 mb-0">Use Draw wheelchair route, then drag a line. Routes avoid severe measured surfaces and favour smoother, shorter paths. This can mean a longer route.</p>
    </section>
</template>

<script setup>
defineProps({colourBlindMode: {type: Boolean, default: false}});
</script>

<style scoped>
.accessible-gradient { background: linear-gradient(to right, #1E88E5 0% 25%, #FFC107 25% 75%, #D81B60 75% 100%) !important; }
.surface-gradient {
    height: 1rem;
    border: 1px solid #666;
    border-radius: .25rem;
    background: linear-gradient(to right, #1a9850, #ffff00, #d73027);
}
.surface-scale { display: flex; justify-content: space-between; gap: .5rem; }
.surface-scale span:nth-child(2) { text-align: center; }
.surface-scale span:last-child { text-align: right; }
</style>
