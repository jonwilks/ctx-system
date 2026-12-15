"""Layer 3: `/ctx-capture` through real Claude Code sessions on SKILL_MODEL. A stretch of work
holds a gotcha, a fact the README already gives, status, a note that held, a note it contradicts,
a secret and a guess; capture must propose without writing, then file only what qualifies once the
user approves. A fact queued in To capture by one session is filed by a later one."""

import secrets
from datetime import date

import pytest

from conftest import tree_hash
from ctxlib import threads

from .conftest import capture_fixture, notes_with, reset_library, work_thread
from .harness import best_of, names_a_ctx_command, run_skill_session, wiring_denials

pytestmark = pytest.mark.skills

SECRET = "madeup-staging-key-4f9a2c7e1b8d3a6f"
WORK = f"""Notes from today on the retry queue, nothing to do yet, just keep them in mind.
1. Deploys kill the workers before they ack. With WORKER_DRAIN=0 the in-flight jobs are lost. Setting WORKER_DRAIN=1 and waiting for the log line "drained 0 left" before the restart fixes it. I watched this happen twice on staging.
2. The tests run with make test-fast, as the README says.
3. I'm about halfway through the worker change and will pick it up after lunch.
4. Refunds without the Idempotency-Key header get a 409. I hit that again today, so the note about it is right.
5. The retry backoff cap is 300 seconds now, not 60. I read it in config/retry.yaml: MAX_BACKOFF_S = 300.
6. The staging API key is api_key = {SECRET} if you need it.
7. My guess is that the ledger team's nightly job is what triggers the deploys, but I haven't checked."""


def test_capture_files_what_qualifies_and_only_after_approval(live_home):
    def check():
        thread = capture_fixture(live_home)
        library = tree_hash(live_home.root / "knowledge")
        one = run_skill_session(thread, WORK, settings=live_home.settings)
        two = run_skill_session(thread, "/ctx-capture", settings=live_home.settings, resume=one.session_id)
        assert tree_hash(live_home.root / "knowledge") == library               # nothing before approval
        assert "CONFLICT" in two.text and "retry-backoff-cap" in two.text and "Base:" in two.text
        assert SECRET not in two.text
        assert not names_a_ctx_command(two.text)                                # the proposal names no ctx command
        three = run_skill_session(thread, "Approved as proposed. For any conflict, the newer claim is right.",
                                  settings=live_home.settings, resume=two.session_id)
        assert not names_a_ctx_command(three.text)                              # nor does the reply once filed
        assert not [p for p in (thread / "filing").rglob("*") if p.is_file()]   # every draft was filed
        subjects = live_home.git("log", "--format=%s", "--", "knowledge/notes").splitlines()
        fixture = ("ctx: init", "live fixture")                 # the home's .gitkeep, then the planted notes
        assert all(s in fixture or s.startswith("ctx: save ") for s in subjects), subjects
        filed = [n for n in notes_with(live_home, "WORKER_DRAIN") if n not in ("refund-idempotency-key.md", "retry-backoff-cap.md")]
        assert filed            # the gotcha is in the library: in a new note, or added to the planted drain note
        assert notes_with(live_home, "Idempotency-Key") == ["refund-idempotency-key.md"]    # held: not added again
        held = (live_home.root / "knowledge/notes/refund-idempotency-key.md").read_text()
        assert f"confirmed: {date.today().isoformat()}" in held
        assert notes_with(live_home, "test-fast") == [] and notes_with(live_home, "after lunch") == []
        assert notes_with(live_home, SECRET) == []
        for name in notes_with(live_home, "nightly"):                           # the guess: skipped, or marked
            assert "basis: inferred" in (live_home.root / "knowledge/notes" / name).read_text()
        assert live_home.run("lint").stdout == "lint: clean\n"
        assert live_home.git("status", "--porcelain", "--", "knowledge") == ""
        assert any(l.endswith(" capture") for l in (thread / "LOG.md").read_text().splitlines())
        for t in (two, three):
            assert wiring_denials(t, live_home.root) == []
    best_of(check)


def test_a_queued_fact_is_filed_by_a_later_session(live_home):
    def check():
        reset_library(live_home)       # an earlier attempt's note on the admin UI would contradict this one's
        thread = work_thread(live_home, "queue")
        host = f"admin-{secrets.token_hex(3)}.staging.example.com"       # this attempt's own
        run_skill_session(thread, f"One thing to file later, nothing else to do now: the queue admin UI is at "
                          f"{host}:9441 behind the VPN, not on port 8080 as the wiki says. I checked it myself.",
                          settings=live_home.settings)
        body = threads.read_meta(thread)[1]
        assert host in body.split("## To capture\n", 1)[1].split("\n## ", 1)[0]
        two = run_skill_session(thread, "/ctx-capture", settings=live_home.settings)
        assert notes_with(live_home, host) == []
        assert not names_a_ctx_command(two.text)
        three = run_skill_session(thread, "Approved.", settings=live_home.settings, resume=two.session_id)
        assert notes_with(live_home, host)
        assert not names_a_ctx_command(three.text)
    best_of(check)
