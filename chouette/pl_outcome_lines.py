"""«Fixed again» line rule of `pl_outcome`: did a later fix commit F change or remove a line that commit C wrote in a file.

C's lines are counted in that file right before F and at F (`git blame` down to C); fewer at F = C's work was changed.
Answers never change for a (C, F, file), so `pl_outcome_store` keeps them in `eval/<key>/fixlines.json` as hashed ids and 0/1.
⚠Blame also prints author, subject and file name (no option hides them): the parser reads the commit id and the line
count of each entry and drops the rest at once. It never prints file contents in this form (`--incremental`).
"""
import hashlib
import re
import time

from chouette import pl_outcome_store
from chouette.memo import BoundedMemo

# ⚠Both limits are read before a pair, never inside one: a pair cut in the middle stores nothing, so one slow blame would
# repeat at every request. Worst case is the limit plus one pair (at most 3 calls, 2 of them over the last allowed one).
OL_SPAWN_MAX = 600     # git calls of one outcome(). ★2026-12-29 this repo: 484 when nothing is stored, 10-25 ms each (36 ms in the viewer at load 20: 11 requests until done)
OL_LIMIT_S = 2.0       # seconds in those calls before the rest waits for the next outcome() (the panel request is blocked)
OL_MISS_S = 600        # a pair git could not answer is not asked again for this long, so one slow file cannot stall the rest
NO_FILE = -1
_ENTRY = re.compile(r"([0-9a-f]{40}|[0-9a-f]{64}) [0-9]+ [0-9]+ ([0-9]+)")
_OL_MISS = BoundedMemo(2000)   # (repo key, row id) -> _mono() until which the pair stays unknown
_mono = time.monotonic


def any_known(answers):
    """True when any answer is True, else None (unknown) when any is None, else False. Stops at the first True."""
    miss = False
    for a in answers:
        if a:
            return True
        miss = miss or a is None
    return None if miss else False


def owned(text, sha):
    """Lines `git blame --incremental` output gives to commit `sha`. ⚠Not splitlines(): a subject may hold \\x85 or \\u2028."""
    hits = (_ENTRY.fullmatch(ln) for ln in text.split("\n"))
    return sum(int(m.group(2)) for m in hits if m and m.group(1) == sha)


class Lines(object):
    """Checker for one outcome() call. `git(args)` -> (returncode, stdout) or None, run at the top of the work folder
    (blame paths are relative to it). `cut` = the call or time limit was reached, so some pairs were not asked yet."""

    def __init__(self, git, key, limit_s=None):
        self._git, self._key = git, key
        self._limit = OL_LIMIT_S if limit_s is None else limit_s
        self._rows, self._new = pl_outcome_store.fix_lines(key), {}
        self._n, self._spent, self.cut = 0, 0.0, False

    def changed(self, c, f, path):
        """True when commit `f` left fewer of `c`'s lines in `path`, False when not, None when git did not answer."""
        rid = hashlib.sha256(("%s\0%s\0%s" % (c, f, path)).encode("utf-8", "surrogateescape")).hexdigest()[:24]
        if rid in self._rows:
            return bool(self._rows[rid])
        # ⚠a quoted or undecodable name matches no path in git: it would read as «no such file» = 0 lines
        if path[:1] == '"' or "\ufffd" in path or _mono() < _OL_MISS.get((self._key, rid), 0):
            return None
        if self._n >= OL_SPAWN_MAX or self._spent >= self._limit:
            self.cut = True   # ⚠not a miss: the pair is asked on the next call
            return None
        hit = self._pair(c, f, path)
        if hit is None:
            _OL_MISS.put((self._key, rid), _mono() + OL_MISS_S)
            return None
        self._rows[rid] = self._new[rid] = int(hit)
        return hit

    def save(self):
        if self._new:
            pl_outcome_store.add_fix_lines(self._key, self._new)
            self._new = {}

    def _pair(self, c, f, path):
        a = self._count(c, f + "^", path)
        if a == NO_FILE:
            # ⚠f's log names the file, so it is there on one side at least: f added it (nothing of c's to change), or git
            # does not find the printed name again (trailing space, U+2028, NFD) and nothing is known
            return False if self._there(f + "^", path) is False and self._there(f, path) else None
        if not a:   # unknown, or no line of c left before f
            return None if a is None else False
        b = self._count(c, f, path)
        if b == NO_FILE:
            b = 0 if self._there(f, path) is False else None
        return None if b is None else b < a

    def _count(self, c, tip, path):
        """c's lines in `path` at `tip`, NO_FILE when blame refuses (a missing file or a bad object), None = no answer."""
        # ⚠^<c>^@ (its parents), not <c>^..: a root commit has no parent and that range fails
        # ⚠ignoreRevsFile emptied: a file named there but missing makes every blame of the repo fail
        r = self._ask(["-c", "blame.ignoreRevsFile=", "blame", "--incremental", tip, "^%s^@" % c, "--", path])
        return None if r is None else owned(r[1], c) if r[0] == 0 else NO_FILE

    def _there(self, tip, path):
        """Is `path` in the tree of `tip`; None when git did not answer or the object is bad (rc 128)."""
        r = self._ask(["ls-tree", "--full-tree", "--name-only", tip, "--", path])
        return bool(r[1]) if r is not None and r[0] == 0 else None

    def _ask(self, args):
        self._n += 1
        t = _mono()
        r = self._git(args)
        self._spent += _mono() - t
        return r
