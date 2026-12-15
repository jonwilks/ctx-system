import json
import os
import pty
import time
from pathlib import Path

from conftest import set_section, tree_hash
from ctxlib import gitio, hooks
from ctxlib.home import Home

PRE_COMPACT = (
    "This session is a ctx work thread. In the summary keep, word for word: every decision made "
    "since the last checkpoint with its reason; anything ruled out and why; the current next "
    "step; work in flight (files, commands, branches); open questions; and anything meant for "
    "the To capture list. THREAD.md is reloaded after the compact, so do not restate what it "
    "already says.\n"
)


def hook(h, name, payload, cwd=None):
    """Run the home's hook script `name` as Claude Code does, with the environment `h.run` gives:
    a dict payload goes on stdin as JSON, a string as is."""
    text = payload if isinstance(payload, str) else json.dumps(payload)
    return h._exec([str(h.root / ".ctx/hooks" / name)], cwd=cwd, input=text)


def test_session_start_prints_the_brief(labelled):
    out = hook(labelled, "session-start", {"cwd": str(labelled.thread), "source": "startup"}).stdout
    assert out == labelled.run("brief", cwd=labelled.thread).stdout and out.startswith("# ctx brief: ")

def test_session_start_outside_a_home_is_silent(home, tmp_path):
    r = hook(home, "session-start", {"cwd": str(tmp_path)}); assert (r.returncode, r.stdout) == (0, "")

def test_bad_stdin_falls_back_to_the_process_directory(labelled):
    r = hook(labelled, "session-start", "not json", cwd=labelled.thread)
    assert r.returncode == 0 and r.stdout.startswith("# ctx brief: ")

def test_damaged_thread_does_not_fail_the_hook(labelled):
    (labelled.thread / "THREAD.md").write_text("---\nbroken\n---\n")
    r = hook(labelled, "session-start", {"cwd": str(labelled.thread)})
    assert r.returncode == 0 and "THREAD.md could not be read" in r.stdout

def test_pre_compact(labelled, tmp_path):
    assert hook(labelled, "pre-compact", {"cwd": str(labelled.thread)}).stdout.startswith("This session is a ctx work thread.")
    assert hook(labelled, "pre-compact", {"cwd": str(tmp_path)}).stdout == ""

def test_session_end_commits_locally_and_never_pushes(labelled, tmp_path):
    origin = tmp_path / "origin.git"                # a real remote a push would reach
    labelled.git_in(tmp_path, "init", "-q", "--bare", str(origin))
    labelled.git("remote", "add", "origin", str(origin))
    (labelled.thread / "scratch/z.txt").write_text("z")
    r = hook(labelled, "session-end", {"cwd": str(labelled.thread), "reason": "clear"})
    assert (r.returncode, r.stdout) == (0, "")
    assert labelled.git("log", "-1", "--format=%s") == "ctx: save 26-11-28-PAY-1432-retry-queue"
    assert "threads/26-11-28-PAY-1432-retry-queue/scratch/z.txt" in \
        labelled.git("show", "--name-only", "--format=", "HEAD").split("\n")
    assert labelled.git_in(origin, "for-each-ref") == ""

def test_session_end_failure_is_logged_not_raised(labelled):
    (labelled.thread / "scratch/env.txt").write_text("token: abcd1234abcd1234abcd\n")
    head = labelled.git("rev-parse", "HEAD")
    r = hook(labelled, "session-end", {"cwd": str(labelled.thread)})
    assert r.returncode == 0 and labelled.git("rev-parse", "HEAD") == head
    assert "session-end 26-11-28-PAY-1432-retry-queue" in (labelled.root / ".git/ctx-hook.log").read_text()

def test_scripts_are_executable(home):
    for n in ("session-start", "pre-compact", "session-end", "pre-commit"):
        assert os.access(home.root / ".ctx/hooks" / n, os.X_OK)


# Beyond the plan's tests.

def test_pre_compact_prints_the_exact_instructions(home):
    r = hook(home, "pre-compact", {"cwd": str(home.open("retry-queue")), "trigger": "auto"})
    assert (r.returncode, r.stdout) == (0, PRE_COMPACT)

def test_payload_without_a_usable_cwd_falls_back_to_the_process_directory(home):
    d = home.open("retry-queue")
    for payload in ("", "[1, 2]", {"source": "clear"}, {"cwd": 7}, {"cwd": ""}):
        r = hook(home, "session-start", payload, cwd=d)
        assert r.returncode == 0 and r.stdout.startswith("# ctx brief: 26-12-11-retry-queue\n"), payload

def test_session_end_outside_a_thread_or_with_nothing_new_commits_nothing(home, tmp_path):
    d = home.open("retry-queue"); head = home.git("rev-parse", "HEAD")
    for cwd in (tmp_path, home.root, d):
        r = hook(home, "session-end", {"cwd": str(cwd), "reason": "prompt_input_exit"})
        assert (r.returncode, r.stdout, r.stderr) == (0, "", "")
    assert home.git("rev-parse", "HEAD") == head and not (home.root / ".git/ctx-hook.log").exists()

def test_session_end_logs_each_failure_as_one_line_and_stays_silent(home):
    d = home.open("retry-queue"); (d / "scratch/env.txt").write_text("token: abcd1234abcd1234abcd\n")
    for _ in range(2):
        r = hook(home, "session-end", {"cwd": str(d)})
        assert (r.returncode, r.stdout, r.stderr) == (0, "", "")
    lines = (home.root / ".git/ctx-hook.log").read_text().splitlines()
    assert len(lines) == 2 and lines[0] == lines[1]
    assert lines[0].startswith("2026-12-11T16:40:00 session-end 26-12-11-retry-queue: nothing saved: ")
    assert home.git("diff", "--cached", "--name-only") == ""         # nothing left staged

def test_session_end_gives_up_on_a_busy_home(home, monkeypatch):
    d = home.open("retry-queue"); (d / "scratch/a.txt").write_text("a\n")
    head = home.git("rev-parse", "HEAD")
    home.use_env(monkeypatch); monkeypatch.setattr(hooks, "LOCK_WAIT", 0.3)
    with gitio.locked(home.root):                   # another ctx holds the home's lock
        start = time.monotonic()
        assert hooks.run(Home(home.root), "session-end", d) == ""
        assert time.monotonic() - start < 3
    assert home.git("rev-parse", "HEAD") == head
    assert (home.root / ".git/ctx-hook.log").read_text() == \
        "2026-12-11T16:40:00 session-end 26-12-11-retry-queue: home busy; nothing committed\n"

def test_session_end_waits_8_seconds_for_the_lock_well_inside_its_15_second_budget():
    assert hooks.LOCK_WAIT == 8

def test_a_session_inside_a_thread_subdirectory_counts(home):
    d = home.open("retry-queue")
    assert hook(home, "pre-compact", {"cwd": str(d / "scratch")}).stdout == PRE_COMPACT

def test_unknown_hook_is_a_usage_error(home):
    for args in (("hook",), ("hook", "post-tool-use"), ("hook", "session-start", "extra")):
        r = home.run(*args)
        assert r.returncode == 1 and r.stderr.startswith("ctx: usage: ctx hook "), args

def test_input_left_open_is_not_waited_on():
    r, w = os.pipe()
    try:
        os.write(w, b'{"cwd": "/x"')
        start = time.monotonic()
        assert hooks.read_input(r, wait=0.3) == '{"cwd": "/x"'
        assert time.monotonic() - start < 2
    finally:
        os.close(r); os.close(w)

def test_input_is_read_until_a_whole_object_arrives_not_until_the_pipe_closes():
    r, w = os.pipe()
    try:
        os.write(w, b'{"cwd": "/x", "hook_event_name": "SessionStart"}\n')
        start = time.monotonic()
        assert json.loads(hooks.read_input(r, wait=5)) == {"cwd": "/x", "hook_event_name": "SessionStart"}
        assert time.monotonic() - start < 1
    finally:
        os.close(r); os.close(w)

def test_input_from_a_terminal_is_not_read():
    leader, terminal = pty.openpty()
    try:
        start = time.monotonic()
        assert hooks.read_input(terminal, wait=5) == ""
        assert time.monotonic() - start < 2
    finally:
        os.close(leader); os.close(terminal)


# Session end commits the thread's own directory, nothing else (final review I1).

def test_session_end_is_not_blocked_by_another_threads_broken_note(home):
    a = home.open("retry-queue"); home.open("flaky-login-test")
    home.note("half", title="Half written", summary="Missing its basis.", kinds=["bug"], basis="",
              source="26-12-11-flaky-login-test")
    (a / "scratch/a.txt").write_text("a\n")
    r = hook(home, "session-end", {"cwd": str(a), "reason": "clear"})
    assert (r.returncode, r.stdout, r.stderr) == (0, "", "")
    assert home.git("log", "-1", "--format=%s") == "ctx: save 26-12-11-retry-queue"
    assert home.git("show", "--name-only", "--format=", "HEAD") == "threads/26-12-11-retry-queue/scratch/a.txt"
    assert not (home.root / ".git/ctx-hook.log").exists()

def test_session_end_leaves_another_threads_note_and_the_index_uncommitted(home):
    a = home.open("retry-queue"); home.open("flaky-login-test")
    page = home.root / "knowledge/kinds/bug.md"; listed = page.read_text()
    home.note("drain", title="Drain first", summary="Workers need draining.", kinds=["bug"],
              source="26-12-11-flaky-login-test")
    (a / "scratch/a.txt").write_text("a\n")
    assert hook(home, "session-end", {"cwd": str(a)}).returncode == 0
    assert home.git("show", "--name-only", "--format=", "HEAD") == "threads/26-12-11-retry-queue/scratch/a.txt"
    assert home.git("status", "--porcelain") == "?? knowledge/notes/drain.md"
    assert page.read_text() == listed                   # no index rebuild


# A session whose working directory is the thread's worktree belongs to the thread (plan 2, decision 1).

def worktree_of(h):
    """Thread retry-queue with its worktree of repo:payments-api, made by `ctx worktree add`
    (which also labels the thread, so THREAD.md is left changed); `(thread, worktree)`.
    `ctx label new` commits the label's entry page itself."""
    h.origin_repo("payments-api", files={"src/retry.py": "DRAIN_TIMEOUT = 30\n"})
    r = h.run("label", "new", "repo:payments-api", "Card payments service.")
    assert r.returncode == 0, r.stderr
    d = h.open("retry-queue")
    r = h.run("worktree", "add", "payments-api", cwd=d)
    assert r.returncode == 0, r.stderr
    return d, Path(r.stdout.splitlines()[0])

def test_session_end_in_the_worktree_commits_the_thread(home):
    d, wt = worktree_of(home)
    assert home.git("status", "--porcelain", "--", "threads") == "M threads/26-12-11-retry-queue/THREAD.md"
    r = hook(home, "session-end", {"cwd": str(wt / "src"), "reason": "clear"})
    assert (r.returncode, r.stdout, r.stderr) == (0, "", "")
    assert home.git("log", "-1", "--format=%s") == "ctx: save 26-12-11-retry-queue"
    assert home.git("show", "--name-only", "--format=", "HEAD") == "threads/26-12-11-retry-queue/THREAD.md"
    assert home.git("status", "--porcelain", "--", "threads") == ""

def test_session_start_in_the_worktree_prints_the_threads_brief(home):
    d, wt = worktree_of(home)
    out = hook(home, "session-start", {"cwd": str(wt), "source": "clear"}).stdout
    assert out == home.run("brief", cwd=d).stdout and out.startswith("# ctx brief: 26-12-11-retry-queue\n")

def test_hooks_under_the_worktrees_root_but_in_no_thread_do_nothing(home):
    d, wt = worktree_of(home)
    head, stray = home.git("rev-parse", "HEAD"), home.tmp / "wt/no-such-thread/x"
    stray.mkdir(parents=True)
    for name in ("session-start", "pre-compact", "session-end"):
        r = hook(home, name, {"cwd": str(stray)})
        assert (r.returncode, r.stdout, r.stderr) == (0, "", ""), name
    assert home.git("rev-parse", "HEAD") == head and not (home.root / ".git/ctx-hook.log").exists()


# `ctx label new` commits its page, so a thread labelled with it can be committed at session end.

def test_a_thread_labelled_with_a_new_label_is_committed_at_session_end(home):
    assert home.run("label", "new", "repo:payments-api", "Card payments service.").returncode == 0
    d = home.open("retry-queue")
    assert home.run("label", "add", "repo:payments-api", cwd=d).returncode == 0
    r = hook(home, "session-end", {"cwd": str(d), "reason": "clear"})
    assert (r.returncode, r.stdout, r.stderr) == (0, "", "")
    assert home.git("log", "-1", "--format=%s") == "ctx: save 26-12-11-retry-queue"
    assert home.git("show", "--name-only", "--format=", "HEAD") == "threads/26-12-11-retry-queue/THREAD.md"
    assert home.git("status", "--porcelain") == ""
    assert not (home.root / ".git/ctx-hook.log").exists()


# A capture cut short leaves its drafts in the thread's filing/, where session end commits them.

def test_session_end_commits_the_drafts_with_the_thread_and_leaves_the_library(healthy):
    d = healthy.root / "threads/26-12-11-retry-queue"
    assert healthy.run("note", "new", "Second", "--summary", "Second note.", "--labels", "repo:payments-api",
                       "--basis", "observed", cwd=d).returncode == 0
    edited = Path(healthy.run("note", "edit", "retry-queue-drops-jobs", cwd=d).stdout.strip())
    edited.write_text(edited.read_text() + "Half written")
    library = tree_hash(healthy.root / "knowledge")
    r = hook(healthy, "session-end", {"cwd": str(d), "reason": "clear"})
    assert (r.returncode, r.stdout, r.stderr) == (0, "", "")
    assert healthy.git("show", "--name-only", "--format=", "HEAD").splitlines() == [
        "threads/26-12-11-retry-queue/filing/.base",
        "threads/26-12-11-retry-queue/filing/retry-queue-drops-jobs.md",
        "threads/26-12-11-retry-queue/filing/second.md"]
    assert healthy.git("status", "--porcelain") == "" and tree_hash(healthy.root / "knowledge") == library


def test_session_end_in_a_closed_threads_old_directory_does_nothing(home):
    d = home.open("retry-queue")
    set_section(d, "Outcome", "Fixed in the worker's shutdown path.")
    assert home.run("close", cwd=d).returncode == 0
    head = home.git("rev-parse", "HEAD")
    r = hook(home, "session-end", {"cwd": str(d), "reason": "other"})
    assert (r.returncode, r.stdout, r.stderr) == (0, "", "")
    assert home.git("rev-parse", "HEAD") == head and not (home.root / ".git/ctx-hook.log").exists()
