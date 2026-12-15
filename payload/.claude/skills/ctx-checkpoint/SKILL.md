---
name: ctx-checkpoint
description: Bring this thread's THREAD.md up to date, add a log entry and save. Run before a clear and at the end of the day.
disable-model-invocation: true
---
# Checkpoint

Record where this thread stands, so that a session with no memory of this one
can carry on. Change only this thread's directory. Ask the user nothing.

1. Rewrite these sections of `THREAD.md` from what is true now:
   - Status: what is done, and the state things are in.
   - Next step: the one next action, concrete enough to start on cold.
   - In flight: work begun and not finished (files, commands, branches).
   - Ruled out: what was tried or considered and dropped, each with why.
   - Decisions: each with its reason.
   - Open questions: what is unknown or waited on, and from whom.
   - Pointers: files under `scratch/` and `keep/`, pull requests, tickets,
     the notes that were used.

   Leave Goal as it is unless the user changed it. Leave the frontmatter,
   Repo state and Outcome alone. Keep every line under To capture, and add one
   line for anything learned here that a later thread would need.

   Stay under 100 lines: move bulk into a file under `scratch/` or `keep/` and
   point to it. Dates are absolute.
2. Run `ctx log checkpoint "<text>"`. The text is one to three lines: what was
   done and decided since the last checkpoint, and where it stopped. Say what
   changed, not what the status is.
3. Run `ctx save --checkpoint`. If it fails, fix what it reports and run only
   `ctx save --checkpoint` again: never log a second time. If it cannot be
   fixed, the reply says why it is not saved.
4. Reply in at most four lines: that it is saved, the next step, and anything
   the save reported (code not pushed, the home not pushed, Repo state not
   updated). Say the next step as what you will do next, in plain words. Name
   no `ctx` command in the reply, and never ask the user to run one.

Write nothing under `knowledge/`.
