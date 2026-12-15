"""`ctx install`: wire the home into Claude Code's user settings, link `ctx` onto the PATH and
install the home's pre-commit check.

The settings strings are the ones measured in step 0 (facts F1, F2, F3 and F5).
"""

import copy
import json
import os
from pathlib import Path
from typing import Optional, Tuple

from ctxlib import gitio
from ctxlib.errors import CtxError
from ctxlib.home import Home

# Claude Code's hook events and the home's script for each, in .ctx/hooks/.
HOOKS = (("SessionStart", "session-start"), ("PreCompact", "pre-compact"),
         ("SessionEnd", "session-end"))
# Seconds the session-end hook may take; Claude Code's default is 1.5, which cuts its commit
# off (fact F5).
SESSION_END_TIMEOUT = 15
# A hook command that has this in it is a ctx home's: this one's, or this one's before it
# moved. Install replaces such commands; every other command is someone else's and stays.
OURS = "/.ctx/hooks/"
# The home's directories where editing is denied, though the rest of the home may be edited
# freely: git's own files (a hook or config there can switch the pre-commit check off) and
# ctx's system files.
NO_EDIT = (".git", ".ctx")
RUN_CTX = "Bash(ctx *)"
DEFAULT_BIN_DIR = "~/.local/bin"    # where `ctx` is linked unless --bin-dir says otherwise


class BadSettings(CtxError):
    """A part of the settings has a type install cannot merge into."""


class LinkRefused(CtxError):
    """`<bin-dir>/ctx` exists and is no link, so it was left alone. Raised once every other
    step has run; `lines` are their action lines."""

    def __init__(self, link: Path, lines: list):
        super().__init__(f"{link} exists and is not a link; not replaced")
        self.lines = lines


def default_settings() -> Path:
    """Claude Code's user settings: settings.json in $CLAUDE_CONFIG_DIR, else in ~/.claude."""
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or "~/.claude").expanduser() / "settings.json"


def merge(settings: dict, home: Home) -> dict:
    """`settings` with this home wired in; a new dict, `settings` is left as it was.

    The home and every checkout directory become additional directories; reading and editing
    in the home and running `ctx` are allowed, editing in its NO_EDIT directories denied;
    built-in memory is off; each of the three hook events holds exactly one entry of ours. What
    was there stays, in its place. A key whose value is of the wrong type is BadSettings naming
    it; a config ctx cannot use is a CtxError.
    """
    out = copy.deepcopy(settings)
    root = str(home.root)
    cfg = home.config()
    permissions = _part(out, "permissions", dict, "permissions")
    dirs = [root, cfg["repos_root"], cfg["worktrees_root"], *cfg["repo_paths"].values()]
    _add(_part(permissions, "additionalDirectories", list, "permissions.additionalDirectories"),
         [d for d in dirs if isinstance(d, str) and d])
    # Fact F1: `//` then the absolute path without its leading slash; a space needs no escape.
    rule_root = "//" + root.lstrip("/")
    _add(_part(permissions, "allow", list, "permissions.allow"),
         [f"Read({rule_root}/**)", f"Edit({rule_root}/**)", RUN_CTX])
    _add(_part(permissions, "deny", list, "permissions.deny"),
         [f"Edit({rule_root}/{d}/**)" for d in NO_EDIT])
    out["autoMemoryEnabled"] = False
    hooks = _part(out, "hooks", dict, "hooks")
    for event, name in HOOKS:
        _put_ours(_part(hooks, event, list, f"hooks.{event}"), _entry(home, name))
    return out


def install(home: Home, settings_path: Path, bin_dir: Path, dry_run: bool) -> list:
    """Merge the home into the settings at `settings_path`, link `<bin_dir>/ctx` to the home's
    `ctx` and install the pre-commit check; the action lines, each `would ...` with `dry_run`,
    which writes nothing.

    Settings that cannot be read or merged stop everything first: a CtxError ending
    `nothing changed`. A file at the link that is no link is left, and LinkRefused raised
    after the pre-commit step.
    """
    lines = []

    def did(done: str, planned: str) -> None:
        lines.append("would " + planned if dry_run else done)

    try:
        original, settings = read_settings(settings_path)
    except CtxError as e:
        raise CtxError(f"{e}; nothing changed") from None
    try:
        merged = merge(settings, home)
    except BadSettings as e:
        raise CtxError(f"{settings_path}: {e}; nothing changed") from None

    if merged != settings:
        if original is not None:
            backup = gitio.backup_path(settings_path)
            did(f"backup {backup}", f"back up to {backup}")
            if not dry_run:
                _write_new(backup, original, like=settings_path)
        did(f"updated {settings_path}", f"update {settings_path}")
        if not dry_run:
            _write_json(settings_path, merged)

    link, target = bin_dir / "ctx", home.root / ".ctx" / "bin" / "ctx"
    refused = os.path.lexists(link) and not link.is_symlink()
    if not refused and not (link.is_symlink() and os.readlink(link) == str(target)):
        did(f"linked {link}", f"link {link}")
        if not dry_run:
            _link(link, target)

    changed, backup = gitio.install_precommit(home.root, dry_run=dry_run)
    if backup is not None:
        did(f"backup {backup}", f"back up to {backup}")
    if changed:
        did("installed pre-commit check", "install pre-commit check")

    if refused:
        raise LinkRefused(link, lines)
    return lines


def notices(home: Home, bin_dir: Path) -> list:
    """What install leaves for the user to do: put `bin_dir` on the PATH; a `core.hooksPath`
    that keeps git from running the home's check (install does not change it)."""
    found = []
    if not on_path(bin_dir):
        found.append(f"add {bin_dir} to your PATH")
    hooks_path = gitio.hooks_path(home.root)
    if hooks_path is not None:
        found.append(f"warning: core.hooksPath is set to {hooks_path}; "
                     "git will not run the ctx pre-commit check")
    return found


def on_path(directory: Path) -> bool:
    """Whether `directory` is one of the PATH's directories, compared after symlinks."""
    dirs = {os.path.realpath(d) for d in os.environ.get("PATH", "").split(os.pathsep) if d}
    return os.path.realpath(directory) in dirs


def read_settings(path: Path) -> Tuple[Optional[bytes], dict]:
    """The settings file's bytes (None when there is none) and the object they hold ({} when
    there is no file). A CtxError naming the file when it cannot be read or holds no JSON object."""
    try:
        data = path.read_bytes()
    except FileNotFoundError:
        return None, {}
    except OSError as e:
        raise CtxError(f"cannot read {path}: {e.strerror or e}") from None
    try:
        settings = json.loads(data)
    except ValueError:
        raise CtxError(f"{path} is not valid JSON") from None
    if not isinstance(settings, dict):
        raise CtxError(f"{path} does not hold a JSON object")
    return data, settings


def _part(parent: dict, key: str, kind: type, name: str):
    """`parent[key]`, made an empty `kind` when absent; BadSettings naming it if of another type."""
    value = parent.setdefault(key, kind())
    if not isinstance(value, kind):
        raise BadSettings(f"{name} is not a {'JSON object' if kind is dict else 'list'}")
    return value


def _add(items: list, new: list) -> None:
    """Append each of `new` that `items` does not hold yet."""
    for item in new:
        if item not in items:
            items.append(item)


def _entry(home: Home, name: str) -> dict:
    """The hook entry running the home's script `name`, in the shape step 0 measured: no matcher."""
    command = {"type": "command",
               "command": gitio.sh_quote(str(home.root / ".ctx" / "hooks" / name))}
    if name == "session-end":
        command["timeout"] = SESSION_END_TIMEOUT
    return {"hooks": [command]}


def _our_command(hook) -> bool:
    """Whether an item of an entry's `hooks` list runs a ctx home's hook script."""
    return isinstance(hook, dict) and isinstance(hook.get("command"), str) and OURS in hook["command"]


def _hooks_of(entry) -> list:
    hooks = entry.get("hooks") if isinstance(entry, dict) else None
    return hooks if isinstance(hooks, list) else []


def _put_ours(entries: list, ours: dict) -> None:
    """`ours` in place of the first entry that runs only our commands, other such entries
    removed; appended if there is none. An entry that runs someone else's commands as well
    keeps its place and theirs, and loses only ours."""
    found = []
    for i, entry in enumerate(entries):
        hooks = _hooks_of(entry)
        mine = [h for h in hooks if _our_command(h)]
        if not mine:
            continue
        if len(mine) == len(hooks):
            found.append(i)
        else:
            hooks[:] = [h for h in hooks if not _our_command(h)]
    if not found:
        entries.append(ours)
        return
    entries[found[0]] = ours
    for i in reversed(found[1:]):
        del entries[i]


def _mode(path: Path) -> int:
    """The permission bits of the file at `path`, through a symlink."""
    return os.stat(path).st_mode & 0o777


def _write_new(path: Path, data: bytes, like: Path) -> None:
    """Create `path`, which must not exist, holding `data`, with the permissions of `like` from
    the start: a backup of private settings is never readable by others, even briefly."""
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, _mode(like))
        with os.fdopen(fd, "wb") as f:
            f.write(data)
    except OSError as e:
        raise CtxError(f"cannot write {path}: {e.strerror or e}") from None


def _write_json(path: Path, data: dict) -> None:
    """Replace the file at `path` with `data` as JSON, two-space indented, with a final newline.

    A settings file that is a symlink (into a dotfiles repository, say) is written through:
    its target is replaced and keeps its permissions.
    """
    real = Path(os.path.realpath(path))
    new = real.with_name(real.name + ".ctx-new")
    try:
        mode = _mode(real) if real.exists() else None
        real.parent.mkdir(parents=True, exist_ok=True)
        new.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        if mode is not None:
            new.chmod(mode)
        os.replace(new, real)
    except OSError as e:
        try:
            new.unlink()
        except OSError:
            pass
        raise CtxError(f"cannot write {path}: {e.strerror or e}") from None


def _link(link: Path, target: Path) -> None:
    """Make `link` a symlink to `target`, replacing a symlink that is there in one step."""
    new = link.with_name(link.name + ".ctx-new")
    try:
        link.parent.mkdir(parents=True, exist_ok=True)
        if os.path.lexists(new):
            new.unlink()
        os.symlink(target, new)
        os.replace(new, link)
    except OSError as e:
        raise CtxError(f"cannot link {link}: {e.strerror or e}") from None
