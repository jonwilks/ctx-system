"""Threads: their names, finding one, opening one, and the frontmatter of THREAD.md."""

import re
from datetime import date
from pathlib import Path
from typing import Optional

from ctxlib import clock, frontmatter, gitio, log
from ctxlib.errors import CtxError
from ctxlib.home import Home

NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]*")
NAME_MAX = 60
TICKET_RE = re.compile(r"([A-Z][A-Z0-9]+-[0-9]+)(?=-|\Z)")
DATED_RE = re.compile(r"[0-9]{2}-[0-9]{2}-[0-9]{2}-.")


class Closed(CtxError):
    """The thread is closed: its dated name and the day it closed."""

    def __init__(self, dated: str, closed_on: str):
        super().__init__(f"{dated} is closed")
        self.dated, self.closed_on = dated, closed_on


def ticket_of(name: str) -> str:
    """The Jira-style key a name starts with (`PAY-1432` in `PAY-1432-retry-queue`), else ""."""
    m = TICKET_RE.match(name)
    return m.group(1) if m else ""


def dated_name(name: str, day: date) -> str:
    return day.strftime("%y-%m-%d-") + name


def typed_name(dated: str) -> str:
    return dated[9:]


def find(home: Home, typed: str) -> Optional[tuple]:
    """`("open" | "closed", path)` of the thread with this typed name, ignoring case; else None."""
    want = typed.lower()
    for state, parent in (("open", home.threads), ("closed", home.closed)):
        if not parent.is_dir():
            continue
        for d in sorted(parent.iterdir()):
            if DATED_RE.match(d.name) and d.is_dir() and typed_name(d.name).lower() == want:
                return state, d
    return None


def open_thread(home: Home, name: str) -> tuple:
    """`(dated, path, created)`: resume the open thread called `name`, or make and commit a new one.
    A closed thread of that name is a Closed.

    If the commit fails, the new directory stays and the error says why; resuming a thread
    whose THREAD.md is not in HEAD makes that `ctx: open` commit first.
    """
    if not NAME_RE.fullmatch(name) or len(name) > NAME_MAX:
        raise CtxError(f"invalid thread name: {name}")
    from ctxlib.cli import SUBCOMMANDS  # cli imports this module
    if name.lower() in SUBCOMMANDS:
        raise CtxError(f"'{name}' is a ctx command")
    with gitio.locked(home.root):
        found = find(home, name)
        if found and found[0] == "closed":
            raise Closed(found[1].name, read_meta(found[1])[0].get("closed", ""))
        if found:
            path = found[1]
            if not _committed(home, path):      # its `ctx: open` commit failed: retry it first
                _commit_open(home, path)
            return path.name, path, False
        now = clock.now()
        dated = dated_name(name, now.date())
        if dated.lower() in archived_names(home):
            raise CtxError(f"{dated} is in archive.md; pick another name")
        path = home.threads / dated
        _create(home, path, dated, name, now)
        _commit_open(home, path)
        return dated, path, True


def read_meta(thread_dir: Path) -> tuple:
    """`(meta, body)` of the thread's THREAD.md. A file without frontmatter is unreadable."""
    path = Path(thread_dir) / "THREAD.md"
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        raise CtxError(f"cannot read {path}: {getattr(e, 'strerror', None) or e}") from None
    try:
        meta, body = frontmatter.parse(text)
    except frontmatter.FrontmatterError as e:
        raise CtxError(f"{path}: {e}") from None
    if not meta:
        raise CtxError(f"{path} has no frontmatter")
    return meta, body


def write_meta(thread_dir: Path, meta: dict) -> None:
    """Replace THREAD.md's frontmatter with `meta`, keeping its body. Refuses an unreadable file."""
    _, body = read_meta(thread_dir)
    text = frontmatter.dump(meta, body)
    (Path(thread_dir) / "THREAD.md").write_text(text, encoding="utf-8")


def archived_names(home: Home) -> set:
    """The dated names archive.md's receipts (`<dated> | ...`) give, in lower case."""
    archive = home.root / "archive.md"
    if not archive.exists():
        return set()
    return receipt_names(archive.read_text(encoding="utf-8"))


def receipt_names(text: str) -> set:
    """The dated names, in lower case, that the receipts in archive.md's text give."""
    return {line.split("|", 1)[0].strip().lower() for line in text.splitlines() if line.strip()}


def _committed(home: Home, path: Path) -> bool:
    """Whether the thread's THREAD.md is in HEAD."""
    rel = (path / "THREAD.md").relative_to(home.root).as_posix()
    return bool(gitio.git(home.root, "rev-parse", "--verify", "-q", f"HEAD:{rel}", check=False).strip())


def _commit_open(home: Home, path: Path) -> None:
    """The thread's `ctx: open` commit. If it fails the directory stays; the next open retries."""
    from ctxlib.save import OPEN_SUBJECT  # save imports this module, through index and labels
    try:
        gitio.commit(home.root, [path], OPEN_SUBJECT.format(dated=path.name),
                     sign=home.config()["sign_commits"])
    except CtxError as e:
        raise CtxError(f"{path.name} is not committed: {e}") from None


def _create(home: Home, path: Path, dated: str, name: str, now) -> None:
    """The thread directory from the templates. Everything is rendered before anything is written."""
    templates = home.templates / "thread"
    claude = (templates / "CLAUDE.md").read_text(encoding="utf-8")
    meta, body = frontmatter.parse(_fill(templates / "THREAD.md", thread=dated, ticket=ticket_of(name),
                                         created=now.strftime("%Y-%m-%d")))
    thread = frontmatter.dump(meta, body)       # canonical form: `ticket:`, not `ticket: `
    timeline = _fill(templates / "LOG.md", thread=dated)
    path.mkdir()
    for sub in ("keep", "scratch"):
        (path / sub).mkdir()
        (path / sub / ".gitkeep").touch()       # git keeps no empty directory
    (path / "CLAUDE.md").write_text(claude, encoding="utf-8")
    (path / "THREAD.md").write_text(thread, encoding="utf-8")
    (path / "LOG.md").write_text(timeline, encoding="utf-8")
    log.append(path, "created")


def _fill(template: Path, **values) -> str:
    text = template.read_text(encoding="utf-8")
    for key, value in values.items():
        text = text.replace("{" + key + "}", value)
    return text
