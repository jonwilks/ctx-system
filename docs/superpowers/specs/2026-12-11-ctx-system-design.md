# ctx: a personal context system for LLM-agent work threads (design)

Status: **approved by the user on 2026-12-11** (revision 4). The whole design is
built: plans 1 to 3 (steps 0 to 7), version 1.0.0; plan 4 then answered two
outside reviews, version 1.1.0. What each build settled is under "Changes made
while building" and "Changes after the Codex reviews"; where those sections and
the text above them differ, they hold.
Revision 2 (2026-12-11): thread launcher replaces `/ctx-new`; dated thread
names; Herdr workspace per thread; firm rules for `LOG.md`.
Revision 3 (2026-12-11): after a second-designer review by Codex: one
`ctx brief` behind the startup hook; close applies once; first-turn setup
defined for a fresh home and a ticket-only start; `ctx log <event>`; log check
by prefix; launcher edge cases; Codex skill path. A second pass then settled
restore, the checkpoint baseline, close retries, two captures touching one
note, and what `ctx upgrade` owns.
Revision 4 (2026-12-11): how repos are located and nicknamed; the table of
links between items; the template list; who writes dates.

## Context

**Why.** Work sessions with coding agents lose their context at every clear and
compact, and what a session learns is not kept anywhere an agent can find again.
The goal is to work from a context that is rich but lean, and to leave behind
knowledge that is rich but lean, so it compounds across threads over time.

**For whom.** One person, for their software work at their job (Jira for
tickets, macOS, Herdr as the terminal multiplexer). It is a personal knowledge
base, not a team one. It is designed and tested on a personal Mac with made-up
fixtures, then installed on the work Mac. Work data never comes to the personal
machine.

**Outcome.** A git repo (the "home") holding one directory per work thread, a
shared library of small notes, and the system's own skills and scripts. A
session started in a thread directory automatically knows the thread's state
and which library notes exist for it. One shell command opens a thread. Four
human-triggered skills run the rest of the lifecycle. Everything is covered by
tests, including real agent sessions.

## Decisions the user made

- A separate home holds all threads; repos live elsewhere at a known location.
  Everything except code changes lives in the thread.
- Claude Code is wired and tested first. Copilot and Codex stay compatible by
  design. The user controls their own Claude Code settings on the work machine.
- Claude Code's built-in memory is off.
- No prompts when the agent reads knowledge outside the thread directory. The
  knowledge directory is a library: the agent learns which files are relevant
  and reads them when needed.
- Relevance is by **repo**, **system/domain** and **kind of task**. Jira tickets
  are captured and referred to, but are not the organising structure.
- Library shape: small single-topic notes plus one entry page per repo, domain
  and kind.
- Capture is triggered by the user; the agent proposes add / update / skip in
  one list and the user approves once before anything is written.
- Between checkpoints the agent updates the thread's own `THREAD.md` at
  milestones without asking. Filing into the library always waits for the user.
- The home is checked into git so a new laptop is productive on day one. Open
  threads commit everything, scratch included.
- Closed threads stay on disk for 120 days with at least `THREAD.md`, `LOG.md`
  and `keep/`.
- More than one thread can work on the same repo. Threads use git worktrees,
  and the agent in the thread manages them.
- **A thread is opened from the shell, not by a skill.** `ctx my-work-thread`
  creates the dated directory `26-12-11-my-work-thread`, initialises it, and
  opens a Herdr workspace with the same name in that directory. There is no
  `/ctx-new`. `ctx` is a bash script.
- **Each open thread lives in its own Herdr workspace.**
- **The user types one `ctx` command day to day: `ctx <name>`.** Everything
  else the user does is a skill typed in a session, or a yes or no to a
  proposal. Every other `ctx` subcommand is run by the agent, a skill or a
  hook, and the agent never asks the user to run one. `ctx init` and
  `ctx install` are one-time setup. (Stated on 2026-12-12.)
- **The branch naming convention is set per installation**, in the home's
  config (`branch_format`), and stays generic in this repo. (2026-12-12.)
- **Keep the system simple** and accomplish what is wanted. (2026-12-12.)

## Calls I made (the user can overrule any of these)

- `ctx <name>` is also how a thread is resumed: if an open thread with that
  name exists, its workspace is focused (or recreated) instead of making a new
  directory.
- `ctx` is one command. A first word that is a known subcommand (`save`,
  `status`, `worktree`, ...) runs that subcommand; any other first word is a
  thread name. A thread cannot be named after a subcommand.
- The bash script does the terminal work (Herdr, directories). File mechanics
  it needs (templates, frontmatter, index, checks, git) are a Python 3.9+
  standard-library program behind it, so they are testable without a model.
- `ctx` is put on the PATH as a symlink, not a shell alias, so agents and
  hooks can run it too.
- The launcher does not start an agent. It leaves a shell in the thread
  directory; the user starts Claude, Codex or Copilot there.
- Outside Herdr, `ctx <name>` still creates or finds the thread and prints the
  directory to `cd` into.
- With no `/ctx-new`, a new thread starts without labels. On its first turn
  the agent writes the goal, picks labels from the existing set and records
  them with `ctx label`. A label that does not exist yet needs the user's yes.
- The generated part of what a session is told at startup (entry pages,
  resume brief, setup instruction) comes from one read-only command,
  `ctx brief`. The Claude Code hook prints its output; the contract tells any
  other agent to run it first. One behaviour to build and test for all three
  agents. The contract and `THREAD.md` load separately, as instruction files.
- `ctx doctor` checks only what needs no model (settings, hooks, PATH, Herdr,
  Python, git, lint). `ctx doctor --live` runs one budget-capped real session,
  once, in a temporary fixture home: it passes if the session repeats a token
  that only the brief carries and one that only a library note carries, with
  no permission denied. The work machine is where the wiring has never been
  proven. The full set of live tests stays in this repo's test suite.
- `.agents/skills` is a symlink to `.claude/skills`, so Codex finds the same
  skills. Anything further for Codex (its fallback-filename setting, how it
  marks a skill user-only) is settled when Codex is wired, not in v1.
- After 120 days a closed thread's directory is removed and a one-line receipt
  stays in `archive.md` with the git commit to restore it from. Git history is
  the archive.
- At close, one approval covers knowledge filing, which files to keep or drop,
  and which worktrees to remove.
- `CLAUDE.md` is the only instruction filename, with no imports that leave the
  directory. Copilot CLI reads it natively; Codex needs one fallback setting.
- All skills are user-invoked only. In v1 that is enforced for Claude Code.
- No plugin. Skills at the home root are found from every thread natively.
- `ctx install` changes user-level settings, so memory is off and the hooks
  run in every Claude Code session on the machine. The hooks do nothing
  outside a home.
- Several thread sessions may run at once on one machine. `ctx` takes a lock
  around index and git operations and commits only the paths it owns.
- `ctx save` pushes only to a remote the user has configured; `ctx` never sets
  one up.
- Worktrees live outside the home at `<worktrees_root>/<thread>/<repo>`.
- When a session ends, a hook commits the thread's files locally (no push).
- Notes record a `basis` (observed, read, told, inferred).
- A check before each commit blocks large files and likely secrets.
- Labels are a closed set: a label is valid only if its entry page exists.

## Goals, non-goals, anti-goals

**Goals:** survive clears, compacts and end of day at almost no cost; load only
what the thread needs; one path for long threads and one-off issues; knowledge
that compounds and stays true; restore on a new laptop with one clone and one
command; every rule enforced by a script; every behaviour covered by a test.

**Non-goals (v1):** embeddings or a search service; automatic filing into the
library; bulk ingestion of documents or chats; a team knowledge base; a
dependency on Jira access; wiring tests for Codex and Copilot; any UI;
starting agents from the launcher; terminal multiplexers other than Herdr.

**Anti-goals:** a library that grows without review; prompts that interrupt
work; loading the whole library into context; rules that exist only as prose;
work data leaving the work machine.

## Approaches considered

**Library shape** (user picked A):
- A. Small notes + entry pages. Lean, deterministic to load, testable. Depends
  on labelling, which the checks enforce.
- B. Compiled wiki pages rewritten by the agent. Richest read, but the
  first-hand reports found (one to three months of use) describe drift, bloat
  and constant upkeep, and regenerated prose is hard to test.
- C. Thread summaries + search. Cheapest, but lessons repeat and never
  consolidate.

**Wiring** (my pick: A):
- A. Native instruction files up the directory tree + startup hook + user
  settings written by an install command.
- B. Importing library pages from the thread's instruction file. Rejected: an
  import that leaves the start directory triggers an approval prompt and loads
  eagerly in full.
- C. A wrapper that starts the agent itself and passes the context on its
  command line. Kept only as the fallback if a wiring assumption fails in
  step 0. It would mean `ctx <name>` starting Claude Code, which the user has
  not asked for, so using it is a change that goes back to the user.
- D. A Claude Code plugin. Rejected: an extra install step for nothing the
  home root does not already provide.

**Starting a thread** (user picked A):
- A. A shell command that makes the directory and the Herdr workspace. One
  word, no model call, works before any session exists.
- B. A skill (`/ctx-new`) that works out name and labels from a description.
  Rejected by the user: a session has to exist somewhere first, and the
  workspace still has to be made by hand.

## The design

### Home layout

```
<home>/                       one git repo; remote is the user's choice
  CLAUDE.md                   the contract: layout, how to acquire context,
                              how to gather knowledge, standing preferences
                              (capped at 150 lines)
  .claude/skills/ctx-*/       the four skills
  .agents/skills              symlink to .claude/skills (for Codex)
  .ctx/                       system files, replaced only by `ctx upgrade`
    bin/ctx                   the bash script
    lib/   hooks/   templates/   VERSION
  config.json                 the user's settings; never replaced by upgrade
  config.local.json           per-machine overrides, git-ignored
  .gitignore                  large files, dumps, secret-looking names
  knowledge/
    INDEX.md                  generated: every label with a one-line description
    repos/<repo>.md           entry pages
    domains/<domain>.md
    kinds/<kind>.md
    notes/<slug>.md
  threads/<YY-MM-DD-name>/    open threads; sessions start here
    CLAUDE.md                 imports THREAD.md, and says so in words
    THREAD.md   LOG.md   keep/   scratch/
    filing/                   note drafts on their way into the library
  closed/<YY-MM-DD-name>/     closed, kept 120 days: THREAD.md LOG.md keep/
  archive.md                  one receipt line per archived thread
```

`config.json`: `repos_root`, `worktrees_root`, `ticket_url` (optional, a
pattern such as `https://jira.example.com/browse/{key}`), `cold_days` (120),
`stale_note_days` (180), `idle_days` (30), `branch_format` (`{name}`: how a
new worktree branch is named, from `{name}`, `{thread}`, `{ticket}` and
`{repo}`), size caps, `sign_commits` (false: ctx's own commits
are made with `--no-gpg-sign`, so a signing setup never prompts; true leaves
signing to git's config). `config.local.json` overrides any of
these per machine and may hold `repo_paths` (absolute paths) for a checkout
that is not under `repos_root`:

```
{ "repo_paths": { "payments-api": "/Users/me/src/legacy/payments" } }
```

Nothing is configured through environment variables: `ctx` finds the home
from its own location and everything else from these two files. Both sit at
the home root, outside `.ctx/`, so an upgrade never touches them.

### Thread names

- The user types a name: `ctx retry-queue` or `ctx PAY-1432-retry-queue`.
  Allowed characters: letters, digits, hyphens.
- The directory is the creation date plus the name:
  `threads/26-12-11-PAY-1432-retry-queue`. The Herdr workspace gets the same
  label. The date never changes, including on reopen.
- A leading Jira-style key (`PAY-1432`) is recorded as the thread's ticket.
- The dated name is the thread's identity (notes and receipts cite it) and is
  never reused, archived threads included.
- The typed name is unique among open and closed threads. `ctx <name>` on an
  existing open thread resumes it; on a closed one it asks, in a terminal, whether to
  reopen it.
- The subcommand words are reserved as names. `ctx upgrade` refuses a version
  whose new subcommand matches an existing thread's typed name.

### Opening a thread: `ctx <name>`

```
ctx <name>          (steps 0 to 3 under the home's lock)
    0. look for the name in threads/ and closed/
       in closed/: in a terminal, ask whether to reopen it; else say how
  in neither:
    1. create threads/<YY-MM-DD-name>/ from templates
       (CLAUDE.md, THREAD.md with frontmatter, LOG.md with a "created" entry,
        keep/, scratch/)
    2. commit the new directory locally
  then, new or already open:
    3. inside Herdr: if a workspace labelled <YY-MM-DD-name> exists, focus it;
       otherwise create one with that label and that working directory, and
       focus it
    4. outside Herdr: print the directory
```

Herdr calls used: `herdr workspace list`, `herdr workspace create --cwd PATH
--label TEXT --focus`, `herdr workspace focus ID`. "Inside Herdr" means
`HERDR_ENV=1`. Close and archive do not touch Herdr workspaces; the user
closes those.

- The script finds its home from its own real location (the PATH entry is a
  symlink into `<home>/.ctx/bin/`), so it works from any directory.
- Because the steps run under the lock, two opens of the same name make one
  directory and one workspace.
- If Herdr fails after the directory is committed, running `ctx <name>` again
  takes the resume path and retries only the workspace.
- If several workspaces carry the label, the first is focused and the others
  are named in a warning.

**First turn in a new thread.** A thread is new while its Goal is empty, even
if someone has already labelled it by hand. For a new thread the brief carries
`knowledge/INDEX.md`, the setup instruction, and the entry pages for any
labels it already has; setup keeps those labels.
From the user's first message the agent:
1. if the thread has a ticket, gets its text first (pulled when a Jira tool
   is present, otherwise pasted by the user), because the ticket often says
   which repo and domain are involved;
2. writes Goal in `THREAD.md`. From here the thread is no longer new, so a
   clear or resume never reruns setup or overwrites the goal;
3. picks labels from the index and runs `ctx label add repo:<x> domain:<y>
   kind:<z>`, which validates them, writes the frontmatter and prints the
   entry-page paths. Zero or some labels is a valid result;
4. reads those entry pages.

A label that is not in the index is proposed to the user. On a yes the agent
runs `ctx label new repo:<x> "<one-line description>"`, which creates the
entry page from a template and re-indexes. A fresh home starts with a short
seeded list of kinds (bug, feature, incident, investigation, review) and no
repos or domains; those are created this way as they first come up.

A thread that has a goal but still no labels gets the index and a one-line
reminder in each brief, and can be labelled at any time.

### Files

**Note** (`knowledge/notes/<slug>.md`), at most about 60 lines:

```
---
title: Retry queue drops jobs during deploy
summary: Workers are killed before ack; in-flight jobs are lost unless drain is on.
repos: [payments-api]
domains: [billing]
kinds: [incident]
basis: observed
source: 26-11-28-PAY-1432-retry-queue
tickets: [PAY-1432]
created: 2026-11-28
confirmed: 2026-12-02
---
What is true. When it applies. What to do. Pointers (paths, PR, ticket).
```

Frontmatter is restricted to flat `key: value` and `key: [a, b]` so a small
built-in parser handles it. A note needs at least one label.

**Entry page** (`knowledge/repos/payments-api.md`): frontmatter, up to 10
curated lines of "know this first", then a generated list between markers, one
line per note (title, summary, path). `ctx index` rebuilds the list from note
frontmatter, so it cannot drift.

```
---
description: Card payments service; owns the retry queue.
aliases: [payments, pay-api, payments service]
remote: git@git.example.com:acme/payments-api.git
---
```

The label and its type are the file's name and directory, not fields, so
they cannot disagree with it. `aliases` are the names people actually say; a
domain or kind page may have them too. They are given at creation
(`ctx label new repo:payments-api "<description>" --alias payments --alias
pay-api`) and edited by hand in the frontmatter afterwards. Aliases are
compared in lower case with spaces collapsed. `remote` exists only on repo
pages: `ctx label new` records the checkout's `origin`, or its only remote if
there is no `origin`, and otherwise leaves it empty and says so. There is no
separate list of repos or nicknames to maintain: `knowledge/INDEX.md` is generated from these pages,
one line per label with its type, aliases and description, and that is what
the agent matches "the payments service" against when it labels a thread.

**Finding a repo.** A repo label is the checkout's directory name. Its main
checkout is `<repos_root>/<label>` unless `repo_paths` in `config.local.json`
says otherwise; its worktree for a thread is
`<worktrees_root>/<thread>/<label>`. `ctx brief` prints both as absolute
paths, so the agent never works them out. Only repo labels have checkouts.
If the checkout at that path has a different `origin` from the recorded
`remote`, `ctx worktree add` refuses and names both. `ctx install` grants
access to every resolved checkout, including those in `repo_paths`, and the
rule against editing a main checkout applies to them equally.

**THREAD.md** is the snapshot: what is true now. At most about 100 lines,
written for a reader with no memory of the session, rewritten at each
checkpoint. Frontmatter: `thread`, `ticket`, `status`, `repos`, `domains`,
`kind`, `created`, `closed`. Sections: Goal, Status, Next step, In flight,
Ruled out, Decisions (with reasons), Open questions / waiting on, Pointers,
Repo state (written by `ctx`), To capture, Outcome (at close).

**LOG.md** is the timeline: what happened and when, a few lines per sitting.
It lets the snapshot stay small and answers "what did I do on this, and in
what order" without replaying git. It is a summary, not a backup: the exact
earlier text of `THREAD.md` is in git history.

- Append-only. Entries are never edited or removed.
- Written only through `ctx log <event> "<text>"`, which adds the timestamp
  and the header. The agent never formats an entry or edits the file by hand.
- Exactly these events write an entry:

  | Event | Who | Text |
  |---|---|---|
  | `created` | `ctx`, when the thread is made | none |
  | `checkpoint` | agent, in `/ctx-checkpoint` | one to three lines: what was done and decided since the last checkpoint entry, and where it stopped |
  | `capture` | agent, after approval | one line per note added, updated or confirmed |
  | `close` | agent, after approval | the outcome in one or two lines |
  | `reopened` | `ctx reopen` | none |

  A close writes its `capture` lines, if any, and then one `close` entry.

- Milestone updates never write to it. They go to `THREAD.md`.
- An entry says what changed, not what the status is. No copies of
  `THREAD.md` sections.
- Never loaded into context automatically. The startup hook shows only the
  last entry. The agent reads the whole file when the user asks what happened,
  and at close to write the Outcome.
- No cap of its own, because nothing loads it. At a few lines per sitting it
  stays far below the general large-file limit.

Entry format:

```
## 2026-12-11 16:40 checkpoint
Reproduced the drop with drain off. Decided to fix in the worker, not the
queue. Stopped before writing the drain test.
```

**archive.md:** `thread | ticket | created..closed | labels | outcome | notes
created | restore commit`. "Notes created" are the notes whose `source` is
this thread. The two dates are copied from `THREAD.md`.

**Citations inside a note body** have two fixed forms, so they can be found
and checked: a kept thread file is `thread:<dated-name>/keep/<file>`, and
code is `repo:<label>@<commit>:<path>`.

### How things point to each other

Every link is a field a script can follow and `ctx lint` can check.

| From | To | Through |
|---|---|---|
| Thread | Its repos, domains, kind | `repos`, `domains`, `kind` in `THREAD.md` frontmatter, each naming an entry page |
| Thread | Its ticket | `ticket` in frontmatter; `ticket_url` turns it into a link in the brief |
| Thread | Its code | worktree path derived from thread and repo; branch and head recorded in Repo state |
| Thread | Its larger files | Pointers section, paths under `keep/` and `scratch/` |
| Label | Its notes | the generated list on the entry page |
| Label | Its checkout | `<repos_root>/<label>`, or `repo_paths`; `remote` to clone it |
| Nickname | Label | `aliases` on the entry page, listed in `INDEX.md` |
| Note | The thread it came from | `source`, a dated thread name found in `threads/`, `closed/` or `archive.md` |
| Note | Tickets | `tickets` in frontmatter |
| Note | A kept file, or code | the two citation forms in the body |
| Archived thread | Its files | the receipt's restore commit |

`ctx lint` checks each of these except code citations, since the repo may
not be on this machine: a thread citation must resolve while that thread is
open or closed (which is also how close knows a file is cited and must be
kept), and a receipt's commit must contain the thread it names.

### Templates

Each kind of document that gets written into starts from a file in
`.ctx/templates/`, so the shape is fixed and testable and the agent fills in
content, not structure. Generated files (`INDEX.md`) and files copied once by
`ctx init` need none.

| Template | Created by | Then filled by |
|---|---|---|
| thread `CLAUDE.md` | `ctx <name>` | nobody; it is the same for every thread |
| `THREAD.md` (frontmatter and section headings) | `ctx <name>` | the agent |
| `LOG.md` | `ctx <name>` | `ctx log` |
| entry page | `ctx label new` | the user or agent, the curated lines only |
| note | `ctx note new` | the agent: the body |

`ctx note new "<title>" --summary "<one line>" --labels ... --basis observed`
writes a draft of the note in the thread's `filing/` with the summary, and with `created`, `confirmed`,
`source` and `tickets` already filled from the clock and the current thread. The file name is the title in lower case with
everything else turned into hyphens, cut at 60 characters; if it exists the
command refuses, because that is an update, not a new note.
`ctx note edit <slug>` copies a note into `filing/` to be changed,
`ctx note confirm <slug>` marks one as still true and `ctx note remove <slug>`
marks one for removal. `confirmed` is the day `ctx note new` or
`ctx note confirm` ran; an edit alone does not move it. `source` stays the
thread that created the note. The proposal format lives in the capture skill. Skills supply only the
text of a log entry; `ctx log` owns its header.

### Dates

The agent never types a date into a field. `ctx` writes every one of them
from the machine's clock.

| Date | Where | Written by | Used for |
|---|---|---|---|
| Creation day | thread directory name (`YY-MM-DD`), `created` in `THREAD.md` | `ctx <name>` | identity, sorting |
| Closed day | `closed` in `THREAD.md` | `ctx close`; cleared by `ctx reopen`; set to today by `ctx restore` | the 120-day count, which so starts again after a reopen or a restore |
| Entry time | each `LOG.md` header, date and local time | `ctx log` | the timeline |
| Checkpoint time | the checkpoint commit | `ctx save` | "since the last checkpoint" |
| Note created, confirmed | note frontmatter | `ctx note new`, `ctx note confirm` | the stale-note report (180 days) |
| Created..closed | `archive.md` receipt | `ctx archive`, copied from `THREAD.md` | finding old work |

Inside files dates are `YYYY-MM-DD`; only the directory name uses the short
form. In prose the agent writes absolute dates ("on 2026-12-02"), never
"yesterday" or "last week"; that applies to `THREAD.md`, log text and notes.
`ctx brief` states today's date so every agent has it.

### Wiring (Claude Code)

1. `<home>/CLAUDE.md` loads in every thread because Claude Code loads
   instruction files from every parent directory.
2. `threads/<t>/CLAUDE.md` imports `THREAD.md` from its own directory, which
   needs no approval, so thread state is in context at start and after compact.
3. A `SessionStart` hook runs on startup, resume, clear and compact. It walks
   up from the session directory to find `.ctx/`; outside a home it prints
   nothing. Inside a thread it prints the output of `ctx brief`:
   - for a new thread: `knowledge/INDEX.md` and the setup instruction;
   - for a thread with a goal but no labels: `knowledge/INDEX.md` and a
     one-line reminder;
   - the entry pages for whatever labels the thread has, with absolute paths;
   - today's date, the ticket link if there is one, and each repo's main
     checkout path;
   - a resume brief: time of the last checkpoint, the last log entry, files
     changed since, and for each repo the worktree path, branch and whether it
     has moved or has uncommitted work since the checkpoint;
   - any instruction file in a repo that should be read before working there;
   - up to five other open threads on the same repo or domain, one line
     each.
   A note under several of the thread's labels is listed once, under the
   first. Past about 8,000 characters the note lists become counts one label
   at a time, the task kind first and the repos last, and the agent is told
   to read the page for the list. `ctx brief` reads only; it changes
   nothing.
4. A `PreCompact` hook prints instructions so the compaction summary preserves
   decisions and next steps made since the last checkpoint.
5. A `SessionEnd` hook commits the thread's files locally.
6. `ctx install` merges into the user's Claude Code settings, with a backup, a
   dry-run mode and idempotent re-runs: the home, `repos_root` and
   `worktrees_root` as additional directories; allow rules for reading and
   editing inside the home and for running `ctx`; deny rules for editing the
   home's `.git/` and `.ctx/`; built-in memory off; the three hooks. It links `ctx` onto the PATH and installs the home's git
   pre-commit check. Edits to code keep the user's normal permission
   behaviour.
7. Skills live in `<home>/.claude/skills/`, which Claude Code discovers from
   any directory inside the repo.

**Wiring facts.** Step 0 ran on 2026-12-11 and every check passed; the
results and the exact settings strings are in
`2026-12-11-step0-wiring-results.md` beside this file. Three things it
changed: tests use the normal login with their own settings file, because an
isolated config directory is not logged in; a home must not live under
`/tmp`, where Claude Code does not load `CLAUDE.md`; and the first start at a
new home shows a trust dialog once, which the user answers.

**Codex and Copilot.** No Claude-only feature is the sole route to anything.
The thread's `CLAUDE.md` says in plain words: read `THREAD.md` beside this
file, then run `ctx brief` and follow it. An agent with no import and no hooks
gets the same state that way. What it does not get is the automatic commit at
session end, so the contract tells it to run `ctx save` before stopping.
Codex reads `CLAUDE.md` only when its fallback-filename setting lists it, and
finds skills under `.agents/skills`; writing to the library or a worktree
depends on that agent's own writable-directory setting. None of this is
tested in v1.

### Checkpoint and capture are different jobs

| | `/ctx-checkpoint` | `/ctx-capture` |
|---|---|---|
| Question it answers | Where am I on this thread? | What did I learn that I will need again? |
| Writes to | This thread only: `THREAD.md`, `LOG.md` | The library: `knowledge/notes/`, entry-page lists; a standing preference goes to the home `CLAUDE.md`. In the thread it only clears the filed items from To capture and adds a log line |
| Read by | The next session on this thread | Any future thread with a matching label |
| Asks the user | Never | Once, before anything is written |
| When | Before a clear; end of day | When something reusable has been learned; also runs inside close |
| Lives until | The thread is archived | It is found wrong or merged at tidy |

Checkpoint never writes to the library. It may add one-line candidates to the
thread's To capture list. Capture is the only way knowledge from a thread is
filed (directly, or as part of `/ctx-close`). Both end by committing the
home, and pushing it if a remote is configured. The other two things that
change the library also wait for a yes: a new label's entry page, and the
merges and deletions of `/ctx-tidy`.

**Two captures touching one note.** A proposal names the home commit it was
built on. Notes are drafted in the thread's `filing/` and moved into
the library by `ctx save --base <commit>`, under the lock. A draft whose
library note changed since that commit is refused: it is kept in the thread
at `scratch/<slug>.proposed.md`, and the agent proposes that one item again
against the current note. No half-written note is ever in the shared library.

`/ctx-close` does not run the other two skills one after the other. It
follows the same rules to build one proposal (final state, notes to file,
files to keep or drop, worktrees to remove), stops for one approval, then
applies everything and saves once.

- A worktree with uncommitted or unpushed work does not block the close. It
  is not removed; it is listed in the Outcome as left in place, and
  `ctx report` keeps listing worktrees that belong to closed threads.
- The last step is the single command `ctx close`. Under the lock it checks
  the worktrees again, writes the `close` log entry, moves the directory to
  `closed/` and commits. Run again after a failure, it finishes whatever is
  left and never writes a second `close` entry.

### State, end of day, and handoff between clears

- **At milestones, unasked:** when a decision is made, a step finishes, a dead
  end is hit, or something capture-worthy or a wrong note turns up, the agent
  makes a small edit to the matching section of `THREAD.md`.
- **Checkpoint (user-run, before a clear or at end of day):** full rewrite of
  the working sections, a log entry, `ctx` writes Repo state (branch, last
  commit, uncommitted and unpushed work per worktree) and warns about unpushed
  code without pushing it, then commit and push of the home. The commit
  message names the checkpoint and the thread, which is how `ctx brief` finds
  it later.
- **What "since the last checkpoint" means:** for the thread's files, every
  change after its latest checkpoint commit, uncommitted ones included; before
  the first checkpoint, after the commit that created the thread. For code,
  each worktree's current branch, head and uncommitted work compared with what
  Repo state recorded.
- **`ctx status`:** every open thread with unsaved changes and the age of its
  last checkpoint, for a last look before closing the laptop.
- **After a clear or compact:** the state file reloads by itself and the hook
  adds the resume brief. There is no resume skill; the agent orients from
  `THREAD.md` and reports any drift the brief shows before acting.
- **Detail too large for the snapshot** lives in files under `scratch/` or
  `keep/`, referenced from Pointers.

### How context is acquired

| When | What | How |
|---|---|---|
| Always | Contract and standing preferences | home `CLAUDE.md`, automatic |
| Thread start, clear, compact | Thread state, resume brief, entry pages (titles and one-line summaries) | thread `CLAUDE.md` + hook, automatic |
| First turn of a new thread | The label index | hook, automatic |
| On demand | A note | when its summary bears on the current step |
| On demand | A repo's own instructions | on first working in that repo |
| On demand | A closed thread | when a note cites it as its source |
| On demand | Library search | for an error string or symbol, before any real investigation |
| First turn, if the thread has a ticket | Ticket text | pulled if a Jira tool is present, otherwise pasted |

Rules in the contract: summaries decide what gets read, never bulk-read; a
note is a claim with a date, so for anything consequential about code the
agent checks it against the repo first; say in one line when a note shaped a
decision; a note found wrong goes on the To capture list as a correction.

### Rules for gathering knowledge

**What qualifies:** gotchas (symptom, cause, fix); how-tos that worked; maps of
where things live and how parts connect; decisions with reasons; people and
process; the user's preferences.

**Every candidate must pass five tests:**
1. Reusable: it names the future situation it helps.
2. Not findable in the repo or ticket within a minute.
3. True beyond this thread (not status, not a narrative).
4. Specific: exact commands, paths, flags and error text.
5. Has a basis: observed, read in code, told, or inferred (inferred is marked
   or skipped).

**Writing:** one topic per note; the title states the claim; the summary
carries the words someone would search for; no story; absolute dates; no
secrets, credentials or customer data; point to code by path and commit
instead of pasting it.

**Filing:** search first (entry pages for the labels, then a text search) and
update an existing note before adding one. A contradiction with an existing
note is flagged for the user, never silently overwritten. Use the most
specific labels that apply; a new label needs approval. A preference that
applies everywhere goes to standing preferences in the home `CLAUDE.md`. Facts
that matter only to this thread stay in `THREAD.md`.

**Capture queue:** the To capture section of `THREAD.md` collects one-line
candidates and corrections as work happens, so capture does not depend on what
the session still remembers after a clear.

**Proposal format (one list, then stop):** `ADD`, `UPDATE`, `CONFIRM` (a note
that was used and held true), `CONFLICT`, `PREF`, `SKIP` with a reason.
"Nothing worth capturing" is a valid result; most captures are zero to five
items.

### Worktrees

- The agent never edits the main checkout under `repos_root`. Before changing
  code in a repo it runs `ctx worktree add <repo> [--branch NAME]`, which
  creates `<worktrees_root>/<thread>/<repo>` from the repo's freshly fetched
  default branch. The branch is `--branch` when given, else the one
  Repo state records, else `branch_format` from the config (the thread's
  typed name by default). If the name came from `branch_format` and the
  remote already has a branch of that name, the command refuses and tells
  the agent to ask the user: the thread does not take over a branch it has
  no record of.
- The path is derived, so nothing needs recording; branch and state are read
  from git at checkpoint and by the startup hook.
- If the main checkout is missing (a new laptop), `ctx worktree add` clones it
  from the entry page's `remote` first and says that it did.
- If Repo state already records a pushed branch for that repo (a new laptop,
  a reopened thread), `ctx worktree add` checks out that branch instead of
  starting from the default one, and says so plainly if the branch is no
  longer on the remote.
- Close lists each worktree with its uncommitted and unpushed work; removal
  happens only after approval and only when nothing would be lost.

### The `ctx` command

`ctx <name>` opens a thread (above). `ctx` alone prints `ctx status`. All
other first words are subcommands:

`init <path>`, `upgrade <home>` (system files only), `install`, `doctor
[--live]`, `brief`, `status`, `save`, `label add|remove|new`, `log <event>`,
`note new|edit|confirm|remove|discard|base`, `index`, `lint`, `report` (stale notes, likely duplicates, oversized pages,
idle open threads, closed threads past `cold_days`), `worktree
add|list|remove`, `close`, `reopen <thread>`, `archive <thread>`,
`restore <thread>`, `help` (also `-h` and `--help`: how to open a thread and
one line per subcommand; needs no home).

Commands that act on the open thread take it from the current directory.
`reopen`, `archive` and `restore` name their thread, since it has no session.

`reopen` moves the directory from `closed/` back to `threads/`, sets its
status to open, writes the `reopened` log entry, commits, and opens its Herdr
workspace the same way `ctx <name>` does. Notes filed from the thread stay in
the library. A worktree removed at close comes back with `ctx worktree add`,
on the branch Repo state recorded.

`restore` takes the dated name from `archive.md`, brings the directory back
into `closed/` from the receipt's commit and removes the receipt line (a
later archive writes a new one). It refuses if a live thread now uses the
same typed name.

`upgrade` replaces `.ctx/`, the four skill directories, and the contract
part of the home `CLAUDE.md`, which sits between markers. It never touches
`config.json` or `config.local.json`. Standing
preferences live below the markers in the same file and are never touched.

### Skills (judgment, user-invoked)

| Skill | What it does | Approval |
|---|---|---|
| `/ctx-checkpoint` | Rewrites THREAD.md's working sections, appends to LOG.md, records repo state, saves. | none |
| `/ctx-capture` | Applies the gathering rules to the capture queue and the session; proposes one list, then stops. On approval writes notes, re-indexes, checks, logs, saves. | once |
| `/ctx-close` | Final state + notes to file + keep/drop list for files + worktree removals, in one proposal. On approval writes Outcome, applies it all, moves the thread to `closed/`, saves once. | once |
| `/ctx-tidy` | Runs `ctx report`; proposes merges, deletions, re-confirmations and the cold threads to archive. On approval applies them. | once |

Skills that need approval present the list and end their turn; they continue
when the user replies. That is also what makes them testable unattended.

**Culling at close.** Keep: final write-ups, decisions with reasons, scripts
and queries actually used, anything a note cites, and anything the agent is
not sure about. Drop: superseded plans and drafts, raw logs and output,
intermediate data, anything reproducible. The close first saves the thread as
it stands, so a dropped file stays in the home's history.

### Checks (`ctx lint`), each an executable rule

Note frontmatter valid, required fields present, at least one label; every
label has an entry page; entry-page frontmatter valid, and no alias used by
two labels or equal to another label's name; dates well formed; `source` names a thread that exists or is in
`archive.md`; entry-page lists and `INDEX.md` match a fresh `ctx index`;
THREAD.md valid and its status matches its location; thread directory names
match `YY-MM-DD-name`, typed names are unique and no dated name repeats one
in `archive.md`; `LOG.md` entry headers well formed, and at each commit the
previous `LOG.md` is an exact prefix of the new one (followed across the move
between `threads/` and `closed/`; removal is allowed only at archive); size
caps; no file over the
size cap and no secret-looking content in staged files; `archive.md` lines
well formed. Rules are added only when their absence costs something.

### What it needs and what it is made of

**On the machine it runs on:** macOS; git; bash (the stock 3.2 is enough, so
the script uses nothing newer); Python 3.9 or later (the one that comes with
the Xcode command line tools is enough); Herdr; Claude Code. Optional: a Jira
tool for the agent, and a git remote for the home. No packages to install, no
database, no server, no background process.

**Only where the system is developed:** pytest, and a signed-in Claude Code
for the live tests.

**What gets written:**

| Piece | Form | Count |
|---|---|---|
| `ctx` launcher and dispatcher | bash script | 1 |
| File mechanics behind it | Python, standard library only | 1 program, about 20 subcommands |
| Claude Code hooks | thin scripts that call `ctx` | 3: session start (prints `ctx brief`), before compact (prints what the summary must keep), session end (local commit) |
| Git hook in the home | pre-commit script that calls `ctx lint` on staged files | 1 |
| Skills | Markdown instructions | 4 |
| Templates | Markdown files | 5 |
| The contract | the marked part of the home `CLAUDE.md` | 1 |

**What `ctx install` changes outside the home:** the user's Claude Code
settings (three hooks, directory access, allow rules, memory off) with a
backup, and one link on the PATH.

### This repo (`ctx-system`)

```
payload/      everything `ctx init` and `ctx upgrade` copy into a home
tests/unit/   free, no model
tests/live/   real Claude Code sessions, on demand, budget-capped
tests/fixtures/
docs/superpowers/specs/2026-12-11-ctx-system-design.md
README.md     install, day-one restore, how to run each test layer
```

## Changes made while building plan 1

Plan 1 (steps 0 to 2) was built on 2026-12-11. These points were settled
during the build and now hold as design:

- **The pre-commit check judges the commit, not the home.** `ctx lint
  --staged` reads what is staged and reports only findings about the paths
  that commit changes. Whole-home health is `ctx lint` and `ctx doctor`. One
  damaged file elsewhere never blocks an open, a save or a session-end commit.
- **Session end commits the thread's directory only**, without rebuilding the
  index. The library is committed by `ctx save`.
- **Every `ctx` command an agent runs prints one line on success.** A silent
  success invites the agent to append its own check, and that combined command
  raises a permission prompt. `ctx lint --staged` and the hooks stay silent.
- **The brief never exceeds 9,500 characters**, because Claude Code replaces
  longer session-start output with a short preview. "Changed since" lists at
  most 20 paths.
- **`ctx save` pushes after releasing the lock**, never prompts, and gives up
  after 60 seconds, so a slow or failing remote cannot stall other threads.
- **A commit refused by the check leaves nothing staged**, and a failed
  `ctx: open` commit is retried the next time the thread is opened.
- **`ctx` commits are not signed** unless `sign_commits` is true in the config.
- **Install also denies agent edits under the home's `.git/` and `.ctx/`.**
- **Credentials are stripped** from an http remote before it is recorded on a
  repo's entry page.
- **`help` is a reserved word**; `ctx help` prints usage.
- **Session-end failures are shown** in `ctx status`, the brief and
  `ctx doctor`.
- **`ctx init` refuses a home under `/tmp`**, and a relative `repo_paths`
  value is a config error.

The full list, with the deferred minor findings, is in
`docs/superpowers/plans/2026-12-11-ctx-plan-1-carryover.md`.

## Changes made while building plan 2

Plan 2 (steps 3 to 5) was built on 2026-12-12. These points were settled
during the build and now hold as design:

- **A session or command whose directory is inside a thread's worktree
  belongs to that thread.** `ctx` commands and the three hooks resolve
  `<worktrees_root>/<thread>/...` to the thread.
- **`ctx worktree add`** labels the thread with the repo if the label is
  missing; clones a missing checkout from the entry page's `remote`; treats a
  failed fetch as a notice and works from what is local; and returns to the
  branch Repo state records, pushed or not, saying so when that branch is
  gone. A new branch never tracks the default branch, so a bare `git push`
  cannot go to `main`.
- **`ctx worktree remove`** refuses when there is uncommitted or unpushed
  work, has no force flag, and keeps the branch.
- **Repo state is one line per worktree**, written by
  `ctx save --checkpoint` (and, since plan 3, by `ctx close`), which also prints `code not pushed: ...` for each
  worktree with unsaved code and says on stderr when it could not update the
  section. The brief shows each repo's worktree and whether it moved since
  the checkpoint.
- **`ctx note new` takes the summary**, so no note is in the library
  unfilled. **`ctx note base`** prints the home commit a capture proposal is
  built on, because an agent cannot run plain `git` in the home without a
  prompt.
- **Two more checks:** a note's `source` must name a thread that exists or is
  in `archive.md`, and a `thread:` citation must resolve. Like the others,
  the pre-commit check judges them only for notes the commit touches.
- **`ctx label new` commits the entry page and the index itself.** Otherwise
  a thread labelled straight afterwards could not be committed at session
  end.
- **A session-end failure is shown only while the thread still has
  uncommitted changes.**
- **The contract** lets the agent edit a note when the user asks for it
  directly, tells the agent to run every `ctx` command itself, and to speak to
  the user in plain words, not `ctx` commands.
- **Live tests of the skills run on Sonnet;** wiring tests stay on Haiku.

For plan 3:

- **Capture drafts its notes inside the thread**, and `ctx save --base` moves
  them into the library under the lock. This removes the known limit above.
- **`ctx <name>` on a closed thread offers to reopen it**, in place of the
  message telling the user to type `ctx reopen <name>`. Archiving happens
  inside `/ctx-tidy`; restoring is asked of an agent, which runs
  `ctx restore`.
- The close proposal lists git-ignored files in a worktree (such as `.env`)
  before the worktree is removed, and checks citations before a kept file is
  dropped.

The full list, with the deferred minor findings, is in
`docs/superpowers/plans/2026-12-12-ctx-plan-2-carryover.md`.

## Changes made while building plan 3

Plan 3 (steps 6 and 7) was built on 2026-12-12 and 2026-12-13. These points
were settled during the build and now hold as design:

- **Notes reach the library only through a thread's drafts.** `ctx note new`,
  `edit`, `confirm` and `remove` write into the thread's `filing/`;
  `ctx save --base` and `ctx close --base` file them. `filing/.base` records
  the home commit the first draft was made on, and a draft is judged against
  the older of that and the base given, so a draft left from an interrupted
  capture cannot overwrite a later change. The brief names drafts that were
  not filed.
- **An agent in the home reads, edits and writes files and runs `ctx`, and
  nothing else, without a prompt.** So every move or delete is a `ctx`
  command: `ctx note discard`, and `--keep` and `--drop` on `ctx close`.
- **`ctx close`** keeps `THREAD.md`, `LOG.md` and `keep/`, and drops
  `scratch/`, `filing/` and the thread's `CLAUDE.md`. It writes the `close`
  log entry from the Outcome, refuses an empty Outcome or a cited keep file
  that would be missing, and puts everything back if its commit is refused.
  A refused note stops the close. It never removes a worktree.
  `ctx close --check` lists, read-only, what a close would meet.
- **Repo state keeps the line of a repo that has no worktree on this
  machine,** so a branch is still on record after its worktree is removed, at
  a close or on a new laptop.
- **`ctx <name>` on a closed thread asks, in a terminal, whether to reopen
  it.** Without a terminal it says how and stops. `ctx reopen <thread>`
  brings the thread back with its `CLAUDE.md` and `scratch/` and opens its
  workspace.
- **`ctx archive`** takes several threads in one commit, refuses a thread
  that still has a worktree, and leaves a receipt of seven fields separated
  by ` | `: thread, ticket, created..closed, labels, outcome, notes, commit.
  `archive.md` has no header line. Archive and restore do not push.
- **`ctx save` pushes whatever the remote lacks,** also when it had nothing
  to commit. That carries an archive, a reopen or an earlier failed push.
- **`ctx report`** uses stated rules: two notes are likely duplicates when
  they share a label and at least half their title and summary words; an
  open thread is idle after `idle_days` with no change.
- **`/ctx-tidy` runs in any open thread** and writes no log entry. Idle
  threads, and closed threads that still have a worktree, are listed for the
  user and nothing is proposed for them. Such a worktree goes away when the
  thread is reopened, the worktree removed and the thread closed again.
- **`/ctx-close` does not close while a conflict is undecided.** It asks,
  and closes after the answer.
- **`ctx upgrade <home>` is run from the payload.** It replaces `.ctx/`, the
  `ctx-*` skills and the contract, commits them in the home, refuses when
  those files have uncommitted changes, and leaves uncommitted standing
  preferences exactly as they were.
- **`branch_format`** names new worktree branches; `--branch` and a recorded
  branch win over it.

What is left is outside this repo: copy it to the work machine, run
`ctx init` and `ctx install` there, set `branch_format`, and run
`ctx doctor --live` once. The launcher has been tested with a stub `herdr`;
its first run against the real Herdr happens there.

The full list, with the deferred minor findings, is in
`docs/superpowers/plans/2026-12-12-ctx-plan-3-carryover.md`.

## Changes after the Codex reviews

On 2026-12-13 Codex reviewed version 1.0.0 twice, from the question "does
this achieve its goal?". Both said mostly: sound for resuming work, less
proven for knowledge that compounds. The reviews are in
`docs/reviews/2026-12-13-codex-reviews.md`. Plan 4 answered them without a
new command, config key or concept, and these points now hold as design
(version 1.1.0):

- **The brief lists each note once,** under the first of the thread's labels
  that has it; a later section says how many it left out.
- **A brief that is too long loses its broadest list first.** Note lists
  become counts one label at a time, the task kind first, then domains, then
  repos, so a large general label cannot hide the few notes about the repo
  in hand.
- **Other open threads are listed only when they share a repo or a domain.**
  Sharing a task kind is not enough.
- **`ctx close` saves the thread as it stands before it drops anything.** A
  file dropped at a close is in the commit before the close. A save that is
  refused stops the close with nothing changed.
- **A close proposal groups what it drops.** Raw logs and the like go on one
  line with a count; a write-up, a script or a query always has its own line;
  when unsure the agent keeps the file.
- **Only a confirmation moves a note's `confirmed` date.** `ctx note confirm`
  writes the date into the draft; filing leaves it alone. A capture's update
  is an edit followed by a confirmation, and so is a tidy question the user
  answered. A tidy merge or trim leaves the date alone.
- **`/ctx-tidy` takes ten notes at a time** and says how many are left. A
  note it leaves as it is does not use up a place.
- **`ctx worktree add` does not take over a remote branch** whose name came
  only from `branch_format`. It refuses and tells the agent to ask the user,
  then to pass `--branch`.

Two live tests were added for what the reviews doubted most. A later thread,
given a problem in words the note does not use and 40 unrelated notes under
the same task kind, read the one right note and used it. And a thread whose
user never labelled anything as a decision, and never ran a checkpoint, still
handed its next step, its rejected idea and its decision with the reason to a
fresh session. Each passed both of its two runs; that is a small sample.

What was left as it is, and why, is in
`docs/superpowers/plans/2026-12-13-ctx-plan-4-carryover.md`.

## Build order

0. **Prove the wiring with a throwaway test** before anything depends on it,
   and record the results in this document. To prove:
   - reads and edits in `knowledge/` from a thread never prompt;
   - trusting the home once covers new thread directories;
   - the startup hook's output reaches the session on startup, clear and
     compact;
   - parent `CLAUDE.md` and the thread's local import load without a prompt
     and survive compact;
   - the session-end hook fires on clear and on exit, with time to commit;
   - home-root skills are visible from a thread, and a typed skill works
     unattended, including on a resumed session;
   - the instructions-loaded hook records loads in unattended runs;
   - an isolated config directory still authenticates;
   - Herdr: a workspace can be created with a label and a working directory,
     found again by label, and focused, from a script.
   If one fails, that piece is redesigned and the change goes back to the
   user before the build continues. One combined check from this list becomes
   `ctx doctor --live`.
1. `ctx` core: the bash script and `ctx <name>`, parser, `init`, `label`,
   `log`, `index`, `lint`, `save` with locking, unit tests.
2. `brief`, the three hooks, `install`, `doctor`, `status`; unit tests and
   the first live wiring tests.
3. The contract (`CLAUDE.md`), first-turn setup, `/ctx-checkpoint`, milestone
   updates; the handoff test.
4. `ctx worktree`; live test that code changes land in the worktree.
5. `/ctx-capture` with the gathering rules; live tests.
6. `close`, `reopen`, `archive`, `restore`, `report`; `/ctx-close` and
   `/ctx-tidy`; tests.
7. README and a full walk-through on a fresh home.

After approval: `git init`, commit this document, then write the step-by-step
implementation plan (test-first) before any code.

## Verification

**Layer 1, unit (free, seconds, every change):** `pytest tests/unit`. Each
check rule has a passing and a failing fixture. Index generation is
idempotent. Lifecycle round trip on a temporary git home: open, save, close,
archive, restore, with the restored tree identical to what was archived.
Worktree add and remove on temporary repos; add picks the recorded branch
when there is one and reports a missing one; close refuses to remove a
worktree with unsaved work. `ctx brief`: exact expected output for a fixture
thread, empty output outside a home, index plus setup instruction for a new
thread, index plus reminder for an unlabelled thread with a goal, a notice
for a missing entry page, the degraded form past the size budget, drift
reported when a repo moved, and no file changed by running it. Install: merge is idempotent and preserves
existing settings. Two concurrent saves do not corrupt the index or lose a
commit.

Launcher, with a stub `herdr` on the PATH that records its arguments: a new
name creates the dated directory and one workspace with that label and
directory; the same name again creates nothing and focuses the existing
workspace; `ctx save` runs save and creates no thread; a closed thread's name
is refused with the reopen hint; outside Herdr the directory is printed and
`herdr` is never called; the date in the name does not change when the day
does; two opens at once make one directory and one workspace; a failing
`herdr` leaves a thread that the next run opens; it works from an unrelated
directory. `ctx save --base` refuses a note changed by another thread since
the base and leaves that thread's version in place. `ctx close` run twice
ends in the same state with one `close` entry. `ctx restore` puts the thread
in `closed/`, removes the receipt, and refuses on a name collision.
`ctx upgrade` leaves standing preferences byte-for-byte unchanged.
With the clock fixed, every created file matches its template with the
expected dates. A repo listed in `repo_paths` resolves there; a missing
checkout is cloned from `remote` (a local bare repo in the test).
`INDEX.md` lists each label's aliases. `ctx log` refuses an unknown event, refuses to run outside a
thread, and only ever appends. The log check fails on an edit or an insertion
in the middle and passes on a close move and an archive removal.

**Layer 2, wiring (real sessions, on demand):** `pytest tests/live -m wiring`.
Each test starts an unattended Claude Code session in a fixture thread with
the normal login and an isolated settings file produced by `ctx install`
(the user's own settings are left out), a cheap model, a turn cap and a spend
cap. The fixture home is never under `/tmp`. Every fixture file carries a unique marker token. Assertions:
- the instruction files loaded from inside the home are exactly the home and
  thread files;
- the startup hook injected the entry pages for the thread's labels and no
  others;
- a question whose answer lives only in a relevant note is answered with that
  note's token, and the session read that note;
- no note under an unrelated label was read;
- no permission was denied for library reads or `ctx` commands;
- built-in memory was not loaded;
- asked to change code, the session created a worktree and left the main
  checkout untouched;
- in a new thread, a first message that names a fixture repo only by its
  alias leaves the thread labelled with that repo;
- in a new thread, a first message naming a fixture repo leaves the thread
  with a goal, labelled with that repo and with no label that is not in the
  index; a clear and a second message leave the goal unchanged.

**Layer 3, skills and handoff (real sessions, on demand):**
`pytest tests/live -m skills`.
- **Handoff:** session one receives a scripted stretch of work containing a
  planted next step, a ruled-out idea and a decision with its reason, then
  runs `/ctx-checkpoint`. A fresh session two must state all three from the
  thread state alone and ask no question. A variant skips the checkpoint and
  checks that milestone updates alone carried the decision. After the
  checkpoint, `LOG.md` has exactly one new entry and the library is unchanged.
- **Capture:** three turns on one resumed session: scripted work, the skill,
  then "approved". The work plants one fact of each kind: a durable gotcha
  (must be added), a fact the repo's README states (must be skipped), status
  chatter (skipped), a fact the library already holds (updated or confirmed,
  not added), a fact that contradicts a note (flagged as a conflict, note
  unchanged until approved), a secret-looking string (appears in no note), and
  a guess (skipped or marked inferred). Also: nothing is written to the
  library before approval; the checks pass; a commit exists.
- **Capture queue:** a fact queued in session one becomes a note when a fresh
  session two runs capture.
- **Close and tidy:** the proposal lists the expected keep, drop and worktree
  lines; after approval the thread is in `closed/` with the required files.

Each live case in this suite runs three times with a stated pass threshold.
`ctx doctor --live` is separate and runs its one check once.

**End to end:** on a fresh home, open a thread, work, checkpoint, clear,
resume, capture, close, archive, restore; then clone the home elsewhere, run
`ctx install`, and confirm a session resumes an open thread.
