import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

import pytest

from conftest import REPO, add, set_section, tree_hash
from ctxlib import cli, gitio, save
from ctxlib.errors import CtxError
from ctxlib.home import Home


def test_save_commits_thread_and_library(home):
    d = home.open("retry-queue"); (d / "scratch/a.txt").write_text("x")
    home.note("n1", title="T", summary="S", kinds=["bug"])
    r = home.run("save", cwd=d)
    assert re.fullmatch(r"saved [0-9a-f]{7}\n", r.stdout)
    assert home.git("log", "-1", "--format=%s") == "ctx: save 26-12-11-retry-queue"
    names = home.git("show", "--name-only", "--format=", "HEAD").split()
    assert "threads/26-12-11-retry-queue/scratch/a.txt" in names and "knowledge/notes/n1.md" in names
    assert "knowledge/kinds/bug.md" in names            # the index was rebuilt before the commit

def test_nothing_to_save(home):
    d = home.open("retry-queue"); assert home.run("save", cwd=d).stdout == "nothing to save\n"

def test_checkpoint_always_commits(home):
    d = home.open("retry-queue"); home.run("save", "--checkpoint", cwd=d)
    assert home.git("log", "-1", "--format=%s") == "ctx: checkpoint 26-12-11-retry-queue"

def test_pushes_to_a_configured_remote(home, tmp_path):
    bare = tmp_path / "remote.git"; subprocess.run(["git", "init", "--bare", "-q", str(bare)], check=True)
    home.git("remote", "add", "origin", str(bare)); d = home.open("retry-queue")
    r = home.run("save", "--checkpoint", cwd=d)
    assert r.stdout.endswith(", pushed to origin\n")
    assert subprocess.run(["git", "-C", str(bare), "log", "-1", "--format=%s"],
                          capture_output=True, text=True).stdout.strip() == "ctx: checkpoint 26-12-11-retry-queue"

def test_push_failure_is_reported_and_the_commit_stays(home, tmp_path):
    home.git("remote", "add", "origin", str(tmp_path / "missing.git")); d = home.open("retry-queue")
    r = home.run("save", "--checkpoint", cwd=d)
    assert r.returncode == 0 and ", not pushed: " in r.stdout
    assert home.git("log", "-1", "--format=%s").startswith("ctx: checkpoint")

def test_no_push_flag(home, tmp_path):
    home.git("remote", "add", "origin", str(tmp_path / "missing.git")); d = home.open("retry-queue")
    assert re.fullmatch(r"saved [0-9a-f]{7}\n", home.run("save", "--checkpoint", "--no-push", cwd=d).stdout)

def test_other_work_is_left_alone(home):
    a = home.open("retry-queue"); b = home.open("flaky-login-test")
    (a / "scratch/a.txt").write_text("a"); (b / "scratch/b.txt").write_text("b")
    (home.root / "mine.txt").write_text("m"); home.git("add", "mine.txt")
    home.run("save", cwd=a)
    assert sorted(home.git("status", "--porcelain").splitlines()) == \
        ["?? threads/26-12-11-flaky-login-test/scratch/b.txt", "A  mine.txt"]

def test_two_saves_at_once(home):
    a = home.open("retry-queue"); b = home.open("flaky-login-test")
    (a / "scratch/a.txt").write_text("a"); (b / "scratch/b.txt").write_text("b")
    procs = [home.popen("save", cwd=a), home.popen("save", cwd=b)]
    assert [p.wait() for p in procs] == [0, 0]
    subjects = home.git("log", "-2", "--format=%s").splitlines()
    assert sorted(subjects) == ["ctx: save 26-12-11-flaky-login-test", "ctx: save 26-12-11-retry-queue"]
    assert home.run("index", "--check").returncode == 0
    assert subprocess.run(["git", "-C", str(home.root), "fsck", "--no-progress"]).returncode == 0

def test_lint_failure_blocks_the_save(home):
    d = home.open("retry-queue"); head = home.git("rev-parse", "HEAD")
    (d / "scratch/env.txt").write_text("password = abcd1234abcd1234abcd\n")
    r = home.run("save", cwd=d)
    assert r.returncode == 1 and "secret: " in r.stderr and home.git("rev-parse", "HEAD") == head

def test_outside_a_thread(home):
    assert home.run("save", cwd=home.root).stderr.strip() == "ctx: not inside a thread"


# Beyond the brief.

D = "26-12-11-retry-queue"


def bare_remote(home, name="remote.git"):
    path = home.tmp / name
    home.git_in(home.tmp, "init", "--bare", "-q", str(path))
    return path


def remote_subject(path):
    return subprocess.run(["git", "-C", str(path), "log", "-1", "--format=%s"],
                          capture_output=True, text=True).stdout.strip()


def test_subjects():
    assert save.CHECKPOINT_SUBJECT == "ctx: checkpoint {dated}"
    assert save.OPEN_SUBJECT == "ctx: open {dated}"

def test_open_commits_under_the_open_subject(home):
    home.open("retry-queue")
    assert home.git("log", "-1", "--format=%s") == save.OPEN_SUBJECT.format(dated=D)

def test_lint_failure_is_one_line_naming_the_findings(home):
    d = home.open("retry-queue")
    (d / "scratch/env.txt").write_text("password = abcd1234abcd1234abcd\n")
    (d / "scratch/key.txt").write_text("api_key: abcd1234abcd1234abcd\n")
    r = home.run("save", cwd=d)
    assert r.stdout == "" and r.stderr.count("\n") == 1
    assert r.stderr == (f"ctx: nothing saved: git commit failed: "
                        f"secret: threads/{D}/scratch/env.txt: line 1 looks like a password, secret, token or API key; "
                        f"secret: threads/{D}/scratch/key.txt: line 1 looks like a password, secret, token or API key\n")

def test_saving_from_inside_the_thread_in_another_case(home):
    if not (home.root / "THREADS").exists():
        pytest.skip("this file system tells case apart")
    d = home.open("retry-queue"); (d / "scratch/a.txt").write_text("x")
    r = home.run("save", cwd=home.root / "threads/26-12-11-Retry-Queue/Scratch")
    assert re.fullmatch(r"saved [0-9a-f]{7}\n", r.stdout), r.stderr
    assert home.git("log", "-1", "--format=%s") == f"ctx: save {D}"
    assert home.git("status", "--porcelain") == ""

def test_pushes_to_the_only_remote_whatever_its_name(home):
    bare = bare_remote(home)
    home.git("remote", "add", "backup", str(bare)); d = home.open("retry-queue")
    assert home.run("save", "--checkpoint", cwd=d).stdout.endswith(", pushed to backup\n")
    assert remote_subject(bare) == f"ctx: checkpoint {D}"
    assert home.git("rev-parse", "--abbrev-ref", "main@{upstream}") == "backup/main"

def test_origin_is_chosen_among_several_remotes(home):
    origin, other = bare_remote(home, "origin.git"), bare_remote(home, "other.git")
    home.git("remote", "add", "aaa", str(other)); home.git("remote", "add", "origin", str(origin))
    d = home.open("retry-queue")
    assert home.run("save", "--checkpoint", cwd=d).stdout.endswith(", pushed to origin\n")
    assert remote_subject(origin) == f"ctx: checkpoint {D}" and remote_subject(other) == ""

def test_several_remotes_and_no_origin_is_not_pushed(home):
    a, b = bare_remote(home, "a.git"), bare_remote(home, "b.git")
    home.git("remote", "add", "a", str(a)); home.git("remote", "add", "b", str(b))
    d = home.open("retry-queue")
    assert re.fullmatch(r"saved [0-9a-f]{7}\n", home.run("save", "--checkpoint", cwd=d).stdout)
    assert remote_subject(a) == remote_subject(b) == ""

def test_a_missing_remote_is_named_by_git(home):
    missing = home.tmp / "missing.git"
    home.git("remote", "add", "origin", str(missing)); d = home.open("retry-queue")
    r = home.run("save", "--checkpoint", cwd=d)
    sha = home.git("rev-parse", "--short=7", "HEAD")
    assert r.stdout == f"saved {sha}, not pushed: fatal: '{missing}' does not appear to be a git repository\n"

def test_a_rejected_push_says_why(home):
    bare = bare_remote(home)
    home.git("remote", "add", "origin", str(bare)); d = home.open("retry-queue")
    assert home.run("save", "--checkpoint", cwd=d).stdout.endswith(", pushed to origin\n")
    other = home.tmp / "other"                      # another machine saves first
    home.git_in(home.tmp, "clone", "-q", str(bare), str(other))
    home.git_in(other, "commit", "-q", "--allow-empty", "-m", "elsewhere")
    home.git_in(other, "push", "-q", "origin", "HEAD")
    r = home.run("save", "--checkpoint", cwd=d)
    assert r.returncode == 0
    assert r.stdout.endswith(", not pushed: ! [rejected] HEAD -> main (fetch first)\n")
    assert remote_subject(bare) == "elsewhere"

def test_nothing_to_save_still_pushes_what_the_remote_lacks(home):
    bare = bare_remote(home)
    home.git("remote", "add", "origin", str(bare)); d = home.open("retry-queue")
    assert home.run("save", "--checkpoint", cwd=d).stdout.endswith(", pushed to origin\n")
    home.git("commit", "-q", "--allow-empty", "-m", "not made by a save")
    assert home.run("save", "--no-push", cwd=d).stdout == "nothing to save\n"
    missing = home.tmp / "missing.git"
    home.git("remote", "set-url", "origin", str(missing))
    r = home.run("save", cwd=d)
    assert r.stdout == f"nothing to save, not pushed: fatal: '{missing}' does not appear to be a git repository\n"

def test_an_archive_goes_out_with_the_next_save(home):
    bare = bare_remote(home)
    home.git("remote", "add", "origin", str(bare)); d = home.open("retry-queue")
    old = home.open("old-investigation"); set_section(old, "Outcome", "Done.")
    assert home.run("close", cwd=old).stdout.endswith(", pushed to origin\n")
    assert home.run("archive", old.name).returncode == 0         # commits, does not push
    assert home.run("save", cwd=d).stdout == "nothing to save, pushed to origin\n"
    assert remote_subject(bare) == f"ctx: archive {old.name}"

def test_nothing_to_save_and_nothing_unpushed_runs_no_push(home):
    bare = bare_remote(home)
    home.git("remote", "add", "origin", str(bare)); d = home.open("retry-queue")
    assert home.run("save", "--checkpoint", cwd=d).stdout.endswith(", pushed to origin\n")
    stub_git(home)
    assert home.run("save", cwd=d).stdout == "nothing to save\n" and push_calls(home) == []

def test_only_its_own_paths_with_staged_work_in_the_library_left_out(home):
    """Unrelated staged work stays staged even when ctx's own paths change too."""
    d = home.open("retry-queue")
    (home.root / "mine.txt").write_text("m"); home.git("add", "mine.txt")
    (home.root / "CLAUDE.md").write_text((home.root / "CLAUDE.md").read_text() + "- Prefer small commits.\n")
    r = home.run("save", cwd=d)
    assert r.returncode == 0, r.stderr
    assert home.git("show", "--name-only", "--format=", "HEAD").split() == ["CLAUDE.md"]
    assert home.git("status", "--porcelain") == "A  mine.txt"

def test_archive_md_gone_from_the_home(home):
    """A home whose archive.md was deleted and that deletion committed still saves."""
    (home.root / "archive.md").unlink()
    home.git("rm", "-q", "--cached", "archive.md"); home.git("commit", "-q", "-m", "drop archive.md")
    d = home.open("retry-queue"); (d / "scratch/a.txt").write_text("x")
    r = home.run("save", cwd=d)
    assert re.fullmatch(r"saved [0-9a-f]{7}\n", r.stdout), r.stderr

def test_a_deleted_contract_is_committed(home):
    d = home.open("retry-queue"); (home.root / "CLAUDE.md").unlink()
    assert home.run("save", cwd=d).returncode == 0
    assert home.git("show", "--name-status", "--format=", "HEAD") == "D\tCLAUDE.md"

def test_usage(home):
    d = home.open("retry-queue")
    r = home.run("save", "extra", cwd=d)
    assert (r.returncode, r.stderr.strip()) == (1, "ctx: save: unrecognized arguments: extra")

def test_save_returns_what_it_did(home, monkeypatch):
    bare = bare_remote(home)
    home.git("remote", "add", "origin", str(bare)); d = home.open("retry-queue")
    home.use_env(monkeypatch)
    h = Home.require(home.root)
    assert save.save(h, d) == save.SaveResult(None, None, None)
    pushed = save.save(h, d, checkpoint=True)
    assert pushed == save.SaveResult(home.git("rev-parse", "HEAD"), "origin", None)
    kept = save.save(h, d, checkpoint=True, push=False)
    assert kept == save.SaveResult(home.git("rev-parse", "HEAD"), None, None)
    assert home.git_in(bare, "rev-parse", "main") == pushed.commit != kept.commit


# A refused commit leaves the index as it found it.

def test_a_refused_save_unstages_what_it_staged(home):
    d = home.open("retry-queue")
    (home.root / "mine.txt").write_text("m"); home.git("add", "mine.txt")
    (d / "scratch/env.txt").write_text("password = abcd1234abcd1234abcd\n")
    (d / "THREAD.md").write_text((d / "THREAD.md").read_text() + "More.\n")
    assert home.run("save", cwd=d).returncode == 1
    assert sorted(home.git("status", "--porcelain").splitlines()) == [
        f" M threads/{D}/THREAD.md", f"?? threads/{D}/scratch/env.txt", "A  mine.txt"]

def test_a_refused_save_keeps_what_was_staged_before_as_it_was(home):
    d = home.open("retry-queue"); notes = d / "scratch/notes.txt"
    notes.write_text("v1\n"); home.git("add", str(notes))
    notes.write_text("v2\n")
    (d / "scratch/env.txt").write_text("password = abcd1234abcd1234abcd\n")
    assert home.run("save", cwd=d).returncode == 1
    assert home.git("show", f":threads/{D}/scratch/notes.txt") == "v1"
    assert sorted(home.git("status", "--porcelain").splitlines()) == [
        f"?? threads/{D}/scratch/env.txt", f"AM threads/{D}/scratch/notes.txt"]
    assert notes.read_text() == "v2\n"


# The push: after the lock is let go, never prompting, never longer than PUSH_TIMEOUT.

GIT_STUB = """#!/usr/bin/env python3
import json, os, subprocess, sys
here = os.path.dirname(os.path.abspath(__file__))
argv = sys.argv[1:]
if "push" in argv:
    record = {"GIT_TERMINAL_PROMPT": os.environ.get("GIT_TERMINAL_PROMPT"),
              "stdin": "/dev/null" if os.path.samestat(os.fstat(0), os.stat(os.devnull))
                       else "tty" if os.isatty(0) else "other",
              "own_session": os.getsid(0) == os.getpid(), "pid": os.getpid()}
    gate = os.environ.get("GIT_STUB_PUSH_GATE")
    if gate:            # wait, in a child as ssh would, for the gate file (at most 30 s)
        waiter = subprocess.Popen(["/bin/sh", "-c",
            'i=0; while [ ! -e "$1" ] && [ $i -lt 600 ]; do sleep 0.05; i=$((i+1)); done', "sh", gate])
        record["waiter"] = waiter.pid
    with open(os.path.join(here, "git-push.calls"), "a") as f:
        f.write(json.dumps(record) + "\\n")
    if gate:
        waiter.wait()
os.execv(REAL_GIT, [REAL_GIT] + argv)
"""


def stub_git(home) -> None:
    """Put a `git` first on PATH that records how each push was started, then runs the real git.
    With GIT_STUB_PUSH_GATE set, a push first waits until that file exists."""
    stub = home.bin / "git"
    stub.write_text(GIT_STUB.replace("REAL_GIT", repr(shutil.which("git"))))
    stub.chmod(0o755)


def push_calls(home) -> list:
    calls = home.bin / "git-push.calls"
    return [json.loads(line) for line in calls.read_text().splitlines()] if calls.exists() else []


def wait_for(condition, seconds=30.0):
    end = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < end, "timed out waiting"
        time.sleep(0.05)


def gone(pid) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return True
    return False


def test_a_push_cannot_prompt(home):
    """git gets no terminal prompt, stdin from /dev/null and a session of its own, whatever
    ctx was started with (here a pipe, and GIT_TERMINAL_PROMPT=1)."""
    home.git("remote", "add", "origin", str(bare_remote(home))); d = home.open("retry-queue")
    stub_git(home)
    r = home.run("save", "--checkpoint", cwd=d, input="", env={"GIT_TERMINAL_PROMPT": "1"})
    assert r.stdout.endswith(", pushed to origin\n"), r.stderr
    [call] = push_calls(home)
    assert (call["GIT_TERMINAL_PROMPT"], call["stdin"], call["own_session"]) == ("0", "/dev/null", True)

def test_a_push_that_hangs_is_stopped_with_what_it_started(home, monkeypatch):
    home.git("remote", "add", "origin", str(bare_remote(home))); home.open("retry-queue")
    stub_git(home)
    home.use_env(monkeypatch); monkeypatch.setenv("GIT_STUB_PUSH_GATE", str(home.tmp / "never"))
    start = time.monotonic()
    assert gitio.push(home.root, "origin", timeout=0.5) == "timed out after 0.5s"
    assert time.monotonic() - start < 10
    [call] = push_calls(home)
    wait_for(lambda: gone(call["pid"]) and gone(call["waiter"]), seconds=5)

def test_a_timed_out_push_is_reported_and_the_commit_stays(home, monkeypatch, capsys):
    home.git("remote", "add", "origin", str(bare_remote(home))); d = home.open("retry-queue")
    stub_git(home)
    home.use_env(monkeypatch); monkeypatch.setenv("GIT_STUB_PUSH_GATE", str(home.tmp / "never"))
    monkeypatch.chdir(d); monkeypatch.setattr(gitio, "PUSH_TIMEOUT", 0.5)
    assert cli.main(["--root", str(home.root), "save", "--checkpoint"]) == 0
    sha = home.git("rev-parse", "--short=7", "HEAD")
    assert capsys.readouterr().out == f"saved {sha}, not pushed: timed out after 0.5s\n"
    assert home.git("log", "-1", "--format=%s") == f"ctx: checkpoint {D}"

def test_the_push_timeout_is_a_minute():
    assert gitio.PUSH_TIMEOUT == 60 and f"timed out after {gitio.PUSH_TIMEOUT:g}s" == "timed out after 60s"

def test_a_save_in_another_thread_runs_while_a_push_is_blocked(home):
    bare = bare_remote(home); home.git("remote", "add", "origin", str(bare))
    a = home.open("retry-queue"); b = home.open("flaky-login-test")
    stub_git(home); gate = home.tmp / "gate"
    first = home.popen("save", "--checkpoint", cwd=a, env={"GIT_STUB_PUSH_GATE": str(gate)})
    try:
        wait_for(lambda: push_calls(home))                  # the first save is pushing
        second = home.popen("save", "--checkpoint", cwd=b)
        assert second.wait(timeout=30) == 0 and first.poll() is None
        assert second.stdout.read().endswith(", pushed to origin\n")
    finally:
        gate.touch()
    assert first.wait(timeout=30) == 0
    assert first.stdout.read().endswith(", pushed to origin\n")
    assert home.git_in(bare, "log", "--format=%s", "-2").splitlines() == [
        "ctx: checkpoint 26-12-11-flaky-login-test", f"ctx: checkpoint {D}"]


# Signing: ctx's own commits are unsigned unless the config's sign_commits says otherwise.

FAILING_SIGNER = "#!/bin/sh\necho 'signer: no pinentry here' >&2\nexit 1\n"

def signing_on(h, globally=False):
    """Turn commit signing on, with a signer that always fails: in the home's own git config, or
    `globally` in the test's user-level one (a home being made has no config of its own yet)."""
    signer = h.tmp / "failing-gpg"; signer.write_text(FAILING_SIGNER); signer.chmod(0o755)
    if globally:
        with open(h.gitconfig, "a") as f:
            f.write(f"[commit]\n\tgpgsign = true\n[gpg]\n\tprogram = {signer}\n")
    else:
        h.git("config", "commit.gpgsign", "true"); h.git("config", "gpg.program", str(signer))

def test_with_signing_on_in_git_open_save_and_session_end_still_commit(home):
    signing_on(home)
    d = home.open("retry-queue")
    assert home.git("log", "-1", "--format=%s") == "ctx: open 26-12-11-retry-queue"
    (d / "scratch/a.txt").write_text("a\n")
    r = home.run("save", "--no-push", cwd=d)
    assert r.returncode == 0 and r.stdout.startswith("saved "), r.stderr
    (d / "scratch/b.txt").write_text("b\n")
    hook = home._exec([str(home.root / ".ctx/hooks/session-end")], input=json.dumps({"cwd": str(d)}))
    assert (hook.returncode, hook.stdout) == (0, "")
    assert home.git("show", "--name-only", "--format=%s", "HEAD").split("\n") == [
        "ctx: save 26-12-11-retry-queue", "", "threads/26-12-11-retry-queue/scratch/b.txt"]
    assert not (home.root / ".git/ctx-hook.log").exists()
    assert home.git("log", "--format=%G?").split("\n") == ["N"] * 4      # init, open, save, session end

def test_with_signing_on_in_git_init_still_commits(home):
    signing_on(home, globally=True)
    r = home._exec([str(REPO / "payload/.ctx/bin/ctx"), "init", str(home.tmp / "second home")])
    assert r.returncode == 0, r.stderr
    assert home.git_in(home.tmp / "second home", "log", "--format=%s") == "ctx: init"

def test_sign_commits_true_leaves_signing_to_git(home):
    signing_on(home)
    d = home.open("retry-queue"); head = home.git("rev-parse", "HEAD")
    (home.root / "config.local.json").write_text('{"sign_commits": true}\n')
    (d / "scratch/a.txt").write_text("a\n")
    r = home.run("save", "--no-push", cwd=d)
    assert r.returncode == 1 and r.stderr.startswith("ctx: nothing saved: ") and "gpg failed to sign" in r.stderr
    assert home.git("rev-parse", "HEAD") == head


# A checkpoint records each worktree's state in THREAD.md and names code not pushed.

def test_a_checkpoint_returns_the_worktrees_with_code_not_pushed(wt, monkeypatch):
    add(wt)
    wt.use_env(monkeypatch)
    h = Home.require(wt.root)
    assert save.save(h, wt.thread, checkpoint=True, push=False).code == ()
    (wt.wt / "a.txt").write_text("a\n")
    assert save.save(h, wt.thread, push=False).code == ()
    r = save.save(h, wt.thread, checkpoint=True, push=False)
    assert [(s.repo, s.path, s.uncommitted, s.unpushed) for s in r.code] == [("payments-api", wt.wt, 1, 0)]
    assert r.notices == ()

def test_code_not_pushed_says_when_there_is_no_remote(home):
    home.repo("ledger"); home.run("label", "new", "repo:ledger", "Ledger service.")
    d = home.open("rounding")
    assert home.run("worktree", "add", "ledger", cwd=d).returncode == 0
    path = home.tmp / "wt" / d.name / "ledger"
    (path / "a.txt").write_text("a\n")
    r = home.run("save", "--checkpoint", cwd=d)
    assert r.returncode == 0 and r.stdout.splitlines()[1:] == ["code not pushed: ledger (1 uncommitted, no remote)"]

def test_code_not_pushed_counts_unpushed_commits(wt):
    add(wt)
    (wt.wt / "a.txt").write_text("a\n")
    wt.git_in(wt.wt, "add", "a.txt"); wt.git_in(wt.wt, "commit", "-q", "-m", "a")
    r = wt.run("save", "--checkpoint", cwd=wt.thread)
    assert r.stdout.splitlines()[1:] == ["code not pushed: payments-api (0 uncommitted, 1 unpushed)"]

def test_a_checkpoint_with_a_worktree_git_cannot_read_saves_and_leaves_repo_state(wt):
    add(wt)
    assert wt.run("save", "--checkpoint", cwd=wt.thread).returncode == 0
    thread = (wt.thread / "THREAD.md").read_text()
    (wt.wt / "a.txt").write_text("a\n")
    (wt.wt / ".git").write_text("gitdir: /nowhere\n")
    r = wt.run("save", "--checkpoint", cwd=wt.thread)
    assert r.returncode == 0 and re.fullmatch(r"saved [0-9a-f]{7}\n", r.stdout), r.stderr
    assert r.stderr == (f"ctx: Repo state not updated: {wt.wt} could not be read (fatal: gitfile does not "
                        f"point to a valid repository: {os.path.realpath(wt.wt / '.git')})\n")
    assert (wt.thread / "THREAD.md").read_text() == thread
    assert wt.git("log", "-1", "--format=%s") == f"ctx: checkpoint {wt.thread.name}"

def test_a_worktree_git_cannot_read_leaves_the_others_named(wt):
    add(wt)
    (wt.wt / "a.txt").write_text("a\n")
    thread = (wt.thread / "THREAD.md").read_text()
    broken = wt.wt.parent / "ledger"
    broken.mkdir(); (broken / ".git").write_text("gitdir: /nowhere\n")
    r = wt.run("save", "--checkpoint", cwd=wt.thread)
    assert r.returncode == 0 and r.stdout.splitlines()[1:] == ["code not pushed: payments-api (1 uncommitted, 0 unpushed)"]
    assert r.stderr == (f"ctx: Repo state not updated: {broken} could not be read (fatal: gitfile does not "
                        f"point to a valid repository: {os.path.realpath(broken / '.git')})\n")
    assert (wt.thread / "THREAD.md").read_text() == thread

def test_a_thread_file_that_cannot_be_written_is_a_notice(wt):
    if os.geteuid() == 0:
        pytest.skip("root writes any file")
    add(wt)
    (wt.wt / "a.txt").write_text("a\n")
    path = wt.thread / "THREAD.md"
    path.chmod(0o444)
    try:
        r = wt.run("save", "--checkpoint", cwd=wt.thread)
    finally:
        path.chmod(0o644)
    assert r.returncode == 0 and r.stdout.splitlines()[1:] == ["code not pushed: payments-api (1 uncommitted, 0 unpushed)"]
    assert r.stderr == f"ctx: Repo state not updated: cannot write {path}: Permission denied\n"
    assert wt.git("log", "-1", "--format=%s") == f"ctx: checkpoint {wt.thread.name}"
    assert "| retry-queue |" not in path.read_text()

def test_a_worktrees_folder_that_cannot_be_listed_is_a_notice(wt):
    if os.geteuid() == 0:
        pytest.skip("root reads any folder")
    add(wt)
    thread = (wt.thread / "THREAD.md").read_text()
    wt.wt.parent.chmod(0)
    try:
        r = wt.run("save", "--checkpoint", cwd=wt.thread)
    finally:
        wt.wt.parent.chmod(0o755)
    assert r.returncode == 0 and re.fullmatch(r"saved [0-9a-f]{7}\n", r.stdout), r.stderr
    assert r.stderr == f"ctx: Repo state not updated: cannot read {wt.wt.parent}: Permission denied\n"
    assert (wt.thread / "THREAD.md").read_text() == thread


# `ctx save --base`: drafts in the thread's filing/ go into the library; a draft whose note
# changed since the base is refused, and kept.

@pytest.fixture
def two(healthy):
    """`healthy`, a second open thread `other`, and the base both start from."""
    healthy.a = healthy.root / "threads/26-12-11-retry-queue"
    healthy.b = healthy.open("other")
    healthy.note_path = healthy.root / "knowledge/notes/retry-queue-drops-jobs.md"
    healthy.base = healthy.run("note", "base").stdout.strip()
    return healthy

def new_draft(h, thread, title="Second", summary="Second note.", body="Body.\n"):
    r = h.run("note", "new", title, "--summary", summary, "--labels", "repo:payments-api",
              "--basis", "observed", cwd=thread)
    assert r.returncode == 0, r.stderr
    path = Path(r.stdout.strip())
    path.write_text(path.read_text() + body)
    return path

def edit_draft(h, thread, line):
    path = Path(h.run("note", "edit", "retry-queue-drops-jobs", cwd=thread).stdout.strip())
    path.write_text(path.read_text() + line + "\n")
    return path

def test_note_base_is_head(two):
    assert two.base == two.git("rev-parse", "HEAD")

def test_a_save_with_a_base_files_the_drafts(two):
    d = new_draft(two, two.a)
    r = two.run("save", "--base", two.base, cwd=two.a)
    assert r.returncode == 0 and r.stdout.splitlines()[1] == "filed: second"
    note = two.root / "knowledge/notes/second.md"
    assert note.read_text().endswith("Body.\n") and not d.exists() and not (two.a / "filing").exists()
    assert "knowledge/notes/second.md" in (two.root / "knowledge/repos/payments-api.md").read_text()
    assert two.git("status", "--porcelain") == ""

def test_a_plain_save_leaves_the_drafts_and_says_so(two):
    d = new_draft(two, two.a)
    r = two.run("save", cwd=two.a)
    assert r.returncode == 0 and "ctx: not filed: second (drafts in filing/)" in r.stderr.splitlines()
    assert d.exists() and not (two.root / "knowledge/notes/second.md").exists()

def test_another_threads_save_never_puts_a_draft_in_the_library(two):
    new_draft(two, two.a)
    assert two.run("save", "--checkpoint", cwd=two.b).returncode == 0
    assert "second.md" not in two.git("ls-files", "knowledge")
    r = two.run("save", "--base", two.base, cwd=two.a)
    assert "refused:" not in r.stdout and (two.root / "knowledge/notes/second.md").is_file()

def test_an_edit_of_a_note_changed_since_the_base_is_refused(two):
    edit_draft(two, two.a, "From A.")
    edit_draft(two, two.b, "From B.")
    assert two.run("save", "--base", two.base, cwd=two.b).returncode == 0
    theirs = two.note_path.read_text()
    r = two.run("save", "--base", two.base, cwd=two.a)
    kept = two.a / "scratch/retry-queue-drops-jobs.proposed.md"
    assert r.returncode == 0 and r.stdout.splitlines()[1] == (
        f"refused: knowledge/notes/retry-queue-drops-jobs.md changed since {two.base[:7]}; "
        f"your draft is in threads/{two.a.name}/scratch/retry-queue-drops-jobs.proposed.md")
    assert two.note_path.read_text() == theirs and "From A." in kept.read_text()
    assert two.git("status", "--porcelain") == ""
    edit_draft(two, two.a, "From A, again.")                     # proposed again, on a new base
    r = two.run("save", "--base", two.run("note", "base").stdout.strip(), cwd=two.a)
    assert "refused:" not in r.stdout and "From B." in two.note_path.read_text() and "From A, again." in two.note_path.read_text()

def test_filing_keeps_the_date_a_confirmation_set_and_a_removal_deletes(two):
    two.run("note", "confirm", "retry-queue-drops-jobs", cwd=two.a, now="2027-02-01T09:00:00")
    two.run("save", "--base", two.base, cwd=two.a, now="2027-02-03T09:00:00")
    assert "confirmed: 2027-02-01" in two.note_path.read_text()
    base = two.run("note", "base").stdout.strip()
    two.run("note", "remove", "retry-queue-drops-jobs", cwd=two.a)
    r = two.run("save", "--base", base, cwd=two.a)
    assert r.stdout.splitlines()[1] == "filed: retry-queue-drops-jobs" and not two.note_path.exists()
    assert two.run("lint").stdout == "lint: clean\n"

def test_a_draft_the_checks_refuse_changes_nothing(two):
    d = new_draft(two, two.a, body="line\n" * 61)
    head = two.git("rev-parse", "HEAD")
    r = two.run("save", "--base", two.base, cwd=two.a)
    assert r.returncode == 1 and r.stderr.startswith("ctx: nothing saved: ")
    assert d.exists() and not (two.root / "knowledge/notes/second.md").exists()
    assert two.git("rev-parse", "HEAD") == head and two.git("diff", "--cached", "--name-only") == ""

def test_a_draft_that_does_not_parse_is_named(two):
    d = new_draft(two, two.a)
    d.write_text("no frontmatter here\n")
    r = two.run("save", "--base", two.base, cwd=two.a)
    assert r.returncode == 1 and r.stderr.startswith("ctx: nothing saved: filing/second.md: ") and d.exists()

@pytest.mark.parametrize("base", ["nonsense", "0" * 40])
def test_a_bad_base_changes_nothing(two, base):
    d = new_draft(two, two.a)
    head = two.git("rev-parse", "HEAD")
    r = two.run("save", "--base", base, cwd=two.a)
    assert r.returncode == 1 and r.stderr.strip() == f"ctx: --base {base} is not a commit in this home's history"
    assert two.git("rev-parse", "HEAD") == head and d.exists() and not (two.root / "knowledge/notes/second.md").exists()

def test_discard_removes_a_draft_and_a_marker_and_then_filing(two):
    d = new_draft(two, two.a)
    two.run("note", "remove", "retry-queue-drops-jobs", cwd=two.a)
    r = two.run("note", "discard", "second", "no-such", cwd=two.a)
    assert (r.returncode, r.stderr.strip()) == (1, "ctx: no draft of no-such in filing/")
    assert sorted(p.name for p in (two.a / "filing").iterdir()) == [".base", "retry-queue-drops-jobs.remove", "second.md"]
    r = two.run("note", "discard", "retry-queue-drops-jobs", "second", cwd=two.a)
    assert (r.returncode, r.stdout) == (0, "discarded retry-queue-drops-jobs, second\n")
    assert not d.exists() and not (two.a / "filing").exists() and two.note_path.is_file()
    assert two.run("note", "discard", "second", cwd=two.root).stderr.strip() == "ctx: not inside a thread"

def test_a_new_note_drafted_in_two_threads_is_refused_to_the_second_to_save(two):
    new_draft(two, two.b, summary="B's.")
    ours = new_draft(two, two.a, summary="A's.").read_text()
    assert two.run("save", "--base", two.base, cwd=two.b).returncode == 0
    r = two.run("save", "--base", two.base, cwd=two.a)
    assert r.returncode == 0 and r.stdout.splitlines()[1:] == [
        f"refused: knowledge/notes/second.md changed since {two.base[:7]}; "
        f"your draft is in threads/{two.a.name}/scratch/second.proposed.md"]
    assert "summary: B's." in (two.root / "knowledge/notes/second.md").read_text()
    assert (two.a / "scratch/second.proposed.md").read_text() == ours

def test_a_refused_removal_names_no_kept_draft(two):
    two.run("note", "remove", "retry-queue-drops-jobs", cwd=two.a)
    edit_draft(two, two.b, "From B.")
    assert two.run("save", "--base", two.base, cwd=two.b).returncode == 0
    r = two.run("save", "--base", two.base, cwd=two.a)
    assert r.returncode == 0 and r.stdout.splitlines()[1:] == [
        f"refused: knowledge/notes/retry-queue-drops-jobs.md changed since {two.base[:7]}"]
    assert "From B." in two.note_path.read_text() and not (two.a / "filing").exists()
    assert not (two.a / "scratch/retry-queue-drops-jobs.proposed.md").exists()
    assert two.git("status", "--porcelain") == ""

def test_a_name_the_library_holds_in_another_case_is_refused_at_filing(two):
    d = new_draft(two, two.a)
    theirs = two.note("Second", title="Second", summary="B's.", repos=["payments-api"], source=two.b.name)
    assert two.run("save", cwd=two.b).returncode == 0
    base = two.run("note", "base").stdout.strip()
    ours = d.read_text()
    r = two.run("save", "--base", base, cwd=two.a)
    assert r.returncode == 0 and r.stdout.splitlines()[1:] == [
        f"refused: knowledge/notes/second.md changed since {base[:7]}; "
        f"your draft is in threads/{two.a.name}/scratch/second.proposed.md"]
    assert [p.name for p in (two.root / "knowledge/notes").glob("*.md") if p.name.lower() == "second.md"] == ["Second.md"]
    assert "summary: B's." in theirs.read_text() and (two.a / "scratch/second.proposed.md").read_text() == ours


# Beyond the brief.

NOTE = "knowledge/notes/retry-queue-drops-jobs.md"
KEPT = f"threads/{D}/scratch/retry-queue-drops-jobs.proposed.md"

def refused(base, kept=True) -> str:
    line = f"refused: {NOTE} changed since {base[:7]}"
    return line + (f"; your draft is in {KEPT}" if kept else "")

def saved_by_b(two, line="From B."):
    """Thread `other` drafts an edit of the note and files it with the base; the note's text as saved."""
    edit_draft(two, two.b, line)
    r = two.run("save", "--base", two.base, cwd=two.b)
    assert r.returncode == 0, r.stderr
    return two.note_path.read_text()

# A draft is judged against the library it was made from (filing/.base), not a newer base.

def test_a_leftover_edit_is_refused_when_its_note_changed_since_it_was_made(two):
    ours = edit_draft(two, two.a, "From A, earlier.").read_text()
    edit_draft(two, two.b, "From B.")
    assert two.run("save", "--base", two.base, cwd=two.b).returncode == 0
    theirs = two.note_path.read_text()
    base = two.run("note", "base").stdout.strip()
    r = two.run("save", "--base", base, cwd=two.a)
    assert r.returncode == 0 and r.stdout.splitlines()[1:] == [
        f"refused: {NOTE} changed since {base[:7]}; your draft is in {KEPT}"]
    assert two.note_path.read_text() == theirs and (two.root / KEPT).read_text() == ours

def test_a_leftover_new_draft_is_refused_when_another_thread_made_its_note(two):
    ours = new_draft(two, two.a, summary="A's.").read_text()
    new_draft(two, two.b, summary="B's.")
    assert two.run("save", "--base", two.base, cwd=two.b).returncode == 0
    base = two.run("note", "base").stdout.strip()
    r = two.run("save", "--base", base, cwd=two.a)
    assert r.returncode == 0 and r.stdout.splitlines()[1:] == [
        f"refused: knowledge/notes/second.md changed since {base[:7]}; "
        f"your draft is in threads/{D}/scratch/second.proposed.md"]
    assert "summary: B's." in (two.root / "knowledge/notes/second.md").read_text()
    assert (two.a / "scratch/second.proposed.md").read_text() == ours

def test_drafts_made_after_the_base_file(two):
    assert two.run("save", "--checkpoint", cwd=two.b).returncode == 0      # the home moves on
    head = two.git("rev-parse", "HEAD")
    new_draft(two, two.a)
    edit_draft(two, two.a, "From A.")
    assert head != two.base and (two.a / "filing/.base").read_text() == head + "\n"
    r = two.run("save", "--base", two.base, cwd=two.a)
    assert r.stdout.splitlines()[1:] == ["filed: retry-queue-drops-jobs, second"]
    assert "From A." in two.note_path.read_text() and not (two.a / "filing").exists()

def test_a_draft_that_does_not_parse_puts_back_the_ones_filed_before_it(two):
    first = new_draft(two, two.a, title="Alpha", summary="Alpha note.")
    broken = new_draft(two, two.a)
    broken.write_text("no frontmatter here\n")
    recorded, head = (two.a / "filing/.base").read_text(), two.git("rev-parse", "HEAD")
    r = two.run("save", "--base", two.base, cwd=two.a)
    assert (r.returncode, r.stderr) == (1, "ctx: nothing saved: filing/second.md: no frontmatter\n")
    assert first.exists() and broken.exists() and (two.a / "filing/.base").read_text() == recorded
    assert not (two.root / "knowledge/notes/alpha.md").exists() and two.git("rev-parse", "HEAD") == head
    assert two.git("status", "--porcelain", "--", "knowledge") == ""

def test_ctrl_c_during_the_commit_puts_the_drafts_back(two, monkeypatch):
    new_draft(two, two.a)
    edit_draft(two, two.a, "From A.")
    two.use_env(monkeypatch)
    before = tree_hash(two.root)

    def interrupted(*args, **kw):
        raise KeyboardInterrupt
    monkeypatch.setattr(save, "_commit", interrupted)
    with pytest.raises(KeyboardInterrupt):
        save.save(Home(two.root), two.a, base=two.base)
    assert tree_hash(two.root) == before

def test_a_base_on_a_branch_that_is_not_an_ancestor_is_refused(two):
    side = two.git("commit-tree", "HEAD^{tree}", "-p", "HEAD", "-m", "elsewhere")
    two.git("branch", "side", side)
    d = edit_draft(two, two.a, "From A.")
    head, before = two.git("rev-parse", "HEAD"), two.note_path.read_text()
    for base in (side, "side"):
        r = two.run("save", "--base", base, cwd=two.a)
        assert (r.returncode, r.stdout, r.stderr) == (
            1, "", f"ctx: --base {base} is not a commit in this home's history\n")
    assert two.git("rev-parse", "HEAD") == head and two.note_path.read_text() == before and d.exists()

@pytest.mark.parametrize("base", ["HEAD:knowledge", "--all", ""])
def test_a_base_that_names_no_commit_is_refused(two, base):
    head = two.git("rev-parse", "HEAD")
    r = two.run("save", f"--base={base}", cwd=two.a)
    assert (r.returncode, r.stderr) == (1, f"ctx: --base {base} is not a commit in this home's history\n")
    assert two.git("rev-parse", "HEAD") == head

def test_a_bad_base_with_a_checkpoint_writes_no_repo_state(wt):
    add(wt)
    (wt.wt / "a.txt").write_text("a\n")
    thread = (wt.thread / "THREAD.md").read_text()
    r = wt.run("save", "--checkpoint", "--base", "nonsense", cwd=wt.thread)
    assert (r.returncode, r.stderr) == (1, "ctx: --base nonsense is not a commit in this home's history\n")
    assert (wt.thread / "THREAD.md").read_text() == thread

def test_a_base_is_any_name_for_the_commit(two):
    two.git("tag", "captured", two.base)
    saved_by_b(two)
    edit_draft(two, two.a, "From A.")
    r = two.run("save", "--base", "captured", cwd=two.a)
    assert r.returncode == 0 and r.stdout.splitlines()[1:] == [refused(two.base)]

def test_a_kept_draft_replaces_an_older_one(two):
    (two.root / KEPT).write_text("an older proposal\n")
    saved_by_b(two)
    ours = edit_draft(two, two.a, "From A.").read_text()
    assert two.run("save", "--base", two.base, cwd=two.a).returncode == 0
    assert (two.root / KEPT).read_text() == ours

def test_save_returns_the_filed_and_refused_notes(two, monkeypatch):
    saved_by_b(two)
    new_draft(two, two.a)
    edit_draft(two, two.a, "From A.")
    two.use_env(monkeypatch)
    h = Home.require(two.root)
    r = save.save(h, two.a, base=two.base)
    assert r.commit == two.git("rev-parse", "HEAD") and r.filed == ("second",) and r.refused == ((NOTE, KEPT),)
    with pytest.raises(CtxError, match=r"^--base nonsense is not a commit in this home's history$"):
        save.save(h, two.a, base="nonsense")

def test_a_save_without_a_base_files_nothing(two, monkeypatch):
    d = edit_draft(two, two.a, "From A.")
    two.use_env(monkeypatch)
    r = save.save(Home.require(two.root), two.a)
    assert (r.filed, r.refused, r.notices) == ((), (), ("not filed: retry-queue-drops-jobs (drafts in filing/)",))
    assert "From A." not in two.note_path.read_text() and d.exists()
    assert two.git("show", f"HEAD:threads/{D}/filing/retry-queue-drops-jobs.md") == d.read_text().strip()

def test_a_failed_save_puts_everything_back(two):
    (two.root / KEPT).write_text("an older proposal\n")
    theirs = saved_by_b(two)
    mine = edit_draft(two, two.a, "From A.")
    d = new_draft(two, two.a)
    page = two.root / "knowledge/repos/payments-api.md"
    ours, listed, head = mine.read_text(), page.read_text(), two.git("rev-parse", "HEAD")
    secret = two.a / "scratch/env.txt"
    secret.write_text("password = abcd1234abcd1234abcd\n")
    r = two.run("save", "--base", two.base, cwd=two.a)
    assert r.returncode == 1 and r.stderr.startswith("ctx: nothing saved: ") and r.stdout == ""
    assert two.git("rev-parse", "HEAD") == head and two.note_path.read_text() == theirs
    assert mine.read_text() == ours and d.exists() and not (two.root / "knowledge/notes/second.md").exists()
    assert (two.root / KEPT).read_text() == "an older proposal\n" and page.read_text() == listed
    secret.unlink()
    r = two.run("save", "--base", two.base, cwd=two.a)
    assert r.returncode == 0 and r.stdout.splitlines()[1:] == ["filed: second", refused(two.base)]
    assert (two.root / KEPT).read_text() == ours and not (two.a / "filing").exists()

def test_refusals_follow_the_filed_line_and_the_code_lines(wt):
    other = wt.open("other")
    note = wt.note("drain", title="Drain first", summary="B's.", repos=["payments-api"], source=other.name)
    assert wt.run("save", cwd=other).returncode == 0
    base = wt.run("note", "base").stdout.strip()
    for thread, line in ((other, "From B."), (wt.thread, "From A.")):
        d = Path(wt.run("note", "edit", "drain", cwd=thread).stdout.strip())
        d.write_text(d.read_text() + line + "\n")
    assert wt.run("save", "--base", base, cwd=other).returncode == 0
    new_draft(wt, wt.thread)
    add(wt)
    (wt.wt / "a.txt").write_text("a\n")
    r = wt.run("save", "--checkpoint", "--base", base, cwd=wt.thread)
    assert r.returncode == 0 and r.stdout.splitlines()[1:] == [
        "code not pushed: payments-api (1 uncommitted, 0 unpushed)",
        "filed: second",
        f"refused: knowledge/notes/drain.md changed since {base[:7]}; "
        f"your draft is in threads/{wt.thread.name}/scratch/drain.proposed.md"]
    assert "From B." in note.read_text() and "From A." not in note.read_text()

def test_save_usage_names_the_base():
    assert ("save [--checkpoint] [--base <commit>]", "commit this thread and the library, then push the home") \
        in cli.USAGE


# A config ctx cannot use stops a checkpoint with one `ctx:` line, never an internal error.

@pytest.mark.parametrize("key", ["worktrees_root", "repos_root"])
def test_a_root_that_is_not_a_string_stops_a_checkpoint_with_a_ctx_line(home, key):
    d = home.open("retry-queue")
    (home.root / "config.local.json").write_text(json.dumps({key: 5}))
    head = home.git("rev-parse", "HEAD")
    r = home.run("save", "--checkpoint", "--no-push", cwd=d)
    assert (r.returncode, r.stdout, r.stderr) == (1, "", f"ctx: {key} must be a string\n")
    assert home.git("rev-parse", "HEAD") == head
