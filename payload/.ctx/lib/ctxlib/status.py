"""`ctx status`: each open thread's unsaved changes, the age of its last checkpoint and a
session-end commit that failed, and the home's commits not yet pushed. A last look before
closing the laptop; it changes nothing.

Like the brief, it asks git only what takes no lock (`--no-optional-locks`), so it never
holds up a commit another ctx is making.
"""

from datetime import timedelta
from typing import Optional

from ctxlib import brief, clock, gitio, hooklog, threads


def lines(home) -> list:
    """The lines `ctx status` prints: `<dated>  <n> unsaved  checkpoint <age>` per open thread,
    newest name first, each followed by `  session-end failed <YYYY-MM-DD HH:MM>: <message>`
    when the thread's last session-end commit failed and nothing has committed it since; or
    `no open threads`. Then `home: <n> commits not pushed` when the home's branch is ahead of
    its upstream."""
    names = sorted((d.name for d in home.threads.iterdir()
                    if threads.DATED_RE.match(d.name) and d.is_dir()), reverse=True)
    now = clock.now()
    failed = hooklog.failed_session_ends(home) if names else {}
    out = []
    for dated in names:
        checkpoint = brief.last_checkpoint(home, dated)
        when = age(now - checkpoint[1]) if checkpoint else "never"
        out.append(f"{dated}  {unsaved(home, dated)} unsaved  checkpoint {when}")
        if dated in failed:
            out.append(f"  session-end failed {failed[dated].when:%Y-%m-%d %H:%M}: {failed[dated].message}")
    if not out:
        out.append("no open threads")
    ahead = unpushed(home)
    if ahead:
        out.append(f"home: {ahead} commits not pushed")
    return out


def unsaved(home, dated: str) -> int:
    """How many lines `git status --porcelain` gives for the thread: one per changed or
    untracked path, an untracked directory counting once."""
    out = gitio.git(home.root, "--no-optional-locks", "status", "--porcelain",
                    "--untracked-files=normal", "--", f"threads/{dated}")
    return len(out.splitlines())


def unpushed(home) -> Optional[int]:
    """How many commits the home's branch is ahead of its upstream; None when it has none."""
    out = gitio.git(home.root, "rev-list", "--count", "@{upstream}..HEAD", check=False).strip()
    return int(out) if out.isdigit() else None


def age(delta: timedelta) -> str:
    """`<m>m ago` under an hour, `<h>h ago` under two days, else `<d>d ago`, each rounded down.
    A negative age (a checkpoint dated after the clock) is `0m ago`."""
    minutes = max(int(delta.total_seconds() // 60), 0)
    if minutes < 60:
        return f"{minutes}m ago"
    if minutes < 48 * 60:
        return f"{minutes // 60}h ago"
    return f"{minutes // (24 * 60)}d ago"
