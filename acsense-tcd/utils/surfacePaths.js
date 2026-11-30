// Continuous colour scale; labels use the nearest green/yellow/red anchor.
export function surfaceLabel(z) {
    if(z===null)return 'unknown';
    return z < -0.5 ? 'smooth' : z >= 0.5 ? 'severe' : 'slight';
}

export function surfaceColour(z, accessible = false) {
    if(z===null)return '#697586';
    if(accessible)return {smooth:'#1E88E5',slight:'#FFC107',severe:'#D81B60'}[surfaceLabel(z)];
    const colours = [[26, 152, 80], [255, 255, 0], [215, 48, 39]];
    const t = Math.max(-1, Math.min(1, z)) + 1;
    const i = t <= 1 ? 0 : 1;
    return '#' + colours[i].map((a, k) => Math.round(a + (colours[i + 1][k] - a) * (t - i)).toString(16).padStart(2, '0')).join('');
}

// Split at the label boundaries, assuming the same linear interpolation as the map.
export function surfaceDistances(feature, distanceBetween) {
    const coordinates = feature.geometry.coordinates, scores = feature.properties.zScores;
    if (!Array.isArray(scores) || scores.length !== coordinates.length || !scores.every(z => z === null || Number.isFinite(z))) {
        throw new Error('Surface path scores must match its coordinates');
    }
    const metres = { smooth: 0, slight: 0, severe: 0, unknown: 0 };
    for (let i = 1; i < coordinates.length; i++) {
        const a = scores[i - 1], b = scores[i], cuts = [0, 1];
        if(a===null || b===null) {
            metres.unknown += distanceBetween(coordinates[i - 1], coordinates[i]);
            continue;
        }
        for (const boundary of [-0.5, 0.5]) {
            const t = (boundary - a) / (b - a);
            if (t > 0 && t < 1) cuts.push(t);
        }
        cuts.sort((x, y) => x - y);
        const length = distanceBetween(coordinates[i - 1], coordinates[i]);
        for (let j = 1; j < cuts.length; j++) {
            const label = surfaceLabel(a + (b - a) * (cuts[j - 1] + cuts[j]) / 2);
            metres[label] += length * (cuts[j] - cuts[j - 1]);
        }
    }
    return metres;
}

export function surfaceStrokes(feature, accessible = false) {
    const coordinates = feature.geometry.coordinates;
    const scores = feature.properties.zScores;
    if (!Array.isArray(scores) || scores.length !== coordinates.length || !scores.every(z => z === null || Number.isFinite(z))) {
        throw new Error('Surface path scores must match its coordinates');
    }
    const strokes = [];
    for (let i = 1; i < coordinates.length; i++) {
        const a = coordinates[i - 1], b = coordinates[i];
        if(a[0]===b[0] && a[1]===b[1])continue;
        const za = scores[i - 1], zb = scores[i];
        if(za===null || zb===null) {
            strokes.push({points:[[a[1],a[0]],[b[1],b[0]]],color:surfaceColour(null),score:null,label:'unknown'});
            continue;
        }
        // Small colour steps avoid hard boundaries along the continuous geometry.
        const count = Math.max(1, Math.ceil(Math.abs(Math.max(-1, Math.min(1, zb)) - Math.max(-1, Math.min(1, za))) / 0.04));
        const point = t => [a[1] + (b[1] - a[1]) * t, a[0] + (b[0] - a[0]) * t];
        for (let j = 0; j < count; j++) {
            const z = za + (zb - za) * (j + 0.5) / count;
            strokes.push({ points: [point(j / count), point((j + 1) / count)], color: surfaceColour(z, accessible), score:z, label: surfaceLabel(z) });
        }
    }
    return strokes;
}
