**What and why**

**Gates** (CI runs the last three and starts the `--demo` server once, on Linux, macOS and Windows; it does not run `check.sh`, the leak scan or the screen check)
- [ ] `bash scripts/check.sh --fast`
- [ ] `for f in chat_server.py chouette/*.py; do /usr/bin/python3 -m py_compile "$f"; done`
- [ ] `for f in web/*.js web/js/*.js; do node --check "$f"; done`
- [ ] `bash tests/run.sh`

**Checklist**
- [ ] Written with AI help (say so either way; see CONTRIBUTING.md)
- [ ] Includes a failing test or reproduction that this PR fixes
- [ ] One change only
- [ ] Adapter PR: `bash tests/run.sh -p test_adapter_contract.py` passes
- [ ] Checked on the rendered page, not only `/api/...`
- [ ] Metadata only: no conversation text on the page or in MCP answers
- [ ] No new dependencies
- [ ] New UI strings are English in the code and have a Korean entry in `I18N.ko`
- [ ] Screenshots (if any) taken with `--demo`
