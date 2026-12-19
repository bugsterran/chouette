"""Template preview for the Structure «Source» popup: `GET /api/structure/preview?path=&file=` and
`POST /api/structure/preview {path, file, mock}` (viewer Origin).

The file's plug-in (`structure_plug` `preview` key) renders the template with mock data; `tpl_html.page` wraps it
for a sandboxed srcdoc frame. Reads go through the same guards as `structure_tree.structure_file` (listing,
realpath under the root, ~/.claude, *.jsonl, secret names, binary, size). The only write is the mock JSON a person
typed, under DATA_DIR/tplmock. Repo stylesheets and images are inlined (`inline_assets`: <style> + data: URIs) through
the same guards; nothing outside the repo is fetched and JS is never inlined.
Owns `STORE_DIR`, `MOCK_MAX`, `MOCK_DEPTH`, `READS_MAX`, `ASSET_MAX`, `INLINE_BUDGET`, `INLINE_FILES_MAX`, `IMG_TYPES`.
"""
import base64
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
ASSET_MAX = 256 * 1024         # bytes per inlined image
INLINE_BUDGET = 4 * 1024 * 1024    # chars of inlined CSS + data: URIs per page
INLINE_FILES_MAX = 32          # stylesheets + images inlined per page
IMG_TYPES = {".png": "image/png", ".gif": "image/gif", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
             ".webp": "image/webp", ".avif": "image/avif", ".bmp": "image/bmp", ".ico": "image/x-icon",
             ".svg": "image/svg+xml"}
_ASSET_TAG = re.compile(r"<(link|img|style)(?=[\s/>])", re.I)
_STYLE_END = re.compile(r"</style\s*>", re.I)
_STYLE_CLOSE = re.compile(r"</style", re.I)
_IMPORT = re.compile(r"""@import\s+(?:url\(\s*)?(["']?)([^"')\s;]+)\1\s*\)?[^;]*;""", re.I)
_URL = re.compile(r"""url\(\s*(["']?)([^"')]+?)\1\s*\)""", re.I)
_CTX_LEAD = re.compile(r"^\$\{\s*pageContext\.request\.contextPath\s*\}")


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


def _bytes(root, keep, rel, cap):
    """(first `cap` bytes, None) or (None, reason): listing, realpath under root, ~/.claude, *.jsonl, secret names."""
    rel = ST._rel_ok(rel)
    if not rel or rel not in keep:
        return None, "not found"
    fp = os.path.realpath(os.path.join(root, rel))
    if not ST._under(fp, root) or fp == root or ST._claude_hit(fp) or fp.lower().endswith(".jsonl"):
        return None, "outside repo"
    if ST._is_secret(rel.rsplit("/", 1)[-1]) or ST._is_secret(os.path.basename(fp)):
        return None, "locked"
    try:
        if not os.path.isfile(fp):
            return None, "not found"
        with open(fp, "rb") as f:
            return f.read(cap), None
    except OSError:
        return None, "unreadable"


def _read(root, keep, rel):
    """(text, truncated, None) or (None, False, reason) under structure_file's guards."""
    data, why = _bytes(root, keep, rel, ST.FILE_MAX_BYTES + 1)
    if data is None:
        return None, False, why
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

    def resolve(self, target, from_rel=None):
        """(repo rel, None) or (None, reason). "/x" = from the web root; otherwise relative to from_rel's folder."""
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
        return rel, None

    def read(self, target, from_rel=None):
        """(rel, text) or (None, reason) through `resolve` and `_read`; ≤ READS_MAX distinct files."""
        rel, why = self.resolve(target, from_rel)
        if rel is None:
            return None, why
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


class _Inline:
    """Stylesheets and images of one preview inlined from the repo only (≤ INLINE_FILES_MAX files, INLINE_BUDGET
    chars). ⚠Never JS, never a URL with a scheme or `//`: those keep tpl_html's data-tpl- rename and the CSP."""

    def __init__(self, ctx, cpath=""):
        self.ctx, self.used, self.files, self.uri, self.n = ctx, 0, 0, {}, {"css": {}, "img": {}}
        self.cpath = cpath.rstrip("/") if isinstance(cpath, str) and cpath.startswith("/") else ""

    def count(self, kind, what):
        self.n[kind][what] = self.n[kind].get(what, 0) + 1

    def label(self):
        """«css 2 inlined · 1 not found · img 1 inlined», or ""."""
        out = []
        for kind in ("css", "img"):
            for i, (w, c) in enumerate(sorted(self.n[kind].items(), key=lambda kv: (kv[0] != "inlined", kv[0]))):
                out.append(("%s %d %s" if i == 0 else "%.0s%d %s") % (kind, c, w))
        return " · ".join(out)

    def _room(self, kind, size, new=True):
        """Charge `size` chars (and one file when `new`); False + note once over a cap."""
        if (new and self.files >= INLINE_FILES_MAX) or self.used + size > INLINE_BUDGET:
            self.count(kind, "over the inline cap")
            return False
        self.files += new
        self.used += size
        return True

    def _local(self, kind, target):
        t = _CTX_LEAD.sub("", (target or "").strip())
        if not t or t.lower().startswith("data:") or t.startswith("#"):
            return None
        if t.startswith("//") or _SCHEME.match(t):
            self.count(kind, "external")
            return None
        c = self.cpath                                  # the page printed the mock contextPath before "/css/..."
        if c and t.startswith(c) and t[len(c):len(c) + 1] in ("/", "?", "#"):
            t = t[len(c):]                              # ⚠whole path segment only: "/app" never strips "/apple"
        return t

    def css(self, target, from_rel, depth):
        t = self._local("css", target)
        if t is None:
            return None
        rel, text = self.ctx.read(t, from_rel)
        if rel is None:
            self.count("css", text)
            return None
        if not self._room("css", len(text)):
            return None
        self.count("css", "inlined")
        return self.sheet(text, rel, depth)

    def sheet(self, text, rel, depth):
        """CSS with `</style` removed, @import followed one level deep, url() images as data: URIs."""
        text = _STYLE_CLOSE.sub("", text)

        def imp(m):
            return (self.css(m.group(2), rel, depth + 1) or "") if depth < 1 else ""
        def url(m):
            u = self.img(m.group(2), rel)
            return 'url("%s")' % u if u else m.group(0)
        return _URL.sub(url, _IMPORT.sub(imp, text))

    def img(self, target, from_rel):
        t = self._local("img", target)
        if t is None:
            return None
        rel, why = self.ctx.resolve(t, from_rel)
        if rel is not None and rel in self.uri:          # ⚠every emitted copy is charged, not only the first read
            u = self.uri[rel]
            return u if u and self._room("img", len(u), new=False) else None
        mime = IMG_TYPES.get(posixpath.splitext(rel or "")[1].lower())
        data, why = (_bytes(self.ctx.root, self.ctx.keep, rel, ASSET_MAX + 1) if mime else (None, "not an image")) \
            if rel is not None else (None, why)
        if data is not None and len(data) > ASSET_MAX:
            data, why = None, "too large"
        if data is None:
            self.uri[rel or t] = None
            self.count("img", why)
            return None
        uri = "data:%s;base64,%s" % (mime, base64.b64encode(data).decode("ascii"))
        self.uri[rel] = uri                             # read once per rel; each emitted copy is charged below
        if not self._room("img", len(uri)):
            return None
        self.count("img", "inlined")
        return uri


def _retag(name, attrs, key, val, selfc):
    parts = ["<" + name]
    for a, v in attrs:
        v = val if a == key else v
        parts.append(" " + a if v is None else ' %s="%s"' % (a, v.replace('"', "&quot;")))
    return "".join(parts) + (" />" if selfc else ">")


def _cpath(data):
    """Mock `pageContext.request.contextPath` (str) or ""."""
    v = data
    for k in ("pageContext", "request", "contextPath"):
        v = v.get(k) if isinstance(v, dict) else None
    return v if isinstance(v, str) else ""


def inline_assets(body, ctx, cpath=""):
    """(body with repo stylesheets as <style> and repo images as data: URIs, notes label). Runs before tpl_html.page."""
    a, out, i = _Inline(ctx, cpath), [], 0
    while True:
        m = _ASSET_TAG.search(body, i)
        if not m:
            break
        attrs, end, selfc = tpl_html._attrs(body, m.end())
        if attrs is None:
            break
        out.append(body[i:m.start()])
        name, d = m.group(1).lower(), dict(attrs)
        i = end
        if name == "style":
            e = _STYLE_END.search(body, end)
            i = e.start() if e else len(body)
            out.append(body[m.start():end] + a.sheet(body[end:i], ctx.rel, 0))
            continue
        if name == "link" and "stylesheet" in (d.get("rel") or "").lower().split() and d.get("href"):
            css = a.css(d["href"], ctx.rel, 0)
            if css is not None:
                out.append("<style>" + css + "</style>")
                continue
        if name == "img" and d.get("src"):
            u = a.img(d["src"], ctx.rel)
            if u:
                out.append(_retag("img", attrs, "src", u, selfc))
                continue
        out.append(body[m.start():end])
    out.append(body[i:])
    return "".join(out), a.label()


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
    body, assets = inline_assets(str(r.get("body") or ""), ctx, _cpath(data))
    dropped = {}
    page = tpl_html.page(body, dropped)            # ⚠inert() still runs on the inlined body
    if assets:
        notes.append({"k": "assets", "label": assets, "line": 0})
    if dropped:
        notes.append({"k": "dropped", "label": tpl_html.dropped_label(dropped), "line": 0})
    return 200, {"ok": True, "path": root, "file": rel, "label": str(spec.get("label") or ""),
                 "html": page, "mock": data, "saved": saved is not None,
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
