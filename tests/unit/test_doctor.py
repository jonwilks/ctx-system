import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

from conftest import BIN_DIR, SETTINGS, H, doctor, make_home, tree_hash, write_settings
from ctxlib.doctor import location_ok

IDS = ["python", "git", "herdr", "claude", "link", "settings", "pre-commit", "repos-root",
       "worktrees-root", "lint", "hook-log", "remote", "location"]
LINE = re.compile(r"(ok  |warn|FAIL) ([a-z-]+): (.+)")


def relink_elsewhere(h):
    link = BIN_DIR(h) / "ctx"; link.unlink(); link.symlink_to("/old/place/.ctx/bin/ctx")

def turn_memory_back_on(h):
    s = json.loads(SETTINGS(h).read_text()); del s["autoMemoryEnabled"]; write_settings(h, s)

def replace_precommit_hook(h):
    (h.root / ".git/hooks/pre-commit").write_text("#!/bin/sh\nmake check\n")

def remove_repos_root(h):
    (h.tmp / "repos").rmdir()

def unset_worktrees_root(h):
    (h.root / "config.local.json").write_text('{"worktrees_root": ""}\n')

def write_a_note_without_frontmatter(h):
    (h.root / "knowledge/notes/broken.md").write_text("No frontmatter here.\n")

break_it = {"link": relink_elsewhere, "settings": turn_memory_back_on, "pre-commit": replace_precommit_hook,
            "repos-root": remove_repos_root, "worktrees-root": unset_worktrees_root,
            "lint": write_a_note_without_frontmatter}


def test_doctor_passes_after_install(installed):          # home + inst() + repos/ and wt/ created
    r = doctor(installed)
    assert r.returncode == 0 and not any(l.startswith("FAIL") for l in r.stdout.splitlines())
    assert "ok   settings: " in r.stdout and "ok   lint: " in r.stdout

def test_doctor_fails_for_a_home_under_tmp(tmp_path):
    from ctxlib import doctor                       # PYTHONPATH is set to payload/.ctx/lib in pytest.ini
    assert doctor.location_ok(Path("/private/tmp/x/home")) is False
    assert doctor.location_ok(Path("/tmp/home")) is False and doctor.location_ok(tmp_path) is True

@pytest.mark.parametrize("check", ["link", "settings", "pre-commit", "repos-root", "worktrees-root", "lint"])
def test_doctor_fails_on_each_broken_piece(installed, check):
    break_it[check](installed)
    r = doctor(installed)
    assert r.returncode == 1 and any(l.startswith(f"FAIL {check}: ") for l in r.stdout.splitlines())

def test_doctor_before_install_says_what_is_missing(home):
    r = doctor(home)
    assert r.returncode == 1 and "FAIL settings: " in r.stdout and "FAIL link: " in r.stdout


# Beyond the brief.

def lines(r) -> dict:
    """`{check id: (level, detail)}` from doctor's output."""
    found = {}
    for line in r.stdout.splitlines():
        m = LINE.fullmatch(line)
        assert m, line
        found[m.group(2)] = (m.group(1).strip(), m.group(3))
    return found

def path_with(h, *dirs) -> str:
    return os.pathsep.join([*map(str, dirs), h._env()["PATH"]])

def bin_with(h, *programs) -> Path:
    """A directory holding a link to each of `programs` and nothing else; python3 is the one
    running these tests."""
    d = h.tmp / "minbin"; d.mkdir()
    for name in programs:
        real = os.path.realpath(sys.executable if name == "python3" else shutil.which(name))
        (d / name).symlink_to(real)
    return d


def test_one_line_per_check_in_order(installed):
    r = doctor(installed)
    assert list(lines(r)) == IDS and r.stderr == ""

@pytest.mark.parametrize("check", ["link", "settings", "pre-commit", "repos-root", "worktrees-root", "lint"])
def test_each_break_fails_only_its_own_check(installed, check):
    break_it[check](installed)
    failed = [k for k, (level, _) in lines(doctor(installed)).items() if level == "FAIL"]
    assert failed == [check]

def test_warnings_alone_exit_zero(installed):
    (installed.tmp / "wt").rmdir()
    r = doctor(installed); found = lines(r)
    assert r.returncode == 0
    assert found["worktrees-root"] == ("warn", f"{installed.tmp / 'wt'} is not a directory yet")
    assert found["remote"] == ("warn", "the home has no git remote; saves stay on this machine")
    assert found["link"] == ("warn", f"{BIN_DIR(installed)} is not on PATH")

def test_link_on_the_path_is_ok(installed):
    found = lines(doctor(installed, env={"PATH": path_with(installed, BIN_DIR(installed))}))
    assert found["link"][0] == "ok"

def test_a_file_at_the_link_fails(installed):
    link = BIN_DIR(installed) / "ctx"; link.unlink(); link.write_text("#!/bin/sh\n")
    assert lines(doctor(installed))["link"] == (
        "FAIL", f"{link} does not resolve to {installed.root / '.ctx/bin/ctx'}; run ctx install")

def test_a_missing_link_fails(home):
    assert lines(doctor(home))["link"] == ("FAIL", f"{BIN_DIR(home) / 'ctx'} is missing; run ctx install")

def test_settings_detail_names_what_differs(installed):
    s = json.loads(SETTINGS(installed).read_text())
    del s["hooks"]; s["permissions"]["allow"].remove("Bash(ctx *)"); write_settings(installed, s)
    assert lines(doctor(installed))["settings"] == (
        "FAIL", f"{SETTINGS(installed)} differs from ctx install in hooks, allow rules; run ctx install")
    s["permissions"] = {}; s["autoMemoryEnabled"] = True; write_settings(installed, s)
    assert lines(doctor(installed))["settings"][1].endswith(
        " differs from ctx install in hooks, directories, allow rules, deny rules, memory; run ctx install")

@pytest.mark.parametrize("text, detail", [
    (None, "{path} does not exist; run ctx install"),
    ("{ // mine\n}", "{path} is not valid JSON"),
    ("[]\n", "{path} does not hold a JSON object"),
    ('{"permissions": []}\n', "{path}: permissions is not a JSON object"),
])
def test_unusable_settings_fail(installed, text, detail):
    if text is None:
        SETTINGS(installed).unlink()
    else:
        SETTINGS(installed).write_text(text)
    assert lines(doctor(installed))["settings"] == ("FAIL", detail.format(path=SETTINGS(installed)))

@pytest.mark.parametrize("damage, detail", [
    ("remove", "{hook} is missing; run ctx install"),
    ("chmod", "{hook} is not executable; run ctx install"),
    ("moved", "{hook} runs another home's check; run ctx install"),
    ("theirs", "{hook} is not ctx's; run ctx install"),
])
def test_precommit_hook_problems(installed, damage, detail):
    hook = installed.root / ".git/hooks/pre-commit"
    if damage == "remove":
        hook.unlink()
    elif damage == "chmod":
        hook.chmod(0o644)
    elif damage == "moved":
        hook.write_text("#!/bin/sh\nexec '/old/place/.ctx/hooks/pre-commit'\n")
    else:
        replace_precommit_hook(installed)
    assert lines(doctor(installed))["pre-commit"] == ("FAIL", detail.format(hook=hook))

def test_a_hook_reaching_this_homes_check_through_a_symlink_is_ours(installed):
    alias = installed.tmp / "alias"; alias.symlink_to(installed.tmp)
    hook = installed.root / ".git/hooks/pre-commit"
    hook.write_text(f"#!/bin/sh\nexec '{alias}/my home/.ctx/hooks/pre-commit'\n")
    assert lines(doctor(installed))["pre-commit"][0] == "ok"

def test_precommit_target_reads_the_quoted_path():
    from ctxlib import gitio
    assert gitio.precommit_target("#!/bin/sh\nexec '/w/it'\\''s home/.ctx/hooks/pre-commit'\n") \
        == "/w/it's home/.ctx/hooks/pre-commit"
    assert gitio.precommit_target("#!/bin/sh\nmake check\n") is None

def test_precommit_ok_names_the_check(installed):
    hook = installed.root / ".git/hooks/pre-commit"
    assert lines(doctor(installed))["pre-commit"] == ("ok", f"{hook} runs {installed.root / '.ctx/hooks/pre-commit'}")

@pytest.mark.parametrize("level", ["--local", "--global"])
def test_hooks_path_elsewhere_fails(installed, level):
    installed.git("config", level, "core.hooksPath", "/opt/team hooks")
    assert lines(doctor(installed))["pre-commit"] == (
        "FAIL", "core.hooksPath is set to /opt/team hooks; git runs the hooks there, never the ctx check")

@pytest.mark.parametrize("value", [".git/hooks", "{root}/.git/hooks", "{root}/.git/hooks/../hooks"])
def test_hooks_path_at_the_homes_own_hooks_is_fine(installed, value):
    installed.git("config", "core.hooksPath", value.format(root=installed.root))
    assert lines(doctor(installed))["pre-commit"][0] == "ok"

def test_repos_root_unset_fails(installed):
    (installed.root / "config.local.json").write_text('{"repos_root": ""}\n')
    assert lines(doctor(installed))["repos-root"] == ("FAIL", "repos_root is not set; set it in config.json")

def test_repos_root_and_worktrees_root_ok_name_the_directory(installed):
    found = lines(doctor(installed))
    assert found["repos-root"] == ("ok", str(installed.tmp / "repos"))
    assert found["worktrees-root"] == ("ok", str(installed.tmp / "wt"))

def test_worktrees_root_unset_detail(installed):
    unset_worktrees_root(installed)
    assert lines(doctor(installed))["worktrees-root"] == ("FAIL", "worktrees_root is not set; set it in config.json")

def test_lint_gives_the_count(installed):
    write_a_note_without_frontmatter(installed)
    (installed.root / "knowledge/notes/also-broken.md").write_text("Nor here.\n")
    n = len(installed.run("lint").stdout.splitlines())
    assert n >= 2 and lines(doctor(installed))["lint"] == ("FAIL", f"{n} findings; run ctx lint")

def test_lint_ok(installed):
    assert lines(doctor(installed))["lint"] == ("ok", "no findings")

def test_remote_ok_names_it(installed, tmp_path):
    installed.git("remote", "add", "origin", str(tmp_path / "r.git"))
    assert lines(doctor(installed))["remote"] == ("ok", "origin")

def test_location_ok_names_the_home(installed):
    assert lines(doctor(installed))["location"] == ("ok", str(installed.root))

def test_a_home_moved_under_tmp_fails_location(tmp_path):
    built = make_home(tmp_path)         # ctx init refuses /tmp; a home can still be moved there
    tmp = Path(tempfile.mkdtemp(dir="/tmp"))
    h = None
    try:
        h = H(tmp)
        shutil.move(str(built.root), str(h.root))
        (h.bin / "ctx").symlink_to(h.root / ".ctx/bin/ctx")
        root = Path(os.path.realpath(h.root))
        assert lines(doctor(h))["location"] == (
            "FAIL", f"{root} is under /tmp, where Claude Code does not load CLAUDE.md; move the home")
    finally:
        if h is not None:
            h.reap()
        shutil.rmtree(tmp)

def test_missing_herdr_and_claude_warn(installed):
    path = os.pathsep.join([str(bin_with(installed, "python3", "git")), "/usr/bin", "/bin"])
    r = doctor(installed, env={"PATH": path}); found = lines(r)
    assert found["herdr"] == ("warn", "herdr not found on PATH")
    assert found["claude"] == ("warn", "claude not found on PATH")
    assert r.returncode == 0

def test_found_programs_are_named(installed):
    found = lines(doctor(installed))
    assert found["herdr"] == ("ok", str(installed.bin / "herdr"))
    assert re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", found["python"][1]) and found["python"][0] == "ok"
    assert found["git"][0] == "ok" and found["git"][1].startswith("git version ")

def test_missing_git_fails_and_the_rest_still_report(installed):
    r = doctor(installed, env={"PATH": str(bin_with(installed, "python3", "dirname", "readlink"))})
    found = lines(r)
    assert r.returncode == 1 and r.stderr == "" and list(found) == IDS
    assert found["git"] == ("FAIL", "git not found on PATH")

def test_doctor_changes_nothing(home):
    hook = home.root / ".git/hooks/pre-commit"
    hook.write_text("#!/bin/sh\nmake check\n")
    home.run("status")          # the home's first ctx run writes Python's (git-ignored) bytecode cache
    before = (tree_hash(home.root), home.git("status", "--porcelain"), hook.read_text(), hook.stat().st_mode)
    r = doctor(home)
    assert r.returncode == 1
    assert (tree_hash(home.root), home.git("status", "--porcelain"), hook.read_text(), hook.stat().st_mode) == before
    assert not SETTINGS(home).exists() and not BIN_DIR(home).exists()


# `ctx doctor --live`, against the stand-in for Claude Code (conftest's CLAUDE_STUB): no session.

LIVE_FLAGS = ["--setting-sources", "project,local", "--model", "haiku", "--max-turns", "6",
              "--max-budget-usd", "0.25", "--output-format", "stream-json", "--verbose",
              "--include-hook-events", "--no-session-persistence"]
LIVE_OK = "ok   live: brief and library reached the session"


def test_live_runs_one_session_in_a_throwaway_fixture(installed):
    installed.stub_claude("ok")
    before = (tree_hash(installed.root), SETTINGS(installed).read_bytes())
    r = doctor(installed, "--live")
    assert (r.returncode, r.stdout.splitlines()[-1], r.stderr) == (0, LIVE_OK, "")
    assert list(lines(r)) == IDS + ["live"]
    [call] = installed.claude_calls()
    thread = Path(call["cwd"])
    fixture, root = thread.parents[2], thread.parents[1]
    argv = call["argv"]
    assert argv[0] == "-p" and argv[2:] == ["--settings", str(fixture / "cfg/settings.json"), *LIVE_FLAGS]
    assert re.fullmatch(r"[0-9]{2}-[0-9]{2}-[0-9]{2}-retry-queue", thread.name) and thread.parent == root / "threads"
    assert installed.tmp not in thread.parents and location_ok(fixture)
    assert call["stdin"] == "" and call["path0"] == str(fixture / "bin")
    assert call["ctx"] == str(root / ".ctx/bin/ctx")
    assert call["settings"]["autoMemoryEnabled"] is False and "Bash(ctx *)" in call["settings"]["permissions"]["allow"]
    assert str(root / ".ctx/hooks/session-start") in call["settings"]["hooks"]["SessionStart"][0]["hooks"][0]["command"]
    brief = call["brief"]
    assert "## Library: repo payments-api" in brief and "## Library: repo ledger" not in brief
    assert str(root / "knowledge/notes/retry-queue-drain.md") in brief and "PAGE-TOKEN-" in brief
    assert not fixture.exists()
    assert (tree_hash(installed.root), SETTINGS(installed).read_bytes()) == before

@pytest.mark.parametrize("mode, detail", [
    ("no-note", r"the reply lacked the library note's token NOTE-TOKEN-[0-9A-F]{4}"),
    ("hook-without-token",
     r"the session-start hook's output lacked the brief's page token PAGE-TOKEN-[0-9A-F]{4}"),
    ("no-hook", r"the session-start hook did not run"),
    ("deny-ctx", r"permission denied for Bash\(ctx index --check\)"),
    ("deny-read", r"permission denied for Read\(/.+/home/knowledge/notes/retry-queue-drain\.md\)"),
    ("fail", r"claude exited 1: claude stub: something broke"),
])
def test_live_says_what_was_missing(installed, mode, detail):
    installed.stub_claude(mode)
    r = doctor(installed, "--live")
    level, text = lines(r)["live"]
    assert r.returncode == 1 and level == "FAIL" and re.fullmatch(detail, text), text

def test_live_ignores_a_denial_outside_the_wiring(installed):
    installed.stub_claude("deny-other")             # a command the model added, such as `echo hi`
    r = doctor(installed, "--live")
    assert (r.returncode, lines(r)["live"]) == (0, ("ok", "brief and library reached the session"))

def test_live_without_claude_fails(installed):
    path = os.pathsep.join([str(bin_with(installed, "python3", "git")), "/usr/bin", "/bin"])
    r = doctor(installed, "--live", env={"PATH": path})
    assert r.returncode == 1 and lines(r)["live"] == ("FAIL", "claude not found on PATH")

def test_without_live_no_session_runs(installed):
    installed.stub_claude("ok")
    r = doctor(installed)
    assert "live" not in lines(r) and installed.claude_calls() == []

@pytest.mark.parametrize("command, counts", [
    ("ctx index --check", True),
    ("ctx index && ctx lint", True),
    ("ctx save || ctx status", True),
    ('ctx log capture "a; b | c && d"', True),          # separators inside quotes are text
    ('ctx index --check; echo "exit=$?"', False),       # a check the model added
    ('cd "/w/my home" && ctx index --check', False),
    ("ctx brief | head -5", False),
    ("echo hi", False),
    ('ctx log capture "unclosed', False),
])
def test_a_bash_denial_counts_only_when_every_command_is_ctx(command, counts):
    from ctxlib.doctor import wiring_denial
    denial = {"tool_name": "Bash", "tool_use_id": "t", "tool_input": {"command": command}}
    assert wiring_denial(denial, Path("/w/my home")) is counts

@pytest.mark.parametrize("name, path, counts", [
    ("Read", "/w/my home/knowledge/notes/n.md", True),
    ("Edit", "/w/my home/threads/t/THREAD.md", True),
    ("Write", "/w/my home/knowledge/notes/new.md", True),
    ("Edit", "/w/my home/.ctx/VERSION", False),             # denied on purpose (ctx install's deny rules)
    ("Write", "/w/my home/.git/hooks/pre-commit", False),
    ("Read", "/w/my home/.ctx/VERSION", True),              # reading there is allowed
    ("Read", "/w/elsewhere/n.md", False),
    ("Glob", "/w/my home/knowledge/notes/n.md", False),
])
def test_a_file_denial_counts_inside_the_home(name, path, counts):
    from ctxlib.doctor import wiring_denial
    denial = {"tool_name": name, "tool_use_id": "t", "tool_input": {"file_path": path}}
    assert wiring_denial(denial, Path("/w/my home")) is counts


def test_hook_log_warns_of_threads_whose_session_end_commit_failed(installed):
    assert lines(doctor(installed))["hook-log"] == ("ok", "no failed session-end commits")
    for name in ("retry-queue", "flaky-login-test"):     # a failure counts only while work is uncommitted
        (installed.open(name, now="2026-12-11T09:00:00") / "scratch/a.txt").write_text("a\n")
    with open(installed.root / ".git/ctx-hook.log", "a") as f:
        f.write("2026-12-11T08:00:00 session-end 26-12-11-flaky-login-test: before its last commit\n"
                "2026-12-11T10:00:00 session-end 26-12-11-retry-queue: home busy; nothing committed\n")
    r = doctor(installed)
    assert r.returncode == 0 and lines(r)["hook-log"] == ("warn", "1 thread(s) with a failed session-end commit")
    with open(installed.root / ".git/ctx-hook.log", "a") as f:
        f.write("2026-12-11T10:05:00 session-end 26-12-11-flaky-login-test: nothing saved: x\n")
    assert lines(doctor(installed))["hook-log"] == ("warn", "2 thread(s) with a failed session-end commit")
