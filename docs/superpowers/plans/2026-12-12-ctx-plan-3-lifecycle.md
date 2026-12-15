# ctx Plan 3 of 3: Drafts, Close, Archive, Tidy, Upgrade and the README Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Finish ctx: notes reach the library only through a thread's drafts, a thread can be closed, reopened, archived and restored, the library can be tidied, a home can be upgraded, and a README and an end-to-end walk-through prove the whole on a fresh home.

**Architecture:** Seven tasks add mechanics to `ctxlib` (note drafts, a branch format, `close`, `reopen`, `archive`, `restore`, `report`, `upgrade`), each unit-tested without a model. Two tasks add prose (`/ctx-close`, `/ctx-tidy`, and the contract lines for them), judged by real Claude Code sessions. The last task writes the README and the end-to-end tests. Every `ctx` command an agent needs is run by the agent; the user types `ctx <name>` and the skills.

**Tech Stack:** bash 3.2, Python 3.9+ standard library, git, Claude Code CLI; pytest for tests (development only).

**Spec:** `docs/superpowers/specs/2026-12-11-ctx-system-design.md` (approved revision 4, with "Changes made while building plan 1" and "plan 2"). Read it before any task. Wiring facts F1 to F9: `docs/superpowers/specs/2026-12-11-step0-wiring-results.md`. Carried notes: `docs/superpowers/plans/2026-12-11-ctx-plan-1-carryover.md` and `docs/superpowers/plans/2026-12-12-ctx-plan-2-carryover.md`.

**Scope.** The spec's build order steps 6 and 7, plus two changes that came out of plan 2: note drafts (Task 1) and the branch format (Task 2). After this plan no subcommand is "not built yet".

**Branch:** work on `build/plan-3-lifecycle`, created from `main`.

**Status:** built on 2026-12-12 and 2026-12-13. The shipped files are the truth; where the build differs from this text, and why, is in `docs/superpowers/plans/2026-12-12-ctx-plan-3-carryover.md`.

## Decisions the user made since the design was approved

- **The user types one `ctx` command day to day: `ctx <name>`,** and the skills. Every other subcommand is run by the agent, a skill or a hook, and the agent never asks the user to run one. `ctx init`, `ctx install` and `ctx upgrade` are setup. (2026-12-12)
- **The branch naming convention is set per installation,** in the home's config, and stays generic while the system is developed. (2026-12-12)

## Decisions this plan makes

The spec is silent or loose on these. Each is the plan's call and is flagged to the user.

1. **Notes are drafted in the thread and filed by a save.** `ctx note new`, `edit`, `confirm` and `remove` write only into the thread's `filing/` directory. `ctx save --base <commit>` (and `ctx close --base <commit>`) moves the drafts into `knowledge/notes/` under the home's lock and commits. No half-written note is ever in the shared library, which removes the limit plan 2 recorded.
2. **A draft is refused when its library note changed since the base**, whoever changed it. The refused draft is kept at `scratch/<slug>.proposed.md`, as in plan 2.
3. **`branch_format` in the config names new worktree branches.** The default is `{name}`. `--branch` and a branch recorded in Repo state still win.
4. **`ctx close` keeps `THREAD.md`, `LOG.md` and `keep/`** and drops `scratch/`, `filing/` and the thread's `CLAUDE.md`. `--keep` moves a scratch file into `keep/` first and `--drop` deletes a kept file, because an agent cannot move or delete files in the home without a permission prompt. It writes the `close` log entry itself, from the Outcome section. It never removes a worktree; the agent does that first, for the ones the user approved.
5. **`ctx close --check` is a read-only list of what a close would meet:** worktrees (with their git-ignored files), the files under `keep/` and `scratch/`, citations, drafts. `/ctx-close` builds its proposal from it.
6. **A refused note stops a close.** What could be filed is saved, the thread stays open, and the agent proposes the refused note again.
7. **`ctx <name>` on a closed thread asks, in a terminal, whether to reopen it.** Without a terminal it says how to reopen and stops, so nothing ever waits on a prompt nobody sees.
8. **`ctx archive` takes several threads, makes one commit, and refuses a thread that still has a worktree.**
9. **A receipt is one line of seven fields** separated by ` | `, with no header line in `archive.md`.
10. **`ctx report` uses stated rules:** two notes are likely duplicates when they share a label and at least half of their title and summary words; an open thread is idle after `idle_days` (30) with no change.
11. **`/ctx-tidy` runs in any open thread** and writes no log entry: the log's events are fixed, and tidying is not about that thread.
12. **`ctx upgrade <home>` is run from the ctx-system payload,** replaces the system files, commits them in the home, and refuses when the home has uncommitted changes to them.

## Global Constraints

- **Keep it simple** (the user, 2026-12-12: "keep the system simple and accomplish what we want"). Build the smallest thing that meets the task: no option, flag, setting, message or abstraction the task does not name. Where there is a choice, take the one with less code and less to explain.
- Python 3.9 or later, standard library only. No `match`, no `X | Y` annotations, no third-party imports in `payload/`.
- bash 3.2: no associative arrays, no `mapfile`, no `${var,,}`, no `flock` binary.
- Nothing is configured through environment variables. `CTX_TEST_NOW` is a test seam only.
- `ctx` writes every date field. Inside files dates are `YYYY-MM-DD`; a thread directory is `YY-MM-DD-<name>`.
- Frontmatter is flat: `key: value` or `key: [a, b]`.
- Every `ctx` error is one line on stderr starting `ctx: ` with exit status 1; no tracebacks reach the user. A notice that is not an error is also one `ctx: ` line on stderr, with exit status 0.
- Every `ctx` command an agent runs prints at least one line on stdout when it succeeds.
- `ctx` never commits or pushes code, and never changes a main checkout's working tree or current branch. It pushes the home only to a remote the user configured, after releasing the lock.
- Any git command that can reach a network never prompts and has a time limit.
- A command that changes the home does it under `gitio.locked`, commits only the paths it owns, and leaves nothing changed and nothing staged when its commit is refused.
- The library's notes are written only by `ctx`, under the lock, as part of a commit. Agents edit drafts.
- Without a permission prompt an agent in the home can read, edit and write files and run `ctx`, and nothing else. Any step that moves or deletes a file is therefore a `ctx` command, never `mv` or `rm`.
- Prose (the contract, skills, README) never tells the agent to ask the user to run a `ctx` command, and names only built commands.
- `ctx brief` reads only, never raises for a damaged thread, and never exceeds 9,500 characters.
- Caps from the spec: note 60 lines, `THREAD.md` 100 lines, home `CLAUDE.md` 150 lines.
- Fixture data is made up: `payments-api`, `ledger`, `billing`, `PAY-1432`, `example.com`. No real work data, names or URLs anywhere in this repo.
- Live tests: the fixture home is never under `/tmp`; sessions use the normal login with `--settings <file> --setting-sources project,local`; every live check goes through `best_of` (three runs, two must pass); skill tests use `run_skill_session`.
- Every task ends with `pytest tests/unit -q` fully green. Tasks 1, 7, 8 and 10 also end with the live tests they name green under `CTX_LIVE=1`.

## Review Focus

Conditions the spec implies and that are most likely to bite. Each is pinned by a test in the task named.

1. **A capture interrupted after its drafts were written** (the session ends, or is cleared). The drafts must survive with the thread, and the next session must be told they are there. Task 1.
2. **A draft the checks refuse at filing** (61 lines, broken frontmatter). Nothing in the library changes, the drafts are back in `filing/`, and the agent can fix and retry. Task 1.
3. **`ctx close` failing part-way, or run twice.** The thread is whole in `threads/` after a failure, and a second run ends in the same state with one `close` entry. Task 3.
4. **A closed thread's name typed where there is no terminal** (an agent, a script). No prompt may wait for input. Task 4.
5. **A receipt whose restore commit is not in this clone** (a shallow clone, rewritten history). `ctx restore` refuses and changes nothing. Task 5.

---

### Task 1: Note drafts: capture files through the thread

**Files:**
- Modify: `payload/.ctx/lib/ctxlib/notes.py`, `save.py`, `cli.py`, `brief.py`
- Modify: `payload/CLAUDE.md` (one Layout bullet), `payload/.claude/skills/ctx-capture/SKILL.md` (part 2 and the last section)
- Modify: `tests/unit/test_notes.py`, `test_save.py`, `test_brief.py`, `test_hooks.py`, `test_prose.py`, `tests/live/test_capture.py`, `tests/live/conftest.py`

**Interfaces:**
- Consumes: `notes.new`, `notes.find`, `notes.slug`, `save.save`, `save.SaveResult`, `save.base_commit`, `save._put`, `gitio.locked`, `gitio.git`, `frontmatter.parse`, `frontmatter.dump`, `clock.today`, `cli.thread_here`, the `two` fixture in `tests/unit/test_save.py`, the `lib` fixture in `tests/unit/test_notes.py`.
- Produces:
  - `notes.FILING = "filing"`. A thread's drafts live in `<thread>/filing/`, made when first needed and removed when empty.
  - `notes.Draft(NamedTuple)`: `slug: str`, `path: Path`, `remove: bool`.
  - `notes.drafts(thread_dir: Path) -> list`: one `Draft` per `filing/<slug>.md` (`remove` false) and per `filing/<slug>.remove` (`remove` true), sorted by slug then kind. Any other file there is ignored. `[]` when the directory is absent.
  - `notes.new(home, thread_dir, title, summary, label_texts, basis) -> Path`: the same checks and the same text as today, written to `filing/<slug>.md`. A library note of that name in any letter case is still refused with today's message. A draft of that name is refused.
  - `notes.edit(home, thread_dir, names: list) -> list`: for each note (`notes.find`), copies the library file to `filing/<slug>.md`, unless a draft is already there, which is left as it is; removes a `.remove` marker for it. The draft paths, in the order given. Every name is resolved before anything is written.
  - `notes.confirm(home, thread_dir, names: list) -> list`: the same as `edit`; the slugs. It no longer writes to the library: filing sets the date.
  - `notes.remove(home, thread_dir, names: list) -> list`: writes an empty `filing/<slug>.remove` for each and deletes a draft `.md` of that slug; the slugs.
  - `notes.discard(thread_dir, names: list) -> list`: deletes the draft or marker of each slug from `filing/`; the slugs. An agent cannot delete a file in the home without a permission prompt, so `ctx` does it.
  - `notes.file(home, thread_dir, base: str, undo: list) -> tuple`: `(filed, refused)`. Called under the lock. For each draft in `drafts` order:
    - It is refused when `git diff --quiet <base> HEAD -- knowledge/notes/<slug>.md` reports a difference (the note was added, changed or removed since the base), or when the library holds that name in another letter case. A refused `.md` is moved to `scratch/<slug>.proposed.md`, replacing one there; a refused marker is deleted. `refused` gets `(note path, kept path or None)`, both relative to the home.
    - Otherwise a `.md` draft is parsed, `confirmed` is set to today, and it is written to `knowledge/notes/<slug>.md`; a marker deletes that note. `filed` gets the slug. A draft that does not parse is `CtxError("filing/<slug>.md: <reason>")`.
    - The draft leaves `filing/`; `filing/` is removed when nothing is left in it.
    - Before any file is changed, created or deleted, `(path, bytes or None)` is appended to `undo`, so the caller can put everything back.
  - `save.save(..., base=...)`: with a base, `notes.file` takes the place of `_refuse`; `conflicts`, `_refuse` and `_blobs_at_head` are removed. A save that fails after filing puts back every file in `undo`, so the drafts are in `filing/` again. `SaveResult` gains `filed: tuple = ()`.
  - A save with no base and drafts present leaves them and adds the notice `not filed: <slug>, <slug> (drafts in filing/)`.
  - CLI, each needing a thread:
    - `ctx note new ...`: as today; prints the draft's absolute path.
    - `ctx note edit <note> [<note> ...]`: prints each draft's absolute path, one per line.
    - `ctx note confirm <note> [<note> ...]`: prints `will confirm <slug>, <slug>`.
    - `ctx note remove <note> [<note> ...]`: prints `will remove <slug>, <slug>`.
    - `ctx note discard <slug> [<slug> ...]`: prints `discarded <slug>, <slug>`.
    - `ctx note base`: unchanged, and still needs no thread.
    - `ctx save --base <commit>` prints, after its first line and any `code not pushed` lines: `filed: <slug>, <slug>` when anything was filed, then one line per refusal: `refused: knowledge/notes/<slug>.md changed since <base, 7 chars>; your draft is in threads/<dated>/scratch/<slug>.proposed.md`. For a refused removal the line stops before the semicolon.
  - Error messages, exact: `a draft of <slug> is already in filing/`; `no draft of <slug> in filing/`; the plan-2 messages of `note new` and `no note <name>` unchanged.
  - `cli.USAGE`: the note line becomes `("note new|edit|confirm|remove|discard|base", "draft notes in this thread; a save with --base files them")`.
  - `ctx brief`, in the Resume section after `Changed since`, only when there are drafts: `Drafts not filed: <slug>, <slug> (in filing/). Tell the user before filing or discarding them.`
  - The contract's Layout list gains, after the `keep/` bullet: ``  - `filing/`: note drafts on their way into the library. Only the skills use it.``

**The capture skill.** Part 2 and the last bullet of "Writing a note" become (ship this text; part 1 is unchanged):

```markdown
## Part 2: file

Do this only after the user replies. They may approve everything, strike
items or change them. Apply exactly what was approved. Notes are drafted in
this thread's `filing/` directory; never create or edit a file under
`knowledge/notes/`.

1. An approved new label: `ctx label new <type>:<name> "<one-line description>"`.
2. `ADD`: run `ctx note new "<title>" --summary "<one line>" --labels <type>:<name> ... --basis <basis>`.
   It prints the path of a draft. Write the body there, below the frontmatter.
3. `UPDATE`: run `ctx note edit <slug>` and edit the draft it prints.
4. `CONFIRM`: run `ctx note confirm <slug>`.
5. `CONFLICT`: do what the user decided. If the note changes, run
   `ctx note edit <slug>` and edit the draft.
6. `PREF`: add the line under "Standing preferences" in the home's `CLAUDE.md`.
7. Remove from To capture every line that was filed or skipped.
8. If any note was added, updated or confirmed, run `ctx log capture "<text>"`
   with one line per note: `added <slug>`, `updated <slug>` or
   `confirmed <slug>`.
9. Run `ctx save --base <commit>` with the commit from part 1. It moves the
   drafts into the library and saves.
   - If it fails with `nothing saved`, the drafts are still in `filing/`. Fix
     what it names in them and run it again. Do not log again.
   - Each line that starts `refused:` names a note that changed after your
     proposal was made. For each, run `ctx note base` again, read the note as
     it is now, and propose that one item again as in part 1, ending with the
     new `Base:` line. Then stop for the user's answer, and file what they
     approve with the new base.
10. Reply with what was filed, one line per note. Name no `ctx` command in
    the reply, and never ask the user to run one.
```

```markdown
- Never type `source` or a date field. `ctx` writes them.
```

- [ ] **Step 1: Write the failing tests.** In `tests/unit/test_notes.py`, every test that expects a new note under `knowledge/notes/` now expects it at `<thread>/filing/<slug>.md`, with the library untouched. Add:

```python
def draft(lib, slug):
    return lib.thread / "filing" / f"{slug}.md"

def test_new_drafts_in_the_thread_and_leaves_the_library_alone(lib):
    r = new(lib)
    path = draft(lib, "retry-queue-drops-jobs-during-deploy")
    assert r.returncode == 0 and r.stdout == f"{path}\n" and path.is_file()
    assert [p.name for p in (lib.root / "knowledge/notes").iterdir()] == [".gitkeep"]
    assert new(lib).stderr.strip() == "ctx: a draft of retry-queue-drops-jobs-during-deploy is already in filing/"

def test_edit_copies_the_note_once_and_confirm_is_an_unedited_draft(healthy):
    thread = healthy.root / "threads/26-12-11-retry-queue"
    note = healthy.root / "knowledge/notes/retry-queue-drops-jobs.md"
    r = healthy.run("note", "edit", "retry-queue-drops-jobs", cwd=thread)
    d = thread / "filing/retry-queue-drops-jobs.md"
    assert r.stdout == f"{d}\n" and d.read_text() == note.read_text()
    d.write_text(d.read_text() + "More.\n")
    assert healthy.run("note", "confirm", "retry-queue-drops-jobs", cwd=thread).stdout == "will confirm retry-queue-drops-jobs\n"
    assert d.read_text().endswith("More.\n") and "More." not in note.read_text()

def test_remove_leaves_a_marker_and_replaces_a_draft(healthy):
    thread = healthy.root / "threads/26-12-11-retry-queue"
    healthy.run("note", "edit", "retry-queue-drops-jobs", cwd=thread)
    r = healthy.run("note", "remove", "retry-queue-drops-jobs", cwd=thread)
    assert r.stdout == "will remove retry-queue-drops-jobs\n"
    assert sorted(p.name for p in (thread / "filing").iterdir()) == ["retry-queue-drops-jobs.remove"]
    assert (healthy.root / "knowledge/notes/retry-queue-drops-jobs.md").is_file()

@pytest.mark.parametrize("action", ["edit", "confirm", "remove"])
def test_draft_commands_need_a_thread_and_a_real_note(healthy, action):
    thread = healthy.root / "threads/26-12-11-retry-queue"
    assert healthy.run("note", action, "retry-queue-drops-jobs", cwd=healthy.root).stderr.strip() == "ctx: not inside a thread"
    assert healthy.run("note", action, "no-such", cwd=thread).stderr.strip() == "ctx: no note no-such"
    assert not (thread / "filing").exists()
```

  In `tests/unit/test_save.py`, replace the plan-2 `--base` tests (they edit library notes in place) with these on the `two` fixture, keeping the bad-base tests:

```python
def new_draft(h, thread, title="Second", summary="Second note.", body="Body.\n"):
    r = h.run("note", "new", title, "--summary", summary, "--labels", "repo:payments-api",
              "--basis", "observed", cwd=thread)
    assert r.returncode == 0, r.stderr
    path = Path(r.stdout.strip())
    path.write_text(path.read_text() + body)
    return path

def edit_draft(h, thread, line):
    path = Path(h.run("note", "edit", "retry-queue-drops-jobs", cwd=thread).stdout.strip())
    path.write_text(path.read_text() + line + "\n")
    return path

def test_a_save_with_a_base_files_the_drafts(two):
    d = new_draft(two, two.a)
    r = two.run("save", "--base", two.base, cwd=two.a)
    assert r.returncode == 0 and r.stdout.splitlines()[1] == "filed: second"
    note = two.root / "knowledge/notes/second.md"
    assert note.read_text().endswith("Body.\n") and not d.exists() and not (two.a / "filing").exists()
    assert "knowledge/notes/second.md" in (two.root / "knowledge/repos/payments-api.md").read_text()
    assert two.git("status", "--porcelain") == ""

def test_a_plain_save_leaves_the_drafts_and_says_so(two):
    d = new_draft(two, two.a)
    r = two.run("save", cwd=two.a)
    assert r.returncode == 0 and "ctx: not filed: second (drafts in filing/)" in r.stderr.splitlines()
    assert d.exists() and not (two.root / "knowledge/notes/second.md").exists()

def test_another_threads_save_never_puts_a_draft_in_the_library(two):
    new_draft(two, two.a)
    assert two.run("save", "--checkpoint", cwd=two.b).returncode == 0
    assert "second.md" not in two.git("ls-files", "knowledge")
    r = two.run("save", "--base", two.base, cwd=two.a)
    assert "refused:" not in r.stdout and (two.root / "knowledge/notes/second.md").is_file()

def test_an_edit_of_a_note_changed_since_the_base_is_refused(two):
    edit_draft(two, two.a, "From A.")
    edit_draft(two, two.b, "From B.")
    assert two.run("save", "--base", two.base, cwd=two.b).returncode == 0
    theirs = two.note_path.read_text()
    r = two.run("save", "--base", two.base, cwd=two.a)
    kept = two.a / "scratch/retry-queue-drops-jobs.proposed.md"
    assert r.returncode == 0 and r.stdout.splitlines()[1] == (
        f"refused: knowledge/notes/retry-queue-drops-jobs.md changed since {two.base[:7]}; "
        f"your draft is in threads/{two.a.name}/scratch/retry-queue-drops-jobs.proposed.md")
    assert two.note_path.read_text() == theirs and "From A." in kept.read_text()
    assert two.git("status", "--porcelain") == ""
    edit_draft(two, two.a, "From A, again.")                     # proposed again, on a new base
    r = two.run("save", "--base", two.run("note", "base").stdout.strip(), cwd=two.a)
    assert "refused:" not in r.stdout and "From B." in two.note_path.read_text() and "From A, again." in two.note_path.read_text()

def test_filing_sets_confirmed_and_a_removal_deletes(two):
    two.run("note", "confirm", "retry-queue-drops-jobs", cwd=two.a, now="2027-02-01T09:00:00")
    two.run("save", "--base", two.base, cwd=two.a, now="2027-02-01T09:00:00")
    assert "confirmed: 2027-02-01" in two.note_path.read_text()
    base = two.run("note", "base").stdout.strip()
    two.run("note", "remove", "retry-queue-drops-jobs", cwd=two.a)
    r = two.run("save", "--base", base, cwd=two.a)
    assert r.stdout.splitlines()[1] == "filed: retry-queue-drops-jobs" and not two.note_path.exists()
    assert two.run("lint").stdout == "lint: clean\n"

def test_a_draft_the_checks_refuse_changes_nothing(two):
    d = new_draft(two, two.a, body="line\n" * 61)
    head = two.git("rev-parse", "HEAD")
    r = two.run("save", "--base", two.base, cwd=two.a)
    assert r.returncode == 1 and r.stderr.startswith("ctx: nothing saved: ")
    assert d.exists() and not (two.root / "knowledge/notes/second.md").exists()
    assert two.git("rev-parse", "HEAD") == head and two.git("diff", "--cached", "--name-only") == ""

def test_a_draft_that_does_not_parse_is_named(two):
    d = new_draft(two, two.a)
    d.write_text("no frontmatter here\n")
    r = two.run("save", "--base", two.base, cwd=two.a)
    assert r.returncode == 1 and r.stderr.startswith("ctx: filing/second.md: ") and d.exists()
```

  Also in that style: `ctx note discard` removes a draft and a marker, refuses a slug with neither (`ctx: no draft of <slug> in filing/`, nothing removed), and removes `filing/` when it empties it; two threads drafting a new note of the same name, where the second to save is refused; a refused removal, whose line stops before the semicolon; a name that exists in the library in another letter case, refused at filing.

  In `tests/unit/test_hooks.py`: a session-end hook run while a draft is in `filing/` commits the draft with the thread and leaves `knowledge/` unchanged. In `tests/unit/test_brief.py`: the `Drafts not filed:` line appears, exactly as given, for a thread with one draft and one marker, and is absent without them.

  In `tests/unit/test_prose.py`: the capture skill must contain `` `ctx note edit <slug>` ``, `filing/` and `nothing saved`, and must not contain `` `ctx index` `` or `` `ctx lint` ``.

- [ ] **Step 2: Run** `pytest tests/unit/test_notes.py tests/unit/test_save.py -q`. Expected: the new tests fail (`usage: ctx note new|confirm|base`, and notes found in the library).
- [ ] **Step 3: Implement** the draft functions, `notes.file`, the change in `save.save` and `cmd_save`, the `note` subcommands, the brief line, the contract bullet and the skill text.
- [ ] **Step 4: Run** `pytest tests/unit -q`. Expected: all passed.
- [ ] **Step 5: Update the live capture tests.** `capture_fixture` and `plant_notes` keep writing their planted notes straight into the library (they are fixtures, not captures). In `tests/live/test_capture.py` add to the first test, after the approval: no file is left under the thread's `filing/`, and `git log --format=%s -- knowledge/notes` shows only commits whose subject is `live fixture` or starts `ctx: save `. Run `CTX_LIVE=1 pytest tests/live -m skills -q`. Expected: all passed. On a failure read the printed session and change the skill, not the assertion; list each change in the report.
- [ ] **Step 6: Commit** `git add payload tests && git commit -m "feat: notes are drafted in the thread and filed by a save"`

---

### Task 2: The branch format, and two loose ends of `ctx worktree add`

**Files:**
- Modify: `payload/.ctx/lib/ctxlib/home.py`, `worktree.py`, `cli.py`, `payload/config.json`
- Modify: `tests/unit/test_worktree.py`, `test_home.py` (or the file that tests `config_problems`)

**Interfaces:**
- Consumes: `home.DEFAULTS`, `home.config_problems`, `worktree.add`, `threads.typed_name`, `threads.read_meta`, `repostate.read`.
- Produces:
  - Config key `branch_format`, default `"{name}"`, in `home.DEFAULTS` and `payload/config.json`. Placeholders: `{name}` (the thread's typed name), `{thread}` (its dated name), `{ticket}`, `{repo}`.
  - `config_problems` reports: `branch_format must be a string`; `branch_format has an unknown placeholder {<x>}`; `branch_format must use {name} or {thread}` (without one, every thread would share a branch).
  - `worktree.branch_for(home, thread_dir: Path, repo: str) -> str`: the format filled in. Errors: `branch_format uses {ticket}, but this thread has no ticket; pass --branch`; `branch_format gives '<branch>', which git does not accept; pass --branch` (judged by `git check-ref-format --branch`).
  - `worktree.add` picks the branch in this order: `--branch`; the branch Repo state records for the repo; `branch_for`.
  - Loose end 1: the notices of `ctx worktree add` are printed as they happen, so a `cloned ...` notice is seen even when a later step fails.
  - Loose end 2: a checkout with several remotes and none named `origin` is refused with `<checkout> has several remotes and none is named origin`, not "has no remote".

- [ ] **Step 1: Write the failing tests** in `tests/unit/test_worktree.py`:

```python
def set_config(wt, **values):
    path = wt.root / "config.json"
    path.write_text(json.dumps(dict(json.loads(path.read_text()), **values)))

def test_the_branch_format_names_a_new_branch(wt):
    set_config(wt, branch_format="work/{name}")
    assert add(wt).stdout.splitlines()[1] == "branch work/retry-queue: new, from origin/main"

def test_the_default_format_is_the_typed_name(wt):
    assert add(wt).stdout.splitlines()[1] == "branch retry-queue: new, from origin/main"

def test_a_branch_argument_and_repo_state_beat_the_format(wt):
    set_config(wt, branch_format="work/{name}")
    assert add(wt, "--branch", "fix-1").stdout.splitlines()[1] == "branch fix-1: new, from origin/main"
    wt.run("save", "--checkpoint", cwd=wt.thread)
    wt.run("worktree", "remove", "payments-api", cwd=wt.thread)
    assert add(wt).stdout.splitlines()[1] == "branch fix-1: checked out (it already existed)"

@pytest.mark.parametrize("fmt,message", [
    ("{ticket}/{name}", "branch_format uses {ticket}, but this thread has no ticket; pass --branch"),
    ("{name}..x", "branch_format gives 'retry-queue..x', which git does not accept; pass --branch")])
def test_a_format_that_cannot_be_used_here(wt, fmt, message):
    set_config(wt, branch_format=fmt)
    r = add(wt)
    assert r.returncode == 1 and r.stderr.strip() == "ctx: " + message and not wt.wt.exists()

def test_a_format_with_the_ticket_and_the_repo(home):
    home.origin_repo("payments-api")
    home.run("label", "new", "repo:payments-api", "Card payments service.")
    set_config(home, branch_format="{ticket}/{repo}/{thread}")
    thread = home.open("PAY-1432-retry-queue")
    r = home.run("worktree", "add", "payments-api", cwd=thread)
    assert r.stdout.splitlines()[1] == f"branch PAY-1432/payments-api/{thread.name}: new, from origin/main"
```

  Where `config_problems` is tested, add one case per message above (`5`, `"{nmae}"`, `"fixed"`), and that `ctx lint` reports each under `config`.

  Also: with a checkout removed and a recorded remote that clones but whose worktree step then fails (make `<worktrees_root>/<thread>/payments-api` a plain file first), stderr still holds the `ctx: cloned ` line before the error; a checkout with remotes `a` and `b` gives the several-remotes message.

- [ ] **Step 2: Run** `pytest tests/unit/test_worktree.py -q`. Expected: the new tests fail.
- [ ] **Step 3: Implement** the key, `branch_for`, the order in `add`, and the two loose ends.
- [ ] **Step 4: Run** `pytest tests/unit -q`. Expected: all passed.
- [ ] **Step 5: Commit** `git add payload tests && git commit -m "feat: branch_format names new worktree branches"`

---

### Task 3: `ctx close`

**Files:**
- Create: `payload/.ctx/lib/ctxlib/lifecycle.py`, `tests/unit/test_close.py`
- Modify: `payload/.ctx/lib/ctxlib/cli.py`, `save.py` (share what `close` reuses), `worktree.py` (ignored files)
- Modify: `tests/unit/test_hooks.py`, `test_status.py`

**Interfaces:**
- Consumes: `notes.drafts`, `notes.file`, `notes.thread_citations`, `save.base_commit`, `save._record_repo_state`, `save._commit`, `save._put`, `gitio.locked`, `gitio.push`, `index.write_all`, `log.append`, `log.last_entry`, `threads.read_meta`, `threads.write_meta`, `worktree.states`, `clock.today`, `cli.thread_here`, the `wt` fixture and `add` in `tests/unit/conftest.py`.
- Produces:
  - `worktree.ignored(path: Path) -> list`: the git-ignored files and directories in a worktree (`git status --porcelain --ignored`, the `!!` lines), as git prints them.
  - `lifecycle.CLOSE_SUBJECT = "ctx: close {dated}"`.
  - `lifecycle.check(home, thread_dir: Path) -> list`: the lines of `ctx close --check`. Reads only.
  - `lifecycle.Closed(NamedTuple)`: `dated: str`, `commit: str`, `pushed_to: Optional[str]`, `not_pushed: Optional[str]`, `filed: tuple`, `refused: tuple`, `left: tuple` (the `worktree.State` of each worktree still there).
  - `lifecycle.close(home, thread_dir: Path, base: Optional[str] = None, push: bool = True, keep: tuple = (), drop: tuple = ()) -> Closed`. `keep` names files under `scratch/` to move into `keep/` (to `keep/<the path below scratch/>`); `drop` names files under `keep/` to delete. Under the lock, in order:
    1. Refuse, changing nothing: an empty Outcome section; drafts present and no base; a `keep` or `drop` path that is not such a file, or a `keep` whose target exists; a note anywhere in the library that cites `thread:<dated>/keep/<file>` when that file will not be in `keep/` once `keep` and `drop` are applied; a bad base (the message `ctx save` gives).
    2. With a base, `notes.file`. If anything is refused: commit what was filed as an ordinary save (`ctx: save <dated>`), and return with `commit` that save and `refused` set; the thread stays open.
    3. Write Repo state as a checkpoint does.
    4. Unless the last log entry is already `close`, append one whose text is the first two non-empty lines of Outcome.
    5. Set `status: closed` and `closed: <today>`.
    6. Apply `keep` and `drop`; delete `scratch/`, `filing/` and the thread's `CLAUDE.md`; move the directory to `closed/<dated>`.
    7. Rebuild the index and commit `threads/<dated>` (its removal), `closed/<dated>`, `knowledge`, the home `CLAUDE.md` and `archive.md` under `CLOSE_SUBJECT`.
    If any step fails, every file and the directory are put back as they were, nothing is staged, and the error says why. After the lock is released, push as a save does.
  - CLI:
    - `ctx close --check` prints, in this order, one fact per line:
      - `thread <dated>`
      - `outcome: written` or `outcome: empty`
      - `drafts: <slug>, <slug>` or `drafts: none`
      - per worktree: `worktree: <repo>  <path>  <branch>  <n> uncommitted  <m> unpushed  <k> ignored` (two spaces between fields; `no remote` in place of `<m> unpushed` when there is none)
      - per ignored entry of a worktree, up to five each: `ignored: <repo>  <path as git prints it>`
      - per file under `keep/` and `scratch/`, `.gitkeep` left out, sorted: `file: <keep|scratch>/<path>  <n> bytes`, with `  cited by <slug>, <slug>` appended when notes cite it
      - per citation with no file: `missing: keep/<file>  cited by <slug>`
      - last: `ready`, or `not ready: <reason>; <reason>`, the reasons being `Outcome is empty` and `a cited keep file is missing`
    - `ctx close [--base <commit>] [--keep <scratch file>]... [--drop <keep file>]... [--no-push]`, the file paths given from the thread directory (`scratch/final.md`, `keep/old.txt`), prints `closed <dated>, saved <sha, 7 chars>` with `, pushed to <remote>` or `, not pushed: <why>` as a save does; then `filed: <slug>, ...` if any; then per worktree still there `left in place: <repo>  <path>  <n> uncommitted  <m> unpushed`.
    - When notes were refused it prints `saved <sha, 7 chars>`, the `filed:` line, each `refused:` line as `ctx save --base` does, then on stderr `ctx: not closed: <n> note(s) refused; propose them again, then close again`, exit status 1.
  - Error messages, exact: `Outcome is empty; write it in THREAD.md first`; `<n> draft(s) in filing/; close with --base <commit>`; `knowledge/notes/<slug>.md cites keep/<file>, which this thread does not have` (also when `--drop` would remove it); `--keep <path> is not a file under scratch/`; `--drop <path> is not a file under keep/`; `keep/<path> already exists`.
  - `cli.USAGE` gains `("close [--check] [--base <commit>] [--keep F] [--drop F]", "close this thread: keep THREAD.md, LOG.md and keep/")`.
  - `ctx <name>` on a closed thread keeps its plan-1 message until Task 4.

- [ ] **Step 1: Write the failing tests** in `tests/unit/test_close.py`:

```python
import json

import pytest

from conftest import add, set_section

@pytest.fixture
def done(wt):
    """`wt`, its thread labelled repo:payments-api, with a goal and an Outcome, one kept file,
    one scratch file, all saved."""
    assert wt.run("label", "add", "repo:payments-api", cwd=wt.thread).returncode == 0
    set_section(wt.thread, "Goal", "Stop the retry queue dropping jobs during deploys.")
    set_section(wt.thread, "Outcome", "Fixed in the worker's shutdown path.\nMerged on 2026-12-10.\nThird line.")
    (wt.thread / "keep/repro.sh").write_text("echo repro\n")
    (wt.thread / "scratch/raw.log").write_text("noise\n")
    assert wt.run("save", cwd=wt.thread).returncode == 0
    wt.closed = wt.root / "closed" / wt.thread.name
    return wt

def close(done, *args):
    return done.run("close", *args, cwd=done.thread)

def test_close_moves_the_thread_and_keeps_what_the_design_says(done):
    r = close(done)
    assert r.returncode == 0, r.stderr
    assert r.stdout.splitlines()[0].startswith(f"closed {done.thread.name}, saved ")
    assert not done.thread.exists()
    assert sorted(p.name for p in done.closed.iterdir()) == ["LOG.md", "THREAD.md", "keep"]
    assert (done.closed / "keep/repro.sh").read_text() == "echo repro\n"
    text = (done.closed / "THREAD.md").read_text()
    assert "status: closed" in text and "closed: 2026-12-11" in text
    log = (done.closed / "LOG.md").read_text()
    assert log.rstrip().endswith("## 2026-12-11 16:40 close\nFixed in the worker's shutdown path.\nMerged on 2026-12-10.")
    assert done.git("log", "-1", "--format=%s") == f"ctx: close {done.thread.name}"
    assert done.git("status", "--porcelain") == "" and done.run("lint").stdout == "lint: clean\n"

def test_keep_moves_a_scratch_file_and_drop_deletes_a_kept_one(done):
    (done.thread / "scratch/sub").mkdir()
    (done.thread / "scratch/sub/final.md").write_text("The cause.\n")
    r = close(done, "--keep", "scratch/sub/final.md", "--drop", "keep/repro.sh")
    assert r.returncode == 0, r.stderr
    assert (done.closed / "keep/sub/final.md").read_text() == "The cause.\n"
    assert not (done.closed / "keep/repro.sh").exists() and not (done.closed / "scratch").exists()

@pytest.mark.parametrize("args,message", [
    (["--keep", "scratch/nope.md"], "--keep scratch/nope.md is not a file under scratch/"),
    (["--keep", "keep/repro.sh"], "--keep keep/repro.sh is not a file under scratch/"),
    (["--drop", "scratch/raw.log"], "--drop scratch/raw.log is not a file under keep/"),
    (["--drop", "../../CLAUDE.md"], "--drop ../../CLAUDE.md is not a file under keep/")])
def test_keep_and_drop_take_only_their_own_files(done, args, message):
    r = close(done, *args)
    assert r.returncode == 1 and r.stderr.strip() == "ctx: " + message and done.thread.is_dir()

def test_the_thread_is_no_longer_open(done):
    close(done)
    assert done.thread.name not in done.run("status").stdout
    assert done.run("__open", "retry-queue").returncode != 0

@pytest.mark.parametrize("prepare,message", [
    (lambda d: set_section(d.thread, "Outcome", ""), "Outcome is empty; write it in THREAD.md first"),
    (lambda d: d.run("note", "new", "Second", "--summary", "S.", "--labels", "repo:payments-api", "--basis", "observed", cwd=d.thread),
     "1 draft(s) in filing/; close with --base <commit>")])
def test_refusals_change_nothing(done, prepare, message):
    prepare(done)
    head = done.git("rev-parse", "HEAD")
    r = close(done)
    assert r.returncode == 1 and r.stderr.strip() == "ctx: " + message
    assert done.thread.is_dir() and not done.closed.exists() and done.git("rev-parse", "HEAD") == head
    assert not (done.thread / "LOG.md").read_text().rstrip().endswith("close")

def test_a_cited_keep_file_must_be_there(done):
    done.note("cites", title="Cites", summary="Cites a file.", repos=["payments-api"], source=done.thread.name,
              body=f"See thread:{done.thread.name}/keep/gone.sh\n")
    r = close(done)
    assert r.stderr.strip() == "ctx: knowledge/notes/cites.md cites keep/gone.sh, which this thread does not have"

def test_close_with_a_base_files_the_drafts(done):
    base = done.run("note", "base").stdout.strip()
    done.run("note", "new", "Second", "--summary", "S.", "--labels", "repo:payments-api", "--basis", "observed", cwd=done.thread)
    r = close(done, "--base", base)
    assert r.returncode == 0 and "filed: second" in r.stdout.splitlines()
    assert (done.root / "knowledge/notes/second.md").is_file() and done.closed.is_dir()

def test_a_refused_note_stops_the_close_and_saves_the_rest(done):
    base = done.run("note", "base").stdout.strip()
    other = done.open("other")
    for thread in (other, done.thread):
        done.run("note", "new", "Second", "--summary", "S.", "--labels", "repo:payments-api", "--basis", "observed", cwd=thread)
    assert done.run("save", "--base", base, cwd=other).returncode == 0
    r = close(done, "--base", base)
    assert r.returncode == 1 and r.stderr.strip() == "ctx: not closed: 1 note(s) refused; propose them again, then close again"
    assert r.stdout.splitlines()[0].startswith("saved ") and any(l.startswith("refused: knowledge/notes/second.md") for l in r.stdout.splitlines())
    assert done.thread.is_dir() and not done.closed.exists() and done.git("status", "--porcelain") == ""

def test_a_worktree_with_work_is_left_and_listed(done):
    add(done)
    (done.wt / "a.txt").write_text("a\n")
    r = close(done)
    assert r.returncode == 0 and r.stdout.splitlines()[-1] == f"left in place: payments-api  {done.wt}  1 uncommitted  0 unpushed"
    assert done.wt.is_dir() and "payments-api | retry-queue" in (done.closed / "THREAD.md").read_text()

def test_a_refused_commit_puts_everything_back(done):
    set_section(done.thread, "Status", "x\n" * 120)              # over the 100-line cap: the check refuses
    before = {p: p.read_bytes() for p in done.thread.rglob("*") if p.is_file()}
    r = close(done)
    assert r.returncode == 1 and r.stderr.startswith("ctx: ")
    assert {p: p.read_bytes() for p in done.thread.rglob("*") if p.is_file()} == before
    assert not done.closed.exists() and done.git("diff", "--cached", "--name-only") == ""
    set_section(done.thread, "Status", "Done.")
    assert close(done).returncode == 0
    assert (done.closed / "LOG.md").read_text().count(" close\n") == 1

def test_check_lists_what_a_close_would_meet_and_changes_nothing(done):
    add(done)
    (done.wt / ".gitignore").write_text(".env\n")
    (done.wt / ".env").write_text("X=1\n")
    done.note("cites", title="Cites", summary="Cites a file.", repos=["payments-api"], source=done.thread.name,
              body=f"See thread:{done.thread.name}/keep/repro.sh and thread:{done.thread.name}/keep/gone.sh\n")
    before = done.git("status", "--porcelain")
    r = close(done, "--check")
    lines = r.stdout.splitlines()
    assert r.returncode == 0 and lines[:3] == [f"thread {done.thread.name}", "outcome: written", "drafts: none"]
    assert f"worktree: payments-api  {done.wt}  retry-queue  1 uncommitted  0 unpushed  1 ignored" in lines
    assert "ignored: payments-api  .env" in lines
    assert "file: keep/repro.sh  11 bytes  cited by cites" in lines and "file: scratch/raw.log  6 bytes" in lines
    assert "missing: keep/gone.sh  cited by cites" in lines and lines[-1] == "not ready: a cited keep file is missing"
    assert done.git("status", "--porcelain") == before and done.thread.is_dir()
```

  Also: `--drop` of a file a note cites is refused with the citation message; `--keep` onto a name already in `keep/` is refused with `keep/<path> already exists`; `ctx close` from inside the thread's worktree closes the thread; a `close` entry the agent already wrote with `ctx log close` is not followed by a second; `--no-push` and the pushed and not-pushed endings of the first line, in the style of the save tests; `ready` as the last line of `--check` for the `done` fixture.

  In `tests/unit/test_hooks.py`: after a close, a session-end hook whose `cwd` is the old thread path does nothing and records no failure. In `tests/unit/test_status.py`: a closed thread is not listed.

- [ ] **Step 2: Run** `pytest tests/unit/test_close.py -q`. Expected: fails, `close is not built yet`.
- [ ] **Step 3: Implement** `worktree.ignored`, `lifecycle.check`, `lifecycle.close` and `cmd_close`.
- [ ] **Step 4: Run** `pytest tests/unit -q`. Expected: all passed.
- [ ] **Step 5: Commit** `git add payload tests && git commit -m "feat: ctx close"`

---

### Task 4: `ctx reopen`, and `ctx <name>` on a closed thread

**Files:**
- Modify: `payload/.ctx/bin/ctx`, `payload/.ctx/lib/ctxlib/lifecycle.py`, `threads.py`, `cli.py`
- Create: `tests/unit/test_reopen.py`
- Modify: `tests/unit/test_launcher.py`

**Interfaces:**
- Consumes: `threads.find`, `threads.open_thread`, `threads._fill`, `threads.read_meta`, `threads.write_meta`, `log.append`, `gitio.locked`, `gitio.commit`, `cmd_open`, the launcher's `take_open_lock` and `workspace`, the `done` fixture and `close` helper of `tests/unit/test_close.py` (move both to `conftest.py`).
- Produces:
  - `lifecycle.REOPEN_SUBJECT = "ctx: reopen {dated}"`.
  - `lifecycle.reopen(home, name: str) -> Path`: `name` is a typed or dated name, letter case ignored. Under the lock: moves `closed/<dated>` to `threads/<dated>`; sets `status: open` and empties `closed`; writes the thread's `CLAUDE.md` from the template and makes `scratch/` with its `.gitkeep`; appends the `reopened` log entry; commits both paths under `REOPEN_SUBJECT`. A refused commit puts everything back. Notes filed from the thread stay in the library.
  - Errors, exact: `no closed thread <name>`; `<name> is already open`.
  - `ctx reopen <thread>` (through the launcher): takes the open lock, reopens, then opens the Herdr workspace exactly as `ctx <name>` does, and prints what `ctx <name>` prints (the dated name inside Herdr, the path outside it). The Python command prints `<dated>\t<absolute path>`, as `__open` does.
  - `ctx __open <name>` for a closed thread: exit status 3, stdout `<dated>\t<closed date>`, nothing on stderr. `threads.open_thread` raises `threads.Closed(CtxError)` carrying both.
  - The launcher, on that status 3:
    - when stdin and stderr are both terminals: releases the open lock, prints `<dated> was closed on <closed date>. Reopen it? [y/N] ` on stderr and reads one line. `y`, `Y`, `yes`, `Yes` or `YES` reopens as `ctx reopen` does. Anything else, or end of input, prints `ctx: left closed` on stderr and exits 1.
    - otherwise: `ctx: <name> is closed; to reopen it run: ctx reopen <name>` on stderr, exit 1. It never reads stdin.
  - `cli.USAGE` gains `("reopen <thread>", "bring a closed thread back and open its workspace")`, and the first line of `USAGE_HEAD` ends `open the thread <name> (letters, digits, hyphens), resume it, or offer to reopen it`.

- [ ] **Step 1: Write the failing tests** in `tests/unit/test_reopen.py`:

```python
import os
import pty
import subprocess

import pytest

def test_reopen_brings_the_thread_back(done):
    close(done)
    r = done.run("reopen", "retry-queue", herdr=False)
    assert r.returncode == 0 and r.stdout == f"{done.thread}\n"
    assert sorted(p.name for p in done.thread.iterdir()) == ["CLAUDE.md", "LOG.md", "THREAD.md", "keep", "scratch"]
    text = (done.thread / "THREAD.md").read_text()
    assert "status: open" in text and "\nclosed:\n" in text
    assert (done.thread / "LOG.md").read_text().rstrip().endswith("reopened")
    assert (done.thread / "keep/repro.sh").is_file() and not done.closed.exists()
    assert done.git("log", "-1", "--format=%s") == f"ctx: reopen {done.thread.name}"
    assert done.git("status", "--porcelain") == "" and done.run("lint").stdout == "lint: clean\n"
    assert done.run("brief", cwd=done.thread).stdout.startswith(f"# ctx brief: {done.thread.name}\n")

def test_reopen_inside_herdr_opens_the_workspace(done):
    close(done)
    r = done.run("reopen", done.thread.name)                     # the dated name works too
    assert r.returncode == 0 and r.stdout == f"{done.thread.name}\n"
    assert any("workspace create" in call and done.thread.name in call for call in done.herdr_calls())

@pytest.mark.parametrize("name,message", [("no-such", "no closed thread no-such"), ("retry-queue", "retry-queue is already open")])
def test_reopen_refusals(done, name, message):
    r = done.run("reopen", name)
    assert r.returncode == 1 and r.stderr.strip() == "ctx: " + message

def test_a_closed_name_without_a_terminal_never_prompts(done):
    close(done)
    r = done.run("retry-queue", input="y\n")
    assert r.returncode == 1 and r.stdout == ""
    assert r.stderr.strip() == "ctx: retry-queue is closed; to reopen it run: ctx reopen retry-queue"
    assert done.closed.is_dir()

def in_a_terminal(h, name, answer):
    """Run `ctx <name>` with a pseudo-terminal as stdin and stderr; what it wrote there, and its status."""
    master, slave = pty.openpty()
    p = subprocess.Popen([str(h.bin / "ctx"), name], stdin=slave, stderr=slave, stdout=subprocess.PIPE,
                         env=h._env(herdr=False), cwd=h.tmp)
    os.close(slave)
    os.write(master, answer.encode())
    out, _ = p.communicate(timeout=30)
    shown = os.read(master, 4096).decode()
    os.close(master)
    return p.returncode, out.decode(), shown

def test_in_a_terminal_yes_reopens(done):
    close(done)
    status, out, shown = in_a_terminal(done, "retry-queue", "y\n")
    assert status == 0 and out == f"{done.thread}\n" and done.thread.is_dir()
    assert f"{done.thread.name} was closed on 2026-12-11. Reopen it? [y/N] " in shown

@pytest.mark.parametrize("answer", ["n\n", "\n", "maybe\n"])
def test_in_a_terminal_anything_else_leaves_it_closed(done, answer):
    close(done)
    status, out, shown = in_a_terminal(done, "retry-queue", answer)
    assert status == 1 and out == "" and "ctx: left closed" in shown and done.closed.is_dir()
```

  `H._env` and `H.herdr_calls` are in `tests/unit/conftest.py` already.

  Also: a reopened thread's worktree comes back on the branch Repo state recorded (`ctx worktree add` after close, worktree remove and reopen); reopening restarts the cold count (the `closed` field is empty, so `ctx report` in Task 6 does not list it); two `ctx reopen` at once make one commit; `ctx help` shows the new lines within the 120-column cap.

- [ ] **Step 2: Run** `pytest tests/unit/test_reopen.py -q`. Expected: fails, `reopen is not built yet`.
- [ ] **Step 3: Implement** `lifecycle.reopen`, `threads.Closed`, status 3 in `cmd_open`, and the launcher's `reopen` word and prompt.
- [ ] **Step 4: Run** `pytest tests/unit -q`. Expected: all passed.
- [ ] **Step 5: Commit** `git add payload tests && git commit -m "feat: ctx reopen; ctx <name> offers to reopen a closed thread"`

---

### Task 5: `ctx archive` and `ctx restore`

**Files:**
- Modify: `payload/.ctx/lib/ctxlib/lifecycle.py`, `cli.py`, `lint.py`
- Create: `tests/unit/test_archive.py`
- Modify: `tests/unit/test_lint.py`

**Interfaces:**
- Consumes: `threads.find`, `threads.read_meta`, `threads.write_meta`, `threads.receipt_names`, `threads.typed_name`, `worktree.states`, `gitio.locked`, `gitio.git`, `gitio.commit`, `lint.RULES`, the `done` fixture and `close` helper.
- Produces:
  - A receipt, one line of `archive.md` (which has no header line): `<dated> | <ticket> | <created>..<closed> | <labels> | <outcome> | <notes> | <commit>`. An empty field is `-`. `<labels>` is `type:name` joined by `, `. `<outcome>` is the first non-empty line of Outcome with every `|` turned into `/`, cut at 120 characters. `<notes>` is the slugs of the notes whose `source` is the thread, joined by `, `. `<commit>` is the full sha of the home's head when the thread was archived, which holds the thread.
  - `lifecycle.receipt(home, closed_dir: Path, commit: str) -> str` and `lifecycle.parse_receipt(line: str) -> Optional[dict]` (keys `thread`, `ticket`, `created`, `closed`, `labels`, `outcome`, `notes`, `commit`; `None` for a line that is not seven fields).
  - `lifecycle.archive(home, names: list) -> list` of `(dated, commit)`. Under the lock: every name is resolved and checked before anything changes; then each receipt is appended to `archive.md`, each directory is removed, and one commit is made under `ctx: archive <dated>[, <dated> ...]`.
  - `lifecycle.restore(home, name: str) -> Path`. Under the lock: finds the receipt by dated name (letter case ignored); checks the commit out for `closed/<dated>` only; sets `closed` to today; removes the receipt line; commits under `ctx: restore <dated>`. A refused commit puts everything back.
  - CLI: `ctx archive <thread> [<thread> ...]` prints `archived <dated>; restore commit <sha, 7 chars>` per thread. `ctx restore <thread>` prints `restored <dated> to closed/`.
  - Error messages, exact:
    - archive: `no closed thread <name>`; `<name> is open; close it first`; `closed/<dated> has uncommitted changes`; `<dated> still has a worktree: <path>`.
    - restore: `no receipt for <name> in archive.md`; `<typed name> is in use by <dated of the live thread>`; `restore commit <sha, 7 chars> is not in this repository`; `commit <sha, 7 chars> does not hold closed/<dated>`.
  - Lint rule `archive-receipt`, added to `RULES` after `thread-name`, judged when the run concerns `archive.md`: `line <n> is not a receipt (seven fields separated by ' | ')`; `line <n>: <field> is not a date`; `line <n>: commit is not a full sha`. Under a plain `ctx lint` only, also `line <n>: commit <sha, 7 chars> does not hold closed/<dated>` (a commit that is not in the repository is reported the same way).
  - `cli.USAGE` gains `("archive <thread> ...", "remove closed threads, leaving a receipt in archive.md")` and `("restore <thread>", "bring an archived thread back into closed/")`.

- [ ] **Step 1: Write the failing tests** in `tests/unit/test_archive.py`:

```python
import pytest

from conftest import add, close, tree_hash

@pytest.fixture
def shut(done):
    """`done`, closed; one note sourced from the thread."""
    done.note("from-it", title="From it", summary="Filed from the thread.", repos=["payments-api"], source=done.thread.name)
    done.run("index"); done.run("save", cwd=done.thread)
    assert close(done).returncode == 0
    return done

def test_archive_leaves_a_receipt_and_removes_the_directory(shut):
    head = shut.git("rev-parse", "HEAD")
    r = shut.run("archive", "retry-queue")
    assert r.returncode == 0 and r.stdout == f"archived {shut.thread.name}; restore commit {head[:7]}\n"
    assert not shut.closed.exists()
    assert (shut.root / "archive.md").read_text() == (
        f"{shut.thread.name} | - | 2026-12-11..2026-12-11 | repo:payments-api | "
        f"Fixed in the worker's shutdown path. | from-it | {head}\n")
    assert shut.git("log", "-1", "--format=%s") == f"ctx: archive {shut.thread.name}"
    assert shut.git("status", "--porcelain") == "" and shut.run("lint").stdout == "lint: clean\n"
    assert shut.git("show", f"{head}:closed/{shut.thread.name}/keep/repro.sh") == "echo repro"

def test_the_archived_name_cannot_be_reused_and_the_note_still_passes(shut):
    shut.run("archive", "retry-queue")
    assert shut.run("__open", "retry-queue").stderr.strip() == f"ctx: {shut.thread.name} is in archive.md; pick another name"
    assert shut.run("lint").stdout == "lint: clean\n"            # the note's source is in archive.md

def test_restore_brings_back_exactly_what_was_archived(shut):
    before = tree_hash(shut.closed)
    shut.run("archive", "retry-queue")
    r = shut.run("restore", shut.thread.name, now="2027-06-01T10:00:00")
    assert r.returncode == 0 and r.stdout == f"restored {shut.thread.name} to closed/\n"
    text = (shut.closed / "THREAD.md").read_text()
    assert "closed: 2027-06-01" in text
    (shut.closed / "THREAD.md").write_text(text.replace("closed: 2027-06-01", "closed: 2026-12-11"))
    assert tree_hash(shut.closed) == before
    shut.git("checkout", "--", f"closed/{shut.thread.name}/THREAD.md")
    assert (shut.root / "archive.md").read_text() == ""
    assert shut.git("status", "--porcelain") == "" and shut.run("lint").stdout == "lint: clean\n"
    assert shut.run("reopen", "retry-queue", herdr=False).returncode == 0

def test_archive_several_in_one_commit_or_none(shut):
    other = shut.open("other")
    r = shut.run("archive", "retry-queue", "other")
    assert r.returncode == 1 and r.stderr.strip() == "ctx: other is open; close it first" and shut.closed.is_dir()

@pytest.mark.parametrize("name,message", [("no-such", "no closed thread no-such")])
def test_archive_refusals(shut, name, message):
    assert shut.run("archive", name).stderr.strip() == "ctx: " + message

def test_archive_refuses_a_thread_that_still_has_a_worktree(done):
    add(done)
    close(done)
    r = done.run("archive", "retry-queue")
    assert r.returncode == 1 and r.stderr.strip() == f"ctx: {done.thread.name} still has a worktree: {done.wt}"

def test_restore_refusals(shut):
    assert shut.run("restore", "no-such").stderr.strip() == "ctx: no receipt for no-such in archive.md"
    shut.run("archive", "retry-queue")
    path = shut.root / "archive.md"
    line = path.read_text()
    path.write_text(line.rsplit(" | ", 1)[0] + " | " + "1" * 40 + "\n")
    shut.git("commit", "-q", "--no-verify", "-am", "break the receipt")
    head = shut.git("rev-parse", "HEAD")
    r = shut.run("restore", shut.thread.name)
    assert r.returncode == 1 and r.stderr.strip() == "ctx: restore commit 1111111 is not in this repository"
    assert shut.git("rev-parse", "HEAD") == head and not shut.closed.exists() and shut.git("status", "--porcelain") == ""
```

  Also: two closed threads archived by one command give two receipts and one commit whose subject names both; a receipt for a thread with a ticket and no notes (`PAY-1432`, `-`); an outcome containing `|`; `restore` refused with `<typed name> is in use by <dated>` when a new thread took the name on a later day (open it with `now=` a later date, after rewriting nothing else); `commit <sha> does not hold closed/<dated>` for a receipt pointing at the first commit of the home; two receipts, restoring one leaves the other line byte for byte.

  In `tests/unit/test_lint.py`, a passing and a failing case for each `archive-receipt` message, and: under `--staged`, a commit that does not touch `archive.md` reports nothing about a bad receipt.

- [ ] **Step 2: Run** `pytest tests/unit/test_archive.py -q`. Expected: fails, `archive is not built yet`.
- [ ] **Step 3: Implement** the receipt functions, `archive`, `restore`, the two commands and the lint rule.
- [ ] **Step 4: Run** `pytest tests/unit -q`. Expected: all passed.
- [ ] **Step 5: Commit** `git add payload tests && git commit -m "feat: ctx archive and ctx restore"`

---

### Task 6: `ctx report`

**Files:**
- Create: `payload/.ctx/lib/ctxlib/report.py`, `tests/unit/test_report.py`
- Modify: `payload/.ctx/lib/ctxlib/cli.py`, `home.py`, `payload/config.json`

**Interfaces:**
- Consumes: `Home.config`, `labels.all_labels`, `frontmatter.parse`, `threads.read_meta`, `worktree.states`, `gitio.git`, `clock.today`, the caps `ctx lint` already reads.
- Produces:
  - Config key `idle_days`, default `30`, in `home.DEFAULTS` and `payload/config.json`; `config_problems` requires a whole number of 1 or more.
  - `report.lines(home) -> list`: the lines below. Reads only, takes no lock, and never raises for one damaged note or thread: such a file is listed under a last section `## Could not read` as `- <path> | <reason>`, printed only when there is one.
  - `ctx report` prints them. Every section is always printed, in this order, with `- none` when it is empty:

```
# ctx report <today>
## Stale notes (not confirmed for <stale_note_days> days)
- knowledge/notes/<slug>.md | confirmed <date> | <title>
## Likely duplicates
- knowledge/notes/<a>.md ~ knowledge/notes/<b>.md | <n>% of words shared
## Oversized
- <path from the home> | <n> lines, cap <m>
## Idle open threads (unchanged for <idle_days> days)
- <dated> | last change <date> | <first line of Goal>
## Cold closed threads (closed <cold_days> days or more)
- <dated> | closed <date>
## Worktrees of closed threads
- <dated> | <repo> | <path> | <n> uncommitted | <m> unpushed
```

  - Rules:
    - Stale: `today - confirmed >= stale_note_days`. Oldest first.
    - Duplicates: two notes that share at least one label, and whose word sets share at least half their words. A note's words are the lower-cased words of four letters or more in its title and summary; the share is the size of the intersection over the size of the union, as a whole percentage rounded down. Each pair once, `<a>` before `<b>` by name, highest share first.
    - Oversized: a note over `note_max_lines`; an entry page with more than 10 curated lines; an open `THREAD.md` over `thread_max_lines`; the home `CLAUDE.md` over `contract_max_lines`.
    - Idle: an open thread with no uncommitted change and whose last commit touching its directory is `idle_days` or more days old. Oldest first.
    - Cold: a closed thread whose `closed` date is `cold_days` or more days old. Oldest first.
    - Worktrees: every git work tree under `<worktrees_root>/<dated>/` for a dated name in `closed/` or in `archive.md`.
  - `cli.USAGE` gains `("report", "what the library and the threads need: stale notes, duplicates, cold threads")`.

- [ ] **Step 1: Write the failing tests** in `tests/unit/test_report.py`:

```python
from conftest import add, close, tree_hash

def section(out, title):
    lines = out.split(f"## {title}", 1)[1].split("\n## ", 1)[0].splitlines()[1:]
    return [l for l in lines if l]

def test_an_empty_home_reports_none_everywhere(home):
    out = home.run("report").stdout
    assert out.splitlines()[0] == "# ctx report 2026-12-11"
    for title in ("Stale notes", "Likely duplicates", "Oversized", "Idle open threads", "Cold closed threads",
                  "Worktrees of closed threads"):
        assert section(out, title) == ["- none"], title

def test_stale_notes_by_the_confirmed_date(healthy):
    healthy.note("old", title="Old note", summary="Long ago.", repos=["payments-api"], confirmed="2026-06-14")
    healthy.note("edge", title="Edge note", summary="Just inside.", repos=["payments-api"], confirmed="2026-06-15")
    out = healthy.run("report").stdout                              # today is 2026-12-11; 180 days back is 2026-06-14
    assert section(out, "Stale notes") == ["- knowledge/notes/old.md | confirmed 2026-06-14 | Old note"]

def test_likely_duplicates_share_a_label_and_half_their_words(healthy):
    healthy.note("a", title="Retry queue drops jobs during deploy", summary="Workers killed before ack.", repos=["payments-api"])
    healthy.note("b", title="Retry queue drops jobs during deploys", summary="Workers killed before ack.", repos=["payments-api"])
    healthy.note("c", title="Retry queue drops jobs during deploy", summary="Workers killed before ack.", kinds=["bug"])
    lines = section(healthy.run("report").stdout, "Likely duplicates")
    assert "- knowledge/notes/a.md ~ knowledge/notes/b.md | 80% of words shared" in lines
    assert not any("c.md" in l for l in lines)

def test_cold_threads_and_their_worktrees(done):
    add(done)
    assert close(done).returncode == 0
    assert section(done.run("report").stdout, "Cold closed threads") == ["- none"]
    out = done.run("report", now="2027-04-22T09:00:00").stdout       # 132 days later
    assert section(out, "Cold closed threads") == [f"- {done.thread.name} | closed 2026-12-11"]
    assert section(out, "Worktrees of closed threads") == [f"- {done.thread.name} | payments-api | {done.wt} | 0 uncommitted | 0 unpushed"]

def test_an_idle_thread_is_one_nobody_touched(healthy):
    name = "26-12-11-retry-queue"
    assert section(healthy.run("report").stdout, "Idle open threads") == ["- none"]
    changed = healthy.git("log", "-1", "--format=%cs", "--", f"threads/{name}")    # git's clock is the real one
    line = section(healthy.run("report", now="2030-01-10T09:00:00").stdout, "Idle open threads")
    assert len(line) == 1 and line[0].startswith(f"- {name} | last change {changed} | ")
    (healthy.root / "threads" / name / "scratch/x.txt").write_text("x\n")
    assert section(healthy.run("report", now="2030-01-10T09:00:00").stdout, "Idle open threads") == ["- none"]

def test_report_reads_only_and_survives_a_damaged_note(healthy):
    (healthy.root / "knowledge/notes/broken.md").write_text("no frontmatter\n")
    before = tree_hash(healthy.root)
    r = healthy.run("report")
    assert r.returncode == 0 and tree_hash(healthy.root) == before
    assert section(r.stdout, "Could not read")[0].startswith("- knowledge/notes/broken.md | ")
```

  The idle rule reads git's commit dates, which come from the real clock, not from `CTX_TEST_NOW`; that is why the idle test asks for a report dated 2030.

  Also: one oversized case per kind, with the exact line; a thread reopened after being cold is in neither closed section; `idle_days` and `stale_note_days` from the config are used and shown in the headings.

- [ ] **Step 2: Run** `pytest tests/unit/test_report.py -q`. Expected: fails, `report is not built yet`.
- [ ] **Step 3: Implement** `report.py`, `cmd_report` and the config key.
- [ ] **Step 4: Run** `pytest tests/unit -q`. Expected: all passed.
- [ ] **Step 5: Commit** `git add payload tests && git commit -m "feat: ctx report"`

---

### Task 7: `/ctx-close`, the contract lines for closing, and the close live test

**Files:**
- Create: `payload/.claude/skills/ctx-close/SKILL.md`, `tests/live/test_close.py`
- Modify: `payload/CLAUDE.md`, `tests/unit/test_prose.py`, `tests/live/conftest.py`

**Interfaces:**
- Consumes: `ctx close --check`, `ctx close --base`, `ctx worktree remove`, `ctx note base|new|edit|confirm`, `ctx label new`, `ctx log capture`, `ctx reopen`, `ctx restore`; the capture skill's parts 1 and 2; `run_skill_session`, `work_thread`, `best_of`, `tree_hash`, `names_a_ctx_command`, `wiring_denials`, `ctx(h, ...)`.
- Produces:
  - The skill below.
  - The contract changes below. The whole file stays at or under 150 lines and the contract inside its markers.
  - `tests/live/conftest.close_fixture(h) -> Path`: a `work_thread` named `close`, with a worktree of `payments-api` (clean, nothing unpushed), `scratch/raw-output.log` (40 lines of made-up log), `scratch/final-findings.md` (five lines stating the cause and the fix), `keep/repro.sh`, a Status section saying the fix is merged, and under To capture the line `Workers must be started with WORKER_DRAIN=1 or a deploy drops in-flight jobs; seen twice on staging.` All saved.

**Contract changes** (in `payload/CLAUDE.md`):

- In "Knowledge", the first bullet becomes: "Nothing is written under `knowledge/` except by `/ctx-capture`, `/ctx-close` and `/ctx-tidy`, after the user approves the proposal, or when the user asks you to edit a file there. Until then a candidate waits in To capture."
- In "Skills", after the `/ctx-capture` bullet:
  - "`/ctx-close`: finish this thread. It files what was learned, keeps what is worth keeping and moves the thread to `closed/`."
  - "`/ctx-tidy`: look over the whole library and the old threads, and propose what to merge, remove or archive."
- A new section before "Before you stop":

```markdown
## Closed threads

A closed thread is in `closed/` with its `THREAD.md`, `LOG.md` and `keep/`.
The user reopens one by typing `ctx <name>`. If they ask you to, run
`ctx reopen <name>`. A thread listed in `archive.md` comes back with
`ctx restore <dated-name>`, then `ctx reopen <name>`.
```

**The skill** (`payload/.claude/skills/ctx-close/SKILL.md`, ship this text):

```markdown
---
name: ctx-close
description: Finish this thread. Propose the outcome, what to file in the library, which files to keep and which worktrees to remove; after approval, close it.
disable-model-invocation: true
---
# Close

Finish this thread in one proposal and one approval. Change nothing before
the user has approved.

## Part 1: propose

1. Run `ctx note base` and keep the commit it prints.
2. Run `ctx close --check`. It lists this thread's worktrees, its files under
   `keep/` and `scratch/`, the files notes cite, and any drafts.
3. Read `LOG.md` and `THREAD.md`. Draft the Outcome: what was done, how it
   ended, and what is left open, in at most ten lines. Dates are absolute.
4. Decide what to file. The rules are in the capture skill: read
   `.claude/skills/ctx-capture/SKILL.md` in the home (the directory two
   levels above this thread) and follow its part 1, steps 2 to 5: gather
   from To capture and the session, apply the five tests, search the
   library, and give each candidate a verdict (`ADD`, `UPDATE`, `CONFIRM`,
   `CONFLICT`, `PREF`, `SKIP`).
5. Sort the files:
   - Keep: final write-ups, decisions with reasons, scripts and queries that
     were actually used, anything a note cites.
   - Drop: superseded plans and drafts, raw logs and output, intermediate
     data, anything that can be produced again.
   A file to keep that is under `scratch/` moves to `keep/`. Everything left
   under `scratch/` is dropped.
6. Sort the worktrees. One with nothing uncommitted and nothing unpushed can
   be removed; say so, and name any ignored files (such as `.env`) that go
   with it. One with uncommitted or unpushed work stays; say what is in it.
7. Reply with one proposal under four headings, then the line
   `Base: <commit>`, then stop:
   - Outcome: the text.
   - Library: the numbered verdicts.
   - Files: one line per file, `KEEP` or `DROP`, with a reason for each drop.
   - Worktrees: one line per worktree, `REMOVE` or `LEAVE`, with what is lost
     or left.
   Speak of notes, files and worktrees. Name no `ctx` command in the reply,
   and never ask the user to run one.

## Part 2: close

Do this only after the user replies. Apply exactly what was approved.

1. Write the Outcome section of `THREAD.md`. Bring Status up to date. Clear
   Next step and In flight, or say what is left.
2. File the library items as the capture skill's part 2 says, steps 1 to 8:
   new labels, `ctx note new`, `ctx note edit`, `ctx note confirm`, the
   preference line, To capture, and `ctx log capture`. Stop before its
   step 9: do not save.
3. For each worktree approved for removal, run `ctx worktree remove <repo>`.
   If it refuses, leave the worktree and say so in your reply.
4. Do not move or delete files yourself. Run `ctx close --base <commit>` with
   the commit from part 1, adding `--keep scratch/<file>` for each file under
   `scratch/` to keep and `--drop keep/<file>` for each file under `keep/` to
   drop. Everything else under `scratch/` is dropped by the close.
   - If it fails, it changed nothing: fix what it names and run it again.
   - If it prints `refused:` lines, the thread is still open and the rest is
     saved. For each, run `ctx note base` again, read the note as it is now,
     and propose that one item again, ending with the new `Base:` line. Then
     stop. After the answer, file it and run `ctx close --base` again with
     the new commit and the same `--keep` and `--drop`.
5. Reply in at most six lines: that the thread is closed, what was filed,
   and any worktree left in place and why. Name no `ctx` command in the
   reply.

After the close this directory is gone from `threads/`. Do no more work in
this session.
```

- [ ] **Step 1: Write the failing unit tests.** In `tests/unit/test_prose.py` set `SKILLS = ("ctx-checkpoint", "ctx-capture", "ctx-close")` and add:

```python
def test_the_close_skill_carries_its_commands_and_headings():
    skill = (PAYLOAD / ".claude/skills/ctx-close/SKILL.md").read_text()
    for needed in ("`ctx note base`", "`ctx close --check`", "`ctx close --base <commit>`", "`ctx worktree remove <repo>`",
                   "--keep scratch/<file>", "--drop keep/<file>", "Base: <commit>", "Outcome", "Library", "Files",
                   "Worktrees", "KEEP", "DROP", "REMOVE", "LEAVE", "refused:"):
        assert needed in skill, needed

def test_the_contract_covers_closed_threads():
    contract = (PAYLOAD / "CLAUDE.md").read_text().split(END)[0]
    for needed in ("`/ctx-close`", "`/ctx-tidy`", "`ctx reopen <name>`", "`ctx restore <dated-name>`", "## Closed threads"):
        assert needed in contract, needed
```

- [ ] **Step 2: Run** `pytest tests/unit/test_prose.py -q`. Expected: the new tests fail.
- [ ] **Step 3: Write the skill and the contract changes.** Run `pytest tests/unit -q`. Expected: all passed. (`/ctx-tidy` is named in the contract one task before its skill exists; the prose test of commands does not cover skill names.)
- [ ] **Step 4: Write the live test** in `tests/live/test_close.py` (`pytestmark = pytest.mark.skills`):

```python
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
```

  `notes_with` moves from `tests/live/test_capture.py` to `tests/live/conftest.py`. The fixture's settings already allow `Bash(ctx *)`; `ctx worktree remove` and `ctx close` need nothing more.

- [ ] **Step 5: Run** `CTX_LIVE=1 pytest tests/live -q` (the contract changed, so the whole live suite). Expected: all passed. On a failure read the printed sessions and change the skill or the contract, not the assertion; list each change in the report.
- [ ] **Step 6: Run** `pytest tests/unit -q`. Expected: all passed.
- [ ] **Step 7: Commit** `git add payload tests && git commit -m "feat: /ctx-close, with a live close test"`

---

### Task 8: `/ctx-tidy` and its live test

**Files:**
- Create: `payload/.claude/skills/ctx-tidy/SKILL.md`, `tests/live/test_tidy.py`
- Modify: `tests/unit/test_prose.py`, `tests/live/conftest.py`

**Interfaces:**
- Consumes: `ctx report`, `ctx note base|edit|confirm|remove`, `ctx save --base`, `ctx archive`; `run_skill_session`, `work_thread`, `reset_library`, `best_of`, `tree_hash`, `names_a_ctx_command`, `wiring_denials`, `ctx(h, ...)`, `H.note`.
- Produces: the skill below, and `tests/live/conftest.tidy_fixture(h) -> tuple` of `(thread, cold)`: after `reset_library`, a `work_thread` named `tidy`, and, all indexed and committed:
  - two notes that say the same thing, both labelled `repo:payments-api` and sourced from the thread: `drain-before-deploy` (title `Drain the workers before a deploy`, summary `Workers must drain before a deploy or in-flight jobs are lost.`, body `Set WORKER_DRAIN=1 and wait for "drained 0 left" before restarting.`) and `drain-workers-before-deploying` (title `Drain workers before deploying`, summary `Workers must drain before deploying or in-flight jobs are lost.`, body `Start workers with WORKER_DRAIN=1; wait for the log line "drained 0 left", then restart.`);
  - one stale note, `old-vpn-host`, labelled `repo:ledger`: title `Queue admin UI is behind the VPN on port 9441`, summary `The queue admin UI answers on admin.staging.example.com:9441, VPN only.`, `created` and `confirmed` `2026-01-05`;
  - one cold closed thread: a thread named `old-investigation-<4 hex chars>` with a goal and an Outcome, closed with `ctx close`, whose `closed` field is then set to `2026-01-10` and committed. `cold` is its dated name.

**The skill** (`payload/.claude/skills/ctx-tidy/SKILL.md`, ship this text):

```markdown
---
name: ctx-tidy
description: Look over the whole library and the old threads. Propose what to merge, remove, confirm or archive; after approval, apply it.
disable-model-invocation: true
---
# Tidy

Keep the library lean and true. Run this in any open thread; it is about the
whole home, not this thread. Change nothing before the user has approved.

## Part 1: propose

1. Run `ctx note base` and keep the commit it prints.
2. Run `ctx report`. It lists stale notes, likely duplicates, oversized
   files, idle open threads, cold closed threads and worktrees of closed
   threads.
3. Read every note the report names. For a likely duplicate, read both.
4. Give each item one verdict:
   - `MERGE <note a> INTO <note b>`: both say the same thing. Say what `b`
     gains. `a` is removed.
   - `DELETE <note>`: it is wrong, or about something that no longer exists.
     Say how you know.
   - `RECONFIRM <note>`: it is stale by date but still true. Say what you
     checked it against. If you cannot check it, use `ASK`.
   - `ASK <note>`: only the user can say whether it still holds. Ask.
   - `TRIM <file>`: it is over its cap. Say what goes.
   - `ARCHIVE <thread>`: a cold closed thread. Its files leave the home; a
     receipt stays, and it can be restored.
   - `LEAVE <item>`: say why.

   Idle open threads and worktrees of closed threads are the user's to
   decide. List them under "For you" and propose nothing for them.
5. Reply with one numbered list of verdicts, the "For you" list, then the
   line `Base: <commit>`, then stop. If the report lists nothing, say the
   library needs nothing. Name notes by path. Name no `ctx` command in the
   reply, and never ask the user to run one.

## Part 2: apply

Do this only after the user replies. Apply exactly what was approved. Notes
change through drafts in this thread's `filing/` directory; never edit or
delete a file under `knowledge/notes/`.

1. `MERGE`: run `ctx note edit <b>` and write the merged note in the draft it
   prints. Then run `ctx note remove <a>`.
2. `DELETE`: run `ctx note remove <slug>`.
3. `RECONFIRM`, and an `ASK` the user answered "still true": run
   `ctx note confirm <slug>`. An `ASK` answered otherwise is a `DELETE`, or a
   change: `ctx note edit <slug>` and edit the draft.
4. `TRIM` of a note: run `ctx note edit <slug>` and cut the draft. `TRIM` of
   an entry page: edit its curated lines, above the generated list.
5. Run `ctx save --base <commit>` with the commit from part 1.
   - If it fails with `nothing saved`, the drafts are still in `filing/`. Fix
     what it names and run it again.
   - Each line that starts `refused:` names a note that changed after your
     proposal was made. Run `ctx note base` again, read the note as it is
     now, and propose that one item again, ending with the new `Base:` line.
     Then stop for the user's answer.
6. `ARCHIVE`: run `ctx archive <thread> <thread> ...` once, with every
   approved thread.
7. Reply with what changed, one line per item. Name no `ctx` command in the
   reply, and never ask the user to run one.
```

- [ ] **Step 1: Write the failing unit tests.** In `tests/unit/test_prose.py` set `SKILLS = ("ctx-checkpoint", "ctx-capture", "ctx-close", "ctx-tidy")` and add:

```python
def test_the_tidy_skill_carries_its_verdicts_and_commands():
    skill = (PAYLOAD / ".claude/skills/ctx-tidy/SKILL.md").read_text()
    for needed in ("MERGE", "DELETE", "RECONFIRM", "ASK", "TRIM", "ARCHIVE", "LEAVE", "For you", "Base: <commit>",
                   "`ctx note base`", "`ctx report`", "`ctx note edit <b>`", "`ctx note remove <a>`",
                   "`ctx note confirm <slug>`", "`ctx save --base <commit>`", "`ctx archive <thread> <thread> ...`", "refused:"):
        assert needed in skill, needed
```

- [ ] **Step 2: Run** `pytest tests/unit/test_prose.py -q`. Expected: fails, no such file.
- [ ] **Step 3: Write the skill.** Run `pytest tests/unit -q`. Expected: all passed.
- [ ] **Step 4: Write the live test** in `tests/live/test_tidy.py` (`pytestmark = pytest.mark.skills`):

```python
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
```

- [ ] **Step 5: Run** `CTX_LIVE=1 pytest tests/live -m skills -q`. Expected: all passed. On a failure read the printed sessions and change the skill, not the assertion; list each change in the report.
- [ ] **Step 6: Run** `pytest tests/unit -q`. Expected: all passed.
- [ ] **Step 7: Commit** `git add payload tests && git commit -m "feat: /ctx-tidy, with a live tidy test"`

---

### Task 9: `ctx upgrade`

**Files:**
- Create: `payload/.ctx/lib/ctxlib/upgrade.py`, `tests/unit/test_upgrade.py`
- Modify: `payload/.ctx/lib/ctxlib/cli.py`, `tests/unit/conftest.py`

**Interfaces:**
- Consumes: `initcmd.NOT_COPIED`, `gitio.locked`, `gitio.commit`, `gitio.install_precommit`, `Home`, `cli.SUBCOMMANDS`, `threads.typed_name`, the markers `<!-- ctx:contract:start -->` and `<!-- ctx:contract:end -->`.
- Produces:
  - `upgrade.upgrade(payload: Path, home_arg: str) -> tuple` of `(old version, new version, commit or None)`. Under the home's lock:
    1. Check everything first, changing nothing on a refusal.
    2. Replace `<home>/.ctx/` with the payload's (files the payload no longer has are removed; `NOT_COPIED` patterns are skipped).
    3. Replace each `<home>/.claude/skills/ctx-*` directory with the payload's, removing a `ctx-*` skill the payload no longer has. Any other skill directory is left alone.
    4. Replace the text from the start marker to the end marker in `<home>/CLAUDE.md` with the payload's. Every byte after the end marker is kept.
    5. Install the pre-commit check again.
    6. Commit only those paths under `ctx: upgrade <old> -> <new>`. When nothing differs, make no commit.
    `config.json`, `config.local.json`, `.gitignore`, `knowledge/`, `threads/`, `closed/` and `archive.md` are never touched.
  - `ctx upgrade <home>`, run with the payload's own `ctx` (`payload/.ctx/bin/ctx upgrade <home>`). It prints `upgraded <home>: <old> -> <new> (<sha, 7 chars>)`, or `<home> is already at <new>; nothing changed`.
  - Error messages, exact:
    - `<path> is not a ctx home`
    - `run upgrade from the ctx-system payload, not from a home`
    - `<home>/CLAUDE.md does not have one start marker followed by one end marker`
    - `<home> has uncommitted changes under .ctx/ or .claude/skills/; commit or discard them first`
    - `this version adds the command '<word>', which is the name of thread <dated>; nothing changed`
  - `cli.USAGE` gains `("upgrade <home>", "replace a home's system files with this payload's")`.
  - `tests/unit/conftest.py`: `H.run_from(payload: Path, *args, **kw)`, which runs `<payload>/.ctx/bin/ctx` as `H.run` runs the home's.

- [ ] **Step 1: Write the failing tests** in `tests/unit/test_upgrade.py`:

```python
import shutil

import pytest

from conftest import REPO

@pytest.fixture
def newer(tmp_path):
    """A copy of the payload at version 9.9.9: one new file and one removed under .ctx/, a
    changed skill, a changed contract."""
    new = tmp_path / "payload-new"
    shutil.copytree(REPO / "payload", new, symlinks=True, ignore=shutil.ignore_patterns("__pycache__"))
    (new / ".ctx/VERSION").write_text("9.9.9\n")
    (new / ".ctx/lib/ctxlib/extra.py").write_text("X = 1\n")
    (new / ".ctx/templates/pre-compact.txt").write_text("NEW PRE-COMPACT TEXT\n")
    skill = new / ".claude/skills/ctx-capture/SKILL.md"
    skill.write_text(skill.read_text() + "\nNEW SKILL LINE\n")
    contract = new / "CLAUDE.md"
    contract.write_text(contract.read_text().replace("# ctx home\n", "# ctx home, new\n"))
    return new

def upgrade(h, payload):
    return h.run_from(payload, "upgrade", str(h.root))

def test_upgrade_replaces_the_system_files_and_nothing_else(healthy, newer):
    prefs = "\n## Standing preferences\n\n- Answer in British English.  \n- No trailing summary.\n"
    claude = healthy.root / "CLAUDE.md"
    claude.write_text(claude.read_text().split("\n## Standing preferences")[0] + prefs)
    own = healthy.root / ".claude/skills/my-own/SKILL.md"
    own.parent.mkdir(parents=True); own.write_text("mine\n")
    (healthy.root / "config.local.json").write_text('{"repo_paths": {}}\n')
    healthy.git("add", "-A"); healthy.git("commit", "-q", "-m", "prefs and a skill of my own")
    config = (healthy.root / "config.json").read_bytes()
    r = upgrade(healthy, newer)
    assert r.returncode == 0, r.stderr
    sha = healthy.git("rev-parse", "HEAD")
    assert r.stdout == f"upgraded {healthy.root}: 0.1.0 -> 9.9.9 ({sha[:7]})\n"
    assert (healthy.root / ".ctx/VERSION").read_text() == "9.9.9\n"
    assert (healthy.root / ".ctx/lib/ctxlib/extra.py").is_file()
    assert (healthy.root / ".ctx/templates/pre-compact.txt").read_text() == "NEW PRE-COMPACT TEXT\n"
    assert "NEW SKILL LINE" in (healthy.root / ".claude/skills/ctx-capture/SKILL.md").read_text()
    text = claude.read_text()
    assert "# ctx home, new\n" in text and text.endswith(prefs)             # preferences byte for byte
    assert own.read_text() == "mine\n" and (healthy.root / "config.json").read_bytes() == config
    assert healthy.git("log", "-1", "--format=%s") == "ctx: upgrade 0.1.0 -> 9.9.9"
    assert healthy.git("status", "--porcelain") == ""
    assert healthy.run("status").returncode == 0 and healthy.run("lint").stdout == "lint: clean\n"

def test_a_file_the_new_version_dropped_is_removed(healthy, newer):
    (newer / ".ctx/templates/entry.md").unlink()
    assert upgrade(healthy, newer).returncode == 0
    assert not (healthy.root / ".ctx/templates/entry.md").exists() and healthy.git("status", "--porcelain") == ""

def test_upgrading_to_what_is_there_changes_nothing(healthy, newer):
    upgrade(healthy, newer)
    head = healthy.git("rev-parse", "HEAD")
    r = upgrade(healthy, newer)
    assert r.returncode == 0 and r.stdout == f"{healthy.root} is already at 9.9.9; nothing changed\n"
    assert healthy.git("rev-parse", "HEAD") == head

def test_refusals_change_nothing(healthy, newer, tmp_path):
    head = healthy.git("rev-parse", "HEAD")
    r = healthy.run_from(newer, "upgrade", str(tmp_path))
    assert r.stderr.strip() == f"ctx: {tmp_path} is not a ctx home"
    assert healthy.run("upgrade", str(healthy.root)).stderr.strip() == "ctx: run upgrade from the ctx-system payload, not from a home"
    (healthy.root / ".ctx/VERSION").write_text("hacked\n")
    assert upgrade(healthy, newer).stderr.strip() == \
        f"ctx: {healthy.root} has uncommitted changes under .ctx/ or .claude/skills/; commit or discard them first"
    healthy.git("checkout", "--", ".ctx/VERSION")
    claude = healthy.root / "CLAUDE.md"
    claude.write_text(claude.read_text().replace("<!-- ctx:contract:end -->", ""))
    assert upgrade(healthy, newer).stderr.strip() == \
        f"ctx: {healthy.root}/CLAUDE.md does not have one start marker followed by one end marker"
    assert healthy.git("rev-parse", "HEAD") == head and (healthy.root / ".ctx/VERSION").read_text() == "0.1.0\n"

def test_a_thread_named_after_a_new_command_blocks_the_upgrade(healthy, newer):
    thread = healthy.open("sync")
    cli = newer / ".ctx/lib/ctxlib/cli.py"
    cli.write_text(cli.read_text().replace('"hook", "help")', '"hook", "help", "sync")'))
    r = upgrade(healthy, newer)
    assert r.returncode == 1 and r.stderr.strip() == \
        f"ctx: this version adds the command 'sync', which is the name of thread {thread.name}; nothing changed"
```

  The version in the first test is whatever `payload/.ctx/VERSION` holds when this task runs; read it in the test, do not hard-code it. Also: an upgrade while a thread has uncommitted work leaves that work alone and uncommitted; the pre-commit hook after the upgrade is the one `gitio.install_precommit` writes; a `ctx-*` skill the new payload no longer has is removed while `my-own` stays.

- [ ] **Step 2: Run** `pytest tests/unit/test_upgrade.py -q`. Expected: fails, `upgrade is not built yet`.
- [ ] **Step 3: Implement** `upgrade.py`, `cmd_upgrade` and `H.run_from`.
- [ ] **Step 4: Run** `pytest tests/unit -q`. Expected: all passed.
- [ ] **Step 5: Commit** `git add payload tests && git commit -m "feat: ctx upgrade"`

---

### Task 10: The README, the end-to-end tests, and finishing

**Files:**
- Create: `README.md`, `tests/unit/test_e2e.py`, `tests/live/test_walkthrough.py`
- Modify: `payload/.ctx/VERSION` (to `1.0.0`), `payload/.ctx/lib/ctxlib/cli.py` (remove `not_built`), `tests/unit/test_prose.py`, `tests/unit/test_launcher.py`

**Interfaces:**
- Consumes: every command and skill; `H.run_from`; `run_skill_session`, `run_claude`, `new_thread`, `best_of`, `goal_of`, `notes_with`, `names_a_ctx_command`; `make_home` and `build` in `tests/live/conftest.py`.
- Produces:
  - `README.md` at the root of this repo, with these sections in this order. It is written for the user on a machine that has only this repo:
    1. **What this is**: three sentences, and the one-line list of what you type (`ctx <name>`, `/ctx-checkpoint`, `/ctx-capture`, `/ctx-close`, `/ctx-tidy`).
    2. **What it needs**: macOS, git, bash, Python 3.9 or later, Herdr, Claude Code. No packages.
    3. **Set up a new home**: `payload/.ctx/bin/ctx init <path> --repos-root <dir> --worktrees-root <dir>`, then `<path>/.ctx/bin/ctx install`, then `ctx doctor`; what `install` changes outside the home; `branch_format` and `ticket_url` in `config.json`; adding a git remote yourself.
    4. **A new laptop**: clone the home, run `<home>/.ctx/bin/ctx install`, `ctx doctor`, open a thread with `ctx <name>`; repos are cloned on first use.
    5. **A day with it**: open or resume a thread; the first message sets it up; checkpoint before a clear; capture; close; `ctx <name>` on a closed thread; tidy now and then. What the agent does on its own (the thread state, worktrees, saving at session end).
    6. **Where things are**: the home's layout in ten lines.
    7. **Upgrading**: `payload/.ctx/bin/ctx upgrade <home>` from an updated copy of this repo, and what it leaves alone.
    8. **Other agents**: what Codex and Copilot get and what they lack, from the design's "Codex and Copilot" paragraph.
    9. **Tests**: how to run `pytest tests/unit`, `CTX_LIVE=1 pytest tests/live -m wiring`, `-m skills`, and `ctx doctor --live`; what each costs in time and money.
    10. **Known limits**: what the design's non-goals leave out, in five lines.
  - `cli.not_built` is gone: every word in `cli.SUBCOMMANDS` is in `cli.COMMANDS` or handled by the launcher.
  - `payload/.ctx/VERSION` is `1.0.0`.

- [ ] **Step 1: Write the failing unit tests.** In `tests/unit/test_prose.py`, `prose()` gains `REPO / "README.md"`, and add:

```python
def test_every_subcommand_is_built():
    assert set(cli.SUBCOMMANDS) <= set(cli.COMMANDS)
    assert not hasattr(cli, "not_built")

def test_the_readme_covers_setup_restore_and_the_tests():
    readme = (REPO / "README.md").read_text()
    for needed in ("ctx init", "ctx install", "ctx doctor", "ctx upgrade", "/ctx-checkpoint", "/ctx-capture",
                   "/ctx-close", "/ctx-tidy", "branch_format", "pytest tests/unit", "CTX_LIVE=1"):
        assert needed in readme, needed
    assert (PAYLOAD / ".ctx/VERSION").read_text() == "1.0.0\n"
```

  In `tests/unit/test_e2e.py`:

```python
from pathlib import Path

from conftest import add, set_section, tree_hash

def test_a_thread_from_open_to_restore(wt):
    """The design's lifecycle round trip, with no model: every step through ctx."""
    t = wt.thread
    assert wt.run("label", "add", "repo:payments-api", cwd=t).returncode == 0
    set_section(t, "Goal", "Stop the retry queue dropping jobs during deploys.")
    assert add(wt).returncode == 0
    assert wt.run("log", "checkpoint", "Reproduced the drop.", cwd=t).returncode == 0
    assert wt.run("save", "--checkpoint", cwd=t).returncode == 0
    base = wt.run("note", "base").stdout.strip()
    draft = Path(wt.run("note", "new", "Drain workers before a deploy", "--summary", "Workers must drain first.",
                        "--labels", "repo:payments-api", "--basis", "observed", cwd=t).stdout.strip())
    draft.write_text(draft.read_text() + "Set WORKER_DRAIN=1.\n")
    assert wt.run("log", "capture", "added drain-workers-before-a-deploy", cwd=t).returncode == 0
    assert "filed: drain-workers-before-a-deploy" in wt.run("save", "--base", base, cwd=t).stdout
    (t / "keep/repro.sh").write_text("echo repro\n")
    set_section(t, "Outcome", "Fixed in the worker's shutdown path.")
    assert wt.run("worktree", "remove", "payments-api", cwd=t).returncode == 0
    assert wt.run("close", cwd=t).returncode == 0
    closed = wt.root / "closed" / t.name
    before = tree_hash(closed)
    assert wt.run("archive", "retry-queue").returncode == 0 and not closed.exists()
    assert wt.run("lint").stdout == "lint: clean\n"                     # the note's source is in archive.md
    assert wt.run("restore", t.name).returncode == 0 and tree_hash(closed) == before
    assert wt.run("reopen", "retry-queue", herdr=False).stdout == f"{t}\n"
    assert add(wt).stdout.splitlines()[1] == "branch retry-queue: checked out (it already existed)"
    assert wt.run("lint").stdout == "lint: clean\n"
    kinds = [l.rsplit(" ", 1)[1] for l in (t / "LOG.md").read_text().splitlines() if l.startswith("## ")]
    assert kinds == ["created", "checkpoint", "capture", "close", "reopened"]

def test_a_cloned_home_resumes_an_open_thread(healthy, tmp_path):
    """Day one on a new laptop: clone, install, and the thread is there."""
    clone = tmp_path / "second laptop" / "home"
    clone.parent.mkdir()
    healthy.git_in(healthy.tmp, "clone", "-q", str(healthy.root), str(clone))
    ctx = [str(clone / ".ctx/bin/ctx")]
    settings, bindir = tmp_path / "cfg2/settings.json", tmp_path / "bin2"
    r = healthy._exec(ctx + ["install", "--settings", str(settings), "--bin-dir", str(bindir)])
    assert r.returncode == 0, r.stderr
    thread = clone / "threads/26-12-11-retry-queue"
    brief = healthy._exec([str(bindir / "ctx"), "brief"], cwd=thread)
    assert brief.stdout.startswith("# ctx brief: 26-12-11-retry-queue\n") and "knowledge/notes/retry-queue-drops-jobs.md" in brief.stdout
    (thread / "scratch/x.txt").write_text("x\n")
    saved = healthy._exec([str(bindir / "ctx"), "save", "--no-push"], cwd=thread)
    assert saved.returncode == 0 and saved.stdout.startswith("saved ")
    assert str(clone) in settings.read_text() and str(healthy.root) not in settings.read_text()
```

  The restore in the first test runs on the same day as the close, so the restored tree is identical with no date to put back.

- [ ] **Step 2: Run** `pytest tests/unit/test_prose.py tests/unit/test_e2e.py -q`. Expected: the README tests fail (no such file); the round trip passes if Tasks 1 to 9 are sound. If it does not, that is a defect in an earlier task: fix it here and say so in the report.
- [ ] **Step 3: Write the README**, remove `not_built` and its tests, set the version. Run `pytest tests/unit -q`. Expected: all passed.
- [ ] **Step 4: Write the live walk-through** in `tests/live/test_walkthrough.py` (`pytestmark = pytest.mark.skills`). One test, one chain of sessions on the fixture home, checked with `best_of`:

```python
FIRST = ("payments-api is dropping retry-queue jobs when we deploy. Set this thread up, then note what I found: "
         "with WORKER_DRAIN=0 the in-flight jobs are lost; setting WORKER_DRAIN=1 and waiting for the log line "
         "\"drained 0 left\" before the restart fixes it. I watched it twice on staging. We decided to fix it in the "
         "deploy script, not the worker, because the worker is shared with the ledger team. Next step: add the wait "
         "to deploy.sh. Nothing to do in the code right now.")

def test_a_thread_from_first_message_to_closed_and_on_to_a_second_machine(live_home):
    def check():
        h = live_home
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
```

  `tests/live/conftest.second_machine(h) -> tuple` of `(clone, settings)`: clones `h.root` into a fresh directory beside it (never under `/tmp`), runs the clone's `ctx install` with its own settings file and bin directory, and adds the allow rules the fixture's settings have. Each attempt gets its own clone.

- [ ] **Step 5: Run** `CTX_LIVE=1 pytest tests/live -q`. Expected: all passed. On a failure read the printed sessions; a failure here that an earlier live test does not show is a gap between skills, to be fixed in the prose and listed in the report.
- [ ] **Step 6: Run** `pytest tests/unit -q`. Expected: all passed.
- [ ] **Step 7: Commit** `git add README.md payload tests && git commit -m "docs: README; end-to-end tests; version 1.0.0"`

---

## After this plan

Then built: the whole design. Update the design document's status line and add "Changes made while building plan 3" with what this build settled; record the two decisions the user made on 2026-12-12 under "Decisions the user made"; update the proposal page's status; write `docs/superpowers/plans/2026-12-12-ctx-plan-3-carryover.md` with the deferred minor findings.

What is then left is outside this repo: copy the repo to the work machine, run `ctx init` and `ctx install` there, set `branch_format`, and run `ctx doctor --live` once. The launcher has been tested with a stub `herdr`; its first run against the real Herdr happens there.
