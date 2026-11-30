// Palette supplied in David Nichols' simulator; retain labels/symbols as well.
// https://davidmathlogic.com/colorblind/#%23D81B60-%231E88E5-%23FFC107-%23004D40
export const accessibleColours = ['#D81B60', '#1E88E5', '#FFC107', '#004D40'];
export const categoryColour = index => accessibleColours[index % accessibleColours.length];

// Neutral campus fills leave blue/yellow available for route roughness.
// Replace only paint declarations, never SVG IDs, geometry or fragment links.
export function accessibleCampusSvg(source) {
    const paints = {'#396':'#004D40','#339966':'#004D40','#fff0ad':'#F5F5F5',
        '#0087a2':'#A6A6A6','#5f5a95':'#A6A6A6','#c2f4fe':'#D9D9D9',
        '#e53397':'#D81B60','#845d43':'#004D40','#e8b392':'#F5F5F5',
        '#baa5eb':'#D9D9D9','#7ac943':'#004D40','#23d2d0':'#A6A6A6',
        '#3fa9f5':'#A6A6A6','#daffd1':'#F5F5F5'};
    return source.replace(/((?:fill|stroke)\s*(?:[:=]\s*["']?))(#(?:[\da-f]{6}|[\da-f]{3}))\b/gi,
        (match, prefix, colour) => prefix + (paints[colour.toLowerCase()] || colour));
}

export function accessibleSpaceIcon(L, original, index) {
    const wrapper = document.createElement('span');
    wrapper.className = 'accessible-space-symbol';
    wrapper.style.setProperty('--category-colour', categoryColour(index));
    const img = document.createElement('img'); img.src = original.options.iconUrl; img.alt = '';
    const badge = document.createElement('b'); badge.textContent = String(index + 1);
    wrapper.append(img, badge);
    return L.divIcon({...original.options, className:original.options.className + ' accessible-space-marker',
        html:wrapper.outerHTML});
}
