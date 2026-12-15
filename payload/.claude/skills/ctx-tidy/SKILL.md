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
3. Read at most ten of the notes the report names under stale notes and
   likely duplicates, a pair of duplicates counting as two; for a likely
   duplicate, read both. If there are more than ten notes, take them in the
   report's order until the next would pass ten, and leave the rest for the
   next run. A note or pair you give `LEAVE` does not use up a place in the
   ten; take the next one from the report in its place. Oversized files,
   threads to archive and the "For you" list are not limited.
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
     receipt stays, and it can be restored. A cold closed thread that the
     report also lists under worktrees of closed threads is not proposed for
     `ARCHIVE`; it goes under "For you" with its worktree.
   - `LEAVE <item>`: say why.

   Idle open threads and worktrees of closed threads are the user's to
   decide. List them under "For you" and propose nothing for them. A
   worktree of a closed thread goes away when the thread is reopened, the
   worktree removed once its work is pushed, and the thread closed again.
5. Reply with one numbered list of verdicts, the "For you" list, then, if
   notes were left for the next run, a line saying how many, then the line
   `Base: <commit>`, last, then stop. If the report lists nothing, say the
   library needs nothing. Name notes by path. Name no `ctx` command in the
   reply, and never ask the user to run one.

## Part 2: apply

Do this only after the user replies. Apply exactly what was approved. Notes
change through drafts in this thread's `filing/` directory; never edit or
delete a file under `knowledge/notes/`. An edit does not confirm a note: a
`MERGE` or a `TRIM` leaves its date as it was, and a `RECONFIRM` or an
answered `ASK` moves it to today.

1. `MERGE`: run `ctx note edit <b>` and write the merged note in the draft it
   prints. Then run `ctx note remove <a>`.
2. `DELETE`: run `ctx note remove <slug>`.
3. `RECONFIRM`, and an `ASK` the user answered "still true": run
   `ctx note confirm <slug>`. An `ASK` answered otherwise is a `DELETE`, or a
   change: run `ctx note edit <slug>`, edit the draft it prints, then run
   `ctx note confirm <slug>`, since the user has just vouched for it.
4. `TRIM` of a note: run `ctx note edit <slug>` and cut the draft. `TRIM` of
   an entry page: edit its curated lines, above the generated list.
5. `ARCHIVE`: run `ctx archive <thread> <thread> ...` once, with every
   approved thread.
6. Run `ctx save --base <commit>` with the commit from part 1, even when no
   note changed.
   - If it fails with `nothing saved`, the drafts are still in `filing/`. Fix
     what it names and run it again.
   - Each line that starts `refused:` names a note that changed after your
     proposal was made. Run `ctx note base` again, read the note as it is
     now, and propose that one item again, ending with the new `Base:` line.
     Then stop for the user's answer.
7. Reply with what changed, one line per item. Name no `ctx` command in the
   reply, and never ask the user to run one.
