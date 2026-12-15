import json
import os
import shutil
from datetime import datetime
from pathlib import Path

import pytest

from conftest import FIX, add, set_goal, tree_hash
from ctxlib import brief
from ctxlib.home import Home


def test_exact_output(labelled):
    want = (FIX / "brief-labelled.txt").read_text().replace("{HOME}", str(labelled.root)) \
                                                   .replace("{REPOS}", str(labelled.tmp / "repos"))
    assert labelled.run("brief", cwd=labelled.thread).stdout == want

def test_empty_outside_a_thread(home, tmp_path):
    for cwd in (home.root, tmp_path):
        r = home.run("brief", cwd=cwd); assert (r.returncode, r.stdout) == (0, "")

def test_new_thread_gets_setup_and_index(home):
    out = home.run("brief", cwd=home.open("retry-queue")).stdout
    assert "## Setup\nThis thread is new." in out and "## Labels available\n- kind:bug | " in out
    assert "Last checkpoint: none" in out and "Changed since: nothing" in out

def test_new_but_hand_labelled_keeps_setup_and_shows_the_page(home):
    d = home.open("retry-queue"); home.run("label", "add", "kind:bug", cwd=d)
    out = home.run("brief", cwd=d).stdout
    assert "## Setup" in out and "## Library: kind bug" in out

def test_goal_without_labels_gets_reminder_not_setup(home):
    d = home.open("retry-queue"); set_goal(d, "Find the drop.")
    out = home.run("brief", cwd=d).stdout
    assert "## Setup" not in out and "This thread has no labels yet." in out and "- kind:bug | " in out

def test_missing_entry_page(labelled):
    (labelled.root / "knowledge/kinds/incident.md").unlink()
    assert "MISSING entry page for kind:incident (expected " in labelled.run("brief", cwd=labelled.thread).stdout

def test_degrades_past_the_budget(labelled):
    (labelled.root / "config.local.json").write_text('{"brief_max_chars": 900}')
    out = labelled.run("brief", cwd=labelled.thread).stdout
    assert "(1 notes; read the page for the list)" in out and "retry-queue-drops-jobs.md" not in out
    assert "Deploys restart every worker" in out

def test_absent_checkout(labelled):
    shutil.rmtree(labelled.tmp / "repos/payments-api")
    out = labelled.run("brief", cwd=labelled.thread).stdout
    assert out.split("## Repos\n", 1)[1].split("\n\n", 1)[0].splitlines() == [
        f"- payments-api: main checkout {labelled.tmp}/repos/payments-api (not on this machine yet)",
        "  Worktree: none. Before changing code run: ctx worktree add payments-api"]

def test_brief_changes_nothing(labelled):
    before = labelled.git("status", "--porcelain"), tree_hash(labelled.root)
    labelled.run("brief", cwd=labelled.thread)
    assert (labelled.git("status", "--porcelain"), tree_hash(labelled.root)) == before

def test_damaged_thread_file_still_exits_zero(labelled):
    (labelled.thread / "THREAD.md").write_text("---\nthread 26\n---\n")
    r = labelled.run("brief", cwd=labelled.thread)
    assert r.returncode == 0 and "THREAD.md could not be read: " in r.stdout and "Traceback" not in r.stderr

def test_at_most_five_siblings(labelled):
    for i in range(7):                  # the fixture's thread already carries repo:payments-api
        d = labelled.open(f"extra-{i}")
        assert labelled.run("label", "add", "repo:payments-api", cwd=d).returncode == 0
    out = labelled.run("brief", cwd=labelled.thread).stdout
    assert out.split("## Other open threads on the same repo or domain\n")[1].count("\n- ") + 1 == 5

def test_a_note_under_two_labels_is_listed_once(labelled):
    out = labelled.run("brief", cwd=labelled.thread).stdout
    assert out.count("retry-queue-drops-jobs.md") == 1
    kind = out.split("## Library: kind incident\n")[1].split("\n\n")[0]
    assert kind.splitlines()[-1] == "(1 listed above)"

def test_a_tiny_budget_still_gives_every_page_and_stays_under_the_cap(labelled):
    (labelled.root / "config.local.json").write_text('{"brief_max_chars": 200}')
    out = labelled.run("brief", cwd=labelled.thread).stdout
    assert "knowledge/repos/payments-api.md" in out and "knowledge/kinds/incident.md" in out
    assert len(out) <= 9500


# The variations the tests above leave out, each on a plain home.

def brief_in(home, d) -> str:
    r = home.run("brief", cwd=d)
    assert (r.returncode, r.stderr) == (0, ""), r.stderr
    return r.stdout

def test_ticket_line(home):
    lines = brief_in(home, home.open("PAY-7-retry")).splitlines()
    assert lines[:4] == ["# ctx brief: 26-12-11-PAY-7-retry", "Today: 2026-12-11", "Ticket: PAY-7",
                         f"Thread: {home.root}/threads/26-12-11-PAY-7-retry"]
    assert "Ticket:" not in brief_in(home, home.open("no-ticket"))

def test_damaged_thread_file_is_the_header_and_one_line(home):
    d = home.open("retry-queue"); (d / "THREAD.md").write_text("no frontmatter\n")
    assert brief_in(home, d) == ("# ctx brief: 26-12-11-retry-queue\nToday: 2026-12-11\n"
                                 f"THREAD.md could not be read: {d}/THREAD.md has no frontmatter. "
                                 "Fix its frontmatter, then run ctx brief.\n")

def test_unreadable_config_is_the_header_and_one_line(home):
    d = home.open("retry-queue"); (home.root / "config.local.json").write_text("{")
    lines = brief_in(home, d).splitlines()
    assert len(lines) == 3 and lines[2].startswith("The config could not be read: config.local.json is not valid JSON")

def test_read_first_is_the_first_instruction_file_found(home):
    checkout = home.repo("billing")
    home.run("label", "new", "repo:billing", "Invoices.")
    d = home.open("retry-queue"); home.run("label", "add", "repo:billing", cwd=d)
    line = f"- billing: main checkout {checkout} (never edit it; use a worktree)"
    assert brief_in(home, d).split("## Repos\n")[1].split("\n\n")[0] == \
        f"{line}\n  Worktree: none. Before changing code run: ctx worktree add billing"
    (checkout / ".claude").mkdir(); (checkout / ".claude/CLAUDE.md").write_text("x")
    assert f"{line}\n  Read first: {checkout}/.claude/CLAUDE.md\n" in brief_in(home, d)
    (checkout / "AGENTS.md").write_text("x")
    assert f"{line}\n  Read first: {checkout}/AGENTS.md\n" in brief_in(home, d)

def test_no_repo_labels_no_repos_section(home):
    d = home.open("retry-queue"); home.run("label", "add", "kind:bug", cwd=d)
    assert "## Repos" not in brief_in(home, d)

def test_changed_since_the_open_commit(home):
    d = home.open("retry-queue")
    set_goal(d, "Find the drop."); home.run("save", cwd=d)      # committed, but no checkpoint
    (d / "scratch/.gitkeep").unlink(); (d / "keep/b.txt").write_text("b")
    out = brief_in(home, d)
    assert "Last checkpoint: none\n" in out
    assert "Changed since: THREAD.md, keep/b.txt, scratch/.gitkeep\n" in out

def test_a_lone_thread_has_no_sibling_section(home):
    d = home.open("retry-queue"); home.run("label", "add", "kind:bug", cwd=d)
    home.run("label", "add", "kind:feature", cwd=home.open("other"))
    assert "## Other open threads" not in brief_in(home, d)

def test_sibling_lines_name_the_shared_labels(home):
    home.run("label", "new", "domain:ledger", "Double-entry books.")
    a = home.open("a"); home.run("label", "add", "kind:bug", "domain:ledger", cwd=a)
    b = home.open("b"); home.run("label", "add", "kind:bug", "domain:ledger", cwd=b)
    c = home.open("c"); home.run("label", "add", "kind:bug", cwd=c); set_goal(c, "First line.\nSecond line.")
    assert brief_in(home, a).endswith("## Other open threads on the same repo or domain\n"
                                      "- 26-12-11-b (domain:ledger): no goal yet\n")

def test_a_thread_sharing_only_the_kind_is_not_listed(home):
    d = home.open("retry-queue"); home.run("label", "add", "kind:bug", cwd=d)
    home.run("label", "add", "kind:bug", cwd=home.open("other"))
    assert "## Other open threads" not in brief_in(home, d)

def test_a_note_under_three_labels_is_listed_once(home):
    assert home.run("label", "new", "repo:payments-api", "Card payments.").returncode == 0
    assert home.run("label", "new", "domain:billing", "Invoices.").returncode == 0
    d = home.open("x"); set_goal(d, "Goal.")
    assert home.run("label", "add", "repo:payments-api", "domain:billing", "kind:bug", cwd=d).returncode == 0
    home.note("everywhere", title="Everywhere", summary="One line.",
              repos=["payments-api"], domains=["billing"], kinds=["bug"])
    assert home.run("index").returncode == 0
    out = brief_in(home, d)
    assert out.count("notes/everywhere.md") == 1
    assert out.index("notes/everywhere.md") < out.index("## Library: domain billing")
    assert out.count("(1 listed above)") == 2

def test_the_broadest_list_is_shortened_first(home):
    assert home.run("label", "new", "repo:payments-api", "Card payments.").returncode == 0
    d = home.open("x"); set_goal(d, "Goal.")
    assert home.run("label", "add", "repo:payments-api", "kind:bug", cwd=d).returncode == 0
    home.note("drain", title="Retry queue drops jobs during deploy", summary="Workers are killed before ack.",
              repos=["payments-api"], kinds=[])
    for i in range(60):
        home.note(f"other-{i:02}", title=f"Unrelated bug {i:02}",
                  summary=("Nothing to do with queues. " * 3).strip(), repos=[], kinds=["bug"])
    assert home.run("index").returncode == 0
    out = brief_in(home, d)
    assert "notes/drain.md" in out                                   # the specific note survives
    assert "(60 notes; read the page for the list)" in out and "other-00.md" not in out
    assert len(out) <= 8000

def test_the_last_log_entry_and_a_checkpoint_time(home):
    d = home.open("retry-queue", now="2026-12-09T08:00:00")
    home.run("log", "capture", "line one\n\nline two", cwd=d, now="2026-12-09T08:05:00")
    home.run("save", "--checkpoint", cwd=d, now="2026-12-09T08:06:00")
    out = brief_in(home, d)
    assert "Last checkpoint: 2026-12-09 08:06\nLast log entry: 2026-12-09 08:05 capture\n" \
           "  line one\n  line two\nChanged since: nothing\n" in out

def test_brief_takes_no_index_lock(home):
    d = home.open("retry-queue")
    os.utime(d / "THREAD.md", (1, 1))                   # stat differs, content does not
    index = (home.root / ".git/index").read_bytes()
    assert "Changed since: nothing\n" in brief_in(home, d)
    assert (home.root / ".git/index").read_bytes() == index

def test_is_new_ignores_comments_and_whitespace(home):
    d = home.open("retry-queue")
    set_goal(d, "  <!-- what done looks like -->\n\n"); assert brief.is_new(d)
    set_goal(d, "Find the drop."); assert not brief.is_new(d)

def test_last_checkpoint_is_the_newest_with_exactly_its_subject(home, monkeypatch):
    day = "2026-12-08T09:00:00"
    d = home.open("retry-queue", now=day); other = home.open("retry-queue-2", now=day)
    home.run("save", "--checkpoint", cwd=d, now="2026-12-08T10:00:00")
    home.run("save", "--checkpoint", cwd=d, now="2026-12-09T12:00:00")
    sha = home.git("rev-parse", "HEAD")
    home.run("save", "--checkpoint", cwd=other, now="2026-12-10T12:00:00")   # its subject starts with ours
    home.use_env(monkeypatch)
    assert brief.last_checkpoint(Home(home.root), d.name) == (sha, datetime(2026, 12, 9, 12, 0))
    assert brief.last_checkpoint(Home(home.root), "26-12-11-nothing") is None

def test_extra_arguments(home):
    r = home.run("brief", "now", cwd=home.open("retry-queue"))
    assert r.returncode == 1 and r.stderr.startswith("ctx: brief: ")


# The size guarantee and label names THREAD.md gives by hand.

DOMAINS = [f"area-{i}" for i in range(8)]

@pytest.fixture
def crowded(home):
    """Eight domains, each page with ten curated lines of 120 characters, and six notes under
    all eight: far past 9,500 characters in full, and past it even with notes counted."""
    for name in DOMAINS:
        r = home.run("label", "new", f"domain:{name}", f"The {name} part of the system.")
        assert r.returncode == 0, r.stderr
        page = home.root / f"knowledge/domains/{name}.md"
        curated = "".join(f"{name} fact {n}: " + "x" * (120 - len(f"{name} fact {n}: ")) + "\n"
                          for n in range(10))
        page.write_text(page.read_text().replace('<!-- Up to 10 lines of "know this first" go here. -->\n',
                                                 curated, 1))
    for n in range(6):
        home.note(f"note-{n}", title=f"Note {n} about every area", summary="s" * 150, domains=DOMAINS)
    assert home.run("index").returncode == 0
    return home

def page_lines(home) -> list:
    return [f"Page: {home.root}/knowledge/domains/{name}.md" for name in DOMAINS]

def test_changed_since_lists_twenty_paths_then_counts(home):
    d = home.open("retry-queue")
    for n in range(60):
        (d / f"scratch/f{n:02}.txt").write_text("x")
    want = "Changed since: " + ", ".join(f"scratch/f{n:02}.txt" for n in range(20)) + "\n... and 40 more\n"
    assert want in brief_in(home, d)

def test_never_past_the_hard_cap_whatever_the_config_says(crowded):
    (crowded.root / "config.local.json").write_text('{"brief_max_chars": 100000}')
    d = crowded.open("big"); set_goal(d, "Map every area.")
    assert crowded.run("label", "add", *(f"domain:{n}" for n in DOMAINS), cwd=d).returncode == 0
    out = brief_in(crowded, d)
    assert len(out) <= 9500
    assert out.startswith(f"# ctx brief: 26-12-11-big\nToday: 2026-12-11\nThread: {d}\n\n")
    assert all(f"\n{line}\n" in out for line in page_lines(crowded))
    assert "x" * 50 not in out and "(brief cut to fit" not in out      # pages alone fit

def test_cut_keeps_the_header_and_setup(crowded):
    d = crowded.open("fresh")
    assert crowded.run("label", "add", *(f"domain:{n}" for n in DOMAINS), cwd=d).returncode == 0
    r = crowded.run("log", "capture", "\n".join(f"line {n}: " + "y" * 70 for n in range(200)), cwd=d)
    assert r.returncode == 0, r.stderr
    out = brief_in(crowded, d)
    setup = (crowded.root / ".ctx/templates/brief-setup.md").read_text()
    assert len(out) <= 9500
    assert out.startswith(f"# ctx brief: 26-12-11-fresh\nToday: 2026-12-11\nThread: {d}\n\n## Setup\n{setup}\n")
    assert all(f"\n{line}\n" in out for line in page_lines(crowded))
    assert out.endswith("\n\n(brief cut to fit; read the pages listed above)\n")

def test_a_label_name_ctx_label_would_refuse_reads_nothing(home):
    d = home.open("retry-queue"); set_goal(d, "Find the drop.")
    (home.root / "x.md").write_text("---\ndescription: d\n---\nPLANTED-TOKEN-7F3A\n")
    (home.tmp / "y.md").write_text("---\ndescription: d\n---\nPLANTED-TOKEN-9C2E\n")
    thread = d / "THREAD.md"
    thread.write_text(thread.read_text().replace("repos: []", "repos: [../../x]")
                                        .replace("kind:\n", f"kind: {home.tmp}/y\n"))
    r = home.run("brief", cwd=d)
    assert r.returncode == 0 and r.stderr == ""
    assert f"\nINVALID label repo:../../x in THREAD.md\n\nINVALID label kind:{home.tmp}/y in THREAD.md\n" in r.stdout
    assert "PLANTED-TOKEN" not in r.stdout and "## Repos" not in r.stdout and "## Library" not in r.stdout


def test_a_relative_repo_path_is_named_in_the_brief(home):
    d = home.open("retry-queue")
    (home.root / "config.local.json").write_text('{"repo_paths": {"legacy": "src/legacy"}}')
    lines = brief_in(home, d).splitlines()
    assert lines[2] == "The config could not be read: repo_paths.legacy must be an absolute path. Fix it, then run ctx brief."


@pytest.mark.parametrize("key", ["worktrees_root", "repos_root"])
def test_a_root_that_is_not_a_string_is_named_in_the_brief(home, key):
    d = home.open("retry-queue")
    (home.root / "config.local.json").write_text(json.dumps({key: 5}))
    r = home.run("brief", cwd=d)
    assert (r.returncode, r.stderr) == (0, "")
    assert r.stdout.splitlines()[:3] == ["# ctx brief: 26-12-11-retry-queue", "Today: 2026-12-11",
        f"The config could not be read: {key} must be a string. Fix it, then run ctx brief."]


def test_a_failed_session_end_is_in_the_resume_section(home):
    d = home.open("retry-queue", now="2026-12-11T09:00:00")
    resume = lambda: brief_in(home, d).split("## Resume\n", 1)[1].split("\n\n", 1)[0].splitlines()
    assert not any(line.startswith("Last session-end commit failed") for line in resume())
    (d / "scratch/a.txt").write_text("a\n")          # shown only while work is uncommitted
    with open(home.root / ".git/ctx-hook.log", "a") as f:
        f.write("2026-12-11T10:00:00 session-end 26-12-11-retry-queue: home busy; nothing committed\n")
    assert resume()[-1] == "Last session-end commit failed: home busy; nothing committed"
    assert home.run("save", "--no-push", cwd=d, now="2026-12-11T10:30:00").returncode == 0
    assert not any(line.startswith("Last session-end commit failed") for line in resume())


# The worktree line under each repo (the `wt` fixture: repo:payments-api with an origin, and
# the thread retry-queue).

def worktree_line(wt) -> str:
    """The line under the repo's main checkout line in the brief, which has no Read first line."""
    lines = brief_in(wt, wt.thread).split("## Repos\n", 1)[1].split("\n\n", 1)[0].splitlines()
    assert len(lines) == 2 and lines[0] == f"- payments-api: main checkout {wt.checkout} (never edit it; use a worktree)"
    return lines[1]

def head(wt) -> str:
    return wt.git_in(wt.wt, "rev-parse", "HEAD")[:7]

def checkpoint(wt) -> None:
    r = wt.run("save", "--checkpoint", "--no-push", cwd=wt.thread)
    assert r.returncode == 0, r.stderr

def commit_in_worktree(wt, name) -> None:
    (wt.wt / name).write_text(name + "\n")
    wt.git_in(wt.wt, "add", name); wt.git_in(wt.wt, "commit", "-q", "-m", name)

def test_worktree_as_at_the_checkpoint(wt):
    add(wt); checkpoint(wt)
    assert worktree_line(wt) == f"  Worktree: {wt.wt} on retry-queue @ {head(wt)}, as at the checkpoint"

def test_worktree_moved_since_the_checkpoint(wt):
    add(wt); checkpoint(wt)
    was = head(wt)
    commit_in_worktree(wt, "a.txt")
    assert worktree_line(wt) == \
        f"  Worktree: {wt.wt} on retry-queue @ {head(wt)}, moved since the checkpoint (was retry-queue @ {was})"
    wt.git_in(wt.wt, "reset", "-q", "--hard", "HEAD~1"); wt.git_in(wt.wt, "switch", "-q", "-c", "other")
    assert worktree_line(wt) == \
        f"  Worktree: {wt.wt} on other @ {was}, moved since the checkpoint (was retry-queue @ {was})"

def test_worktree_not_checkpointed_yet(wt):
    add(wt)
    assert worktree_line(wt) == f"  Worktree: {wt.wt} on retry-queue @ {head(wt)}, not checkpointed yet"

@pytest.mark.parametrize("pushed", [False, True])
def test_no_worktree_but_repo_state_records_one(wt, pushed):
    add(wt)
    if pushed:
        commit_in_worktree(wt, "a.txt"); wt.git_in(wt.wt, "push", "-q", "origin", "retry-queue")
    checkpoint(wt)
    was = head(wt)
    assert wt.run("worktree", "remove", "payments-api", cwd=wt.thread).returncode == 0
    assert worktree_line(wt) == (f"  Worktree: none here. Repo state has retry-queue @ {was} "
                                 f"({'on remote' if pushed else 'local only'}); "
                                 "to bring it back run: ctx worktree add payments-api")

def test_no_worktree_and_none_recorded(wt):
    assert wt.run("label", "add", "repo:payments-api", cwd=wt.thread).returncode == 0
    assert worktree_line(wt) == "  Worktree: none. Before changing code run: ctx worktree add payments-api"

def test_a_worktree_git_cannot_read(wt):
    add(wt); checkpoint(wt)
    (wt.wt / ".git").write_text("gitdir: /nowhere\n")
    reason = f"fatal: gitfile does not point to a valid repository: {os.path.realpath(wt.wt / '.git')}"
    assert worktree_line(wt) == f"  Worktree: {wt.wt} could not be read ({reason})"

def test_a_worktree_whose_git_status_fails_is_one_line(wt):
    add(wt)
    index = Path(wt.git_in(wt.wt, "rev-parse", "--absolute-git-dir")) / "index"
    index.write_bytes(b"x" * 200)           # git: `error: bad signature ...`, then `fatal: index file corrupt`
    assert worktree_line(wt) == f"  Worktree: {wt.wt} could not be read (fatal: index file corrupt)"

def test_uncommitted_work_in_the_worktree_is_counted(wt):
    add(wt)
    (wt.wt / "a.txt").write_text("a\n")
    assert worktree_line(wt) == f"  Worktree: {wt.wt} on retry-queue @ {head(wt)}, not checkpointed yet, 1 uncommitted"
    checkpoint(wt); (wt.wt / "src/retry.py").write_text("DRAIN_TIMEOUT = 60\n")
    assert worktree_line(wt) == f"  Worktree: {wt.wt} on retry-queue @ {head(wt)}, as at the checkpoint, 2 uncommitted"

def test_a_detached_worktree(wt):
    add(wt); checkpoint(wt)
    was = head(wt)
    wt.git_in(wt.wt, "switch", "-q", "--detach")
    assert worktree_line(wt) == \
        f"  Worktree: {wt.wt} on (detached) @ {was}, moved since the checkpoint (was retry-queue @ {was})"

def test_brief_with_a_worktree_changes_nothing(wt):
    add(wt); checkpoint(wt)
    (wt.wt / "a.txt").write_text("a\n")
    status = wt.git_in(wt.wt, "status", "--porcelain")
    os.utime(wt.wt / "README.md", (1, 1))               # stat differs, content does not
    indexes = [wt.checkout / ".git/index", Path(wt.git_in(wt.wt, "rev-parse", "--absolute-git-dir")) / "index"]
    seen = lambda: (tree_hash(wt.root), [(p.stat().st_mtime_ns, p.read_bytes()) for p in indexes])
    before = seen()
    assert "  Worktree: " in brief_in(wt, wt.thread) and "  Worktree: " in brief_in(wt, wt.wt)
    assert seen() == before and wt.git_in(wt.wt, "status", "--porcelain") == status

@pytest.mark.parametrize("root", ["", "relative/wt"])
def test_no_usable_worktrees_root_is_no_worktree(wt, root):
    assert wt.run("label", "add", "repo:payments-api", cwd=wt.thread).returncode == 0
    (wt.root / "config.local.json").write_text(json.dumps({"worktrees_root": root}))
    assert worktree_line(wt) == "  Worktree: none. Before changing code run: ctx worktree add payments-api"


# Drafts a capture left in filing/ are named in the Resume section, right after Changed since.

def test_drafts_not_filed_follow_changed_since(healthy):
    d = healthy.root / "threads/26-12-11-retry-queue"
    resume = lambda: brief_in(healthy, d).split("## Resume\n", 1)[1].split("\n\n", 1)[0].splitlines()
    assert not any(line.startswith("Drafts not filed") for line in resume())
    assert healthy.run("note", "new", "Second", "--summary", "Second note.", "--labels", "repo:payments-api",
                       "--basis", "observed", cwd=d).returncode == 0
    assert healthy.run("note", "remove", "retry-queue-drops-jobs", cwd=d).returncode == 0
    lines = resume()
    changed = next(i for i, line in enumerate(lines) if line.startswith("Changed since: "))
    assert lines[changed + 1] == ("Drafts not filed: retry-queue-drops-jobs, second (in filing/). "
                                  "Tell the user before filing or discarding them.")
    assert healthy.run("note", "discard", "second", "retry-queue-drops-jobs", cwd=d).returncode == 0
    assert not any(line.startswith("Drafts not filed") for line in resume())
