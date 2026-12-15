---
name: ctx-capture
description: Propose what this thread has learned that belongs in the library, then file what the user approves.
disable-model-invocation: true
---
# Capture

File what this thread learned that a later thread will need. There are two
parts with a stop between them. Write nothing, anywhere, before the user has
approved.

## Part 1: propose

1. Run `ctx note base` and keep the commit it prints.
2. Gather candidates: every line under To capture in `THREAD.md`, then
   anything else learned in this session.
3. Test each candidate. It becomes a note only if all five hold:
   1. Reusable: you can name the later situation it helps in.
   2. Not findable in the repo or the ticket within a minute.
   3. True beyond this thread: not status, not an account of what happened.
   4. Specific: exact commands, paths, flags and error text.
   5. It has a basis: `observed` (you saw it happen), `read` (in code or
      documents), `told` (the user or a colleague said so) or `inferred`.
      Skip a guess, or keep it only as `inferred`.

   What usually passes: a gotcha (symptom, cause, fix); a how-to that worked;
   where things live and how parts connect; a decision and its reason; people
   and process; a preference of the user.

   A secret, a credential or customer data is never filed, in any form, and
   is not repeated in the proposal.
4. Search before you propose. For each candidate that passed, look through
   the note lines on the entry pages for its labels, then search
   `knowledge/notes/` for its key words. Read any note that might cover it.
5. Give each candidate one verdict, in the form shown. Name a note by its
   path, never by its title alone:
   - `ADD`: nothing covers it. Give the title, labels, basis and a one-line
     summary.
   - `UPDATE <note path>`: a note covers the topic and this adds to it or
     corrects a detail. Say what changes.
   - `CONFIRM <note path>`: a note was used in this thread and held true.
   - `CONFLICT <note path>`: it contradicts a note. Quote both claims and ask
     which one holds. Never settle it yourself.
   - `PREF`: a preference of the user that applies in every thread. Give the
     line to add.
   - `SKIP`: say which test it failed.

   Use the most specific labels from the index that apply. If none fits,
   propose the new label in the same list.
6. Reply with one numbered list of verdicts, then the line `Base: <commit>`,
   then stop. If nothing passed, say "Nothing worth capturing" and list the
   skips. Most captures have zero to five items. Speak of notes and labels:
   name no `ctx` command in the reply, and never ask the user to run one.

## Part 2: file

Do this only after the user replies. They may approve everything, strike
items or change them. Apply exactly what was approved. Notes are drafted in
this thread's `filing/` directory; never create or edit a file under
`knowledge/notes/`.

1. An approved new label: `ctx label new <type>:<name> "<one-line description>"`.
2. `ADD`: run `ctx note new "<title>" --summary "<one line>" --labels <type>:<name> ... --basis <basis>`.
   It prints the path of a draft. Write the body there, below the frontmatter.
3. `UPDATE`: run `ctx note edit <slug>`, edit the draft it prints, then run
   `ctx note confirm <slug>`: this thread saw the note's subject at first hand.
4. `CONFIRM`: run `ctx note confirm <slug>`.
5. `CONFLICT`: do what the user decided. If the note changes, run
   `ctx note edit <slug>`, edit the draft it prints, then run
   `ctx note confirm <slug>`.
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

## Writing a note

- One topic. The title states the claim: "Retry queue drops jobs during deploy".
- The summary is one line holding the words someone would search for.
- The body says what is true, when it applies and what to do, then gives
  pointers. No account of how it was found. At most 60 lines.
- Dates are absolute.
- Point to code as `repo:<label>@<commit>:<path>` and to a kept thread file as
  `thread:<dated-name>/keep/<file>`. Do not paste code.
- Never type `source` or a date field. `ctx` writes them.
