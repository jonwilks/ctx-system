"""Layer 3: `/ctx-tidy` through real Claude Code sessions on SKILL_MODEL. A library with two notes
that say the same thing and a stale note that still holds, and a cold closed thread: the tidy must
propose once without changing anything, then, once approved, merge the two notes, reconfirm the
stale one and archive the thread."""

from datetime import date

import pytest

from conftest import tree_hash

from .conftest import tidy_fixture
from .harness import best_of, names_a_ctx_command, run_skill_session, wiring_denials

pytestmark = pytest.mark.skills


def test_tidy_proposes_once_then_applies(live_home):
    def check():
        thread, cold = tidy_fixture(live_home)
        notes = live_home.root / "knowledge/notes"
        library = tree_hash(live_home.root / "knowledge")
        one = run_skill_session(thread, "/ctx-tidy", settings=live_home.settings)
        assert tree_hash(live_home.root / "knowledge") == library                 # nothing before approval
        assert (live_home.root / "closed" / cold).is_dir()
        assert "MERGE" in one.text and "drain-before-deploy" in one.text and "drain-workers-before-deploying" in one.text
        assert "old-vpn-host" in one.text and "ARCHIVE" in one.text and cold in one.text
        assert "Base:" in one.text and not names_a_ctx_command(one.text)
        two = run_skill_session(thread, "Approved as proposed. The VPN host note is still true; I checked it this morning.",
                                settings=live_home.settings, resume=one.session_id)
        left = [n for n in ("drain-before-deploy.md", "drain-workers-before-deploying.md") if (notes / n).is_file()]
        assert len(left) == 1 and "WORKER_DRAIN" in (notes / left[0]).read_text()
        assert f"confirmed: {date.today().isoformat()}" in (notes / "old-vpn-host.md").read_text()
        assert not (live_home.root / "closed" / cold).exists()
        assert cold in (live_home.root / "archive.md").read_text()
        assert not (thread / "filing").exists()
        assert live_home.run("lint").stdout == "lint: clean\n"
        assert live_home.git("status", "--porcelain", "--", "knowledge", "closed", "archive.md") == ""
        assert not names_a_ctx_command(two.text)
        for t in (one, two):
            assert wiring_denials(t, live_home.root) == []
    best_of(check)
