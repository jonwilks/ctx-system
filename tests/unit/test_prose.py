"""The prose ctx ships: the home contract, the templates and the skills."""

import re

from conftest import REPO
from ctxlib import cli, frontmatter

PAYLOAD = REPO / "payload"
START, END = "<!-- ctx:contract:start -->", "<!-- ctx:contract:end -->"
CTX_CALL = re.compile(r"`ctx ([a-z]+)")
SKILLS = ("ctx-checkpoint", "ctx-capture", "ctx-close", "ctx-tidy")


def prose():
    return [REPO / "README.md", PAYLOAD / "CLAUDE.md", PAYLOAD / ".ctx/templates/pre-compact.txt",
            *sorted((PAYLOAD / ".ctx/templates").rglob("*.md")),
            *sorted((PAYLOAD / ".claude/skills").glob("*/SKILL.md"))]


def test_every_ctx_command_named_in_prose_is_built():
    named = {(p.name, word) for p in prose() for word in CTX_CALL.findall(p.read_text())}
    assert named and not {(name, word) for name, word in named if word not in cli.COMMANDS}


def test_the_contract_sits_between_its_markers_and_fits(home):
    text = (PAYLOAD / "CLAUDE.md").read_text()
    assert text.startswith(START + "\n") and text.count(START) == text.count(END) == 1
    assert text.index(END) < text.index("## Standing preferences")
    assert len(text.splitlines()) <= 150
    assert home.run("lint").stdout == "lint: clean\n"


def test_the_contract_names_what_an_agent_must_use():
    contract = (PAYLOAD / "CLAUDE.md").read_text().split(END)[0]
    for needed in ("`ctx brief`", "`ctx worktree add <repo>`", "`ctx label add`", "`ctx label new",
                   "`ctx save`", "`/ctx-checkpoint`", "`/ctx-capture`", "To capture", "Repo state",
                   "the rest.\n  - `filing/`: note drafts on their way into the library. Only the skills use it.\n"):
        assert needed in contract, needed


def test_each_skill_is_user_only_and_named_after_its_directory():
    for name in SKILLS:
        meta, body = frontmatter.parse((PAYLOAD / ".claude/skills" / name / "SKILL.md").read_text())
        assert meta["name"] == name and meta["description"] and meta["disable-model-invocation"] == "true"
        assert body.strip()


def test_a_new_home_has_the_skills_for_claude_and_for_codex(home):
    for name in SKILLS:
        assert (home.root / ".claude/skills" / name / "SKILL.md").is_file()
        assert (home.root / ".agents/skills" / name / "SKILL.md").is_file()
    assert home.git("status", "--porcelain") == ""


def test_the_checkpoint_skill_names_real_sections():
    skill = (PAYLOAD / ".claude/skills/ctx-checkpoint/SKILL.md").read_text()
    template = (PAYLOAD / ".ctx/templates/thread/THREAD.md").read_text()
    for heading in ("Status", "Next step", "In flight", "Ruled out", "Decisions", "Open questions",
                    "Pointers", "Goal", "Repo state", "Outcome", "To capture"):
        assert f"## {heading}\n" in template and heading in skill


def test_the_capture_skill_carries_the_rules_and_the_commands():
    skill = (PAYLOAD / ".claude/skills/ctx-capture/SKILL.md").read_text()
    for needed in ("ADD", "UPDATE", "CONFIRM", "CONFLICT", "PREF", "SKIP", "Base: <commit>",
                   "`ctx note base`", "`ctx note new ", "`ctx note confirm <slug>`", "`ctx note edit <slug>`",
                   "`ctx log capture ", "`ctx save --base <commit>`", "refused:", "filing/", "nothing saved",
                   "observed", "read", "told", "inferred", "Nothing worth capturing"):
        assert needed in skill, needed
    for gone in ("`ctx index`", "`ctx lint`"):          # the save rebuilds the index, and its commit lints
        assert gone not in skill, gone


# The fix wave after plan 2's whole-branch review.

def test_a_refused_note_is_proposed_again_from_a_new_base():
    skill = (PAYLOAD / ".claude/skills/ctx-capture/SKILL.md").read_text()
    step = skill.split("starts `refused:`", 1)[1].split("\n10. ", 1)[0]
    assert "`ctx note base`" in step and "Base:" in step

def test_a_new_note_gets_its_summary_from_the_start():
    skill = (PAYLOAD / ".claude/skills/ctx-capture/SKILL.md").read_text()
    step = skill.split("\n2. `ADD`", 1)[1].split("\n3. ", 1)[0]
    assert '--summary "<one line>"' in step and "fill in `summary:`" not in step
    assert "summary: {summary}\n" in (PAYLOAD / ".ctx/templates/note.md").read_text()

def test_a_failed_checkpoint_save_is_retried_without_a_second_log_entry():
    skill = (PAYLOAD / ".claude/skills/ctx-checkpoint/SKILL.md").read_text()
    after = " ".join(skill.split("3. Run `ctx save --checkpoint`.", 1)[1].split())      # unwrapped
    assert "only `ctx save --checkpoint` again" in after and "never log a second time" in after.lower()

def test_the_contract_says_to_tell_the_user_in_plain_words():
    contract = (PAYLOAD / "CLAUDE.md").read_text().split(END)[0]
    skills = contract.split("## Skills\n", 1)[1]
    apart = skills.index("Apart from `ctx <name>`")
    plain = skills.index("When you tell the user what you did or what comes next, use plain words")
    assert apart < plain and "not `ctx` commands" in skills[plain:]


def test_the_close_skill_carries_its_commands_and_headings():
    skill = (PAYLOAD / ".claude/skills/ctx-close/SKILL.md").read_text()
    for needed in ("`ctx note base`", "`ctx close --check`", "`ctx close --base <commit>`", "`ctx worktree remove <repo>`",
                   "--keep scratch/<file>", "--drop keep/<file>", "Base: <commit>", "Outcome", "Library", "Files",
                   "Worktrees", "KEEP", "DROP", "REMOVE", "LEAVE", "refused:",
                   "When you are not sure, keep the file.", "gets its own line"):
        assert needed in skill, needed

def test_the_contract_covers_closed_threads():
    contract = (PAYLOAD / "CLAUDE.md").read_text().split(END)[0]
    for needed in ("`/ctx-close`", "`/ctx-tidy`", "`ctx reopen <name>`", "`ctx restore <dated-name>`", "## Closed threads"):
        assert needed in contract, needed


def test_the_tidy_skill_carries_its_verdicts_and_commands():
    skill = (PAYLOAD / ".claude/skills/ctx-tidy/SKILL.md").read_text()
    for needed in ("MERGE", "DELETE", "RECONFIRM", "ASK", "TRIM", "ARCHIVE", "LEAVE", "For you", "Base: <commit>",
                   "`ctx note base`", "`ctx report`", "`ctx note edit <b>`", "`ctx note remove <a>`",
                   "`ctx note confirm <slug>`", "`ctx save --base <commit>`", "`ctx archive <thread> <thread> ...`", "refused:"):
        assert needed in skill, needed


def test_every_subcommand_is_built():
    assert set(cli.SUBCOMMANDS) <= set(cli.COMMANDS)
    assert not hasattr(cli, "not_built")

def test_the_readme_covers_setup_restore_and_the_tests():
    readme = (REPO / "README.md").read_text()
    for needed in ("ctx init", "ctx install", "ctx doctor", "ctx upgrade", "/ctx-checkpoint", "/ctx-capture",
                   "/ctx-close", "/ctx-tidy", "branch_format", "pytest tests/unit", "CTX_LIVE=1"):
        assert needed in readme, needed
    assert (PAYLOAD / ".ctx/VERSION").read_text() == "1.1.0\n"


# Plan 4: only a confirmation moves a note's date; tidy takes ten notes at a time.

def test_an_update_is_an_edit_then_a_confirmation():
    skill = " ".join((PAYLOAD / ".claude/skills/ctx-capture/SKILL.md").read_text().split())     # unwrapped
    update = skill.split(" 3. `UPDATE`", 1)[1].split(" 4. ", 1)[0]
    conflict = skill.split(" 5. `CONFLICT`", 1)[1].split(" 6. ", 1)[0]
    for step in (update, conflict):
        assert "`ctx note edit <slug>`" in step and "then run `ctx note confirm <slug>`" in step, step

def test_tidy_says_an_edit_does_not_confirm_and_takes_ten_notes_at_a_time():
    skill = " ".join((PAYLOAD / ".claude/skills/ctx-tidy/SKILL.md").read_text().split())       # unwrapped
    part1, part2 = skill.split("## Part 2: apply", 1)
    assert "An edit does not confirm a note: a `MERGE` or a `TRIM` leaves its date as it was, " \
           "and a `RECONFIRM` or an answered `ASK` moves it to today." in part2
    changed = part2.split("An `ASK` answered otherwise", 1)[1].split(" 4. ", 1)[0]
    assert "`ctx note edit <slug>`" in changed and "then run `ctx note confirm <slug>`" in changed, changed
    step = part1.split(" 3. Read at most ten of the notes the report names", 1)[1].split(" 4. ", 1)[0]
    for needed in ("more than ten notes", "a pair of duplicates counting as two",
                   'Oversized files, threads to archive and the "For you" list are not limited.'):
        assert needed in step, needed
    reply = part1.split(" 5. Reply", 1)[1]
    assert reply.index("a line saying how many") < reply.index("`Base: <commit>`, last")

def test_a_note_tidy_leaves_does_not_use_up_a_place_in_the_ten():
    # Else the notes it leaves come first in the report again, and every later run stops at them.
    skill = " ".join((PAYLOAD / ".claude/skills/ctx-tidy/SKILL.md").read_text().split())       # unwrapped
    step = skill.split(" 3. ", 1)[1].split(" 4. ", 1)[0]
    assert "A note or pair you give `LEAVE` does not use up a place in the ten; " \
           "take the next one from the report in its place." in step, step
