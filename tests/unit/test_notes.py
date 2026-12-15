from pathlib import Path

import pytest

from ctxlib import notes

EXPECTED = """\
---
title: Retry queue drops jobs during deploy
summary: Workers are killed before they ack, so in-flight jobs are lost.
repos: [payments-api]
domains: []
kinds: [incident]
basis: observed
source: 26-12-11-PAY-1432-retry-queue
tickets: [PAY-1432]
created: 2026-12-11
confirmed: 2026-12-11
---
"""

@pytest.fixture
def lib(home):
    assert home.run("label", "new", "repo:payments-api", "Card payments service.").returncode == 0
    home.thread = home.open("PAY-1432-retry-queue")
    return home

SUMMARY = "Workers are killed before they ack, so in-flight jobs are lost."
SLUG = "retry-queue-drops-jobs-during-deploy"
SLUG_PATH = f"knowledge/notes/{SLUG}.md"

def new(lib, title="Retry queue drops jobs during deploy", labels=("repo:payments-api", "kind:incident"),
        basis="observed", summary=SUMMARY, cwd=None, **kw):
    return lib.run("note", "new", title, "--summary", summary, "--labels", *labels, "--basis", basis,
                   cwd=cwd or lib.thread, **kw)

def draft(lib, slug):
    return lib.thread / "filing" / f"{slug}.md"

def filed(lib) -> str:
    """The note `new` drafts, filed on 2026-11-02, so its `confirmed` is that day; its text."""
    assert new(lib, now="2026-11-02T09:00:00").returncode == 0
    r = lib.run("save", "--base", lib.run("note", "base").stdout.strip(), "--no-push", cwd=lib.thread,
                now="2026-11-02T09:00:00")
    assert r.returncode == 0, r.stderr
    text = (lib.root / SLUG_PATH).read_text()
    assert "confirmed: 2026-11-02\n" in text
    return text

def test_new_writes_the_template_with_ctx_filling_dates_source_and_ticket(lib):
    r = new(lib)
    path = draft(lib, "retry-queue-drops-jobs-during-deploy")
    assert r.returncode == 0 and r.stdout == f"{path}\n" and path.read_text() == EXPECTED

def test_new_drafts_in_the_thread_and_leaves_the_library_alone(lib):
    r = new(lib)
    path = draft(lib, "retry-queue-drops-jobs-during-deploy")
    assert r.returncode == 0 and r.stdout == f"{path}\n" and path.is_file()
    assert [p.name for p in (lib.root / "knowledge/notes").iterdir()] == [".gitkeep"]
    assert new(lib).stderr.strip() == "ctx: a draft of retry-queue-drops-jobs-during-deploy is already in filing/"

def test_edit_copies_the_note_once_and_a_confirmed_draft_differs_only_in_its_date(healthy):
    thread = healthy.root / "threads/26-12-11-retry-queue"
    note = healthy.root / "knowledge/notes/retry-queue-drops-jobs.md"
    r = healthy.run("note", "edit", "retry-queue-drops-jobs", cwd=thread)
    d = thread / "filing/retry-queue-drops-jobs.md"
    assert r.stdout == f"{d}\n" and d.read_text() == note.read_text()
    d.write_text(d.read_text() + "More.\n")
    assert healthy.run("note", "edit", "retry-queue-drops-jobs", cwd=thread).stdout == f"{d}\n"
    assert d.read_text() == note.read_text() + "More.\n"            # a draft already there is left as it is
    healthy.run("note", "discard", "retry-queue-drops-jobs", cwd=thread)
    r = healthy.run("note", "confirm", "retry-queue-drops-jobs", cwd=thread, now="2026-12-20T09:00:00")
    assert r.stdout == "will confirm retry-queue-drops-jobs\n"
    assert d.read_text() == note.read_text().replace("confirmed: 2026-12-11\n", "confirmed: 2026-12-20\n") != note.read_text()

def test_remove_leaves_a_marker_and_replaces_a_draft(healthy):
    thread = healthy.root / "threads/26-12-11-retry-queue"
    healthy.run("note", "edit", "retry-queue-drops-jobs", cwd=thread)
    r = healthy.run("note", "remove", "retry-queue-drops-jobs", cwd=thread)
    assert r.stdout == "will remove retry-queue-drops-jobs\n"
    assert sorted(p.name for p in (thread / "filing").iterdir()) == [".base", "retry-queue-drops-jobs.remove"]
    assert (healthy.root / "knowledge/notes/retry-queue-drops-jobs.md").is_file()

@pytest.mark.parametrize("action", ["edit", "confirm", "remove"])
def test_draft_commands_need_a_thread_and_a_real_note(healthy, action):
    thread = healthy.root / "threads/26-12-11-retry-queue"
    assert healthy.run("note", action, "retry-queue-drops-jobs", cwd=healthy.root).stderr.strip() == "ctx: not inside a thread"
    assert healthy.run("note", action, "no-such", cwd=thread).stderr.strip() == "ctx: no note no-such"
    assert not (thread / "filing").exists()

@pytest.mark.parametrize("title,slug", [
    ("Retry queue drops jobs during deploy", "retry-queue-drops-jobs-during-deploy"),
    ("  What's `--drain` for?  ", "what-s-drain-for"),
    ("A" * 59 + " tail end", "a" * 59),
    ("x" * 80, "x" * 60)])
def test_slug(title, slug):
    assert notes.slug(title) == slug

@pytest.mark.parametrize("kw,message", [
    (dict(labels=("repo:payments-api", "kind:outage")), "unknown label(s): kind:outage"),
    (dict(basis="guessed"), "basis must be observed, read, told or inferred"),
    (dict(title="?!"), "title has no letters or digits"),
    (dict(title="one\ntwo"), "title must be one line"),
    (dict(summary=""), "summary is empty"),
    (dict(summary="   "), "summary is empty"),
    (dict(summary="one\ntwo"), "summary must be one line"),
    (dict(summary="[draft] Workers are killed"), "summary may not start with [")])
def test_new_refuses_and_writes_nothing(lib, kw, message):
    r = new(lib, **kw)
    assert r.returncode == 1 and r.stderr.strip() == "ctx: " + message
    assert [p.name for p in (lib.root / "knowledge/notes").iterdir()] == [".gitkeep"]
    assert not (lib.thread / "filing").exists()

def test_new_refuses_a_name_that_exists(lib):
    lib.note("retry-queue-drops-jobs-during-deploy", title="Retry queue", summary="S.", repos=["payments-api"])
    r = new(lib, title="RETRY QUEUE drops jobs during deploy")
    assert r.returncode == 1 and r.stderr.strip() == \
        "ctx: knowledge/notes/retry-queue-drops-jobs-during-deploy.md exists; update that note instead"

def test_new_refuses_a_name_that_exists_in_another_case(lib):
    (lib.root / "knowledge/notes/Second-Note.md").write_text("made by hand\n")
    r = new(lib, title="Second note")
    assert r.returncode == 1 and r.stderr.strip() == "ctx: knowledge/notes/second-note.md exists; update that note instead"
    assert (lib.root / "knowledge/notes/Second-Note.md").read_text() == "made by hand\n"

def test_new_needs_a_thread_and_a_label(lib):
    assert new(lib, cwd=lib.root).stderr.strip() == "ctx: not inside a thread"
    assert lib.run("note", "new", "T", "--summary", "S.", "--basis", "observed", cwd=lib.thread).returncode == 1

def test_new_needs_a_summary(lib):
    r = lib.run("note", "new", "T", "--labels", "repo:payments-api", "--basis", "observed", cwd=lib.thread)
    assert (r.returncode, r.stderr.strip()) == (1, "ctx: note new: the following arguments are required: --summary")
    assert [p.name for p in (lib.root / "knowledge/notes").iterdir()] == [".gitkeep"]

def test_a_new_note_is_filed_with_no_edit(lib):
    new(lib)
    r = lib.run("save", "--base", lib.run("note", "base").stdout.strip(), cwd=lib.thread)
    assert r.returncode == 0 and r.stdout.splitlines()[1] == "filed: retry-queue-drops-jobs-during-deploy", r.stderr
    assert (lib.root / "knowledge/notes/retry-queue-drops-jobs-during-deploy.md").read_text() == EXPECTED
    assert lib.run("lint").stdout == "lint: clean\n"

def test_a_note_being_written_does_not_block_another_threads_checkpoint(lib):
    other = lib.open("flaky-login-test")
    assert new(lib).returncode == 0                         # this thread's capture, part 2, under way
    assert lib.run("log", "checkpoint", "Found the flaky wait.", cwd=other).returncode == 0
    r = lib.run("save", "--checkpoint", "--no-push", cwd=other)
    assert r.returncode == 0 and r.stdout.startswith("saved "), r.stderr

def test_a_confirmed_note_is_filed_with_only_its_date_changed(lib):
    before = filed(lib)
    path = lib.root / "knowledge/notes/retry-queue-drops-jobs-during-deploy.md"
    after = before.replace("confirmed: 2026-11-02", "confirmed: 2026-12-11")
    r = lib.run("note", "confirm", "retry-queue-drops-jobs-during-deploy", cwd=lib.thread)
    assert r.returncode == 0 and r.stdout == "will confirm retry-queue-drops-jobs-during-deploy\n"
    assert draft(lib, "retry-queue-drops-jobs-during-deploy").read_text() == after != before == path.read_text()
    lib.run("save", "--base", lib.run("note", "base").stdout.strip(), cwd=lib.thread)
    assert path.read_text() == after

def test_confirm_several_or_none(lib):
    lib.note("second-note", title="Second", summary="S.", repos=["payments-api"])
    r = lib.run("note", "confirm", "second-note", "no-such-note", cwd=lib.thread)
    assert r.returncode == 1 and r.stderr.strip() == "ctx: no note no-such-note"
    assert not (lib.thread / "filing").exists()

def test_thread_citations():
    text = "See thread:26-11-28-PAY-1432-retry-queue/keep/repro.sh. Also (thread:26-12-01-x/keep/a b)."
    assert notes.thread_citations(text) == [("26-11-28-PAY-1432-retry-queue", "repro.sh"), ("26-12-01-x", "a")]


# Beyond the brief.

def test_a_thread_without_a_ticket_gives_a_note_without_one(home):
    assert home.run("label", "new", "repo:payments-api", "Card payments service.").returncode == 0
    thread = home.open("retry-queue")
    r = home.run("note", "new", "Drain first", "--summary", "Drain the workers before a deploy.",
                 "--labels", "repo:payments-api", "--basis", "told", cwd=thread)
    text = (thread / "filing/drain-first.md").read_text()
    assert r.returncode == 0 and "source: 26-12-11-retry-queue\ntickets: []\n" in text and "basis: told\n" in text

def test_new_from_a_subdirectory_of_the_thread(lib):
    assert new(lib, cwd=lib.thread / "keep").returncode == 0
    assert draft(lib, SLUG).read_text() == EXPECTED

def test_labels_are_listed_by_type_once_each(lib):
    assert lib.run("label", "new", "domain:billing", "Invoices and charges.").returncode == 0
    r = new(lib, labels=("kind:incident", "domain:billing", "repo:payments-api", "kind:bug", "kind:incident"))
    text = draft(lib, SLUG).read_text()
    assert r.returncode == 0 and "repos: [payments-api]\ndomains: [billing]\nkinds: [incident, bug]\n" in text

def test_every_unknown_label_is_named(lib):
    r = new(lib, labels=("domain:ledger", "repo:payments-api", "kind:outage"))
    assert r.stderr.strip() == "ctx: unknown label(s): domain:ledger, kind:outage"

def test_a_title_is_written_as_given_without_its_outer_spaces(lib):
    r = new(lib, title="  Why {source} and {created} stay as typed  ")
    text = draft(lib, "why-source-and-created-stay-as-typed").read_text()
    assert r.returncode == 0 and "title: Why {source} and {created} stay as typed\n" in text

def test_a_summary_is_written_as_given_without_its_outer_spaces(lib):
    assert new(lib, summary="  Drain with {basis}: --drain-timeout=45, then restart.  ").returncode == 0
    text = draft(lib, SLUG).read_text()
    assert "summary: Drain with {basis}: --drain-timeout=45, then restart.\nrepos:" in text

def test_a_title_may_not_start_with_a_bracket(lib):
    r = new(lib, title="[draft] Retry queue")
    assert (r.returncode, r.stderr.strip()) == (1, "ctx: title may not start with [")
    assert [p.name for p in (lib.root / "knowledge/notes").iterdir()] == [".gitkeep"]

def test_new_neither_indexes_nor_commits(lib):
    head = lib.git("rev-parse", "HEAD")
    assert new(lib).returncode == 0
    assert lib.git("rev-parse", "HEAD") == head
    assert lib.run("index", "--check").returncode == 0      # the library is as it was

@pytest.mark.parametrize("form", ["slug", "file name", "path from the home", "absolute path",
                                  "path from the working directory"])
def test_confirm_takes_a_slug_a_file_name_or_a_path(lib, form):
    note = lib.note(SLUG, title="T", summary="S.", repos=["payments-api"])
    name = {"slug": SLUG, "file name": f"{SLUG}.md", "path from the home": f"knowledge/notes/{SLUG}.md",
            "absolute path": str(lib.root / f"knowledge/notes/{SLUG}.md"),
            "path from the working directory": f"../../knowledge/notes/{SLUG}.md"}[form]
    r = lib.run("note", "confirm", name, cwd=lib.thread)
    assert (r.returncode, r.stdout) == (0, f"will confirm {SLUG}\n")
    assert draft(lib, SLUG).read_text() == note.read_text()

def test_confirm_refuses_a_path_outside_the_notes(lib):
    lib.note(SLUG, title="T", summary="S.", repos=["payments-api"])
    (lib.thread / "keep" / f"{SLUG}.md").write_text("a copy\n")
    r = lib.run("note", "confirm", f"keep/{SLUG}.md", cwd=lib.thread)
    assert (r.returncode, r.stderr.strip()) == (1, f"ctx: no note keep/{SLUG}.md")

def test_draft_commands_name_each_note_once(lib):
    lib.note(SLUG, title="T", summary="S.", repos=["payments-api"])
    lib.note("second-note", title="Second", summary="S.", repos=["payments-api"])
    r = lib.run("note", "confirm", "second-note", SLUG, "second-note.md", cwd=lib.thread)
    assert (r.returncode, r.stdout) == (0, f"will confirm second-note, {SLUG}\n")
    r = lib.run("note", "edit", "second-note.md", SLUG, "second-note", cwd=lib.thread)
    assert r.stdout == f"{draft(lib, 'second-note')}\n{draft(lib, SLUG)}\n"
    r = lib.run("note", "remove", SLUG, "second-note", SLUG, cwd=lib.thread)
    assert r.stdout == f"will remove {SLUG}, second-note\n"

def test_confirm_ignores_letter_case_and_drafts_the_name_on_disk(lib):
    (lib.root / "knowledge/notes/Second-Note.md").write_text("---\ntitle: Second\nconfirmed: 2026-01-01\n---\nBody.\n")
    r = lib.run("note", "confirm", "second-note", cwd=lib.thread)
    assert (r.returncode, r.stdout) == (0, "will confirm Second-Note\n")
    assert sorted(p.name for p in (lib.thread / "filing").iterdir()) == [".base", "Second-Note.md"]

def test_edit_takes_back_a_removal(healthy):
    thread = healthy.root / "threads/26-12-11-retry-queue"
    healthy.run("note", "remove", "retry-queue-drops-jobs", cwd=thread)
    assert healthy.run("note", "edit", "retry-queue-drops-jobs", cwd=thread).returncode == 0
    assert sorted(p.name for p in (thread / "filing").iterdir()) == [".base", "retry-queue-drops-jobs.md"]

def test_drafts_lists_drafts_then_markers_by_slug_and_ignores_the_rest(tmp_path):
    assert notes.drafts(tmp_path) == []
    filing = tmp_path / "filing"
    filing.mkdir()
    for name in ("b.md", "a.remove", "a.md", "notes.txt", ".DS_Store", ".base"):
        (filing / name).write_text("")
    assert notes.drafts(tmp_path) == [notes.Draft("a", filing / "a.md", False),
                                      notes.Draft("a", filing / "a.remove", True),
                                      notes.Draft("b", filing / "b.md", False)]

def test_usage(lib):
    for args in ([], ["delete", SLUG]):
        r = lib.run("note", *args, cwd=lib.thread)
        assert (r.returncode, r.stderr.strip()) == (1, "ctx: usage: ctx note new|edit|confirm|remove|discard|base ...")
    for action in ("edit", "confirm", "remove", "discard"):
        assert lib.run("note", action, cwd=lib.thread).returncode == 1


# `ctx note base`: the home commit a capture proposal is built on.

def test_base_prints_head_in_full_and_needs_no_thread(lib):
    head = lib.git("rev-parse", "HEAD")
    for cwd in (lib.thread, lib.root, lib.tmp):
        r = lib.run("note", "base", cwd=cwd)
        assert (r.returncode, r.stdout, r.stderr) == (0, head + "\n", ""), cwd

def test_base_changes_nothing(lib):
    new(lib)
    head, status = lib.git("rev-parse", "HEAD"), lib.git("status", "--porcelain")
    assert lib.run("note", "base", cwd=lib.thread).returncode == 0
    assert (lib.git("rev-parse", "HEAD"), lib.git("status", "--porcelain")) == (head, status)

def test_base_takes_no_arguments(lib):
    r = lib.run("note", "base", "HEAD", cwd=lib.thread)
    assert (r.returncode, r.stdout, r.stderr) == (1, "", "ctx: note base: unrecognized arguments: HEAD\n")

def test_help_lists_note(home):
    assert f"  {'note new|edit|confirm|remove|discard|base':<55}  draft notes in this thread; a save with --base files them\n" \
        in home.run("help").stdout

@pytest.mark.parametrize("text,found", [
    ("thread:26-12-01-x/keep/sub/out.txt, then", [("26-12-01-x", "sub/out.txt")]),
    ('"thread:26-12-01-x/keep/a.sql"; <thread:26-12-01-x/keep/b>', [("26-12-01-x", "a.sql"), ("26-12-01-x", "b")]),
    ("`thread:26-12-01-x/keep/c.sh`: [thread:26-12-01-x/keep/d]", [("26-12-01-x", "c.sh"), ("26-12-01-x", "d")]),
    ("'thread:26-12-01-x/keep/e.md';", [("26-12-01-x", "e.md")]),
    ("thread:26-12-01-x/scratch/f.txt and thread:26-12-01-x", []),
    ("repo:payments-api@0123abc:src/retry.py", []),
    ("subthread:26-12-01-x/keep/g", [])])
def test_more_citations(text, found):
    assert notes.thread_citations(text) == found


# Plan 4: only a confirmation moves a note's `confirmed` date; an edit leaves it as it was.

def test_an_edit_does_not_move_the_confirmed_date(lib):
    filed(lib)
    draft = Path(lib.run("note", "edit", SLUG, cwd=lib.thread).stdout.strip())
    draft.write_text(draft.read_text() + "One more line.\n")
    base = lib.run("note", "base").stdout.strip()
    assert lib.run("save", "--base", base, "--no-push", cwd=lib.thread).returncode == 0
    text = (lib.root / SLUG_PATH).read_text()
    assert "confirmed: 2026-11-02" in text and text.endswith("One more line.\n")

def test_confirm_after_an_edit_keeps_the_edit_and_sets_today(lib):
    filed(lib)
    draft = Path(lib.run("note", "edit", SLUG, cwd=lib.thread).stdout.strip())
    draft.write_text(draft.read_text() + "One more line.\n")
    assert lib.run("note", "confirm", SLUG, cwd=lib.thread).returncode == 0
    text = draft.read_text()
    assert "confirmed: 2026-12-11" in text and text.endswith("One more line.\n")

def test_confirm_dates_the_note_on_the_day_it_ran(lib):
    filed(lib)
    lib.run("note", "confirm", SLUG, cwd=lib.thread, now="2026-12-20T09:00:00")
    base = lib.run("note", "base").stdout.strip()
    lib.run("save", "--base", base, "--no-push", cwd=lib.thread, now="2026-12-23T09:00:00")
    assert "confirmed: 2026-12-20" in (lib.root / SLUG_PATH).read_text()

def test_confirm_of_a_draft_that_does_not_parse_fails_and_writes_nothing(lib):
    filed(lib)
    draft = Path(lib.run("note", "edit", SLUG, cwd=lib.thread).stdout.strip())
    draft.write_text("no frontmatter here\n")
    r = lib.run("note", "confirm", SLUG, cwd=lib.thread)
    assert r.returncode == 1 and f"{SLUG}.md" in r.stderr and draft.read_text() == "no frontmatter here\n"


# Beyond the brief: nothing is written until every note to confirm has been read.

def test_confirm_of_several_writes_nothing_when_one_draft_does_not_parse(lib):
    filed(lib)
    lib.note("second-note", title="Second", summary="S.", repos=["payments-api"])
    assert lib.run("note", "remove", "second-note", cwd=lib.thread).returncode == 0
    assert lib.run("note", "edit", SLUG, cwd=lib.thread).returncode == 0
    draft(lib, SLUG).write_text("---\ntitle: Retry queue\n")
    listing = sorted(p.name for p in (lib.thread / "filing").iterdir())
    r = lib.run("note", "confirm", "second-note", SLUG, cwd=lib.thread)
    assert (r.returncode, r.stdout, r.stderr) == \
        (1, "", f"ctx: nothing confirmed: filing/{SLUG}.md: line 1: no closing --- line; "
                "fix the draft's frontmatter, then confirm it again\n")
    assert sorted(p.name for p in (lib.thread / "filing").iterdir()) == listing
    assert draft(lib, SLUG).read_text() == "---\ntitle: Retry queue\n"

def test_confirm_of_a_note_without_frontmatter_names_it_and_drafts_nothing(lib):
    (lib.root / "knowledge/notes/made-by-hand.md").write_text("made by hand\n")
    r = lib.run("note", "confirm", "made-by-hand", cwd=lib.thread)
    assert (r.returncode, r.stderr) == (1, "ctx: nothing confirmed: knowledge/notes/made-by-hand.md: no frontmatter; "
                                           "draft it with ctx note edit, fix the draft's frontmatter, then confirm it again\n")
    assert not (lib.thread / "filing").exists()

def test_a_confirmed_draft_of_a_note_without_the_date_gets_one(lib):
    (lib.root / "knowledge/notes/no-date.md").write_text("---\ntitle: No date\n---\nBody.\n")
    assert lib.run("note", "confirm", "no-date", cwd=lib.thread).returncode == 0
    assert draft(lib, "no-date").read_text() == "---\ntitle: No date\nconfirmed: 2026-12-11\n---\nBody.\n"
