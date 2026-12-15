"""`ctx upgrade <home>`: replace a home's system files with those of the payload this `ctx` runs
from, and commit them in the home."""

import os
import shutil
import tempfile
from pathlib import Path
from typing import Optional

from ctxlib import gitio, initcmd, threads
from ctxlib.errors import CtxError
from ctxlib.home import Home

START, END = b"<!-- ctx:contract:start -->", b"<!-- ctx:contract:end -->"
SUBJECT = "ctx: upgrade {old} -> {new}"


def upgrade(payload: Path, home_arg: str) -> tuple:
    """Under the home's lock, replace `.ctx/`, the `ctx-*` skills and the contract in `CLAUDE.md`
    with the payload's, install the pre-commit check again and commit those paths;
    `(old version, new version, commit or None)`, None when nothing differed.

    The commit holds `CLAUDE.md` as HEAD has it with the new contract, so edits the user has
    not committed stay uncommitted, in the working file below the new contract.

    Everything is checked before anything changes. If a step fails or the commit is refused,
    the old files are put back."""
    if (payload / "threads").exists():
        raise CtxError("run upgrade from the ctx-system payload, not from a home")
    root = Path(home_arg).expanduser()
    if not (root / "threads").is_dir():
        raise CtxError(f"{home_arg} is not a ctx home")
    home, claude = Home(root), root / "CLAUDE.md"
    with gitio.locked(root):
        if gitio.git(root, "status", "--porcelain", "--", ".ctx", ".claude/skills"):
            raise CtxError(f"{home_arg} has uncommitted changes under .ctx/ or .claude/skills/; "
                           "commit or discard them first")
        text = claude.read_bytes() if claude.is_file() else b""
        mine = _split(text)
        committed = _split(gitio.cat_file(root, ["HEAD:CLAUDE.md"]).get("HEAD:CLAUDE.md", b""))
        if mine is None or committed is None:
            raise CtxError(f"{Path(home_arg) / 'CLAUDE.md'} does not have one start marker "
                           "followed by one end marker")
        from ctxlib.cli import SUBCOMMANDS     # this version's; cli imports this module
        for word in SUBCOMMANDS:
            found = threads.find(home, word)
            if found is not None:
                raise CtxError(f"this version adds the command '{word}', which is the name of "
                               f"thread {found[1].name}; nothing changed")
        contract = _split((payload / "CLAUDE.md").read_bytes())[1]
        old, new, sign = _version(root), _version(payload), home.config()["sign_commits"]
        skills = {p.name for d in (root, payload) for p in (d / ".claude/skills").glob("ctx-*")}
        owned = [".ctx"] + [f".claude/skills/{name}" for name in sorted(skills)]
        held = Path(tempfile.mkdtemp(prefix="ctx-upgrade-", dir=root / ".git"))
        reached = 0                             # owned[:reached] are set aside or were absent
        try:
            for i, rel in enumerate(owned):
                if os.path.lexists(root / rel):
                    os.rename(root / rel, held / str(i))
                reached = i + 1
                if (payload / rel).exists():
                    shutil.copytree(payload / rel, root / rel, symlinks=True,
                                    ignore=initcmd.NOT_COPIED)
            claude.write_bytes(committed[0] + contract + committed[2])
            gitio.install_precommit(root)
            commit = gitio.commit(root, [root / rel for rel in owned] + [claude],
                                  SUBJECT.format(old=old, new=new), sign=sign)
            claude.write_bytes(mine[0] + contract + mine[2])
        except BaseException:                   # Ctrl-C too
            for i, rel in enumerate(owned[:reached]):
                shutil.rmtree(root / rel, ignore_errors=True)
                if os.path.lexists(held / str(i)):
                    os.rename(held / str(i), root / rel)
            claude.write_bytes(text)
            shutil.rmtree(held)
            raise
        shutil.rmtree(held)
    return old, new, commit


def _split(text: bytes) -> Optional[tuple]:
    """`(before, contract, after)`: `text` cut at its start marker and after its end marker;
    None unless `text` has one start marker followed by one end marker."""
    if text.count(START) != 1 or text.count(END) != 1 or text.index(START) > text.index(END):
        return None
    start, end = text.index(START), text.index(END) + len(END)
    return text[:start], text[start:end], text[end:]


def _version(root: Path) -> str:
    return (root / ".ctx/VERSION").read_text().strip()
