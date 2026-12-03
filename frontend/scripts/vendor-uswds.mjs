// Copy USWDS's precompiled dist (css, js, fonts, img) into Django's static tree.
// USWDS is served as a plain stylesheet; only our own React islands go through Vite.
// Run with: npm run vendor:uswds
import { cp, rm, mkdir } from 'node:fs/promises';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const src = resolve(here, '../node_modules/@uswds/uswds/dist');
const dest = resolve(here, '../../core/static/uswds');

await rm(dest, { recursive: true, force: true });
await mkdir(dest, { recursive: true });
for (const sub of ['css', 'js', 'fonts', 'img']) {
  await cp(resolve(src, sub), resolve(dest, sub), { recursive: true });
}
console.log('Vendored USWDS dist into core/static/uswds');
