"""Template preview for the Structure «Source» popup: `GET /api/structure/preview?path=&file=` and
`POST /api/structure/preview {path, file, mock}` or `{path, file, css: [rel, ...]}` (viewer Origin).

The file's plug-in (`structure_plug` `preview` key) renders the template with mock data; `tpl_html.page` wraps it
for a sandboxed srcdoc frame. Reads go through the same guards as `structure_tree.structure_file` (listing,
realpath under the root, ~/.claude, *.jsonl, secret names, binary, size). The only writes are the mock JSON a person
typed and the project's stylesheet picks (one ordered list per root), under DATA_DIR/tplmock. Repo stylesheets and images are inlined (`inline_assets`: <style> + data: URIs) through
the same guards; nothing outside the repo is fetched and JS is never inlined.
Owns `STORE_DIR`, `MOCK_MAX`, `MOCK_DEPTH`, `READS_MAX`, `ASSET_MAX`, `INLINE_BUDGET`, `INLINE_FILES_MAX`, `IMG_TYPES`,
`PICKS_MAX`, `PICK_IMGS_MAX`.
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
PICKS_MAX = 12                 # stylesheets a person can pick per project
PICK_LEN = 1024                # chars per picked path
PICK_IMGS_MAX = 256            # images read for the picks (page images share INLINE_FILES_MAX with its stylesheets)
_MANY, _OVER = "too many includes", "over the inline cap"
IMG_TYPES = {".png": "image/png", ".gif": "image/gif", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
             ".webp": "image/webp", ".avif": "image/avif", ".bmp": "image/bmp", ".ico": "image/x-icon",
             ".svg": "image/svg+xml"}
# A comment, a declaration or a tag, split the way tpl_html.inert() splits them (its name rule, ASCII letters only).
_MARK = re.compile(r"<(?:(?P<com>!--)|[!?]|(?P<end>/?)(?P<name>[a-z][^ \t\n\r\f/>]*))", re.I | re.A)
_STYLE_CLOSE = re.compile(r"</style", re.I)
_QSTR = r"""(?:"([^"\\\r\n\f]*)"|'([^'\\\r\n\f]*)'|"""
# ⚠Comments and strings are tokens of their own, so an @import or url() written inside one is text.
_CSS_REF = re.compile(r"""/\*.*?(?:\*/|\Z)|(?P<imp>@import(?![\w-]))|url\(\s*""" + _QSTR + r"""([^"'()\s\\]+))\s*\)"""
                      r"""|"(?:[^"\\\r\n\f]|\\(?:\r\n|.|\Z))*"?|'(?:[^'\\\r\n\f]|\\(?:\r\n|.|\Z))*'?""", re.I | re.S)
_IMPORT = re.compile(r"""\s*(?:url\(\s*)?""" + _QSTR + r"""([^"'();{}\s]+))\s*\)?(?P<cond>[^;{}]*)""", re.I)
_MEDIA = re.compile(r"(?!.*(?:\blayer\b|\bsupports\b))[^{}\"'<]+\Z", re.I | re.S)    # an @import condition that is a plain media query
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


def _with(root, keep, rel, fn):
    """(fn(open file), None) or (None, reason): listing, realpath under root, ~/.claude, *.jsonl, secret names."""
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
            return fn(f), None
    except OSError:
        return None, "unreadable"


def _bytes(root, keep, rel, cap):
    """(first `cap` bytes, None) or (None, reason) under the guards of `_with`."""
    return _with(root, keep, rel, lambda f: f.read(cap))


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
        self._cache, self._webroots, self.trunc = {}, None, set()     # trunc: rels read only up to FILE_MAX_BYTES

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
        return (None, why) if rel is None else self.read_rel(rel)

    def read_rel(self, rel):
        """`read` of a repo rel as is (no "/", "?" or "#" meaning)."""
        if rel in self._cache:
            return self._cache[rel]
        if len(self._cache) >= READS_MAX:
            return None, _MANY
        text, tr, why = _read(self.root, self.keep, rel)
        if tr:
            self.trunc.add(rel)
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


def _pick_rel(p):
    """Normalised rel of a pickable stylesheet path, or "" (type, length, UTF-8, `_rel_ok`, .css)."""
    if not isinstance(p, str) or len(p) > PICK_LEN:
        return ""
    try:
        p.encode("utf-8")
    except UnicodeEncodeError:
        return ""
    rel = ST._rel_ok(p)
    return rel if rel.lower().endswith(".css") else ""


def picks_load(root):
    """Saved stylesheet rels of the project in order (record rel "", which no real file can have)."""
    v = (store_load(root, "") or {}).get("css")
    rels = [_pick_rel(p) for p in v] if isinstance(v, list) else []
    return list(dict.fromkeys(p for p in rels if p))[:PICKS_MAX]


def picks_save(root, keep, css):
    """Validate and store the picks ([] removes the record); None, or the error body with nothing written."""
    old, rels = picks_load(root), []
    for p in css:
        rel = _pick_rel(p)
        why = _read(root, keep, rel)[2] if rel else "no"
        if why and not (why == "not found" and rel in old):     # ⚠a list with a deleted file must stay editable
            return {"ok": False, "msg": "This stylesheet cannot be used: {file}",
                    "vars": {"file": p.encode("utf-8", "replace").decode("utf-8")}}
        if rel not in rels:
            rels.append(rel)
    try:
        ok = store_save(root, "", {"css": rels} if rels else None)
    except OSError:
        ok = False
    return None if ok else {"ok": False, "msg": "Could not save the stylesheets."}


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
    chars). ⚠Never JS, never a URL with a scheme or `//`: those keep tpl_html's data-tpl- rename and the CSP.
    `seen` collects every inlined stylesheet rel. `once` = the picks: a rel already in `seen` is skipped, and images
    get their own allowance (PICK_IMGS_MAX files, INLINE_BUDGET chars) so they never push out a stylesheet."""

    def __init__(self, ctx, cpath="", seen=None, once=False):
        self.seen, self.once = set() if seen is None else seen, once
        self.ctx, self.uri, self.n = ctx, {}, {"css": {}, "img": {}}
        self.used, self.files, self.lost = {"css": 0, "img": 0}, {"css": 0, "img": 0}, {"css": 0, "img": 0}
        self.left = set()                               # picks: images read but left out by a cap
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
        k = kind if self.once else "css"                # the page has one shared allowance
        if (new and self.files[k] >= INLINE_FILES_MAX) or self.used[k] + size > INLINE_BUDGET:
            self.count(kind, _OVER)
            self.lost[kind] += 1
            return False
        self.files[k] += new
        self.used[k] += size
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
        rel, text = self.ctx.resolve(t, from_rel)
        if rel is not None:
            if self.once and rel in self.seen:
                return None
            rel, text = self.ctx.read_rel(rel)
        if rel is None:
            self.count("css", text)
            self.lost["css"] += text == _MANY
            return None
        if not self._room("css", len(text)):
            return None
        self.seen.add(rel)
        self.count("css", "inlined")
        return self.sheet(text, rel, depth)

    def _imported(self, m, rel, depth):
        """Text for one `_IMPORT` match: the sheet, inside `@media` when the import has a plain media condition."""
        if depth >= 1:
            return ""
        q, target = m.group("cond").strip(), m.group(1) or m.group(2) or m.group(3)
        if not _MEDIA.match(q) or q.lower() == "all":
            return self.css(target, rel, depth + 1) or ""
        keep, self.seen = self.seen, set(self.seen)     # ⚠not `seen`: a print-only copy must not hide the pick
        css = self.css(target, rel, depth + 1)
        self.seen = keep
        return "@media %s{%s}" % (q, css) if css else ""

    def sheet(self, text, rel, depth):
        """CSS with `</style` escaped, @import followed one level deep, url() images as data: URIs."""
        out, done, i = [], 0, 0
        while True:
            m = _CSS_REF.search(text, i)
            if not m:
                break
            i, new = m.end(), None
            if m.group("imp"):
                r = _IMPORT.match(text, i)
                if r:
                    i = r.end()                         # ⚠also when it is no import (a block follows): never rescanned
                    if text[i:i + 1] in (";", ""):
                        i += text[i:i + 1] == ";"
                        new = self._imported(r, rel, depth)
            else:
                u = m.group(2) or m.group(3) or m.group(4)
                u = self.img(u, rel) if u else None
                new = 'url("%s")' % u if u else None
            if new is not None:
                out += (text[done:m.start()], new)
                done = i
        # ⚠last, and never by removal: `</st</styleyle>` or `</st@import "x";yle>` would join into a new end tag
        return _STYLE_CLOSE.sub(r"\\3c /style", "".join(out) + text[done:])

    def img(self, target, from_rel):
        t = self._local("img", target)
        if t is None:
            return None
        rel, why = self.ctx.resolve(t, from_rel)
        if rel is not None and rel in self.uri:          # ⚠every emitted copy is charged, not only the first read
            u = self.uri[rel]
            self.lost["img"] += rel in self.left
            return self._emit(rel, u, False) if u else None
        mime = IMG_TYPES.get(posixpath.splitext(rel or "")[1].lower())
        if self.once and mime and rel in self.ctx.keep and self.files["img"] >= PICK_IMGS_MAX:
            self.lost["img"] += 1                       # ⚠before the read: a sheet can name thousands of images
            return None
        size, why = (_with(self.ctx.root, self.ctx.keep, rel, lambda f: os.fstat(f.fileno()).st_size) if mime
                     else (None, "not an image")) if rel is not None else (None, why)
        self.files["img"] += self.once and size is not None
        if size is not None and size > ASSET_MAX:
            size, why = None, "too large"
            self.lost["img"] += 1
            self.left.add(rel)
        if size is None:
            self.uri[rel or t] = None
            self.count("img", why)
            return None
        u = self._emit(rel, (mime, size), not self.once)
        if u:
            self.count("img", "inlined")
        elif self.once:
            self.uri[rel] = None
            self.left.add(rel)
        return u

    def _emit(self, rel, u, new):
        """Data URI of one more copy, or None over a cap. `u` = the URI, or (mime, size) while the file is unread:
        ⚠charged by size before the read, a page can name every listed file and unused URIs added up to 7 GB."""
        if isinstance(u, str):
            return u if self._room("img", len(u), new) else None
        self.uri[rel], (mime, size) = u, u
        head = "data:%s;base64," % mime
        if not self._room("img", len(head) + (size + 2) // 3 * 4, new):
            return None
        data = _bytes(self.ctx.root, self.ctx.keep, rel, size + 1)[0] or b""    # other length = changed since the stat
        self.uri[rel] = head + base64.b64encode(data).decode("ascii") if len(data) == size else None
        return self.uri[rel]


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


def inline_assets(body, ctx, cpath="", seen=None):
    """(body with repo stylesheets as <style> and repo images as data: URIs, notes label). Runs before tpl_html.page.
    `seen` (set) gets the rel of every stylesheet inlined. ⚠Tags are walked by inert()'s own rules: a tag written in a
    comment, a script, an attribute value, <title> or <textarea> is text there, so its sheet would not be on the page."""
    seen = set() if seen is None else seen
    a, out, done, i, n = _Inline(ctx, cpath), [], 0, 0, len(body)
    while i < n:
        m = _MARK.search(body, i)
        if not m:
            break
        s, name = m.start(), (m.group("name") or "").lower()
        if not name:
            k = body.find("-->", s + 2) if m.group("com") else body.find(">", s)
            i = n if k < 0 else k + (3 if m.group("com") else 1)
            continue
        attrs, i, selfc = tpl_html._attrs(body, m.end())
        if attrs is None:
            break
        if m.group("end"):
            continue
        d, new, a.seen = dict(attrs), None, seen
        if name == "script":
            e = tpl_html._SCRIPT_END.search(body, i)
            k = body.find(">", e.end() - 1) if e else -1
            i = n if k < 0 else k + 1
        elif name in tpl_html._TEXT_END and not selfc:
            e = tpl_html._TEXT_END[name].search(body, i)
            s, i = i, e.start() if e else n
            new = a.sheet(body[s:i], ctx.rel, 0) if name == "style" else None
        elif name == "link" and "stylesheet" in (d.get("rel") or "").lower().split() and d.get("href"):
            media = (d.get("media") or "").strip()
            if media.lower() not in ("", "all"):
                a.seen = set()                          # ⚠a print-only copy must not hide the pick
            css = a.css(d["href"], ctx.rel, 0)
            if css is not None:
                new = _retag("style", [("media", media)] if media else [], "", "", False) + css + "</style>"
        elif name == "img" and d.get("src"):
            u = a.img(d["src"], ctx.rel)
            new = _retag("img", attrs, "src", u, selfc) if u else None
        if new is not None:
            out += (body[done:s], new)
            done = i
    return "".join(out) + body[done:], a.label()


def picked_css(root, keep, rel, picks, seen, cpath=""):
    """(<style> blocks of the picks in order, [{p, st}]): `in` · `page` · `gone` · `no` ·
    `cap` (CSS text left out) · `cut` (first 512 KB only) · `img` (all CSS in, images left out). A pick the page inlined itself (`seen`) is left to the page.
    ⚠Own _Ctx and _Inline: picks and page never use up each other's read, file or size caps."""
    ctx, out, sts = _Ctx(root, keep, rel), [], []
    a = _Inline(ctx, cpath, seen | set(picks), once=True)
    for p in picks:
        if p in seen:
            sts.append({"p": p, "st": "page"})
            continue
        css0, img0, cuts = a.lost["css"], a.lost["img"], len(ctx.trunc)
        r, text = ctx.read_rel(p)
        if r is None:
            st = {"not found": "gone", _MANY: "cap"}.get(text, "no")
        elif not a._room("css", len(text)):
            st = "cap"
        else:
            out.append("<style>" + a.sheet(text, p, 0) + "</style>")
            st = "cap" if a.lost["css"] > css0 else "cut" if len(ctx.trunc) > cuts \
                else "img" if a.lost["img"] > img0 else "in"
        sts.append({"p": p, "st": st})
    return "".join(out), sts


def preview(path, file, mock=_KEEP, css=_KEEP):
    """(code, body) of the preview; `mock` dict = save then render, None = delete the saved one, _KEEP = GET.
    `css` list = save the project's stylesheet picks first."""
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
    if css is not _KEEP:
        err = picks_save(root, keep, css)
        if err:
            return 200, err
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
    seen, cpath = set(), _cpath(data)
    body, assets = inline_assets(str(r.get("body") or ""), ctx, cpath, seen)
    picked, sts = picked_css(root, keep, rel, picks_load(root), seen, cpath)
    dropped = {}
    page = tpl_html.page(picked + body, dropped)            # ⚠inert() still runs on the inlined body
    if assets:
        notes.append({"k": "assets", "label": assets, "line": 0})
    if dropped:
        notes.append({"k": "dropped", "label": tpl_html.dropped_label(dropped), "line": 0})
    return 200, {"ok": True, "path": root, "file": rel, "label": str(spec.get("label") or ""),
                 "html": page, "mock": data, "saved": saved is not None,
                 "notes": notes, "inc": inc, "cut": bool(r.get("cut")) or trunc,
                 "css": sts, "cssMax": PICKS_MAX}


def preview_post(req):
    """Body of POST /api/structure/preview -> (code, body): 400 for a non-object mock or a bad `css` list,
    413 over size or depth."""
    if not isinstance(req, dict):
        return 400, {"ok": False, "err": "JSON object expected"}
    if "css" in req:                               # ⚠before `mock`: a missing mock means «delete the saved mock»
        return _css_post(req)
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


def _css_post(req):
    path, file, css = req.get("path"), req.get("file"), req.get("css")
    if "mock" in req:
        return 400, {"ok": False, "err": "css and mock cannot be sent together"}
    if not isinstance(css, list) or len(css) > PICKS_MAX \
            or not all(isinstance(p, str) and len(p) <= PICK_LEN for p in css):
        return 400, {"ok": False, "err": "css must be a list of at most %d paths" % PICKS_MAX}
    if not isinstance(path, str) or not isinstance(file, str):
        return 400, {"ok": False, "err": "path and file required"}
    return preview(path, file, css=css)
