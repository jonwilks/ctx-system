"""Git for the home: running it, the home's lock, commits of named paths only, pushing it,
its pre-commit hook, and the name of the copy ctx keeps of a file it replaces. Also what any
repository needs: git commands that reach a network, and the remote a checkout uses."""

import fcntl
import os
import re
import shutil
import signal
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Optional, Tuple

from ctxlib import clock
from ctxlib.errors import CtxError

PUSH_TIMEOUT = 60       # seconds a push may take before it is stopped
FETCH_TIMEOUT = 120     # seconds a fetch may take
CLONE_TIMEOUT = 1800    # seconds a clone may take
LOCK_POLL = 0.05        # seconds between tries for the home's lock, when the wait is limited


class HomeBusy(CtxError):
    """The home's lock was not free within the time allowed."""


def git(root: Path, *args, check: bool = True) -> str:
    """Run `git -C <root> <args>`; its stdout exactly as printed (callers strip what they need).

    With `check`, a non-zero exit is a CtxError carrying git's message.
    """
    return _run(root, args, check=check).stdout


@contextmanager
def locked(root: Path, timeout: Optional[float] = None):
    """Hold the home's lock, an exclusive flock on `<root>/.git/ctx.lock`, for the block.

    It waits for the lock as long as it takes, or with `timeout`, that many seconds at most,
    then raises HomeBusy. Not reentrant: a second `locked` in the same process waits for ever
    (or until its timeout).
    """
    git_dir = Path(root) / ".git"
    if not git_dir.is_dir():
        raise CtxError(f"not a git repository: {root}")
    with open(git_dir / "ctx.lock", "a") as f:
        _take(f, timeout)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def _take(f, timeout: Optional[float]) -> None:
    """Take the exclusive flock on open file `f`, trying every LOCK_POLL seconds once a
    `timeout` is given."""
    if timeout is None:
        fcntl.flock(f, fcntl.LOCK_EX)
        return
    deadline = time.monotonic() + timeout
    while True:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return
        except BlockingIOError:
            left = deadline - time.monotonic()
            if left <= 0:
                raise HomeBusy(f"the home is busy: another ctx held its lock for {timeout:g}s") \
                    from None
            time.sleep(min(LOCK_POLL, left))


def cat_file(root: Path, oids: list, sizes_only: bool = False) -> dict:
    """`{oid: bytes}`, or `{oid: size}` with `sizes_only`, for each blob among `oids` (object ids),
    from one `git cat-file --batch` (`--batch-check`). An id that is no blob is left out."""
    oids = list(dict.fromkeys(oids))
    if not oids:
        return {}
    r = _run(root, ["cat-file", "--batch-check" if sizes_only else "--batch"], text=False,
             input="".join(oid + "\n" for oid in oids).encode("ascii"))
    out, pos, found = r.stdout, 0, {}
    for oid in oids:                            # one record per id, in order
        end = out.index(b"\n", pos)
        header = out[pos:end].split()           # `<oid> <type> <size>`, or `<oid> missing`
        pos = end + 1
        if len(header) != 3:
            continue
        size = int(header[2])
        data = None
        if not sizes_only:
            data = out[pos:pos + size]
            pos += size + 1                     # the content, then a line break
        if header[1] == b"blob":
            found[oid] = size if sizes_only else data
    return found


def sign_flags(sign: bool) -> list:
    """The `git commit` flags for a commit of ctx's own: none when the home's config says to
    sign (git then does as its own config says), else `--no-gpg-sign`, so a signing setup that
    asks for a passphrase or a touch never interrupts a ctx command or a hook."""
    return [] if sign else ["--no-gpg-sign"]


def commit(root: Path, paths: list, message: str, allow_empty: bool = False,
           sign: bool = False) -> Optional[str]:
    """Commit exactly `paths`, dated by `clock.now()`; the new sha, or None if nothing changed
    (always None for no paths). The commit is signed only if `sign` and git's config says so
    (see sign_flags).

    Anything else already staged stays staged and out of this commit. If the commit fails (the
    pre-commit check refuses it, say), what this call staged is unstaged again: the index
    entries under `paths` go back to what they were, whatever was staged before included. The
    files on disk are not touched.
    """
    if not paths:
        return None
    rel = [_relative(root, p) for p in paths]
    before = _index_entries(root, rel)
    git(root, "add", "--", *rel)
    try:
        if not allow_empty and not git(root, "diff", "--cached", "--name-only", "HEAD", "--", *rel):
            return None
        when = clock.now().astimezone().isoformat(timespec="seconds")
        env = dict(os.environ, GIT_AUTHOR_DATE=when, GIT_COMMITTER_DATE=when)
        flags = (["--allow-empty"] if allow_empty else []) + sign_flags(sign)
        _run(root, ["commit", "-q", "--only", *flags, "-m", message, "--", *rel], env=env)
    except CtxError:
        _put_back(root, before, _index_entries(root, rel))
        raise
    return git(root, "rev-parse", "HEAD").strip()


def _index_entries(root: Path, rel: list) -> dict:
    """`{path: [record, ...]}` for the index entries under `rel`; a record is a line of
    `git ls-files -s`, `<mode> <oid> <stage>\t<path>`."""
    entries = {}
    for record in git(root, "ls-files", "-s", "-z", "--", *rel).split("\0"):
        if record:
            entries.setdefault(record.partition("\t")[2], []).append(record)
    return entries


def _put_back(root: Path, before: dict, after: dict) -> None:
    """Make the index entries that differ between `after` and `before` what `before` had: each
    such path is removed (mode 0), then its old records, if any, go back in."""
    changed = sorted(p for p in before.keys() | after.keys() if before.get(p) != after.get(p))
    if not changed:
        return
    oid = (before.get(changed[0]) or after[changed[0]])[0].split()[1]
    records = []
    for path in changed:
        records.append(f"0 {'0' * len(oid)}\t{path}")
        records.extend(before.get(path, []))
    _run(root, ["update-index", "-z", "--index-info"], input="".join(r + "\0" for r in records))


def push(root: Path, remote: str, timeout: Optional[float] = None) -> Optional[str]:
    """`git push -u <remote> HEAD`, through `net`: None once pushed, else why not. Stopped after
    `timeout` seconds, PUSH_TIMEOUT by default."""
    return net(root, ["push", "-q", "-u", remote, "HEAD"],
               PUSH_TIMEOUT if timeout is None else timeout)


def net(root: Path, args: list, timeout: float) -> Optional[str]:
    """`git -C <root> <args>`, for a command that may reach a network (clone, fetch, push).
    None when it succeeds; else the first line of git's error, past the `To <url>` heading of
    a push's list of refs, with runs of spaces made one; or `timed out after <n>s`.

    It never waits for anyone: git may not prompt (GIT_TERMINAL_PROMPT=0), stdin is /dev/null,
    and it runs in a session of its own, with no terminal for ssh to ask a passphrase on.
    After `timeout` seconds it is stopped, with everything it started.
    """
    with subprocess.Popen(["git", "-C", str(root), *args],
                          stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          text=True, env=dict(os.environ, GIT_TERMINAL_PROMPT="0"),
                          start_new_session=True) as p:
        try:
            _, err = p.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            return f"timed out after {timeout:g}s"
        finally:
            if p.returncode is None:            # timed out, or interrupted: stop its whole group
                try:
                    os.killpg(p.pid, signal.SIGKILL)
                except OSError:
                    pass
                p.wait()
    if p.returncode == 0:
        return None
    for line in err.splitlines():
        line = " ".join(line.split())
        if line and not line.startswith("To "):
            return line
    return f"git {args[0]} exited with status {p.returncode}"


def remote_of(path: Path) -> tuple:
    """`(name, url)` of the repository's `origin`, else of its only remote, the URL as its
    config gives it (`git config`, so no insteadOf rule rewrites it); `("", "")` when there is
    none to pick. Takes no lock."""
    names = git(path, "--no-optional-locks", "remote", check=False).split()
    if "origin" in names:
        name = "origin"
    elif len(names) == 1:
        name = names[0]
    else:
        return "", ""
    return name, git(path, "--no-optional-locks", "config", "--get", f"remote.{name}.url",
                     check=False).strip()


# The hook install_precommit writes, for any home: one whose home has moved is still ctx's.
CTX_PRECOMMIT = re.compile(r"#!/bin/sh\nexec '((?:[^']|'\\'')*/\.ctx/hooks/pre-commit)'\n")


def precommit_target(text: str) -> Optional[str]:
    """The check a pre-commit hook of ctx's runs (the path install_precommit wrote into it);
    None when `text` is not such a hook."""
    m = CTX_PRECOMMIT.fullmatch(text)
    return m.group(1).replace("'\\''", "'") if m else None


def install_precommit(root: Path, dry_run: bool = False) -> Tuple[bool, Optional[Path]]:
    """Make `.git/hooks/pre-commit` run the home's check, `<root>/.ctx/hooks/pre-commit`.

    Whether the hook changed, and where a hook that was there and was not ctx's (written by
    this function, for this home or another place it lived) was copied first. With `dry_run`
    nothing is written: the answer is what would happen. A hook that is a symlink is replaced,
    never written through; its copy is the symlink.
    """
    root = Path(root).absolute()
    hook = root / ".git" / "hooks" / "pre-commit"
    text = f"#!/bin/sh\nexec {sh_quote(str(root / '.ctx' / 'hooks' / 'pre-commit'))}\n"
    present = os.path.lexists(hook)
    current = None
    if present and not hook.is_symlink():
        try:
            current = hook.read_text(encoding="utf-8")
            if current == text and hook.stat().st_mode & 0o777 == 0o755:
                return False, None
        except (OSError, UnicodeDecodeError):
            current = None
    backup = None
    if present and (current is None or not CTX_PRECOMMIT.fullmatch(current)):
        backup = backup_path(hook)
    if dry_run:
        return True, backup
    new = hook.with_name("pre-commit.ctx-new")
    try:
        hook.parent.mkdir(parents=True, exist_ok=True)
        if backup is not None:
            shutil.copy2(hook, backup, follow_symlinks=False)
        new.write_text(text, encoding="utf-8")
        new.chmod(0o755)
        os.replace(new, hook)
    except OSError as e:
        raise CtxError(f"cannot install {hook}: {e.strerror or e}") from None
    return True, backup


def hooks_path(root: Path) -> Optional[str]:
    """`core.hooksPath` as git reads it for the home, from any level of its config; None when it
    is not set. While it is set, git runs the hooks there, never the home's pre-commit check."""
    r = _run(root, ["config", "--get", "core.hooksPath"], check=False)
    if r.returncode == 1:                       # not set
        return None
    if r.returncode != 0:
        raise CtxError(f"git config failed: {(r.stderr or r.stdout).strip()}")
    return r.stdout.rstrip("\n")


def backup_path(path: Path) -> Path:
    """Where a copy of `path` is kept before ctx changes it: `<path>.ctx-backup-<YYYYMMDD-HHMMSS>`
    by `clock.now()`, with `-2`, `-3`, ... added while that name is taken."""
    base = f"{path.name}.ctx-backup-{clock.now():%Y%m%d-%H%M%S}"
    candidate, n = path.with_name(base), 2
    while os.path.lexists(candidate):
        candidate, n = path.with_name(f"{base}-{n}"), n + 1
    return candidate


def sh_quote(text: str) -> str:
    """`text` as one single-quoted sh word."""
    return "'" + text.replace("'", "'\\''") + "'"


def _run(root: Path, args, check: bool = True, env: Optional[dict] = None, text: bool = True,
         input=None) -> subprocess.CompletedProcess:
    r = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=text, env=env,
                       input=input)
    if check and r.returncode != 0:
        message = r.stderr or r.stdout
        if isinstance(message, bytes):
            message = message.decode("utf-8", "replace")
        raise CtxError(f"git {args[0]} failed: {message.strip()}")
    return r


def _relative(root: Path, path) -> str:
    """`path` relative to the root when it is spelled under it, so git need not compare spellings."""
    try:
        return str(Path(path).relative_to(root))
    except ValueError:
        return str(path)
