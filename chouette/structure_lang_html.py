"""HTML plug-in (`.html`, `.htm`): static preview in the Structure «Source» popup — pure, no I/O.

The body is the file's own markup, unescaped and unchanged: `tpl_html.page` (CSP meta + `inert`, which drops script,
link, iframe and meta and renames URL attributes) is the single safety point. Preview-only (no `scan`), so `.html` stays
out of the Structure walk and treemap (`structure_plug.plug_exts`).
⚠Never call a script runner or fetch an asset here; never bypass `tpl_html.page`.
"""
from chouette.structure_plug import lang_register


def html_mock(src, ctx):
    """Static HTML reads no data."""
    return {}


def html_render(src, mock, ctx):
    """The markup as-is; the envelope makes it inert."""
    return {"body": src, "notes": [], "inc": [], "cut": False}


lang_register("html", {"exts": (".html", ".htm"),
                       "preview": {"render": html_render, "mock": html_mock, "label": "HTML"}})
