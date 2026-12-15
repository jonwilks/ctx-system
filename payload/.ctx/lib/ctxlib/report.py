"""`ctx report`: what the library and the threads need, which /ctx-tidy proposes from.

Six sections, in a fixed order, each printed with `- none` when empty; then `## Could not read`,
only when a note, a thread or a worktree could not be read, each listed there as
`- <path> | <why>`. The report reads only and takes no lock: files through lint's reader, git
only what takes no lock.
"""

import re
from datetime import date
from pathlib import Path

from ctxlib import brief, clock, gitio, labels, lint, status, threads, worktree

ENTRY_MAX_LINES = 10                    # an entry page's curated lines (the spec's cap)
WORD_RE = re.compile(r"[^\W\d_]{4,}")   # a word of four letters or more


def lines(home) -> list:
    """The report's lines. Its days come from the config, its caps as `ctx lint` reads them."""
    cfg, today = home.config(), clock.today()
    scan = lint.Scan(home)
    unread = []                         # the lines of Could not read
    notes = _dated(scan, scan.note_paths(), "confirmed", unread)
    dirs = [(where, d) for where, d in scan.thread_dirs() if threads.DATED_RE.match(d.name)]
    opened = [d for where, d in dirs if where == "threads"]
    shut = [d for where, d in dirs if where == "closed"]
    for path in (d / "THREAD.md" for d in opened):
        if scan.doc(path).problem:
            unread.append(f"- {scan.rel(path)} | {scan.doc(path).problem}")
    closed = _dated(scan, [d / "THREAD.md" for d in shut], "closed", unread)
    stale = sorted((when, scan.rel(path), labels.as_text(meta.get("title"))) for path, meta, when in notes
                   if (today - when).days >= cfg["stale_note_days"])
    cold = sorted((when, path.parent.name) for path, _, when in closed if (today - when).days >= cfg["cold_days"])
    sections = (
        (f"Stale notes (not confirmed for {cfg['stale_note_days']} days)",
         [f"- {rel} | confirmed {when} | {title}" for when, rel, title in stale]),
        ("Likely duplicates", _duplicates(scan, notes)),
        ("Oversized", _oversized(home, scan, opened)),
        (f"Idle open threads (unchanged for {cfg['idle_days']} days)",
         _idle(home, scan, opened, today, cfg["idle_days"])),
        (f"Cold closed threads (closed {cfg['cold_days']} days or more)",
         [f"- {dated} | closed {when}" for when, dated in cold]),
        ("Worktrees of closed threads", _worktrees(home, scan, [d.name for d in shut], unread)),
    )
    out = [f"# ctx report {today}"]
    for title, found in sections:
        out += [f"## {title}", *(found or ["- none"])]
    if unread:
        out += ["## Could not read", *unread]
    return out


def _dated(scan, paths: list, key: str, unread: list) -> list:
    """`(path, frontmatter, date)` for each file whose frontmatter gives a date under `key`;
    each other file goes into `unread`, with why."""
    found = []
    for path in paths:
        doc = scan.doc(path)
        why = doc.problem
        if not why:
            try:
                found.append((path, doc.meta, date.fromisoformat(doc.meta.get(key))))
                continue
            except (TypeError, ValueError):
                why = f"{key} is not a date"
        unread.append(f"- {scan.rel(path)} | {why}")
    return found


def _duplicates(scan, notes: list) -> list:
    """Each pair of notes that share a label and at least half of the words of their titles and
    summaries (the intersection over the union), the higher share first."""
    found = []
    for path, meta, _ in notes:
        text = f"{labels.as_text(meta.get('title'))} {labels.as_text(meta.get('summary'))}"
        found.append((scan.rel(path),
                      {(key, name) for key in labels.TYPES.values() for name in labels.as_list(meta.get(key))},
                      set(WORD_RE.findall(text.lower()))))
    pairs = []
    for i, (a, a_labels, a_words) in enumerate(found):
        for b, b_labels, b_words in found[i + 1:]:
            union = a_words | b_words
            share = 100 * len(a_words & b_words) // len(union) if union else 0
            if a_labels & b_labels and share >= 50:
                pairs.append((-share, a, b))
    return [f"- {a} ~ {b} | {-share}% of words shared" for share, a, b in sorted(pairs)]


def _oversized(home, scan, opened: list) -> list:
    """Notes, entry pages (their curated lines, as the brief shows them), open threads' THREAD.md
    and the home's CLAUDE.md over their caps."""
    caps = scan.caps()[0]

    def count(path):
        return len((scan.text(path) or "").splitlines())

    found = [(path, count(path), caps["note_max_lines"]) for path in scan.note_paths()]
    found += [(page.path, len(brief._library(home, page.type, page.name).curated), ENTRY_MAX_LINES)
              for page in labels.all_labels(home)]
    found += [(d / "THREAD.md", count(d / "THREAD.md"), caps["thread_max_lines"]) for d in opened]
    found.append((home.root / "CLAUDE.md", count(home.root / "CLAUDE.md"), caps["contract_max_lines"]))
    return [f"- {scan.rel(path)} | {n} lines, cap {cap}" for path, n, cap in found if n > cap]


def _idle(home, scan, opened: list, today: date, days: int) -> list:
    """Open threads with nothing uncommitted whose last commit is `days` or more old, oldest
    first. The commit's date is git's, from the real clock."""
    found = []
    for d in opened:
        changed = gitio.git(home.root, "log", "-1", "--format=%cs", "--", scan.rel(d)).strip()
        if changed and (today - date.fromisoformat(changed)).days >= days and not status.unsaved(home, d.name):
            goal = brief._goal(scan.text(d / "THREAD.md") or "")
            found.append((changed, d.name, goal.split("\n")[0]))
    return [f"- {dated} | last change {changed} | {goal}" for changed, dated, goal in sorted(found)]


def _worktrees(home, scan, closed: list, unread: list) -> list:
    """The worktrees of the threads named in closed/ and in archive.md; one git cannot read
    goes into `unread`."""
    receipts = (scan.text(home.root / "archive.md") or "").splitlines()
    archived = [line.split("|", 1)[0].strip() for line in receipts]
    out = []
    for dated in sorted({name for name in closed + archived if threads.DATED_RE.match(name)}):
        for path in worktree.paths(home, Path(dated)):
            try:
                s = worktree.state(path)
            except worktree.Unreadable as e:
                unread.append(f"- {path} | {e.reason}")
                continue
            pushed = "no remote" if s.unpushed is None else f"{s.unpushed} unpushed"
            out.append(f"- {dated} | {s.repo} | {s.path} | {s.uncommitted} uncommitted | {pushed}")
    return out
