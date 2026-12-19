"""Template preview for the Structure «Source» popup: `GET /api/structure/preview?path=&file=` and
`POST /api/structure/preview {path, file, mock}` (viewer Origin).

The file's plug-in (`structure_plug` `preview` key) renders the template with mock data; `tpl_html.page` wraps it
for a sandboxed srcdoc frame. Reads go through the same guards as `structure_tree.structure_file` (listing,
realpath under the root, ~/.claude, *.jsonl, secret names, binary, size). The only write is the mock JSON a person
typed, under DATA_DIR/tplmock. Owns `STORE_DIR`, `MOCK_MAX`, `MOCK_DEPTH`, `READS_MAX`.
"""
import hashlib
import json
import os
import posixpath
import re
import stat
import tempfile
import time
from chouette.config import DATA_DIR
from chouette import structure_tree as ST
from chouette import structure_plug as SP
from chouette import tpl_html

STORE_DIR = os.path.join(DATA_DIR, "tplmock")
MOCK_MAX = 64 * 1024           # serialised mock bytes (POST body cap adds 4096 for path/file)
MOCK_DEPTH = 20
READS_MAX = 64                 # distinct include reads per render
NOTES_MAX = 200
_KEEP = object()               # preview(): keep the stored mock
_SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")


def _root_keep(path):
    """(root, listing rel set, None) or ("", None, error dict) — allow list + ~/.claude refusal of structure_tree."""
    root, err = ST._root_or_err(path)
    if err:
        return "", None, err
    (_e, keep, _g, _t), _w = ST._tree_get(root)
    return root, keep, None


def _spec_for(rel):
    """Preview spec {render, mock, label} of the file's plug-in, or None (looked up at call time)."""
    return SP.plug_preview(rel)


def _read(root, keep, rel):
    """(text, truncated, None) or (None, False, reason) under structure_file's guards."""
    rel = ST._rel_ok(rel)
    if not rel or rel not in keep:
        return None, False, "not found"
    fp = os.path.realpath(os.path.join(root, rel))
    if not ST._under(fp, root) or fp == root or ST._claude_hit(fp) or fp.lower().endswith(".jsonl"):
        return None, False, "outside repo"
    if ST._is_secret(rel.rsplit("/", 1)[-1]) or ST._is_secret(os.path.basename(fp)):
        return None, False, "locked"
    try:
        if not os.path.isfile(fp):
            return None, False, "not found"
        with open(fp, "rb") as f:
            data = f.read(ST.FILE_MAX_BYTES + 1)
    except OSError:
        return None, False, "unreadable"
    if b"\x00" in data[:ST.BIN_PROBE]:
        return None, False, "binary"
    if b"PRIVATE KEY-----" in data:
        return None, False, "locked"
    trunc = len(data) > ST.FILE_MAX_BYTES
    if trunc:
        data = data[:ST.FILE_MAX_BYTES]
        cut = data.rfind(b"\n")
        data = data[:cut] if cut > 0 else data    # ⚠cut on a line end so a decoder never sees half a char
    return ST._decode(data)[0], trunc, None


class _Ctx:
    """Context handed to a plug-in: `rel` (the file) and `read(target, from_rel)` for includes."""

    def __init__(self, root, keep, rel):
        self.root, self.keep, self.rel = root, keep, rel
        self._cache, self._webroots = {}, None

    def _webroot(self, from_rel):
        """Nearest ancestor of from_rel holding a listed WEB-INF/ (JSP context root), else the repo root ("")."""
        if self._webroots is None:
            w = set()
            for p in self.keep:
                k = ("/" + p).find("/WEB-INF/")
                if k >= 0:
                    w.add(p[:max(k - 1, 0)] if k else "")
            self._webroots = w
        d = posixpath.dirname(from_rel)
        while True:
            if d in self._webroots:
                return d
            if not d:
                return ""
            d = posixpath.dirname(d)

    def read(self, target, from_rel=None):
        """(rel, text) or (None, reason). "/x" = from the web root; otherwise relative to from_rel's folder."""
        from_rel = from_rel or self.rel
        t = target if isinstance(target, str) else ""
        t = t.split("?", 1)[0].split("#", 1)[0].strip()
        if not t or "\x00" in t or "\\" in t or t.startswith("//") or _SCHEME.match(t):
            return None, "outside repo"
        if t.startswith("/"):
            base = self._webroot(from_rel)
            t = t.lstrip("/")
        else:
            base = posixpath.dirname(from_rel)
        rel = posixpath.normpath(posixpath.join(base, t)) if base else posixpath.normpath(t)
        if rel == ".." or rel.startswith("../") or rel.startswith("/"):
            return None, "outside repo"       # ⚠".." may move inside the repo, never above its root
        if rel in self._cache:
            return self._cache[rel]
        if len(self._cache) >= READS_MAX:
            return None, "too many includes"
        text, _tr, why = _read(self.root, self.keep, rel)
        out = (None, why) if text is None else (rel, text)
        self._cache[rel] = out
        return out


def _key(root, rel):
    # nosemgrep: python.lang.security.insecure-hash-algorithms.insecure-hash-algorithm-sha1 -- store file name, not security
    return hashlib.sha1((root + "\0" + rel).encode("utf-8", "surrogatepass"), usedforsecurity=False).hexdigest()[:24]


def _store_dir(make):
    """STORE_DIR when it is a real directory (created 0o700 if `make`), else "" — a symlinked store is refused."""
    try:
        st = os.lstat(STORE_DIR)
    except FileNotFoundError:
        if not make:
            return ""
        os.makedirs(STORE_DIR, mode=0o700, exist_ok=True)
        st = os.lstat(STORE_DIR)
    except OSError:
        return ""
    return STORE_DIR if stat.S_ISDIR(st.st_mode) else ""


def _store_path(root, rel, make=False):
    d = _store_dir(make)
    return os.path.join(d, _key(root, rel) + ".json") if d else ""


def store_load(root, rel):
    """Saved mock dict for (root, rel), or None (missing, symlinked, unreadable or another file's record)."""
    fp = _store_path(root, rel)
    if not fp:
        return None
    try:
        fd = os.open(fp, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    except OSError:
        return None
    try:
        with os.fdopen(fd, "rb") as f:
            j = json.loads(f.read(MOCK_MAX * 2).decode("utf-8"))
    except (OSError, ValueError):
        return None
    if not (isinstance(j, dict) and j.get("v") == 1 and j.get("repo") == root and j.get("file") == rel):
        return None
    return j.get("mock") if isinstance(j.get("mock"), dict) else None


def store_save(root, rel, mock):
    """Write (mock dict) or delete (None) the record; False when the store or the record is a symlink."""
    fp = _store_path(root, rel, make=mock is not None)
    if not fp:
        return mock is None
    if os.path.islink(fp):
        return False
    if mock is None:
        try:
            os.remove(fp)
        except FileNotFoundError:
            return True
        return True
    data = json.dumps({"v": 1, "repo": root, "file": rel, "mock": mock, "t": int(time.time())}, ensure_ascii=False)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(fp), prefix=".tm-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(data)
        os.replace(tmp, fp)
    except OSError:
        try:
            os.remove(tmp)
        except OSError:
            return False
        return False
    return True


def _fill(saved, auto):
    """Saved mock with keys the template now needs added from the generated one (saved values win)."""
    if not (isinstance(saved, dict) and isinstance(auto, dict)):
        return saved
    out = dict(saved)
    for k, v in auto.items():
        if k not in out:
            out[k] = v
        elif isinstance(out[k], dict) and isinstance(v, dict):
            out[k] = _fill(out[k], v)
    return out


def _depth_ok(v, d=0):
    if d > MOCK_DEPTH:
        return False
    if isinstance(v, dict):
        return all(_depth_ok(x, d + 1) for x in v.values())
    if isinstance(v, list):
        return all(_depth_ok(x, d + 1) for x in v)
    return True


def _notes(r):
    out = []
    for n in (r.get("notes") or [])[:NOTES_MAX]:
        if isinstance(n, dict):
            ln = n.get("line")
            out.append({"k": str(n.get("k") or ""), "label": str(n.get("label") or ""),
                        "line": ln if isinstance(ln, int) else 0})
    return out


def preview(path, file, mock=_KEEP):
    """(code, body) of the preview; `mock` dict = save then render, None = delete the saved one, _KEEP = GET."""
    root, keep, err = _root_keep(path)
    if err:
        return 200, err
    rel = ST._rel_ok(file)
    if not rel:
        return 200, {"ok": False, "msg": "This path cannot be read."}
    spec = _spec_for(rel)
    if not spec:
        return 200, {"ok": False, "msg": "This file has no preview."}
    src, trunc, why = _read(root, keep, rel)
    if src is None:
        return 200, {"ok": False, "locked": why == "locked", "msg": "This file cannot be previewed."}
    if mock is not _KEEP and not store_save(root, rel, mock):
        return 200, {"ok": False, "msg": "Could not save the mock data."}
    ctx = _Ctx(root, keep, rel)
    auto = spec["mock"](src, ctx)
    auto = auto if isinstance(auto, dict) else {}
    saved = store_load(root, rel)
    data = _fill(saved, auto) if saved is not None else auto
    r = spec["render"](src, data, ctx)
    r = r if isinstance(r, dict) else {}
    notes = _notes(r)
    if trunc:
        notes.insert(0, {"k": "cut", "label": "First 512 KB only", "line": 0})
    inc = [x for x in (r.get("inc") or []) if isinstance(x, str)][:READS_MAX]
    return 200, {"ok": True, "path": root, "file": rel, "label": str(spec.get("label") or ""),
                 "html": tpl_html.page(str(r.get("body") or "")), "mock": data, "saved": saved is not None,
                 "notes": notes, "inc": inc, "cut": bool(r.get("cut")) or trunc}


def preview_post(req):
    """Body of POST /api/structure/preview -> (code, body): 400 for a non-object mock, 413 over size or depth."""
    if not isinstance(req, dict):
        return 400, {"ok": False, "err": "JSON object expected"}
    mock = req.get("mock")
    if mock is not None:
        if not isinstance(mock, dict):
            return 400, {"ok": False, "err": "mock must be a JSON object"}
        if len(json.dumps(mock, ensure_ascii=False).encode("utf-8")) > MOCK_MAX or not _depth_ok(mock):
            return 413, {"ok": False, "err": "mock too large"}
    path, file = req.get("path"), req.get("file")
    if not isinstance(path, str) or not isinstance(file, str):
        return 400, {"ok": False, "err": "path and file required"}
    return preview(path, file, mock)
