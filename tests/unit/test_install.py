import copy
import json
import os
import subprocess

import pytest

from conftest import SETTINGS, inst, write_settings
from ctxlib import install
from ctxlib.home import Home

BACKUP = ".ctx-backup-20261211-164000"      # the stamp conftest's NOW gives


def test_fresh_install_writes_every_key(home):
    assert inst(home).returncode == 0
    s = json.loads(SETTINGS(home).read_text()); root = str(home.root)
    assert s["autoMemoryEnabled"] is False
    assert s["permissions"]["additionalDirectories"] == [root, str(home.tmp / "repos"), str(home.tmp / "wt")]
    # Fact F1: `//` and the path without its leading slash, so `Read(/` + an absolute path.
    assert {f"Read(/{root}/**)", f"Edit(/{root}/**)", "Bash(ctx *)"} <= set(s["permissions"]["allow"])
    for event, name in [("SessionStart", "session-start"), ("PreCompact", "pre-compact"), ("SessionEnd", "session-end")]:
        assert s["hooks"][event][0]["hooks"][0]["command"] == f"'{root}/.ctx/hooks/{name}'"
    assert s["hooks"]["SessionEnd"][0]["hooks"][0]["timeout"] == 15

def test_existing_settings_survive(home):
    theirs = {"model": "opus", "permissions": {"allow": ["Bash(npm test)"], "deny": ["Read(./.env)"]},
              "hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": "echo hi"}]}],
                        "PostToolUse": [{"matcher": "Edit", "hooks": [{"type": "command", "command": "fmt"}]}]}}
    write_settings(home, theirs); inst(home)
    s = json.loads(SETTINGS(home).read_text())
    assert s["model"] == "opus" and s["permissions"]["deny"][0] == "Read(./.env)"
    assert s["permissions"]["allow"][0] == "Bash(npm test)" and s["hooks"]["PostToolUse"] == theirs["hooks"]["PostToolUse"]
    assert s["hooks"]["SessionStart"][0] == theirs["hooks"]["SessionStart"][0] and len(s["hooks"]["SessionStart"]) == 2

def test_second_run_changes_nothing(home):
    inst(home); first = SETTINGS(home).read_bytes()
    r = inst(home)
    assert r.stdout.strip() == "nothing to change" and SETTINGS(home).read_bytes() == first
    assert list(SETTINGS(home).parent.glob("*.ctx-backup-*")) == []

def test_backup_holds_the_original_bytes(home):
    write_settings(home, {"model": "opus"}); original = SETTINGS(home).read_bytes(); inst(home)
    backups = list(SETTINGS(home).parent.glob("settings.json.ctx-backup-20261211-164000"))
    assert len(backups) == 1 and backups[0].read_bytes() == original

def test_dry_run_writes_nothing(home):
    r = inst(home, "--dry-run")
    assert not SETTINGS(home).exists() and not (home.tmp / "userbin/ctx").exists()
    assert all(line.startswith("would ") for line in r.stdout.splitlines())

def test_invalid_json_is_untouched(home):
    SETTINGS(home).parent.mkdir(parents=True); SETTINGS(home).write_text("{ // mine\n}")
    r = inst(home)
    assert r.returncode == 1 and "is not valid JSON; nothing changed" in r.stderr
    assert SETTINGS(home).read_text() == "{ // mine\n}"

def test_link_resolves_into_the_home(home):
    inst(home); link = home.tmp / "userbin/ctx"
    assert link.resolve() == (home.root / ".ctx/bin/ctx").resolve()

def test_regular_file_at_the_link_is_kept(home):
    (home.tmp / "userbin").mkdir(); (home.tmp / "userbin/ctx").write_text("mine")
    r = inst(home)
    assert r.returncode == 1 and "exists and is not a link; not replaced" in r.stderr
    assert (home.tmp / "userbin/ctx").read_text() == "mine" and SETTINGS(home).exists()

def test_repo_paths_are_granted(home):
    (home.root / "config.local.json").write_text(json.dumps({"repo_paths": {"legacy": "/opt/legacy/pay"}}))
    inst(home)
    assert "/opt/legacy/pay" in json.loads(SETTINGS(home).read_text())["permissions"]["additionalDirectories"]

def test_hook_command_runs_through_a_shell_despite_the_space(home):
    inst(home); cmd = json.loads(SETTINGS(home).read_text())["hooks"]["PreCompact"][0]["hooks"][0]["command"]
    d = home.open("retry-queue")
    r = subprocess.run(["sh", "-c", cmd], input=json.dumps({"cwd": str(d)}), capture_output=True, text=True)
    assert r.returncode == 0 and r.stdout.startswith("This session is a ctx work thread.")

def test_moved_home_replaces_its_old_hook_entries(home):
    old = {"hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": "'/old/place/.ctx/hooks/session-start'"}]}]}}
    write_settings(home, old); inst(home)
    entries = json.loads(SETTINGS(home).read_text())["hooks"]["SessionStart"]
    assert len(entries) == 1 and "/old/place/" not in entries[0]["hooks"][0]["command"]


# Beyond the brief.

def test_fresh_install_says_what_it_did(home):
    r = inst(home)
    assert r.stdout.splitlines() == [f"updated {SETTINGS(home)}", f"linked {home.tmp / 'userbin/ctx'}"]

def test_dry_run_lists_what_it_would_do(home):
    write_settings(home, {"model": "opus"}); before = SETTINGS(home).read_bytes()
    hook = home.root / ".git/hooks/pre-commit"; hook.write_text("#!/bin/sh\nmake check\n")
    r = inst(home, "--dry-run")
    assert r.returncode == 0 and r.stdout.splitlines() == [
        f"would back up to {SETTINGS(home)}{BACKUP}", f"would update {SETTINGS(home)}",
        f"would link {home.tmp / 'userbin/ctx'}",
        f"would back up to {hook}{BACKUP}", "would install pre-commit check"]
    assert SETTINGS(home).read_bytes() == before and hook.read_text() == "#!/bin/sh\nmake check\n"
    assert list(SETTINGS(home).parent.glob("*.ctx-backup-*")) == list(hook.parent.glob("*.ctx-backup-*")) == []

@pytest.mark.parametrize("text, problem", [
    ("{ // mine\n}", "is not valid JSON"),
    ("[]\n", "does not hold a JSON object"),
    ('{"permissions": []}\n', "permissions is not a JSON object"),
    ('{"permissions": {"allow": "Bash(ctx *)"}}\n', "permissions.allow is not a list"),
    ('{"hooks": {"SessionEnd": {}}}\n', "hooks.SessionEnd is not a list"),
])
def test_unusable_settings_change_nothing_anywhere(home, text, problem):
    SETTINGS(home).parent.mkdir(parents=True); SETTINGS(home).write_text(text)
    hook = home.root / ".git/hooks/pre-commit"; hook.write_text("#!/bin/sh\nmake check\n")
    r = inst(home)
    assert r.returncode == 1 and r.stdout == ""
    assert r.stderr.startswith(f"ctx: {SETTINGS(home)}") and r.stderr.endswith(f"{problem}; nothing changed\n")
    assert SETTINGS(home).read_text() == text and not (home.tmp / "userbin").exists()
    assert hook.read_text() == "#!/bin/sh\nmake check\n"

def test_settings_behind_a_link_are_written_through_it(home):
    target = home.tmp / "dotfiles/settings.json"; target.parent.mkdir()
    target.write_text('{"model": "opus"}\n'); target.chmod(0o600)
    SETTINGS(home).parent.mkdir(); SETTINGS(home).symlink_to(target)
    assert inst(home).returncode == 0
    assert SETTINGS(home).is_symlink() and json.loads(target.read_text())["autoMemoryEnabled"] is False
    assert target.stat().st_mode & 0o777 == 0o600
    backup = SETTINGS(home).with_name("settings.json" + BACKUP)
    assert backup.read_text() == '{"model": "opus"}\n' and backup.stat().st_mode & 0o777 == 0o600

def test_written_with_two_space_indent_and_a_final_newline(home):
    write_settings(home, {"env": {"GREETING": "héllo"}}); inst(home)
    text = SETTINGS(home).read_text(encoding="utf-8")
    assert text == json.dumps(json.loads(text), indent=2, ensure_ascii=False) + "\n" and "héllo" in text

def test_a_link_to_elsewhere_is_relinked(home):
    link = home.tmp / "userbin/ctx"; link.parent.mkdir(); link.symlink_to("/old/place/.ctx/bin/ctx")
    r = inst(home)
    assert r.returncode == 0 and f"linked {link}" in r.stdout.splitlines()
    assert link.resolve() == (home.root / ".ctx/bin/ctx").resolve()

def test_bin_dir_off_the_path_is_named(home):
    r = inst(home)
    assert r.stderr.splitlines() == [f"ctx: add {home.tmp / 'userbin'} to your PATH"]
    r = inst(home, env={"PATH": str(home.tmp / "userbin") + os.pathsep + home._env()["PATH"]})
    assert (r.returncode, r.stdout, r.stderr) == (0, "nothing to change\n", "")

def test_someone_elses_precommit_hook_is_backed_up(home):
    hook = home.root / ".git/hooks/pre-commit"; hook.write_text("#!/bin/sh\nmake check\n")
    r = inst(home)
    backup = hook.with_name("pre-commit" + BACKUP)
    assert r.returncode == 0 and r.stdout.splitlines()[-2:] == [f"backup {backup}", "installed pre-commit check"]
    assert backup.read_text() == "#!/bin/sh\nmake check\n"
    assert hook.read_text() == f"#!/bin/sh\nexec '{home.root}/.ctx/hooks/pre-commit'\n"

def test_moved_home_rewrites_its_precommit_hook_without_a_backup(home):
    hook = home.root / ".git/hooks/pre-commit"; hook.write_text("#!/bin/sh\nexec '/old/place/.ctx/hooks/pre-commit'\n")
    r = inst(home)
    assert r.returncode == 0 and r.stdout.splitlines()[-1] == "installed pre-commit check"
    assert hook.read_text() == f"#!/bin/sh\nexec '{home.root}/.ctx/hooks/pre-commit'\n"
    assert list(hook.parent.glob("pre-commit.ctx-backup-*")) == []

@pytest.mark.parametrize("level", ["--local", "--global"])
def test_hooks_path_is_reported_and_left_alone(home, level):
    home.git("config", level, "core.hooksPath", "/opt/team hooks")     # --global: the test's own file
    r = inst(home)
    assert r.returncode == 0
    assert "ctx: warning: core.hooksPath is set to /opt/team hooks; git will not run the ctx pre-commit check" \
        in r.stderr.splitlines()
    assert home.git("config", "--get", "core.hooksPath") == "/opt/team hooks"

def test_merge_leaves_its_input_alone_and_keeps_our_entry_where_it_is(home):
    h = Home(home.root)
    theirs = {"hooks": [{"type": "command", "command": "echo hi"}]}
    given = {"permissions": {"allow": ["Bash(npm test)"]}, "hooks": {"SessionStart": [theirs]}}
    snapshot = copy.deepcopy(given)
    merged = install.merge(given, h)
    assert given == snapshot and merged["hooks"]["SessionStart"][0] == theirs
    ours_first = copy.deepcopy(merged)
    ours_first["hooks"]["SessionStart"].reverse()
    assert install.merge(ours_first, h) == ours_first

def test_merge_keeps_one_entry_of_ours_per_event(home):
    h = Home(home.root)
    old = {"hooks": [{"type": "command", "command": "'/old/place/.ctx/hooks/pre-compact'"}]}
    theirs = {"hooks": [{"type": "command", "command": "echo hi"}]}
    merged = install.merge({"hooks": {"PreCompact": [old, theirs, old]}}, h)
    assert merged["hooks"]["PreCompact"] == [install.merge({}, h)["hooks"]["PreCompact"][0], theirs]

def test_directories_are_not_granted_twice(home):
    root = str(home.root)
    write_settings(home, {"permissions": {"additionalDirectories": [str(home.tmp / "wt"), "/srv/x"],
                                          "allow": ["Bash(ctx *)"]}})
    (home.root / "config.local.json").write_text(json.dumps({"repo_paths": {"b": str(home.tmp / "repos")}}))
    inst(home)
    p = json.loads(SETTINGS(home).read_text())["permissions"]
    assert p["additionalDirectories"] == [str(home.tmp / "wt"), "/srv/x", root, str(home.tmp / "repos")]
    assert p["allow"] == ["Bash(ctx *)", f"Read(/{root}/**)", f"Edit(/{root}/**)"]

def test_a_broken_home_config_is_named_as_such(home):
    write_settings(home, {"model": "opus"}); before = SETTINGS(home).read_bytes()
    (home.root / "config.local.json").write_text("{")
    r = inst(home)
    assert r.returncode == 1 and r.stderr.startswith("ctx: config.local.json is not valid JSON")
    assert SETTINGS(home).read_bytes() == before and not (home.tmp / "userbin").exists()

def test_defaults_are_claude_codes_user_settings_and_local_bin(home):
    me = home.tmp / "me"; me.mkdir()               # stands in for the user's home directory
    r = home.run("install", env={"HOME": str(me), "CLAUDE_CONFIG_DIR": ""})
    assert r.returncode == 0, r.stderr
    assert (me / ".claude/settings.json").is_file() and (me / ".local/bin/ctx").is_symlink()
    r = home.run("install", "--dry-run", env={"HOME": str(me), "CLAUDE_CONFIG_DIR": str(home.tmp / "ccd")})
    assert r.stdout.splitlines() == [f"would update {home.tmp / 'ccd/settings.json'}"]


# A hook entry that mixes our command with someone else's (deferred from Task 11).

def test_a_mixed_hook_entry_keeps_their_command_and_ours_gets_its_own_entry(home):
    h = Home(home.root)
    mixed = {"matcher": "startup", "hooks": [{"type": "command", "command": "echo mine"},
                                             {"type": "command", "command": "'/old/place/.ctx/hooks/session-start'"},
                                             {"type": "command", "command": "echo also mine"}]}
    theirs = {"hooks": [{"type": "command", "command": "echo hi"}]}
    merged = install.merge({"hooks": {"SessionStart": [mixed, theirs]}}, h)
    ours = install.merge({}, h)["hooks"]["SessionStart"][0]
    assert merged["hooks"]["SessionStart"] == [
        {"matcher": "startup", "hooks": [{"type": "command", "command": "echo mine"},
                                         {"type": "command", "command": "echo also mine"}]},
        theirs, ours]
    assert install.merge(merged, h) == merged

def test_a_mixed_entry_beside_an_entry_of_ours_leaves_ours_in_its_place(home):
    h = Home(home.root)
    ours = install.merge({}, h)["hooks"]["PreCompact"][0]
    mixed = {"hooks": [{"type": "command", "command": "fmt"}, ours["hooks"][0]]}
    merged = install.merge({"hooks": {"PreCompact": [ours, mixed]}}, h)
    assert merged["hooks"]["PreCompact"] == [ours, {"hooks": [{"type": "command", "command": "fmt"}]}]

def test_install_keeps_the_users_command_from_a_mixed_entry(home):
    mine = {"type": "command", "command": "echo mine"}
    write_settings(home, {"hooks": {"SessionEnd": [{"hooks": [
        mine, {"type": "command", "command": f"'{home.root}/.ctx/hooks/session-end'"}]}]}})
    assert inst(home).returncode == 0
    entries = json.loads(SETTINGS(home).read_text())["hooks"]["SessionEnd"]
    assert entries == [{"hooks": [mine]}, {"hooks": [{"type": "command", "timeout": 15,
                                                      "command": f"'{home.root}/.ctx/hooks/session-end'"}]}]
    assert inst(home).stdout.splitlines()[0] == "nothing to change"


# Deny rules: the home's .git and .ctx are not edited without a prompt.

def test_edits_to_git_and_ctx_are_denied(home):
    root = str(home.root)
    write_settings(home, {"permissions": {"deny": ["Read(./.env)"]}})
    assert inst(home).returncode == 0
    deny = json.loads(SETTINGS(home).read_text())["permissions"]["deny"]
    assert deny == ["Read(./.env)", f"Edit(/{root}/.git/**)", f"Edit(/{root}/.ctx/**)"]
    assert inst(home).stdout.splitlines()[0] == "nothing to change"

def test_merge_adds_the_deny_rules_once_and_keeps_others(home):
    h = Home(home.root); root = str(home.root)
    ours = [f"Edit(/{root}/.git/**)", f"Edit(/{root}/.ctx/**)"]
    assert install.merge({}, h)["permissions"]["deny"] == ours
    given = {"permissions": {"deny": [ours[1], "Bash(rm *)"]}}
    assert install.merge(given, h)["permissions"]["deny"] == [ours[1], "Bash(rm *)", ours[0]]
    with pytest.raises(install.BadSettings, match="permissions.deny is not a list"):
        install.merge({"permissions": {"deny": "Bash(rm *)"}}, h)


# repo_paths must be absolute.

@pytest.mark.parametrize("value", ["legacy/pay", "./pay", "", "~nobody-such-user/pay"])
def test_a_relative_repo_path_stops_install(home, value):
    write_settings(home, {"model": "opus"}); before = SETTINGS(home).read_bytes()
    (home.root / "config.local.json").write_text(json.dumps({"repo_paths": {"legacy": value}}))
    r = inst(home)
    assert (r.returncode, r.stdout, r.stderr) == (1, "", "ctx: repo_paths.legacy must be an absolute path\n")
    assert SETTINGS(home).read_bytes() == before
