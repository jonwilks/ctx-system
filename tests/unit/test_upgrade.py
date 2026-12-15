import shutil

import pytest

from conftest import REPO, set_section, tree_hash
from ctxlib import gitio

VERSION = (REPO / "payload/.ctx/VERSION").read_text()     # what a fresh home is at
OLD = VERSION.strip()
PREF = "- A preference not committed yet.\n"
UNCOMMITTED = "ctx: {home} has uncommitted changes under .ctx/ or .claude/skills/; commit or discard them first"
NO_MARKERS = "ctx: {home}/CLAUDE.md does not have one start marker followed by one end marker"


@pytest.fixture
def newer(tmp_path):
    """A copy of the payload at version 9.9.9: one new file and one removed under .ctx/, a
    changed skill, a changed contract."""
    new = tmp_path / "payload-new"
    shutil.copytree(REPO / "payload", new, symlinks=True, ignore=shutil.ignore_patterns("__pycache__"))
    (new / ".ctx/VERSION").write_text("9.9.9\n")
    (new / ".ctx/lib/ctxlib/extra.py").write_text("X = 1\n")
    (new / ".ctx/templates/pre-compact.txt").write_text("NEW PRE-COMPACT TEXT\n")
    skill = new / ".claude/skills/ctx-capture/SKILL.md"
    skill.write_text(skill.read_text() + "\nNEW SKILL LINE\n")
    contract = new / "CLAUDE.md"
    contract.write_text(contract.read_text().replace("# ctx home\n", "# ctx home, new\n"))
    return new

def upgrade(h, payload):
    return h.run_from(payload, "upgrade", str(h.root))

def own_skill(h):
    """Commit a skill of the user's own, .claude/skills/my-own; its SKILL.md."""
    own = h.root / ".claude/skills/my-own/SKILL.md"
    own.parent.mkdir(parents=True); own.write_text("mine\n")
    h.git("add", "-A"); h.git("commit", "-q", "-m", "a skill of my own")
    return own

def test_upgrade_replaces_the_system_files_and_nothing_else(healthy, newer):
    prefs = "\n## Standing preferences\n\n- Answer in British English.  \n- No trailing summary.\n"
    claude = healthy.root / "CLAUDE.md"
    claude.write_text(claude.read_text().split("\n## Standing preferences")[0] + prefs)
    own = healthy.root / ".claude/skills/my-own/SKILL.md"
    own.parent.mkdir(parents=True); own.write_text("mine\n")
    (healthy.root / "config.local.json").write_text('{"repo_paths": {}}\n')
    healthy.git("add", "-A"); healthy.git("commit", "-q", "-m", "prefs and a skill of my own")
    config = (healthy.root / "config.json").read_bytes()
    r = upgrade(healthy, newer)
    assert r.returncode == 0, r.stderr
    sha = healthy.git("rev-parse", "HEAD")
    assert r.stdout == f"upgraded {healthy.root}: {OLD} -> 9.9.9 ({sha[:7]})\n"
    assert (healthy.root / ".ctx/VERSION").read_text() == "9.9.9\n"
    assert (healthy.root / ".ctx/lib/ctxlib/extra.py").is_file()
    assert (healthy.root / ".ctx/templates/pre-compact.txt").read_text() == "NEW PRE-COMPACT TEXT\n"
    assert "NEW SKILL LINE" in (healthy.root / ".claude/skills/ctx-capture/SKILL.md").read_text()
    text = claude.read_text()
    assert "# ctx home, new\n" in text and text.endswith(prefs)             # preferences byte for byte
    assert own.read_text() == "mine\n" and (healthy.root / "config.json").read_bytes() == config
    assert (healthy.root / "config.local.json").read_text() == '{"repo_paths": {}}\n'
    assert healthy.git("log", "-1", "--format=%s") == f"ctx: upgrade {OLD} -> 9.9.9"
    assert healthy.git("status", "--porcelain") == ""
    assert healthy.run("status").returncode == 0 and healthy.run("lint").stdout == "lint: clean\n"

def test_a_file_the_new_version_dropped_is_removed(healthy, newer):
    (newer / ".ctx/templates/entry.md").unlink()
    assert upgrade(healthy, newer).returncode == 0
    assert not (healthy.root / ".ctx/templates/entry.md").exists() and healthy.git("status", "--porcelain") == ""

def test_a_skill_the_new_version_dropped_is_removed_and_the_users_own_stays(healthy, newer):
    own = own_skill(healthy)
    shutil.rmtree(newer / ".claude/skills/ctx-tidy")
    assert upgrade(healthy, newer).returncode == 0
    assert not (healthy.root / ".claude/skills/ctx-tidy").exists() and own.read_text() == "mine\n"
    assert healthy.git("status", "--porcelain") == ""

def test_a_threads_uncommitted_work_is_left_alone(healthy, newer):
    thread = next((healthy.root / "threads").glob("2*"))
    status = thread / "THREAD.md"
    status.write_text(status.read_text() + "\nNot saved yet.\n")
    text = status.read_text()
    assert upgrade(healthy, newer).returncode == 0
    assert status.read_text() == text
    assert healthy.git("status", "--porcelain") == f"M threads/{thread.name}/THREAD.md"

def test_the_pre_commit_hook_is_the_one_install_precommit_writes(healthy, newer):
    hook = healthy.root / ".git/hooks/pre-commit"
    hook.write_text("#!/bin/sh\nexec '/elsewhere/.ctx/hooks/pre-commit'\n")    # left by a home that moved
    assert upgrade(healthy, newer).returncode == 0
    assert gitio.install_precommit(healthy.root, dry_run=True) == (False, None)

def test_upgrading_to_what_is_there_changes_nothing(healthy, newer):
    upgrade(healthy, newer)
    head = healthy.git("rev-parse", "HEAD")
    r = upgrade(healthy, newer)
    assert r.returncode == 0 and r.stdout == f"{healthy.root} is already at 9.9.9; nothing changed\n"
    assert healthy.git("rev-parse", "HEAD") == head

def test_an_uncommitted_preference_stays_out_of_the_upgrade_commit(healthy, newer):
    claude = healthy.root / "CLAUDE.md"
    claude.write_text(claude.read_text() + PREF)
    r = upgrade(healthy, newer)
    assert r.returncode == 0, r.stderr
    committed = healthy.git("show", "HEAD:CLAUDE.md")
    assert "# ctx home, new\n" in committed and PREF.strip() not in committed
    assert claude.read_text() == committed + "\n" + PREF          # the new contract, then the line
    assert healthy.git("status", "--porcelain") == "M CLAUDE.md"

def test_an_uncommitted_preference_on_a_current_home_makes_no_commit(healthy, newer):
    upgrade(healthy, newer)
    head = healthy.git("rev-parse", "HEAD")
    claude = healthy.root / "CLAUDE.md"
    claude.write_text(claude.read_text() + PREF)
    text = claude.read_text()
    r = upgrade(healthy, newer)
    assert r.returncode == 0 and r.stdout == f"{healthy.root} is already at 9.9.9; nothing changed\n"
    assert healthy.git("rev-parse", "HEAD") == head and claude.read_text() == text
    assert healthy.git("status", "--porcelain") == "M CLAUDE.md"

def test_refusals_change_nothing(healthy, newer, tmp_path):
    head = healthy.git("rev-parse", "HEAD")
    r = healthy.run_from(newer, "upgrade", str(tmp_path))
    assert r.returncode == 1 and r.stderr.strip() == f"ctx: {tmp_path} is not a ctx home"
    r = healthy.run("upgrade", str(healthy.root))
    assert r.returncode == 1 and r.stderr.strip() == "ctx: run upgrade from the ctx-system payload, not from a home"
    (healthy.root / ".ctx/VERSION").write_text("hacked\n")
    r = upgrade(healthy, newer)
    assert r.returncode == 1 and r.stderr.strip() == UNCOMMITTED.format(home=healthy.root)
    healthy.git("checkout", "--", ".ctx/VERSION")
    claude = healthy.root / "CLAUDE.md"
    claude.write_text(claude.read_text().replace("<!-- ctx:contract:end -->", ""))
    r = upgrade(healthy, newer)
    assert r.returncode == 1 and r.stderr.strip() == NO_MARKERS.format(home=healthy.root)
    assert healthy.git("rev-parse", "HEAD") == head and (healthy.root / ".ctx/VERSION").read_text() == VERSION

def test_an_uncommitted_skill_is_refused(healthy, newer):
    own = healthy.root / ".claude/skills/my-own/SKILL.md"
    own.parent.mkdir(parents=True); own.write_text("mine, not committed\n")
    head, tree = healthy.git("rev-parse", "HEAD"), tree_hash(healthy.root)
    r = upgrade(healthy, newer)
    assert r.returncode == 1 and r.stderr.strip() == UNCOMMITTED.format(home=healthy.root)
    assert healthy.git("rev-parse", "HEAD") == head and tree_hash(healthy.root) == tree

@pytest.mark.parametrize("damage", ["end before start", "no CLAUDE.md"])
def test_a_claude_md_without_its_markers_in_order_is_refused(healthy, newer, damage):
    claude = healthy.root / "CLAUDE.md"
    if damage == "no CLAUDE.md":
        claude.unlink()
    else:
        start, end = "<!-- ctx:contract:start -->", "<!-- ctx:contract:end -->"
        claude.write_text(claude.read_text().replace(start, "@").replace(end, start).replace("@", end))
    head, tree = healthy.git("rev-parse", "HEAD"), tree_hash(healthy.root)
    r = upgrade(healthy, newer)
    assert r.returncode == 1 and r.stderr.strip() == NO_MARKERS.format(home=healthy.root)
    assert healthy.git("rev-parse", "HEAD") == head and tree_hash(healthy.root) == tree

@pytest.mark.parametrize("closed", [False, True])
def test_a_thread_named_after_a_new_command_blocks_the_upgrade(healthy, newer, closed):
    thread = healthy.open("sync")
    if closed:
        set_section(thread, "Outcome", "Not needed after all.")
        r = healthy.run("close", "--no-push", cwd=thread)
        assert r.returncode == 0 and (healthy.root / "closed" / thread.name).is_dir(), r.stderr
    cli = newer / ".ctx/lib/ctxlib/cli.py"
    cli.write_text(cli.read_text().replace('"hook", "help")', '"hook", "help", "sync")'))
    head, tree = healthy.git("rev-parse", "HEAD"), tree_hash(healthy.root)
    r = upgrade(healthy, newer)
    assert r.returncode == 1 and r.stderr.strip() == \
        f"ctx: this version adds the command 'sync', which is the name of thread {thread.name}; nothing changed"
    assert healthy.git("rev-parse", "HEAD") == head and tree_hash(healthy.root) == tree

def test_a_refused_commit_leaves_the_home_as_it_was(healthy, newer):
    own = own_skill(healthy)
    shutil.rmtree(newer / ".claude/skills/ctx-tidy")
    contract = newer / "CLAUDE.md"
    end = "<!-- ctx:contract:end -->"
    contract.write_text(contract.read_text().replace(end, "\n" * 40 + end))     # over the line cap
    head, tree = healthy.git("rev-parse", "HEAD"), tree_hash(healthy.root)
    r = upgrade(healthy, newer)
    assert r.returncode == 1 and "the cap is 150" in r.stderr     # the pre-commit check refused it
    assert healthy.git("rev-parse", "HEAD") == head and tree_hash(healthy.root) == tree
    assert healthy.git("status", "--porcelain") == "" and own.read_text() == "mine\n"
    assert not list((healthy.root / ".git").glob("ctx-upgrade-*"))
