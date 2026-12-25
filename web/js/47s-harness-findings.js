// Harness report «Findings» (called by 47b hnReport after the guard strip): four state counts + every item of PLS.proj from 49f FD.
// ⚠Unknown or failed fetch draws nothing (never zero counts); an empty reply is one hidnote line. Rows and actions are 49f fdRow.
function hnFdHtml(proj){
  if(!proj || typeof fdPoll !== 'function') return '';
  // ⚠Switch hproj before the check: fdWanted(old) is always true while old is still FD.hproj.
  if(FD.hproj !== proj){ const old = FD.hproj; FD.hproj = proj; if(old && !fdWanted(old)){ delete FD.cache[old]; delete FD.at[old]; } }
  fdPoll(proj, Date.now());
  const c = FD.cache[proj];
  if(!c) return '';
  if(!c.items.length) return '<div class="hidnote hnfde">' + esc(T('No gate, judge or test run findings in the last 30 days')) + '</div>';
  const n = {}, rank = {};
  FD_ORDER.forEach((s, i) => { n[s] = 0; rank[s] = i; });
  c.items.forEach(x => { n[x.state]++; });
  const its = c.items.map((x, i) => [x, i]).sort((a, b) => rank[a[0].state] - rank[b[0].state] || a[1] - b[1]).map(a => a[0]);   // stable: server order within a state
  const now = Date.now() / 1000;
  return '<div class=hnfd><div class=brh2><b>' + esc(T('Findings')) + '</b> <i>' + esc(T('gate catches, judge n items and failed test runs, last 30 days')) + '</i></div>'
    + '<div class=hnfdc>' + FD_ORDER.map(s => '<span class=hnfdn>' + fdStat(s) + ' <b>' + n[s] + '</b></span>').join('') + '</div>'
    + '<ul class="stat-rows fdl">' + its.map(x => fdRow(proj, x, true, now)).join('') + '</ul>' + fdCutHtml(c) + fdNoteHtml(proj) + '</div>';
}
