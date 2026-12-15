from pathlib import Path

from conftest import add, set_section, tree_hash

def test_a_thread_from_open_to_restore(wt):
    """The design's lifecycle round trip, with no model: every step through ctx."""
    t = wt.thread
    assert wt.run("label", "add", "repo:payments-api", cwd=t).returncode == 0
    set_section(t, "Goal", "Stop the retry queue dropping jobs during deploys.")
    assert add(wt).returncode == 0
    assert wt.run("log", "checkpoint", "Reproduced the drop.", cwd=t).returncode == 0
    assert wt.run("save", "--checkpoint", cwd=t).returncode == 0
    base = wt.run("note", "base").stdout.strip()
    draft = Path(wt.run("note", "new", "Drain workers before a deploy", "--summary", "Workers must drain first.",
                        "--labels", "repo:payments-api", "--basis", "observed", cwd=t).stdout.strip())
    draft.write_text(draft.read_text() + "Set WORKER_DRAIN=1.\n")
    assert wt.run("log", "capture", "added drain-workers-before-a-deploy", cwd=t).returncode == 0
    assert "filed: drain-workers-before-a-deploy" in wt.run("save", "--base", base, cwd=t).stdout
    (t / "keep/repro.sh").write_text("echo repro\n")
    set_section(t, "Outcome", "Fixed in the worker's shutdown path.")
    assert wt.run("worktree", "remove", "payments-api", cwd=t).returncode == 0
    assert wt.run("close", cwd=t).returncode == 0
    closed = wt.root / "closed" / t.name
    before = tree_hash(closed)
    assert wt.run("archive", "retry-queue").returncode == 0 and not closed.exists()
    assert wt.run("lint").stdout == "lint: clean\n"                     # the note's source is in archive.md
    assert wt.run("restore", t.name).returncode == 0 and tree_hash(closed) == before
    assert wt.run("reopen", "retry-queue", herdr=False).stdout == f"{t}\n"
    assert add(wt).stdout.splitlines()[1] == "branch retry-queue: checked out (it already existed)"
    assert wt.run("lint").stdout == "lint: clean\n"
    kinds = [l.rsplit(" ", 1)[1] for l in (t / "LOG.md").read_text().splitlines() if l.startswith("## ")]
    assert kinds == ["created", "checkpoint", "capture", "close", "reopened"]

def test_a_cloned_home_resumes_an_open_thread(healthy, tmp_path):
    """Day one on a new laptop: clone, install, and the thread is there."""
    clone = tmp_path / "second laptop" / "home"
    clone.parent.mkdir()
    healthy.git_in(healthy.tmp, "clone", "-q", str(healthy.root), str(clone))
    ctx = [str(clone / ".ctx/bin/ctx")]
    settings, bindir = tmp_path / "cfg2/settings.json", tmp_path / "bin2"
    r = healthy._exec(ctx + ["install", "--settings", str(settings), "--bin-dir", str(bindir)])
    assert r.returncode == 0, r.stderr
    thread = clone / "threads/26-12-11-retry-queue"
    brief = healthy._exec([str(bindir / "ctx"), "brief"], cwd=thread)
    assert brief.stdout.startswith("# ctx brief: 26-12-11-retry-queue\n") and "knowledge/notes/retry-queue-drops-jobs.md" in brief.stdout
    (thread / "scratch/x.txt").write_text("x\n")
    saved = healthy._exec([str(bindir / "ctx"), "save", "--no-push"], cwd=thread)
    assert saved.returncode == 0 and saved.stdout.startswith("saved ")
    assert str(clone) in settings.read_text() and str(healthy.root) not in settings.read_text()
