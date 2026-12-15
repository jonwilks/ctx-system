import json
import os
import shutil

import pytest

from conftest import add

def test_add_makes_a_worktree_on_a_new_branch_with_no_upstream(wt):
    before = (wt.git_in(wt.checkout, "rev-parse", "HEAD"), wt.git_in(wt.checkout, "rev-parse", "--abbrev-ref", "HEAD"))
    r = add(wt)
    assert r.returncode == 0, r.stderr
    assert r.stdout.splitlines() == [str(wt.wt), "branch retry-queue: new, from origin/main"]
    assert wt.git_in(wt.wt, "rev-parse", "--abbrev-ref", "HEAD") == "retry-queue"
    assert wt.git_in(wt.wt, "for-each-ref", "--format=%(upstream)", "refs/heads/retry-queue") == ""
    assert (wt.wt / "src/retry.py").read_text() == "DRAIN_TIMEOUT = 30\n"
    after = (wt.git_in(wt.checkout, "rev-parse", "HEAD"), wt.git_in(wt.checkout, "rev-parse", "--abbrev-ref", "HEAD"))
    assert after == before and wt.git_in(wt.checkout, "status", "--porcelain") == ""

def test_add_starts_from_the_freshly_fetched_default_branch(wt):
    sha = wt.upstream_commit("payments-api", "NEW.md", "new\n")
    assert add(wt).returncode == 0
    assert wt.git_in(wt.wt, "rev-parse", "HEAD") == sha
    assert wt.git_in(wt.checkout, "rev-parse", "HEAD") != sha

def test_add_labels_the_thread_and_says_so(wt):
    r = add(wt)
    assert "ctx: added label repo:payments-api to this thread" in r.stderr.splitlines()
    assert "repos: [payments-api]" in (wt.thread / "THREAD.md").read_text()
    assert "added label" not in add(wt).stderr

def test_add_twice_is_the_same_worktree(wt):
    add(wt)
    r = add(wt)
    assert r.returncode == 0 and r.stdout.splitlines() == [str(wt.wt), "branch retry-queue: worktree was already there"]

def test_add_with_a_branch_name(wt):
    r = add(wt, "--branch", "fix/PAY-1432-drain")
    assert r.stdout.splitlines()[1] == "branch fix/PAY-1432-drain: new, from origin/main"

def test_add_checks_out_a_branch_that_is_on_the_remote(wt):
    sha = wt.upstream_commit("payments-api", "X.md", "x\n", branch="feature-x")
    r = add(wt, "--branch", "feature-x")
    assert r.stdout.splitlines()[1] == "branch feature-x: checked out from origin/feature-x"
    assert wt.git_in(wt.wt, "rev-parse", "HEAD") == sha

def test_add_checks_out_a_branch_that_exists_locally(wt):
    wt.git_in(wt.checkout, "branch", "old-work")
    assert add(wt, "--branch", "old-work").stdout.splitlines()[1] == "branch old-work: checked out (it already existed)"

def test_add_clones_a_missing_checkout_from_the_recorded_remote(wt):
    shutil.rmtree(wt.checkout)
    r = add(wt)
    assert r.returncode == 0, r.stderr
    assert f"ctx: cloned {wt.remote} into {wt.checkout}" in r.stderr.splitlines()
    assert (wt.checkout / ".git").exists() and (wt.wt / "README.md").is_file()

def test_add_refuses_a_checkout_with_another_remote(wt):
    wt.git_in(wt.checkout, "remote", "set-url", "origin", "git@git.example.com:acme/other.git")
    r = add(wt)
    assert r.returncode == 1 and not wt.wt.exists()
    assert r.stderr.strip() == (f"ctx: {wt.checkout} has remote git@git.example.com:acme/other.git, "
                                f"but repo:payments-api records {wt.remote}")

def test_a_failed_fetch_is_a_notice_not_an_error(wt):
    shutil.rmtree(wt.remote)
    r = add(wt)
    assert r.returncode == 0 and any(l.startswith("ctx: could not fetch payments-api: ") for l in r.stderr.splitlines())
    assert r.stdout.splitlines()[1] == "branch retry-queue: new, from origin/main"

@pytest.mark.parametrize("args,cfg,message", [
    (["add", "ledger"], {}, "unknown label: repo:ledger"),
    (["add", "payments-api"], {"worktrees_root": ""}, "worktrees_root is not set in config.json"),
    (["remove", "payments-api"], {}, "no worktree for payments-api in this thread")])
def test_refusals(wt, args, cfg, message):
    path = wt.root / "config.json"
    path.write_text(json.dumps(dict(json.loads(path.read_text()), **cfg)))
    r = wt.run("worktree", *args, cwd=wt.thread)
    assert r.returncode == 1 and r.stderr.strip() == "ctx: " + message

def test_a_missing_checkout_with_no_recorded_remote(home):
    home.run("label", "new", "repo:ledger", "Ledger service.")
    r = home.run("worktree", "add", "ledger", cwd=home.open("rounding"))
    assert r.stderr.strip() == "ctx: ledger is not on this machine and repo:ledger records no remote to clone"

def test_a_checkout_listed_in_repo_paths(wt):
    moved = wt.tmp / "legacy" / "pay"
    moved.parent.mkdir()
    shutil.move(str(wt.checkout), str(moved))
    (wt.root / "config.local.json").write_text(json.dumps({"repo_paths": {"payments-api": str(moved)}}))
    assert add(wt).returncode == 0 and not wt.checkout.exists()
    assert wt.git_in(moved, "worktree", "list", "--porcelain").count("worktree ") == 2

def test_two_threads_work_on_one_repo(wt):
    other = wt.open("flaky-login-test")
    assert add(wt).returncode == 0 and add(wt, cwd=other).returncode == 0
    assert wt.git_in(wt.tmp / "wt" / other.name / "payments-api", "rev-parse", "--abbrev-ref", "HEAD") == "flaky-login-test"

def test_a_worktrees_root_with_a_space(wt):
    path = wt.root / "config.json"
    path.write_text(json.dumps(dict(json.loads(path.read_text()), worktrees_root=str(wt.tmp / "my wt"))))
    r = add(wt)
    assert r.returncode == 0 and r.stdout.splitlines()[0] == str(wt.tmp / "my wt" / wt.thread.name / "payments-api")

def test_list(wt):
    assert wt.run("worktree", "list", cwd=wt.thread).stdout == "no worktrees\n"
    add(wt)
    (wt.wt / "a.txt").write_text("a\n")
    wt.git_in(wt.wt, "add", "a.txt"); wt.git_in(wt.wt, "commit", "-q", "-m", "a")
    (wt.wt / "b.txt").write_text("b\n")
    head = wt.git_in(wt.wt, "rev-parse", "HEAD")[:7]
    assert wt.run("worktree", "list", cwd=wt.thread).stdout == \
        f"payments-api  {wt.wt}  retry-queue  {head}  1 uncommitted  1 unpushed\n"

@pytest.mark.parametrize("commit,message", [(False, "1 uncommitted, 0 unpushed"), (True, "0 uncommitted, 1 unpushed")])
def test_remove_refuses_work_that_would_be_lost(wt, commit, message):
    add(wt)
    (wt.wt / "a.txt").write_text("a\n")
    if commit:
        wt.git_in(wt.wt, "add", "a.txt"); wt.git_in(wt.wt, "commit", "-q", "-m", "a")
    r = wt.run("worktree", "remove", "payments-api", cwd=wt.thread)
    assert r.returncode == 1 and r.stderr.strip() == f"ctx: payments-api: {message}; not removed" and wt.wt.is_dir()

def test_remove_keeps_the_branch(wt):
    add(wt)
    r = wt.run("worktree", "remove", "payments-api", cwd=wt.thread)
    assert r.returncode == 0 and r.stdout == f"removed {wt.wt}; branch retry-queue kept\n"
    assert not wt.wt.parent.exists()
    assert wt.git_in(wt.checkout, "rev-parse", "--verify", "refs/heads/retry-queue")

def test_ctx_in_the_worktree_acts_on_its_thread(wt):
    add(wt)
    assert wt.run("log", "checkpoint", "From the worktree.", cwd=wt.wt / "src").stdout == "logged checkpoint\n"
    assert "From the worktree." in (wt.thread / "LOG.md").read_text()
    assert wt.run("brief", cwd=wt.wt).stdout.startswith(f"# ctx brief: {wt.thread.name}\n")
    assert wt.run("brief", cwd=wt.tmp / "wt").stdout == ""
    assert wt.run("log", "checkpoint", "x", cwd=wt.tmp / "wt").stderr.strip() == "ctx: not inside a thread"


def test_add_returns_to_the_branch_repo_state_records(wt):
    add(wt, "--branch", "fix-1")
    (wt.wt / "a.txt").write_text("a\n")
    wt.git_in(wt.wt, "add", "a.txt"); wt.git_in(wt.wt, "commit", "-q", "-m", "a")
    wt.git_in(wt.wt, "push", "-q", "origin", "fix-1")
    wt.run("save", "--checkpoint", cwd=wt.thread)
    wt.run("worktree", "remove", "payments-api", cwd=wt.thread)
    wt.git_in(wt.checkout, "branch", "-D", "fix-1")
    assert add(wt).stdout.splitlines()[1] == "branch fix-1: checked out from origin/fix-1"

def test_add_says_when_the_recorded_branch_is_gone(wt):
    add(wt, "--branch", "fix-1")
    wt.run("save", "--checkpoint", cwd=wt.thread)
    wt.run("worktree", "remove", "payments-api", cwd=wt.thread)
    wt.git_in(wt.checkout, "branch", "-D", "fix-1")
    r = add(wt)
    assert r.returncode == 0 and r.stdout.splitlines()[1] == "branch fix-1: new, from origin/main"
    assert "ctx: branch fix-1 from Repo state is no longer on origin; started it again from origin/main" in r.stderr.splitlines()

def test_add_after_the_worktree_folder_was_deleted_by_hand(wt):
    add(wt)
    shutil.rmtree(wt.wt)
    r = add(wt)
    assert r.returncode == 0, r.stderr
    assert r.stdout.splitlines() == [str(wt.wt), "branch retry-queue: checked out (it already existed)"]

def test_an_ordinary_add_leaves_other_missing_worktrees_registered(wt):
    elsewhere = wt.tmp / "elsewhere"            # the user's own, on a drive not mounted now
    wt.git_in(wt.checkout, "worktree", "add", "-q", "-b", "side", str(elsewhere))
    shutil.rmtree(elsewhere)
    assert add(wt).returncode == 0
    listed = wt.git_in(wt.checkout, "worktree", "list", "--porcelain").splitlines()
    assert f"worktree {os.path.realpath(elsewhere)}" in listed


def test_adding_after_a_hand_deletion_leaves_other_missing_worktrees_registered(wt):
    elsewhere = wt.tmp / "elsewhere"            # the user's own, on a drive not mounted now
    wt.git_in(wt.checkout, "worktree", "add", "-q", "-b", "side", str(elsewhere))
    shutil.rmtree(elsewhere)
    assert add(wt).returncode == 0
    shutil.rmtree(wt.wt)
    r = add(wt)
    assert r.returncode == 0, r.stderr
    listed = wt.git_in(wt.checkout, "worktree", "list", "--porcelain").splitlines()
    assert f"worktree {os.path.realpath(elsewhere)}" in listed
    assert f"worktree {os.path.realpath(wt.wt)}" in listed and (wt.wt / "README.md").is_file()

def test_adding_again_adds_a_label_an_earlier_add_did_not(wt):
    assert add(wt).returncode == 0
    assert wt.run("label", "remove", "repo:payments-api", cwd=wt.thread).returncode == 0     # as if it failed
    r = add(wt)
    assert r.returncode == 0 and r.stdout.splitlines()[1] == "branch retry-queue: worktree was already there"
    assert r.stderr.splitlines() == ["ctx: added label repo:payments-api to this thread"]
    assert "repos: [payments-api]" in (wt.thread / "THREAD.md").read_text()


# Beyond the brief.

def test_list_skips_a_directory_with_no_git_and_names_one_git_cannot_read(wt):
    add(wt)
    (wt.wt.parent / "notes").mkdir()
    assert wt.run("worktree", "list", cwd=wt.thread).stdout.startswith("payments-api  ")
    assert len(wt.run("worktree", "list", cwd=wt.thread).stdout.splitlines()) == 1
    broken = wt.wt.parent / "ledger"
    broken.mkdir(); (broken / ".git").write_text("gitdir: /nowhere\n")
    r = wt.run("worktree", "list", cwd=wt.thread)
    assert r.returncode == 1 and r.stderr.startswith(f"ctx: git cannot read the worktree {broken}: ")

def test_a_repo_with_no_remote_starts_from_its_current_branch(home):
    home.repo("ledger")
    assert home.run("label", "new", "repo:ledger", "Ledger service.").returncode == 0
    d = home.open("rounding")
    r = home.run("worktree", "add", "ledger", cwd=d)
    assert r.returncode == 0 and r.stdout.splitlines()[1] == "branch rounding: new, from main"
    path = home.tmp / "wt" / d.name / "ledger"
    head = home.git_in(path, "rev-parse", "HEAD")[:7]
    assert home.run("worktree", "list", cwd=d).stdout == \
        f"ledger  {path}  rounding  {head}  0 uncommitted  no remote\n"

def test_a_branch_from_the_remote_tracks_it(wt):
    wt.upstream_commit("payments-api", "X.md", "x\n", branch="feature-x")
    add(wt, "--branch", "feature-x")
    assert wt.git_in(wt.wt, "for-each-ref", "--format=%(upstream)", "refs/heads/feature-x") == \
        "refs/remotes/origin/feature-x"

def test_a_path_that_is_not_a_worktree_of_the_repo(wt):
    wt.wt.mkdir(parents=True)
    r = add(wt)
    assert r.returncode == 1 and r.stderr.strip() == f"ctx: {wt.wt} exists and is not a worktree of payments-api"

def test_a_worktree_git_refuses(wt):
    r = add(wt, "--branch", "main")         # checked out in the main checkout already
    assert r.returncode == 1 and r.stderr.startswith("ctx: could not add the worktree: fatal: ")
    assert wt.git_in(wt.checkout, "rev-parse", "--abbrev-ref", "HEAD") == "main"

def test_states_of_another_thread_and_with_no_root(wt, monkeypatch):
    from ctxlib import worktree
    from ctxlib.home import Home
    add(wt)
    wt.use_env(monkeypatch)                 # git in this process as ctx runs it
    h = Home(wt.root)
    assert [s.repo for s in worktree.states(h, wt.thread)] == ["payments-api"]
    s = worktree.states(h, wt.thread)[0]
    assert (s.branch, s.uncommitted, s.unpushed, s.on_remote) == ("retry-queue", 0, 0, False)
    assert worktree.states(h, wt.root / "threads/26-12-11-other") == []
    (wt.root / "config.local.json").write_text('{"worktrees_root": ""}')
    assert worktree.states(h, wt.thread) == []

def test_a_config_that_cannot_be_read_finds_no_thread_from_a_worktree(wt):
    from ctxlib.home import Home
    add(wt)
    (wt.root / "config.json").write_text("{not json")
    assert Home(wt.root).thread_for(wt.wt) is None
    assert Home(wt.root).thread_for(wt.thread).name == wt.thread.name

def test_a_worktree_path_typed_in_another_case(wt):
    from ctxlib.home import Home
    if not (wt.root / "THREADS").exists():
        pytest.skip("this file system tells case apart")
    add(wt)
    got = Home(wt.root).thread_for(wt.tmp / "WT" / wt.thread.name.upper() / "payments-api")
    assert got.name == wt.thread.name

def test_a_repo_name_in_another_case_is_no_label(wt):
    r = wt.run("worktree", "add", "PAYMENTS-API", cwd=wt.thread)
    assert r.returncode == 1 and r.stderr.strip() == "ctx: unknown label: repo:PAYMENTS-API"
    assert not (wt.tmp / "wt" / wt.thread.name).exists()

def test_a_typed_branch_wins_over_repo_state(wt):
    add(wt, "--branch", "fix-1")
    wt.run("save", "--checkpoint", cwd=wt.thread)
    wt.run("worktree", "remove", "payments-api", cwd=wt.thread)
    r = add(wt, "--branch", "fix-2")
    assert r.stdout.splitlines()[1] == "branch fix-2: new, from origin/main" and "Repo state" not in r.stderr

def test_add_returns_to_a_recorded_branch_that_is_still_here(wt):
    add(wt, "--branch", "fix-1")
    wt.run("save", "--checkpoint", cwd=wt.thread)
    wt.run("worktree", "remove", "payments-api", cwd=wt.thread)
    r = add(wt)
    assert r.stdout.splitlines()[1] == "branch fix-1: checked out (it already existed)" and "Repo state" not in r.stderr

def test_a_recorded_detached_head_is_no_branch_to_return_to(wt):
    add(wt)
    wt.git_in(wt.wt, "switch", "-q", "--detach")
    wt.run("save", "--checkpoint", cwd=wt.thread)
    assert "| (detached) |" in (wt.thread / "THREAD.md").read_text()
    wt.run("worktree", "remove", "payments-api", cwd=wt.thread)
    assert add(wt).stdout.splitlines()[1] == "branch retry-queue: checked out (it already existed)"

def test_a_recorded_branch_gone_from_a_repo_with_no_remote(home):
    home.repo("ledger")
    assert home.run("label", "new", "repo:ledger", "Ledger service.").returncode == 0
    d = home.open("rounding")
    home.run("worktree", "add", "ledger", "--branch", "fix-1", cwd=d)
    home.run("save", "--checkpoint", cwd=d)
    assert home.run("worktree", "remove", "ledger", cwd=d).returncode == 0
    home.git_in(home.tmp / "repos/ledger", "branch", "-D", "fix-1")
    r = home.run("worktree", "add", "ledger", cwd=d)
    assert r.returncode == 0 and r.stdout.splitlines()[1] == "branch fix-1: new, from main"
    assert "ctx: branch fix-1 from Repo state is no longer on this machine; started it again from main" \
        in r.stderr.splitlines()

def test_a_worktrees_folder_that_cannot_be_listed(wt):
    if os.geteuid() == 0:
        pytest.skip("root reads any folder")
    add(wt)
    wt.wt.parent.chmod(0)
    try:
        r = wt.run("worktree", "list", cwd=wt.thread)
    finally:
        wt.wt.parent.chmod(0o755)
    assert r.returncode == 1 and r.stderr == f"ctx: cannot read {wt.wt.parent}: Permission denied\n"


# The branch format, and the notices and remotes of an add (plan 3, task 2).

def set_config(wt, **values):
    path = wt.root / "config.json"
    path.write_text(json.dumps(dict(json.loads(path.read_text()), **values)))

def test_the_branch_format_names_a_new_branch(wt):
    set_config(wt, branch_format="work/{name}")
    assert add(wt).stdout.splitlines()[1] == "branch work/retry-queue: new, from origin/main"

def test_the_default_format_is_the_typed_name(wt):
    assert add(wt).stdout.splitlines()[1] == "branch retry-queue: new, from origin/main"

def test_a_branch_argument_and_repo_state_beat_the_format(wt):
    set_config(wt, branch_format="work/{name}")
    assert add(wt, "--branch", "fix-1").stdout.splitlines()[1] == "branch fix-1: new, from origin/main"
    wt.run("save", "--checkpoint", cwd=wt.thread)
    wt.run("worktree", "remove", "payments-api", cwd=wt.thread)
    assert add(wt).stdout.splitlines()[1] == "branch fix-1: checked out (it already existed)"

@pytest.mark.parametrize("fmt,message", [
    ("{ticket}/{name}", "branch_format uses {ticket}, but this thread has no ticket; pass --branch"),
    ("{name}..x", "branch_format gives 'retry-queue..x', which git does not accept; pass --branch")])
def test_a_format_that_cannot_be_used_here(wt, fmt, message):
    set_config(wt, branch_format=fmt)
    r = add(wt)
    assert r.returncode == 1 and r.stderr.strip() == "ctx: " + message and not wt.wt.exists()

def test_a_format_with_the_ticket_and_the_repo(home):
    home.origin_repo("payments-api")
    home.run("label", "new", "repo:payments-api", "Card payments service.")
    set_config(home, branch_format="{ticket}/{repo}/{thread}")
    thread = home.open("PAY-1432-retry-queue")
    r = home.run("worktree", "add", "payments-api", cwd=thread)
    assert r.stdout.splitlines()[1] == f"branch PAY-1432/payments-api/{thread.name}: new, from origin/main"

def test_a_clone_is_told_even_when_a_later_step_fails(wt):
    shutil.rmtree(wt.checkout)
    r = add(wt, "--branch", "main")         # the fresh clone has main checked out: git refuses
    assert r.returncode == 1 and (wt.checkout / ".git").exists() and not wt.wt.exists()
    lines = r.stderr.splitlines()
    assert lines[0] == f"ctx: cloned {wt.remote} into {wt.checkout}"
    assert len(lines) == 2 and lines[1].startswith("ctx: could not add the worktree: fatal: ")

def test_a_checkout_with_several_remotes_and_no_origin(wt):
    wt.git_in(wt.checkout, "remote", "rename", "origin", "a")
    wt.git_in(wt.checkout, "remote", "add", "b", "git@git.example.com:acme/payments-api.git")
    r = add(wt)
    assert r.returncode == 1 and not wt.wt.exists()
    assert r.stderr.strip() == f"ctx: {wt.checkout} has several remotes and none is named origin"


# A remote branch with the name branch_format gives is not taken over (plan 4, task 4).

def test_a_remote_branch_with_the_threads_name_is_not_taken_over(wt):
    wt.upstream_commit("payments-api", "theirs.txt", "someone else's work\n", branch="retry-queue")
    r = add(wt)
    assert r.returncode == 1
    assert r.stderr == ("ctx: branch retry-queue is already on origin and this thread has no record of it; "
                        "ask the user, then pass --branch retry-queue to work on it or --branch with another "
                        "name\n")
    assert not (wt.tmp / "wt" / wt.thread.name / "payments-api").exists()
    assert not (wt.tmp / "wt" / wt.thread.name).exists()      # nor its parent
    assert "repos: []" in (wt.thread / "THREAD.md").read_text()  # nor the label
    assert wt.git_in(wt.checkout, "branch", "--list", "retry-queue") == ""

def test_the_same_branch_named_with_the_flag_is_checked_out(wt):
    wt.upstream_commit("payments-api", "theirs.txt", "someone else's work\n", branch="retry-queue")
    r = add(wt, "--branch", "retry-queue")
    assert r.returncode == 0 and "checked out from origin/retry-queue" in r.stdout

def test_the_threads_own_branch_from_repo_state_is_checked_out_on_a_new_laptop(wt):
    # The branch has the name branch_format gives, but Repo state records it: it is this thread's.
    add(wt)
    (wt.wt / "drain.py").write_text("DRAIN = True\n")
    wt.git_in(wt.wt, "add", "drain.py")
    wt.git_in(wt.wt, "commit", "-q", "-m", "drain")
    wt.git_in(wt.wt, "push", "-q", "origin", "retry-queue")
    sha = wt.git_in(wt.wt, "rev-parse", "HEAD")
    assert wt.run("save", "--checkpoint", cwd=wt.thread).returncode == 0
    assert "- payments-api | retry-queue |" in (wt.thread / "THREAD.md").read_text()
    assert wt.run("worktree", "remove", "payments-api", cwd=wt.thread).returncode == 0
    wt.git_in(wt.checkout, "branch", "-D", "retry-queue")      # the new laptop has only the remote's
    r = add(wt)
    assert r.returncode == 0, r.stderr
    assert r.stdout.splitlines()[1] == "branch retry-queue: checked out from origin/retry-queue"
    assert wt.git_in(wt.wt, "rev-parse", "HEAD") == sha
