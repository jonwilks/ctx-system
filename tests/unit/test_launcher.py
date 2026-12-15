import json
import os
import subprocess
import time

import pytest

from conftest import REPO, close

D = "26-12-11-retry-queue"

def test_new_name_creates_dir_and_one_workspace(home):
    r = home.run("retry-queue")
    path = home.root / "threads" / D
    assert r.returncode == 0 and r.stdout.strip() == D and path.is_dir()
    assert home.herdr_calls() == [["workspace", "list"],
        ["workspace", "create", "--cwd", str(path), "--label", D, "--focus"]]

def test_same_name_focuses_existing(home):
    home.run("retry-queue"); home.run("retry-queue", now="2026-12-13T08:00:00")
    assert home.herdr_calls()[2:] == [["workspace", "list"], ["workspace", "focus", "w1"]]
    assert len(list((home.root / "threads").glob("2*"))) == 1

def test_subcommand_word_is_not_a_thread(home):
    home.run("save")
    assert list((home.root / "threads").glob("2*")) == [] and home.herdr_calls() == []

def test_closed_thread_refused_without_herdr(home):
    home.run("retry-queue"); (home.root / "threads" / D).rename(home.root / "closed" / D)
    before = len(home.herdr_calls())
    r = home.run("retry-queue")
    assert r.returncode == 1 and r.stderr == "ctx: retry-queue is closed; to reopen it run: ctx reopen retry-queue\n"
    assert len(home.herdr_calls()) == before and not (home.root / ".git/ctx-open.lock").exists()

def test_outside_herdr_prints_directory(home):
    r = home.run("retry-queue", herdr=False)
    assert r.stdout.strip() == str(home.root / "threads" / D) and home.herdr_calls() == []

def test_two_opens_at_once(home):
    procs = [home.popen("retry-queue") for _ in range(2)]
    assert [p.wait() for p in procs] == [0, 0]
    assert len(list((home.root / "threads").glob("2*"))) == 1
    assert sum(c[:2] == ["workspace", "create"] for c in home.herdr_calls()) == 1

def test_herdr_failure_leaves_a_thread_the_next_run_opens(home):
    r = home.run("retry-queue", env={"HERDR_STUB_FAIL": "create"})
    assert r.returncode == 1 and "run ctx retry-queue again" in r.stderr
    commits = home.git("rev-list", "--count", "HEAD")
    assert home.run("retry-queue").returncode == 0
    assert home.git("rev-list", "--count", "HEAD") == commits
    assert home.herdr_calls()[-1][:2] == ["workspace", "create"]

def test_duplicate_labels_focus_first_and_warn(home):
    home.run("retry-queue", herdr=False)
    home.herdr_state([{"workspace_id": "w7", "label": D}, {"workspace_id": "w9", "label": D}])
    r = home.run("retry-queue")
    assert home.herdr_calls()[-1] == ["workspace", "focus", "w7"] and "also w9" in r.stderr

def test_no_arguments_is_status(home):
    assert home.run().returncode == home.run("status").returncode

def test_stale_open_lock_is_removed(home):
    lock = home.root / ".git/ctx-open.lock"; lock.mkdir()
    os.utime(lock, (time.time() - 120,) * 2)
    assert home.run("retry-queue").returncode == 0


# Beyond the brief.

LOCK = ".git/ctx-open.lock"

def test_modules_in_the_working_directory_cannot_shadow_python_startup(home):
    for name in ("types.py", "runpy.py"):
        (home.tmp / name).write_text("raise SystemExit('shadowed')\n")
    r = home.run("__is-subcommand", "save")
    assert r.returncode == 0, r.stderr
    r = home.run("retry-queue")
    assert (r.returncode, r.stdout, r.stderr) == (0, D + "\n", "")

def test_herdr_output_stays_off_stdout(home):
    r = home.run("retry-queue")
    assert (r.stdout, r.stderr) == (D + "\n", "")
    r = home.run("retry-queue")
    assert (r.stdout, r.stderr) == (D + "\n", "")

def test_the_name_as_typed_resolves_to_the_thread_on_disk(home):
    home.run("retry-queue")
    r = home.run("Retry-Queue")
    assert (r.returncode, r.stdout) == (0, D + "\n")
    assert home.herdr_calls()[-1] == ["workspace", "focus", "w1"]

def test_a_workspace_with_another_label_is_not_reused(home):
    home.herdr_state([{"workspace_id": "w5", "label": D + "-2"}, {"workspace_id": "w6", "label": "retry-queue"}])
    assert home.run("retry-queue").returncode == 0
    assert home.herdr_calls()[-1][:2] == ["workspace", "create"]

def test_three_workspaces_with_the_label(home):
    home.herdr_state([{"workspace_id": w, "label": D} for w in ("w7", "w8", "w9")])
    r = home.run("retry-queue")
    assert (r.returncode, r.stdout) == (0, D + "\n")
    assert r.stderr == f"ctx: 3 workspaces are labelled {D}; focused w7, also w8, w9\n"

@pytest.mark.parametrize("step", ["list", "create", "focus"])
def test_each_failing_herdr_call_is_reported(home, step):
    if step == "focus":
        home.run("retry-queue")
    r = home.run("retry-queue", env={"HERDR_STUB_FAIL": step})
    assert r.returncode == 1 and r.stdout == ""
    assert r.stderr.splitlines()[-1] == "ctx: herdr failed; the thread exists, run ctx retry-queue again"
    assert not (home.root / LOCK).exists()

def test_the_open_lock_is_released(home):
    assert home.run("retry-queue").returncode == 0
    assert not (home.root / LOCK).exists()
    assert home.run("bad_name").returncode == 1
    assert not (home.root / LOCK).exists()

def test_a_held_open_lock_is_waited_for(home):
    (home.root / LOCK).mkdir()
    p = home.popen("retry-queue")
    time.sleep(0.5)
    assert p.poll() is None and not (home.root / "threads" / D).exists()
    (home.root / LOCK).rmdir()
    out, err = p.communicate(timeout=10)
    assert (p.returncode, out, err) == (0, D + "\n", "")

def test_reopen_waits_for_the_open_lock(done):
    close(done)
    (done.root / LOCK).mkdir()
    p = done.popen("reopen", "retry-queue")
    time.sleep(0.5)
    assert p.poll() is None and done.closed.is_dir()
    (done.root / LOCK).rmdir()
    out, err = p.communicate(timeout=10)
    assert (p.returncode, out, err) == (0, done.thread.name + "\n", "")
    assert not (done.root / LOCK).exists()

def test_a_name_takes_no_more_words(home):
    r = home.run("retry-queue", "now")
    assert r.returncode == 1
    assert r.stderr == "ctx: unknown command: retry-queue (a thread name takes no arguments)\n"
    assert list((home.root / "threads").glob("2*")) == [] and home.herdr_calls() == []

def test_a_name_from_outside_a_home(home):
    r = subprocess.run([str(REPO / "payload/.ctx/bin/ctx"), "retry-queue"], capture_output=True, text=True)
    assert r.returncode == 1 and r.stderr == f"ctx: not a ctx home: {REPO / 'payload'}\n"
    assert not (REPO / "payload/threads").exists()

def test_subcommands_get_every_argument(home):
    r = home.run("init", str(home.tmp / "other"), "--bogus")
    assert r.returncode == 1 and r.stderr.startswith("ctx: init: unrecognized arguments: --bogus")


def test_workspace_alone_creates_then_focuses(home):
    path = home.open("retry-queue")
    r = home.run("__workspace", D, str(path))
    assert (r.returncode, r.stdout) == (0, D + "\n")
    assert home.run("__workspace", D, str(path)).returncode == 0
    assert home.herdr_calls() == [["workspace", "list"],
                                  ["workspace", "create", "--cwd", str(path), "--label", D, "--focus"],
                                  ["workspace", "list"], ["workspace", "focus", "w1"]]

def test_workspace_alone_outside_herdr_prints_the_directory(home):
    r = home.run("__workspace", D, "/some where", herdr=False)
    assert (r.returncode, r.stdout, home.herdr_calls()) == (0, "/some where\n", [])

@pytest.mark.parametrize("args", [(), (D,), (D, "/x", "y")])
def test_workspace_usage(home, args):
    r = home.run("__workspace", *args)
    assert r.returncode == 1 and r.stderr == "ctx: usage: ctx __workspace <dated> <path>\n"
    assert home.herdr_calls() == []


def herdr_list(*workspaces):
    return json.dumps({"result": {"workspaces": list(workspaces)}})

def test_workspace_ids_prints_each_match_in_order(home):
    listing = herdr_list({"workspace_id": "w3", "label": D}, {"workspace_id": "w1", "label": "other"},
                         {"workspace_id": "w2", "label": D}, {"workspace_id": "w4", "label": D.upper()})
    r = home.run("__workspace-ids", D, input=listing)
    assert (r.returncode, r.stdout, r.stderr) == (0, "w3\nw2\n", "")

def test_workspace_ids_none(home):
    r = home.run("__workspace-ids", D, input=herdr_list())
    assert (r.returncode, r.stdout, r.stderr) == (0, "", "")

@pytest.mark.parametrize("listing", ["", "not json", "[]", '{"result": {}}',
                                     '{"result": {"workspaces": {}}}',
                                     '{"result": {"workspaces": ["w1"]}}',
                                     '{"result": {"workspaces": [{"label": "%s"}]}}' % D])
def test_workspace_ids_refuses_an_unexpected_listing(home, listing):
    r = home.run("__workspace-ids", D, input=listing)
    assert (r.returncode, r.stdout) == (1, "")
    assert r.stderr == "ctx: herdr workspace list printed something other than a list of workspaces\n"

def test_workspace_ids_usage(home):
    r = home.run("__workspace-ids", input=herdr_list())
    assert r.returncode == 1 and r.stderr == "ctx: usage: ctx __workspace-ids <label>\n"

def test_an_unexpected_listing_stops_the_open(home):
    (home.bin / "herdr.state.json").write_text('{"oops": 1}')
    r = home.run("retry-queue")
    assert r.returncode == 1 and r.stdout == ""
    assert r.stderr.startswith("ctx: herdr workspace list printed")
    assert home.herdr_calls() == [["workspace", "list"]]


# `ctx help`: a reserved word, not a thread.

@pytest.mark.parametrize("word", ["help", "--help", "-h"])
def test_help_prints_usage_and_opens_no_thread(home, word):
    commits = home.git("rev-list", "--count", "HEAD")
    r = home.run(word)
    assert (r.returncode, r.stderr) == (0, "") and r.stdout.startswith("usage: ctx <name>")
    assert list((home.root / "threads").glob("2*")) == [] and home.herdr_calls() == []
    assert home.git("rev-list", "--count", "HEAD") == commits

def test_help_names_every_built_subcommand_once_and_nothing_unbuilt(home):
    from ctxlib import cli
    out = home.run("help").stdout
    listed = [line.split()[0] for line in out.split("\ncommands:\n", 1)[1].splitlines() if line.strip()]
    assert sorted(listed) == sorted(cli.COMMANDS) and len(listed) == len(set(listed))
    assert all(len(line) <= 120 for line in out.splitlines())    # a short usage, one line each

def test_help_needs_no_home_and_no_lock(home):
    from ctxlib import gitio
    r = subprocess.run([str(REPO / "payload/.ctx/bin/ctx"), "--help"], capture_output=True, text=True)
    assert r.returncode == 0 and r.stdout.startswith("usage: ctx <name>")
    (home.root / LOCK).mkdir()                      # another ctx is opening a thread
    with gitio.locked(home.root):                   # and another holds the home's lock
        r = subprocess.run([str(home.bin / "ctx"), "help"], capture_output=True, text=True,
                           env=home._env(), timeout=10)
    assert r.returncode == 0 and r.stdout.startswith("usage: ctx <name>")

def test_help_is_no_thread_name(home):
    assert home.run("__is-subcommand", "help").returncode == 0
    r = home.run("__open", "Help")
    assert r.returncode == 1 and r.stderr == "ctx: 'Help' is a ctx command\n"
