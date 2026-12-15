# ctx plan 4: carry-over notes

Plan 4 answered the two Codex reviews of version 1.0.0
(`docs/reviews/2026-12-13-codex-reviews.md`). It was built on 2026-12-13 on
`build/plan-4-review-fixes` and makes version 1.1.0. This file records what
the plan left alone, where the build differs from the plan, and what is still
open.

## What the two new live tests showed

- **A later thread finds an earlier note.** Forty unrelated notes under
  `kind:bug`, one relevant note under `repo:payments-api` and `kind:bug`, and
  a first message that shares no key word with it. The brief showed the kind
  section as a count and the one note under the repo. The agent read that one
  note and no other, and gave its token. Passed 2 of 2, twice.
- **An unlabelled investigation survives without a checkpoint.** Three
  messages that never say "decided", "ruled out" or "next step". The agent
  edited `THREAD.md` after each one, unasked. A fresh session gave the next
  step, the rejected idea and the decision with its reason, reading nothing.
  Passed 2 of 2.
- The contract (`payload/CLAUDE.md`) was not changed.
- Whole live suite: 19 tests, 80 sessions, $5.56, none failed. That run was
  at commit `67a14f6`. The first test's counting of notes read was then
  tightened (`7ebd925`) and only that test was run again (2 of 2). The final
  review's fixes changed skill wording and one `ctx` message after that; see
  "Verification at the end" below for what was run on the final code.

Two runs each is a small sample. The reviews' main doubt, that an agent in a
long, messy, real session keeps `THREAD.md` current, is answered for a short
scripted case only. Real use on the work machine is the next evidence.

## Left as it is, on purpose

- **A checkpoint with an empty Status or Next step is accepted.** The
  checkpoint skill's first step writes both and the handoff live tests check
  the result. A refusal in `ctx save --checkpoint` would also refuse the 55
  unit tests that checkpoint a bare thread. Cost: a thin checkpoint is saved
  without complaint.
- **The `Base: <commit>` line stays at the end of a proposal.** The agent
  needs that commit after it stops for the answer, and its own reply is the
  one place sure to survive a compact in between. Cost: one line of noise.
- **Nothing new writes decisions down for the agent.** No script can know what
  was decided in a conversation. Overnight without a checkpoint, what the
  agent did not write is gone.
- **Archive and restore** stay as built, though review 2 finds them elaborate
  for a personal library.
- **Task-kind labels** stay. They were already optional; the brief now treats
  them as the least specific label.
- **Tidy's edits can still be wrong.** The date fix stops an edit from looking
  like a check; it does not check the edit.

Suggestions in the reviews that were not taken up, each with the reason:

- **Flag code that moved while `THREAD.md` did not.** The brief already says
  when a worktree moved since the checkpoint and which thread files changed,
  and the contract tells the agent to tell the user before acting on it. One
  more line would not recover what was not written.
- **Show a pending correction when the wrong note comes up again.** A
  correction waits in its thread's To capture until a capture files it; other
  threads do not see it. Showing it would mean scanning every open thread for
  each brief. Cost: a note found wrong stays as it is for other threads until
  that capture.
- **A separate place for sensitive raw material.** The home's `.gitignore`
  already keeps `.env`, keys and dumps out of git, the pre-commit check stops
  likely secrets and large files, and a home with no remote never leaves the
  machine. Which remote the home gets is decided at install.
- **Check that edits to `THREAD.md` are visible right after a `/clear`.** The
  wiring proof showed the file reloads after a clear, with a fixed marker;
  the handoff tests use fresh sessions. To be watched on the first real use.
- **A run against the real Herdr.** Outside this repo: the first `ctx <name>`
  on the work machine.

## Where the build differs from the plan

- **Task 1.** The form with every list as a count is checked against the hard
  cap (9,500 characters), not the configured budget, as the plan's own
  behaviour text says and an existing test needs.
- **Task 2.** The save before the close commits the library with the thread,
  as every plain save does. So a note written straight into `knowledge/notes/`
  and never committed, citing a `keep/` file that only `--keep` would create,
  is refused at the close; `ctx save` already refused it. The close skill
  files such a note as a draft, which works.
- **Task 3.** The plan said only `RECONFIRM` moves a note's date. A question
  the user answers with a correction must move it too, or every later tidy
  asks again. The skill now says: a merge or a trim leaves the date alone; a
  reconfirmation or an answered question moves it. A failed `ctx note confirm`
  says what to do next.
- **Task 4.** If the main checkout was missing, it is cloned before the
  refusal and stays cloned.
- **Task 5.** Before each attempt, earlier attempts' threads are closed and
  archived through `ctx`, so no attempt can read an earlier one's answer.
- **After the final review.** The worktree refusal's message tells the agent
  to ask the user before it passes `--branch`; the plan's wording let it
  retry on its own. Tidy's step opens with the ten-note limit, and a note it
  leaves as it is does not use up a place in the ten.

## Known limits

- **A file in `scratch/` that is over the size cap, or looks like a secret,
  now stops the close** as it already stopped every save. The agent cannot
  delete it without a prompt; it can replace its content.
- **Files git ignores** (`.env`, `*.pem`, `*.key`, `*.dump`, `*.sql.gz`) are
  never saved, so a close drops them with no copy.
- **A failed close can leave one save commit behind.** The thread, its drafts,
  `closed/` and the library are as they were.
- **The worktree refusal cannot tell the thread's own branch from someone
  else's.** It also fires for the thread's own pushed branch when Repo state
  never recorded it: on a new laptop before any checkpoint, or after a
  worktree was added and removed without one. The agent then asks the user
  once.
- **A tidy that leaves many notes reads more than ten.** If every flagged
  note is left, it reads the whole list, as before the limit.
- **An item the user declines or cannot answer still takes a place in the
  next tidy's ten.** Its date does not move, so the report lists it first
  again.
- **When the close commit itself is refused, the message starts
  `nothing saved:`** although the save before the close has been committed
  and stays.
- **The notes-read counter in the live test** misses a few shapes of bulk
  read: `$(find ...)`, `find -exec cat`, a pipe into `xargs`, brace patterns,
  and a `cd` carried from one command to the next.

## Deferred minor findings

Recorded by the task reviews and not fixed unless the final review asked:

- Task 1: no test for a counted section that shares a note with a shown one;
  the tiny-budget test does not assert that the repo's note line is gone.
- Task 2: the refused-first-save test does not assert that nothing stays
  staged; the rewritten citation test no longer reaches the close's own
  kept-file check.
- Task 3: `notes.confirm` repeats `edit`'s lookup; no test confirms a note
  that has a removal marker and no draft.
- Task 4: no test for the clone-then-refuse case.
- Final review: the notes-read counter's own check calls no model but runs
  only with `CTX_LIVE=1`.
- Task 5: a leftover draft or worktree from one attempt would fail the next
  attempt's clean-up.

## Verification at the end

On the final code (commit `ed08b21`; the commit after it changes only docs):

- Unit suite, run by the controller: 1041 passed.
- Whole live suite, run once by the controller: 20 passed (the 19 live tests
  and the read-counter's own check), 80 sessions, $5.65.
- Whole-branch review: ready after fixes; one fix wave; the re-review found
  all nine findings addressed and nothing new that is Critical or Important.
