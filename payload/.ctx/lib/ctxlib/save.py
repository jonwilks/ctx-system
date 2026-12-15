"""`ctx save`: commit a thread together with the library, then push the home to its remote;
at a checkpoint, first record the thread's worktrees in THREAD.md's Repo state; with a base,
first file the thread's note drafts into the library. Also the session-end hook's commit, of
the thread alone."""

import os
from pathlib import Path
from typing import NamedTuple, Optional

from ctxlib import gitio, index, notes, repostate, worktree
from ctxlib.errors import CtxError

# Commit subjects. `ctx brief` finds a thread's last checkpoint, or the commit that created it,
# by these.
SAVE_SUBJECT = "ctx: save {dated}"
CHECKPOINT_SUBJECT = "ctx: checkpoint {dated}"
OPEN_SUBJECT = "ctx: open {dated}"
NOT_UPDATED = "Repo state not updated"     # how a checkpoint's notices start


class SaveResult(NamedTuple):
    commit: Optional[str]       # the new commit; None when there was nothing to save
    pushed_to: Optional[str]    # the remote it was pushed to
    not_pushed: Optional[str]   # why the push failed: the first line of git's error
    code: tuple = ()            # at a checkpoint, the worktree.State of each worktree with
                                # uncommitted or unpushed work
    notices: tuple = ()         # at a checkpoint, why Repo state was not updated: one line each;
                                # without a base, the drafts left in filing/
    refused: tuple = ()         # with a base, `(note, kept or None)` for each draft refused;
                                # both relative to the home, kept None for a removal
    filed: tuple = ()           # with a base, the slug of each draft filed


def save(home, thread_dir: Path, checkpoint: bool = False, push: bool = True,
         lock_timeout: Optional[float] = None, base: Optional[str] = None) -> SaveResult:
    """Under the home's lock, rebuild the index, then commit the thread directory, `knowledge`,
    `CLAUDE.md` and `archive.md`, and nothing else; a checkpoint commits even when nothing
    changed. Then, with the lock released so a slow push holds up no other ctx, push to the
    home's remote if `push`, it has one, and there is something to push: the new commit, or
    commits its remote lacks (an archive's, say).

    A checkpoint first writes the thread's worktrees into THREAD.md's Repo state, and names in
    `code` those with work not pushed; when it cannot, `notices` says why and the save goes on
    (see `_record_repo_state`). ctx never commits or pushes their code. A plain save leaves
    the section alone.

    With a `base`, before anything else: a base that is not HEAD or an ancestor of it is a
    CtxError, with nothing done. Then the thread's drafts are filed (notes.file), and `filed`
    and `refused` say how; the kept drafts are saved with the thread. A save that then fails
    puts back every file filing and the index rebuild changed, so the drafts are in filing/
    again. Without a base the drafts stay in filing/ and `notices` names them.

    A commit git refuses (the pre-commit check, say) is a CtxError naming git's complaints,
    with nothing committed and nothing left staged. A failed or timed-out push is no error: the
    commit stays and `not_pushed` says why. With `lock_timeout`, a lock not free within that
    many seconds is gitio.HomeBusy, with nothing done.
    """
    subject = (CHECKPOINT_SUBJECT if checkpoint else SAVE_SUBJECT).format(dated=thread_dir.name)
    with gitio.locked(home.root, timeout=lock_timeout):
        undo = []                           # `(path, bytes or None)` of each file changed so far
        try:
            filed, refused = notes.file(home, thread_dir, base_commit(home, base), undo) \
                if base is not None else ((), ())
            found, notices = _record_repo_state(home, thread_dir) if checkpoint else ((), ())
            waiting = notes.drafts(thread_dir) if base is None else []
            if waiting:
                notices += (f"not filed: {', '.join(d.slug for d in waiting)} "
                            f"(drafts in {notes.FILING}/)",)
            sha = commit_with_library(home, [thread_dir], subject, undo, allow_empty=checkpoint)
        except BaseException:                       # Ctrl-C too
            put_back(undo)
            raise
    code = tuple(s for s in found if s.uncommitted > 0 or (s.unpushed or 0) > 0)
    from ctxlib.status import unpushed      # status imports brief, which imports this module
    pushed_to, not_pushed = push_home(home) if push and (sha or unpushed(home)) else (None, None)
    return SaveResult(sha, pushed_to, not_pushed, code, notices, refused, filed)


def commit_with_library(home, thread_dirs: list, subject: str, undo: list,
                        allow_empty: bool = False) -> Optional[str]:
    """Rebuild the index, first adding `(path, bytes or None)` to `undo` for each file it
    changes, then commit the thread directories `thread_dirs`, `knowledge`, `CLAUDE.md` and
    `archive.md`, and nothing else (see `_commit`); the new commit, or None when nothing
    changed. Called under the home's lock."""
    undo += [(path, _read(path)) for path in index.pending(home)]
    index.write_all(home)
    paths = [*thread_dirs, home.knowledge, home.root / "CLAUDE.md", home.root / "archive.md"]
    return _commit(home, paths, subject, allow_empty=allow_empty, sign=home.config()["sign_commits"])


def put_back(undo: list) -> None:
    """Make each file `undo` records what it was, the last change first."""
    for path, data in reversed(undo):
        _put(path, data)


def push_home(home) -> tuple:
    """`(pushed_to, not_pushed)`: push the home to its remote, if it has one (see `_remote`);
    `(None, None)` when it has none."""
    remote = _remote(home.root)
    if remote is None:
        return None, None
    error = gitio.push(home.root, remote)
    return (None if error else remote), error


def base_commit(home, text: str) -> str:
    """The full sha of the commit `text` names, which must be the home's HEAD or an ancestor
    of it; else a CtxError."""
    error = CtxError(f"--base {text} is not a commit in this home's history")
    if not text or text.startswith("-"):    # git would take it for an option
        raise error
    sha = gitio.git(home.root, "rev-parse", "--verify", "--quiet", f"{text}^{{commit}}",
                    check=False).strip()
    if not sha or gitio.git(home.root, "merge-base", sha, "HEAD", check=False).strip() != sha:
        raise error
    return sha


def _read(path: Path) -> Optional[bytes]:
    """The bytes of the file at `path`; None when there is none."""
    return path.read_bytes() if os.path.lexists(path) else None


def _put(path: Path, data: Optional[bytes]) -> None:
    """Make `path` a file holding `data`, or remove it when `data` is None."""
    if os.path.lexists(path):
        path.unlink()
    if data is not None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


def save_thread(home, thread_dir: Path, lock_timeout: Optional[float] = None) -> Optional[str]:
    """The session-end commit: under the home's lock, commit the thread directory and nothing
    else, with no index rebuild and no push; the new commit, or None when nothing changed.

    The library, the contract and archive.md wait for an explicit `ctx save`, so a note another
    thread is writing never lands in this thread's commit, and one that is broken never blocks
    it. Failures are as for `save`.
    """
    subject = SAVE_SUBJECT.format(dated=thread_dir.name)
    sign = home.config()["sign_commits"]
    with gitio.locked(home.root, timeout=lock_timeout):
        return _commit(home, [thread_dir], subject, allow_empty=False, sign=sign)


def _record_repo_state(home, thread_dir: Path) -> tuple:
    """`(found, notices)`: write each of the thread's worktrees into THREAD.md's Repo state;
    `found`, the State of each worktree read.

    It never stops the save. Each worktree is read on its own, so one git cannot read still
    leaves the others in `found`. When the worktrees cannot be listed, any one cannot be read,
    or THREAD.md cannot be written, the section is left as it was and `notices` has one line
    per cause: `Repo state not updated: <path> could not be read (<reason>)`, or
    `Repo state not updated: <reason>`."""
    try:
        paths = worktree.paths(home, thread_dir)
    except (CtxError, OSError) as e:
        return (), (f"{NOT_UPDATED}: {_one_line(e)}",)
    found, notices = [], []
    for path in paths:
        try:
            found.append(worktree.state(path))
        except worktree.Unreadable as e:
            notices.append(f"{NOT_UPDATED}: {path} could not be read ({e.reason})")
        except (CtxError, OSError) as e:
            notices.append(f"{NOT_UPDATED}: {path} could not be read ({_one_line(e)})")
    if not notices:
        try:
            repostate.write(thread_dir, found)
        except (CtxError, OSError) as e:
            notices.append(f"{NOT_UPDATED}: {_one_line(e)}")
    return tuple(found), tuple(notices)


def _one_line(e: Exception) -> str:
    """What went wrong, on one line."""
    return " ".join((getattr(e, "strerror", None) or str(e)).split())


def _commit(home, paths: list, subject: str, allow_empty: bool, sign: bool) -> Optional[str]:
    """gitio.commit of those of `paths` git can take; a refused commit is a CtxError
    `nothing saved: <git's complaints>`."""
    try:
        return gitio.commit(home.root, _known(home.root, paths), subject, allow_empty=allow_empty,
                            sign=sign)
    except CtxError as e:
        complaints = [line for line in str(e).splitlines() if line.strip()]
        raise CtxError("nothing saved: " + "; ".join(complaints)) from None


def _remote(root: Path) -> Optional[str]:
    """The remote to push to: `origin`, else the only one; None when there is none to pick."""
    return gitio.remote_of(root)[0] or None


def _known(root: Path, paths: list) -> list:
    """The paths that exist, or that git tracks (their deletion is committed); git refuses
    a path that is neither, such as an archive.md whose deletion was already committed."""
    return [p for p in paths
            if os.path.lexists(p) or gitio.git(root, "ls-files", "--", p.relative_to(root).as_posix())]
