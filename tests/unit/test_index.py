import subprocess

from conftest import REPO
from ctxlib import index
from ctxlib.home import Home


def test_entry_list_and_idempotence(home):
    home.run("label", "new", "repo:payments-api", "x")
    home.note("retry-queue-drops-jobs", title="Retry queue drops jobs during deploy",
              summary="Workers are killed before ack.", repos=["payments-api"], kinds=["incident"])
    assert home.run("index").stdout.split() == ["knowledge/kinds/incident.md", "knowledge/repos/payments-api.md"]
    assert "- Retry queue drops jobs during deploy | Workers are killed before ack. | " \
           "knowledge/notes/retry-queue-drops-jobs.md" in (home.root / "knowledge/repos/payments-api.md").read_text()
    assert home.run("index").stdout == "index is current\n"
    r = home.run("index", "--check")
    assert (r.returncode, r.stdout, r.stderr) == (0, "index is current\n", "")

def test_index_check_detects_drift(home):
    p = home.root / "knowledge/INDEX.md"; p.write_text(p.read_text() + "- kind:fake |  | x\n")
    assert home.run("index", "--check").returncode == 1 and "fake" in p.read_text()


# Beyond the brief.

CURATED = """\
---
description: Card payments service.
aliases: [payments]
remote:
---
# repo: payments-api

Deploys drain the queue first.
Owner: the payments team.

<!-- ctx:notes:start -->
- stale line | from | knowledge/notes/gone.md
<!-- ctx:notes:end -->

Trailing text the user wrote.
"""

def test_rebuild_replaces_only_the_lines_between_the_markers(home):
    home.run("label", "new", "repo:payments-api", "x")
    page = home.root / "knowledge/repos/payments-api.md"
    page.write_text(CURATED)
    home.note("b-second", title="B", summary="Second.", repos=["payments-api"])
    home.note("a-first", title="A", summary="First.", repos=["payments-api"], domains=["billing"])
    home.note("c-other", title="C", summary="Other.", kinds=["bug"])
    r = home.run("index")
    assert (r.returncode, r.stderr) == (0, "")
    assert r.stdout == "knowledge/INDEX.md\nknowledge/kinds/bug.md\nknowledge/repos/payments-api.md\n"
    assert page.read_text() == CURATED.replace(
        "- stale line | from | knowledge/notes/gone.md\n",
        "- A | First. | knowledge/notes/a-first.md\n- B | Second. | knowledge/notes/b-second.md\n")

def test_index_lines_follow_the_pages(home):
    home.run("label", "new", "repo:payments-api", "x")
    (home.root / "knowledge/repos/payments-api.md").write_text(CURATED)
    assert (home.root / "knowledge/INDEX.md").read_text().splitlines()[2] == \
        "- repo:payments-api | aliases:  | x"
    assert home.run("index").stdout == "knowledge/INDEX.md\nknowledge/repos/payments-api.md\n"
    assert (home.root / "knowledge/INDEX.md").read_text().splitlines()[2] == \
        "- repo:payments-api | aliases: payments | Card payments service."

def test_a_removed_note_leaves_the_list(home):
    n = home.note("n1", title="T", summary="S", kinds=["bug"])
    home.run("index")
    assert "- T | S | knowledge/notes/n1.md\n" in (home.root / "knowledge/kinds/bug.md").read_text()
    n.unlink()
    assert home.run("index").stdout == "knowledge/kinds/bug.md\n"
    assert "<!-- ctx:notes:start -->\n<!-- ctx:notes:end -->\n" in (home.root / "knowledge/kinds/bug.md").read_text()

def test_pages_and_notes_that_cannot_be_read_are_left_alone(home):
    kinds = home.root / "knowledge/kinds"
    (kinds / "review.md").write_text("no markers here\n")
    (kinds / "feature.md").write_bytes(b"\xff\xfe not utf-8 <!-- ctx:notes:start -->\n<!-- ctx:notes:end -->\n")
    (home.root / "knowledge/notes/broken.md").write_text("---\ntitle T\n---\n")
    home.note("good", title="T", summary="S", kinds=["review", "feature", "bug"])
    before = {p: p.read_bytes() for p in kinds.glob("*.md") if p.name != "bug.md"}
    r = home.run("index")
    assert (r.returncode, r.stderr) == (0, "")
    assert r.stdout == "knowledge/INDEX.md\nknowledge/kinds/bug.md\n"     # feature, review lost their descriptions
    assert {p: p.read_bytes() for p in before} == before
    assert "notes/broken.md" not in (kinds / "bug.md").read_text()
    assert "- T | S | knowledge/notes/good.md\n" in (kinds / "bug.md").read_text()

def test_check_prints_what_would_change_and_writes_nothing(home):
    home.note("n1", title="T", summary="S", kinds=["bug"])
    bug = (home.root / "knowledge/kinds/bug.md").read_text()
    r = home.run("index", "--check")
    assert (r.returncode, r.stdout, r.stderr) == (1, "knowledge/kinds/bug.md\n", "")
    assert (home.root / "knowledge/kinds/bug.md").read_text() == bug

def test_a_missing_index_is_written_again(home):
    (home.root / "knowledge/INDEX.md").unlink()
    assert home.run("index", "--check").returncode == 1
    assert home.run("index").stdout == "knowledge/INDEX.md\n"
    assert home.git("status", "--porcelain") == ""

def test_a_crlf_page_keeps_its_line_endings_outside_the_markers(home):
    bug = home.root / "knowledge/kinds/bug.md"
    bug.write_bytes(bug.read_bytes().replace(b"\n", b"\r\n"))
    home.note("n1", title="T", summary="S", kinds=["bug"])
    home.run("index")
    want = (b"<!-- ctx:notes:start -->\n- T | S | knowledge/notes/n1.md\n<!-- ctx:notes:end -->\r\n")
    assert bug.read_bytes().startswith(b"---\r\ndescription: ") and bug.read_bytes().endswith(want)

def test_note_label_written_as_a_single_value(home):
    (home.root / "knowledge/notes/n1.md").write_text(
        "---\ntitle: T\nsummary: S\nkinds: bug\n---\nBody.\n")
    home.run("index")
    assert "- T | S | knowledge/notes/n1.md\n" in (home.root / "knowledge/kinds/bug.md").read_text()

def test_index_usage(home):
    r = home.run("index", "--bogus")
    assert r.returncode == 1 and r.stderr.startswith("ctx: index: unrecognized arguments: --bogus")

def test_index_outside_a_home():
    r = subprocess.run([str(REPO / "payload/.ctx/bin/ctx"), "index"], capture_output=True, text=True)
    assert r.returncode == 1 and r.stderr == f"ctx: not a ctx home: {REPO / 'payload'}\n"

def test_write_all_returns_sorted_paths_and_pending_writes_nothing(home):
    h = Home.require(home.root)
    home.run("label", "new", "domain:billing", "x")
    home.note("n1", title="T", summary="S", kinds=["review"], domains=["billing"])
    want = [home.root / "knowledge/domains/billing.md", home.root / "knowledge/kinds/review.md"]
    assert sorted(index.pending(h)) == want
    assert index.pending(h) and index.write_all(h) == want
    assert index.pending(h) == {} and index.write_all(h) == []
