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
   - Keep: final write-ups (even when the Outcome or a note repeats them),
     decisions with reasons, scripts and queries that were actually used,
     anything a note cites.
   - Drop: superseded plans and drafts, raw logs and output, intermediate
     data, anything that can be produced again.
   When you are not sure, keep the file. A file to keep that is under
   `scratch/` moves to `keep/`. Everything left under `scratch/` is dropped.
   A dropped file is not destroyed: it stays in the home's history. Say so
   only if the user asks.
6. Sort the worktrees. One with nothing uncommitted and nothing unpushed can
   be removed, whether or not its state was checkpointed; say so, and name
   any ignored files (such as `.env`) that go with it. One with uncommitted
   or unpushed work stays; say what is in it.
7. Reply with one proposal under four headings, then the line
   `Base: <commit>`, then stop:
   - Outcome: the text.
   - Library: the numbered verdicts.
   - Files: one line per file to `KEEP`. Files to `DROP` that are the same
     kind of thing (raw logs, command output, intermediate data) go on one
     line with their count and what they are, for example
     `DROP 14 raw logs under scratch/logs/`. A write-up, a script or a query
     is never part of a group: it gets its own line and reason. Any other
     file to `DROP` has its own line and a reason too.
   - Worktrees: one line per worktree, `REMOVE` or `LEAVE`, with what is lost
     or left.
   Speak of notes, files and worktrees. Name no `ctx` command in the reply,
   and never ask the user to run one.

## Part 2: close

Do this only after the user replies. Apply exactly what was approved. If a
`CONFLICT` has no decision yet, ask which claim holds and stop. Close only
when every conflict is decided.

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
