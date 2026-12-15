# Codex reviews of ctx 1.0.0, 2026-12-13

Two independent high-level reviews of the repository at commit `5e1937b`, both by Codex
(`gpt-6.3-astra`) from the same brief: does the system achieve its goal? The first was a
headless run at medium reasoning that could not build a trial home (it was pointed at a
path under `/tmp`, which `ctx init` refuses) and tested the brief renderer in memory. The
second ran in a Codex pane at extra-high reasoning and built a trial home. The text of each
is as Codex gave it; the second is copied from a terminal, so its table is laid out as rows.

What was done about them is in `docs/superpowers/plans/2026-12-13-ctx-plan-4-review-fixes.md`.

---

# Review 1 (medium reasoning, no trial home)

## 1. Verdict — Mostly

**I would use it. I would trust it sooner to resume yesterday’s work than to make me smarter six months from now.** The central design is good. A short, current account of the work, backed by a selective library of reusable knowledge, is exactly what I would want an agent to inherit. The machinery for delivering that context is convincing. The weaker part is getting agents to consistently recognize, record and retrieve what matters. The design overstates how much of that problem scripts and tests have solved.

## 2. Will context survive?

**Yes, with a reasonably consistent checkpoint habit.**

`THREAD.md` is the best part of the system. In particular, recording what was ruled out and why, decisions with reasons, and one concrete next step should prevent a great deal of repeated investigation. Keeping history separate is equally important.

The distinction between three situations matters:

- **After a checkpoint and clear**, I would expect a good handoff. The agent gets deliberately prepared state, the latest log entry, changes since the checkpoint and a comparison with the actual worktree.
- **After an unexpected compact**, I would expect a decent handoff. The wiring experiments demonstrate that the files reload and the compaction instructions reach Claude. How much recent reasoning survives depends on what the agent already wrote down and how faithfully the model summarizes the rest.
- **Overnight without a checkpoint**, I would be less confident. The session-end hook commits files locally. It cannot record a decision that exists only in the conversation.

The biggest gap is between *saving* and *remembering*. An agent can diligently change code for an hour, forget to update the thread, and leave behind a perfectly successful commit of inadequate context.

The live handoff tests are encouraging, but their user messages explicitly spell out the decision, reason, rejected approach and next step. Real work requires the agent to recognize those things as they emerge across a messy investigation. That is a substantially harder test.

## 3. Will knowledge compound and stay lean?

The capture rules are unusually good. Asking whether something is reusable, difficult to rediscover and grounded in evidence should keep routine work out of the library. Searching before adding, correcting existing notes and checking claims against current code are all worth keeping.

Having close include capture is particularly valuable. It gives knowledge a second chance to escape the thread even when you forget `/ctx-capture`.

I see two weaknesses.

**Retrieval gets worse as the library succeeds.** The supplied example brief already prints the same note twice because it matches two labels. I exercised the actual brief renderer with synthetic library sections. With 40 incident notes and one matching repo note, it showed 41 entries. With 60 incident notes, it replaced *both* lists with counts. Even the single repo-specific recommendation disappeared.

The agent can still open the pages. But now it must decide to do that without seeing the clue that would have made the note interesting. Broad labels like `bug` will reach this point relatively quickly.

**Freshness depends on maintenance discipline.** The 180-day report is useful, but a wrong note discovered today remains available to other threads until someone approves a correction. And a useful note repeatedly consulted without a formal confirmation will eventually appear stale. I would expect some drift in both directions.

## 4. Is it simple enough?

For you, mostly. The one-command and four-skill interface has survived the build. I would keep it.

For the agent, close and tidy carry too much ceremony. Close requires simultaneous judgment about knowledge, outcomes, individual files and worktree disposal. Tidy eventually asks the agent to read every flagged note and you to review every verdict.

I would remove the visible `Base: <commit>` bookkeeping from proposals, retain the underlying conflict protection, make tidy work in small batches, and default to keeping final artifacts. I would also stop listing unrelated open threads merely because they share a task kind. A flaky login investigation adds little to a payments incident.

I would resist adding embeddings, a database or another skill.

## 5. Biggest risks, in order

| Risk | What goes wrong | What I would change |
|---|---|---|
| **1. Unwritten context** | You resume confidently from an outdated account and repeat work or reverse a decision. | Test long, interrupted investigations. Make the brief flag substantial worktree activity alongside unchanged thread state. |
| **2. Knowledge becomes invisible** | As the library grows, the agent rediscovers things you already paid to learn. | Deduplicate notes, prioritize repo and domain matches, and shorten broad task-kind lists first. |
| **3. Approval becomes a rubber stamp** | A long close proposal hides a discarded deliverable or an incorrect correction. | Require explicit approval for consequential deletions and show contradictory claims side by side. |
| **4. Maintenance falls behind** | Useful discoveries sit in open threads while obsolete advice remains prominent. | Surface pending corrections when the affected note appears again, and keep tidy sessions short. |
| **5. Work data enters permanent history** | Scratch material gets committed automatically and can later be pushed to a configured remote. Deleting it at close leaves its history intact. | Start without a remote and establish a clearly excluded place for sensitive raw material before real use. |

I take the builder’s reported occasional loss of a final write-up in close proposals more seriously than the carryover document does. Two successful attempts out of three are reasonable evidence that a skill works. They offer little reassurance about a destructive recommendation you will eventually approve while tired.

## 6. What I would do first

Before installing on the work machine, I would run one realistic rehearsal with made-up work. Let an agent investigate a problem across many turns, change direction, discover something reusable, and undergo an unexpected compact. Checkpoint, clear, resume and close. A week later in the simulated workflow, give a different thread a related problem described in different words, with dozens of distracting notes already present.

**The acceptance test is whether the second agent independently uses the first agent’s discovery to save you work.** That is the outcome the existing tests come closest to, but do not convincingly establish end to end.

I reviewed the contract, all four skills, README, templates, launcher, relevant Python implementation, example brief, selected unit and live tests, wiring results, design and carryover documents. The permitted scratch location was rejected by `ctx init`, so my renderer experiment used synthetic inputs in memory. I did not run either test suite, install anything, exercise real Herdr or Claude sessions, or modify the repository. My judgment about daily agent behavior is consequently less certain than my findings about the brief and save mechanics.

---

# Review 2 (extra-high reasoning, with a trial home)

# High-level review of ctx

## 1. Verdict — mostly

I would use this system. I would trust it to preserve a thread I had
deliberately checkpointed. I would be less confident that it would
reliably accumulate useful knowledge over six months. The basic design is
sound. A short, current account of the work, loaded automatically,
alongside a selectively read library, addresses the actual problem. The
machinery for storing and recovering that information is considerably
stronger than the machinery for deciding what information deserves to
survive. That gap is where I would spend the remaining effort.

## 2. Will context survive?

After a checkpoint, probably yes. The separation of THREAD.md from LOG.md
is particularly good. A returning agent gets the current situation
without having to reconstruct it from a history of everything you did.
Decisions, rejected approaches and their reasons are exactly what I would
want preserved.

The worktree comparison is also valuable. An agent can discover that the
code has moved since its last understanding of it.

There are three different levels of assurance here:

• Overnight, after a checkpoint: Strong. The state is written, committed
  and available to a fresh session.

• After a clear: Promising. The original wiring experiment demonstrated
  that instructions and the brief survive. I would still verify that
  edits made to THREAD.md during the session are actually visible
  immediately after clearing. The experiment used a fixed marker, and the
  instruction-loading event did not fire again after clear.

• After an unexpected compact: Weaker. The hook asks the model to
  preserve important details in its summary. It does nothing to write
  those details into the thread.

The biggest dependency is the agent updating THREAD.md unprompted during
real work. The live handoff tests give it unusually well-organised
information, explicitly identifying a decision, its reason and the next
step. Real debugging sessions rarely look like that.

The session-end hook saves whatever the agent wrote. It cannot save what
the agent forgot to write.

## 3. Will knowledge compound and stay lean?

The capture rules are good. Requiring a future use, checking whether the
answer is already readily available, searching for existing notes and
recording the basis of a claim should prevent much of the usual
accumulation of AI-generated documentation.

Including capture in close is probably the single most important decision
for getting the library populated. I suspect standalone capture will be
relatively infrequent.

Retrieval is where I found a concrete problem. I created two trial
threads and filed a note labelled both domain:queue and kind:bug. The
second thread's brief showed the note twice. I then added 40 synthetic
bug notes unrelated to the queue.

The brief changed to:

Library: domain queue
(1 notes; read the page for the list)

Library: kind bug
(41 notes; read the page for the list)

The single highly relevant queue summary disappeared because an
unrelated, broad category had grown too large. The note remains
accessible, but finding it now depends on the agent taking another step.

Freshness has a similar weakness. Filing any edited draft resets its
confirmation date, including an editorial change made during tidy. A note
can therefore appear recently verified without anyone having checked its
underlying claim.

## 4. Is it simple enough?

For you, largely yes. For the agent, less so.

I would keep the one-command launcher, four skills, worktree isolation,
generated indexes and Git history.

I would simplify three things:

• Stop showing you the Git commit hash at the bottom of every proposal.
  Keep it internally.

• Make task-kind labels optional in practice. A generic bug or feature
  label offers little discrimination across unrelated repos.

• Simplify closing. Reviewing every scratch file individually will become
  tedious on substantial investigations. Group regenerable material and
  draw attention to genuinely consequential decisions.

I would leave archive and restore alone now that they exist, but they
feel disproportionately elaborate for a personal collection of small
Markdown files.

## 5. Biggest risks, in order

 Risk                 1. Incomplete handoffs
 What goes wrong      You resume confidently from an outdated account and
                      repeat work.
 What I would change  Check for missing Status and Next step at
                      checkpoint. Test handoffs after realistic,
                      unscripted work.
─────────────────────────────────────────────────────────────────────────
 Risk                 2. Losing worthwhile material at close
 What goes wrong      A final investigation or useful script disappears
                      among approved drops.
 What I would change  Preserve uncommitted material before cleanup.
                      Default uncertain files to keep.
─────────────────────────────────────────────────────────────────────────
 Risk                 3. Relevant knowledge becoming invisible
 What goes wrong      The library grows while its practical usefulness
                      declines.
 What I would change  Deduplicate summaries and shorten the largest,
                      broadest label sections first. Preserve specific
                      matches.
─────────────────────────────────────────────────────────────────────────
 Risk                 4. Stale knowledge appearing trustworthy
 What goes wrong      An outdated instruction gets a fresh confirmation
                      date or a contradiction gets filed as an update.
 What I would change  Separate editing from verification. Require
                      explicit confirmation for the latter.
─────────────────────────────────────────────────────────────────────────
 Risk                 5. Working on someone else's branch
 What goes wrong      A new thread silently adopts a matching existing
                      remote branch, and a later push goes there.
 What I would change  Default to a personal branch prefix and require
                      acknowledgement before adopting an unexpected
                      existing branch.

I take the builder's recorded close failures more seriously than the
builder does. A final write-up was dropped in roughly one of three
observed attempts. Passing two attempts out of three is reasonable for
evaluating model behaviour. It is a poor assurance for destructive
operations. Approval helps, but routinely expecting you to catch mistakes
undermines the low-effort goal.

## 6. What I would do first

Before installing on the work machine, I would fix the retrieval
behaviour and make close conservative. Then I would run one realistic,
multi-session investigation using disposable data, including a clear, a
compact, an overnight restart and a second thread that needs something
learned in the first. I would also exercise the actual Herdr launcher.

I would judge success by whether I could resume without explaining
myself, and whether the second thread independently benefited from the
first.

I would resist adding any more features until that experiment showed a
need.

———

Scope of this review: I read the contract, all four skills, templates,
relevant implementation, README, design, wiring results, carryover
documents and selected unit and live tests. I built the permitted
throwaway home, exercised two threads, labelling, note filing,
checkpoints, briefs and hook output. I also confirmed that a checkpoint
with empty Status and Next step passes lint. I did not install anything,
run live sessions, rerun the unit suite or exercise Herdr. My conclusions
about agent behaviour draw on the existing live evidence and the
instructions themselves.
