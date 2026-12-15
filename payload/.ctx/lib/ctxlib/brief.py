"""`ctx brief`: what an agent needs at the start of a session in a thread, as text.

The brief reads only. It writes no file, and asks git only what takes no lock: never
`git diff <commit>`, which rewrites `.git/index` (taking its lock) when it finds a file whose
timestamps changed but whose content did not.
"""

import os
import re
from datetime import datetime
from pathlib import Path
from typing import NamedTuple, Optional

from ctxlib import (clock, frontmatter, gitio, hooklog, index, labels, log, notes, repostate,
                    threads, worktree)
from ctxlib.errors import CtxError
from ctxlib.home import DEFAULTS
from ctxlib.save import CHECKPOINT_SUBJECT, OPEN_SUBJECT

READ_FIRST = ("CLAUDE.md", "AGENTS.md", ".claude/CLAUDE.md")   # in a checkout; the first found
SIBLINGS_MAX = 5
CHANGED_MAX = 20            # paths listed under "Changed since"; the rest are counted
# Claude Code swaps hook output over 10,000 characters for a file path and a preview (fact F4),
# so the brief never passes this, whatever brief_max_chars says.
HARD_MAX = 9500
CUT_LINE = "(brief cut to fit; read the pages listed above)"
COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
NO_LABELS = "This thread has no labels yet. Add them with: ctx label add <type>:<name>"


class Section(NamedTuple):
    """One label's library section, in parts, so the brief can shorten it."""
    head: list      # `## Library: ...` and `Page: ...`; or the one MISSING or INVALID line
    curated: list   # the page's own lines
    notes: list     # its generated note lines, paths made absolute


def is_new(thread_dir: Path) -> bool:
    """Whether the thread's Goal is empty once whitespace and HTML comments are removed.
    A CtxError when THREAD.md cannot be read."""
    _, body = threads.read_meta(thread_dir)
    return not _goal(body)


def last_checkpoint(home, dated: str) -> Optional[tuple]:
    """`(sha, datetime)` of the newest commit whose subject is exactly the thread's checkpoint
    subject, else None. The time is local and naive, as `clock.now()` gives it."""
    return _newest(home, CHECKPOINT_SUBJECT.format(dated=dated))


def changed_since(home, thread_dir: Path, sha: Optional[str]) -> list:
    """The thread's paths, relative to it and sorted, that differ from commit `sha`: what
    commits since then changed, plus what `git status` shows (uncommitted and untracked).
    With no `sha` (the thread was never committed), every file in it. A CtxError if git fails."""
    rel = Path(thread_dir).relative_to(home.root).as_posix()
    if sha is None:
        paths = _split(gitio.git(home.root, "ls-files", "-z", "--cached", "--others",
                                 "--exclude-standard", "--", rel))
    else:
        paths = _split(gitio.git(home.root, "diff", "--name-only", "--no-renames", "-z",
                                 sha, "HEAD", "--", rel))
        status = gitio.git(home.root, "--no-optional-locks", "status", "--porcelain", "-z",
                           "--no-renames", "--untracked-files=all", "--", rel)
        paths += [entry[3:] for entry in _split(status)]        # `XY <path>`
    prefix = rel + "/"
    return sorted({p[len(prefix):] if p.startswith(prefix) else p for p in paths})


def render(home, cwd: Path) -> str:
    """The brief for the thread `cwd` belongs to, in it or in one of its worktrees
    (Home.thread_for); "" when it belongs to none of this home's threads.

    Never raises for a damaged thread, and changes no file. When THREAD.md or the config cannot
    be read, the brief is its first two lines and one line saying what is wrong.

    The library sections come in the order repos, domains, kind, and each note is listed once,
    under the first section that shows it; a later section says how many it left out.
    Past `brief_max_chars` (or HARD_MAX, if lower) the sections' note lines become a count one
    section at a time, the last first, so the broadest list goes before the most specific.
    With every section a count the limit is HARD_MAX; still past it, each section becomes its
    `Page:` line; still past it, the text is cut (see `_cut`). The header block, and a new
    thread's Setup, come first and so survive.
    """
    thread = home.thread_for(cwd)
    if thread is None:
        return ""
    head = [f"# ctx brief: {thread.name}", f"Today: {clock.today().isoformat()}"]
    try:
        meta, body = threads.read_meta(thread)
    except CtxError as e:
        return _text([head + [f"THREAD.md could not be read: {e}. Fix its frontmatter, then run ctx brief."]])
    try:
        cfg = home.config()
    except CtxError as e:
        return _text([head + [f"The config could not be read: {e}. Fix it, then run ctx brief."]])

    mine = _labels_of(meta)
    new = not _goal(body)
    ticket = labels.as_text(meta.get("ticket"))
    if ticket:
        head.append(f"Ticket: {ticket}{_ticket_link(cfg, ticket)}")
    head.append(f"Thread: {thread}")
    top = [head]
    if new:
        top.append(["## Setup", *_lines(home.templates / "brief-setup.md")])
    if new or not mine:
        top.append(_labels_available(home, reminder=not new))

    sections = [_library(home, type_, name) for type_, name in mine]
    valid = [(type_, name) for type_, name in mine if _valid(name)]
    rest = []
    repos = [name for type_, name in valid if type_ == "repo"]
    if repos:
        rest.append(_repos(home, thread, repos, repostate.read(body)))
    rest.append(_resume(home, thread))
    siblings = _siblings(home, thread, valid)
    if siblings:
        rest.append(siblings)

    budget = min(_budget(cfg), HARD_MAX)
    for counted in range(len(sections) + 1):
        text = _text(top + _shown(sections, counted) + rest)
        if len(text) <= (budget if counted < len(sections) else HARD_MAX):
            return text
    text = _text(top + [s.head[-1:] for s in sections] + rest)   # the `Page:` line alone
    return text if len(text) <= HARD_MAX else _cut(text)


def _goal(body: str) -> str:
    """The text between `## Goal` and the next `## ` line, without HTML comments, stripped;
    "" when there is no Goal heading."""
    lines = body.split("\n")
    for i, line in enumerate(lines):
        if line.rstrip() == "## Goal":
            goal = []
            for line in lines[i + 1:]:
                if line.startswith("## "):
                    break
                goal.append(line)
            return COMMENT_RE.sub("", "\n".join(goal)).strip()
    return ""


def _labels_of(meta: dict) -> list:
    """`(type, name)` of each label THREAD.md gives: repos, then domains, then the kind.
    Read leniently, so a value of the wrong shape still counts (`ctx lint` reports it)."""
    found = []
    for type_, key in labels.THREAD_KEYS.items():
        for name in labels.as_list(meta.get(key)):
            if (type_, name) not in found:
                found.append((type_, name))
    return found


def _ticket_link(cfg: dict, ticket: str) -> str:
    """` <url>` from the `ticket_url` pattern, its `{key}` replaced by the ticket; "" when unset."""
    url = cfg.get("ticket_url")
    if not isinstance(url, str) or not url:
        return ""
    return " " + (url.replace("{key}", ticket) if "{key}" in url else url + ticket)


def _labels_available(home, reminder: bool) -> list:
    path = home.knowledge / "INDEX.md"
    try:
        found = path.read_text(encoding="utf-8").splitlines()[2:]    # past its two header lines
    except (OSError, UnicodeDecodeError) as e:
        found = [f"{path} could not be read: {_reason(e)}. Run ctx index."]
    return ["## Labels available", *found, *([NO_LABELS] if reminder else [])]


def _library(home, type_: str, name: str) -> Section:
    """The library section for one label. A name `ctx label` would refuse (`../x`, `/etc/x`)
    is reported and nothing is read for it, so no path outside knowledge/ is ever opened."""
    if not _valid(name):
        return Section([f"INVALID label {type_}:{name} in THREAD.md"], [], [])
    path = labels.page_path(home, type_, name)
    if not path.is_file():
        return Section([f"MISSING entry page for {type_}:{name} (expected {path})"], [], [])
    head = [f"## Library: {type_} {name}", f"Page: {path}"]
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        return Section(head, [f"The page could not be read: {_reason(e)}"], [])
    try:
        _, body = frontmatter.parse(text)
    except frontmatter.FrontmatterError:
        body = text                                 # shown as it is; `ctx lint` reports the page
    listed = ""
    start = body.find(index.NOTES_START)
    end = body.find(index.NOTES_END, start) if start >= 0 else -1
    if end >= 0:
        listed = body[start + len(index.NOTES_START):end]
        body = body[:start] + body[end + len(index.NOTES_END):]
    curated = [line.rstrip() for line in COMMENT_RE.sub("", body).splitlines() if line.strip()]
    if curated and curated[0].startswith("# "):     # the page's own heading
        curated = curated[1:]
    notes = [_absolute_note(home, line.strip()) for line in listed.splitlines() if line.strip()]
    return Section(head, curated, notes)


def _valid(name: str) -> bool:
    """Whether `name` is one `ctx label` accepts."""
    return bool(labels.NAME_RE.fullmatch(name))


def _absolute_note(home, line: str) -> str:
    """A generated note line, `- <title> | <summary> | <path>`, with its path made absolute."""
    rest, sep, path = line.rpartition(" | ")
    if not sep or not path or Path(path).is_absolute():
        return line
    return f"{rest} | {home.root / path}"


def _shown(sections: list, counted: int) -> list:
    """Each section's lines, the last `counted` sections with their note lines as a count.
    A note line whose path an earlier section showed is left out, and the section ends with
    how many it left out."""
    blocks, seen = [], set()
    for i, s in enumerate(sections):
        if i >= len(sections) - counted:
            blocks.append(s.head + s.curated + _note_count(s.notes))
            continue
        fresh = [line for line in s.notes if _note_path(line) not in seen]
        left_out = len(s.notes) - len(fresh)
        blocks.append(s.head + s.curated + fresh + ([f"({left_out} listed above)"] if left_out else []))
        seen.update(_note_path(line) for line in s.notes)
    return blocks


def _note_path(line: str) -> str:
    """The path at the end of a note line; the whole line when it has none."""
    return line.rpartition(" | ")[2]


def _note_count(notes: list) -> list:
    return [f"({len(notes)} notes; read the page for the list)"] if notes else []


def _repos(home, thread: Path, names: list, recorded: dict) -> list:
    """Each repo's main checkout, its instruction file, and the thread's worktree of it
    compared with what Repo state (`recorded`, from repostate.read) has."""
    lines = ["## Repos"]
    for name in names:
        path = home.repo_path(name)
        if not (path.is_absolute() and path.is_dir()):
            lines.append(f"- {name}: main checkout {path} (not on this machine yet)")
        else:
            lines.append(f"- {name}: main checkout {path} (never edit it; use a worktree)")
            for rel in READ_FIRST:
                if (path / rel).is_file():
                    lines.append(f"  Read first: {path / rel}")
                    break
        lines.append(_worktree(home, thread, name, recorded.get(name)))
    return lines


def _worktree(home, thread: Path, repo: str, recorded: Optional[repostate.Recorded]) -> str:
    """The thread's worktree of `repo`: where it is, its branch and head, and whether it has
    moved since the checkpoint; or how to make it. Read with no lock taken."""
    try:
        path = worktree.path_for(home, thread.name, repo)
    except CtxError:                        # no usable worktrees_root: `ctx worktree add` says why
        path = None
    if path is not None and os.path.lexists(path / ".git"):
        try:
            now = worktree.state(path)
        except worktree.Unreadable as e:
            return f"  Worktree: {path} could not be read ({e.reason})"
        except (CtxError, OSError) as e:
            return f"  Worktree: {path} could not be read ({' '.join(_reason(e).split())})"
        line = f"  Worktree: {path} on {_at(now.branch, now.head)}, "
        if recorded is None:
            line += "not checkpointed yet"
        elif now.branch == recorded.branch and now.head.startswith(recorded.head):
            line += "as at the checkpoint"
        else:
            line += f"moved since the checkpoint (was {_at(recorded.branch, recorded.head)})"
        return line + (f", {now.uncommitted} uncommitted" if now.uncommitted else "")
    if recorded is not None:
        where = "on remote" if recorded.on_remote else "local only"
        return (f"  Worktree: none here. Repo state has {_at(recorded.branch, recorded.head)} "
                f"({where}); to bring it back run: ctx worktree add {repo}")
    return f"  Worktree: none. Before changing code run: ctx worktree add {repo}"


def _at(branch: str, head: str) -> str:
    """`<branch> @ <seven characters of head>`."""
    return f"{branch or repostate.DETACHED} @ {head[:7]}"


def _resume(home, thread: Path) -> list:
    checkpoint = last_checkpoint(home, thread.name)
    lines = ["## Resume", "Last checkpoint: " + (f"{checkpoint[1]:%Y-%m-%d %H:%M}" if checkpoint else "none")]
    lines += _last_entry(thread)
    base = checkpoint or _newest(home, OPEN_SUBJECT.format(dated=thread.name))
    try:
        changed = changed_since(home, thread, base[0] if base else None)
    except CtxError as e:
        lines.append(f"Changed since: unknown ({e})")
    else:
        lines.append("Changed since: " + (", ".join(changed[:CHANGED_MAX]) if changed else "nothing"))
        if len(changed) > CHANGED_MAX:
            lines.append(f"... and {len(changed) - CHANGED_MAX} more")
    try:
        drafts = notes.drafts(thread)
    except OSError:
        drafts = []
    if drafts:
        lines.append(f"Drafts not filed: {', '.join(d.slug for d in drafts)} (in {notes.FILING}/). "
                     "Tell the user before filing or discarding them.")
    failure = hooklog.failed_session_end(home, thread.name)
    if failure is not None:
        lines.append(f"Last session-end commit failed: {failure.message}")
    return lines


def _last_entry(thread: Path) -> list:
    """The newest LOG.md entry: its header line, then its non-blank text lines indented."""
    try:
        entry = log.last_entry(thread)
    except CtxError as e:
        return [f"Last log entry: unknown ({e})"]
    if entry is None:
        return ["Last log entry: none"]
    header, text = entry
    return ["Last log entry: " + header[len("## "):],
            *("  " + line.rstrip() for line in text.splitlines() if line.strip())]


def _siblings(home, thread: Path, mine: list) -> list:
    """Up to SIBLINGS_MAX other open threads sharing a repo or a domain with this one, newest
    name first, each naming the repos and domains it shares; a shared kind alone does not
    count. One whose THREAD.md cannot be read is left out."""
    lines = []
    for d in sorted(home.threads.iterdir(), key=lambda p: p.name, reverse=True):
        if len(lines) == SIBLINGS_MAX:
            break
        if d.name == thread.name or not threads.DATED_RE.match(d.name) or not d.is_dir():
            continue
        try:
            meta, body = threads.read_meta(d)
        except CtxError:
            continue
        theirs = _labels_of(meta)
        shared = [f"{type_}:{name}" for type_, name in mine
                  if type_ in ("repo", "domain") and (type_, name) in theirs]
        if shared:
            goal = _goal(body).split("\n", 1)[0].strip()
            lines.append(f"- {d.name} ({', '.join(shared)}): {goal or 'no goal yet'}")
    return ["## Other open threads on the same repo or domain", *lines] if lines else []


def _newest(home, subject: str) -> Optional[tuple]:
    """`(sha, datetime)` of the newest commit whose subject is exactly `subject`, else None
    (also when the home has no commits)."""
    out = gitio.git(home.root, "log", "--fixed-strings", f"--grep={subject}",
                    "--format=%H%x09%ct%x09%s", check=False)
    for line in out.splitlines():
        parts = line.split("\t", 2)
        if len(parts) == 3 and parts[2] == subject and parts[1].isdigit():
            return parts[0], datetime.fromtimestamp(int(parts[1]))
    return None


def _budget(cfg: dict) -> int:
    value = cfg.get("brief_max_chars")
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    return DEFAULTS["brief_max_chars"]


def _lines(path: Path) -> list:
    """A file's lines, or one line saying it could not be read."""
    try:
        return path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError) as e:
        return [f"{path} could not be read: {_reason(e)}"]


def _reason(e: Exception) -> str:
    return getattr(e, "strerror", None) or str(e)


def _split(out: str) -> list:
    """The records of git's `-z` output."""
    return [record for record in out.split("\0") if record]


def _cut(text: str) -> str:
    """`text` cut at the last line break that leaves room for a blank line and CUT_LINE, so the
    result is at most HARD_MAX characters."""
    room = HARD_MAX - len(CUT_LINE) - 2
    kept, used = [], 0
    for line in text.split("\n"):
        if used + len(line) + 1 > room:
            break
        kept.append(line)
        used += len(line) + 1
    while kept and not kept[-1]:
        kept.pop()
    return "".join(line + "\n" for line in kept) + "\n" + CUT_LINE + "\n"


def _text(blocks: list) -> str:
    """Blocks of lines, a blank line between blocks, ending in a line break."""
    return "\n\n".join("\n".join(block) for block in blocks) + "\n"
