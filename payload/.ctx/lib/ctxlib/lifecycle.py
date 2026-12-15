"""`ctx close`: a thread's last step. The thread is first saved as it is, so what the close drops
is in the home's history; then it moves to `closed/<dated>` with its THREAD.md, LOG.md and
keep/, and is committed with the library; `check` lists what a close would meet.
`ctx reopen` moves it back. `ctx archive` removes closed threads, leaving a receipt each in
archive.md, and `ctx restore` brings one back into closed/ from its receipt's commit."""

import os
import shutil
import tempfile
from pathlib import Path
from typing import NamedTuple, Optional

from ctxlib import clock, gitio, index, labels, log, notes, repostate, save, threads, worktree
from ctxlib.errors import CtxError

CLOSE_SUBJECT = "ctx: close {dated}"
REOPEN_SUBJECT = "ctx: reopen {dated}"
ARCHIVE_SUBJECT = "ctx: archive {dated}"            # the dated names, joined by `, `
RESTORE_SUBJECT = "ctx: restore {dated}"
RECEIPT_KEYS = ("thread", "ticket", "created", "closed", "labels", "outcome", "notes", "commit")
OUTCOME_MAX = 120                                   # characters of the Outcome a receipt keeps
DROPPED = ("scratch", notes.FILING, "CLAUDE.md")    # what a close deletes from the thread
IGNORED_SHOWN = 5                                   # `ignored:` lines per worktree in a check


class Closed(NamedTuple):
    dated: str
    commit: str                 # the close commit; when notes were refused, the save's
    pushed_to: Optional[str]    # as save.SaveResult
    not_pushed: Optional[str]
    filed: tuple                # the slug of each draft filed
    refused: tuple              # `(note, kept or None)` for each draft refused (see notes.file)
    left: tuple                 # the worktree.State of each worktree still there
    notices: tuple = ()         # why Repo state was not updated, one line each (as save.SaveResult)


def check(home, thread_dir: Path) -> list:
    """The lines of `ctx close --check`: the Outcome, the drafts, each worktree with its
    git-ignored entries, each file under keep/ and scratch/ and the notes citing it, each
    citation with no file, then `ready` or why not. Reads only."""
    thread_dir = Path(thread_dir)
    outcome = _outcome(thread_dir)
    slugs = dict.fromkeys(d.slug for d in notes.drafts(thread_dir))
    lines = [f"thread {thread_dir.name}", f"outcome: {'written' if outcome else 'empty'}",
             f"drafts: {', '.join(slugs) or 'none'}"]
    for s in worktree.states(home, thread_dir):
        found = worktree.ignored(s.path)
        lines.append(f"worktree: {s.repo}  {s.path}  {s.branch or repostate.DETACHED}  {work(s)}  "
                     f"{len(found)} ignored")
        lines += [f"ignored: {s.repo}  {entry}" for entry in found[:IGNORED_SHOWN]]
    cited = _cited(home, thread_dir.name)
    for folder in ("keep", "scratch"):
        for rel in _files(thread_dir, folder):
            if Path(rel).name == ".gitkeep":
                continue
            line = f"file: {folder}/{rel}  {(thread_dir / folder / rel).stat().st_size} bytes"
            by = cited.get(rel) if folder == "keep" else None
            lines.append(f"{line}  cited by {', '.join(by)}" if by else line)
    kept = _files(thread_dir, "keep")
    missing = [file for file in sorted(cited) if file not in kept]
    lines += [f"missing: keep/{file}  cited by {', '.join(cited[file])}" for file in missing]
    reasons = (["Outcome is empty"] if not outcome else []) + \
              (["a cited keep file is missing"] if missing else [])
    lines.append(f"not ready: {'; '.join(reasons)}" if reasons else "ready")
    return lines


def close(home, thread_dir: Path, base: Optional[str] = None, push: bool = True,
          keep: tuple = (), drop: tuple = ()) -> Closed:
    """Under the home's lock, save the thread as it is, so each file the close drops that git
    does not ignore is in the commit before the close; then move the thread to `closed/<dated>`
    with its THREAD.md, LOG.md and keep/, and commit that with the library; then push the home
    as a save does. The save is a commit only when there is something to save.

    Refused, with nothing changed: an empty Outcome; drafts and no `base`; a `keep` path (from
    the thread directory) that is not a file under scratch/, or whose place in keep/ is taken;
    a `drop` path that is not a file under keep/; a library note citing a keep/ file the thread
    will not have; a bad `base`; a save git refuses (the pre-commit check, say). With a base
    the drafts are filed after the save; if any is refused, the rest is committed as a plain
    save and the thread stays open.

    The closed copy is built beside the thread, which is set aside only for the commit. If any
    step after the save fails, the copy goes and the thread, its drafts and the library are put
    back; the save's commit stays."""
    thread_dir = Path(thread_dir)
    dated = thread_dir.name
    closed = home.closed / dated
    with gitio.locked(home.root):
        outcome = _outcome(thread_dir)
        if not outcome:
            raise CtxError("Outcome is empty; write it in THREAD.md first")
        waiting = notes.drafts(thread_dir)
        if waiting and base is None:
            raise CtxError(f"{len(waiting)} draft(s) in {notes.FILING}/; close with --base <commit>")
        keeps = {_file_under(thread_dir, "scratch", f"--keep {given}", given) for given in keep}
        for rel in sorted(keeps):
            if os.path.lexists(thread_dir / "keep" / rel):
                raise CtxError(f"keep/{rel} already exists")
        drops = {_file_under(thread_dir, "keep", f"--drop {given}", given) for given in drop}
        kept = (set(_files(thread_dir, "keep")) - drops) | keeps
        cited = _cited(home, dated)
        for file in sorted(cited):
            if file not in kept:
                raise CtxError(f"knowledge/notes/{cited[file][0]}.md cites keep/{file}, "
                               "which this thread does not have")
        base = None if base is None else save.base_commit(home, base)

        undo, made, held, found, notices = [], None, None, (), ()
        try:
            save.commit_with_library(home, [thread_dir],
                                     save.SAVE_SUBJECT.format(dated=dated), undo)
            filed, refused = notes.file(home, thread_dir, base, undo) if base else ((), ())
            if refused:
                sha = save.commit_with_library(home, [thread_dir],
                                               save.SAVE_SUBJECT.format(dated=dated), undo)
            else:
                closed.mkdir(parents=True)
                made = closed
                shutil.copytree(thread_dir, closed, symlinks=True, dirs_exist_ok=True,
                                ignore=lambda d, names: DROPPED if d == os.fspath(thread_dir) else ())
                for rel in keeps:
                    (closed / "keep" / rel).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(thread_dir / "scratch" / rel, closed / "keep" / rel)
                for rel in drops:
                    (closed / "keep" / rel).unlink()
                found, notices = save._record_repo_state(home, closed)
                last = log.last_entry(closed)
                if last is None or not last[0].endswith(" close"):
                    log.append(closed, "close", "\n".join(outcome[:2]))
                meta, _ = threads.read_meta(closed)
                meta.update(status="closed", closed=clock.today().isoformat())
                threads.write_meta(closed, meta)
                held = Path(tempfile.mkdtemp(prefix="ctx-close-", dir=home.root / ".git")) / dated
                os.rename(thread_dir, held)
                sha = save.commit_with_library(home, [thread_dir, closed],
                                               CLOSE_SUBJECT.format(dated=dated), undo)
        except BaseException:                       # Ctrl-C too
            if held is not None:
                if held.exists():
                    os.rename(held, thread_dir)
                held.parent.rmdir()
            if made is not None:
                shutil.rmtree(made)
            save.put_back(undo)
            raise
        if held is not None:
            shutil.rmtree(held.parent)
    pushed_to, not_pushed = save.push_home(home) if push else (None, None)
    return Closed(dated, sha, pushed_to, not_pushed, filed, refused, tuple(found), notices)


def reopen(home, name: str) -> Path:
    """Under the home's lock, move the closed thread `name` (typed or dated, any letter case)
    back to `threads/`, open, with its CLAUDE.md and scratch/ again and a `reopened` log entry,
    and commit the move; its directory. Notes filed from it stay in the library.

    The open copy is built beside the closed thread, which is set aside only for the commit;
    if any step fails, the copy goes and the closed thread is put back."""
    with gitio.locked(home.root):
        found = _find(home, name)
        if found is None:
            raise CtxError(f"no closed thread {name}")
        if found[0] == "open":
            raise CtxError(f"{name} is already open")
        closed = found[1]
        thread = home.threads / closed.name
        thread.mkdir()
        held = None
        try:
            shutil.copytree(closed, thread, symlinks=True, dirs_exist_ok=True)
            meta, _ = threads.read_meta(thread)
            meta.update(status="open", closed="")
            threads.write_meta(thread, meta)
            shutil.copyfile(home.templates / "thread/CLAUDE.md", thread / "CLAUDE.md")
            (thread / "scratch").mkdir(exist_ok=True)
            (thread / "scratch/.gitkeep").touch()
            log.append(thread, "reopened")
            held = Path(tempfile.mkdtemp(prefix="ctx-reopen-", dir=home.root / ".git")) / closed.name
            os.rename(closed, held)
            gitio.commit(home.root, [closed, thread], REOPEN_SUBJECT.format(dated=closed.name),
                         sign=home.config()["sign_commits"])
        except BaseException:
            if held is not None:
                if held.exists():
                    os.rename(held, closed)
                held.parent.rmdir()
            shutil.rmtree(thread)
            raise
        shutil.rmtree(held.parent)
    return thread


def archive(home, names: list) -> list:
    """Under the home's lock, remove each closed thread `names` gives (typed or dated, any letter
    case) and append its receipt to archive.md, in one commit; `(dated, commit)` for each, the
    commit being the home's HEAD before, which holds the thread. Every name is checked before
    anything changes. If the commit is refused, the threads and archive.md are put back."""
    with gitio.locked(home.root):
        found = {}
        for name in names:
            where, path = _find(home, name) or (None, None)
            if path is None:
                raise CtxError(f"no closed thread {name}")
            if where == "open":
                raise CtxError(f"{name} is open; close it first")
            rel = f"closed/{path.name}"
            if gitio.git(home.root, "status", "--porcelain", "--", rel):
                raise CtxError(f"{rel} has uncommitted changes")
            left = worktree.paths(home, path)
            if left:
                raise CtxError(f"{path.name} still has a worktree: {left[0]}")
            found[path.name] = path
        head = gitio.git(home.root, "rev-parse", "HEAD").strip()
        lines = "".join(receipt(home, path, head) + "\n" for path in found.values())
        archive_md = home.root / "archive.md"
        old = save._read(archive_md)
        held = Path(tempfile.mkdtemp(prefix="ctx-archive-", dir=home.root / ".git"))
        try:
            with open(archive_md, "a", encoding="utf-8") as f:
                f.write(lines)
            for dated, path in found.items():
                os.rename(path, held / dated)
            gitio.commit(home.root, [archive_md, *found.values()],
                         ARCHIVE_SUBJECT.format(dated=", ".join(found)),
                         sign=home.config()["sign_commits"])
        except BaseException:                       # Ctrl-C too
            for dated, path in found.items():
                if (held / dated).exists():
                    os.rename(held / dated, path)
            save._put(archive_md, old)
            held.rmdir()
            raise
        shutil.rmtree(held)
    return [(dated, head) for dated in found]


def restore(home, name: str) -> Path:
    """Under the home's lock, bring the archived thread `name` (its dated name, any letter case)
    back into closed/ from its receipt's commit, closed today, and remove the receipt, in one
    commit; its directory. Refused, with nothing changed, when its typed name is in use or the
    commit is not here or does not hold it. If the commit is refused, everything is put back."""
    with gitio.locked(home.root):
        archive_md = home.root / "archive.md"
        old = save._read(archive_md)
        lines = (old or b"").decode("utf-8").splitlines(keepends=True)
        for i, line in enumerate(lines):
            found = parse_receipt(line.rstrip("\r\n"))
            if found is not None and found["thread"].lower() == name.lower():
                break
        else:
            raise CtxError(f"no receipt for {name} in archive.md")
        dated, sha = found["thread"], found["commit"]
        live = threads.find(home, threads.typed_name(dated))
        if live is not None:
            raise CtxError(f"{threads.typed_name(dated)} is in use by {live[1].name}")
        if not gitio.git(home.root, "rev-parse", "--verify", "-q", f"{sha}^{{commit}}", check=False):
            raise CtxError(f"restore commit {sha[:7]} is not in this repository")
        if not gitio.git(home.root, "rev-parse", "--verify", "-q", f"{sha}:closed/{dated}", check=False):
            raise CtxError(f"commit {sha[:7]} does not hold closed/{dated}")
        closed = home.closed / dated
        try:
            gitio.git(home.root, "restore", f"--source={sha}", "--", f"closed/{dated}")
            meta, _ = threads.read_meta(closed)
            meta["closed"] = clock.today().isoformat()
            threads.write_meta(closed, meta)
            archive_md.write_bytes("".join(lines[:i] + lines[i + 1:]).encode("utf-8"))
            gitio.commit(home.root, [archive_md, closed], RESTORE_SUBJECT.format(dated=dated),
                         sign=home.config()["sign_commits"])
        except BaseException:                       # Ctrl-C too
            shutil.rmtree(closed, ignore_errors=True)
            save._put(archive_md, old)
            raise
    return closed


def receipt(home, closed_dir: Path, commit: str) -> str:
    """The archive.md line for the closed thread at `closed_dir`, which `commit` holds:
    `<dated> | <ticket> | <created>..<closed> | <labels> | <outcome> | <notes> | <commit>`, where
    an empty field is `-`, labels are `type:name`, the outcome is the Outcome's first line with
    each `|` made `/`, cut at OUTCOME_MAX, and notes are the slugs of the notes it is the
    `source` of."""
    closed_dir = Path(closed_dir)
    dated = closed_dir.name
    meta, _ = threads.read_meta(closed_dir)
    names = [f"{type_}:{name}" for type_, key in labels.THREAD_KEYS.items()
             for name in labels.as_list(meta.get(key))]
    outcome = (_outcome(closed_dir) or [""])[0].replace("|", "/")[:OUTCOME_MAX]
    slugs = [path.stem for path, note in index._notes(home)
             if str(note.get("source", "")).lower() == dated.lower()]
    fields = [dated, meta.get("ticket", ""), f"{meta.get('created', '')}..{meta.get('closed', '')}",
              ", ".join(names), outcome, ", ".join(slugs), commit]
    return " | ".join(str(field) or "-" for field in fields)


def parse_receipt(line: str) -> Optional[dict]:
    """The fields of an archive.md line (see `receipt`) by RECEIPT_KEYS, `created..closed` split
    in two; None when it is not seven fields separated by ` | `."""
    fields = line.split(" | ")
    if len(fields) != 7:
        return None
    created, _, closed = fields[2].partition("..")
    return dict(zip(RECEIPT_KEYS, [fields[0], fields[1], created, closed, *fields[3:]]))


def work(state) -> str:
    """`<n> uncommitted  <m> unpushed`, or `no remote` in place of the second, for a
    worktree.State."""
    pushed = "no remote" if state.unpushed is None else f"{state.unpushed} unpushed"
    return f"{state.uncommitted} uncommitted  {pushed}"


def _find(home, name: str) -> Optional[tuple]:
    """`threads.find` for a typed or a dated name, in any letter case."""
    found = threads.find(home, name)
    if found is None and threads.DATED_RE.match(name):
        found = threads.find(home, threads.typed_name(name))
        if found is not None and found[1].name.lower() != name.lower():
            found = None
    return found


def _outcome(thread_dir: Path) -> list:
    """The lines under THREAD.md's `## Outcome` that are not blank, up to the next `## `."""
    lines = [line.strip() for line in threads.read_meta(thread_dir)[1].split("\n")]
    if "## Outcome" not in lines:
        return []
    found = []
    for line in lines[lines.index("## Outcome") + 1:]:
        if line.startswith("## "):
            break
        if line:
            found.append(line)
    return found


def _cited(home, dated: str) -> dict:
    """`{file: [slug, ...]}`: each file of keep/ that notes in the library cite as
    `thread:<dated>/keep/<file>` (the dated name in any letter case), with the citing notes."""
    cited = {}
    for path in sorted(home.notes.glob("*.md")):
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):       # ctx lint reports it
            continue
        for name, file in notes.thread_citations(text):
            if name.lower() == dated.lower():
                slugs = cited.setdefault(file, [])
                if path.stem not in slugs:
                    slugs.append(path.stem)
    return cited


def _files(thread_dir: Path, folder: str) -> list:
    """The files under the thread's `folder`, as paths relative to it, `/`-separated, sorted."""
    top = thread_dir / folder
    return sorted(p.relative_to(top).as_posix() for p in top.rglob("*") if p.is_file())


def _file_under(thread_dir: Path, folder: str, option: str, given: str) -> str:
    """`given`, a path from the thread directory, as a path relative to its `folder`, once both
    are resolved; a CtxError `<option> is not a file under <folder>/` when it is not a file
    there."""
    top = os.path.realpath(thread_dir / folder)
    path = os.path.realpath(thread_dir / given)
    if not (path.startswith(top + os.sep) and os.path.isfile(path)):
        raise CtxError(f"{option} is not a file under {folder}/")
    return Path(path).relative_to(top).as_posix()
