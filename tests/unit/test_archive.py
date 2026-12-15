import pytest

from conftest import add, close, set_section, tree_hash

@pytest.fixture
def shut(done):
    """`done`, closed; one note sourced from the thread."""
    done.note("from-it", title="From it", summary="Filed from the thread.", repos=["payments-api"], source=done.thread.name)
    done.run("index"); done.run("save", cwd=done.thread)
    assert close(done).returncode == 0
    return done

def test_archive_leaves_a_receipt_and_removes_the_directory(shut):
    head = shut.git("rev-parse", "HEAD")
    r = shut.run("archive", "retry-queue")
    assert r.returncode == 0 and r.stdout == f"archived {shut.thread.name}; restore commit {head[:7]}\n"
    assert not shut.closed.exists()
    assert (shut.root / "archive.md").read_text() == (
        f"{shut.thread.name} | - | 2026-12-11..2026-12-11 | repo:payments-api | "
        f"Fixed in the worker's shutdown path. | from-it | {head}\n")
    assert shut.git("log", "-1", "--format=%s") == f"ctx: archive {shut.thread.name}"
    assert shut.git("status", "--porcelain") == "" and shut.run("lint").stdout == "lint: clean\n"
    assert shut.git("show", f"{head}:closed/{shut.thread.name}/keep/repro.sh") == "echo repro"

def test_the_archived_name_cannot_be_reused_and_the_note_still_passes(shut):
    shut.run("archive", "retry-queue")
    assert shut.run("__open", "retry-queue").stderr.strip() == f"ctx: {shut.thread.name} is in archive.md; pick another name"
    assert shut.run("lint").stdout == "lint: clean\n"            # the note's source is in archive.md

def test_restore_brings_back_exactly_what_was_archived(shut):
    before = tree_hash(shut.closed)
    shut.run("archive", "retry-queue")
    r = shut.run("restore", shut.thread.name, now="2027-06-01T10:00:00")
    assert r.returncode == 0 and r.stdout == f"restored {shut.thread.name} to closed/\n"
    text = (shut.closed / "THREAD.md").read_text()
    assert "closed: 2027-06-01" in text
    (shut.closed / "THREAD.md").write_text(text.replace("closed: 2027-06-01", "closed: 2026-12-11"))
    assert tree_hash(shut.closed) == before
    shut.git("checkout", "--", f"closed/{shut.thread.name}/THREAD.md")
    assert (shut.root / "archive.md").read_text() == ""
    assert shut.git("status", "--porcelain") == "" and shut.run("lint").stdout == "lint: clean\n"
    assert shut.run("reopen", "retry-queue", herdr=False).returncode == 0

def test_archive_several_in_one_commit_or_none(shut):
    other = shut.open("other")
    r = shut.run("archive", "retry-queue", "other")
    assert r.returncode == 1 and r.stderr.strip() == "ctx: other is open; close it first" and shut.closed.is_dir()

@pytest.mark.parametrize("name,message", [("no-such", "no closed thread no-such")])
def test_archive_refusals(shut, name, message):
    assert shut.run("archive", name).stderr.strip() == "ctx: " + message

def test_archive_refuses_a_thread_that_still_has_a_worktree(done):
    add(done)
    close(done)
    r = done.run("archive", "retry-queue")
    assert r.returncode == 1 and r.stderr.strip() == f"ctx: {done.thread.name} still has a worktree: {done.wt}"

def test_restore_refusals(shut):
    assert shut.run("restore", "no-such").stderr.strip() == "ctx: no receipt for no-such in archive.md"
    shut.run("archive", "retry-queue")
    path = shut.root / "archive.md"
    line = path.read_text()
    path.write_text(line.rsplit(" | ", 1)[0] + " | " + "1" * 40 + "\n")
    shut.git("commit", "-q", "--no-verify", "-am", "break the receipt")
    head = shut.git("rev-parse", "HEAD")
    r = shut.run("restore", shut.thread.name)
    assert r.returncode == 1 and r.stderr.strip() == "ctx: restore commit 1111111 is not in this repository"
    assert shut.git("rev-parse", "HEAD") == head and not shut.closed.exists() and shut.git("status", "--porcelain") == ""


# Beyond the brief's listing.

def close_new(h, name, outcome) -> str:
    """Open the thread `name`, write `outcome` as its Outcome and close it; its dated name."""
    d = h.open(name)
    set_section(d, "Outcome", outcome)
    r = h.run("close", cwd=d)
    assert r.returncode == 0, r.stderr
    return d.name

def receipt_of(h, dated) -> str:
    """The line of archive.md for `dated`, with its line break."""
    lines = [line for line in (h.root / "archive.md").read_text().splitlines(keepends=True)
             if line.startswith(dated + " | ")]
    assert len(lines) == 1, lines
    return lines[0]

def test_two_threads_archived_in_one_commit(shut):
    other = close_new(shut, "other", "Not needed after all.")
    head = shut.git("rev-parse", "HEAD")
    r = shut.run("archive", "retry-queue", "other")
    assert r.returncode == 0, r.stderr
    assert r.stdout == (f"archived {shut.thread.name}; restore commit {head[:7]}\n"
                        f"archived {other}; restore commit {head[:7]}\n")
    lines = (shut.root / "archive.md").read_text().splitlines()
    assert [line.split(" | ")[0] for line in lines] == [shut.thread.name, other]
    assert all(line.endswith(f" | {head}") for line in lines)
    assert shut.git("rev-parse", "HEAD~1") == head
    assert shut.git("log", "-1", "--format=%s") == f"ctx: archive {shut.thread.name}, {other}"
    assert not shut.closed.exists() and not (shut.root / "closed" / other).exists()
    assert shut.git("status", "--porcelain") == "" and shut.run("lint").stdout == "lint: clean\n"

def test_a_receipt_with_a_ticket_and_no_notes_or_labels(home):
    dated = close_new(home, "PAY-1432-fix", "Patched.")
    head = home.git("rev-parse", "HEAD")
    assert home.run("archive", dated.lower()).returncode == 0
    assert receipt_of(home, dated) == f"{dated} | PAY-1432 | 2026-12-11..2026-12-11 | - | Patched. | - | {head}\n"

def test_the_outcome_loses_its_bars_and_is_cut_at_120(home):
    outcome = "Use a|b then | c " + "x" * 200
    dated = close_new(home, "bars", outcome + "\nSecond line.")
    assert home.run("archive", "bars").returncode == 0
    fields = receipt_of(home, dated).split(" | ")
    assert len(fields) == 7 and fields[4] == outcome.replace("|", "/")[:120]
    assert home.run("lint").stdout == "lint: clean\n"

def test_archive_refuses_uncommitted_changes(shut):
    (shut.closed / "keep/later.txt").write_text("x\n")
    r = shut.run("archive", "retry-queue")
    assert r.returncode == 1 and r.stderr.strip() == f"ctx: closed/{shut.thread.name} has uncommitted changes"
    assert (shut.root / "archive.md").read_text() == ""

def test_a_refused_archive_commit_puts_everything_back(shut):
    (shut.root / "archive.md").write_text("not a receipt\n")
    before, head = tree_hash(shut.root), shut.git("rev-parse", "HEAD")
    r = shut.run("archive", "retry-queue")
    assert r.returncode == 1 and "line 1 is not a receipt" in r.stderr
    assert tree_hash(shut.root) == before and shut.git("rev-parse", "HEAD") == head
    assert shut.git("status", "--porcelain") == "M archive.md"
    assert list((shut.root / ".git").glob("ctx-archive-*")) == []

def test_restore_refused_while_a_new_thread_has_the_name(shut):
    shut.run("archive", "retry-queue")
    later = shut.open("retry-queue", now="2026-12-20T09:00:00")
    r = shut.run("restore", shut.thread.name)
    assert r.returncode == 1 and r.stderr.strip() == f"ctx: retry-queue is in use by {later.name}"
    assert not shut.closed.exists() and receipt_of(shut, shut.thread.name)

def test_restore_refused_when_the_commit_does_not_hold_the_thread(shut):
    shut.run("archive", "retry-queue")
    first = shut.git("rev-list", "--max-parents=0", "HEAD")
    path = shut.root / "archive.md"
    path.write_text(path.read_text().rsplit(" | ", 1)[0] + f" | {first}\n")
    shut.git("commit", "-q", "--no-verify", "-am", "point the receipt at the first commit")
    r = shut.run("restore", shut.thread.name.upper())
    assert r.returncode == 1 and r.stderr.strip() == \
        f"ctx: commit {first[:7]} does not hold closed/{shut.thread.name}"
    assert not shut.closed.exists() and shut.git("status", "--porcelain") == ""

def test_restoring_one_of_two_leaves_the_other_line(shut):
    other = close_new(shut, "other", "Not needed after all.")
    assert shut.run("archive", "retry-queue").returncode == 0
    assert shut.run("archive", "other").returncode == 0
    kept = receipt_of(shut, other)
    r = shut.run("restore", shut.thread.name.upper())          # letter case ignored
    assert r.returncode == 0, r.stderr
    assert r.stdout == f"restored {shut.thread.name} to closed/\n"
    assert (shut.root / "archive.md").read_text() == kept
    assert shut.git("log", "-1", "--format=%s") == f"ctx: restore {shut.thread.name}"
    assert shut.git("status", "--porcelain") == "" and shut.run("lint").stdout == "lint: clean\n"

def test_a_refused_restore_commit_puts_everything_back(shut):
    shut.run("archive", "retry-queue")
    path = shut.root / "archive.md"
    path.write_text(path.read_text() + "not a receipt\n")
    shut.git("commit", "-q", "--no-verify", "-am", "a bad line")
    before, head = tree_hash(shut.root), shut.git("rev-parse", "HEAD")
    r = shut.run("restore", shut.thread.name)
    assert r.returncode == 1 and "line 1 is not a receipt" in r.stderr
    assert tree_hash(shut.root) == before and shut.git("rev-parse", "HEAD") == head
    assert shut.git("status", "--porcelain") == "" and not shut.closed.exists()

@pytest.mark.parametrize("command,args", [("archive", ()), ("restore", ()), ("restore", ("a", "b"))])
def test_usage(home, command, args):
    r = home.run(command, *args)
    assert r.returncode == 1 and r.stderr.strip() == {
        "archive": "ctx: usage: ctx archive <thread> ...", "restore": "ctx: usage: ctx restore <thread>"}[command]

def test_help_lists_archive_and_restore(home):
    lines = home.run("help").stdout.splitlines()
    assert any(line.split() == ["archive", "<thread>", "...", *"remove closed threads, leaving a receipt in archive.md".split()]
               for line in lines)
    assert any(line.split() == ["restore", "<thread>", *"bring an archived thread back into closed/".split()]
               for line in lines)
    assert max(len(line) for line in lines) <= 120
