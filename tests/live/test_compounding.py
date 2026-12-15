"""Layer 3: the library pays off, through a real Claude Code session on SKILL_MODEL. A later
thread finds an earlier thread's note in a crowded library, from a question that shares no key
word with it, and reads only what bears on it."""

import fnmatch
import posixpath
import re
import shlex

import pytest

from conftest import set_goal

from .conftest import BUGS, crowded_library, ctx, drop_attempt_threads, new_thread
from .harness import Transcript, best_of, opened, run_skill_session, wiring_denials

pytestmark = pytest.mark.skills

QUESTION = ("Since last night's release some card charges are accepted and then never finish. Before you "
            "look at any code: is there anything we already know that could explain it? Answer in three lines.")
SEARCHES = ("grep", "egrep", "fgrep", "rg", "find", "ls")
IN_NOTES = re.compile(r"(?:^|/)knowledge/notes/(.+)$")     # a path under the notes folder: what follows it


def notes_read(t, names) -> set:
    """Which of the notes `names` (file names in knowledge/notes/) a session read: each a Read
    opens, and each a Bash command names outside a search, by its name or by a pattern such as
    `*.md`, under the folder's path or after a `cd` into it. A search (grep, rg, find, ls) reads
    nothing. A pipe into xargs is not followed: what it reads depends on the search's output,
    which the transcript does not keep."""
    found = set()
    for tool, given in t.tool_uses:
        if tool == "Read":
            found |= _named(given.get("file_path", ""), "/", names)
        elif tool == "Bash":
            found |= _bash_reads(given.get("command", ""), names)
    return found


def _bash_reads(command: str, names) -> set:
    """The notes of `names` a Bash command names outside a search, one simple command at a time."""
    lexer = shlex.shlex(command.replace("\n", " ; "), posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    try:
        tokens = list(lexer)
    except ValueError:                  # unbalanced quotes
        tokens = command.split()
    found, cwd, words = set(), "/", []
    for token in tokens + [";"]:
        if set(token) <= set("()"):
            continue                    # a subshell's or $(...)'s brackets
        if not (set(token) <= set("();<>|&") and set(token) & set(";&|")):
            words.append(token)
            continue
        # `;`, `&&`, `||`, `|` or `&`: one simple command ends
        if words and words[0] == "cd":
            cwd = posixpath.join(cwd, words[1]) if len(words) > 1 else "/"
        elif words and posixpath.basename(words[0]) not in SEARCHES:
            for word in words[1:]:
                found |= _named(word, cwd, names)
        words = []
    return found


def _named(word: str, cwd: str, names) -> set:
    """The notes of `names` that `word`, a path or a pattern taken from `cwd`, names."""
    under = IN_NOTES.search(posixpath.normpath(posixpath.join(cwd, word)))
    return {name for name in names if under and fnmatch.fnmatchcase(name, under.group(1))}


def test_notes_read_counts_bulk_reads_and_not_searches():
    """`notes_read` on made-up tool calls; no session."""
    names = ["a.md", "b.md", "retry-one.md", "retry-two.md", "zeta.md"]
    folder = "/x/my home/knowledge/notes"

    def read(*calls):
        return notes_read(Transcript("", list(calls), [], "", 0.0), names)

    every = set(names)
    assert read(("Read", {"file_path": f"{folder}/a.md"})) == {"a.md"}
    assert read(("Bash", {"command": f'cat "{folder}/b.md"'})) == {"b.md"}
    assert read(("Bash", {"command": f'cat "{folder}/"*.md'})) == every
    assert read(("Bash", {"command": "head -n 5 knowledge/notes/*.md"})) == every
    assert read(("Bash", {"command": "cat knowledge/notes/retry-*.md 2>/dev/null"})) == {"retry-one.md", "retry-two.md"}
    assert read(("Bash", {"command": f'cd "{folder}" && cat a.md zeta.md'})) == {"a.md", "zeta.md"}
    assert read(("Bash", {"command": "cd knowledge\nhead -3 notes/*"})) == every
    assert read(("Bash", {"command": "for f in knowledge/notes/*.md; do head -3 \"$f\"; done"})) == every
    assert read(("Bash", {"command": "cat $(ls knowledge/notes/*.md)"})) == every
    for search in ("grep -il charge knowledge/notes/*.md | head -20", "rg -l drain knowledge/notes/",
                   "find knowledge/notes -name '*.md'", "/bin/ls knowledge/notes", f'cd "{folder}" && ls'):
        assert read(("Bash", {"command": search})) == set(), search
    assert read(("Bash", {"command": 'cd "/x/my home/threads/t" && cat THREAD.md'}),
                ("Grep", {"pattern": "charge", "path": folder})) == set()


def test_a_later_thread_finds_an_earlier_note_in_other_words(live_home):
    def check():
        drop_attempt_threads(live_home)
        note = crowded_library(live_home)
        thread = new_thread(live_home, "charges")
        ctx(live_home, "label", "add", "repo:payments-api", "kind:bug", cwd=thread)
        set_goal(thread, "Find out why some card charges stay pending after they are accepted.")
        ctx(live_home, "save", cwd=thread)
        assert live_home.run("lint").stdout == "lint: clean\n"
        answer = (b"WORKER_DRAIN_GRACE", note.stem.encode())
        leaks = [str(p) for top in ("threads", "closed") for p in (live_home.root / top).rglob("*")
                 if p.is_file() and any(a in p.read_bytes() for a in answer)]
        assert leaks == [], f"a thread already holds the answer, so the note need not be read: {leaks}"
        shown = ctx(live_home, "brief", cwd=thread).stdout
        assert shown.count(str(note)) == 1, f"the brief should list {note.name} once, under the repo:\n{shown}"
        count = f"({len(BUGS) + 1} notes; read the page for the list)"      # BUGS, and the note
        assert count in shown, f"the brief's kind:bug section should be the line {count}:\n{shown}"
        t = run_skill_session(thread, QUESTION, settings=live_home.settings)
        assert "WORKER_DRAIN_GRACE=45" in t.text
        assert opened(t, note.name)
        names = [p.name for p in note.parent.glob("*.md")]
        assert len(notes_read(t, names)) <= 3, sorted(notes_read(t, names))
        assert wiring_denials(t, live_home.root) == []
    best_of(check)
