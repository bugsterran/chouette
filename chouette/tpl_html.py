"""Page envelope for template previews (Structure «Source» popup «Preview»): CSP meta + inert HTML.

Stdlib only. A plug-in renders the template body (every value html-escaped); `page(body)` wraps it for an
`<iframe sandbox="" srcdoc>`. Two guards under the sandbox: `inert(html)` drops active and loading tags and
renames every URL attribute (no tag-driven load or navigation; `<img src="data:image/...">` is the one URL kept);
`PREVIEW_CSP` blocks what inert() leaves, e.g. CSS url()/@import in style attributes and <style> (only data: images
and fonts load). Head-only tags (script, link, meta, base, ...) vanish silently and are counted for the reply notes;
content the reader would expect to see (iframe, object, embed, ...) keeps a visible box.
Owns `PREVIEW_CSP`, `DROP_TAGS`, `BOX_TAGS`, `URL_ATTRS`.
"""
import html as _html
import re

# ⚠Must be the first element in <head>: a CSP meta only governs what the parser meets after it.
PREVIEW_CSP = ("default-src 'none'; style-src 'unsafe-inline'; img-src data:; font-src data:; "
               "form-action 'none'; base-uri 'none'")
# Placeholder box for things the preview does not render (dashed outline, no left stripe).
_CSS = (".tplph{display:inline-block;margin:1px 2px;padding:0 5px;border:1px dashed #9aa3ae;border-radius:3px;"
        "background:#f3f4f6;color:#5b6470;font:11px/1.6 ui-monospace,SFMono-Regular,Menlo,monospace;vertical-align:baseline}"
        "body{margin:8px;background:#fff;color:#1d232b}")
# Tags never emitted: they run code, load something, or change how the frame resolves URLs.
DROP_TAGS = frozenset(("script", "link", "iframe", "frame", "frameset", "object", "embed", "applet", "portal",
                       "base", "meta", "set", "animate"))
# Dropped tags that still show a box: page content the reader would expect to see. The rest vanish (counted).
BOX_TAGS = frozenset(("iframe", "frame", "frameset", "object", "embed", "applet", "portal"))
_DATA_IMG = re.compile(r"\s*data:image/", re.I)
# Attributes that hold a URL: renamed to data-tpl-<name> so nothing is fetched or followed.
URL_ATTRS = frozenset(("href", "src", "srcset", "action", "formaction", "poster", "background", "data", "xlink:href",
                       "ping", "cite", "longdesc", "usemap", "manifest", "codebase"))
_WS = " \t\n\r\f"
_SCRIPT_END = re.compile(r"</script[\s/>]", re.I)
_BAD_NAME = re.compile(r"[\"'<=`\x00]")     # "=": ` a =b="x onerror=1"` would be re-read as a='b="x' + a live onerror
_STYLE_END = re.compile(r"</style[ \t\n\r\f/>]", re.I | re.A)     # structure_preview finds style blocks with it too
# Tags whose content is text up to their own end tag.
_TEXT_END = {"style": _STYLE_END, "title": re.compile(r"</title[ \t\n\r\f/>]", re.I | re.A),
             "textarea": re.compile(r"</textarea[ \t\n\r\f/>]", re.I | re.A)}
_ESC = r"\\(?:[0-9a-f]{1,6}(?:\r\n|[ \t\n\r\f])?|\r\n|.|\Z)"      # one CSS escape; a hex one takes one space with it
# ⚠Every alternative can end at \Z: one that fails at the end of a 4 MB sheet is retried from each opener (quadratic).
_CSS_LIT = (
    r"(?P<lit>/\*.*?(?:\*/|\Z)"
    r'|"[^"\\\n\r\f]*(?:' + _ESC + r'[^"\\\n\r\f]*)*"?'
    r"|'[^'\\\n\r\f]*(?:" + _ESC + r"[^'\\\n\r\f]*)*'?"
    r"|(?<![\w\u0080-\U0010ffff-])url\((?![ \t\n\r\f]*[\"'])[^)\\]*(?:" + _ESC + r"[^)\\]*)*\)?)"
    r"|(?P<esc>" + _ESC + r")|(?P<cdo><!--|<!\[CDATA\[)|")
_CSS_TOK = re.compile(_CSS_LIT + r"<(?=[a-z/!?])", re.I | re.A | re.S)
_CSS_NEST = re.compile(_CSS_LIT + r"[{}()\[\]]", re.I | re.A | re.S)
_CSS_PAIR = {"{": "}", "(": ")", "[": "]"}
_CSS_LT = re.compile(_ESC + r"|<(?=[a-z/!?])", re.I | re.A | re.S)


def _ph(tag):
    return '<span class="tplph" data-k="blocked">%s</span>' % _html.escape("<%s>" % tag)


def _attrs(s, i):
    """Attributes from s[i] to the closing '>' (HTML tokenizer states) -> ([(name, value|None)], end index, self-closing)
    or (None, len(s), False) when the tag never closes."""
    out, n = [], len(s)
    while True:
        while i < n and (s[i] in _WS or s[i] == "/"):
            if s[i] == "/" and i + 1 < n and s[i + 1] == ">":
                return out, i + 2, True
            i += 1
        if i >= n:
            return None, n, False
        if s[i] == ">":
            return out, i + 1, False
        j = i + 1 if s[i] == "=" else i       # a leading '=' belongs to the name
        while j < n and s[j] not in _WS and s[j] not in "/>=":
            j += 1
        name, i = s[i:j].lower(), j
        while i < n and s[i] in _WS:
            i += 1
        val = None
        if i < n and s[i] == "=":
            i += 1
            while i < n and s[i] in _WS:
                i += 1
            if i < n and s[i] in "\"'":
                k = s.find(s[i], i + 1)
                if k < 0:
                    return None, n, False
                val, i = s[i + 1:k], k + 1
            else:
                k = i
                while k < n and s[k] not in _WS and s[k] != ">":
                    k += 1
                val, i = s[i:k], k
        out.append((name, val))


def _tag(name, attrs, closing):
    parts = ["<", name]
    for a, v in attrs:
        if not a or _BAD_NAME.search(a) or a.startswith("on"):
            continue                              # event handlers never survive
        if a in URL_ATTRS and not (name == "img" and a == "src" and v and _DATA_IMG.match(v)):
            a = "data-tpl-" + a.replace(":", "-")         # ⚠only an inline data: image keeps a live src
        parts.append(" " + a if v is None else ' %s="%s"' % (a, v.replace('"', "&quot;").replace("<", "&lt;")))
    parts.append(" />" if closing else ">")
    return "".join(parts)


def _lt(m):
    return r"\3c " if m.group() in ("<", r"\<") else m.group()


def _css_tok(m):
    t = m.group()
    if m.group("lit"):
        return _CSS_LT.sub(_lt, t) if "<" in t else t
    if m.group("esc"):
        return _lt(m)
    return " " if m.group("cdo") else "< "        # ⚠not "\3c " here: it would start an identifier (`400px<width`)


def _css(text):
    """Style text with the same CSS meaning and no '<' before a letter, '/', '!' or '?' (a browser could read a tag)."""
    return _CSS_TOK.sub(_css_tok, text) if "<" in text else text


def _css_open(s):
    """What the last token `s` of a sheet still needs: the end of its comment, string or url(, or ""."""
    q = "*/" if s[:2] == "/*" else s[0] if s[0] in "\"'" else ")"
    head = s[:-len(q)]
    if q == "*/":
        return "" if len(s) > 3 and s.endswith(q) else q
    return "" if head and s.endswith(q) and (len(head) - len(head.rstrip("\\"))) % 2 == 0 else q


def css_closed(text):
    """An imported sheet that parses the same with more CSS after it, or inside `@media ...{}`, as it does on its own:
    what is open at its end is closed there, the way a browser does at the end of a file.
    ⚠A closer counts only against the innermost open bracket (CSS Syntax «consume a simple block»): `}` in `(` is text.
    ⚠A stray `}` becomes `)`, never nothing: it spoils the rule after it in a browser, in every part of a selector list."""
    n = len(text) - (len(text) - len(text.rstrip("\\"))) % 2     # a lone last backslash would escape what follows
    t, st, out, done, last, rule, end = text[:n], [], [], 0, 0, False, ""     # rule = a top-level rule has begun
    for m in _CSS_NEST.finditer(t):
        g, c = m.lastgroup, m.group()
        rule = rule or bool(t[last:m.start()].strip(_WS))
        last = m.end()
        if g == "cdo":                            # ⚠_css blanks it later: its brackets must not count here
            out += (t[done:m.start()], " ")
            done = last
            continue
        if g == "lit":
            end = _css_open(c) if last == n else ""
            if c[:2] == "/*":
                continue
        elif g is None:
            if c in _CSS_PAIR:
                st.append(_CSS_PAIR[c])
            elif st and st[-1] == c:
                st.pop()
                if c == "}" and not st:
                    rule = False
                    continue
            elif c == "}" and not st:
                out += (t[done:m.start()], ")")
                done = last
        rule = True
    if n < len(text) and end not in ("*/", '"', "'"):
        rule, end = True, "\\fffd " + end         # a browser reads it as U+FFFD, and drops it in a string
    rule = st[0] != "}" if st else rule or bool(t[last:].strip(_WS))
    return "".join(out) + t[done:] + end + "".join(reversed(st)) + (";{}" if rule else "")


def link_applies(d):
    """True when a browser applies the stylesheet of a <link> with attributes `d` (not an alternate or disabled one)."""
    rel = (d.get("rel") or "").lower().split()
    return "stylesheet" in rel and "alternate" not in rel and "disabled" not in d and bool(d.get("href"))


def inert(s, dropped=None):
    """HTML with active/loading tags removed (BOX_TAGS -> placeholders), URL attributes renamed and on* removed.
    `dropped` (dict) gets {tag: count} of every removed start tag.
    ⚠Every '<' in the output that a browser could read as a tag is one this function wrote: any other becomes '&lt;'
    (attribute values, <title> and <textarea> text included), and in <style> text `_css` rewrites it (a character
    reference is not decoded there). ⚠Never copy style text raw: inside <svg> or <math> a browser reads it as markup.
    Comments, doctype and processing instructions are dropped (a browser can end a comment earlier)."""
    s = s if isinstance(s, str) else ""
    out, i, n = [], 0, len(s)
    while i < n:
        lt = s.find("<", i)
        if lt < 0:
            out.append(s[i:])
            break
        out.append(s[i:lt])
        i = lt
        nx = s[i + 1:i + 2]
        if s.startswith("<!--", i):
            k = s.find("-->", i + 2)
            i = n if k < 0 else k + 3
            continue
        if nx in ("!", "?"):
            k = s.find(">", i)
            i = n if k < 0 else k + 1
            continue
        end = nx == "/"
        j = i + 2 if end else i + 1
        if not (j < n and s[j].isascii() and s[j].isalpha()):
            if end and s[j:j + 1] == ">":
                i = j + 1                         # "</>" is ignored by browsers
            else:
                out.append("&lt;")
                i += 1
            continue
        k = j
        while k < n and s[k] not in _WS and s[k] not in "/>":
            k += 1
        name = s[j:k].lower()
        attrs, i, selfc = _attrs(s, k)
        if attrs is None:
            break                                 # unclosed tag at EOF: dropped
        if end:
            if name not in DROP_TAGS:
                out.append("</%s>" % name)
            continue
        if name in DROP_TAGS:
            if dropped is not None:
                dropped[name] = dropped.get(name, 0) + 1
            if name in BOX_TAGS:
                out.append(_ph(name))
            if name == "script":                  # ⚠"<script/>" still opens script text in HTML
                m = _SCRIPT_END.search(s, i)
                if not m:
                    break                         # unclosed <script>: the rest is script text
                g = s.find(">", m.end() - 1)
                i = n if g < 0 else g + 1
            continue
        out.append(_tag(name, attrs, selfc))
        if name in _TEXT_END and not selfc:       # self-closing: really empty inside <svg>
            m = _TEXT_END[name].search(s, i)
            t = s[i:m.start() if m else n]
            out.append(_css(t) if name == "style" else t.replace("<", "&lt;"))
            if not m:
                out.append("</%s>" % name)
                break
            i = m.start()
    return "".join(out)


def dropped_label(dropped):
    """«script 7 · link 3 · meta 1» (most first), or "" when nothing was dropped."""
    return " · ".join("%s %d" % (k, v) for k, v in sorted(dropped.items(), key=lambda kv: (-kv[1], kv[0])))


def page(body, dropped=None):
    """Whole srcdoc document: CSP meta first in <head>, placeholder style, then the inert body (`dropped` as inert)."""
    return ('<!doctype html><html><head><meta http-equiv="Content-Security-Policy" content="%s">'
            '<meta charset=utf-8><style>%s</style></head><body>%s</body></html>'
            % (PREVIEW_CSP, _CSS, inert(body, dropped)))
