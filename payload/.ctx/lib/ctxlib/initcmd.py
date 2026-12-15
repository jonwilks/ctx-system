"""`ctx init`: make a new home from the payload this `ctx` runs from."""

import json
import os
import shutil
from pathlib import Path
from typing import Optional

from ctxlib import gitio, index, labels
from ctxlib.errors import CtxError
from ctxlib.home import Home, location_ok

# The labels a fresh home starts with; repos and domains are made as they come up.
SEEDED_KINDS = (
    ("bug", "Something that worked is broken."),
    ("feature", "New behaviour."),
    ("incident", "A production problem, now or recent."),
    ("investigation", "Finding out how or why, with no change planned yet."),
    ("review", "Reading someone else's change."),
)
KEPT_DIRS = ("threads", "closed", "knowledge/repos", "knowledge/domains",
             "knowledge/kinds", "knowledge/notes", ".claude/skills")
NOT_COPIED = shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store")


def init_home(payload: Path, dest_arg: str, repos_root: Optional[str] = None,
              worktrees_root: Optional[str] = None) -> Path:
    """Create the home at `dest_arg` (empty or absent), commit it, return its path.

    A root given relative is stored absolute, against the working directory. A home under /tmp
    is refused, as Claude Code loads no CLAUDE.md there (doctor's `location` check).
    """
    dest = Path(dest_arg).expanduser().absolute()
    if not location_ok(dest):
        raise CtxError(f"{dest_arg} is under /tmp; Claude Code does not load CLAUDE.md there")
    if dest.exists():
        if not dest.is_dir():
            raise CtxError(f"{dest_arg} is not a directory")
        if any(dest.iterdir()):
            raise CtxError(f"{dest_arg} is not empty")
    payload = payload.resolve()
    if (payload / "threads").exists():
        raise CtxError(f"{payload} is a ctx home; run init from the ctx-system payload")
    if dest.resolve() == payload or payload in dest.resolve().parents:
        raise CtxError(f"{dest_arg} is inside the payload")

    shutil.copytree(payload, dest, symlinks=True, ignore=NOT_COPIED, dirs_exist_ok=True)
    (dest / "gitignore").rename(dest / ".gitignore")
    for d in KEPT_DIRS:
        (dest / d).mkdir(parents=True, exist_ok=True)
        (dest / d / ".gitkeep").touch()
    (dest / ".agents").mkdir(exist_ok=True)
    os.symlink("../.claude/skills", dest / ".agents/skills")

    cfg_path = dest / "config.json"
    cfg = json.loads(cfg_path.read_text())
    if repos_root is not None:
        cfg["repos_root"] = _absolute(repos_root)
    if worktrees_root is not None:
        cfg["worktrees_root"] = _absolute(worktrees_root)
    cfg_path.write_text(json.dumps(cfg, indent=2) + "\n")

    home = Home(dest)
    for name, description in SEEDED_KINDS:
        labels.write_page(home, "kind", name, description)
    index.write_all(home)

    gitio.git(dest, "init", "-q")
    gitio.git(dest, "add", "-A")
    gitio.git(dest, "commit", "-q", *gitio.sign_flags(home.config()["sign_commits"]),
              "-m", "ctx: init")
    gitio.install_precommit(dest)           # after the first commit, which so needs no check
    return dest


def _absolute(root: str) -> str:
    """`root` with `~` expanded, made absolute against the working directory and `..`
    folded away; "" stays ""."""
    return os.path.abspath(os.path.expanduser(root)) if root else ""

