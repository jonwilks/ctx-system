# ctx guide

The long form of the [README](../README.md): setup, a second machine, daily use, upgrading and the tests.

## What this is

ctx keeps the context of your work with coding agents in one git repository,
called the home. Each piece of work is a thread: a folder whose state a Claude
Code session loads when it starts and again after every clear or compact. What
a thread learns is filed, once you approve it, in a small library of notes that
later threads read when the notes bear on their work.

What you type: `ctx <name>` in a shell, and `/ctx-checkpoint`, `/ctx-capture`,
`/ctx-close` and `/ctx-tidy` in a session.

## What it needs

macOS, git, bash (the stock 3.2 is enough), Python 3.9 or later (the one that
comes with the Xcode command line tools is enough), Herdr and Claude Code.
There are no packages to install.

## Set up a new home

From this repo's root:

```
payload/.ctx/bin/ctx init ~/ctx-home --repos-root ~/src --worktrees-root ~/src/worktrees
~/ctx-home/.ctx/bin/ctx install
ctx doctor
```

- `ctx init` makes the home and its first commit. `--repos-root` is where your
  repos' main checkouts are. `--worktrees-root` is where threads put their
  worktrees. A home under `/tmp` is refused: Claude Code loads no `CLAUDE.md`
  there.
- `ctx install` changes two things outside the home. It merges into your Claude
  Code settings (`~/.claude/settings.json`), after a backup: the home and both
  roots as extra directories, permission to read and edit in the home and to run
  `ctx`, no edits under the home's `.git/` and `.ctx/`, built-in memory off, and
  three hooks. And it links `ctx` into `~/.local/bin`, which must be on your
  PATH. It is safe to run again. `--dry-run` shows what it would change.
- `ctx doctor` checks the machine and the home, one line each, and changes
  nothing. A `FAIL` line says what to fix.
- The first session in the home shows Claude Code's trust dialog once.

Two settings in the home's `config.json` are yours to set:

- `branch_format` names the branch of each new worktree. The default is
  `{name}`, the thread's name. It may also use `{thread}` (the dated name),
  `{ticket}` and `{repo}`, and must use `{name}` or `{thread}`. Example:
  `"feature/{name}"`.
- `ticket_url` turns a thread's ticket into a link, for example
  `"https://jira.example.com/browse/{key}"`.

Commit the change yourself: `git -C ~/ctx-home commit -m "config" config.json`.
Settings for one machine only go in `config.local.json`, which git ignores.

ctx never sets up a remote. To keep the home on a server, add a private one
yourself; from then on every save pushes to it:

```
git -C ~/ctx-home remote add origin <url>
git -C ~/ctx-home push -u origin HEAD
```

## A new laptop

```
git clone <url> ~/ctx-home
~/ctx-home/.ctx/bin/ctx install
ctx doctor
ctx <name>
```

The open threads are there as they were last pushed. If your repos live
somewhere else on this machine, set `repos_root` and `worktrees_root` in
`config.local.json` before you run `ctx install`. A repo is cloned from the
remote on its entry page the first time a thread needs it, and a thread's
worktree comes back on the branch the thread recorded.

## A day with it

- `ctx <name>` opens a thread: it makes `threads/<YY-MM-DD-name>/` and a Herdr
  workspace of the same name. Typing the same name again goes back to it.
  Outside Herdr it prints the folder to go to. Start `claude` there. A name is
  letters, digits and hyphens; one that starts with a ticket key, such as
  `PAY-1432-retry-queue`, records the ticket.
- Your first message sets the thread up. Say what the work is. The agent writes
  the goal, picks labels (repo, domain, kind of task) and reads their entry
  pages. It asks before it makes a new label.
- `/ctx-checkpoint` before a `/clear` and at the end of the day. It brings
  `THREAD.md` up to date, notes each worktree's branch and unpushed work, and
  saves. It asks nothing.
- `/ctx-capture` when you learned something you will need again. The agent
  proposes a short list and stops. Nothing goes into the library until you say
  yes.
- `/ctx-close` when the work is done. One proposal covers the outcome, the
  notes to file, the files to keep or drop and the worktrees to remove. After
  your yes the thread moves to `closed/` with `THREAD.md`, `LOG.md` and
  `keep/`. The thread is saved as it stands first, so a file dropped at the
  close is still in the home's history, in the commit before the close, and
  `git` can bring it back. Its Herdr workspace stays open; close it yourself.
  A worktree left in place goes away when the thread is reopened, the worktree
  removed once its work is pushed, and the thread closed again.
- `ctx <name>` on a closed thread asks whether to reopen it.
- `/ctx-tidy` now and then. It proposes merging duplicate notes, removing or
  re-checking stale ones, and archiving threads closed more than 120 days ago.
  It takes about ten notes at a time and says how many are left.
  To bring an archived thread back, ask the agent.

What the agent does on its own:

- It keeps `THREAD.md` current as decisions are made and steps finish.
- It never edits a repo's main checkout. Before changing code it makes a
  worktree for the thread, under the worktrees root. It never commits or
  pushes code; that stays with you. If the remote already has a branch with
  the name the thread would get, and the thread has no record of it, the
  agent asks you before working on it.
- At the start of a session it is shown the notes for the thread's labels,
  each once. When that list is too long, the task-kind notes are shortened to
  a count first and the repo's notes last.
- When a session ends, the thread's files are committed in the home.

## Where things are

```
<home>/CLAUDE.md                the rules every session loads; your standing preferences go at its end
<home>/config.json              settings; config.local.json for this machine only
<home>/threads/<YY-MM-DD-name>/ an open thread: THREAD.md, LOG.md, CLAUDE.md, keep/, scratch/, filing/
<home>/closed/<YY-MM-DD-name>/  a closed thread: THREAD.md, LOG.md, keep/
<home>/archive.md               one line per archived thread, with the commit to restore it from
<home>/knowledge/INDEX.md       every label, one line each
<home>/knowledge/repos|domains|kinds/  one entry page per label
<home>/knowledge/notes/         the notes
<home>/.claude/skills/          the four skills
<home>/.ctx/                    the system's own files
```

## Upgrading

From an updated copy of this repo:

```
payload/.ctx/bin/ctx upgrade ~/ctx-home
```

`ctx upgrade` replaces `.ctx/`, the four skills and the part of `CLAUDE.md`
between the ctx markers, and commits them in the home. It leaves alone
`config.json`, `config.local.json`, your standing preferences, the threads and
the library. It changes nothing when the home has uncommitted changes under
`.ctx/` or `.claude/skills/`, or when a new command has the name of one of your
threads. The next save pushes it.

## Other agents

Codex and Copilot can work in a thread too. They read the same `CLAUDE.md`
files: Copilot by itself, Codex once its fallback-filename setting lists
`CLAUDE.md`. Codex finds the skills under `.agents/skills`. The thread's
`CLAUDE.md` tells any agent to read `THREAD.md` and run `ctx brief`, so it gets
the same state. What they lack are the hooks: the brief does not appear by
itself, and nothing commits the thread when a session ends, so the rules tell
them to run `ctx save` before they stop. In Claude Code only you can start a
skill; another agent may start one by itself. Writing to the library or a
worktree depends on that agent's own settings. None of this is tested yet.

## Tests

From this repo's root, with pytest installed:

- `pytest tests/unit`: no model and no cost; about thirteen minutes.
- `CTX_LIVE=1 pytest tests/live -m wiring`: real Claude Code sessions on Haiku
  with your normal login and their own settings file; about three minutes and
  $0.10.
- `CTX_LIVE=1 pytest tests/live -m skills`: the skills, the handoff between
  sessions, a later thread finding an earlier note, and a full walk-through,
  on Sonnet; about twelve minutes and $6.
  Each check runs up to three times and needs two passes.
- `ctx doctor --live`, in a home: one real session on Haiku in a throwaway
  home, capped at 6 turns and $0.25; about ten seconds. Run it once on each new
  machine.

Add `-s` to see each session. The live tests build their homes under pytest's
temporary folder, never under `/tmp`, and leave your own settings alone.

## Known limits

- No search service: the agent finds notes through entry pages and text search.
- Nothing is filed without your yes, and there is no bulk import of documents or chats.
- It is one person's library, not a team's.
- Only Claude Code is wired and tested. The launcher needs Herdr for workspaces and does not start an agent.
- Jira is never required: ticket text is pulled only when the agent has a Jira tool, otherwise you paste it.
- What a session decided is kept only if the agent wrote it into `THREAD.md`. It does so unasked, and a test checks that, but no script can do it for the agent. `/ctx-checkpoint` before you stop is the sure way.
- A file in `scratch/` that is too large to commit, or looks like a secret, stops every save and the close until its content is replaced. Files git ignores (`.env`, `*.pem`, `*.dump`) are never saved, so a close drops them for good.
