import L from 'leaflet';

// Geographic bounds define both axes. SVG's default "meet" scaling would
// letterbox the drawing as Leaflet rounds the viewport at fractional zooms.
export function campusSvgOverlay(source, bounds) {
    const doc = new DOMParser().parseFromString(source, 'image/svg+xml');
    const svg = doc.documentElement;
    if (svg.localName !== 'svg' || doc.querySelector('parsererror')) throw new Error('Invalid campus SVG');
    if (!svg.hasAttribute('viewBox')) {
        const width = parseFloat(svg.getAttribute('width')), height = parseFloat(svg.getAttribute('height'));
        if (!(width > 0 && height > 0)) throw new Error('Campus SVG needs a viewBox');
        svg.setAttribute('viewBox', `0 0 ${width} ${height}`);
    }
    svg.setAttribute('preserveAspectRatio', 'none');
    // Keep the fetched illustration inert when placing it in the page.
    svg.querySelectorAll('script, foreignObject, iframe, object, embed').forEach(el => el.remove());
    for (const el of [svg, ...svg.querySelectorAll('*')]) {
        for (const attr of [...el.attributes]) {
            if (/^on/i.test(attr.name) || (attr.localName === 'href' && !attr.value.startsWith('#'))) el.removeAttributeNode(attr);
        }
    }
    // An image document isolates each SVG's styles from other overlays and labels.
    const url = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(new XMLSerializer().serializeToString(svg));
    return L.imageOverlay(url, bounds, {className: 'campus-svg-overlay', interactive: false});
}
