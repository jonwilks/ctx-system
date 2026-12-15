import json
import os
import subprocess

import pytest

from conftest import REPO
from ctxlib import cli


def test_layout(home):
    for p in ["CLAUDE.md", "config.json", "archive.md", ".gitignore", ".ctx/bin/ctx",
              ".ctx/VERSION", "threads/.gitkeep", "closed/.gitkeep",
              "knowledge/notes/.gitkeep", ".claude/skills/.gitkeep"]:
        assert (home.root / p).exists(), p
    assert not (home.root / "gitignore").exists()
    assert os.readlink(home.root / ".agents/skills") == "../.claude/skills"


def test_config_has_roots_and_caps(home):
    cfg = json.loads((home.root / "config.json").read_text())
    assert cfg["repos_root"] == str(home.tmp / "repos")
    assert (cfg["cold_days"], cfg["stale_note_days"], cfg["note_max_lines"]) == (120, 180, 60)


def test_one_commit_and_clean_tree(home):
    assert home.git("log", "--format=%s") == "ctx: init"
    assert home.git("status", "--porcelain") == ""


def test_init_refuses_non_empty(home):
    r = home.run("init", str(home.root))
    assert r.returncode == 1 and r.stderr.strip() == f"ctx: {home.root} is not empty"


def test_runs_from_unrelated_directory(home, tmp_path):
    assert home.run("__is-subcommand", "save", cwd=tmp_path).returncode == 0
    assert home.run("__is-subcommand", "retry-queue", cwd=tmp_path).returncode == 1


def test_ctrl_c_exits_130_without_a_traceback(monkeypatch, capsys):
    def interrupted(root, args):
        raise KeyboardInterrupt
    monkeypatch.setitem(cli.HIDDEN, "__is-subcommand", interrupted)
    assert cli.main(["--root", str(REPO / "payload"), "__is-subcommand", "save"]) == 130
    assert capsys.readouterr() == ("", "")


def test_payload_is_not_a_home():
    r = subprocess.run([str(REPO / "payload/.ctx/bin/ctx"), "status"], capture_output=True, text=True)
    assert r.returncode == 1 and "not a ctx home" in r.stderr


def test_a_module_in_the_working_directory_cannot_shadow_the_standard_library(home):
    (home.tmp / "json.py").write_text("raise SystemExit('shadowed')\n")
    r = home.run("__is-subcommand", "save")
    assert r.returncode == 0, r.stderr


@pytest.mark.parametrize("typed,stored", [("src/../repos", "work/repos"), ("./repos", "work/repos"),
                                          ("../x", "x"), ("~/wt", "me/wt"), ("~/a/../wt/", "me/wt")])
def test_given_roots_are_stored_absolute_and_normalised(home, typed, stored):
    work = home.tmp / "work"; work.mkdir()
    dest = home.tmp / "rel-home"
    r = home._exec([str(REPO / "payload/.ctx/bin/ctx"), "init", str(dest),
                    "--repos-root", typed, "--worktrees-root", typed],
                   cwd=work, env={"HOME": str(home.tmp / "me")})
    assert r.returncode == 0, r.stderr
    cfg = json.loads((dest / "config.json").read_text())
    assert cfg["repos_root"] == cfg["worktrees_root"] == str(home.tmp / stored)


def test_an_omitted_root_stays_empty(home):
    dest = home.tmp / "bare-home"
    r = home._exec([str(REPO / "payload/.ctx/bin/ctx"), "init", str(dest), "--worktrees-root", ""])
    assert r.returncode == 0, r.stderr
    cfg = json.loads((dest / "config.json").read_text())
    assert (cfg["repos_root"], cfg["worktrees_root"]) == ("", "")


def test_ctxlib_has_one_entry_point(home):
    """The launcher runs .ctx/lib/ctx.py; a `python3 -m ctxlib` entry would put the
    working directory on the import path."""
    assert not (REPO / "payload/.ctx/lib/ctxlib/__main__.py").exists()
    assert not (home.root / ".ctx/lib/ctxlib/__main__.py").exists()


def test_init_runs_git_through_gitio(home, monkeypatch):
    from ctxlib import gitio, initcmd
    home.use_env(monkeypatch)
    calls, real = [], gitio.git
    def recording(root, *args, **kw):
        calls.append(args[0])
        return real(root, *args, **kw)
    monkeypatch.setattr(gitio, "git", recording)
    initcmd.init_home(REPO / "payload", str(home.tmp / "second home"))
    assert calls == ["init", "add", "commit"]
    assert real(home.tmp / "second home", "log", "--format=%s") == "ctx: init\n"


def test_the_reserved_words_are_frozen():
    assert cli.SUBCOMMANDS == ("init", "upgrade", "install", "doctor", "brief", "status", "save", "label",
                               "log", "note", "index", "lint", "report", "worktree", "close", "reopen",
                               "archive", "restore", "hook", "help")


@pytest.mark.parametrize("under", ["/private/tmp", "/tmp"])
def test_init_refuses_a_home_under_tmp(home, under):
    import shutil, tempfile
    parent = tempfile.mkdtemp(prefix="ctx-init-test-", dir="/private/tmp")
    try:
        dest = os.path.join(under, os.path.basename(parent), "home")
        r = home._exec([str(REPO / "payload/.ctx/bin/ctx"), "init", dest])
        assert (r.returncode, r.stdout) == (1, "")
        assert r.stderr == f"ctx: {dest} is under /tmp; Claude Code does not load CLAUDE.md there\n"
        assert os.listdir(parent) == []
    finally:
        shutil.rmtree(parent)
