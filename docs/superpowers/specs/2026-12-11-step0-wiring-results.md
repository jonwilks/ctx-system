# Step 0 wiring proof: results

Run on 2026-12-11 with Claude Code 2.1.337 and Herdr 0.9.5 on macOS, using the
throwaway scripts in `spike/step0/`. The spike home path contained a space on
purpose. Unattended sessions used the cheapest model.

**Outcome: all nine checks pass.** Three findings change how tests and
installation work; none changes the design's shape.

## Checks

| # | Check from the design | Result | Evidence |
|---|---|---|---|
| 1 | Reads and edits in `knowledge/` from a thread never prompt | Pass | Unattended session read and edited `knowledge/notes/n1.md`; `permission_denials` empty for both |
| 2 | Trusting the home once covers new thread directories | Pass | Trust dialog appeared once at the home root; a session started in a newly created `threads/t2` showed none |
| 3 | Startup hook output reaches the session on startup, clear and compact | Pass | `BRIEF-TOKEN` stated after each; hook log shows `source` `startup`, `clear`, `compact` |
| 4 | Parent `CLAUDE.md` and the thread's local import load without a prompt and survive compact | Pass | `HOME-TOKEN` and `THREAD-TOKEN` stated after startup, `/clear` and `/compact`; load log shows the three files, reloaded with reason `compact` |
| 5 | Session-end hook fires on clear and on exit, with time to commit | Pass | Log shows `reason` `clear` and `prompt_input_exit`, each followed by the commit finishing; commits present in git. Also fires at the end of an unattended run |
| 6 | Home-root skills visible from a thread; typed skill works unattended, fresh and resumed | Pass | `claude -p "/spike-echo"` returned the skill's token in a fresh session and with `--resume` |
| 7 | Instructions-loaded hook records loads in unattended runs | Pass | One log line per file, with path and reason |
| 8 | An isolated config directory still authenticates | **Fail as written; replaced** | `CLAUDE_CONFIG_DIR=<empty dir>` gives "Not logged in". Working replacement: normal login plus `--settings <file> --setting-sources project,local` |
| 9 | Herdr workspace created with label and directory, found by label, focused, from a script | Pass | Create, list, focus and close all worked; the new workspace's pane started in the given directory |

The before-compact hook was also checked: its output became part of the
compaction instructions (a token it asked to keep was still stated afterwards).

## Findings that change something

1. **Tests cannot use an isolated config directory.** Live tests and
   `ctx doctor --live` run with the normal login and pass their own settings
   file: `--settings <file> --setting-sources project,local`. Dropping the
   `user` source keeps the user's own hooks and settings out of the test.
2. **Claude Code does not load project `CLAUDE.md` files for a directory under
   `/private/tmp` (`/tmp`).** The same home loaded them under `$TMPDIR`
   (`/var/folders/...`) and under the user's home directory. A ctx home, and
   any live-test fixture, must not live under `/tmp`. `ctx doctor` reports it.
3. **A home under the user's home directory also loads `~/.claude/CLAUDE.md`**,
   because Claude Code finds it while walking up the parent directories. That
   is normal for real use. A test of "exactly the right instruction files"
   must therefore compare only the files inside the fixture home.

Smaller notes: the first interactive start at a new home shows the trust
dialog once and `ctx install` cannot answer it, so the README must say to
start Claude once at the home root. In unattended runs, pass `< /dev/null` or
Claude waits three seconds for stdin. An unrelated one-time dialog ("Teach auto
mode about your environment?") can appear in a fresh interactive session; it
was cancelled and nothing was enabled.

## Facts for the build

| Fact | Value |
|---|---|
| F1 allow rules | `Read(//<absolute home>/**)`, `Edit(//<absolute home>/**)`, `Bash(ctx *)`. `//` means the filesystem root. A space in the path needs no escaping. `Bash(ctx *)` also allows bare `ctx` |
| F2 additional directories | `permissions.additionalDirectories`: list of absolute paths. It makes files readable without a prompt; edits still need the `Edit` rule |
| F3 memory off | `"autoMemoryEnabled": false` |
| F4 hook input and output | JSON on stdin with `session_id`, `transcript_path`, `cwd`, `hook_event_name`; session start adds `source` (`startup`, `resume`, `clear`, `compact`, `fork`); session end adds `reason` (`clear`, `prompt_input_exit`, `logout`, `resume`, `other`); before compact adds `trigger` (`manual`, `auto`). Plain stdout from the session-start hook is added to the context (cap 10,000 characters; longer is replaced by a file path and a 2,000-character preview). Plain stdout from the before-compact hook becomes compaction instructions |
| F5 session-end time | Default budget is 1.5 seconds for all session-end hooks. `"timeout": 15` (seconds) on the hook entry raised it and the commit finished every time |
| F6 test authentication | Normal login; `--settings <file> --setting-sources project,local`; fixture not under `/tmp` |
| F7 typed skill | `claude -p "/<skill>"` works fresh and with `--resume <id>`. `disable-model-invocation: true` in the skill's frontmatter makes it user-only |
| F8 instructions-loaded payload | `file_path`, `memory_type`, `load_reason` (`session_start`, `include`, `compact`), `parent_file_path` for an import. It does not fire again after `/clear` |
| F9 Herdr JSON | Create: `.result.workspace.workspace_id` and `.result.workspace.label`. List: `.result.workspaces[]` with `workspace_id` and `label`. Focus: `herdr workspace focus <id>` |
| Stream output | `--output-format stream-json` is used with `--verbose`; the final `result` message carries `permission_denials`, `session_id`, `total_cost_usd` |
| Hook entry shape | `{"hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": "'<path>'", "timeout": 15}]}]}}`; no matcher needed |
