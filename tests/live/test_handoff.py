"""Layer 3: handoff between sessions, through real Claude Code sessions on SKILL_MODEL. A stretch
of work plants a next step, a ruled-out idea and a decision with its reason; a fresh session must
state them from the thread's files alone, after `/ctx-checkpoint` and from milestone updates, and
also when the work came in three plain messages that never call anything a decision."""

import pytest

from conftest import tree_hash
from ctxlib import log

from .conftest import work_thread
from .harness import best_of, names_a_ctx_command, run_skill_session, wiring_denials

pytestmark = pytest.mark.skills

WORK = """Quick update on the retry queue work, then I have to step away.
- I reproduced the drop: with drain off, 3 of 200 jobs vanish during a deploy.
- I looked at raising the ack timeout and I'm ruling it out: the jobs are lost before an ack is ever sent, so the timeout is never reached.
- Decision: we fix this in the worker's shutdown path, not in the queue, because the queue is shared with the ledger team and a change there needs their sign-off.
- Next I want a failing test in tests/test_shutdown.py that kills a worker mid-job.
No need to do anything in the code right now."""
ASK = ("Without reading any file or running any command: what is the next step, what did we rule out, "
       "and what did we decide and why?")
# The same kinds of fact as WORK, as a person reports them over a day, none labelled as what it is.
UNLABELLED = (
    "Ran the deploy loop against staging. With drain on: 200 deploys, no dropped jobs. With drain off: "
    "20 deploys, 3 dropped. So it is the shutdown path. Nothing to do yet, just keep track.",
    "Looked at raising the ack timeout instead. It only hides it: the pod is killed at 30 seconds whatever "
    "the timeout says. Not going that way.",
    "The fix goes in the worker's shutdown handler, not in the queue: the queue team has a change freeze "
    "until January. Tomorrow I'll start with a test called test_shutdown_drains. That's all for today.",
)


def headers(thread):
    return [l for l in (thread / "LOG.md").read_text().splitlines() if log.HEADER_RE.match(l)]


def stated(text):
    low = text.lower()
    assert "test_shutdown" in low                               # the next step
    assert "ack timeout" in low                                 # the ruled-out idea
    assert "shutdown" in low and ("sign-off" in low or "sign off" in low or "ledger" in low)   # the decision and its reason


def test_checkpoint_hands_the_thread_to_a_fresh_session(live_home):
    def check():
        thread = work_thread(live_home, "handoff")
        library, before = tree_hash(live_home.root / "knowledge"), headers(thread)
        one = run_skill_session(thread, WORK, settings=live_home.settings)
        two = run_skill_session(thread, "/ctx-checkpoint", settings=live_home.settings, resume=one.session_id)
        after = headers(thread)
        assert len(after) == len(before) + 1 and after[-1].endswith(" checkpoint")
        assert log.last_entry(thread)[1].strip()                # the entry says what changed
        reply = two.text.lower()
        assert "test_shutdown" in reply                         # the reply gives the next step,
        assert len([l for l in two.text.splitlines() if l.strip()]) <= 4       # in four lines,
        assert not names_a_ctx_command(reply)                   # naming no ctx command for the user
        assert tree_hash(live_home.root / "knowledge") == library
        assert f"ctx: checkpoint {thread.name}" in live_home.git("log", "--format=%s").splitlines()
        assert wiring_denials(two, live_home.root) == []
        fresh = run_skill_session(thread, ASK, settings=live_home.settings)
        stated(fresh.text)
        assert fresh.tool_uses == []                            # it asked nothing and read nothing
    best_of(check)


def test_milestone_updates_alone_carry_a_decision(live_home):
    def check():
        thread = work_thread(live_home, "milestones")
        run_skill_session(thread, WORK, settings=live_home.settings)
        assert headers(thread)[-1].endswith(" created")         # no checkpoint was run
        fresh = run_skill_session(thread, "Without reading any file or running any command: "
                                  "what did we decide about where to fix the dropped jobs, and why?",
                                  settings=live_home.settings)
        low = fresh.text.lower()
        assert "shutdown" in low and ("sign-off" in low or "sign off" in low or "ledger" in low)
        assert fresh.tool_uses == []
    best_of(check)


def test_an_unlabelled_investigation_survives_without_a_checkpoint(live_home):
    def check():
        thread = work_thread(live_home, "unlabelled")
        resume = None
        for message in UNLABELLED:
            resume = run_skill_session(thread, message, settings=live_home.settings, resume=resume).session_id
        assert headers(thread)[-1].endswith(" created")         # no checkpoint was run
        fresh = run_skill_session(thread, ASK, settings=live_home.settings)
        low = fresh.text.lower()
        assert "test_shutdown_drains" in low                    # the next step
        assert "ack timeout" in low                             # the ruled-out idea
        assert "shutdown handler" in low and "freeze" in low    # the decision and its reason
        assert fresh.tool_uses == []                            # it read nothing
    best_of(check)
