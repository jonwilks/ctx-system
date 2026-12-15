import json
import subprocess
from datetime import timedelta

import pytest

from conftest import set_section
from ctxlib import status


def test_status_lines(home):
    a = home.open("retry-queue", now="2026-12-09T10:00:00"); b = home.open("flaky-login-test", now="2026-12-11T09:00:00")
    home.run("save", "--checkpoint", cwd=a, now="2026-12-09T12:00:00")
    (a / "scratch/x.txt").write_text("x"); (a / "scratch/y.txt").write_text("y")
    assert home.run("status", now="2026-12-11T16:00:00").stdout.splitlines() == [
        "26-12-11-flaky-login-test  0 unsaved  checkpoint never",
        "26-12-09-retry-queue  2 unsaved  checkpoint 2d ago"]

def test_status_with_no_threads(home):
    assert home.run("status").stdout == "no open threads\n" and home.run().stdout == "no open threads\n"

def test_status_reports_unpushed_home_commits(home, tmp_path):
    bare = tmp_path / "r.git"; subprocess.run(["git", "init", "--bare", "-q", str(bare)], check=True)
    home.git("remote", "add", "origin", str(bare)); home.git("push", "-q", "-u", "origin", "HEAD")
    home.open("retry-queue")
    assert home.run("status").stdout.splitlines()[-1] == "home: 1 commits not pushed"


# Beyond the brief.

def test_bare_ctx_prints_what_status_prints(home):
    d = home.open("retry-queue"); (d / "scratch/x.txt").write_text("x")
    bare, status_run = home.run(), home.run("status")
    assert (bare.returncode, bare.stdout, bare.stderr) == (status_run.returncode, status_run.stdout, status_run.stderr)
    assert bare.stdout == "26-12-11-retry-queue  1 unsaved  checkpoint never\n"

@pytest.mark.parametrize("delta, shown", [
    (timedelta(seconds=59), "0m ago"), (timedelta(minutes=59, seconds=59), "59m ago"),
    (timedelta(hours=1), "1h ago"), (timedelta(hours=47, minutes=59), "47h ago"),
    (timedelta(hours=48), "2d ago"), (timedelta(days=30, hours=23), "30d ago"),
    (timedelta(minutes=-5), "0m ago"),          # a checkpoint dated after the clock
])
def test_age(delta, shown):
    assert status.age(delta) == shown

def test_status_counts_changed_tracked_files_and_ignores_other_threads(home):
    a = home.open("retry-queue"); b = home.open("flaky-login-test")
    (a / "THREAD.md").write_text((a / "THREAD.md").read_text() + "more\n")
    (a / "LOG.md").unlink()
    assert home.run("status").stdout.splitlines() == [
        "26-12-11-retry-queue  2 unsaved  checkpoint never",
        "26-12-11-flaky-login-test  0 unsaved  checkpoint never"]

def test_status_minutes_and_hours(home):
    a = home.open("retry-queue", now="2026-12-11T09:00:00"); b = home.open("flaky-login-test", now="2026-12-11T09:00:00")
    home.run("save", "--checkpoint", cwd=a, now="2026-12-11T09:00:00")
    home.run("save", "--checkpoint", cwd=b, now="2026-12-11T15:20:00")
    assert home.run("status", now="2026-12-11T16:00:00").stdout.splitlines() == [
        "26-12-11-retry-queue  0 unsaved  checkpoint 7h ago",
        "26-12-11-flaky-login-test  0 unsaved  checkpoint 40m ago"]

def test_status_says_nothing_of_a_home_level_with_its_upstream(home, tmp_path):
    bare = tmp_path / "r.git"; subprocess.run(["git", "init", "--bare", "-q", str(bare)], check=True)
    home.git("remote", "add", "origin", str(bare))
    home.open("retry-queue"); home.git("push", "-q", "-u", "origin", "HEAD")
    assert home.run("status").stdout == "26-12-11-retry-queue  0 unsaved  checkpoint never\n"

def test_status_with_no_threads_still_reports_unpushed_commits(home, tmp_path):
    bare = tmp_path / "r.git"; subprocess.run(["git", "init", "--bare", "-q", str(bare)], check=True)
    home.git("remote", "add", "origin", str(bare)); home.git("push", "-q", "-u", "origin", "HEAD")
    (home.root / "CLAUDE.md").write_text((home.root / "CLAUDE.md").read_text() + "- Be brief.\n")
    home.git("commit", "-q", "-am", "prefs"); home.git("commit", "-q", "--allow-empty", "-m", "more")
    assert home.run("status").stdout == "no open threads\nhome: 2 commits not pushed\n"

def test_status_of_a_damaged_home_is_one_error_line(home):
    (home.root / "threads").rename(home.root / "threads-moved")
    r = home.run("status")
    assert (r.returncode, r.stdout) == (1, "") and r.stderr.startswith("ctx: not a ctx home: ")


# A session-end commit that failed shows until the thread's next commit (final review M2).

def session_end(h, d, now):
    r = h._exec([str(h.root / ".ctx/hooks/session-end")], input=json.dumps({"cwd": str(d)}), now=now)
    assert (r.returncode, r.stdout, r.stderr) == (0, "", "")

def hook_log(h, *lines):
    with open(h.root / ".git/ctx-hook.log", "a") as f:
        f.writelines(line + "\n" for line in lines)

def test_a_failed_session_end_shows_under_its_thread_until_the_next_commit(home):
    a = home.open("retry-queue", now="2026-12-11T09:00:00"); home.open("flaky-login-test", now="2026-12-11T09:00:00")
    (a / "scratch/env.txt").write_text("token: abcd1234abcd1234abcd\n")
    session_end(home, a, now="2026-12-11T16:40:00")
    logged = (home.root / ".git/ctx-hook.log").read_text().splitlines()[-1]
    message = logged.split("26-12-11-retry-queue: ", 1)[1]
    assert message.startswith("nothing saved: git commit failed: secret: threads/26-12-11-retry-queue/scratch/env.txt: ")
    assert home.run("status", now="2026-12-11T17:00:00").stdout.splitlines() == [
        "26-12-11-retry-queue  1 unsaved  checkpoint never",
        f"  session-end failed 2026-12-11 16:40: {message}",
        "26-12-11-flaky-login-test  0 unsaved  checkpoint never"]
    (a / "scratch/env.txt").unlink(); (a / "scratch/notes.txt").write_text("drain first\n")
    assert home.run("save", "--no-push", cwd=a, now="2026-12-11T17:05:00").returncode == 0
    assert home.run("status", now="2026-12-11T17:10:00").stdout.splitlines() == [
        "26-12-11-retry-queue  0 unsaved  checkpoint never",
        "26-12-11-flaky-login-test  0 unsaved  checkpoint never"]

def test_only_the_newest_failure_and_only_one_newer_than_the_last_commit(home):
    for d in (home.open("retry-queue", now="2026-12-11T09:00:00"), home.open("flaky-login-test", now="2026-12-11T09:00:00")):
        (d / "scratch/a.txt").write_text("a\n")         # a failure shows only while work is uncommitted
    hook_log(home, "2026-12-11T08:00:00 session-end 26-12-11-flaky-login-test: before the thread's commit",
             "2026-12-11T10:00:00 session-end 26-12-11-retry-queue: home busy; nothing committed",
             "not a log line", "2026-12-11T11:00:00 session-end 26-12-11-retry-queue: nothing saved: two",
             "2026-12-11T11:30:00 pre-compact 26-12-11-flaky-login-test: another hook's line")
    assert home.run("status").stdout.splitlines() == [
        "26-12-11-retry-queue  1 unsaved  checkpoint never",
        "  session-end failed 2026-12-11 11:00: nothing saved: two",
        "26-12-11-flaky-login-test  1 unsaved  checkpoint never"]


# A failure is shown only while the thread still has uncommitted changes (plan 2, decision 8).

def test_a_failure_with_nothing_left_uncommitted_is_not_shown(home):
    d = home.open("retry-queue", now="2026-12-11T09:00:00")
    hook_log(home, "2026-12-11T10:00:00 session-end 26-12-11-retry-queue: home busy; nothing committed")
    assert home.run("status").stdout == "26-12-11-retry-queue  0 unsaved  checkpoint never\n"
    assert "session-end" not in home.run("brief", cwd=d).stdout

def test_a_failure_is_shown_when_git_is_set_to_hide_untracked_files(home):
    d = home.open("retry-queue", now="2026-12-11T09:00:00")
    hook_log(home, "2026-12-11T10:00:00 session-end 26-12-11-retry-queue: home busy; nothing committed")
    (d / "scratch/a.txt").write_text("a\n")                # the thread's only change is a new file
    home.git("config", "status.showUntrackedFiles", "no")
    assert "  session-end failed 2026-12-11 10:00: home busy; nothing committed" in \
        home.run("status").stdout.splitlines()
    assert "Last session-end commit failed: home busy; nothing committed" in \
        home.run("brief", cwd=d).stdout.splitlines()

def test_the_same_failure_with_an_uncommitted_file_is_shown(home):
    d = home.open("retry-queue", now="2026-12-11T09:00:00")
    hook_log(home, "2026-12-11T10:00:00 session-end 26-12-11-retry-queue: home busy; nothing committed")
    (d / "scratch/a.txt").write_text("a\n")
    assert home.run("status").stdout.splitlines() == [
        "26-12-11-retry-queue  1 unsaved  checkpoint never",
        "  session-end failed 2026-12-11 10:00: home busy; nothing committed"]
    assert "Last session-end commit failed: home busy; nothing committed" in \
        home.run("brief", cwd=d).stdout.splitlines()

def test_a_closed_thread_is_not_listed(home):
    a = home.open("retry-queue"); home.open("flaky-login-test")
    set_section(a, "Outcome", "Fixed in the worker's shutdown path.")
    assert home.run("close", cwd=a).returncode == 0
    assert home.run("status").stdout.splitlines() == ["26-12-11-flaky-login-test  0 unsaved  checkpoint never"]
