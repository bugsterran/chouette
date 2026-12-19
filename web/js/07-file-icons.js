// ── File/folder icons in the style of an IDE project tree: one table + one SVG builder shared by every file list ──
// Technology types use simple-icons brand marks (FI_BRAND, 07b-file-brands.js); everything else is a self-drawn 16px line glyph.
// ⚠No letter tiles, no <text>, no IDE icon-theme assets; an unknown type is the plain page outline (FI_PAGE).
// Colours: css/07-file-icons.css (.ftic-<key> / .ftdir-<role> set the hue; lightness/chroma per theme). Adding a type = FI_EXT entry (+ glyph/hue if new).
const FI_EXT = {
  js:'js', mjs:'js', cjs:'js', ts:'ts', mts:'ts', cts:'ts', jsx:'react', tsx:'react',
  py:'py', pyi:'py', pyw:'py', html:'html', htm:'html', xhtml:'html',
  xml:'xml', xsd:'xml', xsl:'xml', jsp:'xml', jspx:'xml', vue:'xml', svelte:'xml', plist:'xml',
  css:'css', scss:'css', sass:'css', less:'css', json:'json', jsonl:'json', jsonc:'json', json5:'json',
  md:'md', markdown:'md', mdx:'md', txt:'txt', log:'txt', rst:'txt', csv:'txt', tsv:'txt',
  yml:'yaml', yaml:'yaml', toml:'toml', ini:'config', cfg:'config', conf:'config', properties:'config', env:'config',
  sh:'sh', bash:'sh', zsh:'sh', fish:'sh', bat:'bat', cmd:'bat', ps1:'bat',
  sql:'sql', java:'java', kt:'kt', kts:'kt', go:'go', rs:'rs', gradle:'gradle',
  png:'image', jpg:'image', jpeg:'image', gif:'image', webp:'image', svg:'image', ico:'image', bmp:'image', avif:'image',
  jar:'jar', war:'jar', ear:'jar', lock:'lock', mk:'make', dockerfile:'docker',
};
// Whole-name matches win over the extension (lower-cased).
const FI_NAME = {
  dockerfile:'docker', '.dockerignore':'docker', 'docker-compose.yml':'docker', 'docker-compose.yaml':'docker', 'compose.yaml':'docker',
  makefile:'make', gnumakefile:'make', '.gitignore':'git', '.gitattributes':'git', '.gitmodules':'git', '.gitkeep':'git',
  'package-lock.json':'npm', 'npm-shrinkwrap.json':'npm', 'pnpm-lock.yaml':'lock', 'yarn.lock':'lock', '.env':'config',
  gradlew:'gradle', 'gradlew.bat':'gradle', 'gradle.properties':'gradle', 'gradle-wrapper.properties':'gradle',
  'agents.md':'agentdoc', 'claude.md':'agentdoc',
};
// Own-key lookup: a name like «x.constructor» must not pick up Object.prototype members (they would land in a class attribute).
function fiGet(t, k){ return Object.prototype.hasOwnProperty.call(t, k) ? t[k] : undefined; }
// name or path -> icon key; 'file' when nothing matches.
function fileIcoKey(name){
  const n = String(name || '').split('/').pop().toLowerCase();
  if(fiGet(FI_NAME, n)) return FI_NAME[n];
  if(/^readme(\.|$)/.test(n)) return 'readme';
  if(/^\.env\./.test(n)) return 'config';
  if(/\.gradle\.kts$/.test(n)) return 'gradle';   // before the generic .kts -> Kotlin
  const i = n.lastIndexOf('.');
  return (i > 0 && fiGet(FI_EXT, n.slice(i + 1))) || 'file';
}
// 16x16 line glyphs, IDE-tree style. currentColor = the type hue (one colour per glyph, no second tone, no ink-on-tile).
const FI_S = ' fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"';
const FI_PAGE = '<path d="M3.5 1.5h5.8l3.2 3.2v9.8h-9z M9.3 1.5v3.2h3.2"' + FI_S + ' stroke-width="1.2"/>';
const FI_SVG = {
  java: '<path d="M2.8 7h8.4v3.4a3.6 3.6 0 0 1-3.6 3.6H6.4a3.6 3.6 0 0 1-3.6-3.6z"' + FI_S + ' stroke-width="1.3"/>'
    + '<path d="M11.2 8.1h.9a1.8 1.8 0 0 1 0 3.6h-1.1M5.6 1.8c-.9.9.9 1.7 0 2.9M8.4 1.8c-.9.9.9 1.7 0 2.9"' + FI_S + ' stroke-width="1.2"/>',
  rs: '<circle cx="8" cy="8" r="5" fill="none" stroke="currentColor" stroke-width="2.6" stroke-dasharray="1.9 2.02"/>'
    + '<circle cx="8" cy="8" r="3.6" fill="none" stroke="currentColor" stroke-width="1.5"/><circle cx="8" cy="8" r="1" fill="currentColor"/>',
  xml: '<path d="M5.2 4.2 1.8 8l3.4 3.8M10.8 4.2 14.2 8l-3.4 3.8M9.1 3 6.9 13"' + FI_S + ' stroke-width="1.6"/>',
  txt:FI_PAGE + '<path d="M5.5 8h5M5.5 10.5h5M5.5 13h3"' + FI_S + ' stroke-width="1.1"/>',
  readme: '<path d="M8 4.2C6.5 3 4.3 2.7 1.8 3v9.3c2.5-.3 4.7 0 6.2 1.2 1.5-1.2 3.7-1.5 6.2-1.2V3C11.7 2.7 9.5 3 8 4.2zM8 4.2v9.3"'
    + FI_S + ' stroke-width="1.3"/>',
  config: '<path d="M2 4.5h12M2 8h12M2 11.5h12"' + FI_S + ' stroke-width="1.2"/><circle cx="5" cy="4.5" r="1.7" fill="currentColor"/>'
    + '<circle cx="10.5" cy="8" r="1.7" fill="currentColor"/><circle cx="7" cy="11.5" r="1.7" fill="currentColor"/>',
  bat: '<rect x="1.5" y="2.5" width="13" height="11" rx="2"' + FI_S + ' stroke-width="1.2"/>'
    + '<path d="M4.3 6.2 6.6 8.2 4.3 10.2M8.2 10.6h3.6"' + FI_S + ' stroke-width="1.5"/>',
  sql: '<ellipse cx="8" cy="4" rx="5.5" ry="2"' + FI_S + ' stroke-width="1.3"/>'
    + '<path d="M2.5 4v8c0 1.1 2.5 2 5.5 2s5.5-.9 5.5-2V4M2.5 8c0 1.1 2.5 2 5.5 2s5.5-.9 5.5-2"' + FI_S + ' stroke-width="1.3"/>',
  image: '<rect x="1.5" y="2.5" width="13" height="11" rx="2"' + FI_S + ' stroke-width="1.2"/><circle cx="5.4" cy="6.2" r="1.3" fill="currentColor"/>'
    + '<path d="M2.2 12.4 6.2 8.7l2.6 2.4 2-1.8 3.2 3"' + FI_S + ' stroke-width="1.3"/>',
  lock: '<path d="M5.2 7V5.2a2.8 2.8 0 0 1 5.6 0V7"' + FI_S + ' stroke-width="1.4"/>'
    + '<rect x="3" y="7" width="10" height="7.3" rx="1.6"' + FI_S + ' stroke-width="1.3"/><path d="M8 9.8v1.8"' + FI_S + ' stroke-width="1.8"/>',
  git: '<circle cx="4.5" cy="3.6" r="1.7"' + FI_S + ' stroke-width="1.3"/><circle cx="4.5" cy="12.4" r="1.7"' + FI_S + ' stroke-width="1.3"/>'
    + '<circle cx="11.5" cy="6" r="1.7"' + FI_S + ' stroke-width="1.3"/><path d="M4.5 5.3v5.4M11.5 7.7c0 2.2-2.1 2.8-5.4 3.7"' + FI_S + ' stroke-width="1.3"/>',
  jar: '<path d="M8 1.8 14 5v6.2L8 14.4 2 11.2V5zM2 5l6 3.2L14 5M8 8.2v6.2"' + FI_S + ' stroke-width="1.3"/>',
  make: '<path d="M2.8 13.2 10 6"' + FI_S + ' stroke-width="2"/><path d="M8.9 2.7l4.4 4.4-1.8 1.8-4.4-4.4z" fill="currentColor"/>',
  agentdoc: FI_PAGE + '<path d="M8 6.3l.75 1.75 1.75.75-1.75.75L8 11.3l-.75-1.75L5.5 8.8l1.75-.75z" fill="currentColor"/>',
  file: FI_PAGE,
};
// <i class="ftic ftic-KEY"> with the inline SVG; fixed box so names beside it truncate, not the icon.
// Brand marks fill their whole 24-unit box, the 16-unit glyphs leave a ~1.5 margin: draw brands at 6/7 of the box so both read the same size.
// ⚠FI_BRAND is declared in 07b (concatenated after this file) — read it here at call time only, never at top level.
//   On the page the const is in its TDZ until 07b runs and `typeof` throws there too (the guard below only helps test
//   harnesses that load 07 alone), so no top-level code in 07 or any earlier file may call fileIco.
function fileIco(name, px){
  const k = fileIcoKey(name), s = px || 14, open = '<i class="ftic ftic-' + k + '" aria-hidden=true>';
  const b = typeof FI_BRAND === 'undefined' ? undefined : fiGet(FI_BRAND, k);
  if(b){
    const bs = Math.round(s * 6 / 7);
    return open + '<svg viewBox="0 0 24 24" width=' + bs + ' height=' + bs + ' fill="currentColor"><path d="' + b[1] + '"/></svg></i>';
  }
  return open + '<svg viewBox="0 0 16 16" width=' + s + ' height=' + s + '>' + (fiGet(FI_SVG, k) || FI_PAGE) + '</svg></i>';
}
// ── Folders: one shape, closed = flat body, open = front flap at an angle; the role (folderRole) adds a tint + small badge ──
const FI_DS = ' stroke="currentColor" stroke-width="1.2" stroke-linejoin="round"';
const FI_DIR_SHUT = '<path d="M1.5 4.3c0-.7.5-1.3 1.2-1.3h3.4l1.6 1.7h5.6c.7 0 1.2.5 1.2 1.2v6.4c0 .7-.5 1.2-1.2 1.2H2.7c-.7 0-1.2-.5-1.2-1.2z" class="ft-t"' + FI_DS + '/>';
const FI_DIR_OPEN = '<path d="M1.5 13V4.3c0-.7.5-1.3 1.2-1.3h3.4l1.6 1.7h4.8c.7 0 1.2.5 1.2 1.2v1"' + FI_S + ' stroke-width="1.2"/>'
  + '<path d="M1.5 13 3.4 7.6c.1-.4.5-.6.9-.6h9.9c.4 0 .7.4.6.8l-1.9 5.2c-.1.3-.4.5-.8.5H2z" class="ft-t"' + FI_DS + '/>';
const FI_BL = ' fill="none" stroke-linecap="round" stroke-linejoin="round"';
const FI_BADGE = {
  source: '<circle cx="10.8" cy="10.1" r="1.9" class="ft-b"/>',
  test: '<path d="M8.6 10.2l1.5 1.5 2.8-3.1" class="ft-bs" stroke-width="1.6"' + FI_BL + '/>',
  resources: '<path d="M8.4 8.7h4.4M8.4 10.4h4.4M8.4 12.1h4.4" class="ft-bs" stroke-width="1.2"' + FI_BL + '/>',
  output: '<path d="M10.6 7.7v4.4M8.7 10.3l1.9 1.9 1.9-1.9" class="ft-bs" stroke-width="1.4"' + FI_BL + '/>',
  docs: '<path d="M8.8 7.6h2.6l1.4 1.4v3.6h-4z" class="ft-b"/>',
  config: '<circle cx="10.6" cy="10.1" r="2" class="ft-bs" stroke-width="1.5" stroke-dasharray="1.05 .52"' + FI_BL + '/>'
    + '<circle cx="10.6" cy="10.1" r=".7" class="ft-b"/>',
};
// Folder name (last segment) -> role; «a/b» chains (compressed tree rows) use the last segment, so «src/main» is source.
const FI_ROLE = {
  src:'source', main:'source', java:'source', kotlin:'source', lib:'source',
  test:'test', tests:'test', __tests__:'test', spec:'test',
  resources:'resources', assets:'resources', static:'resources',
  build:'output', target:'output', dist:'output', out:'output', doc:'docs', docs:'docs',
  '.github':'config', '.git':'config', '.claude':'config', '.idea':'config', '.vscode':'config', node_modules:'node_modules',
};
function folderRole(label){
  const p = String(label || '').replace(/\/+$/, '').split('/');
  return fiGet(FI_ROLE, p[p.length - 1].toLowerCase()) || 'plain';
}
// Same box as fileIco: <i class="ftic ftdir ftdir-ROLE[ ftdir-open]">.
function folderIco(label, open, px){
  const r = folderRole(label), s = px || 14;
  return '<i class="ftic ftdir ftdir-' + r + (open ? ' ftdir-open' : '') + '" aria-hidden=true><svg viewBox="0 0 16 16" width=' + s + ' height=' + s + '>'
    + (open ? FI_DIR_OPEN : FI_DIR_SHUT) + (fiGet(FI_BADGE, r) || '') + '</svg></i>';
}
