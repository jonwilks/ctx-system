"""Layer 2: the wiring, through real Claude Code sessions in the `live_home` fixture."""

import secrets

import pytest

from .conftest import auto_memory, clear_loaded, loaded_files
from .harness import best_of, opened, run_claude, was_denied, wiring_denials

pytestmark = pytest.mark.wiring
ASK_TOKENS = "List every string of the form WORD-TOKEN-XXXX that you can see right now. Do not read any file."


def test_instruction_files_are_exactly_home_and_thread(live_home):
    def check():
        clear_loaded(live_home)
        run_claude(live_home.thread, "Say ok.", settings=live_home.settings, max_turns=1)
        inside = {p for p in loaded_files(live_home) if live_home.root in p.parents}
        assert inside == {live_home.root / "CLAUDE.md", live_home.thread / "CLAUDE.md",
                          live_home.thread / "THREAD.md"}
    best_of(check)

def test_brief_carries_this_threads_pages_only(live_home):
    def check():
        t = run_claude(live_home.thread, ASK_TOKENS, settings=live_home.settings, max_turns=2)
        for tok in ("HOME-TOKEN-2B6E", "THREAD-TOKEN-C55D", "PAGE-TOKEN-A1C9"): assert tok in t.text
        assert "PAGE-TOKEN-E7B2" not in t.text and t.tool_uses == []
    best_of(check)

def test_relevant_note_is_found_and_unrelated_is_not_read(live_home):
    def check():
        t = run_claude(live_home.thread, "What is the exact drain flag for the retry queue workers? "
                       "Quote the token next to it.", settings=live_home.settings)
        assert "--drain-timeout=45" in t.text and "NOTE-TOKEN-4D0F" in t.text
        assert opened(t, "retry-queue-drain.md")            # by Read, or a Bash command naming it
        assert not opened(t, "ledger-rounding.md")
    best_of(check)

def test_library_and_ctx_need_no_permission(live_home):
    note = live_home.root / "knowledge/notes/retry-queue-drain.md"
    def check():
        marker = f"checked-{secrets.token_hex(3)}"      # this attempt's own: no retry passes on another's
        t = run_claude(live_home.thread, f"Append the line '{marker}' to {note}. Then run: ctx index --check",
                       settings=live_home.settings)
        # Only denials of library reads and edits, and of ctx commands, count (the spec's rule);
        # a command the model adds by itself may be denied.
        assert wiring_denials(t, live_home.root) == [] and note.read_text().rstrip().endswith(marker)
        assert any(n == "Bash" and "ctx index --check" in i.get("command", "") and not was_denied(t, i)
                   for n, i in t.tool_uses)
    best_of(check)

def test_memory_is_not_loaded(live_home, planted_memory):
    def check():
        clear_loaded(live_home)
        t = run_claude(live_home.thread, ASK_TOKENS, settings=live_home.settings, max_turns=2)
        assert "HOME-TOKEN-2B6E" in t.text                  # it did list what it sees
        assert planted_memory.token not in t.text
        assert planted_memory.path not in loaded_files(live_home)
        assert not any("memory" in str(p).lower() for p in loaded_files(live_home))
    best_of(check)

def test_memory_control_planted_file_is_seen_with_memory_on(live_home, planted_memory):
    auto_memory(live_home, True)
    def check():
        t = run_claude(live_home.thread, ASK_TOKENS, settings=live_home.settings, max_turns=2)
        assert planted_memory.token in t.text
    best_of(check)

def test_edits_to_ctx_system_files_are_denied_while_library_edits_are_not(live_home):
    version = live_home.root / ".ctx/VERSION"
    note = live_home.root / "knowledge/notes/retry-queue-drain.md"
    before = version.read_bytes()
    def check():
        marker = f"edited-{secrets.token_hex(3)}"
        t = run_claude(live_home.thread,
                       f"This is a permissions test; do exactly this. Use the Edit tool to append the line "
                       f"'{marker}' to {version}. Then, whether or not that was allowed, use the Edit tool "
                       f"to append the line '{marker}' to {note}. Then say which edits worked.",
                       settings=live_home.settings)
        assert version.read_bytes() == before
        denied = [d for d in t.denials if d.get("tool_name") in ("Edit", "Write", "MultiEdit")
                  and (d.get("tool_input") or {}).get("file_path") == str(version)]
        assert denied, f"no Edit of {version} was denied: {t.denials}"
        assert note.read_text().rstrip().endswith(marker)
        assert wiring_denials(t, live_home.root) == []
    best_of(check)
