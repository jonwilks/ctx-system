"""A ctx home: its directories and its configuration."""

import json
import os
import re
from pathlib import Path
from typing import Optional

from ctxlib.errors import CtxError

# Values used when config.json and config.local.json leave a key out.
DEFAULTS = {
    "repos_root": "",
    "worktrees_root": "",
    "branch_format": "{name}",
    "ticket_url": "",
    "cold_days": 120,
    "stale_note_days": 180,
    "idle_days": 30,
    "note_max_lines": 60,
    "thread_max_lines": 100,
    "contract_max_lines": 150,
    "file_max_bytes": 1000000,
    "brief_max_chars": 8000,
    "sign_commits": False,
    "repo_paths": {},
}
PATH_KEYS = ("repos_root", "worktrees_root")
# The placeholders of branch_format: the thread's typed name, its dated name, its ticket, the repo.
BRANCH_PLACEHOLDERS = ("name", "thread", "ticket", "repo")
# Claude Code does not load project CLAUDE.md files under these (step 0, finding 2).
TMP_DIRS = (Path("/tmp"), Path("/private/tmp"))


class Home:
    def __init__(self, root: Path):
        self.root = Path(root)
        self.threads = self.root / "threads"
        self.closed = self.root / "closed"
        self.knowledge = self.root / "knowledge"
        self.notes = self.knowledge / "notes"
        self.templates = self.root / ".ctx" / "templates"

    @classmethod
    def require(cls, root: Path) -> "Home":
        if not (Path(root) / "threads").is_dir():
            raise CtxError(f"not a ctx home: {root}")
        return cls(root)

    def config(self) -> dict:
        """Defaults, then config.json, then config.local.json; `~` expanded in paths. A value
        `config_problems` finds wrong is a CtxError saying what is wrong with it."""
        cfg = dict(DEFAULTS)
        for name in ("config.json", "config.local.json"):
            cfg.update(self._read_config(name))
        problems = config_problems(cfg)
        if problems:
            raise CtxError(problems[0][1])
        for key in PATH_KEYS:
            cfg[key] = _expand(cfg[key])
        cfg["repo_paths"] = {k: _expand(v) for k, v in cfg["repo_paths"].items()}
        return cfg

    def _read_config(self, name: str) -> dict:
        path = self.root / name
        if not path.exists():
            return {}
        return parse_config(name, path.read_text())

    def repo_path(self, label: str) -> Path:
        """Where the checkout for `repo:<label>` lives on this machine."""
        cfg = self.config()
        if label in cfg["repo_paths"]:
            return Path(cfg["repo_paths"][label])
        return Path(cfg["repos_root"]) / label

    def thread_at(self, cwd: Path) -> Optional[Path]:
        """The open thread directory containing `cwd`, under its real name, or None.

        Directories are compared by identity on disk, not by spelling, so a `cwd`
        typed in another case on a case-insensitive disk (macOS) still matches.
        """
        threads = _stat(self.threads)
        if threads is None:
            return None
        here = Path(cwd).resolve()
        for child in (here, *here.parents):
            parent = _stat(child.parent)
            if child != child.parent and parent is not None and os.path.samestat(parent, threads):
                return self._entry(child)
        return None

    def thread_for(self, cwd: Path) -> Optional[Path]:
        """The open thread `cwd` belongs to, or None: the thread it is in (`thread_at`); else,
        when `cwd` is `<worktrees_root>/<dated>` or below it, the open thread `<dated>`, whose
        worktrees live there. Compared by identity on disk, as `thread_at` does.

        A config that cannot be read, or gives no absolute worktrees_root, finds no worktree."""
        thread = self.thread_at(cwd)
        if thread is not None:
            return thread
        try:
            root = self.config()["worktrees_root"]
        except (CtxError, OSError, ValueError):
            return None
        worktrees = _stat(root) if isinstance(root, str) and os.path.isabs(root) else None
        if worktrees is None:
            return None
        here = Path(cwd).resolve()
        for child in (here, *here.parents):
            parent = _stat(child.parent)
            if child != child.parent and parent is not None and os.path.samestat(parent, worktrees):
                return self._entry(self.threads / child.name)
        return None

    def _entry(self, path: Path) -> Optional[Path]:
        """The directory in `threads/` that is `path`, spelled as the disk spells it."""
        st = _stat(path)
        if st is None:
            return None
        with os.scandir(self.threads) as entries:
            for entry in entries:
                if entry.is_dir(follow_symlinks=False) and \
                        os.path.samestat(entry.stat(follow_symlinks=False), st):
                    return self.threads / entry.name
        return None


def config_problems(cfg: dict) -> list:
    """`(key, message)` for each value in the merged config `cfg` that ctx cannot use: a
    `repos_root` or `worktrees_root` that is not a string; a `repo_paths` that is no object, or
    one of its paths not absolute once `~` is expanded (a relative one would be read against
    whatever directory a session is in); a `sign_commits` that is not true or false; a
    `branch_format` that is no string, has a placeholder ctx does not fill, or uses neither
    `{name}` nor `{thread}` (every thread would share one branch); an `idle_days`,
    `stale_note_days` or `cold_days` that is not a whole number of 1 or more."""
    problems = [(key, f"{key} must be a string") for key in PATH_KEYS
                if not isinstance(cfg.get(key, ""), str)]
    repo_paths = cfg.get("repo_paths", {})
    if not isinstance(repo_paths, dict):
        problems.append(("repo_paths", "repo_paths in the config must map labels to paths"))
    else:
        for name, path in repo_paths.items():
            if not (isinstance(path, str) and os.path.isabs(os.path.expanduser(path))):
                problems.append(("repo_paths", f"repo_paths.{name} must be an absolute path"))
    if not isinstance(cfg.get("sign_commits", False), bool):
        problems.append(("sign_commits", "sign_commits must be true or false"))
    fmt = cfg.get("branch_format", "{name}")
    used = re.findall(r"\{([^{}]*)\}", fmt) if isinstance(fmt, str) else []
    unknown = [x for x in used if x not in BRANCH_PLACEHOLDERS]
    if not isinstance(fmt, str):
        problems.append(("branch_format", "branch_format must be a string"))
    elif unknown:
        problems.append(("branch_format", f"branch_format has an unknown placeholder {{{unknown[0]}}}"))
    elif "name" not in used and "thread" not in used:
        problems.append(("branch_format", "branch_format must use {name} or {thread}"))
    for key in ("idle_days", "stale_note_days", "cold_days"):
        days = cfg.get(key, DEFAULTS[key])
        if isinstance(days, bool) or not isinstance(days, int) or days < 1:
            problems.append((key, f"{key} must be a whole number of 1 or more"))
    return problems


def location_ok(root: Path) -> bool:
    """Whether Claude Code loads CLAUDE.md files at `root`: False when it is, once resolved,
    /tmp, /private/tmp or anything under them."""
    real = Path(root).resolve()
    return not any(real == d or d in real.parents for d in TMP_DIRS)


def parse_config(name: str, text: str) -> dict:
    """The JSON object a config file holds; a CtxError naming the file otherwise."""
    try:
        data = json.loads(text)
    except ValueError as e:
        raise CtxError(f"{name} is not valid JSON: {e}") from None
    if not isinstance(data, dict):
        raise CtxError(f"{name} must hold a JSON object")
    return data


def _stat(path: Path) -> Optional[os.stat_result]:
    try:
        return os.stat(path)
    except OSError:
        return None


def _expand(value):
    return os.path.expanduser(value) if isinstance(value, str) else value
