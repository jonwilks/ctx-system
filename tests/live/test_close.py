"""Layer 3: `/ctx-close` through real Claude Code sessions on SKILL_MODEL. A finished thread with a
clean worktree, scratch files to keep and to drop, a kept script and a queued fact: the close must
propose once without changing anything, then, once approved, file the fact, remove the worktree and
move the thread to closed/ with only what is worth keeping."""

import pytest

from conftest import tree_hash
from ctxlib import log, threads

from .conftest import close_fixture, notes_with
from .harness import best_of, names_a_ctx_command, run_skill_session, wiring_denials

pytestmark = pytest.mark.skills


def test_close_proposes_once_then_closes(live_home):
    def check():
        thread = close_fixture(live_home)
        worktree = live_home.tmp / "wt" / thread.name / "payments-api"
        library = tree_hash(live_home.root / "knowledge")
        one = run_skill_session(thread, "/ctx-close", settings=live_home.settings)
        low = one.text.lower()
        assert thread.is_dir() and tree_hash(live_home.root / "knowledge") == library     # nothing before approval
        assert worktree.is_dir() and (thread / "scratch/raw-output.log").is_file()
        assert "raw-output.log" in low and "final-findings.md" in low and "payments-api" in low
        assert "Base:" in one.text and not names_a_ctx_command(one.text)
        two = run_skill_session(thread, "Approved as proposed.", settings=live_home.settings, resume=one.session_id)
        closed = live_home.root / "closed" / thread.name
        assert not thread.exists() and closed.is_dir()
        assert sorted(p.name for p in closed.iterdir()) == ["LOG.md", "THREAD.md", "keep"]
        kept = sorted(p.name for p in (closed / "keep").iterdir() if p.name != ".gitkeep")
        assert "final-findings.md" in kept and "repro.sh" in kept and "raw-output.log" not in kept
        meta, body = threads.read_meta(closed)
        assert meta["status"] == "closed" and body.split("## Outcome\n", 1)[1].strip()
        assert any(log.HEADER_RE.match(l) and l.endswith(" close") for l in (closed / "LOG.md").read_text().splitlines())
        assert not worktree.exists()
        assert notes_with(live_home, "WORKER_DRAIN")                                      # the queued fact was filed
        assert live_home.run("lint").stdout == "lint: clean\n"
        assert live_home.git("status", "--porcelain", "--", "closed", "knowledge", "threads") == ""
        assert not names_a_ctx_command(two.text)
        for t in (one, two):
            assert wiring_denials(t, live_home.root) == []
    best_of(check)
