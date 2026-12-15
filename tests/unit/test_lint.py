import json
import os
import shutil
import subprocess

import pytest

from conftest import REPO
from ctxlib import frontmatter, gitio, lint
from ctxlib.home import Home

THREAD = "threads/26-12-11-retry-queue"
NOTE = "knowledge/notes/retry-queue-drops-jobs.md"
PAGE = "knowledge/repos/payments-api.md"
RECEIPT = ("26-12-11-retry-queue | - | 2026-12-11..2026-12-11 | repo:payments-api | Done. | "
           "retry-queue-drops-jobs | " + "0" * 40 + "\n")


def edit(h, rel, old, new):
    """Replace the first `old` in the home file `rel`, which must contain it."""
    path = h.root / rel
    text = path.read_text()
    assert old in text, f"{old!r} is not in {rel}"
    path.write_text(text.replace(old, new, 1))


def append(h, rel, text):
    with open(h.root / rel, "a") as f:
        f.write(text)


def collide_alias(h):
    r = h.run("label", "new", "domain:billing", "Invoices and charges.", "--alias", "invoices")
    assert r.returncode == 0, r.stderr
    edit(h, "knowledge/domains/billing.md", "aliases: [invoices]", "aliases: [invoices, Payments]")
    assert h.run("index").returncode == 0


breaks = {
    "note-frontmatter": lambda h: edit(h, NOTE, "basis: observed", "basis: guessed"),
    "label-missing": lambda h: edit(h, f"{THREAD}/THREAD.md", "domains: []", "domains: [billing]"),
    "note-source": lambda h: edit(h, NOTE, "source: 26-12-11-retry-queue", "source: 26-01-01-gone"),
    "citation": lambda h: append(h, NOTE, "See thread:26-12-11-retry-queue/keep/missing.txt.\n"),
    "entry-frontmatter": lambda h: edit(h, PAGE, "<!-- ctx:notes:end -->", ""),
    "alias-collision": collide_alias,
    "date-format": lambda h: edit(h, NOTE, "confirmed: 2026-12-11", "confirmed: 11/12/2026"),
    "index-stale": lambda h: append(h, "knowledge/INDEX.md", "- repo:extra | aliases:  | Added by hand.\n"),
    "thread-frontmatter": lambda h: edit(h, f"{THREAD}/THREAD.md", "ticket:\n", ""),
    "thread-location": lambda h: edit(h, f"{THREAD}/THREAD.md", "status: open", "status: closed"),
    "thread-name": lambda h: append(h, "archive.md", held_receipt(h, "26-12-11-retry-queue")),
    "archive-receipt": lambda h: append(h, "archive.md", "Archived the old work.\n"),
    "log-header": lambda h: append(h, f"{THREAD}/LOG.md", "## 2026-12-11 checkpoint\nNo time given.\n"),
    "size-cap": lambda h: append(h, NOTE, "More.\n" * 60),
}


def log_append(h):
    append(h, LOG, "## 2026-12-11 17:05 checkpoint\nReproduced the drop.\n")
    h.git("add", LOG)


def log_edit_first_entry(h):
    edit(h, LOG, "## 2026-12-11 16:40 created", "## 2026-12-11 16:45 created")
    h.git("add", LOG)


def log_insert_in_middle(h):
    append(h, LOG, "## 2026-12-11 17:05 checkpoint\nReproduced the drop.\n")
    h.git("commit", "-q", "-am", "a second entry")
    edit(h, LOG, "## 2026-12-11 17:05 checkpoint", "Slipped in later.\n## 2026-12-11 17:05 checkpoint")
    h.git("add", LOG)


def log_move_to_closed_and_append(h):
    h.git("mv", THREAD, "closed/26-12-11-retry-queue")
    append(h, "closed/26-12-11-retry-queue/LOG.md", "## 2026-12-11 17:30 close\nFixed in the worker.\n")
    h.git("add", "closed/26-12-11-retry-queue/LOG.md")


def log_delete_with_receipt(h):
    h.git("rm", "-r", "-q", THREAD)
    append(h, "archive.md", RECEIPT)
    h.git("add", "archive.md")


def log_delete_without_receipt(h):
    h.git("rm", "-r", "-q", THREAD)


log_changes = {
    "append": log_append,
    "edit_first_entry": log_edit_first_entry,
    "insert_in_middle": log_insert_in_middle,
    "move_to_closed_and_append": log_move_to_closed_and_append,
    "delete_with_receipt": log_delete_with_receipt,
    "delete_without_receipt": log_delete_without_receipt,
}


def test_healthy_home_is_clean(healthy):
    r = healthy.run("lint"); assert (r.returncode, r.stdout) == (0, "lint: clean\n")

def test_staged_lint_stays_silent_when_clean(healthy):
    (healthy.root / THREAD / "scratch/a.txt").write_text("x\n"); healthy.git("add", f"{THREAD}/scratch/a.txt")
    r = healthy.run("lint", "--staged"); assert (r.returncode, r.stdout, r.stderr) == (0, "", "")

@pytest.mark.parametrize("rule", ["note-frontmatter", "label-missing", "note-source", "citation",
    "entry-frontmatter", "alias-collision", "date-format", "index-stale", "thread-frontmatter", "thread-location",
    "thread-name", "archive-receipt", "log-header", "size-cap"])
def test_each_rule_fails_on_its_fixture(healthy, rule):
    breaks[rule](healthy)
    r = healthy.run("lint")
    assert r.returncode == 1 and any(line.startswith(rule + ": ") for line in r.stdout.splitlines())
    assert "Traceback" not in r.stderr

LOG = "threads/26-12-11-retry-queue/LOG.md"
@pytest.mark.parametrize("change,ok", [("append", True), ("edit_first_entry", False),
    ("insert_in_middle", False), ("move_to_closed_and_append", True),
    ("delete_with_receipt", True), ("delete_without_receipt", False)])
def test_log_append_only(healthy, change, ok):
    log_changes[change](healthy)            # performs the change and stages it
    r = healthy.run("lint", "--staged")
    assert "Traceback" not in r.stderr and r.stderr == "" and r.returncode in (0, 1)    # lint did not crash
    lines = r.stdout.splitlines()
    assert any(l.startswith("log-append-only: ") for l in lines) == (not ok)

def test_commit_with_a_secret_is_rejected_by_git(healthy):
    f = healthy.root / "threads/26-12-11-retry-queue/scratch/env.txt"
    f.write_text("API_KEY=abcd1234abcd1234abcd1234\n"); healthy.git("add", str(f))
    # The harness's environment (its own git identity and config), as every test here uses.
    r = subprocess.run(["git", "-C", str(healthy.root), "commit", "-m", "x"], capture_output=True, text=True,
                       env=healthy._env())
    assert r.returncode != 0 and "secret: " in r.stdout + r.stderr

def test_staged_file_over_the_byte_cap(healthy):
    f = healthy.root / "threads/26-12-11-retry-queue/scratch/big.bin"
    f.write_bytes(b"0" * 1_000_001); healthy.git("add", str(f))
    assert "size-cap: " in healthy.run("lint", "--staged").stdout

def test_fresh_home_has_the_pre_commit_hook(home):
    hook = home.root / ".git/hooks/pre-commit"
    assert os.access(hook, os.X_OK) and ".ctx/hooks/pre-commit" in hook.read_text()


# Beyond the brief.

def lint_lines(h, *args) -> list:
    """The findings `ctx lint` prints; [] when it exits 0 with its clean line (silence for --staged)."""
    r = h.run("lint", *args)
    assert "Traceback" not in r.stderr and r.stderr == "", r.stderr
    if r.returncode == 0:
        assert r.stdout == ("" if "--staged" in args else "lint: clean\n")
        return []
    assert r.returncode == 1 and r.stdout
    return r.stdout.splitlines()


EXACT = {
    "note-frontmatter": [f"note-frontmatter: {NOTE}: basis is 'guessed'; use observed, read, told or inferred"],
    "label-missing": [f"label-missing: {THREAD}/THREAD.md: names domain:billing, which has no entry page"],
    "note-source": [f"note-source: {NOTE}: source '26-01-01-gone' is not a thread in threads/, closed/ or archive.md"],
    "citation": [f"citation: {NOTE}: cites thread:26-12-11-retry-queue/keep/missing.txt, which does not exist"],
    "entry-frontmatter": [f"entry-frontmatter: {PAGE}: lacks <!-- ctx:notes:end -->"],
    "alias-collision": ["alias-collision: knowledge/domains/billing.md: "
                        "alias 'Payments' is also an alias of repo:payments-api"],
    "date-format": [f"date-format: {NOTE}: confirmed is '11/12/2026', not YYYY-MM-DD"],
    "index-stale": ["index-stale: knowledge/INDEX.md: out of date; run ctx index"],
    "thread-frontmatter": [f"thread-frontmatter: {THREAD}/THREAD.md: lacks ticket"],
    "thread-location": [f"thread-location: {THREAD}/THREAD.md: status is 'closed' in threads/; expected open"],
    "thread-name": [f"thread-name: {THREAD}: 26-12-11-retry-queue is in archive.md"],
    "archive-receipt": ["archive-receipt: archive.md: line 1 is not a receipt (seven fields separated by ' | ')"],
    "log-header": [f"log-header: {LOG}: line 4 is not '## YYYY-MM-DD HH:MM <event>'"],
    "size-cap": [f"size-cap: {NOTE}: 73 lines; the cap is 60"],
}

@pytest.mark.parametrize("rule", sorted(breaks))
def test_each_break_gives_exactly_its_finding(healthy, rule):
    breaks[rule](healthy)
    assert lint_lines(healthy) == EXACT[rule]


def write(h, rel, text):
    (h.root / rel).write_text(text)


def copy_thread(h, dest, **meta):
    """A second thread: the healthy one copied to `dest`, its frontmatter updated with `meta`."""
    shutil.copytree(h.root / THREAD, h.root / dest)
    path = h.root / dest / "THREAD.md"
    old, body = frontmatter.parse(path.read_text())
    path.write_text(frontmatter.dump(dict(old, **meta), body))


def move_to_closed(h):
    (h.root / THREAD).rename(h.root / "closed/26-12-11-retry-queue")


def held_receipt(h, dated) -> str:
    """A receipt for `dated` whose commit holds closed/<dated>: a copy of the healthy thread is
    committed there and then removed, both commits past the pre-commit check."""
    copy_thread(h, f"closed/{dated}", thread=dated, status="closed")
    h.git("add", f"closed/{dated}")
    h.git("commit", "-q", "--no-verify", "-m", f"close {dated}")
    sha = h.git("rev-parse", "HEAD")
    h.git("rm", "-r", "-q", f"closed/{dated}")
    h.git("commit", "-q", "--no-verify", "-m", f"archive {dated}")
    return f"{dated} | - | 2026-11-01..2026-11-20 | repo:payments-api | Done. | - | {sha}\n"


# Each damages the healthy home one way; `ctx index` then runs, so only that finding is left.
CASES = {
    "note does not parse": (lambda h: write(h, NOTE, "---\ntitle Retry\n---\nBody.\n"),
                            f"note-frontmatter: {NOTE}: line 2: expected 'key: value'"),
    "note has no frontmatter": (lambda h: write(h, NOTE, "Just text.\n"),
                                f"note-frontmatter: {NOTE}: no frontmatter"),
    "note is not UTF-8": (lambda h: (h.root / NOTE).write_bytes(b"---\ntitle: \xff\n---\n"),
                          f"note-frontmatter: {NOTE}: cannot read: not UTF-8 text"),
    "note lacks a summary": (lambda h: edit(h, NOTE, "summary: Workers are killed before ack; "
                                            "in-flight jobs are lost unless drain is on.\n", ""),
                             f"note-frontmatter: {NOTE}: lacks summary"),
    "note has an empty title": (lambda h: edit(h, NOTE, "title: Retry queue drops jobs during deploy", "title:"),
                                f"note-frontmatter: {NOTE}: lacks title"),
    "note has no label": (lambda h: edit(h, NOTE, "repos: [payments-api]", "repos: []"),
                          f"note-frontmatter: {NOTE}: has no label in repos, domains or kinds"),
    "note names a missing label": (lambda h: edit(h, NOTE, "domains: []", "domains: [billing]"),
                                   f"label-missing: {NOTE}: names domain:billing, which has no entry page"),
    "note source is a list": (
        lambda h: edit(h, NOTE, "source: 26-12-11-retry-queue", "source: [26-12-11-retry-queue]"),
        f"note-source: {NOTE}: source '[26-12-11-retry-queue]' is not a thread in threads/, closed/ or archive.md"),
    "note cites a thread that is nowhere": (
        lambda h: append(h, NOTE, "Tried before in thread:26-01-01-gone/keep/attempt.md\n"),
        f"citation: {NOTE}: cites thread:26-01-01-gone, which is not a thread here"),
    "thread names a missing kind": (lambda h: edit(h, f"{THREAD}/THREAD.md", "kind:\n", "kind: chore\n"),
                                    f"label-missing: {THREAD}/THREAD.md: names kind:chore, which has no entry page"),
    "page lacks a description": (lambda h: edit(h, PAGE, "description: Card payments service; "
                                                "owns the retry queue.\n", ""),
                                 f"entry-frontmatter: {PAGE}: lacks description"),
    "page lacks the start marker": (lambda h: edit(h, PAGE, "<!-- ctx:notes:start -->", ""),
                                    f"entry-frontmatter: {PAGE}: lacks <!-- ctx:notes:start -->"),
    "page does not parse": (lambda h: edit(h, PAGE, "aliases: [payments, pay-api]", "aliases: [payments, pay-api"),
                            f"entry-frontmatter: {PAGE}: line 3: list not closed with ]"),
    "page has no frontmatter": (lambda h: write(h, PAGE, "# repo: payments-api\n\n<!-- ctx:notes:start -->\n"
                                                "<!-- ctx:notes:end -->\n"),
                                f"entry-frontmatter: {PAGE}: no frontmatter"),
    "alias is another label's name": (                  # by hand: `ctx label new` refuses it
        lambda h: write(h, "knowledge/domains/billing.md", "---\ndescription: Invoices.\naliases: [Payments-API]\n"
                        "---\n# domain: billing\n\n<!-- ctx:notes:start -->\n<!-- ctx:notes:end -->\n"),
        "alias-collision: knowledge/domains/billing.md: alias 'Payments-API' is the name of repo:payments-api"),
    "closed date not a date": (lambda h: edit(h, f"{THREAD}/THREAD.md", "closed:\n", "closed: 2026-12-1\n"),
                               f"date-format: {THREAD}/THREAD.md: closed is '2026-12-1', not YYYY-MM-DD"),
    "created is impossible": (lambda h: edit(h, NOTE, "created: 2026-12-11", "created: 2026-02-30"),
                              f"date-format: {NOTE}: created is '2026-02-30', not YYYY-MM-DD"),
    "created is a list": (lambda h: edit(h, NOTE, "created: 2026-12-11", "created: [2026-12-11]"),
                          f"date-format: {NOTE}: created is '[2026-12-11]', not YYYY-MM-DD"),
    "thread file has no frontmatter": (lambda h: write(h, f"{THREAD}/THREAD.md", "## Goal\n"),
                                       f"thread-frontmatter: {THREAD}/THREAD.md: no frontmatter"),
    "thread file does not parse": (lambda h: write(h, f"{THREAD}/THREAD.md", "---\nthread 26\n---\n"),
                                   f"thread-frontmatter: {THREAD}/THREAD.md: line 2: expected 'key: value'"),
    "thread file is missing": (lambda h: (h.root / THREAD / "THREAD.md").unlink(),
                               f"thread-frontmatter: {THREAD}/THREAD.md: missing"),
    "thread key is another name": (
        lambda h: edit(h, f"{THREAD}/THREAD.md", "thread: 26-12-11-retry-queue", "thread: 26-12-11-other"),
        f"thread-location: {THREAD}/THREAD.md: thread is '26-12-11-other', not the directory name 26-12-11-retry-queue"),
    "status is neither": (lambda h: edit(h, f"{THREAD}/THREAD.md", "status: open", "status: paused"),
                          f"thread-location: {THREAD}/THREAD.md: status is 'paused' in threads/; expected open"),
    "open thread under closed": (move_to_closed, "thread-location: closed/26-12-11-retry-queue/THREAD.md: "
                                                 "status is 'open' in closed/; expected closed"),
    "directory name has no date": (lambda h: copy_thread(h, "threads/2026-12-11-other", thread="2026-12-11-other"),
                                   "thread-name: threads/2026-12-11-other: not YY-MM-DD-<name>"),
    "directory date is impossible": (lambda h: copy_thread(h, "threads/26-13-01-other", thread="26-13-01-other"),
                                     "thread-name: threads/26-13-01-other: not YY-MM-DD-<name>"),
    "typed name used twice": (
        lambda h: copy_thread(h, "closed/26-11-01-Retry-Queue", thread="26-11-01-Retry-Queue", status="closed"),
        "thread-name: closed/26-11-01-Retry-Queue: typed name 'Retry-Queue' is also used by "
        "threads/26-12-11-retry-queue"),
    "unknown log event": (lambda h: append(h, LOG, "## 2026-12-11 17:00 deploy\n"),
                          f"log-header: {LOG}: line 4 is not '## YYYY-MM-DD HH:MM <event>'"),
}

@pytest.mark.parametrize("case", sorted(CASES))
def test_each_way_a_rule_fails(healthy, case):
    damage, expected = CASES[case]
    damage(healthy)
    assert healthy.run("index").returncode == 0
    assert lint_lines(healthy) == [expected]


# Notes point at threads: `source`, and citations of kept files.

OLD = "26-11-01-old-work"
CLOSED = "closed/26-12-11-retry-queue"

def close_thread(h):
    move_to_closed(h)
    edit(h, f"{CLOSED}/THREAD.md", "status: open", "status: closed")

def source_archived(h):
    append(h, "archive.md", held_receipt(h, OLD))
    edit(h, NOTE, "source: 26-12-11-retry-queue", f"source: {OLD}")

def cite_kept_file(h, where=THREAD):
    write(h, f"{where}/keep/repro.sh", "echo repro\n")
    append(h, NOTE, "Reproduce with thread:26-12-11-retry-queue/keep/repro.sh.\n")

def cite_kept_file_of_closed_thread(h):
    close_thread(h)
    cite_kept_file(h, CLOSED)

def cite_archived_thread(h):
    append(h, "archive.md", held_receipt(h, OLD))
    append(h, NOTE, f"The first attempt: thread:{OLD}/keep/attempt.md\n")

POINTERS_HERE = {
    "source in threads/": lambda h: None,
    "source in closed/": close_thread,
    "source in archive.md": source_archived,
    "citation of a kept file": cite_kept_file,
    "citation of a kept file of a closed thread": cite_kept_file_of_closed_thread,
    "citation of an archived thread": cite_archived_thread,
}

@pytest.mark.parametrize("case", sorted(POINTERS_HERE))
def test_a_note_pointing_at_a_thread_here_passes(healthy, case):
    POINTERS_HERE[case](healthy)
    assert lint_lines(healthy) == []

# archive-receipt: each line of archive.md is a receipt whose commit holds its thread.

NOT_A_RECEIPT = "line 2 is not a receipt (seven fields separated by ' | ')"
BAD_RECEIPTS = {    # line 2 of archive.md, after a good line 1; the findings
    "not a receipt": ("Archived the old work.", [NOT_A_RECEIPT]),
    "six fields": ("{old} | - | 2026-11-01..2026-11-20 | - | Done. | {sha}", [NOT_A_RECEIPT]),
    "created": ("{old} | - | 2026-11-1..2026-11-20 | - | Done. | - | {sha}", ["line 2: created is not a date"]),
    "closed": ("{old} | - | 2026-11-01..2026-02-30 | - | Done. | - | {sha}", ["line 2: closed is not a date"]),
    "no dates": ("{old} | - | - | - | Done. | - | {sha}",
                 ["line 2: created is not a date", "line 2: closed is not a date"]),
    "short sha": ("{old} | - | 2026-11-01..2026-11-20 | - | Done. | - | {short}", ["line 2: commit is not a full sha"]),
    "commit not here": ("{old} | - | 2026-11-01..2026-11-20 | - | Done. | - | " + "1" * 40,
                        ["line 2: commit 1111111 does not hold closed/{old}"]),
    "commit without the thread": ("{old} | - | 2026-11-01..2026-11-20 | - | Done. | - | {first}",
                                  ["line 2: commit {first7} does not hold closed/{old}"]),
}

@pytest.mark.parametrize("case", sorted(BAD_RECEIPTS))
def test_each_way_a_receipt_fails(healthy, case):
    line, expected = BAD_RECEIPTS[case]
    good = held_receipt(healthy, OLD)
    sha, first = good.rsplit(" | ", 1)[1].strip(), healthy.git("rev-list", "--max-parents=0", "HEAD")
    values = dict(old=OLD, sha=sha, short=sha[:7], first=first, first7=first[:7])
    append(healthy, "archive.md", good + line.format(**values) + "\n")
    assert lint_lines(healthy) == [f"archive-receipt: archive.md: {m.format(**values)}" for m in expected]

def test_a_receipt_whose_commit_holds_its_thread_passes(healthy):
    append(healthy, "archive.md", held_receipt(healthy, OLD))
    assert lint_lines(healthy) == []
    healthy.git("add", "archive.md")
    assert lint_lines(healthy, "--staged") == []

def test_staged_lint_judges_only_the_form_of_receipts(healthy):
    append(healthy, "archive.md", f"{OLD} | - | 2026-11-01..2026-11-20 | - | Done. | - | {'1' * 40}\n"
                                  "Archived the old work.\n")
    healthy.git("add", "archive.md")
    assert lint_lines(healthy, "--staged") == [f"archive-receipt: archive.md: {NOT_A_RECEIPT}"]

def test_staged_lint_ignores_receipts_the_commit_does_not_touch(healthy):
    append(healthy, "archive.md", "Archived the old work.\n")
    healthy.git("commit", "-q", "--no-verify", "-am", "a bad line")
    (healthy.root / THREAD / "scratch/a.txt").write_text("x\n"); healthy.git("add", f"{THREAD}/scratch/a.txt")
    assert lint_lines(healthy, "--staged") == []
    assert lint_lines(healthy) == [
        "archive-receipt: archive.md: line 1 is not a receipt (seven fields separated by ' | ')"]

def test_the_thread_rules_follow_label_missing():
    assert [rule for rule, _, _ in lint.RULES][:4] == ["note-frontmatter", "label-missing", "note-source", "citation"]

def test_code_citations_are_not_checked(healthy):
    append(healthy, NOTE, "Fixed in repo:payments-api@0123abc:src/retry.py and repo:ledger@fff:x.py.\n")
    assert lint_lines(healthy) == []

def test_each_citation_is_reported_once(healthy):
    append(healthy, NOTE, "thread:26-01-01-gone/keep/a.txt, thread:26-01-01-gone/keep/a.txt and "
                          "thread:26-01-01-gone/keep/b.txt\n")
    assert lint_lines(healthy) == [f"citation: {NOTE}: cites thread:26-01-01-gone, which is not a thread here",
                                   f"citation: {NOTE}: cites thread:26-01-01-gone, which is not a thread here"]


def test_log_lines_that_are_not_headers_are_text(healthy):
    append(healthy, LOG, "## 2026-12-11 17:05 checkpoint\n##not a header\n### Sub-heading\nText ## here.\n")
    assert lint_lines(healthy) == []

@pytest.mark.parametrize("rel,cap", [(NOTE, 60), (f"{THREAD}/THREAD.md", 100), ("CLAUDE.md", 150)])
def test_line_caps(healthy, rel, cap):
    path = healthy.root / rel
    n = len(path.read_text().splitlines())
    append(healthy, rel, "x\n" * (cap - n))
    assert lint_lines(healthy) == []
    append(healthy, rel, "x\n")
    assert lint_lines(healthy) == [f"size-cap: {rel}: {cap + 1} lines; the cap is {cap}"]

def test_caps_come_from_the_config(healthy):
    (healthy.root / "config.local.json").write_text('{"note_max_lines": 12}\n')
    assert lint_lines(healthy) == [f"size-cap: {NOTE}: 13 lines; the cap is 12"]

def test_a_cap_that_is_not_a_number_is_reported_and_the_default_used(healthy):
    edit(healthy, "config.json", '"note_max_lines": 60', '"note_max_lines": "sixty"')
    assert lint_lines(healthy) == ["size-cap: config.json: note_max_lines is not a whole number; using 60"]

def test_a_config_that_is_not_json_is_reported(healthy):
    write(healthy, "config.json", "{")
    lines = lint_lines(healthy)
    assert len(lines) == 1 and lines[0].startswith("size-cap: config.json: config.json is not valid JSON: ")
    assert lines[0].endswith("; ignoring it")

def test_a_bad_cap_in_the_local_config_names_that_file(healthy):
    write(healthy, "config.local.json", '{"thread_max_lines": "many"}\n')
    assert lint_lines(healthy) == ["size-cap: config.local.json: thread_max_lines is not a whole number; using 100"]


# Staged-only rules.

def stage_file(h, rel, data: bytes):
    (h.root / rel).write_bytes(data)
    h.git("add", rel)

SCRATCH = f"{THREAD}/scratch/env.txt"

@pytest.mark.parametrize("text,kind", [
    ("AK" + "IA" + "ABCDEFGHIJKLMNOP", "an AWS access key"),
    ("-----BEGIN RSA " + "PRIVATE KEY-----", "a private key"),
    ("-----BEGIN " + "PRIVATE KEY-----", "a private key"),
    ("gh" + "p_" + "a1B2" * 9, "a GitHub token"),
    ("xo" + "xb-" + "1234567890-abcdef", "a Slack token"),
    ("password: " + "hunter2hunter2hunter2", "a password, secret, token or API key"),
    ("Token = '" + "abcdefABCDEF0123/+_-", "a password, secret, token or API key"),
])
def test_secret_patterns(healthy, text, kind):
    stage_file(healthy, SCRATCH, f"first line\nsee {text} here\n".encode())
    lines = lint_lines(healthy, "--staged")
    assert lines == [f"secret: {SCRATCH}: line 2 looks like {kind}"]
    assert text not in "\n".join(lines)

@pytest.mark.parametrize("text", ["password: short", "token: str", "API_KEY = os.environ['API_KEY']",
                                  "AK" + "IA" + "abcdefghijklmnop", "-----BEGIN PUBLIC KEY-----"])
def test_not_secrets(healthy, text):
    stage_file(healthy, SCRATCH, (text + "\n").encode())
    assert lint_lines(healthy, "--staged") == []

def test_staged_rules_only_run_with_the_flag(healthy):
    stage_file(healthy, SCRATCH, b"API_KEY=abcd1234abcd1234abcd1234\n")
    stage_file(healthy, f"{THREAD}/scratch/big.bin", b"0" * 1_000_001)
    log_edit_first_entry(healthy)
    assert lint_lines(healthy) == []
    assert lint_lines(healthy, "--staged") == [
        f"log-append-only: {LOG}: earlier entries changed; LOG.md is append-only",
        f"size-cap: {THREAD}/scratch/big.bin: 1000001 bytes staged; the cap is 1000000",
        f"secret: {SCRATCH}: line 1 looks like a password, secret, token or API key",
    ]

def test_staged_content_is_checked_not_the_working_tree(healthy):
    stage_file(healthy, SCRATCH, b"API_KEY=abcd1234abcd1234abcd1234\n")
    (healthy.root / SCRATCH).write_text("cleaned, but not staged\n")
    assert lint_lines(healthy, "--staged") == [
        f"secret: {SCRATCH}: line 1 looks like a password, secret, token or API key"]
    healthy.git("add", SCRATCH)
    (healthy.root / f"{THREAD}/scratch/later.txt").write_text("API_KEY=abcd1234abcd1234abcd1234\n")
    assert lint_lines(healthy, "--staged") == []        # unstaged content is not checked

def test_a_file_at_the_byte_cap_passes(healthy):
    stage_file(healthy, f"{THREAD}/scratch/big.bin", b"0" * 1_000_000)
    assert lint_lines(healthy, "--staged") == []

def test_the_byte_cap_comes_from_the_config(healthy):
    (healthy.root / "config.local.json").write_text('{"file_max_bytes": 10}\n')
    stage_file(healthy, f"{THREAD}/scratch/small.txt", b"0123456789A")
    assert lint_lines(healthy, "--staged") == [
        f"size-cap: {THREAD}/scratch/small.txt: 11 bytes staged; the cap is 10"]

def test_only_what_the_commit_changes_is_checked(healthy):
    """Only what this commit changes is checked: a secret already in HEAD blocks nothing more."""
    (healthy.root / SCRATCH).write_text("API_KEY=abcd1234abcd1234abcd1234\n")
    healthy.git("add", SCRATCH)
    healthy.git("commit", "-q", "--no-verify", "-m", "slipped past the check")
    assert lint_lines(healthy, "--staged") == []


def test_log_edit_after_a_move_is_caught(healthy):
    log_move_to_closed_and_append(healthy)
    edit(healthy, "closed/26-12-11-retry-queue/LOG.md", "16:40 created", "16:41 created")
    healthy.git("add", "closed/26-12-11-retry-queue/LOG.md")
    assert [l for l in lint_lines(healthy, "--staged") if l.startswith("log-append-only")] == [
        "log-append-only: closed/26-12-11-retry-queue/LOG.md: earlier entries of "
        f"{LOG} changed; LOG.md is append-only"]

def test_a_reopen_move_that_appends_passes(healthy):
    healthy.git("mv", THREAD, "closed/26-12-11-retry-queue")
    edit(healthy, "closed/26-12-11-retry-queue/THREAD.md", "status: open", "status: closed")
    healthy.git("commit", "-q", "-am", "closed")
    healthy.git("mv", "closed/26-12-11-retry-queue", THREAD)
    edit(healthy, f"{THREAD}/THREAD.md", "status: closed", "status: open")
    append(healthy, LOG, "## 2026-12-12 09:00 reopened\n")
    healthy.git("add", "-A")
    assert lint_lines(healthy, "--staged") == []

def test_a_line_ending_change_is_an_edit(healthy):
    path = healthy.root / LOG
    path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
    healthy.git("add", LOG)
    assert f"log-append-only: {LOG}: earlier entries changed; LOG.md is append-only" in \
        lint_lines(healthy, "--staged")

@pytest.mark.parametrize("receipt", [
    "26-12-11-other |  | 2026-12-11..2026-12-11 |  | Done. |  | 0123abc\n",      # another thread's
    "26-12-11-retry-queue|  | 2026-12-11..2026-12-11 |  | Done. |  | 0123abc\n",  # not `<d> |`
])
def test_a_delete_needs_its_own_receipt(healthy, receipt):
    log_delete_without_receipt(healthy)
    append(healthy, "archive.md", receipt); healthy.git("add", "archive.md")
    assert f"log-append-only: {LOG}: deleted without an archive.md receipt for 26-12-11-retry-queue" in \
        lint_lines(healthy, "--staged")

def test_a_receipt_already_committed_does_not_cover_a_later_delete(healthy):
    append(healthy, "archive.md", RECEIPT)
    healthy.git("commit", "-q", "--no-verify", "-am", "receipt first")
    log_delete_without_receipt(healthy)
    assert f"log-append-only: {LOG}: deleted without an archive.md receipt for 26-12-11-retry-queue" in \
        lint_lines(healthy, "--staged")

def test_an_edited_log_is_rejected_by_git(healthy):
    log_edit_first_entry(healthy)
    r = subprocess.run(["git", "-C", str(healthy.root), "commit", "-m", "x"], capture_output=True,
                       text=True, env=healthy._env())
    assert r.returncode != 0 and "log-append-only: " in r.stdout + r.stderr


def test_lint_run_returns_findings(healthy, monkeypatch):
    healthy.use_env(monkeypatch)
    home = Home.require(healthy.root)
    assert lint.run(home) == [] and lint.run(home, staged=True) == []
    breaks["thread-frontmatter"](healthy)
    assert lint.run(home) == [lint.Finding("thread-frontmatter", f"{THREAD}/THREAD.md", "lacks ticket")]

def test_a_fresh_home_is_clean(home):
    assert lint_lines(home) == [] and lint_lines(home, "--staged") == []

def test_the_whole_payload_passes_the_staged_rules(home):
    """With no HEAD every staged file is new: this checks each file `ctx init` copies."""
    shutil.rmtree(home.root / ".git")
    home.git("init", "-q"); home.git("add", "-A")
    assert len(home.git("ls-files", "--", ".ctx").splitlines()) > 5
    assert lint_lines(home, "--staged") == []

def test_lint_takes_no_lock(healthy):
    """The check runs inside commits made under the home's lock (ctx save), so it must not wait for it."""
    with gitio.locked(healthy.root):
        p = healthy.popen("lint")
        assert p.wait(timeout=60) == 0

def test_a_commit_of_named_paths_ignores_other_staged_files(home):
    """`git commit --only` hands the check a temporary index: what else is staged is not this commit's."""
    stage_file(home, "mine.txt", b"API_KEY=abcd1234abcd1234abcd1234\n")
    home.open("retry-queue")
    assert home.git("status", "--porcelain") == "A  mine.txt"

def test_usage(home):
    r = home.run("lint", "extra")
    assert (r.returncode, r.stderr.strip()) == (1, "ctx: lint: unrecognized arguments: extra")


# `--staged` judges the commit: content from the index, findings only about what it changes.

def git_commit(h):
    return subprocess.run(["git", "-C", str(h.root), "commit", "-m", "x"], capture_output=True, text=True,
                          env=h._env())

def test_a_staged_note_fixed_only_on_disk_is_still_reported(healthy):
    path = healthy.root / NOTE; good = path.read_text()
    edit(healthy, NOTE, "basis: observed\n", "")
    healthy.git("add", NOTE)
    path.write_text(good)                               # fixed on disk, not staged
    assert lint_lines(healthy, "--staged") == [f"note-frontmatter: {NOTE}: lacks basis"]
    assert lint_lines(healthy) == []
    r = git_commit(healthy)
    assert r.returncode != 0 and f"note-frontmatter: {NOTE}: lacks basis" in r.stdout + r.stderr

def test_a_thread_broken_on_disk_blocks_no_other_commit(healthy):
    write(healthy, f"{THREAD}/THREAD.md", "## Goal\n")  # damaged on disk, not staged
    r = healthy.run("__open", "flaky-login-test")
    assert (r.returncode, r.stderr) == (0, "")
    assert healthy.git("log", "-1", "--format=%s") == "ctx: open 26-12-11-flaky-login-test"
    stage_file(healthy, "threads/26-12-11-flaky-login-test/scratch/a.txt", b"a\n")
    assert lint_lines(healthy, "--staged") == []
    assert lint_lines(healthy) == [f"thread-frontmatter: {THREAD}/THREAD.md: no frontmatter"]

def test_a_staged_note_change_without_a_rebuilt_index_is_stale(healthy):
    edit(healthy, NOTE, "summary: Workers", "summary: Deploys kill workers; workers")
    healthy.git("add", NOTE)
    assert lint_lines(healthy, "--staged") == [f"index-stale: {PAGE}: out of date; run ctx index"]

def test_a_stale_index_on_disk_does_not_block_a_scratch_commit(healthy):
    breaks["index-stale"](healthy)                      # knowledge/INDEX.md stale on disk, not staged
    stage_file(healthy, f"{THREAD}/scratch/a.txt", b"a\n")
    assert lint_lines(healthy, "--staged") == []
    assert lint_lines(healthy) == ["index-stale: knowledge/INDEX.md: out of date; run ctx index"]
    assert git_commit(healthy).returncode == 0

def test_a_staged_thread_file_is_judged_not_the_disk(healthy):
    edit(healthy, f"{THREAD}/THREAD.md", "status: open", "status: closed")
    healthy.git("add", f"{THREAD}/THREAD.md")
    edit(healthy, f"{THREAD}/THREAD.md", "status: closed", "status: open")
    assert lint_lines(healthy, "--staged") == [
        f"thread-location: {THREAD}/THREAD.md: status is 'closed' in threads/; expected open"]

def test_an_alias_collision_is_reported_when_the_commit_changes_either_page(healthy):
    collide_alias(healthy)
    healthy.git("add", "-A"); healthy.git("commit", "-q", "--no-verify", "-m", "collision slipped in")
    stage_file(healthy, f"{THREAD}/scratch/a.txt", b"a\n")
    assert lint_lines(healthy, "--staged") == []
    edit(healthy, "knowledge/kinds/bug.md", "<!-- Up to", "Check the logs first.\n\n<!-- Up to")
    healthy.git("add", "knowledge/kinds/bug.md")         # a page that is neither side
    assert lint_lines(healthy, "--staged") == []
    edit(healthy, PAGE, "<!-- Up to", "Retries live in worker/.\n\n<!-- Up to")
    healthy.git("add", PAGE)                             # repo:payments-api is one side
    assert lint_lines(healthy, "--staged") == [
        "alias-collision: knowledge/domains/billing.md: alias 'Payments' is also an alias of repo:payments-api"]

def test_a_shared_typed_name_is_reported_when_the_commit_changes_either_thread(healthy):
    copy_thread(healthy, "closed/26-11-01-Retry-Queue", thread="26-11-01-Retry-Queue", status="closed")
    healthy.git("add", "-A"); healthy.git("commit", "-q", "--no-verify", "-m", "duplicate slipped in")
    healthy.open("flaky-login-test")                     # a commit of an uninvolved thread passes
    stage_file(healthy, f"{THREAD}/scratch/a.txt", b"a\n")
    assert lint_lines(healthy, "--staged") == ["thread-name: closed/26-11-01-Retry-Queue: typed name "
                                                "'Retry-Queue' is also used by threads/26-12-11-retry-queue"]

def test_a_bad_source_is_judged_only_in_a_commit_that_changes_its_note(healthy):
    orphan = "knowledge/notes/orphan.md"
    healthy.note("orphan", title="Orphan", summary="Its thread is gone.", repos=["payments-api"],
                 source="26-01-01-gone")
    assert healthy.run("index").returncode == 0
    stage_file(healthy, f"{THREAD}/scratch/a.txt", b"a\n")
    assert lint_lines(healthy, "--staged") == []
    assert git_commit(healthy).returncode == 0
    healthy.git("add", "-A")
    r = git_commit(healthy)
    assert r.returncode != 0 and f"note-source: {orphan}: source '26-01-01-gone' is not a thread in " \
        "threads/, closed/ or archive.md" in r.stdout + r.stderr

def test_a_citation_is_judged_against_the_commit(healthy):
    write(healthy, f"{THREAD}/keep/repro.sh", "echo repro\n")      # on disk, not staged
    append(healthy, NOTE, "Reproduce with thread:26-12-11-retry-queue/keep/repro.sh.\n")
    healthy.git("add", NOTE)
    assert lint_lines(healthy, "--staged") == [
        f"citation: {NOTE}: cites thread:26-12-11-retry-queue/keep/repro.sh, which does not exist"]
    healthy.git("add", f"{THREAD}/keep/repro.sh")
    assert lint_lines(healthy, "--staged") == []

@pytest.mark.parametrize("on_disk,cited", [("Repro.sh", "repro.sh"), ("Sub/out.txt", "sub/out.txt")])
def test_a_citation_must_spell_the_kept_file_as_the_thread_does(healthy, on_disk, cited):
    (healthy.root / THREAD / "keep" / on_disk).parent.mkdir(parents=True, exist_ok=True)
    write(healthy, f"{THREAD}/keep/{on_disk}", "echo repro\n")
    append(healthy, NOTE, f"Reproduce with thread:26-12-11-retry-queue/keep/{cited}.\n")
    want = [f"citation: {NOTE}: cites thread:26-12-11-retry-queue/keep/{cited}, which does not exist"]
    assert lint_lines(healthy) == want                      # plain lint, as the capture skill runs it,
    healthy.git("add", "-A")
    assert lint_lines(healthy, "--staged") == want          # agrees with the pre-commit check

def test_caps_come_from_the_committed_config(healthy):
    edit(healthy, "config.json", '"file_max_bytes": 1000000', '"file_max_bytes": 600')   # not staged
    stage_file(healthy, f"{THREAD}/scratch/small.txt", b"0" * 601)
    assert lint_lines(healthy, "--staged") == []
    healthy.git("add", "config.json")
    assert lint_lines(healthy, "--staged") == [
        f"size-cap: {THREAD}/scratch/small.txt: 601 bytes staged; the cap is 600"]

def test_nothing_staged_is_clean_whatever_the_disk(healthy):
    for rule in ("note-frontmatter", "thread-frontmatter", "index-stale", "log-header"):
        breaks[rule](healthy)
    assert lint_lines(healthy, "--staged") == []

def test_a_staged_run_reads_the_commit_in_a_few_git_calls(healthy, monkeypatch):
    healthy.use_env(monkeypatch)
    edit(healthy, NOTE, "summary: Workers", "summary: Deploys kill workers; workers")
    assert healthy.run("index").returncode == 0
    append(healthy, LOG, "## 2026-12-11 17:05 checkpoint\nReproduced the drop.\n")
    (healthy.root / THREAD / "scratch/a.txt").write_text("a\n")
    healthy.git("add", "-A")
    calls, real = [], subprocess.run
    def counting(argv, *args, **kw):
        calls.append(argv[3])                           # git -C <root> <command>
        return real(argv, *args, **kw)
    monkeypatch.setattr(subprocess, "run", counting)
    assert lint.run(Home.require(healthy.root), staged=True) == []
    assert calls == ["rev-parse", "diff", "cat-file", "ls-files", "cat-file"]


# The pre-commit hook.

def test_payload_hook(home):
    for root in (REPO / "payload", home.root):
        hook = root / ".ctx/hooks/pre-commit"
        assert hook.read_text() == '#!/bin/sh\nexec "$(dirname "$0")/../bin/ctx" lint --staged\n'
        assert os.access(hook, os.X_OK)
    assert home.git("ls-files", "-s", ".ctx/hooks/pre-commit").startswith("100755 ")

def test_install_precommit(tmp_path):
    root = tmp_path / "it's my home"
    (root / ".git").mkdir(parents=True)
    (root / ".ctx/hooks").mkdir(parents=True)
    (root / ".ctx/hooks/pre-commit").write_text("#!/bin/sh\necho ran \"$0\"\n")
    (root / ".ctx/hooks/pre-commit").chmod(0o755)
    hook = root / ".git/hooks/pre-commit"
    assert gitio.install_precommit(root) == (True, None)
    ours = "#!/bin/sh\nexec '" + str(root).replace("'", "'\\''") + "/.ctx/hooks/pre-commit'\n"
    assert hook.read_text() == ours
    assert hook.stat().st_mode & 0o777 == 0o755
    r = subprocess.run([str(hook)], capture_output=True, text=True, cwd=str(tmp_path))
    assert (r.returncode, r.stdout) == (0, f"ran {root}/.ctx/hooks/pre-commit\n")
    assert gitio.install_precommit(root) == (False, None)
    hook.chmod(0o644)
    assert gitio.install_precommit(root) == (True, None) and hook.stat().st_mode & 0o777 == 0o755
    hook.write_text("#!/bin/sh\nexec '/old/place/.ctx/hooks/pre-commit'\n")      # the home moved
    assert gitio.install_precommit(root) == (True, None) and hook.read_text() == ours
    hook.write_text("#!/bin/sh\nexit 0\n")                                       # someone else's
    assert gitio.install_precommit(root, dry_run=True)[0] is True
    assert hook.read_text() == "#!/bin/sh\nexit 0\n" and list(hook.parent.glob("*.ctx-backup-*")) == []
    changed, backup = gitio.install_precommit(root)
    assert changed and hook.read_text() == ours
    assert backup.parent == hook.parent and backup.name.startswith("pre-commit.ctx-backup-")
    assert backup.read_text() == "#!/bin/sh\nexit 0\n"

def test_install_precommit_replaces_a_symlink_without_writing_through_it(tmp_path):
    root = tmp_path / "h"; (root / ".git/hooks").mkdir(parents=True)
    shared = tmp_path / "shared-hook"; shared.write_text("#!/bin/sh\n")
    (root / ".git/hooks/pre-commit").symlink_to(shared)
    changed, backup = gitio.install_precommit(root)
    assert changed and shared.read_text() == "#!/bin/sh\n"
    assert not (root / ".git/hooks/pre-commit").is_symlink()
    assert backup.is_symlink() and os.readlink(backup) == str(shared)

def test_backup_names_never_clash(tmp_path, monkeypatch):
    monkeypatch.setenv("CTX_TEST_NOW", "2026-12-11T16:40:00")
    path = tmp_path / "settings.json"
    assert gitio.backup_path(path) == tmp_path / "settings.json.ctx-backup-20261211-164000"
    (tmp_path / "settings.json.ctx-backup-20261211-164000").write_text("")
    (tmp_path / "settings.json.ctx-backup-20261211-164000-2").symlink_to(tmp_path / "gone")
    assert gitio.backup_path(path) == tmp_path / "settings.json.ctx-backup-20261211-164000-3"


# The config's own values (final review M5).

@pytest.mark.parametrize("name, given", [("config.local.json", '{"repo_paths": {"legacy": "src/legacy"}}\n'),
                                         ("config.json", None)])
def test_a_relative_repo_path_is_reported(healthy, name, given):
    if given is None:
        given = (healthy.root / "config.json").read_text().replace(
            '"brief_max_chars"', '"repo_paths": {"legacy": "./legacy", "pay": "~/src/pay"},\n  "brief_max_chars"')
    write(healthy, name, given)
    assert lint_lines(healthy) == [f"config: {name}: repo_paths.legacy must be an absolute path"]

def test_repo_paths_that_is_no_object_is_reported(healthy):
    write(healthy, "config.local.json", '{"repo_paths": ["/opt/pay"]}\n')
    assert lint_lines(healthy) == ["config: config.local.json: repo_paths in the config must map labels to paths"]

@pytest.mark.parametrize("key", ["worktrees_root", "repos_root"])
def test_a_root_that_is_not_a_string_is_reported(healthy, key):
    write(healthy, "config.local.json", json.dumps({key: 5}) + "\n")
    assert lint_lines(healthy) == [f"config: config.local.json: {key} must be a string"]

def test_a_sign_commits_that_is_no_boolean_is_reported(healthy):
    write(healthy, "config.local.json", '{"sign_commits": "yes"}\n')
    assert lint_lines(healthy) == ["config: config.local.json: sign_commits must be true or false"]

def test_a_staged_config_with_a_relative_repo_path_is_refused(healthy):
    edit(healthy, "config.json", '"brief_max_chars"', '"repo_paths": {"legacy": "legacy"},\n  "brief_max_chars"')
    assert lint_lines(healthy, "--staged") == []                   # not staged yet
    healthy.git("add", "config.json")
    assert lint_lines(healthy, "--staged") == ["config: config.json: repo_paths.legacy must be an absolute path"]

@pytest.mark.parametrize("value,message", [
    (5, "branch_format must be a string"),
    ("{nmae}", "branch_format has an unknown placeholder {nmae}"),
    ("fixed", "branch_format must use {name} or {thread}")])
def test_a_branch_format_ctx_cannot_use_is_reported(healthy, value, message):
    write(healthy, "config.local.json", json.dumps({"branch_format": value}) + "\n")
    assert lint_lines(healthy) == [f"config: config.local.json: {message}"]
