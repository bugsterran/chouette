// «Overview» file-history fetch budget: warms 40e FHL.last_sid for the 49d «Changes» auto-pick order (the «N files» chip counts from the 49d index, not here).
// ⚠Reads 40e FHL/fhLoad/fhBusy; never writes them.
const OV_FH_TTL = 120;
// One GET per OV_FH_TTL s from this tab whatever the result (40e refetches on every call after a failure); none while 40e has one in flight.
function ovFhPoll(ms){
  if(typeof fhLoad !== 'function' || (typeof fhBusy !== 'undefined' && fhBusy)) return;
  if(OV.fhAt && ms - OV.fhAt < OV_FH_TTL * 1000) return;
  OV.fhAt = ms;
  Promise.resolve(fhLoad(false)).then(() => { if(typeof mainView === 'undefined' || mainView === 'ov') ovPaint(); }, e => softErr('ovFh', e));
}
