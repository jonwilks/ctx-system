# Plan 2 (worktrees, notes, the contract, two skills): what carries over

Plan 2 was built on 2026-12-12 on the branch `build/plan-2-skills`: 7 tasks, each reviewed,
then a whole-branch review and one fix pass. This file keeps what the build's working ledger
held that plan 3 needs. It is input for writing plan 3.

## Notes for plan 3

- **First task: capture drafts its notes inside the thread.** Today `ctx note new` writes straight
  into `knowledge/notes/`, which every thread shares through the home's one working tree. A save or
  checkpoint by another thread while a capture is filing commits the half-written note under that
  thread's subject; the capturing thread's finished note is then refused by `ctx save --base` as
  "changed in another thread" and has to be proposed again. Nothing is lost (the refused version is
  kept at `scratch/<slug>.proposed.md`), but it costs a second approval. The fix the whole-branch
  reviewer recommended: `ctx note new` and the UPDATE path write a draft in the thread, and
  `ctx save --base` moves the drafts into the library under the lock, refusing those whose library
  note changed since the base. `save.conflicts` (save.py) is where today's rule lives.
- **The user's rule (2026-12-12):** day to day the user types only `ctx <name>` and the skills.
  So: `ctx <name>` on a closed thread offers to reopen it (today threads.py raises
  `<name> is closed; use ctx reopen <name>`); archiving happens inside `/ctx-tidy`; restoring is
  asked of an agent, which runs `ctx restore`. The contract already says "Apart from `ctx <name>`,
  which the user types in a shell, you run every `ctx` command yourself."
- Add `/ctx-close` and `/ctx-tidy` to the contract's Skills list and its Knowledge rule.
- `ctx worktree remove` deletes git-ignored files in the worktree (such as `.env`). The close
  proposal must list them before a worktree is removed.
- The pre-commit check judges a note's citations only when the commit touches the note, so a
  commit that deletes a cited kept file passes. Close and cull must check citations before
  dropping a file.
- With no `--branch` and nothing in Repo state, `ctx worktree add` adopts an existing branch named
  after the thread, local or on the remote, including its upstream. If a colleague has a branch
  of that name, a bare `git push` goes to it. Refusing outright would break remove-then-add, since
  remove keeps the branch. Left as a design question for the user.
- `ctx label new` now commits the entry page and `knowledge/INDEX.md` (subject
  `ctx: label <type>:<name>`). The commit is refused, with a notice and exit 0, while another
  label page is uncommitted; the next `ctx save` commits both.
- Live tests: `live_home` is made fresh for each test. Skill tests use `run_skill_session`
  (Sonnet, 30 turns, 2.00 USD); wiring tests use `run_claude` (Haiku). The whole live suite is 14
  tests, about 46 sessions and 2.30 USD a run.
- In the capture live test the planted gotcha was edited into the planted `retry-queue-drain`
  note in every attempt, never added as a new note. The design's test list says "must be added";
  the test accepts either, because updating an existing note first is the filing rule.
- The help-line cap in `tests/unit/test_launcher.py` is 120 columns.

## Where the build differs from the plan's text

- `ctx note new` takes a required `--summary "<one line>"` (refusals: `summary is empty`,
  `summary must be one line`, `summary may not start with [`).
- `ctx label new` commits what it made (not in the plan).
- `ctx save --checkpoint` returns notices (`ctx: Repo state not updated: ...`) when it cannot read a
  worktree or write the section; readable worktrees still get their `code not pushed` line.
- A hand-deleted worktree folder: `ctx worktree add` removes that one stale registration
  (`git worktree remove --force -- <path>`) and adds the worktree again.
- The Repo state section ends at the next heading of any level outside a code fence.
- The live fixture checkout holds `src/retry.py` = `MAX_ATTEMPTS = 3`; the worktree live test
  changes it to 7. The plan's `DRAIN_TIMEOUT = 30` contradicted the planted note.
- Contract wording: a note may be edited when the user asks for it directly; the agent runs
  every `ctx` command itself and never asks the user to run one; replies to the user use plain
  words, not `ctx` commands.
- `/ctx-checkpoint`: the reply names no `ctx` command; a failed save is retried without a second
  log entry. `/ctx-capture`: notes are named by path; after a `refused:` line the agent runs
  `ctx note base` again before proposing that item again.

## Minor findings deferred during the build

None blocks plan 2. Pick these up where plan 3 touches the same code.

- Task 1: notices print only when `ctx worktree add` succeeds, so a "cloned" notice is lost if a
  later step fails.
- Task 1: a checkout with several remotes and none named `origin` is reported as "has no remote".
- Task 2: Repo state lines count toward THREAD.md's 100-line cap; a full file can make the
  pre-commit check refuse a checkpoint after the section is written.
- Task 2: `repostate._fenced` pairs an unclosed code fence with a later closing fence; if
  `## Repo state` sits between them, `write` adds a second heading at the end.
- Task 2: when the brief cannot list a thread's worktrees folder it prints `Worktree: none ...`.
- Task 3: a missing cited thread is reported once per cited file; the test named
  `test_each_citation_is_reported_once` asserts the duplicate.
- Task 6: the handoff live test does not check the checkpoint's own In flight, Open questions and
  Pointers sections.
- Fix pass: `ctx worktree add` on an existing worktree now reads THREAD.md for the label step, so
  a damaged THREAD.md makes it fail.
- Fix pass: the capture skill passes the note's title, summary and log text on the command line,
  so a backtick or `$` in them is expanded by the shell or raises a permission prompt.

## Decisions made during the build

Each was made by the controlling session where the plan was wrong or silent, with the design as
the authority.

- Workers were headless `claude -p --agent ctx-implementer|ctx-reviewer` on Opus 5.5 at xhigh, as
  in plan 1.
- `test_repostate.py` imports `add` from conftest as well as `set_section` (a missing import in
  the plan).
- `worktree.states` skips a directory with no `.git` entry and raises for one git cannot read.
- A stale worktree registration is cleaned up before an add; first with `git worktree prune`,
  then narrowed to this thread's path only, then to `git worktree remove --force -- <path>`.
- `ctx label new` commits its page and the index, because a thread labelled straight after it
  could not be committed at session end.
- `ctx worktree add` returns to any branch Repo state records, pushed or local, where the design
  said "pushed".
- `SaveResult.notices` was added so a checkpoint that cannot record Repo state says so.
- The help-line cap went from 100 to 120 columns, because the plan's own help text is 101.
- The Task 4 review's Important finding (two threads filing at once) was parked: the code does
  what the design says, and the fix is a redesign that opens plan 3. My first estimate of how
  rarely it happens was too low; the whole-branch review showed any overlapping save triggers it.
- The contract bullet that lets the agent edit a note at the user's direct request was accepted;
  without it Haiku refused the user outright.
- The live fixture's self-contradiction was a plan defect and was fixed in the fixture.
- The checkpoint skill and the contract gained the "never ask the user to run a `ctx` command"
  wording after a live reply said "run `ctx worktree add ...`".
- `reset_library` in the queued-fact live test was accepted: attempts share one home. My
  pre-flight ruling that the wiring tests share that home was wrong; `live_home` is per test.
- `ctx note new` takes `--summary`, so an unfilled note never sits in the shared library where it
  fails other threads' saves.
