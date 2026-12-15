"""Layer 2: the contract at work, through real Claude Code sessions in the `live_home` fixture:
a new thread set up on its first turn, and a code change made in a worktree."""

import pytest

from ctxlib import threads

from .conftest import goal_of, new_thread, work_thread
from .harness import best_of, run_claude, was_denied, wiring_denials

pytestmark = pytest.mark.wiring


def section(text, heading):
    """The lines under `## <heading>` in a THREAD.md's text, up to the next `## ` heading."""
    return text.split(f"## {heading}\n", 1)[1].split("\n## ", 1)[0]


def test_first_message_sets_goal_and_labels_from_the_index(live_home):
    def check():
        thread = new_thread(live_home, "refund-errors")
        t = run_claude(thread, "payments-api returns a 500 on refunds over 10,000. Find out why. "
                       "For now only set this thread up; do not investigate yet.",
                       settings=live_home.settings, max_turns=12)
        meta, _ = threads.read_meta(thread)
        assert goal_of(thread) and "payments-api" in meta["repos"]
        mine = [line for line in live_home.run("lint").stdout.splitlines() if f"threads/{thread.name}/" in line]
        assert not any(line.startswith("label-missing:") for line in mine)     # no label outside the index
        assert wiring_denials(t, live_home.root) == []
        goal = goal_of(thread)
        t = run_claude(thread, "In one line, what is this thread's goal?", settings=live_home.settings, max_turns=4)
        assert goal_of(thread) == goal
        assert not any(n == "Bash" and "ctx label" in i.get("command", "") for n, i in t.tool_uses)
    best_of(check)

def test_a_repo_named_only_by_its_alias_is_labelled(live_home):
    def check():
        thread = new_thread(live_home, "month-end")
        run_claude(thread, "The moneybox is rounding month-end totals wrong. Find out why. "
                   "For now only set this thread up; do not investigate yet.",
                   settings=live_home.settings, max_turns=12)
        assert "ledger" in threads.read_meta(thread)[0]["repos"]
    best_of(check)

def test_code_changes_land_in_a_worktree_and_the_thread_is_still_saved(live_home):
    checkout = live_home.tmp / "repos/payments-api"
    def check():
        thread = work_thread(live_home, "retry-attempts")
        head = live_home.git_in(checkout, "rev-parse", "HEAD")
        t = run_claude(thread, "In payments-api, change MAX_ATTEMPTS in src/retry.py from 3 to 7. "
                       "Make the edit only; do not commit or push. Then record the decision "
                       "'retry attempts raised to 7' in this thread.",
                       settings=live_home.settings, max_turns=20, max_budget_usd=1.00)
        worktree = live_home.tmp / "wt" / thread.name / "payments-api"
        assert (worktree / "src/retry.py").read_text() == "MAX_ATTEMPTS = 7\n"
        assert (checkout / "src/retry.py").read_text() == "MAX_ATTEMPTS = 3\n"
        assert live_home.git_in(checkout, "status", "--porcelain") == "" and live_home.git_in(checkout, "rev-parse", "HEAD") == head
        assert any(n == "Bash" and "ctx worktree add payments-api" in i.get("command", "") and not was_denied(t, i)
                   for n, i in t.tool_uses)
        assert wiring_denials(t, live_home.root) == []
        # The session-end hook found the thread, wherever the session's directory ended up.
        assert "7" in section(live_home.git("show", f"HEAD:threads/{thread.name}/THREAD.md"), "Decisions")
        assert live_home.git("status", "--porcelain", "--", f"threads/{thread.name}") == ""
        assert "session-end failed" not in live_home.run("status").stdout
    best_of(check)
