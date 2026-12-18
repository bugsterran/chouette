---
name: chouette-test
description: How to load, measure and unit-test the Chouette viewer (~/.mailbox-mcp) without touching the running server — importlib recipe, which module to patch, tests/run.sh and single-file runs. Use when writing or running Chouette tests or measuring before/after a change.
---

# Testing Chouette

`main()` sits behind `if __name__ == "__main__"`, so loading the file as a module **starts none of the 8 background threads
and leaves the running server alone.** This is the standard way to measure before/after a change.

```python
import importlib.util, sys
spec = importlib.util.spec_from_file_location("cs", "chat_server.py")   # run from the repo root
cs = importlib.util.module_from_spec(spec); sys.modules["cs"] = cs
spec.loader.exec_module(cs)
```

- `cs` holds only the names `chat_server.py` uses directly (`Handler` · `state` · `PAGE` · the 27 it imports) — re-exports were removed on 09-23.
  Read every other name from its owning module (`chouette("quota").quota`). Function bodies live in `chouette/<module>.py`.
- ⚠To test with a changed value, `cs.X = …` has no effect — patch **the module of the function that reads the value** (`f.__globals__`, e.g. `chouette.live.X = …`).

## Running

```
bash tests/run.sh                                     # all
bash tests/run.sh tests/test_quota.py                 # one or more files (run as modules; absolute paths inside the repo work too)
/usr/bin/python3 -m unittest tests.test_quota -v      # one file, same thing
```

- Loader: `load()` in `tests/_load.py` · `chouette("burn")` — runs the importlib recipe above only once.
- ⚠Tests never use live files, the clock or the network — monkeypatch the module attributes of any function that reads or writes.
  Live process probes (`ps`, `lsof`, `sysctl`, `claude`, ...) already raise `FileNotFoundError` in every test process (`tests/__init__.py`); a test of a probe fakes `subprocess` or `_ps_snap` on its module.
- Always `/usr/bin/python3` (3.9.6, what launchd runs).

## Frozen clock

```python
from tests import _clock
from tests._clock import NOW                      # 2026-01-01T00:00:00Z
with _clock.frozen(att, fl, cards):               # or @_clock.frozen(att) on a test method
    ...                                           # att.time.time() == NOW, att.datetime.now() == local time of NOW
```

- Freeze **every module that reads the clock** on the path under test (check its `import time` / `from datetime import datetime`) and build fixtures from `NOW`, never `time.time()`.
- ⚠`from time import time` holds the function itself — `frozen` cannot reach it; patch that name directly.
- ⚠Temp-file fixtures compared by mtime: `os.utime(p, (NOW, NOW))`, and stub live system reads such as `agents.boot_time`.
