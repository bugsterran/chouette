// Rasterise web/icon.svg (the Chouette owl) to web/icon-192.png and web/icon-512.png for the app manifest.
// Node built-ins + headless Chrome (same CHROME as readme_cdp.mjs). Run after editing icon.svg:
//     node scripts/make_icons.mjs
// Why Chrome and not a stdlib rasteriser: the owl is curves, strokes and a gradient; a hand-written renderer would drift
// from the svg the browser shows in the tab. ⚠Keep the shapes in step with the favicon data URI and #dot in web/index.html.
import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const CHROME = process.env.CHROME || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'chouette-icons-'));
try {
  fs.copyFileSync(path.join(ROOT, 'web', 'icon.svg'), path.join(tmp, 'icon.svg'));
  for (const n of [192, 512]) {
    const html = path.join(tmp, `i${n}.html`), out = path.join(ROOT, 'web', `icon-${n}.png`);
    fs.writeFileSync(html, `<!doctype html><style>html,body{margin:0;background:transparent}img{display:block}</style><img src=icon.svg width=${n} height=${n}>`);
    execFileSync(CHROME, ['--headless=new', '--disable-gpu', '--hide-scrollbars', '--force-device-scale-factor=1',
      '--default-background-color=00000000', `--window-size=${n},${n}`, `--screenshot=${out}`, `--user-data-dir=${path.join(tmp, 'p')}`,
      'file://' + html], { stdio: 'ignore' });
    console.log(out, fs.statSync(out).size);
  }
} finally {
  fs.rmSync(tmp, { recursive: true, force: true });
}
