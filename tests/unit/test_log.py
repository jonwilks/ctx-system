import time

import pytest

from ctxlib import gitio, log
from ctxlib.errors import CtxError


def test_append_adds_header_and_text(home):
    d = home.open("retry-queue"); before = (d / "LOG.md").read_bytes()
    r = home.run("log", "checkpoint", "Reproduced the drop.\nStopped before the drain test.",
                 cwd=d, now="2026-12-11T17:05:00")
    after = (d / "LOG.md").read_bytes()
    assert r.returncode == 0 and after.startswith(before)
    assert after[len(before):].decode() == \
        "## 2026-12-11 17:05 checkpoint\nReproduced the drop.\nStopped before the drain test.\n"

@pytest.mark.parametrize("args,msg", [
    (["deploy", "x"], "unknown log event: deploy"),
    (["created", "x"], "created is written by ctx itself"),
    (["reopened", "x"], "reopened is written by ctx itself"),
    (["checkpoint", "  "], "log text is empty"),
    (["checkpoint", "ok\n## 2026-01-01 00:00 close"], "log text may not contain a '## ' line")])
def test_refusals_leave_the_file_alone(home, args, msg):
    d = home.open("retry-queue"); before = (d / "LOG.md").read_bytes()
    r = home.run("log", *args, cwd=d)
    assert r.returncode == 1 and r.stderr.strip() == "ctx: " + msg and (d / "LOG.md").read_bytes() == before

def test_outside_a_thread(home):
    assert home.run("log", "checkpoint", "x", cwd=home.root).stderr.strip() == "ctx: not inside a thread"


# Beyond the brief.

USAGE = 'ctx: usage: ctx log <checkpoint|capture|close> "<text>"'


def test_events():
    assert log.EVENTS == ("created", "checkpoint", "capture", "close", "reopened")

def test_a_new_thread_has_one_created_entry_and_no_text(home):
    d = home.open("retry-queue", now="2026-11-28T09:15:00")
    assert (d / "LOG.md").read_text() == "# Log: 26-11-28-retry-queue\n\n## 2026-11-28 09:15 created\n"
    assert log.last_entry(d) == ("## 2026-11-28 09:15 created", "")

@pytest.mark.parametrize("event", ["checkpoint", "capture", "close"])
def test_each_agent_event_appends_one_entry(home, event):
    d = home.open("retry-queue"); before = (d / "LOG.md").read_text()
    r = home.run("log", event, "Filed retry-queue-drops-jobs.", cwd=d, now="2026-12-12T09:30:00")
    assert (r.returncode, r.stdout, r.stderr) == (0, f"logged {event}\n", "")
    assert (d / "LOG.md").read_text() == before + f"## 2026-12-12 09:30 {event}\nFiled retry-queue-drops-jobs.\n"

def test_entries_accumulate_and_the_last_one_is_read_back(home):
    d = home.open("retry-queue")
    assert home.run("log", "checkpoint", "First.", cwd=d, now="2026-12-11T17:00:00").returncode == 0
    assert home.run("log", "capture", "Line one.\nLine two.", cwd=d, now="2026-12-11T18:00:00").returncode == 0
    assert (d / "LOG.md").read_text() == (
        "# Log: 26-12-11-retry-queue\n\n## 2026-12-11 16:40 created\n"
        "## 2026-12-11 17:00 checkpoint\nFirst.\n"
        "## 2026-12-11 18:00 capture\nLine one.\nLine two.\n")
    assert log.last_entry(d) == ("## 2026-12-11 18:00 capture", "Line one.\nLine two.")

def test_from_a_subdirectory_of_the_thread(home):
    d = home.open("retry-queue")
    assert home.run("log", "checkpoint", "x", cwd=d / "scratch").returncode == 0
    assert log.last_entry(d) == ("## 2026-12-11 16:40 checkpoint", "x")

def test_log_does_not_commit(home):
    d = home.open("retry-queue")
    home.run("log", "checkpoint", "x", cwd=d)
    assert home.git("diff", "--name-only") == "threads/26-12-11-retry-queue/LOG.md"
    assert home.git("diff", "--cached", "--name-only") == ""
    assert home.git("rev-list", "--count", "HEAD") == "2"

def test_text_loses_surrounding_blank_lines_trailing_spaces_and_carriage_returns(home):
    d = home.open("retry-queue"); before = (d / "LOG.md").read_text()
    home.run("log", "checkpoint", "\n \n  Reproduced the drop.  \r\nStopped.\t\n\n", cwd=d)
    assert (d / "LOG.md").read_text() == before + "## 2026-12-11 16:40 checkpoint\n  Reproduced the drop.\nStopped.\n"

def test_text_that_looks_like_an_option_is_still_text(home):
    d = home.open("retry-queue")
    assert home.run("log", "capture", "--drain", cwd=d).returncode == 0
    assert log.last_entry(d) == ("## 2026-12-11 16:40 capture", "--drain")

@pytest.mark.parametrize("text", ["ok\r## 2026-01-01 00:00 close", "## Goal", "ok\n\n## "])
def test_a_header_line_by_any_line_break_is_refused(home, text):
    d = home.open("retry-queue"); before = (d / "LOG.md").read_bytes()
    r = home.run("log", "checkpoint", text, cwd=d)
    assert r.stderr.strip() == "ctx: log text may not contain a '## ' line"
    assert (d / "LOG.md").read_bytes() == before

@pytest.mark.parametrize("args", [[], ["checkpoint"], ["checkpoint", "a", "b"]])
def test_log_usage(home, args):
    d = home.open("retry-queue"); before = (d / "LOG.md").read_bytes()
    r = home.run("log", *args, cwd=d)
    assert (r.returncode, r.stderr.strip()) == (1, USAGE)
    assert (d / "LOG.md").read_bytes() == before

def test_a_missing_log_is_refused_not_recreated(home):
    d = home.open("retry-queue"); (d / "LOG.md").unlink()
    r = home.run("log", "checkpoint", "x", cwd=d)
    assert (r.returncode, r.stderr.strip()) == (1, f"ctx: {d / 'LOG.md'} is missing")
    assert not (d / "LOG.md").exists()

def test_waits_for_the_home_lock(home):
    d = home.open("retry-queue"); before = (d / "LOG.md").read_text()
    with gitio.locked(home.root):
        p = home.popen("log", "checkpoint", "x", cwd=d)
        time.sleep(0.5)
        assert p.poll() is None and (d / "LOG.md").read_text() == before
    assert p.wait(timeout=10) == 0
    assert log.last_entry(d) == ("## 2026-12-11 16:40 checkpoint", "x")

def test_append_writes_ctx_events_without_text(home, monkeypatch):
    d = home.open("retry-queue"); before = (d / "LOG.md").read_text()
    monkeypatch.setenv("CTX_TEST_NOW", "2026-12-14T08:05:00")
    log.append(d, "reopened")
    assert (d / "LOG.md").read_text() == before + "## 2026-12-14 08:05 reopened\n"

@pytest.mark.parametrize("event,text,msg", [
    ("deploy", "", "unknown log event: deploy"),
    ("close", "Done.\n## 2026-01-01 00:00 close", "log text may not contain a '## ' line")])
def test_append_refuses_before_writing(home, event, text, msg):
    d = home.open("retry-queue"); before = (d / "LOG.md").read_bytes()
    with pytest.raises(CtxError, match=msg):
        log.append(d, event, text)
    assert (d / "LOG.md").read_bytes() == before

def test_last_entry_without_a_log_or_an_entry(tmp_path):
    assert log.last_entry(tmp_path) is None
    (tmp_path / "LOG.md").write_text("# Log: 26-12-11-retry-queue\n\n")
    assert log.last_entry(tmp_path) is None

def test_last_entry_reads_a_malformed_header_as_text(tmp_path):
    (tmp_path / "LOG.md").write_text(
        "# Log: 26-12-11-retry-queue\n\n## 2026-12-11 16:40 created\n"
        "## 2026-12-11 17:00 checkpoint\nFirst.\n\n## not a header\nSecond.\n")
    assert log.last_entry(tmp_path) == ("## 2026-12-11 17:00 checkpoint", "First.\n\n## not a header\nSecond.")

@pytest.mark.parametrize("line", ["## 2026-12-11 16:40 created", "## 2026-12-11 17:05 checkpoint",
                                  "## 2026-12-11 17:05 capture", "## 2026-12-11 17:05 close",
                                  "## 2026-12-11 17:05 reopened"])
def test_header_re_matches_each_event(line):
    assert log.HEADER_RE.match(line)

@pytest.mark.parametrize("line", ["## 2026-12-11 17:05 deploy", "## 2026-12-11 17:05",
                                  "## 26-12-11 17:05 close", "## 2026-12-11 5:05 close",
                                  "## 2026-12-11 17:05 close later", "##  2026-12-11 17:05 close",
                                  "## 2026-12-11 17:05 Close", "# 2026-12-11 17:05 close"])
def test_header_re_rejects_malformed_headers(line):
    assert not log.HEADER_RE.match(line)

def test_append_after_a_hand_edit_without_a_final_newline(home):
    """The old bytes stay an exact prefix and the new header starts its own line."""
    d = home.open("retry-queue"); path = d / "LOG.md"
    path.write_bytes(path.read_bytes() + b"Added by hand")
    before = path.read_bytes()
    r = home.run("log", "checkpoint", "Next.", cwd=d, now="2026-12-11T17:05:00")
    after = path.read_bytes()
    assert r.returncode == 0 and after.startswith(before)
    assert after[len(before):] == b"\n## 2026-12-11 17:05 checkpoint\nNext.\n"
    assert log.last_entry(d) == ("## 2026-12-11 17:05 checkpoint", "Next.")

def test_append_to_an_empty_log_starts_at_the_first_line(tmp_path, monkeypatch):
    monkeypatch.setenv("CTX_TEST_NOW", "2026-12-11T17:05:00")
    (tmp_path / "LOG.md").write_bytes(b"")
    log.append(tmp_path, "checkpoint", "x")
    assert (tmp_path / "LOG.md").read_bytes() == b"## 2026-12-11 17:05 checkpoint\nx\n"
