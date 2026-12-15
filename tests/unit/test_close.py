import json
import os
import re
import subprocess

import pytest

from ctxlib import lifecycle, save
from ctxlib.home import Home

from conftest import add, close, set_section, tree_hash

def test_close_moves_the_thread_and_keeps_what_the_design_says(done):
    r = close(done)
    assert r.returncode == 0, r.stderr
    assert r.stdout.splitlines()[0].startswith(f"closed {done.thread.name}, saved ")
    assert not done.thread.exists()
    assert sorted(p.name for p in done.closed.iterdir()) == ["LOG.md", "THREAD.md", "keep"]
    assert (done.closed / "keep/repro.sh").read_text() == "echo repro\n"
    text = (done.closed / "THREAD.md").read_text()
    assert "status: closed" in text and "closed: 2026-12-11" in text
    log = (done.closed / "LOG.md").read_text()
    assert log.rstrip().endswith("## 2026-12-11 16:40 close\nFixed in the worker's shutdown path.\nMerged on 2026-12-10.")
    assert done.git("log", "-1", "--format=%s") == f"ctx: close {done.thread.name}"
    assert done.git("status", "--porcelain") == "" and done.run("lint").stdout == "lint: clean\n"

def test_keep_moves_a_scratch_file_and_drop_deletes_a_kept_one(done):
    (done.thread / "scratch/sub").mkdir()
    (done.thread / "scratch/sub/final.md").write_text("The cause.\n")
    r = close(done, "--keep", "scratch/sub/final.md", "--drop", "keep/repro.sh")
    assert r.returncode == 0, r.stderr
    assert (done.closed / "keep/sub/final.md").read_text() == "The cause.\n"
    assert not (done.closed / "keep/repro.sh").exists() and not (done.closed / "scratch").exists()

@pytest.mark.parametrize("args,message", [
    (["--keep", "scratch/nope.md"], "--keep scratch/nope.md is not a file under scratch/"),
    (["--keep", "keep/repro.sh"], "--keep keep/repro.sh is not a file under scratch/"),
    (["--drop", "scratch/raw.log"], "--drop scratch/raw.log is not a file under keep/"),
    (["--drop", "../../CLAUDE.md"], "--drop ../../CLAUDE.md is not a file under keep/")])
def test_keep_and_drop_take_only_their_own_files(done, args, message):
    r = close(done, *args)
    assert r.returncode == 1 and r.stderr.strip() == "ctx: " + message and done.thread.is_dir()

def test_the_thread_is_no_longer_open(done):
    close(done)
    assert done.thread.name not in done.run("status").stdout
    assert done.run("__open", "retry-queue").returncode != 0

@pytest.mark.parametrize("prepare,message", [
    (lambda d: set_section(d.thread, "Outcome", ""), "Outcome is empty; write it in THREAD.md first"),
    (lambda d: d.run("note", "new", "Second", "--summary", "S.", "--labels", "repo:payments-api", "--basis", "observed", cwd=d.thread),
     "1 draft(s) in filing/; close with --base <commit>")])
def test_refusals_change_nothing(done, prepare, message):
    prepare(done)
    head = done.git("rev-parse", "HEAD")
    r = close(done)
    assert r.returncode == 1 and r.stderr.strip() == "ctx: " + message
    assert done.thread.is_dir() and not done.closed.exists() and done.git("rev-parse", "HEAD") == head
    assert not (done.thread / "LOG.md").read_text().rstrip().endswith("close")

def test_a_cited_keep_file_must_be_there(done):
    done.note("cites", title="Cites", summary="Cites a file.", repos=["payments-api"], source=done.thread.name,
              body=f"See thread:{done.thread.name}/keep/gone.sh\n")
    r = close(done)
    assert r.stderr.strip() == "ctx: knowledge/notes/cites.md cites keep/gone.sh, which this thread does not have"

def test_close_with_a_base_files_the_drafts(done):
    base = done.run("note", "base").stdout.strip()
    done.run("note", "new", "Second", "--summary", "S.", "--labels", "repo:payments-api", "--basis", "observed", cwd=done.thread)
    r = close(done, "--base", base)
    assert r.returncode == 0 and "filed: second" in r.stdout.splitlines()
    assert (done.root / "knowledge/notes/second.md").is_file() and done.closed.is_dir()

def test_a_refused_note_stops_the_close_and_saves_the_rest(done):
    base = done.run("note", "base").stdout.strip()
    other = done.open("other")
    for thread in (other, done.thread):
        done.run("note", "new", "Second", "--summary", "S.", "--labels", "repo:payments-api", "--basis", "observed", cwd=thread)
    assert done.run("save", "--base", base, cwd=other).returncode == 0
    r = close(done, "--base", base)
    assert r.returncode == 1 and r.stderr.strip() == "ctx: not closed: 1 note(s) refused; propose them again, then close again"
    assert r.stdout.splitlines()[0].startswith("saved ") and any(l.startswith("refused: knowledge/notes/second.md") for l in r.stdout.splitlines())
    assert done.thread.is_dir() and not done.closed.exists() and done.git("status", "--porcelain") == ""

def test_a_worktree_with_work_is_left_and_listed(done):
    add(done)
    (done.wt / "a.txt").write_text("a\n")
    r = close(done)
    assert r.returncode == 0 and r.stdout.splitlines()[-1] == f"left in place: payments-api  {done.wt}  1 uncommitted  0 unpushed"
    assert done.wt.is_dir() and "payments-api | retry-queue" in (done.closed / "THREAD.md").read_text()

def fill_to_the_cap(done):
    """Give `done` a worktree and pad its THREAD.md to the 100-line cap: the save before the close
    passes the check, and the Repo state line the close writes takes the closed copy over it, so
    the close commit itself is refused."""
    add(done)
    set_section(done.thread, "Status", "x")
    lines = len((done.thread / "THREAD.md").read_text().splitlines())
    set_section(done.thread, "Status", "\n".join(["x"] * (101 - lines)))
    assert len((done.thread / "THREAD.md").read_text().splitlines()) == 100

def test_a_refused_close_commit_puts_everything_back_but_the_save(done):
    fill_to_the_cap(done)
    before, head = {p: p.read_bytes() for p in done.thread.rglob("*") if p.is_file()}, done.git("rev-parse", "HEAD")
    r = close(done)
    assert r.returncode == 1
    assert r.stderr == (f"ctx: nothing saved: git commit failed: size-cap: closed/{done.thread.name}/THREAD.md: "
                        "101 lines; the cap is 100\n")
    assert {p: p.read_bytes() for p in done.thread.rglob("*") if p.is_file()} == before
    assert not done.closed.exists() and done.git("diff", "--cached", "--name-only") == ""
    assert done.git("rev-parse", "HEAD^") == head
    assert done.git("log", "-1", "--format=%s") == save.SAVE_SUBJECT.format(dated=done.thread.name)
    set_section(done.thread, "Status", "Done.")
    assert close(done).returncode == 0
    assert (done.closed / "LOG.md").read_text().count(" close\n") == 1

def test_check_lists_what_a_close_would_meet_and_changes_nothing(done):
    add(done)
    (done.wt / ".gitignore").write_text(".env\n")
    (done.wt / ".env").write_text("X=1\n")
    done.note("cites", title="Cites", summary="Cites a file.", repos=["payments-api"], source=done.thread.name,
              body=f"See thread:{done.thread.name}/keep/repro.sh and thread:{done.thread.name}/keep/gone.sh\n")
    before = done.git("status", "--porcelain")
    r = close(done, "--check")
    lines = r.stdout.splitlines()
    assert r.returncode == 0 and lines[:3] == [f"thread {done.thread.name}", "outcome: written", "drafts: none"]
    assert f"worktree: payments-api  {done.wt}  retry-queue  1 uncommitted  0 unpushed  1 ignored" in lines
    assert "ignored: payments-api  .env" in lines
    assert "file: keep/repro.sh  11 bytes  cited by cites" in lines and "file: scratch/raw.log  6 bytes" in lines
    assert "missing: keep/gone.sh  cited by cites" in lines and lines[-1] == "not ready: a cited keep file is missing"
    assert done.git("status", "--porcelain") == before and done.thread.is_dir()


# The other cases the brief names.

def test_drop_of_a_cited_file_is_refused(done):
    done.note("cites", title="Cites", summary="Cites a file.", repos=["payments-api"], source=done.thread.name,
              body=f"See thread:{done.thread.name}/keep/repro.sh\n")
    r = close(done, "--drop", "keep/repro.sh")
    assert (r.returncode, r.stderr.strip()) == \
        (1, "ctx: knowledge/notes/cites.md cites keep/repro.sh, which this thread does not have")
    assert (done.thread / "keep/repro.sh").is_file() and not done.closed.exists()

def test_a_citation_is_met_by_a_file_kept_at_the_close(done):
    # The note is a draft filed at the close, as the close skill makes it: the save before the
    # close commits the library as it is, and a note there citing keep/final.md would be refused.
    base = done.run("note", "base").stdout.strip()
    done.run("note", "new", "Cites", "--summary", "Cites a file.", "--labels", "repo:payments-api",
             "--basis", "observed", cwd=done.thread)
    with open(done.thread / "filing/cites.md", "a") as f:
        f.write(f"See thread:{done.thread.name}/keep/final.md\n")
    (done.thread / "scratch/final.md").write_text("The cause.\n")
    r = close(done, "--base", base, "--keep", "scratch/final.md")
    assert r.returncode == 0, r.stderr
    assert f"thread:{done.thread.name}/keep/final.md" in (done.root / "knowledge/notes/cites.md").read_text()
    assert (done.closed / "keep/final.md").is_file() and done.run("lint").stdout == "lint: clean\n"

def test_keep_onto_a_kept_name_is_refused(done):
    (done.thread / "scratch/repro.sh").write_text("echo other\n")
    r = close(done, "--keep", "scratch/repro.sh")
    assert (r.returncode, r.stderr.strip()) == (1, "ctx: keep/repro.sh already exists")
    assert (done.thread / "scratch/repro.sh").is_file() and not done.closed.exists()

def test_close_from_the_threads_worktree(done):
    add(done)
    r = done.run("close", cwd=done.wt / "src")
    assert r.returncode == 0, r.stderr
    assert done.closed.is_dir() and not done.thread.exists()
    assert r.stdout.splitlines()[-1] == f"left in place: payments-api  {done.wt}  0 uncommitted  0 unpushed"

def test_a_close_entry_already_logged_is_not_written_again(done):
    assert done.run("log", "close", "Fixed in the shutdown path.", cwd=done.thread).returncode == 0
    assert close(done).returncode == 0
    log = (done.closed / "LOG.md").read_text()
    assert log.count(" close\n") == 1 and log.endswith(" close\nFixed in the shutdown path.\n")

@pytest.mark.parametrize("remote,args,ending", [
    ("home.git", [], ", pushed to origin"),
    ("missing.git", [], ", not pushed: .+"),
    ("missing.git", ["--no-push"], "")])
def test_the_first_line_says_whether_the_home_was_pushed(done, remote, args, ending):
    if remote == "home.git":
        subprocess.run(["git", "init", "--bare", "-q", str(done.tmp / remote)], check=True)
    done.git("remote", "add", "origin", str(done.tmp / remote))
    r = close(done, *args)
    assert r.returncode == 0, r.stderr
    assert re.fullmatch(rf"closed {done.thread.name}, saved [0-9a-f]{{7}}{ending}", r.stdout.splitlines()[0])
    if remote == "home.git":
        assert done.git_in(done.tmp / remote, "log", "-1", "--format=%s") == f"ctx: close {done.thread.name}"

def test_check_ends_ready_when_nothing_stands_in_the_way(done):
    assert close(done, "--check").stdout.splitlines() == [
        f"thread {done.thread.name}", "outcome: written", "drafts: none",
        "file: keep/repro.sh  11 bytes", "file: scratch/raw.log  6 bytes", "ready"]

def test_check_names_every_reason_it_is_not_ready(done):
    set_section(done.thread, "Outcome", "")
    done.note("cites", title="Cites", summary="Cites a file.", repos=["payments-api"], source=done.thread.name,
              body=f"See thread:{done.thread.name}/keep/gone.sh\n")
    done.run("note", "new", "Second", "--summary", "S.", "--labels", "repo:payments-api", "--basis", "observed",
             cwd=done.thread)
    lines = close(done, "--check").stdout.splitlines()
    assert lines[1:3] == ["outcome: empty", "drafts: second"]
    assert lines[-1] == "not ready: Outcome is empty; a cited keep file is missing"


# Carried from the review of ctx close.

def test_a_worktree_git_cannot_read_is_a_notice(done):
    add(done)
    (done.wt / ".git").write_text("gitdir: /nowhere\n")
    r = close(done)
    assert r.returncode == 0 and r.stdout.startswith(f"closed {done.thread.name}, saved ")
    assert r.stderr == (f"ctx: Repo state not updated: {done.wt} could not be read (fatal: gitfile does not "
                        f"point to a valid repository: {os.path.realpath(done.wt / '.git')})\n")

def test_a_refused_close_commit_with_a_base_puts_the_filed_draft_back(done):
    base = done.run("note", "base").stdout.strip()
    done.run("note", "new", "Second", "--summary", "S.", "--labels", "repo:payments-api", "--basis", "observed",
             cwd=done.thread)
    draft = (done.thread / "filing/second.md").read_bytes()
    fill_to_the_cap(done)
    library, head = tree_hash(done.root / "knowledge"), done.git("rev-parse", "HEAD")
    r = close(done, "--base", base)
    assert r.returncode == 1
    assert r.stderr == (f"ctx: nothing saved: git commit failed: size-cap: closed/{done.thread.name}/THREAD.md: "
                        "101 lines; the cap is 100\n")
    assert done.git("rev-parse", "HEAD^") == head               # the save passed, so the draft was filed
    assert (done.thread / "filing/second.md").read_bytes() == draft and not done.closed.exists()
    assert tree_hash(done.root / "knowledge") == library
    assert not list((done.root / ".git").glob("ctx-close-*"))

def test_ctrl_c_during_the_close_commit_puts_everything_back_but_the_save(done, monkeypatch):
    done.use_env(monkeypatch)
    base = done.run("note", "base").stdout.strip()
    done.run("note", "new", "Second", "--summary", "S.", "--labels", "repo:payments-api", "--basis", "observed",
             cwd=done.thread)
    (done.thread / "scratch/findings.md").write_text("Written in the last session.\n")
    before, head = tree_hash(done.root), done.git("rev-parse", "HEAD")
    commit = save.commit_with_library

    def interrupted(home, thread_dirs, subject, undo, **kw):
        if subject == lifecycle.CLOSE_SUBJECT.format(dated=done.thread.name):
            raise KeyboardInterrupt
        return commit(home, thread_dirs, subject, undo, **kw)
    monkeypatch.setattr(save, "commit_with_library", interrupted)
    home = Home(done.root)
    with pytest.raises(KeyboardInterrupt):
        lifecycle.close(home, done.thread, save.base_commit(home, base))
    assert tree_hash(done.root) == before and not list((done.root / ".git").glob("ctx-close-*"))
    assert done.git("rev-parse", "HEAD^") == head and done.git("status", "--porcelain") == ""
    assert done.git("log", "-1", "--format=%s") == save.SAVE_SUBJECT.format(dated=done.thread.name)


# A close saves the thread before it drops anything.

def test_a_file_dropped_at_the_close_is_in_the_commit_before_it(done):
    (done.thread / "scratch/findings.md").write_text("Written in the last session.\n")
    dated = done.thread.name
    assert close(done).returncode == 0
    assert done.git("show", f"HEAD^:threads/{dated}/scratch/findings.md") == "Written in the last session."
    assert done.git("log", "-1", "--format=%s", "HEAD^").strip() == save.SAVE_SUBJECT.format(dated=dated)

def test_a_close_with_nothing_uncommitted_makes_one_commit(done):
    done.run("save", "--no-push", cwd=done.thread)
    before = int(done.git("rev-list", "--count", "HEAD"))
    assert close(done).returncode == 0
    assert int(done.git("rev-list", "--count", "HEAD")) == before + 1

def test_a_close_whose_first_save_is_refused_changes_nothing(done):
    (done.thread / "scratch/creds.txt").write_text("password: " + "hunter2hunter2hunter2" + "\n")
    head = done.git("rev-parse", "HEAD")
    r = close(done)
    assert r.returncode == 1 and "scratch/creds.txt" in r.stderr
    assert done.thread.is_dir() and not (done.root / "closed" / done.thread.name).exists()
    assert done.git("rev-parse", "HEAD") == head
