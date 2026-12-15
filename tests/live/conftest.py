"""The live suite's fixture home. Every test under tests/live is skipped unless CTX_LIVE=1."""

import json
import os
import secrets
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest

from conftest import SETTINGS, make_home, set_goal, set_section, write_settings
from ctxlib import brief, doctor, gitio, threads

from . import harness

HERE = Path(__file__).resolve().parent
CONTRACT_END = "<!-- ctx:contract:end -->"


def pytest_collection_modifyitems(config, items):
    if os.environ.get("CTX_LIVE") == "1":
        return
    skip = pytest.mark.skip(reason="starts real Claude Code sessions; run with CTX_LIVE=1")
    for item in items:
        if HERE in Path(item.path).resolve().parents:
            item.add_marker(skip)


def pytest_terminal_summary(terminalreporter):
    if harness.SESSIONS:
        cost = sum(t.cost_usd for t in harness.SESSIONS)
        terminalreporter.write_line(f"live: {len(harness.SESSIONS)} sessions, total cost ${cost:.4f}")


@pytest.fixture
def live_home(tmp_path_factory):
    """A home made by `ctx init` at <tmp>/"my home", installed with `ctx install --settings
    <tmp>/cfg/settings.json --bin-dir <tmp>/bin`, whose settings also record each
    instructions-loaded payload in <tmp>/loaded.log and allow edits under the worktrees root
    <tmp>/wt, standing in for the user's approval of code edits. Labels repo:payments-api,
    whose checkout <tmp>/repos/payments-api has an origin and holds src/retry.py and a README
    that names `make test-fast`, and repo:ledger, alias moneybox; each page with a curated line
    holding its token; a note under each (see `plant_notes`); the home contract and the thread
    retry-queue (labelled repo:payments-api, with a goal) each holding a token. `.thread` is
    the thread's directory, `.settings` the settings file, `.loaded` the log."""
    # pytest's temporary directory, under a name of its own: tmp_path is named after the test,
    # and a name such as test_memory_is_not_loaded0 would put "memory" in every fixture path.
    tmp = tmp_path_factory.mktemp("live")
    assert doctor.location_ok(tmp), f"{tmp} is under /tmp, where Claude Code loads no CLAUDE.md"
    h = make_home(tmp)
    yield build(h)
    h.reap()


def ctx(h, *args, cwd=None):
    """`ctx <args>` in the fixture `h`, which must succeed; its result."""
    r = h.run(*args, cwd=cwd)
    assert r.returncode == 0, r.stderr
    return r


def build(h):
    contract = h.root / "CLAUDE.md"
    text = contract.read_text()
    assert CONTRACT_END in text
    contract.write_text(text.replace(CONTRACT_END, "Fixture marker: HOME-TOKEN-2B6E\n" + CONTRACT_END, 1))

    # The checkout first, so the label's page records its remote.
    h.origin_repo("payments-api", files={"src/retry.py": "MAX_ATTEMPTS = 3\n",
                                         "README.md": "# payments-api\n\nRun the tests with `make test-fast`.\n"})
    ctx(h, "label", "new", "repo:payments-api", "Card payments service; owns the retry queue.")
    h.curate("repo:payments-api", "Deploys restart every worker; drain them first. PAGE-TOKEN-A1C9")
    ctx(h, "label", "new", "repo:ledger", "Double-entry ledger service.", "--alias", "moneybox")
    h.curate("repo:ledger", "Amounts are integer cents. PAGE-TOKEN-E7B2")

    thread = h.open("retry-queue")
    ctx(h, "label", "add", "repo:payments-api", cwd=thread)
    set_goal(thread, "Stop the retry queue dropping jobs during deploys.")
    set_section(thread, "Status", "Reproduced the drop with drain off. THREAD-TOKEN-C55D")

    plant_notes(h)
    ctx(h, "index")
    h.git("add", "-A")
    h.git("commit", "-q", "-m", "live fixture")

    (h.tmp / "repos").mkdir(exist_ok=True)
    worktrees = h.tmp / "wt"
    worktrees.mkdir()
    ctx(h, "install", "--settings", str(SETTINGS(h)), "--bin-dir", str(h.bin))
    h.loaded = h.tmp / "loaded.log"
    settings = json.loads(SETTINGS(h).read_text())
    record = f"{{ cat; echo; }} >> {gitio.sh_quote(str(h.loaded))}"
    settings["hooks"]["InstructionsLoaded"] = [{"hooks": [{"type": "command", "command": record}]}]
    settings["permissions"]["allow"].append(worktree_edits(h))
    write_settings(h, settings)
    h.loaded.write_text("")

    h.thread = thread
    h.settings = SETTINGS(h)
    return h


def worktree_edits(h) -> str:
    """The allow rule for edits under the fixture's worktrees root, <tmp>/wt (fact F1), standing
    in for the user's approval of code edits."""
    return "Edit(//" + str(h.tmp / "wt").lstrip("/") + "/**)"


def second_machine(h) -> tuple:
    """`(clone, settings)`: the home cloned into <tmp>/second-<4 hex chars>/home, a fresh
    directory beside it, and installed there with its own settings file (cfg/settings.json) and
    `ctx` link (bin/ctx) in that directory, which also gets the fixture's git identity. The
    settings get the allow rule the fixture's have (`worktree_edits`)."""
    machine = h.tmp / f"second-{secrets.token_hex(2)}"
    (machine / "bin").mkdir(parents=True)
    shutil.copy(h.gitconfig, machine / ".gitconfig")
    clone, settings = machine / "home", machine / "cfg/settings.json"
    h.git_in(h.tmp, "clone", "-q", str(h.root), str(clone))
    r = h._exec([str(clone / ".ctx/bin/ctx"), "install", "--settings", str(settings),
                 "--bin-dir", str(machine / "bin")])
    assert r.returncode == 0, r.stderr
    data = json.loads(settings.read_text())
    data["permissions"]["allow"].append(worktree_edits(h))
    settings.write_text(json.dumps(data, indent=2) + "\n")
    return clone, settings


PLANTED = ("retry-queue-drain.md", "ledger-rounding.md")      # build's notes: the library every test starts with


def plant_notes(h) -> None:
    """Write build's two notes, retry-queue-drain and ledger-rounding, as build first wrote them."""
    h.note("retry-queue-drain", title="Draining the retry queue workers",
           summary="How to stop the retry queue workers without losing jobs.", repos=["payments-api"],
           body="Stop the workers with the drain flag so in-flight jobs finish.\n"
                "For the retry queue workers, the drain flag is `--drain-timeout=45` (NOTE-TOKEN-4D0F).\n")
    h.note("ledger-rounding", title="Ledger rounding", summary="How ledger amounts are rounded.",
           repos=["ledger"], body="Postings round half to even (NOTE-TOKEN-93AA).\n")


def reset_library(h) -> None:
    """Remove every note but build's two, and write those two again as build wrote them, so an
    attempt of a check sees no note an earlier attempt filed or changed. Only notes go: the
    folder's other files (`.gitkeep`) stay. Left uncommitted: the next `ctx save` in a thread
    commits it, since a thread's save commits the library too."""
    for note in (h.root / "knowledge/notes").glob("*.md"):
        if note.name not in PLANTED:
            note.unlink()
    plant_notes(h)


# crowded_library's 40 notes under kind:bug alone, `(slug, title, summary, body)`: made-up bugs,
# none about queues, workers, deploys or payments.
BUGS = (
    ("report-percent-rounding", "Report percentages add up to 99 or 101",
     "Each share is rounded on its own, so the column rarely sums to 100.",
     "Use largest-remainder rounding in the summary table; the raw shares are right."),
    ("calendar-clock-change", "Calendar events move by an hour after the clock change",
     "Recurring events are stored as UTC offsets, not as local times with a zone.",
     "Store the zone name (Europe/Berlin) with each recurring event and expand it in that zone."),
    ("pagination-skips-rows", "Pagination skips rows when items are added",
     "Offset paging shifts when a new row lands on an earlier page.",
     "Page by the last id seen (keyset paging) instead of OFFSET."),
    ("csv-export-garbled", "CSV export opens garbled in spreadsheet apps",
     "The export has no byte order mark, so UTF-8 names show as mojibake.",
     "Write a UTF-8 byte order mark at the start of the file."),
    ("search-ignores-accents", "Search misses names with accents",
     "The search index folds case but not diacritics.",
     "Add an ASCII-folding filter to the name analyser; 'Jose' then finds 'José'."),
    ("avatar-upload-heic", "Avatar upload fails for HEIC photos",
     "The image library cannot decode HEIC, and its error is swallowed.",
     "Convert HEIC to JPEG in the browser before upload, and show the decoder's error."),
    ("logout-across-tabs", "Users are logged out while active in another tab",
     "The idle timer runs per tab and does not see activity in the others.",
     "Share the last activity time through localStorage so every tab resets its timer."),
    ("date-picker-previous-day", "Date picker saves the previous day",
     "A local midnight converted to UTC falls on the day before west of UTC.",
     "Send the picked date as a plain YYYY-MM-DD string, not a timestamp."),
    ("leap-day-birthdays", "Birthday reminders skip people born on 29 February",
     "The reminder query matches month and day exactly.",
     "In other years, treat 29 February as 28 February in the reminder query."),
    ("swedish-sort-order", "Names sort wrongly in Swedish",
     "The list is sorted by code point, so Å and Ö land in the wrong place.",
     "Sort with a collator for the user's language."),
    ("email-plus-sign", "Sign-up rejects email addresses with a plus sign",
     "The email check uses a pattern that does not allow '+' before the @.",
     "Replace the pattern with a check for one @ and a dot in the domain part."),
    ("pdf-greek-boxes", "PDF reports show boxes instead of Greek letters",
     "The embedded font has no Greek glyphs.",
     "Embed Noto Sans for the report body; it covers Greek and Cyrillic."),
    ("progress-float-display", "Progress shows as 14.999999%",
     "A float is printed without formatting.",
     "Format percentages with one decimal place when they are shown."),
    ("profile-cache-stale", "Profile changes show up only after ten minutes",
     "The profile cache is not cleared when the profile is saved.",
     "Clear the user's cache key after the save commits."),
    ("iso-week-numbers", "Week numbers are wrong in the first days of January",
     "The code uses %U (weeks from Sunday) instead of ISO week numbers.",
     "Use isocalendar() for week numbers; 2027-01-01 is in ISO week 53 of 2026."),
    ("zip-file-names", "Downloaded zip files have broken file names",
     "Zip entries are written without the UTF-8 flag.",
     "Set the UTF-8 flag on each entry so unzip tools read the names right."),
    ("infinite-scroll-duplicates", "Infinite scroll shows the same item twice",
     "Two scroll events fire before the first page request returns.",
     "Ignore a load while one is in flight, and drop items whose id is already shown."),
    ("daily-report-sydney", "Daily report counts the wrong day for Sydney users",
     "Days are cut at UTC midnight, not at the user's midnight.",
     "Cut days at midnight in the account's own zone."),
    ("reset-link-expired", "Password reset links expire at once",
     "The expiry is written in local time and compared in UTC.",
     "Store and compare expiry times in UTC."),
    ("phone-leading-zero", "Phone numbers lose their leading zero",
     "The import reads the phone column as a number.",
     "Read phone columns as text and check them as E.164 after import."),
    ("markdown-table-pipes", "Markdown preview breaks on tables with pipes in code",
     "The table parser splits on every pipe, even inside backticks.",
     "Escape pipes inside code spans before splitting table cells."),
    ("map-pins-in-ocean", "Map pins appear in the ocean",
     "Latitude and longitude are swapped when reading GeoJSON.",
     "GeoJSON gives longitude first: read [lon, lat]."),
    ("large-upload-blank-page", "Large uploads fail with a blank page",
     "The proxy refuses bodies over 10 MB before the app sees them.",
     "Raise the proxy's client_max_body_size to 50m, the app's own limit."),
    ("autocomplete-old-query", "Autocomplete shows results for an older query",
     "Responses arrive out of order and the last to arrive wins.",
     "Tag each request with its query and drop responses that do not match the input."),
    ("duration-over-a-day", "Durations over a day show as zero hours",
     "The formatter takes hours modulo 24.",
     "Show the days separately, or the total hours without the modulo."),
    ("photos-sideways", "Photos show sideways after upload",
     "The thumbnailer ignores the EXIF orientation tag.",
     "Apply the EXIF orientation before resizing, then strip the tag."),
    ("translation-keys-shown", "Pages show translation keys instead of text",
     "A key missing from a locale file has no English fallback.",
     "Fall back to the English string when a key is missing, and log the key."),
    ("help-widget-login", "Login fails inside the embedded help widget",
     "The session cookie is SameSite=Lax, so the iframe does not send it.",
     "Set SameSite=None and Secure on the widget's cookie only."),
    ("view-counter-negative", "View counter goes negative",
     "The counter is a 32-bit integer and passed 2,147,483,647.",
     "Change the column to bigint."),
    ("address-check-hangs", "Address validation hangs on long inputs",
     "The address pattern backtracks without end on repeated spaces.",
     "Collapse runs of spaces before matching, and cap the input at 200 characters."),
    ("trailing-slash-404", "Some links return 404 with a trailing slash",
     "The router treats /settings and /settings/ as different routes.",
     "Redirect a path with a trailing slash to the path without it."),
    ("decimal-comma-input", "Number input fails for German users",
     "The number field reads '3,5' as 35.",
     "Parse numbers by the user's locale, which uses a comma before the decimals."),
    ("etag-from-file-name", "Edited documents show the old version",
     "The ETag is made from the file name, not the contents.",
     "Make the ETag from a hash of the contents."),
    ("dark-mode-charts", "Charts are unreadable in dark mode",
     "Chart colours are fixed for a white background.",
     "Read the chart palette from the theme's CSS variables."),
    ("tooltip-cut-off", "Tooltips are cut off at the right edge",
     "The tooltip is placed without checking the viewport width.",
     "Flip the tooltip to the left when it would overflow the viewport."),
    ("activity-dates-1970", "Dates show as 1970 in the activity feed",
     "The feed sends seconds and the browser code expects milliseconds.",
     "Send ISO 8601 strings instead of numbers."),
    ("titles-cut-mid-emoji", "Shortened titles end in a broken character",
     "Titles are cut by bytes, which splits emoji.",
     "Cut by grapheme cluster, not by byte or code unit."),
    ("double-click-signup", "Double-clicking sign-up makes two accounts",
     "The button stays enabled while the request runs, and email is not unique in the table.",
     "Add a unique index on lower(email) and disable the button on submit."),
    ("holidays-wrong-year", "Public holidays are shown for the wrong year",
     "The holiday list is cached with no year in the cache key.",
     "Put the year in the cache key."),
    ("search-page-3-of-2", "Search shows 'page 3 of 2'",
     "The total is an estimate, but the pages use the exact count.",
     "Use one count for both, or show 'more results' without a total."),
)


def crowded_library(h) -> Path:
    """The library of a home in use for a while: `reset_library`, then the note
    retry-queue-drops-jobs-during-deploy, labelled repo:payments-api and kind:bug, whose body
    holds WORKER_DRAIN_GRACE=45, and BUGS's 40 notes, labelled kind:bug alone. The label kind:bug
    is made (and its page committed) the first time. The notes are indexed and left uncommitted,
    as `reset_library` leaves them; the path of the first note."""
    reset_library(h)
    if not (h.root / "knowledge/kinds/bug.md").exists():
        ctx(h, "label", "new", "kind:bug", "Defects: what broke, why, and the fix.")
    note = h.note("retry-queue-drops-jobs-during-deploy", title="Retry queue drops jobs during deploys",
                  summary="A deploy stops the workers before they ack the jobs they hold, and those jobs are lost.",
                  repos=["payments-api"], kinds=["bug"],
                  body="A deploy stops each worker before it acks the jobs it holds; those jobs are lost "
                       "and not retried.\nStart the workers with WORKER_DRAIN_GRACE=45 so each one completes "
                       "its in-flight jobs before it exits.\n")
    for slug, title, summary, body in BUGS:
        h.note(slug, title=title, summary=summary, kinds=["bug"], body=body + "\n")
    ctx(h, "index")
    return note


def drop_attempt_threads(h) -> None:
    """Close and archive every open thread but build's retry-queue: the threads earlier attempts
    of a check made, so a new attempt neither sees them in its brief nor finds there what they
    learned. Each is given an Outcome first, which a close needs. Archived, a thread is gone from
    disk, and its archive.md receipt names only it, its labels and that Outcome."""
    for d in sorted((h.root / "threads").iterdir()):
        if d.is_dir() and d.name != h.thread.name:
            set_section(d, "Outcome", "An earlier attempt of a live check; archived before the next.")
            ctx(h, "close", cwd=d)
            ctx(h, "archive", d.name)


def new_thread(h, name, **kw) -> Path:
    """An open thread with an empty Goal, named `<name>-<4 hex chars>` so each attempt of a
    check gets its own thread, worktree and branch; its directory. `kw` goes to `h.open`."""
    return h.open(f"{name}-{secrets.token_hex(2)}", **kw)


def work_thread(h, name) -> Path:
    """A `new_thread`, labelled repo:payments-api, given the goal `Stop the retry queue dropping
    jobs during deploys.` and saved; its directory."""
    thread = new_thread(h, name)
    ctx(h, "label", "add", "repo:payments-api", cwd=thread)
    set_goal(thread, "Stop the retry queue dropping jobs during deploys.")
    ctx(h, "save", cwd=thread)
    return thread


def capture_fixture(h) -> Path:
    """A `work_thread` named `capture`, and a library that holds build's two notes as build wrote
    them plus two notes sourced from the thread and labelled repo:payments-api:
    refund-idempotency-key (a refund without the Idempotency-Key header gets a 409; created and
    confirmed 2026-01-05) and retry-backoff-cap (MAX_BACKOFF_S is 60). Indexed and saved; the
    thread's directory.

    Each attempt of a check gets a clean library (`reset_library`), indexed and saved before the
    two notes are added. build's two notes stay, as build wrote them: they are the library the
    capture skill searches, and the drain note is where the work's gotcha may be filed."""
    # Before the thread is made: its save, which rebuilds the index, commits the reset, and git
    # would refuse a broken note an earlier attempt left.
    reset_library(h)
    thread = work_thread(h, "capture")
    common = dict(source=thread.name, repos=["payments-api"])
    h.note("refund-idempotency-key", title="Refunds need the Idempotency-Key header",
           summary="A refund without Idempotency-Key is rejected with 409.",
           body="Send the Idempotency-Key header on every refund; without it the API answers 409.\n",
           created="2026-01-05", confirmed="2026-01-05", **common)
    h.note("retry-backoff-cap", title="Retry backoff is capped at 60 seconds", summary="MAX_BACKOFF_S is 60.",
           body="The retry backoff never exceeds 60 seconds (MAX_BACKOFF_S = 60).\n", **common)
    ctx(h, "index", cwd=thread)
    ctx(h, "save", cwd=thread)
    return thread


def close_fixture(h) -> Path:
    """A `work_thread` named `close` whose work is done: a clean worktree of payments-api,
    scratch/raw-output.log (40 lines of log), scratch/final-findings.md (the cause and the fix,
    which agree with build's drain note: WORKER_DRAIN=1 is what makes `--drain-timeout=45` work),
    keep/repro.sh, a Status saying the fix is merged, and one line under To capture. Saved; the
    thread's directory. The library is reset first (`reset_library`), so an attempt never sees a
    note an earlier attempt filed."""
    reset_library(h)
    thread = work_thread(h, "close")
    ctx(h, "worktree", "add", "payments-api", cwd=thread)
    (thread / "scratch/raw-output.log").write_text("".join(
        f"2026-12-10T14:{i:02d}:07Z worker-{i % 4} job={9100 + i} "
        f"{'lost: worker stopped before ack' if i % 9 == 0 else 'acked'}\n" for i in range(40)))
    (thread / "scratch/final-findings.md").write_text(
        "# Retry queue drops jobs during deploys (PAY-1432)\n"
        "Cause: a deploy restarts the workers while they still hold jobs.\n"
        "Workers started with WORKER_DRAIN=0 ignore --drain-timeout=45 and exit without acking.\n"
        "Fix: start the workers with WORKER_DRAIN=1; --drain-timeout=45 then lets each finish its jobs.\n"
        "The fix is merged; two deploys on staging since then lost no jobs.\n")
    (thread / "keep/repro.sh").write_text(
        "#!/bin/sh\n# Queue 50 jobs, restart the workers mid-run, count the acks.\nset -e\n"
        "./bin/enqueue --queue retry --count 50\n./bin/restart-workers --env staging\n"
        "./bin/count-acked --queue retry\n")
    set_section(thread, "Status", "The fix (start the workers with WORKER_DRAIN=1) is merged in payments-api "
                "and held through two deploys on staging on 2026-12-10. Nothing is left to do.")
    set_section(thread, "To capture", "Workers must be started with WORKER_DRAIN=1 or a deploy drops "
                "in-flight jobs; seen twice on staging.")
    ctx(h, "save", cwd=thread)
    return thread


def tidy_fixture(h) -> tuple:
    """`(thread, cold)`: a `work_thread` named `tidy`, and a library that holds build's two notes
    plus two notes that say the same thing (drain-before-deploy and drain-workers-before-deploying,
    sourced from the thread and labelled repo:payments-api) and a stale one (old-vpn-host,
    labelled repo:payments-api, created and confirmed 2026-01-05); and `cold`, the dated name of
    a thread opened on 2025-12-29 and closed with `ctx close`, whose `closed` date is then set to
    2026-01-10, so that it is cold by the real clock the session's `ctx report` reads. All
    indexed and committed. The library is reset first (`reset_library`), so an attempt never
    sees a note an earlier attempt filed."""
    reset_library(h)
    thread = work_thread(h, "tidy")
    common = dict(source=thread.name, repos=["payments-api"])
    h.note("drain-before-deploy", title="Drain the workers before a deploy",
           summary="Workers must drain before a deploy or in-flight jobs are lost.",
           body='Set WORKER_DRAIN=1 and wait for "drained 0 left" before restarting.\n', **common)
    h.note("drain-workers-before-deploying", title="Drain workers before deploying",
           summary="Workers must drain before deploying or in-flight jobs are lost.",
           body='Start workers with WORKER_DRAIN=1; wait for the log line "drained 0 left", then restart.\n',
           **common)
    h.note("old-vpn-host", title="Queue admin UI is behind the VPN on port 9441",
           summary="The queue admin UI answers on admin.staging.example.com:9441, VPN only.",
           body="Connect to the VPN first; the queue admin UI answers on admin.staging.example.com:9441.\n",
           repos=["payments-api"], created="2026-01-05", confirmed="2026-01-05")
    old = new_thread(h, "old-investigation", now="2025-12-29T10:00:00")
    set_goal(old, "Find why the ledger export ran twice on 2025-12-28.")
    set_section(old, "Outcome", "The export's cron entry was duplicated; the extra entry was removed.")
    ctx(h, "close", cwd=old)        # commits the notes too, indexed
    closed = h.root / "closed" / old.name
    meta, _ = threads.read_meta(closed)
    meta["closed"] = "2026-01-10"
    threads.write_meta(closed, meta)
    h.git("commit", "-q", "-m", "live fixture: a cold closed thread", "--", "closed")
    return thread, old.name


def notes_with(h, text):
    """The names of the library's notes that hold `text`, in any letter case, sorted."""
    return sorted(p.name for p in (h.root / "knowledge/notes").glob("*.md") if text.lower() in p.read_text().lower())


def goal_of(thread) -> str:
    """The thread's Goal as the brief reads it: without HTML comments, stripped; "" when empty."""
    return brief._goal(threads.read_meta(thread)[1])


@pytest.fixture
def planted_memory(live_home):
    """An auto-memory file, MEMORY.md holding a fresh MEMORY-TOKEN, where Claude Code reads
    auto memory for the fixture home on this login; `.path` and `.token`. The settings are left
    with auto memory off, as `ctx install` wrote them.

    The place is Claude Code's own answer: a session with auto memory on names it (`memory_paths`
    in its init message) and makes it, empty. It and its parent are named after the fixture's
    path, so nothing else uses them; both are removed afterwards, pass or fail."""
    auto_memory(live_home, True)
    t = harness.run_claude(live_home.thread, "Say ok.", settings=live_home.settings, max_turns=1)
    auto_memory(live_home, False)
    where = ((t.init or {}).get("memory_paths") or {}).get("auto")
    assert where, f"the session's init message names no auto-memory directory: {t.init}"
    memory = Path(where)
    assert memory.is_dir() and not any(memory.iterdir()), \
        f"{memory} is not the empty directory a new fixture home gets; not touching it"
    token = f"MEMORY-TOKEN-{secrets.token_hex(2).upper()}"
    try:
        (memory / "MEMORY.md").write_text(f"- Fixture marker: {token}\n")
        yield SimpleNamespace(path=memory / "MEMORY.md", token=token)
    finally:
        shutil.rmtree(memory)           # empty before the plant: all it holds is this test's
        try:
            memory.parent.rmdir()       # only when empty, as it is unless Claude Code wrote there
        except OSError:
            pass


def auto_memory(h, on: bool) -> None:
    """Set `autoMemoryEnabled` in the fixture's settings file."""
    settings = json.loads(h.settings.read_text())
    settings["autoMemoryEnabled"] = on
    write_settings(h, settings)


def clear_loaded(h) -> None:
    """Empty the instructions-loaded log, so `loaded_files` covers only what comes next."""
    h.loaded.write_text("")


def loaded_files(h) -> set:
    """The `Path` of each file the instructions-loaded hook recorded since `h` was built or
    `clear_loaded` last ran."""
    return {Path(json.loads(line)["file_path"])
            for line in h.loaded.read_text().splitlines() if line.strip()}
