"""POST route handlers (split out of chat_server.py 2026-09-24) — a mixin `chat_server.Handler` inherits.
Methods use `self._send`/`self._raw_json`/`self._body_json` from Handler."""
import json
import time
import uuid

from chouette.config import ROOM_DEFAULT, VIEWER_ME
from chouette import config as _cfg
from chouette.warn import WARN_MUTE_S, _SOFT, _WARN_LOG, _warn_lock, _warned, _wmute, warn_once
from chouette.bus import _bus_append, dm_send, dm_target_error, thread_close
from chouette.mail_receipts import dismissed as receipts_dismissed
from chouette.live import _parse_cache, _parse_lock
from chouette.cards import mark_cards_read, set_cards_read
from chouette.otel import _otel_ingest, _otel_lock, _otel_stat
from chouette.bgtasks import bg_dismiss
from chouette.ext import _ext_lock, _ext_stat, ext_dismiss, ext_ingest
from chouette.sessions import sessions_rows
from chouette.saver import saver_set
from chouette.state import state_cache_clear
from chouette.structure import struct_mark_act
from chouette.review import RV_BODY_MAX, review_mark
from chouette.work import _SID_SAFE
from chouette.term import term_focus, term_set
from chouette.prefs import PREFS_BODY_MAX
from chouette import ui_prefs
from chouette.pipeline import SAVE_BODY_MAX as PIPE_BODY_MAX, save as pipeline_save
from chouette.pipeline_new import create as pipeline_create
from chouette.pipeline_starter import starter as pipeline_starter
from chouette.pipeline_del import delete as pipeline_delete
from chouette.pipeline_projects import add_project as pipeline_add, apply_set as pipeline_apply, pick_folder, remove_project as pipeline_remove
from chouette.cc_settings import prefs_set_all
from chouette.hook_connect import connect as hook_connect
from chouette.hook_connect_pi import connect as hook_connect_pi
from chouette.hook_remove import remove as hook_remove
from chouette.plugin_toggle import toggle as plugin_toggle
from chouette.todo import add as todo_add, agent as todo_agent, set_state as todo_set
from chouette import room_check
from chouette import pl_reqs
from chouette.structure_preview import MOCK_MAX as TPL_MOCK_MAX, preview_post as tpl_preview_post
from chouette.findings import set_item as findings_set
from chouette.work_recs import create as rec_create, is_rec, set_rec
from chouette.git_write import handle as git_op
from chouette.srcedit import SE_BODY_MAX, save as srcedit_save
from chouette.approve import BODY_MAX as APPROVE_BODY_MAX, decide as approve_decide, passkey_op as approve_passkey

class _PostRoutes:
    # ★The user **writes directly.** Before it was read-only: humans only watched and had to go through an agent to speak
    #   — so it became a report, not a conversation.
    #   The format follows MCP `_post` as the source of truth (id·t·from·idSrc·to·room·subject·thread·body).
    #   Only `replyTo` is new — whose post is being answered must be **structure** so replies can be short.
    def _viewer_me(self):
        # Page UI language lives in the browser only (05-i18n.js LANG); postJSON sends it so a default id follows it.
        return _cfg.viewer_me_for(VIEWER_ME, (self.headers.get("X-Chouette-Lang") or "").strip())

    def _p_otel(self, u):
        # ★Claude Code sends telemetry here (settings.json env). Return 200 quickly —
        #   if slow, that session's export queue piles up.
        try:
            n = int(self.headers.get("Content-Length") or 0)
            # ★Count the POST itself — the first fork separating «never arrives» from «arrives and is dropped».
            with _otel_lock:
                _otel_stat["posts"] += 1
                _otel_stat["lastPost"] = time.time()
            if n > 8_000_000 or n < 0:
                self._body_unread()
            raw = self.rfile.read(n) if 0 < n <= 8_000_000 else b"{}"
            got = _otel_ingest(json.loads(raw.decode("utf-8"))) if u.path == "/v1/logs" else 0
        except Exception as e:
            self._body_unread()          # e.g. a non-numeric Content-Length left the body unread
            warn_once("otel", "Could not read telemetry ({err})", vars={"err": f"{type(e).__name__}: {e}"})
            got = 0
        return self._send(200, "{}", "application/json")

    def _p_hook(self, u):
        # ★External CLI agents' hooks (Gemini, Codex) push events here. The server survives exceptions.
        code, body = 200, {"ok": 1}
        try:
            n = int(self.headers.get("Content-Length") or 0)
            with _ext_lock:                    # Diagnostic — separates «never arrives» from «arrives and is dropped»
                _ext_stat["posts"] += 1
                _ext_stat["lastPost"] = time.time()
            if n > 1_000_000 or n < 0:
                self._body_unread()
            raw = self.rfile.read(n) if 0 < n <= 1_000_000 else b"{}"   # Body cap 1MB
            req = json.loads(raw.decode("utf-8"))
            ok, why = ext_ingest(req if isinstance(req, dict) else {})
            with _ext_lock:
                _ext_stat["kept" if ok else "drop"] += 1
                if ok:
                    _ext_stat["lastKept"] = time.time()
            if not ok:
                code, body = 400, {"ok": 0, "err": why}
        except Exception as e:
            self._body_unread()          # e.g. a non-numeric Content-Length left the body unread
            warn_once("ext-hook", "Could not read external hooks ({err})", vars={"err": f"{type(e).__name__}: {e}"})
            with _ext_lock:
                _ext_stat["drop"] += 1
            code, body = 400, {"ok": 0, "err": "bad request"}
        return self._send(code, json.dumps(body), "application/json; charset=utf-8")

    def _p_bg_dismiss(self, u):
        # ★A human clears it — if the completion notice is lost we **cannot know** whether that agent is running or dead
        #   (subagent conversations are not in the transcript, and they are not OS processes).
        #   Instead of deleting by guess or holding it for 2 hours, the judgment is handed to the human.
        # ⚠A broken/oversize body used to read as {} = «no cwd, no tid» = clear every cwd's entries.
        #   The UI always sends {cwd} or {tid} (web/js/40b-sessions-list.js), so anything else is refused.
        req = self._body_json(4096, None)
        if not isinstance(req, dict) or not ("cwd" in req or "tid" in req) \
           or not all(isinstance(req.get(k, ""), str) for k in ("cwd", "tid")) \
           or not (req.get("cwd", "").strip() or req.get("tid", "").strip()):   # blank both = clear-all too
            return self._send(400, json.dumps({"ok": False, "error": "cwd or tid required"}),
                              "application/json; charset=utf-8")
        cwd = req.get("cwd", "").strip()
        tid = req.get("tid", "").strip()      # ★Clear only one item (2026-08-28)
        gone = bg_dismiss(cwd, tid, lambda fp: _parse_cache.get(fp, (0, {}))[1].get("cwd"))
        with _parse_lock:
            _parse_cache.clear()      # Make the next poll rebuild rows (the cache holds the old list)
        return self._send(200, json.dumps({"ok": True, "removed": gone}),
                          "application/json; charset=utf-8")

    def _p_ext_dismiss(self, u):
        # Attention dismiss of an external row: only a pid-less pending row is dropped (it is never pruned by age).
        if self._refuse_origin():
            return
        req = self._body_json(4096, None)
        sid = req.get("sid") if isinstance(req, dict) else None
        if not isinstance(sid, str) or not sid.strip():
            return self._send(400, json.dumps({"ok": False, "error": "sid required"}), "application/json; charset=utf-8")
        return self._send(200, json.dumps({"ok": True, "removed": ext_dismiss(sid.strip())}),
                          "application/json; charset=utf-8")

    def _p_health_dismiss(self, u):
        # ★The user clears one warning. It is also removed from `_warned`, so **the same cause alerts again if it recurs**
        #   (incl. stderr) — not permanent silence. Stopped threads (dead) cannot be cleared.
        req = self._body_json(4096, {})
        # ⚠_body_json returns any JSON value: a list or a numeric key used to raise out of do_POST with no response.
        if not isinstance(req, dict) or not isinstance(req.get("key") or "", str):
            return self._send(400, json.dumps({"ok": False, "n": 0, "error": "key must be a string"}),
                              "application/json; charset=utf-8")
        _k = (req.get("key") or "").strip()
        gone = 0
        if _k:
            with _warn_lock:
                _b4 = len(_WARN_LOG)
                _WARN_LOG[:] = [w for w in _WARN_LOG if w.get("key") != _k]
                gone = _b4 - len(_WARN_LOG)
                # ★Also reset the tier-1 counts (2026-09-07). Otherwise a promoted soft key's `n` already
                #   exceeds `SOFT_PROMOTE_N`, so **it reappears on the very next occurrence** — clearing becomes
                #   pointless. Restart the counting window so it reappears only «after N more repeats».
                _SOFT.pop(_k, None)
                # ★Give **a quiet period** after clearing (WARN_MUTE_S above). Expired entries are cleared here
                #   — the keys are only a few hard-coded ones, so this suffices (no list without expiry).
                _now2 = time.time()
                for _mk in [k2 for k2, t2 in _wmute.items() if t2 <= _now2]:
                    _wmute.pop(_mk, None)
                _wmute[_k] = _now2 + WARN_MUTE_S
            _warned.discard(_k)
            receipts_dismissed(_k)   # ⚠after _warn_lock is released: it may warn
        return self._send(200, json.dumps({"ok": bool(gone), "n": gone}),
                          "application/json; charset=utf-8")

    def _refuse_origin(self):
        # ⚠viewer Origin required (no Origin = 403): these routes write bus.jsonl (rooms.json is only read, by room_check)
        if _cfg.viewer_origin(self.headers.get("Origin")):
            return False
        self._body_unread()
        self._send(403, json.dumps({"ok": False, "error": "viewer origin required"}), "application/json; charset=utf-8")
        return True

    def _p_act(self, u):
        # Page input heartbeat (web/js/08-ui-kit.js); ⚠viewer Origin required so curl/MCP/hooks cannot hold the warm-up off
        if self._refuse_origin():
            return
        self._body_json(256, None)    # drain the body off the keep-alive socket
        struct_mark_act()
        return self._send(200, json.dumps({"ok": True}), "application/json; charset=utf-8")

    def _p_saver_set(self, u):
        # Same switch files as `/saver`; affects every CLI session from its next prompt.
        req = self._body_json(4096, None)
        try:
            out = saver_set(req)
            if out.get("ok"):
                state_cache_clear()   # next /api/state poll must carry the new switch
        except Exception as e:
            out = {"ok": False, "err": f"{type(e).__name__}: {e}"[:200]}
        return self._send(200 if out.get("ok") else 400, json.dumps(out, ensure_ascii=False), "application/json; charset=utf-8")

    def _p_cards_read(self, u):
        # Alarm read — clears only the badge. **Cards themselves are not deleted** (history is the purpose).
        #   With `{"key": "<at|kind|project>"}` **only that one card**; an empty body means all (watermark).
        #   `{"keys": [...]}` marks many in one lock + one write (bulk read was N POSTs + N rewrites).
        key, keys = "", []
        try:
            n = int(self.headers.get("Content-Length") or 0)
            if n > 65536 or n < 0:
                self._body_unread()
            if 0 < n <= 65536:
                body = json.loads(self.rfile.read(n) or b"{}") or {}
                key = body.get("key") or ""
                key = key if isinstance(key, str) else ""     # ⚠non-string ids would be stored as card keys
                keys = body.get("keys") if isinstance(body.get("keys"), list) else []
                keys = [k for k in keys if isinstance(k, str) and k]
        except Exception:
            self._body_unread()
            key, keys = "", []           # Broken body falls back to mark-all-read (old behavior)
        # ⚠Clear the state cache after the write: a cached body (1 s, stale 20 s) carried the old cardsRead and undid the mark
        if key or keys:
            ids = mark_cards_read(([key] if key else []) + keys)
            state_cache_clear()
            return self._send(200, json.dumps({"ok": True, "ids": ids}), "application/json; charset=utf-8")
        at = set_cards_read()
        state_cache_clear()
        return self._send(200, json.dumps({"ok": True, "at": at}), "application/json; charset=utf-8")

    def _p_say(self, u):
        try:
            n = int(self.headers.get("Content-Length") or 0)
            # ⚠A negative length passed the cap check and rfile.read(-1) read to EOF with no memory limit.
            if n < 0:
                raise ValueError("negative Content-Length")
            if n > 200_000:
                raise ValueError("body too long")
            req = json.loads(self.rfile.read(n) or b"{}")
            if not isinstance(req, dict):
                raise ValueError("not a JSON object")
        except Exception as e:
            self.close_connection = True    # body may be unread (see _refuse)
            return self._send(400, json.dumps({"error": f"Could not read the body: {e}"}), "application/json; charset=utf-8")
        # ⚠A non-string field (e.g. {"body": 5}) raised in .strip() and escaped do_POST with no response.
        bad = [k for k in ("body", "room", "to", "subject", "thread", "replyTo") if not isinstance(req.get(k) or "", str)]
        if bad:
            return self._send(400, json.dumps({"error": f"Fields that are not strings: {', '.join(bad)}"}),
                              "application/json; charset=utf-8")
        body = (req.get("body") or "").strip()
        if not body:
            return self._send(400, json.dumps({"error": "Empty posts are not sent"}), "application/json; charset=utf-8")
        # ⚠Exactly one target: a room, or a DM recipient. A missing target used to fall back to ROOM_DEFAULT,
        #   so a DM reply was posted publicly in the default room and a post typed in room X landed elsewhere.
        room, to = (req.get("room") or "").strip(), (req.get("to") or "").strip()
        me = self._viewer_me()
        if bool(room) == bool(to):
            return self._send(400, json.dumps({"error": "No recipient — pick a room or one person"}), "application/json; charset=utf-8")
        if to:
            why = dm_target_error(to, me)
            if why:
                return self._send(400, json.dumps({"error": why}), "application/json; charset=utf-8")
        else:
            room, why = room_check.say_room(room, ROOM_DEFAULT)
            if why:
                return self._send(400, json.dumps({"error": why}), "application/json; charset=utf-8")
        msg = {
            "id": uuid.uuid4().hex[:8],
            "t": time.time_ns(),
            "from": me,
            "idSrc": "viewer",                       # Traceable attribution — written by a human, not an MCP session
            "to": to or None,
            "room": room or None,
            "subject": (req.get("subject") or "").strip() or None,   # ★Subject is optional — one-line replies are normal
            "thread": (req.get("thread") or "").strip() or None,
            "body": body,
        }
        rt = (req.get("replyTo") or "").strip()
        if rt:
            msg["replyTo"] = rt
        try:
            _bus_append(msg)   # ⚠one lock re-stamps t: a direct append let concurrent says land out of t order
        except Exception as e:
            return self._send(500, json.dumps({"error": f"Could not write: {e}"}), "application/json; charset=utf-8")
        state_cache_clear()   # the client polls right after a write; a 1 s cached state would hide it
        return self._send(200, json.dumps({"ok": True, "id": msg["id"]}), "application/json; charset=utf-8")

    def _p_dm(self, u):
        # Work-log compose: one DM to a logged-in session's mailbox id (chouette/bus.py:dm_send validates).
        req = self._body_json(65536, None)
        if not isinstance(req, dict):
            return self._send(400, json.dumps({"ok": False, "error": "Could not read the body"}, ensure_ascii=False),
                              "application/json; charset=utf-8")
        # Pipeline run request / stop (Architecture view): ⚠a stop is validated against its request before anything is sent
        pr = None
        if req.get("plreq") is not None:
            pr, why = pl_reqs.check(req.get("plreq"), req)
            if why:
                return self._send(400, json.dumps({"ok": False, "error": why}, ensure_ascii=False),
                                  "application/json; charset=utf-8")
        try:
            out = dm_send(req, self._viewer_me())
        except Exception as e:
            out = {"ok": False, "error": f"Could not write ({type(e).__name__})"}
        if pr is not None and out.get("ok"):
            try:
                (pl_reqs.stop if pr["kind"] == "stop" else pl_reqs.record)(pr, req["sid"], out["to"], out["id"])
            except Exception:   # the DM is already in the mailbox: flag it, do not fail the send
                out["recorded"] = False
        return self._send(200 if out.get("ok") else 400, json.dumps(out, ensure_ascii=False),
                          "application/json; charset=utf-8")

    def _p_thread_close(self, u):
        # Stale-thread «Clear»: chouette/bus.py:thread_close validates the name and derives room/recipient from the bus.
        req = self._body_json(4096, None)
        if not isinstance(req, dict):
            return self._send(400, json.dumps({"ok": False, "error": "Could not read the body"}, ensure_ascii=False),
                              "application/json; charset=utf-8")
        try:
            out = thread_close(req, self._viewer_me())
        except Exception as e:
            out = {"ok": False, "error": f"Could not write ({type(e).__name__})"}
        return self._send(200 if out.get("ok") else 400, json.dumps(out, ensure_ascii=False),
                          "application/json; charset=utf-8")

    # ⚠Exact paths only (no prefixes). A path missing here is a 404 (GET: text, POST: JSON) — same as the old if-chain.
    def _p_review_mark(self, u):
        # «Review» mark: {cwd, sid, path | all, on}. Over RV_BODY_MAX / unparsable -> 400; review_mark() recomputes every sig.
        req = self._body_json(RV_BODY_MAX, None)
        try:
            code, out = review_mark(req)
        except Exception as e:
            code, out = 500, {"ok": False, "err": f"{type(e).__name__}"}
        return self._send(code, json.dumps(out, ensure_ascii=False), "application/json; charset=utf-8")

    def _p_term_focus(self, u):
        # «To terminal» {sid}: tty/app come from server rows only; the fixed osascript gets the tty as argv (term.py).
        req = self._body_json(512, None)
        sid = req.get("sid") if isinstance(req, dict) else None
        if not isinstance(sid, str) or not _SID_SAFE.fullmatch(sid):
            return self._send(400, json.dumps({"ok": False, "how": "error", "err": "bad sid"}),
                              "application/json; charset=utf-8")
        try:
            code, out = term_focus(sid, sessions_rows(max_age=10))   # ⚠request path: never a cold sessions()
        except Exception as e:
            code, out = 500, {"ok": False, "how": "error", "cmd": "claude --resume " + sid, "err": type(e).__name__}
        return self._send(code, json.dumps(out, ensure_ascii=False), "application/json; charset=utf-8")

    def _p_findings_set(self, u):
        # Finding mark {proj, k, act: ignore|unignore|req|hard|check, to, mid}: writes DATA_DIR only and sends nothing (the DM is /api/dm)
        req = self._body_json(1024, None)
        try:
            code, out = findings_set(req)
        except Exception as e:
            code, out = 500, {"ok": False, "err": type(e).__name__}
        return self._send(code, json.dumps(out, ensure_ascii=False), "application/json; charset=utf-8")

    def _p_recs_set(self, u):
        # «Usual steps» mark {proj, key, act: ignore|unignore}: writes DATA_DIR only
        req = self._body_json(1024, None)
        try:
            code, out = set_rec(req)
        except Exception as e:
            code, out = 500, {"ok": False, "err": type(e).__name__}
        return self._send(code, json.dumps(out, ensure_ascii=False), "application/json; charset=utf-8")

    def _p_term_set(self, u):
        req = self._body_json(512, None)
        code, out = term_set(req)
        return self._send(code, json.dumps(out), "application/json; charset=utf-8")

    def _p_prefs_set(self, u):
        # «Preferences» {key, value} | {key, reset}: config.local.json, or 2 keys of ~/.claude/settings.json; ⚠viewer Origin required (no Origin = 403)
        if not _cfg.viewer_origin(self.headers.get("Origin")):
            return self._send(403, json.dumps({"ok": False, "err": "viewer origin required"}),
                              "application/json; charset=utf-8")
        req = self._body_json(PREFS_BODY_MAX, None)
        try:
            code, out = prefs_set_all(req)
        except Exception as e:
            code, out = 500, {"ok": False, "err": type(e).__name__}
        return self._send(code, json.dumps(out, ensure_ascii=False), "application/json; charset=utf-8")

    def _p_pipelines_save(self, u):
        # «Pipelines» save {proj, name, base, dry, defaults?, stages?}: dry = diff, dry:false writes; ⚠viewer Origin required (no Origin = 403)
        # /api/pipelines/create {proj, name, title, template, dry}: same guards, never overwrites (chouette/pipeline_new.py create)
        # /api/pipelines/delete {proj, name, dry}: same guards, moves the file to pipeline-bak (never deletes)
        # /api/pipelines/projects/add|remove {path}: the person's «+ Add project» list (remove = list entry only)
        # /api/pipelines/apply {mode, proj?}: «Apply» mode read by hooks/pipelines_brief.py (config.local.json `pipeline_apply`)
        # /api/pipelines/starter {proj, policy, dry}: three default pipelines (+ _policy.json if ticked), O_EXCL, never overwrites
        if not _cfg.viewer_origin(self.headers.get("Origin")):
            self._body_unread()
            return self._send(403, json.dumps({"ok": False, "err": "viewer origin required"}),
                              "application/json; charset=utf-8")
        req = self._body_json(PIPE_BODY_MAX, None)
        try:
            fn = {"/api/pipelines/create": pipeline_create, "/api/pipelines/delete": pipeline_delete, "/api/pipelines/projects/add": pipeline_add,
                  "/api/pipelines/projects/remove": pipeline_remove, "/api/pipelines/apply": pipeline_apply, "/api/pipelines/starter": pipeline_starter}.get(u.path, pipeline_save)
            if fn is pipeline_create and is_rec(req):   # template "rec:<key>" = the «Usual steps» draft (chouette/work_recs.py)
                fn = rec_create
            code, out = fn(req)
        except Exception as e:
            code, out = 500, {"ok": False, "err": type(e).__name__}
        return self._send(code, json.dumps(out, ensure_ascii=False), "application/json; charset=utf-8")

    def _p_hooks_connect(self, u):
        # «Connect» {plat, dry} preview / {plat, dry:false, base} write of another CLI's hook file; ⚠viewer Origin required (the diff shows file text)
        if not _cfg.viewer_origin(self.headers.get("Origin")):
            self._body_unread()
            return self._send(403, json.dumps({"ok": False, "err": "viewer origin required"}),
                              "application/json; charset=utf-8")
        req = self._body_json(4096, None)
        try:
            code, out = (hook_connect_pi if isinstance(req, dict) and req.get("plat") == "pi" else hook_connect)(req)
        except Exception as e:
            code, out = 500, {"ok": False, "err": type(e).__name__}
        return self._send(code, json.dumps(out, ensure_ascii=False), "application/json; charset=utf-8")

    def _p_hooks_remove(self, u):
        # Harness «Remove» {proj, rm, dry} preview / {proj, rm, dry:false, base} write of one settings hook; ⚠viewer Origin required (writes settings, the diff shows file text)
        if not _cfg.viewer_origin(self.headers.get("Origin")):
            self._body_unread()
            return self._send(403, json.dumps({"ok": False, "err": "viewer origin required"}),
                              "application/json; charset=utf-8")
        req = self._body_json(4096, None)
        try:
            code, out = hook_remove(req)
        except Exception as e:
            code, out = 500, {"ok": False, "err": type(e).__name__}
        return self._send(code, json.dumps(out, ensure_ascii=False), "application/json; charset=utf-8")

    def _p_plugins_toggle(self, u):
        # Tools «Disable»/«Enable» {id, on, dry} preview / {id, on, dry:false, base} write of enabledPlugins; ⚠viewer Origin required (writes settings, the diff shows file text)
        if not _cfg.viewer_origin(self.headers.get("Origin")):
            self._body_unread()
            return self._send(403, json.dumps({"ok": False, "err": "viewer origin required"}),
                              "application/json; charset=utf-8")
        req = self._body_json(4096, None)
        try:
            code, out = plugin_toggle(req)
        except Exception as e:
            code, out = 500, {"ok": False, "err": type(e).__name__}
        return self._send(code, json.dumps(out, ensure_ascii=False), "application/json; charset=utf-8")

    def _p_git_op(self, u):
        # Branches tab git write {op, repo, wt?, dry, token?, ...} (chouette/git_write.py); ⚠viewer Origin first, body unread on refusal
        if not _cfg.viewer_origin(self.headers.get("Origin")):
            self._body_unread()
            return self._send(403, json.dumps({"ok": False, "err": "viewer origin required"}),
                              "application/json; charset=utf-8")
        req = self._body_json(4096, None)
        try:
            code, out = git_op(req)
        except Exception as e:
            code, out = 500, {"ok": False, "err": type(e).__name__}
        return self._send(code, json.dumps(out, ensure_ascii=False), "application/json; charset=utf-8")

    def _p_todo(self, u):
        # «To-do» add/set (person, DATA_DIR store): viewer Origin required · /agent (chouette MCP tool {cwd, sid, action, text?, id?}):
        # ⚠any Origin = 403 there — browsers always send one, the MCP sends none
        ag = u.path == "/api/todo/agent"
        if (self.headers.get("Origin") is not None) if ag else not _cfg.viewer_origin(self.headers.get("Origin")):
            self._body_unread()
            return self._send(403, json.dumps({"ok": False, "err": "MCP only" if ag else "viewer origin required"}), "application/json; charset=utf-8")
        req = self._body_json(4096, None)
        try:
            code, out = (todo_agent if ag else todo_add if u.path == "/api/todo/add" else todo_set)(req)
        except Exception as e:
            code, out = 500, {"ok": False, "err": type(e).__name__}
        if code == 200:
            state_cache_clear()
        return self._send(code, json.dumps(out, ensure_ascii=False), "application/json; charset=utf-8")

    def _p_pick_folder(self, u):
        # «Choose folder…»: the OS folder dialog runs on this server (browsers never expose absolute paths); ⚠viewer Origin required
        self._body_unread()
        if not _cfg.viewer_origin(self.headers.get("Origin")):
            return self._send(403, json.dumps({"ok": False, "err": "viewer origin required"}),
                              "application/json; charset=utf-8")
        try:
            code, out = pick_folder()
        except Exception as e:
            code, out = 500, {"ok": False, "err": type(e).__name__}
        return self._send(code, json.dumps(out, ensure_ascii=False), "application/json; charset=utf-8")

    def _p_ui_prefs(self, u):
        # {set:{k:v}, del:[k]} -> ui-prefs.json; /reset moves the file to ui-prefs-bak; ⚠viewer Origin required (no Origin = 403)
        if self._refuse_origin():
            return
        req = self._body_json(ui_prefs.BODY_MAX, None)
        try:
            code, out = ui_prefs.reset() if u.path == "/api/ui-prefs/reset" else ui_prefs.update(req)
        except Exception as e:
            code, out = 500, {"ok": False, "error": type(e).__name__}
        return self._send(code, json.dumps(out, ensure_ascii=False), "application/json; charset=utf-8")

    def _p_struct_preview(self, u):
        # Template «Preview» mock {path, file, mock|null}: writes DATA_DIR/tplmock only, then re-renders; viewer Origin via _vo
        cap = TPL_MOCK_MAX + 4096
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = -1
        if n > cap:
            self._body_unread()
            return self._send(413, json.dumps({"ok": False, "err": "mock too large"}), "application/json; charset=utf-8")
        req = self._body_json(cap, None)
        try:
            code, out = tpl_preview_post(req)
        except Exception as e:
            code, out = 500, {"ok": False, "err": type(e).__name__}
        return self._send(code, json.dumps(out, ensure_ascii=False), "application/json; charset=utf-8")

    def _p_structure_save(self, u):
        # Source «Edit» → «Save» {path, file, text, base, dry} (chouette/srcedit.py); ⚠viewer Origin first, body unread on refusal
        if not _cfg.viewer_origin(self.headers.get("Origin")):
            self._body_unread()
            return self._send(403, json.dumps({"ok": False, "err": "viewer origin required"}),
                              "application/json; charset=utf-8")
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = -1
        if n > SE_BODY_MAX:      # _body_json alone would answer None (400); the screen needs «too large»
            self._body_unread()
            return self._send(413, json.dumps({"ok": False, "err": "File too large to edit"}),
                              "application/json; charset=utf-8")
        req = self._body_json(SE_BODY_MAX, None)
        try:
            code, out = srcedit_save(req)
        except Exception as e:
            code, out = 500, {"ok": False, "err": type(e).__name__}
        return self._send(code, json.dumps(out, ensure_ascii=False), "application/json; charset=utf-8")

    def _p_approve(self, u):
        # Feature `approve` decide/passkey (chouette/approve.py); ⚠Origin required and checked before the body, then the work routes' peer gate
        if self._refuse_origin():
            return
        if self._peer_refused():
            self._body_unread()
            return
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = -1
        if n > APPROVE_BODY_MAX:
            self._body_unread()
            return self._send(413, json.dumps({"ok": False, "err": "too large"}), "application/json; charset=utf-8")
        req = self._body_json(APPROVE_BODY_MAX, None)
        try:
            if u.path == "/api/approve/decide":
                code, out = approve_decide(req)
            else:
                code, out = approve_passkey(req, (self.headers.get("Origin") or "").strip())
        except Exception as e:
            code, out = 500, {"ok": False, "err": type(e).__name__}
        return self._send(code, json.dumps(out, ensure_ascii=False), "application/json; charset=utf-8")

    # ⚠Acts as the person or runs a process: viewer Origin required (no Origin = 403); do_POST lets Origin-less posts through.
    _vo = lambda fn: lambda self, u: None if self._refuse_origin() else fn(self, u)   # noqa: E731
    _POST_ROUTES = {
        "/v1/logs": _p_otel, "/v1/metrics": _p_otel, "/api/hook": _p_hook,
        "/api/bg/dismiss": _vo(_p_bg_dismiss), "/api/health/dismiss": _vo(_p_health_dismiss), "/api/ext/dismiss": _p_ext_dismiss,
        "/api/saver/set": _vo(_p_saver_set), "/api/cards/read": _vo(_p_cards_read), "/api/say": _vo(_p_say), "/api/dm": _vo(_p_dm),
        "/api/thread/close": _vo(_p_thread_close), "/api/review/mark": _vo(_p_review_mark),
        "/api/findings/set": _vo(_p_findings_set), "/api/pipelines/recs/set": _vo(_p_recs_set),
        "/api/term/focus": _vo(_p_term_focus), "/api/term/set": _vo(_p_term_set),
        "/api/prefs/set": _p_prefs_set, "/api/pipelines/save": _p_pipelines_save, "/api/pipelines/create": _p_pipelines_save,
        "/api/pipelines/delete": _p_pipelines_save,
        "/api/pipelines/projects/add": _p_pipelines_save, "/api/pipelines/projects/remove": _p_pipelines_save,
        "/api/pipelines/apply": _p_pipelines_save, "/api/pipelines/starter": _p_pipelines_save, "/api/pick-folder": _p_pick_folder, "/api/hooks/connect": _p_hooks_connect,
        "/api/hooks/remove": _p_hooks_remove, "/api/plugins/toggle": _p_plugins_toggle, "/api/git/op": _p_git_op,
        "/api/todo/add": _p_todo, "/api/todo/set": _p_todo, "/api/todo/agent": _p_todo,
        "/api/ui-prefs": _p_ui_prefs, "/api/ui-prefs/reset": _p_ui_prefs, "/api/act": _p_act,
        "/api/structure/preview": _vo(_p_struct_preview), "/api/structure/save": _p_structure_save,
        "/api/approve/decide": _p_approve, "/api/approve/passkey": _p_approve,
    }
