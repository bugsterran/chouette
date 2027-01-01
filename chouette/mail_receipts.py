"""Status strip warning when hooked mails in a row have no receipt (mailbox ids and a count only, never mail text)."""
import threading
import time
from chouette.bus import _load, _save_json, ack_parsed
from chouette.warn import warn_once, warn_resolved

MIN_RUN = 4                  # distinct mails. ⚠Keep above hooks/mailbox_stop.py RELAY_MAX: one hand-over must not be enough
AGE_NS = 3600 * 10 ** 9      # younger = pending: neither counted nor ending the run
KEEP_NS = 72 * 3600 * 10 ** 9   # an old run leaves the strip by itself (covers a weekend)
IDS_MAX = 4
MUTE_FILE = "receipt-mute.json"
_lock = threading.Lock()     # ⚠taken before warn._warn_lock, never inside it
_st = {"map": None, "pairs": [], "key": None, "t": 0, "mute": None, "ids": [], "unk": []}   # mute None = file not read yet


def _pairs(parsed):
    """[(hand-over t, got, mail id, mailbox id)], oldest first; with equal times the received one is the newer."""
    out, last = [], {}              # last: mailbox id -> newest `ack` of any mail (its server writes receipts)
    for e in parsed.values():
        for a in e.get("ack") or []:
            if type(a["at"]) is int and a["at"] > last.get(a["who"], 0):
                last[a["who"]] = a["at"]
    for mid, e in parsed.items():
        for who, (t, got) in (e.get("hk") or {}).items():
            if t > 0 and mid and who and isinstance(who, str):
                out.append((t, got or last.get(who, 0) >= t, mid, who))   # ⚠per recipient, and never `delivered`
    out.sort(key=lambda p: p[:2])   # ⚠ids stay out of the key: mixed types do not compare
    return out


def _muted():
    """Hand-over time of the last dismissed warning (0 = none), read from disk once."""
    if _st["mute"] is None:
        d = _load(MUTE_FILE, None)
        t = d.get("t") if isinstance(d, dict) else None
        _st["mute"] = t if type(t) is int else 0
    return _st["mute"]


def check(now=None, live=None):
    """Warn, or clear the warning, from the current acks.jsonl. `now` in ns. Runs in every /api/state build.
    `live(id)` -> True | False (its session has ended: not named) | None (unknown: named and kept for unknown_ids)."""
    now = time.time_ns() if now is None else now
    parsed, err = ack_parsed()
    if err is not None:
        return                      # unknown: keep what the strip says (bus.ack_map reports the read error)
    with _lock:
        if parsed is not _st["map"]:
            _st["map"], _st["pairs"] = parsed, _pairs(parsed)
        newest, mails, ids = 0, set(), []
        for t, got, mid, who in reversed(_st["pairs"]):
            if got:
                break
            if now - t < AGE_NS:
                continue
            newest = newest or t
            mails.add(mid)
            if who not in ids:
                ids.append(who)
        on = len(mails) >= MIN_RUN and now - newest <= KEEP_NS and newest > _muted()
        unk = []
        if on and live is not None:      # asked only with a warning on
            known = [(i, live(i)) for i in ids]
            ids, unk = [i for i, v in known if v is not False], [i for i, v in known if v is None]
            on = bool(ids)
        key = "receipts:%d" % newest if on else None
        if _st["key"] and _st["key"] != key:
            warn_resolved(_st["key"])
        _st["key"], _st["t"], _st["ids"], _st["unk"] = key, newest, ids, unk
        if on:
            warn_once(key, "{n} mails in a row were handed to sessions without a recorded receipt: {ids}"
                      + (" +{more} more" if len(ids) > IDS_MAX else ""),
                      vars={"n": len(mails), "ids": ", ".join(ids[:IDS_MAX]), "more": len(ids) - IDS_MAX})


def all_ids(key):
    """Every mailbox id of warning `key` when its text names only the first IDS_MAX, else None (strip tooltip)."""
    with _lock:
        ids = _st["ids"]
        return ", ".join(ids) if key and key == _st["key"] and len(ids) > IDS_MAX else None


def unknown_ids(key):
    """Ids named by warning `key` whose session may have ended (liveness unknown), else None (strip tooltip)."""
    with _lock:
        return ", ".join(_st["unk"]) or None if key and key == _st["key"] else None


def dismissed(key):
    """The person cleared warning `key`: keep it away, also after a restart, until a later mail goes without a receipt."""
    with _lock:
        if not key or key != _st["key"]:
            return
        _st["mute"] = _st["t"]
        try:
            _save_json(MUTE_FILE, {"t": _st["t"]})
        except OSError as e:        # still held in memory until a restart
            warn_once("receipt-mute-save", "Could not save the dismissed mail receipt warning ({err})", soft=True,
                      vars={"err": type(e).__name__})
