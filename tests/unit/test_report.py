import json
import shutil
from datetime import date, timedelta

import pytest

from conftest import add, close, tree_hash

def section(out, title):
    lines = out.split(f"## {title}", 1)[1].split("\n## ", 1)[0].splitlines()[1:]
    return [l for l in lines if l]

def test_an_empty_home_reports_none_everywhere(home):
    out = home.run("report").stdout
    assert out.splitlines()[0] == "# ctx report 2026-12-11"
    for title in ("Stale notes", "Likely duplicates", "Oversized", "Idle open threads", "Cold closed threads",
                  "Worktrees of closed threads"):
        assert section(out, title) == ["- none"], title

def test_stale_notes_by_the_confirmed_date(healthy):
    healthy.note("old", title="Old note", summary="Long ago.", repos=["payments-api"], confirmed="2026-06-14")
    healthy.note("edge", title="Edge note", summary="Just inside.", repos=["payments-api"], confirmed="2026-06-15")
    out = healthy.run("report").stdout                              # today is 2026-12-11; 180 days back is 2026-06-14
    assert section(out, "Stale notes") == ["- knowledge/notes/old.md | confirmed 2026-06-14 | Old note"]

def test_likely_duplicates_share_a_label_and_half_their_words(healthy):
    healthy.note("a", title="Retry queue drops jobs during deploy", summary="Workers killed before ack.", repos=["payments-api"])
    healthy.note("b", title="Retry queue drops jobs during deploys", summary="Workers killed before ack.", repos=["payments-api"])
    healthy.note("c", title="Retry queue drops jobs during deploy", summary="Workers killed before ack.", kinds=["bug"])
    lines = section(healthy.run("report").stdout, "Likely duplicates")
    assert "- knowledge/notes/a.md ~ knowledge/notes/b.md | 80% of words shared" in lines
    assert not any("c.md" in l for l in lines)

def test_cold_threads_and_their_worktrees(done):
    add(done)
    assert close(done).returncode == 0
    assert section(done.run("report").stdout, "Cold closed threads") == ["- none"]
    out = done.run("report", now="2027-04-22T09:00:00").stdout       # 132 days later
    assert section(out, "Cold closed threads") == [f"- {done.thread.name} | closed 2026-12-11"]
    assert section(out, "Worktrees of closed threads") == [f"- {done.thread.name} | payments-api | {done.wt} | 0 uncommitted | 0 unpushed"]

def test_an_idle_thread_is_one_nobody_touched(healthy):
    name = "26-12-11-retry-queue"
    assert section(healthy.run("report").stdout, "Idle open threads") == ["- none"]
    changed = healthy.git("log", "-1", "--format=%cs", "--", f"threads/{name}")    # git's clock is the real one
    line = section(healthy.run("report", now="2030-01-10T09:00:00").stdout, "Idle open threads")
    assert len(line) == 1 and line[0].startswith(f"- {name} | last change {changed} | ")
    (healthy.root / "threads" / name / "scratch/x.txt").write_text("x\n")
    assert section(healthy.run("report", now="2030-01-10T09:00:00").stdout, "Idle open threads") == ["- none"]

def test_report_reads_only_and_survives_a_damaged_note(healthy):
    (healthy.root / "knowledge/notes/broken.md").write_text("no frontmatter\n")
    before = tree_hash(healthy.root)
    r = healthy.run("report")
    assert r.returncode == 0 and tree_hash(healthy.root) == before
    assert section(r.stdout, "Could not read")[0].startswith("- knowledge/notes/broken.md | ")


# Beyond the brief's six.

def pad(path, lines):
    """Add lines to the file at `path` until it has `lines` lines."""
    text = path.read_text()
    path.write_text(text + "x\n" * (lines - len(text.splitlines())))

def test_one_oversized_case_per_kind(healthy):
    pad(healthy.note("long", title="Long note", summary="Many lines.", repos=["payments-api"]), 61)
    pad(healthy.note("full", title="Full note", summary="Just fits.", repos=["payments-api"]), 60)
    healthy.curate("repo:payments-api", "\n".join(f"Curated line {i}." for i in range(11)))
    pad(healthy.root / "threads/26-12-11-retry-queue/THREAD.md", 101)
    pad(healthy.root / "CLAUDE.md", 151)
    assert section(healthy.run("report").stdout, "Oversized") == [
        "- knowledge/notes/long.md | 61 lines, cap 60",
        "- knowledge/repos/payments-api.md | 11 lines, cap 10",
        "- threads/26-12-11-retry-queue/THREAD.md | 101 lines, cap 100",
        "- CLAUDE.md | 151 lines, cap 150"]

def test_ten_curated_lines_are_not_oversized(healthy):
    healthy.curate("repo:payments-api", "\n".join(f"Curated line {i}." for i in range(10)))
    assert section(healthy.run("report").stdout, "Oversized") == ["- none"]

def test_a_closed_thread_is_not_oversized(done):
    assert close(done).returncode == 0
    pad(done.closed / "THREAD.md", 101)
    assert section(done.run("report").stdout, "Oversized") == ["- none"]

def test_a_thread_reopened_after_going_cold_is_in_neither_closed_section(done):
    add(done)
    assert close(done).returncode == 0
    later = "2027-04-22T09:00:00"
    assert done.run("reopen", "retry-queue", now=later, herdr=False).returncode == 0
    out = done.run("report", now=later).stdout
    assert section(out, "Cold closed threads") == ["- none"]
    assert section(out, "Worktrees of closed threads") == ["- none"]

def test_an_archived_threads_worktree_is_listed(done):
    add(done)
    assert close(done).returncode == 0
    aside = done.tmp / "aside"
    (done.tmp / "wt" / done.thread.name).rename(aside)            # archive refuses a thread with a worktree
    assert done.run("archive", "retry-queue").returncode == 0
    aside.rename(done.tmp / "wt" / done.thread.name)
    assert section(done.run("report").stdout, "Worktrees of closed threads") == [
        f"- {done.thread.name} | payments-api | {done.wt} | 0 uncommitted | 0 unpushed"]

def test_a_worktree_git_cannot_read_is_listed_and_the_rest_reported(done):
    add(done)
    assert close(done).returncode == 0
    shutil.rmtree(done.checkout)                                   # the worktree's repository is gone
    r = done.run("report")
    assert r.returncode == 0 and section(r.stdout, "Worktrees of closed threads") == ["- none"]
    assert section(r.stdout, "Could not read")[0].startswith(f"- {done.wt} | ")

def test_an_open_thread_without_frontmatter_is_listed(healthy):
    path = healthy.root / "threads/26-12-11-retry-queue/THREAD.md"
    path.write_text("# no frontmatter\n")
    r = healthy.run("report")
    assert r.returncode == 0
    assert section(r.stdout, "Could not read") == ["- threads/26-12-11-retry-queue/THREAD.md | no frontmatter"]

def test_a_closed_thread_without_a_closed_date_is_listed(done):
    assert close(done).returncode == 0
    path = done.closed / "THREAD.md"
    path.write_text(path.read_text().replace("closed: 2026-12-11", "closed:"))
    assert section(done.run("report").stdout, "Could not read") == [
        f"- closed/{done.thread.name}/THREAD.md | closed is not a date"]

def test_the_config_sets_the_days_and_the_headings_show_them(healthy):
    name = "26-12-11-retry-queue"
    healthy.note("old", title="Old note", summary="A while ago.", repos=["payments-api"], confirmed="2026-11-11")
    changed = date.fromisoformat(healthy.git("log", "-1", "--format=%cs", "--", f"threads/{name}"))
    (healthy.root / "config.local.json").write_text(json.dumps({"stale_note_days": 30, "idle_days": 7}))
    out = healthy.run("report", now=f"{changed + timedelta(days=7)}T09:00:00").stdout
    assert "## Stale notes (not confirmed for 30 days)" in out.splitlines()
    assert "## Idle open threads (unchanged for 7 days)" in out.splitlines()
    assert "## Cold closed threads (closed 120 days or more)" in out.splitlines()
    assert section(out, "Idle open threads") == [
        f"- {name} | last change {changed} | Stop the retry queue dropping jobs during deploys."]
    assert section(healthy.run("report", now=f"{changed + timedelta(days=6)}T09:00:00").stdout,
                   "Idle open threads") == ["- none"]
    assert section(healthy.run("report").stdout, "Stale notes") == [
        "- knowledge/notes/old.md | confirmed 2026-11-11 | Old note"]

@pytest.mark.parametrize("key", ["idle_days", "stale_note_days", "cold_days"])
@pytest.mark.parametrize("value", [0, "30", 2.5, True])
def test_the_day_keys_must_be_whole_numbers_of_1_or_more(home, key, value):
    (home.root / "config.local.json").write_text(json.dumps({key: value}))
    r = home.run("report")
    assert (r.returncode, r.stderr.strip()) == (1, f"ctx: {key} must be a whole number of 1 or more")

def test_report_is_in_the_usage(home):
    assert any(line.split()[:1] == ["report"] for line in home.run("help").stdout.splitlines())
