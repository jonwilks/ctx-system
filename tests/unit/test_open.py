import fcntl
import time
from datetime import date

import pytest

from ctxlib import gitio, threads
from ctxlib.errors import CtxError
from ctxlib.frontmatter import parse
from ctxlib.home import Home

from conftest import close


def test_new_thread_files(home):
    d = home.open("PAY-1432-retry-queue")
    assert d == home.root / "threads/26-12-11-PAY-1432-retry-queue"
    assert sorted(p.name for p in d.iterdir()) == ["CLAUDE.md", "LOG.md", "THREAD.md", "keep", "scratch"]
    meta, body = parse((d / "THREAD.md").read_text())
    assert (meta["thread"], meta["ticket"], meta["status"], meta["created"], meta["closed"]) == \
        ("26-12-11-PAY-1432-retry-queue", "PAY-1432", "open", "2026-12-11", "")
    assert body.startswith("## Goal\n") and "## Outcome" in body
    assert (d / "LOG.md").read_text() == "# Log: 26-12-11-PAY-1432-retry-queue\n\n## 2026-12-11 16:40 created\n"
    assert "@THREAD.md" in (d / "CLAUDE.md").read_text()

def test_plain_name_has_no_ticket(home):
    assert parse((home.open("retry-queue") / "THREAD.md").read_text())[0]["ticket"] == ""

def test_committed_and_clean(home):
    home.open("retry-queue")
    assert home.git("log", "-1", "--format=%s") == "ctx: open 26-12-11-retry-queue"
    assert home.git("status", "--porcelain") == ""

def test_same_name_next_day_resumes(home):
    first = home.open("retry-queue")
    again = home.open("retry-queue", now="2026-12-12T09:00:00")
    assert again == first and len(list((home.root / "threads").glob("*retry-queue"))) == 1
    assert home.git("rev-list", "--count", "HEAD") == "2"

def test_case_differs_resolves_to_existing(home):
    assert home.open("Retry-Queue") == home.open("retry-queue")

def test_a_closed_name_is_status_3_with_its_dated_name_and_closed_day(done):
    close(done)
    r = done.run("__open", "retry-queue")
    assert (r.returncode, r.stdout, r.stderr) == (3, f"{done.thread.name}\t2026-12-11\n", "")

@pytest.mark.parametrize("name,msg", [("save", "'save' is a ctx command"),
                                      ("bad_name", "invalid thread name: bad_name"),
                                      ("-x", "invalid thread name: -x")])
def test_bad_names(home, name, msg):
    r = home.run("__open", name)
    assert r.returncode == 1 and r.stderr.strip() == "ctx: " + msg
    assert list((home.root / "threads").glob("2*")) == []

def test_unrelated_staged_file_is_left_alone(home):
    (home.root / "mine.txt").write_text("x"); home.git("add", "mine.txt")
    home.open("retry-queue")
    assert home.git("status", "--porcelain") == "A  mine.txt"
    assert "mine.txt" not in home.git("show", "--name-only", "--format=", "HEAD")


# Beyond the brief.

THREAD_MD = """---
thread: 26-12-11-retry-queue
ticket:
status: open
repos: []
domains: []
kind:
created: 2026-12-11
closed:
---
## Goal

## Status

## Next step

## In flight

## Ruled out

## Decisions

## Open questions

## Pointers

## Repo state

## To capture

## Outcome
"""

CLAUDE_MD = """# Thread

This directory is one work thread in a ctx home.

@THREAD.md

If the line above did not load the file for you, read `THREAD.md` beside this
file now. Then, if no ctx brief has appeared in this session, run `ctx brief`
and follow what it prints. In an agent without a session-end hook, run
`ctx save` before you stop.
"""

def test_files_are_exactly_the_templates_filled_in(home):
    d = home.open("retry-queue")
    assert (d / "THREAD.md").read_text() == THREAD_MD
    assert (d / "CLAUDE.md").read_text() == CLAUDE_MD

def test_prints_dated_name_and_absolute_path(home):
    r = home.run("__open", "retry-queue")
    assert (r.returncode, r.stderr) == (0, "")
    assert r.stdout == f"26-12-11-retry-queue\t{home.root}/threads/26-12-11-retry-queue\n"

def test_keep_and_scratch_are_tracked_so_a_clone_has_them(home):
    home.open("retry-queue")
    assert home.git("ls-files", "threads/26-12-11-retry-queue").splitlines() == [
        "threads/26-12-11-retry-queue/CLAUDE.md", "threads/26-12-11-retry-queue/LOG.md",
        "threads/26-12-11-retry-queue/THREAD.md", "threads/26-12-11-retry-queue/keep/.gitkeep",
        "threads/26-12-11-retry-queue/scratch/.gitkeep"]

def test_commit_is_dated_by_the_ctx_clock(home):
    home.open("retry-queue", now="2026-11-28T09:15:00")
    assert home.git("log", "-1", "--format=%ad|%cd", "--date=format:%Y-%m-%d %H:%M") == \
        "2026-11-28 09:15|2026-11-28 09:15"

def test_resume_keeps_the_original_date_and_files(home):
    d = home.open("retry-queue"); (d / "scratch/a.txt").write_text("mine")
    assert home.open("retry-queue", now="2027-01-05T10:00:00") == d
    assert (d / "scratch/a.txt").read_text() == "mine"
    assert parse((d / "THREAD.md").read_text())[0]["created"] == "2026-12-11"

def test_a_closed_name_is_found_whatever_its_case(done):
    close(done)
    r = done.run("__open", "Retry-Queue")
    assert (r.returncode, r.stdout, r.stderr) == (3, f"{done.thread.name}\t2026-12-11\n", "")
    assert list((done.root / "threads").glob("2*")) == []

@pytest.mark.parametrize("name,msg", [
    ("Save", "'Save' is a ctx command"),                      # reserved words ignore case, like names
    ("a" * 61, "invalid thread name: " + "a" * 61),
    ("retry queue", "invalid thread name: retry queue"),
    ("café", "invalid thread name: café"),
    ("", "invalid thread name: "),
])
def test_more_bad_names(home, name, msg):
    r = home.run("__open", name)
    assert r.returncode == 1 and r.stderr.strip() == ("ctx: " + msg).strip()
    assert list((home.root / "threads").glob("2*")) == []

def test_sixty_characters_is_allowed(home):
    assert home.open("a" * 60).name == "26-12-11-" + "a" * 60

def test_a_dated_name_in_the_archive_is_never_reused(home):
    (home.root / "archive.md").write_text(
        "26-12-11-retry-queue |  | 2026-12-11..2026-12-11 |  | Done. |  | 0123abc\n")
    r = home.run("__open", "retry-queue")
    assert r.returncode == 1
    assert r.stderr.strip() == "ctx: 26-12-11-retry-queue is in archive.md; pick another name"
    assert list((home.root / "threads").glob("2*")) == []
    assert home.open("retry-queue", now="2026-12-12T09:00:00").name == "26-12-12-retry-queue"

@pytest.mark.parametrize("args", [(), ("a", "b")])
def test_open_usage(home, args):
    r = home.run("__open", *args)
    assert r.returncode == 1 and r.stderr.strip() == "ctx: usage: ctx __open <name>"

def test_concurrent_opens_make_one_thread_and_one_commit(home):
    procs = [home.popen("__open", "retry-queue") for _ in range(3)]
    outs = [p.communicate() for p in procs]
    assert [p.returncode for p in procs] == [0, 0, 0], outs
    assert len({out for out, _ in outs}) == 1
    assert len(list((home.root / "threads").glob("2*"))) == 1
    assert home.git("rev-list", "--count", "HEAD") == "2"


@pytest.mark.parametrize("name,ticket", [
    ("PAY-1432-retry-queue", "PAY-1432"), ("PAY-1432", "PAY-1432"), ("A1-2-x", "A1-2"),
    ("retry-queue", ""), ("pay-1432-x", ""), ("PAY-1432x", ""), ("P-1-x", ""), ("PAY-", ""),
    ("X-PAY-1432", ""), ("PAY-14-32", "PAY-14"),
])
def test_ticket_of(name, ticket):
    assert threads.ticket_of(name) == ticket

def test_dated_and_typed_names():
    assert threads.dated_name("retry-queue", date(2026, 1, 5)) == "26-01-05-retry-queue"
    assert threads.typed_name("26-01-05-retry-queue") == "retry-queue"

def test_find(home):
    h = Home.require(home.root)
    a = home.open("retry-queue"); b = home.open("flaky-login-test")
    b.rename(h.closed / b.name)
    (h.threads / "abcdefgh-lost-queue").mkdir()         # no date prefix: not a thread
    assert threads.find(h, "RETRY-queue") == ("open", a)
    assert threads.find(h, "flaky-login-test") == ("closed", h.closed / b.name)
    assert threads.find(h, "queue") is None and threads.find(h, "lost-queue") is None


def test_read_and_write_meta_keep_the_body(home):
    d = home.open("retry-queue")
    meta, body = threads.read_meta(d)
    meta["kind"] = "bug"; meta["repos"] = ["payments-api"]
    threads.write_meta(d, meta)
    assert threads.read_meta(d) == (meta, body)
    assert (d / "THREAD.md").read_text() == THREAD_MD.replace("kind:\n", "kind: bug\n") \
                                                     .replace("repos: []", "repos: [payments-api]")

@pytest.mark.parametrize("text", [
    "--\nthread: 26-12-11-retry-queue\n---\n## Goal\n",         # damaged opening line
    "thread: 26-12-11-retry-queue\n---\n## Goal\n",             # opening line missing
    "## Goal\n",
    "---\n---\n## Goal\n",                                       # fences but no keys
])
def test_a_thread_file_without_frontmatter_is_unreadable(home, text):
    d = home.open("retry-queue"); (d / "THREAD.md").write_text(text)
    with pytest.raises(CtxError, match="THREAD.md has no frontmatter$") as e:
        threads.read_meta(d)
    assert str(d / "THREAD.md") in str(e.value)
    with pytest.raises(CtxError, match="no frontmatter"):
        threads.write_meta(d, {"thread": "26-12-11-retry-queue", "status": "open"})
    assert (d / "THREAD.md").read_text() == text

def test_a_frontmatter_error_names_the_file(home):
    d = home.open("retry-queue"); (d / "THREAD.md").write_text("---\nthread 26\n---\n")
    with pytest.raises(CtxError) as e:
        threads.read_meta(d)
    assert str(e.value) == f"{d / 'THREAD.md'}: line 2: expected 'key: value'"

def test_a_missing_thread_file_is_a_ctx_error(home):
    d = home.open("retry-queue"); (d / "THREAD.md").unlink()
    with pytest.raises(CtxError, match="^cannot read .*THREAD.md: "):
        threads.read_meta(d)


def test_locked_holds_an_exclusive_lock_until_the_block_ends(home):
    lock = home.root / ".git/ctx.lock"
    with gitio.locked(home.root):
        with open(lock) as f, pytest.raises(BlockingIOError):
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    with open(lock) as f:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)

def test_locked_with_a_timeout_gives_up_when_the_home_is_busy(home):
    with gitio.locked(home.root):
        start = time.monotonic()
        with pytest.raises(gitio.HomeBusy, match="^the home is busy: "):
            with gitio.locked(home.root, timeout=0.2):
                pass
        assert 0.2 <= time.monotonic() - start < 2
    with gitio.locked(home.root, timeout=0.2):      # free again: taken at once
        pass

def test_commit_with_nothing_to_commit(home, monkeypatch):
    home.use_env(monkeypatch)
    head = home.git("rev-parse", "HEAD")
    assert gitio.commit(home.root, ["archive.md"], "ctx: x") is None
    sha = gitio.commit(home.root, ["archive.md"], "ctx: empty", allow_empty=True)
    assert sha == home.git("rev-parse", "HEAD") != head
    assert home.git("log", "-1", "--format=%s") == "ctx: empty"

def test_commit_only_its_own_paths(home, monkeypatch):
    home.use_env(monkeypatch)
    (home.root / "archive.md").write_text(          # a receipt in form: the pre-commit check judges it
        "26-12-11-x | - | 2026-12-11..2026-12-11 | - | - | - | " + "0" * 40 + "\n")
    (home.root / "mine.txt").write_text("m")
    home.git("add", "mine.txt")
    (home.root / "CLAUDE.md").write_text("changed, not staged\n")
    sha = gitio.commit(home.root, [home.root / "archive.md"], "ctx: archive")
    assert home.git("show", "--name-only", "--format=", sha) == "archive.md"
    assert gitio.git(home.root, "status", "--porcelain") == " M CLAUDE.md\nA  mine.txt\n"

def test_commit_with_no_paths_is_nothing(home, monkeypatch):
    home.use_env(monkeypatch)
    (home.root / "mine.txt").write_text("m"); home.git("add", "mine.txt")
    head = home.git("rev-parse", "HEAD")
    assert gitio.commit(home.root, [], "ctx: x") is None
    assert gitio.commit(home.root, [], "ctx: x", allow_empty=True) is None
    assert home.git("rev-parse", "HEAD") == head and home.git("status", "--porcelain") == "A  mine.txt"

def test_git_failure_is_a_ctx_error(home):
    with pytest.raises(CtxError, match="^git rev-parse failed: "):
        gitio.git(home.root, "rev-parse", "no-such-ref")
    assert gitio.git(home.root, "rev-parse", "--verify", "-q", "no-such-ref", check=False) == ""


# A failed `ctx: open` commit (the pre-commit check can refuse it).

FAILING_HOOK = "#!/bin/sh\necho 'refused by the test hook' >&2\nexit 1\n"


def failing_hook(home) -> str:
    """Make the home's pre-commit hook fail; returns the hook's own text, to restore."""
    hook = home.root / ".git/hooks/pre-commit"
    ours = hook.read_text()
    hook.write_text(FAILING_HOOK)
    return ours

def test_a_failed_open_commit_is_reported_and_the_directory_kept(home):
    failing_hook(home)
    r = home.run("__open", "retry-queue")
    assert (r.returncode, r.stdout) == (1, "")
    assert len(r.stderr.splitlines()) == 1
    assert r.stderr.startswith("ctx: 26-12-11-retry-queue is not committed: git commit failed: ")
    assert "refused by the test hook" in r.stderr
    d = home.root / "threads/26-12-11-retry-queue"
    assert sorted(p.name for p in d.iterdir()) == ["CLAUDE.md", "LOG.md", "THREAD.md", "keep", "scratch"]
    assert home.git("log", "--format=%s") == "ctx: init"

def test_a_failed_open_commit_leaves_nothing_staged(home):
    failing_hook(home)
    assert home.run("__open", "retry-queue").returncode == 1
    assert home.git("status", "--porcelain", "--untracked-files=all").splitlines() == [
        f"?? threads/26-12-11-retry-queue/{name}"
        for name in ("CLAUDE.md", "LOG.md", "THREAD.md", "keep/.gitkeep", "scratch/.gitkeep")]

def test_the_next_open_commits_the_thread_then_resumes_it(home):
    ours = failing_hook(home)
    assert home.run("__open", "retry-queue").returncode == 1
    (home.root / ".git/hooks/pre-commit").write_text(ours)
    r = home.run("__open", "retry-queue", now="2026-12-12T09:00:00")
    assert (r.returncode, r.stderr) == (0, "")
    assert r.stdout == f"26-12-11-retry-queue\t{home.root}/threads/26-12-11-retry-queue\n"
    assert home.git("log", "--format=%s").splitlines() == ["ctx: open 26-12-11-retry-queue", "ctx: init"]
    assert home.git("status", "--porcelain") == ""
    home.open("retry-queue")                            # committed now: a plain resume
    assert home.git("rev-list", "--count", "HEAD") == "2"

def test_a_retry_that_fails_again_does_not_resume(home):
    failing_hook(home)
    assert home.run("__open", "retry-queue").returncode == 1
    r = home.run("__open", "retry-queue")
    assert (r.returncode, r.stdout) == (1, "")
    assert r.stderr.startswith("ctx: 26-12-11-retry-queue is not committed: ") and len(r.stderr.splitlines()) == 1
    assert home.git("log", "--format=%s") == "ctx: init"
