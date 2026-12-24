"""Record store of the template preview (`structure_preview`): one JSON file per (root, rel) under DATA_DIR/tplmock.
rel "" = the project's stylesheet picks. Owns `STORE_DIR`, `MOCK_MAX`."""
import hashlib
import json
import os
import stat
import tempfile
import time
from chouette.config import DATA_DIR

STORE_DIR = os.path.join(DATA_DIR, "tplmock")
MOCK_MAX = 64 * 1024           # serialised mock bytes (POST body cap adds 4096 for path/file)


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
