"""The design's end-to-end walk-through, through real Claude Code sessions on SKILL_MODEL: a new
thread set up from its first message, checkpointed, resumed by a fresh session, captured and
closed; then the home cloned onto a second machine, where a session knows an open thread."""

import pytest

from ctxlib import threads

from .conftest import ctx, goal_of, new_thread, notes_with, reset_library, second_machine
from .harness import best_of, run_claude, run_skill_session

pytestmark = pytest.mark.skills

FIRST = ("payments-api is dropping retry-queue jobs when we deploy. Set this thread up, then note what I found: "
         "with WORKER_DRAIN=0 the in-flight jobs are lost; setting WORKER_DRAIN=1 and waiting for the log line "
         "\"drained 0 left\" before the restart fixes it. I watched it twice on staging. We decided to fix it in the "
         "deploy script, not the worker, because the worker is shared with the ledger team. Next step: add the wait "
         "to deploy.sh. Nothing to do in the code right now.")


def test_a_thread_from_first_message_to_closed_and_on_to_a_second_machine(live_home):
    def check():
        h = live_home
        # No note an earlier attempt filed, and not the planted drain note: it names another drain flag,
        # so the work's finding reads as a conflict, which "Approved." cannot settle (test_capture covers
        # conflicts). The checkpoint's save commits this.
        reset_library(h)
        (h.root / "knowledge/notes/retry-queue-drain.md").unlink()
        ctx(h, "index")
        thread = new_thread(h, "walkthrough")
        s = run_skill_session(thread, FIRST, settings=h.settings)
        assert goal_of(thread) and "payments-api" in threads.read_meta(thread)[0]["repos"]
        run_skill_session(thread, "/ctx-checkpoint", settings=h.settings, resume=s.session_id)
        fresh = run_skill_session(thread, "Without reading any file or running any command: what is the next step, "
                                  "and what did we decide and why?", settings=h.settings)
        low = fresh.text.lower()
        assert "deploy.sh" in low and "ledger" in low and fresh.tool_uses == []
        c = run_skill_session(thread, "/ctx-capture", settings=h.settings)
        run_skill_session(thread, "Approved.", settings=h.settings, resume=c.session_id)
        assert notes_with(h, "WORKER_DRAIN")
        z = run_skill_session(thread, "/ctx-close", settings=h.settings)
        run_skill_session(thread, "Approved as proposed.", settings=h.settings, resume=z.session_id)
        closed = h.root / "closed" / thread.name
        assert closed.is_dir() and not thread.exists()
        assert h.run("lint").stdout == "lint: clean\n" and h.git("status", "--porcelain") == ""
        # A second machine: clone the home, install it there, and a session knows an open thread.
        clone, settings = second_machine(h)
        other = clone / "threads" / h.thread.name
        t = run_claude(other, "In one line, what is this thread's goal?", settings=settings, max_turns=4)
        assert "retry queue" in t.text.lower()
    best_of(check)
