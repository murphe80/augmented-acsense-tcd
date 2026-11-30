// Copy only the anonymous, browser-visible configuration from the hosted map.
import { existsSync, readFileSync, writeFileSync } from 'node:fs';
const response = await fetch('https://tcdsensemap.ie/');
if (!response.ok) throw new Error(`Hosted map: HTTP ${response.status}`);
const html = await response.text();
const url = html.match(/supabaseUrl:"([^"]+)"/)?.[1];
const key = html.match(/supabaseKey:"([^"]+)"/)?.[1];
if (!url || !key) throw new Error('Public Supabase configuration was not found. No files changed.');
const claims = JSON.parse(Buffer.from(key.split('.')[1], 'base64url').toString());
if (claims.role !== 'anon') throw new Error('Expected an anonymous public key. No files changed.');
const path = new URL('../acsense-tcd/.env', import.meta.url);
let contents = existsSync(path) ? readFileSync(path, 'utf8') : '';
const values = { NUXT_BASE_URL: 'http://localhost:3000', NUXT_SUPABASE_URL: url, NUXT_SUPABASE_KEY: key };
for (const [name, value] of Object.entries(values)) {
  const pattern = new RegExp(`^${name}=.*$`, 'm');
  contents = pattern.test(contents) ? contents.replace(pattern, `${name}=${value}`) : `${contents.trimEnd()}\n${name}=${value}\n`;
}
writeFileSync(path, contents.trimStart().trimEnd() + '\n');
console.log('Configured acsense-tcd/.env with public anonymous map access. Restart the development server if running.');
