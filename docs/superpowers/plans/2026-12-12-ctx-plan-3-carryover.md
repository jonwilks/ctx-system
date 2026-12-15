# Plan 3 (drafts, close, archive, tidy, upgrade, README): what carries over

Plan 3 was built on 2026-12-12 and 2026-12-13 on the branch `build/plan-3-lifecycle`: 10 tasks,
each reviewed, then a whole-branch review and one fix pass. It completes the design (version
1.0.0). This file keeps what the build's working ledger held that later work needs.

## What is left, outside this repo

- Copy the repo to the work machine, run `payload/.ctx/bin/ctx init` and `ctx install` there, set
  `branch_format` in the home's `config.json`, and run `ctx doctor --live` once.
- The launcher has only ever run against a stub `herdr`. Its first run against the real Herdr
  happens on that machine: opening a thread, resuming one, and reopening a closed one.

## Where the build differs from the plan's text

- `filing/.base` records the home commit the first draft was made on. A draft is judged against
  the older of that and `--base`, so a draft left from an interrupted capture cannot overwrite a
  change made since. (The plan judged against `--base` only.)
- An unparseable draft fails with `nothing saved: filing/<slug>.md: <reason>`.
- `ctx save` pushes whatever the remote lacks, also when it had nothing to commit. `ctx archive`
  and `ctx restore` do not push; the tidy skill archives before its save.
- Repo state keeps the line of a repo that has no worktree on this machine; `ctx close` writes
  Repo state too. A line is only ever replaced, never removed.
- `ctx close` returns notices (as a checkpoint does) and rolls back on Ctrl-C.
- `ctx upgrade` commits `CLAUDE.md` as HEAD has it with only the contract replaced, and leaves
  uncommitted standing preferences as they were.
- The help line for `report` is shorter than the plan's, to fit the 120-column cap.
- `/ctx-close`: a clean worktree can be removed whether or not its state was checkpointed; final
  write-ups are kept even when the Outcome repeats them; a conflict with no decision is asked
  about and the thread is not closed until it is decided.
- `/ctx-tidy`: a cold thread that still has a worktree is listed for the user, not proposed for
  archiving; the skill says how such a worktree goes away (reopen, remove, close again).
- Live fixtures: the close and walk-through tests reset the library, and the walk-through removes
  the planted `retry-queue-drain` note, which contradicts its finding.

## Known limits, accepted

- A worktree left in place at a close can be removed through `ctx` only by reopening the thread,
  removing it and closing again. Until then the thread cannot be archived.
- A note edited directly in the library at the user's request (the contract allows it) is not
  protected by the drafts rule: another thread's filed draft of that note can overwrite it, since
  drafts are judged by committed changes only.
- A worktree added with `--branch` and never checkpointed has no line in Repo state. If it is
  removed at a close, a reopened thread's worktree comes back on the `branch_format` name, not
  that branch (the branch itself is kept). Recording the line when a worktree is removed would
  close it.
- A Repo state line is never removed, only replaced, so the brief keeps offering to bring back a
  worktree that was dropped for good.
- A close killed outright (SIGKILL, power loss) mid-commit leaves the thread set aside in
  `.git/ctx-close-*`. Nothing is lost, but it has to be moved back by hand.
- `ctx archive` deletes git-ignored files sitting in a closed thread's `keep/`; no commit holds
  them, so `ctx restore` cannot bring them back.
- A home with a remote that was never pushed does not push on a save with nothing to commit; the
  first save that commits sets the upstream.
- In a home cloned with `--filter`, `ctx restore` and the receipt check may fetch with no time
  limit.
- In single live runs `/ctx-close` dropped a final write-up about one time in three, and one
  capture proposed `UPDATE` where a `CONFLICT` was planted. The tests pass two of three; the user
  sees and approves every proposal.

## Minor findings deferred during the build

None blocks the merge. Pick these up when the code is next touched.

- notes.py and save.py import each other; notes uses save's private `_read`. save.py computes
  `index.pending` twice per save.
- A `refused:` line for a leftover draft names the `--base` given, not the older `filing/.base`
  the check used. A fresh draft can be refused when an older draft is still in `filing/`.
- tests/live/test_capture.py: the commit-subject check cannot catch a direct write into
  `knowledge/notes/`.
- worktree.py: placeholder values are paired with `BRANCH_PLACEHOLDERS` by position; the
  placeholder pattern is written twice (also home.py); no test for the several-remotes refusal
  when the label records no remote. home.py: the string check runs twice.
- A plain file at `<worktrees_root>/<thread>`, or an existing `closed/<dated>`, gives
  `internal error: FileExistsError`.
- cli.py: a bad `--base` is refused before the other refusals of `close` and `save`.
- tests/unit/test_close.py: the failed-commit test does not check `knowledge/`; no test for the
  bad-base refusal; unused `import json`.
- lifecycle.py: `reopen` repeats close's set-aside and put-back steps (the pattern is written four
  times across close, reopen, archive and upgrade); `threads.Closed` and `lifecycle.Closed` share
  a name; `ctx reopen --help` says "no closed thread --help"; no test for a dated name with a
  wrong date or another letter case, or for end of input at the reopen prompt.
- A thread moved into `closed/` by hand and never committed cannot be reopened and shows an empty
  closed date in the prompt.
- lint.py: one `git rev-parse` per receipt under plain `ctx lint`; archive.md is parsed in three
  places. lifecycle.py: only `|` is cleaned from a receipt's outcome (a form feed or U+2028 splits
  the line). `cmd_restore` has no docstring.
- report.py: an unlistable worktrees folder of a closed thread fails the whole report; an idle
  thread with no Goal prints a line ending `| `; no test for the 50% cutoff or the ordering.
- tests/live/harness.py: the "no ctx command" check also matches prose such as "the ctx report
  lists nothing".
- upgrade.py: the last write of the user's `CLAUDE.md` is inside the rollback `try`; when HEAD's
  `CLAUDE.md` lacks markers the error names the working file; a staged preference edit comes out
  unstaged.
- tests/unit/test_e2e.py and test_prose.py: spacing, and a variable named `l`.

## Decisions made during the build

Each was made by the controlling session where the plan was wrong or silent, with the design as
the authority and the user's "keep the system simple" as the tie-breaker.

- Workers were headless `claude -p --agent ctx-implementer|ctx-reviewer` on Opus 5.5 at xhigh.
- Missing test imports and a hard-coded version in the plan's test text were corrected.
- A leftover draft is judged against the commit it was made on (`filing/.base`).
- An unparseable draft's error starts `nothing saved`, so the skills have one recovery step.
- The contract keeps "or when the user asks you to edit a file there".
- Three small items from the close review (notices, Ctrl-C rollback, a drafts-rollback test) were
  carried into the next task instead of a fix round.
- `ctx archive` and `ctx restore` do not push; first the tidy skill was reordered, then, when that
  proved not enough, `ctx save` was made to push whatever the remote lacks.
- `ctx upgrade` preserves uncommitted preferences instead of refusing, because a refusal would
  send the user to run a save.
- The close skill does not close over an undecided conflict.
- Repo state keeps lines for repos with no worktree here (found by the whole-branch review: a
  reopened thread's worktree lost its recorded branch).
- A worktree left at a close gets a sentence in the tidy skill and the README, not a new command.
- Several fixture and assertion details in the plan's live tests were corrected by implementers
  and accepted, each traced to a session that showed the plan's version could not pass.
