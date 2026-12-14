// Rail mark (#dot) = today's moon, photo-like: near-side maria, fixed-seed surface texture, limb darkening, soft terminator, Tycho; no outline ring.
// ⚠Mean synodic month from one reference new moon: off by up to about 0.75 day near a real syzygy (no perturbation terms).
// ⚠Northern-hemisphere view: waxing = lit on the right.
const MOON_P = 29.530588853, MOON_EPOCH = Date.UTC(2000, 0, 6, 18, 14);
const MOON_NAMES = ['New moon', 'Waxing crescent', 'First quarter', 'Waxing gibbous', 'Full moon', 'Waning gibbous', 'Last quarter', 'Waning crescent'];
function moonPhase(ms){
  const age = (((ms - MOON_EPOCH) / 864e5) % MOON_P + MOON_P) % MOON_P;   // ⚠JS % keeps the sign: dates before the epoch need the +P wrap
  const idx = Math.round(age / MOON_P * 8) % 8;
  return {age, k: (1 - Math.cos(2 * Math.PI * age / MOON_P)) / 2, idx, name: MOON_NAMES[idx], waxing: age < MOON_P / 2};
}
// Lit-part path: limb arc on the lit side, then the terminator (half-ellipse rx = r|cos θ|) back up; the mask blur softens it.
function moonPath(age, cx, cy, r){
  const c = Math.cos(2 * Math.PI * age / MOON_P), k = (1 - c) / 2, wax = age < MOON_P / 2, f2 = n => +n.toFixed(2);
  if(k < .01) return '';
  if(k > .99) return `M${cx},${cy - r}A${r} ${r} 0 1 1 ${cx},${cy + r}A${r} ${r} 0 1 1 ${cx},${cy - r}Z`;
  const rx = c > 0 ? Math.min(r * c, r - 2.2) : -r * c;   // crescent clamp is cosmetic: a 1-day moon still shows a ~2px sliver at rail size
  const bulgeR = (c > 0) === wax;
  return `M${cx},${cy - r}A${r} ${r} 0 0 ${wax ? 1 : 0} ${cx},${cy + r}A${f2(rx)} ${r} 0 0 ${bulgeR ? 0 : 1} ${cx},${cy - r}Z`;
}
// Near-side maria (northern-hemisphere view), disc-normalised, y up: [x, y, rx, ry, rotation deg, darkness].
// ⚠Built here, not in index.html, so the table stays commented and testable; the disc clip trims blobs that overhang the limb.
const MARIA = [
  [-0.58, 0.08, 0.30, 0.48, 15, .9],   // Oceanus Procellarum
  [-0.20, 0.46, 0.34, 0.25, -10, 1],   // Mare Imbrium
  [ 0.26, 0.38, 0.20, 0.19, 0, 1],     // Mare Serenitatis
  [ 0.40, 0.08, 0.27, 0.20, 20, 1],    // Mare Tranquillitatis
  [ 0.73, 0.30, 0.11, 0.09, 0, 1],     // Mare Crisium
  [ 0.62, -0.12, 0.13, 0.18, -20, .85], // Mare Fecunditatis
  [ 0.38, -0.28, 0.09, 0.09, 0, .8],   // Mare Nectaris
  [-0.18, -0.32, 0.20, 0.15, 10, .8],  // Mare Nubium
  [-0.52, -0.36, 0.11, 0.10, 0, .85],  // Mare Humorum
  [ 0.02, 0.76, 0.42, 0.06, 0, .7],    // Mare Frigoris
  [ 0.08, 0.16, 0.16, 0.12, 0, .7],    // Mare Vaporum / Sinus Medii
];
const MOON_ES = .2;   // lit fraction below which the night side shows earthshine (new and thin-crescent days)
// One mare outline in 32-unit coords (disc r12 at 16,16): an ellipse with a fixed wobble, smoothed through quadratic midpoints.
// ⚠Deterministic (seed is the row index): random shapes would reshuffle the maria on every load.
function moonBlob(x, y, rx, ry, rot, seed){
  const n = 10, pts = [], a0 = rot * Math.PI / 180;
  for(let i = 0; i < n; i++){
    const t = 2 * Math.PI * i / n, w = 1 + .16 * Math.sin(3 * t + seed) + .09 * Math.cos(5 * t + seed * 1.7);
    const ex = rx * w * Math.cos(t), ey = ry * w * Math.sin(t);
    pts.push([x + ex * Math.cos(a0) - ey * Math.sin(a0), y + ex * Math.sin(a0) + ey * Math.cos(a0)]);
  }
  const P = p => (16 + 12 * p[0]).toFixed(2) + ',' + (16 - 12 * p[1]).toFixed(2);
  const mid = (a, b) => [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
  let d = 'M' + P(mid(pts[n - 1], pts[0]));
  for(let i = 0; i < n; i++) d += 'Q' + P(pts[i]) + ' ' + P(mid(pts[i], pts[(i + 1) % n]));
  return d + 'Z';
}
// Fills the lit maria (.bmmar, half strength) and the earthshine maria (.bmesm, faint) once; the minute repaint only moves the mask.
function moonMariaInit(){
  const el = document.getElementById('dot');
  if(!el) return;
  const fill = (g, op) => {
    if(!g || g.childElementCount) return;   // once: a second call must not stack another layer of maria
    MARIA.forEach((m, i) => {
      const p = document.createElementNS('http://www.w3.org/2000/svg', 'path');
      p.setAttribute('d', moonBlob(m[0], m[1], m[2], m[3], m[4], i * 2.3));
      p.setAttribute('fill-opacity', (m[5] * op).toFixed(2));
      g.appendChild(p);
    });
  };
  fill(el.querySelector('.bmmar'), .5);
  fill(el.querySelector('.bmesm'), .3);
}
function moonTip(ph){
  return T(ph.name) + ' · ' + T('day {n} · {p}% lit').replace('{n}', Math.floor(ph.age) + 1).replace('{p}', Math.round(ph.k * 100));
}
function moonTitle(ph){ return T("Today's moon") + ': ' + moonTip(ph); }
// Default mark = one full lunation per hour (local clock: :00 new, :15 first quarter, :30 full); one minute is about half a day of moon.
function moonHourAge(ms){ const t = new Date(ms); return (t.getMinutes() * 60 + t.getSeconds()) / 3600 * MOON_P; }
function moonReal(){ try{ return UIS.getItem('mbMoonReal') === '1'; }catch(e){ return false; } }   // Preferences › «Moon mark»
function moonPaint(){
  const el = document.getElementById('dot');
  if(!el) return;
  // ⚠The drawn phase may be the hourly cycle; the tooltip always describes the real moon.
  const now = Date.now(), real = moonPhase(now), age = moonReal() ? real.age : moonHourAge(now);
  const k = (1 - Math.cos(2 * Math.PI * age / MOON_P)) / 2;
  el.setAttribute('viewBox', '2 2 28 28');   // crop the empty margin: the disc fills the 28px rail slot
  // ⚠path.bmlit is the white mask shape: only its d changes here, never its fill (a non-white fill makes the lit part translucent)
  const lit = el.querySelector('path.bmlit');
  if(lit) lit.setAttribute('d', moonPath(age, 16, 16, 12));
  el.classList.toggle('es', k < MOON_ES);   // honest: no lit sliver is added; k < .01 draws no lit part at all
  const t = el.querySelector('title');
  if(t) t.textContent = moonTitle(real);
}
moonMariaInit();
moonPaint();
setTimeout(() => { moonPaint(); setInterval(moonPaint, 60e3); }, 60e3 - Date.now() % 60e3);   // minute-aligned
document.addEventListener('visibilitychange', () => { if(!document.hidden) moonPaint(); });
// Repaint on hover too: the tooltip then follows a language switch without the settings code knowing about the mark.
if(document.getElementById('dot')) document.getElementById('dot').addEventListener('mouseenter', moonPaint);
