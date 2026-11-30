// Read-only smoke check of the data and assets used by the public map.
import { readFileSync } from 'node:fs';
const env = Object.fromEntries(readFileSync(new URL('../acsense-tcd/.env', import.meta.url), 'utf8').split('\n').filter(line => /^[A-Z_]+=/.test(line)).map(line => { const i = line.indexOf('='); return [line.slice(0, i), line.slice(i + 1).trim()]; }));
const base = env.NUXT_SUPABASE_URL;
const headers = { apikey: env.NUXT_SUPABASE_KEY, Authorization: `Bearer ${env.NUXT_SUPABASE_KEY}` };
const assets = new Set();
for (const table of ['buildings', 'spaces', 'overlays', 'space_styles', 'flyovers', 'site_settings']) {
  const filter = ['buildings', 'spaces'].includes(table) ? '&published=eq.true' : table === 'site_settings' ? '&key=eq.welcome' : '';
  const response = await fetch(`${base}/rest/v1/${table}?select=*${filter}`, { headers });
  if (!response.ok) throw new Error(`${table}: HTTP ${response.status}`);
  const rows = await response.json();
  if (!rows.length) throw new Error(`${table}: no rows returned`);
  console.log(`${table}: ${rows.length} rows`);
  if (['overlays', 'space_styles'].includes(table)) for (const row of rows) for (const value of Object.values(row)) if (typeof value === 'string' && value.startsWith('https://')) assets.add(value);
}
for (const url of assets) {
  const response = await fetch(url, { method: 'HEAD' });
  if (!response.ok) throw new Error(`Asset HTTP ${response.status}: ${url}`);
}
console.log(`Overlay/style assets: ${assets.size} reachable`);
const tiles = await fetch('https://acsense-assets.fra1.cdn.digitaloceanspaces.com/basemap.pmtiles', { headers: { Range: 'bytes=0-126' } });
if (tiles.status !== 206) throw new Error(`Basemap must support range requests: HTTP ${tiles.status}`);
const magic = new TextDecoder().decode((await tiles.arrayBuffer()).slice(0, 7));
if (magic !== 'PMTiles') throw new Error('Invalid PMTiles header');
console.log('Basemap: valid PMTiles header; range requests supported');
const local = await fetch('http://127.0.0.1:3000/');
if (!local.ok || !(await local.text()).includes('Welcome')) throw new Error('Local page did not render');
console.log('Local page: HTTP 200, welcome content rendered');
