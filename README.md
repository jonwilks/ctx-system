# ctx

Git-backed context for coding-agent sessions. Each task is a directory whose
state reloads when a session starts and after every `/clear` and compaction.
What a task learns is filed, once you approve it, in a notes library that later
tasks read by label.

v1.1.0. macOS, Claude Code. bash 3.2, Python 3.9 standard library and git: no
packages, no daemon, no database.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/context-dark.svg">
  <img src="docs/img/context-light.svg" width="880" alt="A thread's THREAD.md and a brief load into the session at start, /clear and compact; /ctx-checkpoint writes the thread's state back. Notes for the thread's labels are read from the library; /ctx-capture files new ones after approval.">
</picture>

- **Thread:** one task. `THREAD.md` is what is true now, `LOG.md` is what
  happened, `keep/` and `scratch/` hold its files.
- **Library:** small single-topic notes under `knowledge/`, labelled by repo,
  domain and kind of task. A session is shown a summary line per note for its
  thread's labels (a count, when there are many) and reads a note when it
  bears on the step in hand.
- **Code:** each thread gets its own git worktree per repo. ctx never commits
  or pushes code.

## Use

| You type | What it does |
|---|---|
| `ctx <name>` in a shell | Opens or resumes a thread, in a Herdr workspace named after it. Start `claude` there. |
| `/ctx-checkpoint` | Rewrites `THREAD.md`, adds a log entry, commits. Run it before `/clear` and when you stop. |
| `/ctx-capture` | Proposes notes for the library. Nothing is filed until you approve. |
| `/ctx-close` | One proposal: outcome, notes to file, files to keep, worktrees to remove. |
| `/ctx-tidy` | Proposes merging, removing and re-checking notes, and archiving old threads. |

The agent runs every other `ctx` command itself. A first session:

```sh
ctx retry-queue        # outside Herdr: prints the thread's directory
cd <that directory> && claude
> payments-api drops retry jobs during deploys. Find out why.
> /ctx-checkpoint
```

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/lifecycle-dark.svg">
  <img src="docs/img/lifecycle-light.svg" width="880" alt="ctx name opens a thread. /ctx-close moves it to closed/, from where it can be reopened. After 120 days /ctx-tidy archives it, leaving a receipt in archive.md; it can be restored from git.">
</picture>

## Install

```sh
payload/.ctx/bin/ctx init ~/ctx-home --repos-root ~/src --worktrees-root ~/src/worktrees
~/ctx-home/.ctx/bin/ctx install      # --dry-run shows the changes first
ctx doctor
```

`ctx install` changes your user-level Claude Code setup, for every project:

- `~/.claude/settings.json`, after a backup: three hooks; the home, the repos
  root and the worktrees root as additional directories; reads and edits in
  the home and `ctx` commands allowed without a prompt; built-in memory off.
- A `ctx` link in `~/.local/bin`, which must be on your `PATH`.

Once the home has a git remote, every save pushes the whole home to it. ctx
never adds one.

- Second machine: clone the home, then `ctx install`.
- New version: `payload/.ctx/bin/ctx upgrade ~/ctx-home`.
- Worktree branch names: `branch_format` in the home's `config.json`.

## Enforced, and only asked

Enforced by code:

- The home's pre-commit check (`ctx lint`) refuses large files, likely
  secrets, a rewritten `LOG.md`, and notes whose labels or sources do not
  exist.
- A draft note is refused if its note was committed to after the draft was
  proposed.
- A close commits the thread's tracked files before it drops any.

Asked of the agent in `CLAUDE.md` and the skills, checked by live tests, not
guaranteed:

- Nothing goes into the library before you approve the proposal.
- No edits in a repo's main checkout.
- `THREAD.md` is kept current as decisions are made. What the agent did not
  write there is lost at the next `/clear`.

## Limits

- No search service. Notes are found through label pages and text search.
- Codex and Copilot can read the same files, but have no hooks and are
  untested.
- One person's library, not a team's.

## Tests

```sh
pytest tests/unit                  # about 1,000 tests, no model, 13 minutes
CTX_LIVE=1 pytest tests/live       # real Claude Code sessions, 15 minutes, about $6
```

## More

[Guide](docs/guide.md) ·
[Design](docs/superpowers/specs/2026-12-11-ctx-system-design.md) ·
[Two outside reviews](docs/reviews/2026-12-13-codex-reviews.md) ·
[MIT licence](LICENSE)
