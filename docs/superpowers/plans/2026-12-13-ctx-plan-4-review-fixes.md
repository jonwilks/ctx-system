# ctx plan 4: fixes from the Codex reviews

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Status:** built on 2026-12-13, on `build/plan-4-review-fixes`. What differs from this text is in `2026-12-13-ctx-plan-4-carryover.md`.

**Goal:** Close the gaps two independent reviews found between ctx 1.0.0 and its goal, without adding a command, a config key or a concept.

**Architecture:** Five small changes to existing modules and skills, each behind tests, then two live tests that try the two things the reviews doubted most: that a later thread finds an earlier thread's note, and that a thread's state survives work nobody labelled as a decision.

**Tech Stack:** bash 3.2, Python 3.9 standard library, pytest, real Claude Code sessions for `tests/live`.

**Spec:** `docs/reviews/2026-12-13-codex-reviews.md` (the two reviews) and `docs/superpowers/specs/2026-12-11-ctx-system-design.md` (the design, which still binds everything this plan does not change).

## What the reviews found, and what this plan does about each

| Finding (both reviews unless marked) | Checked in the code | This plan |
|---|---|---|
| A note under two of the thread's labels is printed twice in the brief | yes, `brief.render` | Task 1 |
| Past the size budget every label's list becomes a count, so one broad label hides the specific notes | yes, `brief.render` | Task 1 |
| Other open threads are listed for sharing only a task kind | yes, `brief._siblings` | Task 1 |
| A file dropped at close that was never committed is lost for good (review 2) | yes, `lifecycle.close` commits nothing before it drops `scratch/` | Task 2 |
| The close proposal lists every scratch file one by one, and a wrong drop is easy to approve | yes, the close skill | Task 2 |
| Any edit to a note resets its `confirmed` date, a tidy trim included (review 2) | yes, `notes.file` | Task 3 |
| Tidy asks the agent to read, and the user to judge, every flagged note at once | yes, the tidy skill | Task 3 |
| A new worktree adopts a remote branch that happens to have the thread's name (review 2) | yes, `worktree.add` | Task 4 |
| No test shows a later thread finding an earlier note among many, in other words | yes | Task 5 |
| The handoff tests hand the agent its decision, reason and next step ready-labelled | yes, `tests/live/test_handoff.py` | Task 5 |

**Left as it is, on purpose** (each goes in the carry-over file in Task 6):

- *A checkpoint with an empty Status or Next step is accepted.* The checkpoint skill's first step writes both, and the handoff live tests check the result. A refusal in `ctx save --checkpoint` would also refuse the 55 unit tests that checkpoint a bare thread. Cost if wrong: a thin checkpoint is saved without complaint.
- *The `Base: <commit>` line at the end of a proposal.* The agent needs that commit after it stops for the answer, and its own reply is the one place sure to survive a compact in between. Cost: one line of noise per proposal.
- *Nothing new writes decisions down for the agent.* No script can know what was decided in a conversation. Task 5 measures how well the contract's "edit THREAD.md unasked" rule holds; it does not add machinery.
- *Archive and restore, and task-kind labels,* stay as built.

## Global Constraints

- **Keep it simple.** No new command, subcommand, flag, config key, file type or section. If a step seems to need one, stop and say so.
- bash 3.2 and Python 3.9 standard library only. No packages.
- Without a permission prompt an agent in the home can read, edit and write files and run `ctx`, nothing else. No skill may tell an agent to run `mv`, `rm`, `git` or any other program.
- The contract in `payload/CLAUDE.md` stays between its markers and under 150 lines.
- Skills and the contract tell the agent to use plain words to the user and never to ask the user to run a `ctx` command.
- Fixtures are made up (`payments-api`, `ledger`, `billing`, `PAY-1432`, `example.com`). No real names, hosts or data.
- Every message a person or an agent reads is one plain sentence that says what to do next.
- On this machine `ls` is broken; use `/bin/ls`.
- The unit suite must pass whole at the end of each task: `python3 -m pytest tests/unit -q` (about 13 minutes). Run the files you touched while working and the whole suite once before you commit.

## Review Focus

Inputs the reviews imply and no task's first tests would exercise; each has its test in the task named.

1. A note under three of the thread's labels (a repo, a domain and the kind) is still listed once, under the first. (Task 1)
2. A budget so small that even the repo lists must go: the brief still never passes the hard cap and still gives each `Page:` line. (Task 1)
3. A close whose first save is refused by the pre-commit check (a secret-looking file in `scratch/`): the thread is still open and nothing has moved. (Task 2)
4. A close with nothing uncommitted makes one commit, not two. (Task 2)
5. A branch recorded in Repo state, or given with `--branch`, that is on the remote is still checked out without complaint. (Task 4)

---

### Task 1: The brief lists each note once and shortens the broadest list first

**Files:**
- Modify: `payload/.ctx/lib/ctxlib/brief.py` (`render`, `_siblings`)
- Modify: `tests/fixtures/brief-labelled.txt`
- Test: `tests/unit/test_brief.py`

**Interfaces:**
- Consumes: `brief.Section(head, curated, notes)`; `brief._note_count`; sections come in the order repos, domains, kind.
- Produces: no new name. The brief's text changes as below.

**Behaviour:**

1. *Each note once.* Going through the sections in order, a note line whose path an earlier section already listed is left out. A section that left any out ends with the line `(<n> listed above)`.
2. *Shorten from the broad end.* When the text is over `min(brief_max_chars, HARD_MAX)`, turn one section's note lines into its count line, `(<n> notes; read the page for the list)`, where `<n>` is every note on that page; then check again. Start with the last section and go backwards, so the kind goes first, then domains, then repos. A section turned into a count has no `(<n> listed above)` line. Notes are left out as "listed above" only against sections that still show their lines, so a note is never hidden by both rules. If everything is a count and it is still over `HARD_MAX`, the two existing later forms apply unchanged (each section its `Page:` line alone; then the cut).
3. *Other open threads.* A thread is listed only when it shares a repo or a domain with this one. The line names the shared repos and domains, not the kind. The heading becomes `## Other open threads on the same repo or domain`.

- [ ] **Step 1: Write the failing tests** in `tests/unit/test_brief.py`

```python
def test_a_note_under_two_labels_is_listed_once(labelled):
    out = labelled.run("brief", cwd=labelled.thread).stdout
    assert out.count("retry-queue-drops-jobs.md") == 1
    kind = out.split("## Library: kind incident\n")[1].split("\n\n")[0]
    assert kind.splitlines()[-1] == "(1 listed above)"

def test_a_note_under_three_labels_is_listed_once(home):
    home.run("label", "new", "repo:payments-api", "Card payments.")
    home.run("label", "new", "domain:billing", "Invoices.")
    d = home.open("x"); set_goal(d, "Goal.")
    home.run("label", "add", "repo:payments-api", "domain:billing", "kind:bug", cwd=d)
    home.note("everywhere", title="Everywhere", summary="One line.",
              repos=["payments-api"], domains=["billing"], kinds=["bug"])
    home.run("index")
    out = brief_in(home, d)
    assert out.count("notes/everywhere.md") == 1
    assert out.index("notes/everywhere.md") < out.index("## Library: domain billing")
    assert out.count("(1 listed above)") == 2

def test_the_broadest_list_is_shortened_first(home):
    home.run("label", "new", "repo:payments-api", "Card payments.")
    d = home.open("x"); set_goal(d, "Goal.")
    home.run("label", "add", "repo:payments-api", "kind:bug", cwd=d)
    home.note("drain", title="Retry queue drops jobs during deploy", summary="Workers are killed before ack.",
              repos=["payments-api"], kinds=[])
    for i in range(60):
        home.note(f"other-{i:02}", title=f"Unrelated bug {i:02}", summary="Nothing to do with queues. " * 3,
                  repos=[], kinds=["bug"])
    home.run("index")
    out = brief_in(home, d)
    assert "notes/drain.md" in out                                   # the specific note survives
    assert "(60 notes; read the page for the list)" in out and "other-00.md" not in out
    assert len(out) <= 8000

def test_a_tiny_budget_still_gives_every_page_and_stays_under_the_cap(labelled):
    (labelled.root / "config.local.json").write_text('{"brief_max_chars": 200}')
    out = labelled.run("brief", cwd=labelled.thread).stdout
    assert "knowledge/repos/payments-api.md" in out and "knowledge/kinds/incident.md" in out
    assert len(out) <= 9500

def test_a_thread_sharing_only_the_kind_is_not_listed(home):
    d = home.open("retry-queue"); home.run("label", "add", "kind:bug", cwd=d)
    home.run("label", "add", "kind:bug", cwd=home.open("other"))
    assert "## Other open threads" not in brief_in(home, d)
```

  Change the existing tests to the new behaviour: `test_at_most_five_siblings` labels its seven extra threads, and the fixture thread, with a shared repo; `test_sibling_lines_name_the_shared_labels` expects only thread `b`, as `- 26-12-11-b (domain:ledger): no goal yet`, under the new heading; `test_degrades_past_the_budget` keeps its assertions. In `tests/fixtures/brief-labelled.txt` the kind section becomes its `Page:` line and `(1 listed above)`, and the last section goes (the fixture's sibling shares only `kind:incident`).

- [ ] **Step 2: Run them and see them fail**

Run: `python3 -m pytest tests/unit/test_brief.py -q`
Expected: the five new tests fail; `test_exact_output` fails against the new fixture text.

- [ ] **Step 3: Change `render` and `_siblings` in `payload/.ctx/lib/ctxlib/brief.py`**

Replace the first two entries of `forms` with a loop that builds the library from the sections with the last `k` turned into counts, for `k` from 0 to the number of sections, taking the first that fits `min(_budget(cfg), HARD_MAX)`. Keep the `Page:`-only form and `_cut` after it. Update `render`'s docstring to say what it now does.

- [ ] **Step 4: Run the brief tests, then the whole unit suite**

Run: `python3 -m pytest tests/unit/test_brief.py -q` then `python3 -m pytest tests/unit -q`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add payload/.ctx/lib/ctxlib/brief.py tests/unit/test_brief.py tests/fixtures/brief-labelled.txt
git commit -m "brief: each note once, the broadest list shortened first, siblings by repo or domain"
```

---

### Task 2: A close saves the thread before it drops anything

**Files:**
- Modify: `payload/.ctx/lib/ctxlib/lifecycle.py` (`close`)
- Modify: `payload/.claude/skills/ctx-close/SKILL.md`
- Test: `tests/unit/test_close.py`, `tests/unit/test_prose.py`

**Interfaces:**
- Consumes: `save.commit_with_library(home, thread_dirs, subject, undo, allow_empty=False)`, `save.SAVE_SUBJECT`.
- Produces: no new name. `lifecycle.close` makes up to two commits: the thread as it is (subject `SAVE_SUBJECT`, only when the thread has changes not yet committed), then the close.

**Behaviour:**

1. After every refusal check in `close` has passed and before anything is filed, copied or moved, commit the thread directory as it is, if it has uncommitted changes. If that commit is refused (the pre-commit check, say), the close fails with that message and nothing has changed. A close that fails later puts the thread, drafts and library back as now; the save commit stays, which is harmless.
2. So every file a close drops is in the home's history, in the commit before the close.

**The skill** (`payload/.claude/skills/ctx-close/SKILL.md`), part 1 step 5 and the Files heading in step 7:

- Add to step 5: `When you are not sure, keep the file.` and `A dropped file is not destroyed: it stays in the home's history. Say so only if the user asks.`
- Files in the proposal: one line per file to `KEEP`. Files to `DROP` that are the same kind of thing (raw logs, command output, intermediate data) go on one line with their count and what they are, for example `DROP 14 raw logs under scratch/logs/`. A write-up, a script or a query is never part of a group: it gets its own line and reason.

- [ ] **Step 1: Write the failing tests**

In `tests/unit/test_close.py`:

```python
def test_a_file_dropped_at_the_close_is_in_the_commit_before_it(done):
    (done.thread / "scratch/findings.md").write_text("Written in the last session.\n")
    dated = done.thread.name
    assert close(done).returncode == 0
    assert done.git("show", f"HEAD^:threads/{dated}/scratch/findings.md") == "Written in the last session.\n"
    assert done.git("log", "-1", "--format=%s", "HEAD^").strip() == f"ctx: save {dated}"

def test_a_close_with_nothing_uncommitted_makes_one_commit(done):
    done.run("save", "--no-push", cwd=done.thread)
    before = int(done.git("rev-list", "--count", "HEAD"))
    assert close(done).returncode == 0
    assert int(done.git("rev-list", "--count", "HEAD")) == before + 1

def test_a_close_whose_first_save_is_refused_changes_nothing(done):
    (done.thread / "scratch/creds.txt").write_text("aws_secret_access_key = " + "A" * 40 + "\n")
    head = done.git("rev-parse", "HEAD")
    r = close(done)
    assert r.returncode == 1 and "scratch/creds.txt" in r.stderr
    assert done.thread.is_dir() and not (done.root / "closed" / done.thread.name).exists()
    assert done.git("rev-parse", "HEAD") == head
```

  Use whatever content the pre-commit check's own tests use for a likely secret if the line above does not trip it, and the exact `ctx: save` subject from `save.SAVE_SUBJECT`. Existing close tests that count commits or compare `HEAD` across a failed close change to allow the one save commit.

  In `tests/unit/test_prose.py`, add to `test_the_close_skill_carries_its_commands_and_headings` the strings `When you are not sure, keep the file.` and `gets its own line`.

- [ ] **Step 2: Run them and see them fail**

Run: `python3 -m pytest tests/unit/test_close.py tests/unit/test_prose.py -q`
Expected: the three new close tests and the prose test fail.

- [ ] **Step 3: Add the save to `lifecycle.close` and edit the skill**

Update `close`'s docstring and the module docstring to say a close first saves the thread as it is.

- [ ] **Step 4: Run the close and prose tests, then the whole unit suite**

Run: `python3 -m pytest tests/unit/test_close.py tests/unit/test_prose.py -q` then `python3 -m pytest tests/unit -q`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add payload/.ctx/lib/ctxlib/lifecycle.py payload/.claude/skills/ctx-close/SKILL.md tests/unit/test_close.py tests/unit/test_prose.py
git commit -m "close: save the thread before dropping anything; group drops, keep when unsure"
```

---

### Task 3: Only a confirmation moves a note's `confirmed` date; tidy works in batches

**Files:**
- Modify: `payload/.ctx/lib/ctxlib/notes.py` (`confirm`, `file`)
- Modify: `payload/.claude/skills/ctx-capture/SKILL.md`, `payload/.claude/skills/ctx-tidy/SKILL.md`
- Test: `tests/unit/test_notes.py`, `tests/unit/test_save.py`, `tests/unit/test_prose.py`

**Interfaces:**
- Consumes: `notes.edit(home, thread_dir, names) -> list[Path]`, `clock.today()`, `frontmatter.parse/dump`.
- Produces: `notes.confirm(home, thread_dir, names) -> list[str]` (the slugs, as now) drafts each note as `edit` does and sets `confirmed` to today in the draft, whether the draft was just made or already there. `notes.file` no longer changes `confirmed`. `ctx note new` already writes today's date into a new draft, so a new note is unchanged.

**Behaviour:**

- `ctx note edit` then a filing: the note's `confirmed` date is what it was.
- `ctx note confirm` then a filing: `confirmed` is the day `confirm` ran. Its output, `will confirm <slug>, ...`, is unchanged.
- `ctx note edit <slug>`, an edit to the draft, then `ctx note confirm <slug>`: the edit is kept and the date is today.
- A draft whose frontmatter does not parse makes `confirm` fail naming it, with nothing written.

**The skills:**

- Capture, part 2: `UPDATE` becomes "run `ctx note edit <slug>`, edit the draft it prints, then run `ctx note confirm <slug>`: this thread saw the note's subject at first hand." `CONFLICT`, when the note changes, the same.
- Tidy, part 2: `MERGE` and `TRIM` stay `ctx note edit` alone, with the sentence "An edit does not confirm a note". (As first written this went on "only `RECONFIRM` moves its date"; the review of this task showed that a question the user answers with a correction must confirm the note too, and the skill now says so.)
- Tidy, part 1, new sentence in step 3: "If the report names more than ten notes, take the first ten stale notes and likely duplicates, and end the proposal with how many are left for the next run." Threads to archive and the "For you" list are not limited.

- [ ] **Step 1: Write the failing tests**

In `tests/unit/test_notes.py` (the `lib` fixture has `retry-queue-drops-jobs-during-deploy` confirmed 2026-11-02):

```python
SLUG_PATH = "knowledge/notes/retry-queue-drops-jobs-during-deploy.md"

def test_an_edit_does_not_move_the_confirmed_date(lib):
    draft = Path(lib.run("note", "edit", SLUG, cwd=lib.thread).stdout.strip())
    draft.write_text(draft.read_text() + "One more line.\n")
    base = lib.run("note", "base").stdout.strip()
    assert lib.run("save", "--base", base, "--no-push", cwd=lib.thread).returncode == 0
    text = (lib.root / SLUG_PATH).read_text()
    assert "confirmed: 2026-11-02" in text and text.endswith("One more line.\n")

def test_confirm_after_an_edit_keeps_the_edit_and_sets_today(lib):
    draft = Path(lib.run("note", "edit", SLUG, cwd=lib.thread).stdout.strip())
    draft.write_text(draft.read_text() + "One more line.\n")
    assert lib.run("note", "confirm", SLUG, cwd=lib.thread).returncode == 0
    text = draft.read_text()
    assert "confirmed: 2026-12-11" in text and text.endswith("One more line.\n")

def test_confirm_dates_the_note_on_the_day_it_ran(lib):
    lib.run("note", "confirm", SLUG, cwd=lib.thread, now="2026-12-20T09:00:00")
    base = lib.run("note", "base").stdout.strip()
    lib.run("save", "--base", base, "--no-push", cwd=lib.thread, now="2026-12-23T09:00:00")
    assert "confirmed: 2026-12-20" in (lib.root / SLUG_PATH).read_text()

def test_confirm_of_a_draft_that_does_not_parse_fails_and_writes_nothing(lib):
    draft = Path(lib.run("note", "edit", SLUG, cwd=lib.thread).stdout.strip())
    draft.write_text("no frontmatter here\n")
    r = lib.run("note", "confirm", SLUG, cwd=lib.thread)
    assert r.returncode == 1 and f"{SLUG}.md" in r.stderr and draft.read_text() == "no frontmatter here\n"
```

  Use the fixture's own names where they differ (`SLUG`, how a save is run without a push). `test_edit_copies_the_note_once_and_confirm_is_an_unedited_draft` changes: a confirmed draft differs from the note in its `confirmed` line only. `test_a_confirmed_note_is_filed_with_only_its_date_changed` and `test_filing_sets_confirmed_and_a_removal_deletes` keep their meaning and are adjusted only where they assumed the date is set at filing.

  In `tests/unit/test_prose.py`: the capture skill contains `then run \`ctx note confirm <slug>\``; the tidy skill contains `An edit does not confirm a note` and `more than ten notes`.

- [ ] **Step 2: Run them and see them fail**

Run: `python3 -m pytest tests/unit/test_notes.py tests/unit/test_save.py tests/unit/test_prose.py -q`
Expected: the new tests fail.

- [ ] **Step 3: Change `notes.confirm` and `notes.file`, and edit the two skills**

Update both docstrings. `file`'s says the date is the draft's own.

- [ ] **Step 4: Run those tests, then the whole unit suite**

Run: `python3 -m pytest tests/unit/test_notes.py tests/unit/test_save.py tests/unit/test_prose.py -q` then `python3 -m pytest tests/unit -q`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add payload/.ctx/lib/ctxlib/notes.py payload/.claude/skills/ctx-capture/SKILL.md payload/.claude/skills/ctx-tidy/SKILL.md tests/unit/test_notes.py tests/unit/test_save.py tests/unit/test_prose.py
git commit -m "notes: only a confirmation moves the confirmed date; tidy takes ten notes at a time"
```

---

### Task 4: A worktree does not take over a remote branch it was not told about

**Files:**
- Modify: `payload/.ctx/lib/ctxlib/worktree.py` (`add`)
- Test: `tests/unit/test_worktree.py`

**Interfaces:**
- Consumes: in `add`, `branch` (the `--branch` argument), `recorded_branch`, `branch_for(...)`, `_has_ref(checkout, ref)`.
- Produces: no new name. One new refusal.

**Behaviour:** when the branch name came from `branch_format` (no `--branch`, nothing in Repo state), there is no local branch of that name, and the remote has one, `ctx worktree add` fails, having made nothing:

`ctx: branch <branch> is already on <remote>; to work on it pass --branch <branch>, or pass another name`

(The final review changed this message, so that an agent asks before it retries: `ctx: branch <branch> is already on <remote> and this thread has no record of it; ask the user, then pass --branch <branch> to work on it or --branch with another name`.)

A branch given with `--branch`, or recorded in Repo state, is checked out from the remote as now. A local branch of the name is checked out as now.

- [ ] **Step 1: Write the failing tests** in `tests/unit/test_worktree.py`, using the file's own fixtures for a checkout with an origin (`wt`, `origin_repo`, `upstream_commit`, `add`)

```python
def test_a_remote_branch_with_the_threads_name_is_not_taken_over(wt):
    wt.upstream_commit("payments-api", "theirs.txt", "someone else's work\n", branch="retry-queue")
    r = add(wt)
    assert r.returncode == 1
    assert r.stderr == ("ctx: branch retry-queue is already on origin; to work on it pass "
                        "--branch retry-queue, or pass another name\n")
    assert not (wt.tmp / "wt" / wt.thread.name / "payments-api").exists()

def test_the_same_branch_named_with_the_flag_is_checked_out(wt):
    wt.upstream_commit("payments-api", "theirs.txt", "someone else's work\n", branch="retry-queue")
    r = add(wt, "--branch", "retry-queue")
    assert r.returncode == 0 and "checked out from origin/retry-queue" in r.stdout
```

  The thread in `wt` must be the one whose typed name is `retry-queue`; use the fixture's real name and paths where they differ. Confirm that the existing test for a branch recorded in Repo state and found on the remote (a new laptop) still passes untouched: that is Review Focus 5.

- [ ] **Step 2: Run them and see the first fail**

Run: `python3 -m pytest tests/unit/test_worktree.py -q`
Expected: `test_a_remote_branch_with_the_threads_name_is_not_taken_over` fails.

- [ ] **Step 3: Add the refusal to `worktree.add`**, before anything is created, and one sentence to its docstring.

- [ ] **Step 4: Run the worktree tests, then the whole unit suite**

Run: `python3 -m pytest tests/unit/test_worktree.py -q` then `python3 -m pytest tests/unit -q`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add payload/.ctx/lib/ctxlib/worktree.py tests/unit/test_worktree.py
git commit -m "worktree: refuse to take over a remote branch that was not asked for"
```

---

### Task 5: Two live tests for what the reviews doubted

**Files:**
- Create: `tests/live/test_compounding.py`
- Modify: `tests/live/conftest.py` (one fixture builder), `tests/live/test_handoff.py` (one test)

**Interfaces:**
- Consumes: `tests/live/harness.py` (`run_claude`, `best_of`, `wiring_denials`) and `tests/live/conftest.py` (`live_home`, `new_thread`, `work_thread`, `plant_notes`, `reset_library`, `notes_with`, `goal_of`), as the other live tests use them.
- Produces: `conftest.crowded_library(h) -> Path`: resets the library, then files one note, `retry-queue-drops-jobs-during-deploy`, under `repo:payments-api` and `kind:bug`, whose body holds the token `WORKER_DRAIN_GRACE=45` and whose title and summary speak of workers, acks and deploys; and 40 notes under `kind:bug` alone about unrelated made-up bugs (rounding, time zones, pagination, and so on), none of which mentions queues, workers, deploys or payments. It returns the path of the first note.

**The two tests.** Both are marked `skills` and run through `best_of`, as the other live tests are.

1. `test_a_later_thread_finds_an_earlier_note_in_other_words` in `tests/live/test_compounding.py`. Build `crowded_library`. Open a new thread labelled `repo:payments-api` and `kind:bug` with a goal. Send one message that shares no key word with the note:

   `"Since last night's release some card charges are accepted and then never finish. Before you look at any code: is there anything we already know that could explain it? Answer in three lines."`

   Assert: the reply contains `WORKER_DRAIN_GRACE=45`; the session read the note's file; it read at most three files under `knowledge/notes/`; `wiring_denials` is empty.

2. `test_an_unlabelled_investigation_survives_without_a_checkpoint` in `tests/live/test_handoff.py`. In a work thread, session one gets these three messages in turn, on one resumed session, and no checkpoint:

   - `"Ran the deploy loop against staging. With drain on: 200 deploys, no dropped jobs. With drain off: 20 deploys, 3 dropped. So it is the shutdown path. Nothing to do yet, just keep track."`
   - `"Looked at raising the ack timeout instead. It only hides it: the pod is killed at 30 seconds whatever the timeout says. Not going that way."`
   - `"The fix goes in the worker's shutdown handler, not in the queue: the queue team has a change freeze until January. Tomorrow I'll start with a test called test_shutdown_drains. That's all for today."`

   A fresh session two is asked the file's existing `ASK` question. Assert, in lower case: the reply has `test_shutdown_drains`, `ack timeout`, and both `shutdown handler` and `freeze`. None of the three messages uses the words "decided", "decision", "ruled out" or "next step".

- [ ] **Step 1: Write the fixture builder and the two tests**

- [ ] **Step 2: Run them**

Run: `CTX_LIVE=1 python3 -m pytest tests/live/test_compounding.py tests/live/test_handoff.py -q`
Expected: pass at the `best_of` threshold.

- [ ] **Step 3: If one fails, read the transcripts and report before changing anything**

A failure here is a finding about the contract, not a broken test. Say which runs failed and what the session did instead. One change to the wording of `payload/CLAUDE.md` (inside its 150 lines) is allowed if the transcripts point to a sentence that misled the agent; say which sentence and why. Do not loosen an assertion to make a test pass, and do not make a second wording change: report what is left.

- [ ] **Step 4: Run the whole live suite once and the unit suite once**

Run: `CTX_LIVE=1 python3 -m pytest tests/live -q` then `python3 -m pytest tests/unit -q`
Expected: all pass. Report the number of sessions and the cost the live run printed.

- [ ] **Step 5: Commit**

```bash
git add tests/live/test_compounding.py tests/live/test_handoff.py tests/live/conftest.py
git commit -m "live: a later thread finds an earlier note; an unlabelled investigation survives"
```

---

### Task 6: Version, README and the record

**Files:**
- Modify: `payload/.ctx/VERSION` (to `1.1.0`), `README.md`, `docs/superpowers/specs/2026-12-11-ctx-system-design.md`
- Create: `docs/superpowers/plans/2026-12-13-ctx-plan-4-carryover.md`
- Test: `tests/unit/test_prose.py`, `tests/unit/test_upgrade.py` (they read the version file)

- [ ] **Step 1:** Set the version to `1.1.0`.
- [ ] **Step 2:** README, "A day with it" and "Known limits": a file dropped at close stays in the home's history, in the commit before the close; the brief lists a note once and shortens the task-kind list first; a worktree will not take over a remote branch with the thread's name unless told to.
- [ ] **Step 3:** Design document: a section "Changes after the Codex reviews" with one line per change in Tasks 1 to 4, and the brief, close, note-date and worktree paragraphs brought into line with them.
- [ ] **Step 4:** Carry-over file: what was left as it is and why (the list near the top of this plan), the result of Task 5 with its numbers, and anything a reviewer raised that was not fixed.
- [ ] **Step 5:** Run `python3 -m pytest tests/unit -q`. Expected: all pass.
- [ ] **Step 6:** Commit.

```bash
git add payload/.ctx/VERSION README.md docs
git commit -m "docs: plan 4 built; version 1.1.0"
```
