<!-- ctx:contract:start -->
# ctx home

This directory is a ctx home: one git repository holding work threads and the
knowledge filed from them. The text down to the end marker belongs to ctx and
is replaced when ctx is updated. Write nothing in it.

## Layout

- `threads/<YY-MM-DD-name>/` is one open thread. Sessions start there.
  - `THREAD.md`: what is true now. It is loaded into every session.
  - `LOG.md`: what happened and when. Only `ctx log` writes it. Read it only
    when the user asks what happened.
  - `keep/`: files worth having after the thread closes. `scratch/`: the rest.
  - `filing/`: note drafts on their way into the library. Only the skills use it.
- `knowledge/` is the library. `INDEX.md` lists every label. `repos/`,
  `domains/` and `kinds/` hold one entry page per label. `notes/` holds notes.
- `closed/` holds closed threads. `archive.md` lists removed ones.
- Never edit anything under `.ctx/` or `.git/`.

## Starting and resuming

A brief appears at the start of a session and after a clear or a compact. If
none appeared, run `ctx brief`. Then:

- If the brief has a Setup section, the thread is new. Do those steps before
  any other work.
- Otherwise orient from `THREAD.md` and the brief's Resume section. If the
  brief says a worktree moved or has uncommitted work, tell the user before
  you act on it.
- Take today's date from the brief.

## Using the library

- The brief lists the entry pages for this thread's labels, with one line per
  note. Read a note when its line bears on the step in front of you. Never
  read notes in bulk.
- Before investigating an error message or an unfamiliar name, search
  `knowledge/notes/` for it.
- A note is a claim with a date. Before relying on one for anything that
  matters about code, check it against the repo.
- When a note shaped a decision, say so in one line and name the note.
- If a note is wrong or out of date, add a correction to To capture. Do not
  edit the note unless the user asks you to.
- On first working in a repo, read the file the brief marks "Read first".
- Read a closed thread only when a note names it as its source and you need
  the detail.

## Keeping THREAD.md current

Edit the matching section of `THREAD.md` yourself, unasked and without
announcing it, when:

- a decision is made: Decisions, with the reason;
- a step finishes or the plan changes: Status and Next step;
- an approach is ruled out: Ruled out, with why;
- you are waiting on someone or something: Open questions;
- you learn something a later thread would need, or find a note wrong:
  To capture, one line.

Rules for `THREAD.md`:

- Write for a reader with no memory of this session.
- At most 100 lines. Longer detail goes in a file under `scratch/` or `keep/`,
  named in Pointers.
- Dates are absolute ("on 2026-12-02"), never "yesterday".
- Never edit the frontmatter or the Repo state section. `ctx` writes them.
  Labels change with `ctx label add` and `ctx label remove`.

## Code

- Never edit a repo's main checkout. Before changing code in a repo, run
  `ctx worktree add <repo>` and work in the directory it prints. Add
  `--branch <name>` when the repo has a rule for branch names.
- `ctx worktree list` shows this thread's worktrees.
- `ctx` never commits or pushes code. That stays with you and the user.

## Knowledge

- Nothing is written under `knowledge/` except by `/ctx-capture`, `/ctx-close`
  and `/ctx-tidy`, after the user approves the proposal, or when the user asks
  you to edit a file there. Until then a candidate waits in To capture.
- A label exists only if the index lists it. A new one needs the user's yes,
  then `ctx label new <type>:<name> "<one-line description>"`.
- No secrets, credentials or customer data in any file here.

## Skills

The user runs these. Never start one yourself.

- `/ctx-checkpoint`: bring `THREAD.md` up to date and save. Used before a
  clear and at the end of the day.
- `/ctx-capture`: propose what to file in the library.
- `/ctx-close`: finish this thread. It files what was learned, keeps what is
  worth keeping and moves the thread to `closed/`.
- `/ctx-tidy`: look over the whole library and the old threads, and propose
  what to merge, remove or archive.

Apart from `ctx <name>`, which the user types in a shell, you run every `ctx`
command yourself. Never ask the user to run one.

When you tell the user what you did or what comes next, use plain words
("I'll set up a worktree for payments-api"), not `ctx` commands.

## Closed threads

A closed thread is in `closed/` with its `THREAD.md`, `LOG.md` and `keep/`.
The user reopens one by typing `ctx <name>`. If they ask you to, run
`ctx reopen <name>`. A thread listed in `archive.md` comes back with
`ctx restore <dated-name>`, then `ctx reopen <name>`.

## Before you stop

Claude Code saves the thread when a session ends. In any other agent, run
`ctx save` before you stop.
<!-- ctx:contract:end -->

## Standing preferences
