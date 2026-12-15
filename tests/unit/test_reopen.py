import os
import pty
import subprocess

import pytest

from conftest import add, close, set_section, tree_hash

def test_reopen_brings_the_thread_back(done):
    close(done)
    r = done.run("reopen", "retry-queue", herdr=False)
    assert r.returncode == 0 and r.stdout == f"{done.thread}\n"
    assert sorted(p.name for p in done.thread.iterdir()) == ["CLAUDE.md", "LOG.md", "THREAD.md", "keep", "scratch"]
    text = (done.thread / "THREAD.md").read_text()
    assert "status: open" in text and "\nclosed:\n" in text
    assert (done.thread / "LOG.md").read_text().rstrip().endswith("reopened")
    assert (done.thread / "keep/repro.sh").is_file() and not done.closed.exists()
    assert done.git("log", "-1", "--format=%s") == f"ctx: reopen {done.thread.name}"
    assert done.git("status", "--porcelain") == "" and done.run("lint").stdout == "lint: clean\n"
    assert done.run("brief", cwd=done.thread).stdout.startswith(f"# ctx brief: {done.thread.name}\n")

def test_reopen_inside_herdr_opens_the_workspace(done):
    close(done)
    r = done.run("reopen", done.thread.name)                     # the dated name works too
    assert r.returncode == 0 and r.stdout == f"{done.thread.name}\n"
    assert any("workspace create" in " ".join(call) and done.thread.name in call for call in done.herdr_calls())

@pytest.mark.parametrize("name,message", [("no-such", "no closed thread no-such"), ("retry-queue", "retry-queue is already open")])
def test_reopen_refusals(done, name, message):
    r = done.run("reopen", name)
    assert r.returncode == 1 and r.stderr.strip() == "ctx: " + message

def test_a_closed_name_without_a_terminal_never_prompts(done):
    close(done)
    r = done.run("retry-queue", input="y\n")
    assert r.returncode == 1 and r.stdout == ""
    assert r.stderr.strip() == "ctx: retry-queue is closed; to reopen it run: ctx reopen retry-queue"
    assert done.closed.is_dir()

def in_a_terminal(h, name, answer):
    """Run `ctx <name>` with a pseudo-terminal as stdin and stderr; what it wrote there, and its status."""
    master, slave = pty.openpty()
    p = subprocess.Popen([str(h.bin / "ctx"), name], stdin=slave, stderr=slave, stdout=subprocess.PIPE,
                         env=h._env(herdr=False), cwd=h.tmp)
    os.write(master, answer.encode())
    out, _ = p.communicate(timeout=30)
    shown = os.read(master, 4096).decode()      # macOS drops what is unread once no slave is open
    os.close(slave)
    os.close(master)
    return p.returncode, out.decode(), shown

def test_in_a_terminal_yes_reopens(done):
    close(done)
    status, out, shown = in_a_terminal(done, "retry-queue", "y\n")
    assert status == 0 and out == f"{done.thread}\n" and done.thread.is_dir()
    assert f"{done.thread.name} was closed on 2026-12-11. Reopen it? [y/N] " in shown

@pytest.mark.parametrize("answer", ["n\n", "\n", "maybe\n"])
def test_in_a_terminal_anything_else_leaves_it_closed(done, answer):
    close(done)
    status, out, shown = in_a_terminal(done, "retry-queue", answer)
    assert status == 1 and out == "" and "ctx: left closed" in shown and done.closed.is_dir()


# The other cases the brief names.

def test_a_reopened_threads_worktree_comes_back_on_the_recorded_branch(done):
    assert add(done, "--branch", "fix-drain").returncode == 0
    assert done.run("save", "--checkpoint", cwd=done.thread).returncode == 0  # records fix-drain in Repo state
    # /ctx-close's order: the worktree is removed, then the thread is closed.
    assert done.run("worktree", "remove", "payments-api", cwd=done.thread).returncode == 0
    assert close(done).returncode == 0
    assert done.run("reopen", "retry-queue").returncode == 0
    r = add(done)
    assert r.returncode == 0, r.stderr
    assert r.stdout.splitlines() == [str(done.wt), "branch fix-drain: checked out (it already existed)"]

def test_reopening_restarts_the_closed_day(done):
    close(done)
    assert done.run("reopen", "retry-queue").returncode == 0
    r = done.run("close", cwd=done.thread, now="2027-02-01T09:00:00")
    assert r.returncode == 0, r.stderr
    assert "closed: 2027-02-01" in (done.closed / "THREAD.md").read_text()
    events = [line.split()[-1] for line in (done.closed / "LOG.md").read_text().splitlines() if line.startswith("## ")]
    assert events[-3:] == ["close", "reopened", "close"]

def test_two_reopens_at_once_make_one_commit(done):
    close(done)
    commits = int(done.git("rev-list", "--count", "HEAD"))
    procs = [done.popen("reopen", "retry-queue") for _ in range(2)]
    results = sorted((p.wait(), p.stderr.read()) for p in procs)
    assert results == [(0, ""), (1, "ctx: retry-queue is already open\n")]
    assert int(done.git("rev-list", "--count", "HEAD")) == commits + 1
    assert sum(c[:2] == ["workspace", "create"] for c in done.herdr_calls()) == 1

def test_a_refused_commit_leaves_it_closed(done):
    close(done)
    set_section(done.closed, "Status", "x\n" * 120)              # over the 100-line cap: the check refuses
    before = tree_hash(done.root)
    r = done.run("reopen", "retry-queue")
    assert r.returncode == 1 and r.stderr.startswith("ctx: ") and done.herdr_calls() == []
    assert tree_hash(done.root) == before and done.git("diff", "--cached", "--name-only") == ""
    assert not done.thread.exists() and not list((done.root / ".git").glob("ctx-reopen-*"))

def test_help_shows_reopen(home):
    out = home.run("help").stdout.splitlines()
    assert out[0] == ("usage: ctx <name>        open the thread <name> (letters, digits, hyphens), resume it, "
                      "or offer to reopen it")
    assert any(line.split() == ["reopen", "<thread>", *"bring a closed thread back and open its workspace".split()]
               for line in out)
    assert all(len(line) <= 120 for line in out)
