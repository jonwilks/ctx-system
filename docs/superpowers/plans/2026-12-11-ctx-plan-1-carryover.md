# Plan 1 (foundation): what carries over

Plan 1 was built on 2026-12-11 on the branch `build/plan-1-foundation`: 13 tasks, each reviewed,
then a whole-branch review and one fix pass. This file keeps what the build's working ledger
held that later plans need. It is input for writing plans 2 and 3.

## Notes for plans 2 and 3

- Task 3: note for later tasks: `gitio.git` returns output unstripped; callers strip shas and subjects.
- Task 4: note for Plan 3: `ctx __workspace` takes no lock; `reopen` must lock for itself.
- Task 5: note for Plan 2 (`ctx worktree add`): read the checkout's remote with `git config --get remote.<n>.url`, the same way labels._remote does, or an insteadOf rule makes a correct checkout look wrong.
- Final: note for Plan 2: the hooks find the thread from the hook's `cwd`; if that follows the agent into a worktree, session-start (on clear/compact) and session-end would silently do nothing there. Plan 2's live tests must check it.

## Minor findings deferred during the build

None blocks plan 1. Pick these up where a later plan touches the same code.

- Task 1: minor (deferred): failed `git commit` in init leaves a populated directory that blocks a retry.
- Task 1: minor (deferred): config defaults duplicated between home.py and payload/config.json with no test tying them.
- Task 1: minor (deferred): no tests for init guards, unknown command, `__is-subcommand` arg count, frozen SUBCOMMANDS tuple.
- Task 2: minor (deferred): no test for `--- ` fence with trailing space or CRLF files.
- Task 2: minor (deferred): dump raises TypeError (not FrontmatterError) for a non-str value; tuple values read back as lists.
- Task 3: minor (deferred): SUBCOMMANDS imported inside a function to dodge a circular import; would sit better in its own module.
- Task 3: minor (deferred): keep/.gitkeep will appear in "kept files" listings — Plan 3 (close) must skip it.
- Task 3: minor (deferred): partial directory after an interrupted open is silently resumed.
- Task 4: minor (deferred): no test for the 10 s lock give-up message or that a fresh lock is left alone.
- Task 4: minor (deferred, plan-mandated): test_no_arguments_is_status compares exit codes only; Task 12 adds a stdout comparison.
- Task 4: nits (deferred): test_a_name_from_outside_a_home uses the developer's environment; `${1:9}` assumes a dated name; reap() kills only the bash parent.
- Task 5: minor (deferred): `label remove` errors on a label the thread lacks while `label add` is idempotent.
- Task 5: minor (deferred): knowledge/kinds/.gitkeep is created beside the seeded kinds; harmless.
- Task 6: minor (deferred): clock read twice when a thread is created (midnight edge); add `now=None` to append.
- Task 6: minor (deferred): test asserts an absolute commit count.
- Task 7: minor (deferred): config problems always reported against config.json even when from config.local.json.
- Task 7: minor (deferred): lint.THREAD_KEYS vs labels.THREAD_KEYS name clash; `_label` duplicated.
- Task 7: minor (deferred): pre-commit.ctx-new temp file left behind if chmod/replace fails.
- Task 7: minor (deferred): plain lint no longer reports a non-object `repo_paths`; an unreadable archive.md is unreported when there are no thread directories.
- Task 8: minor (deferred): "origin, else the only remote" rule duplicated in save.py and labels.py.
- Task 8: minor (deferred): `save._known` works around a gitio.commit limitation for paths that no longer exist; `ctx close` (Plan 3) will hit it too.
- Task 8: minor (deferred): misnamed test test_only_its_own_paths_with_staged_work_in_the_library_left_out.
- Task 8: minor (deferred): `git add -N` mark lost after a refused commit; index-restore failure masks the commit error; GIT_ASKPASS can still wait up to the 60 s limit; out-of-order pushes may report "rejected" although the commit is on the remote.
- Task 9: minor (deferred): cli.py repeats main()'s internal-error formatting; no-`{key}` ticket_url branch untested; repo_path re-reads config per repo; missing tests for changed_since(None), unreadable LOG.md/entry page, damaged sibling.
- Task 9: minor (deferred): a thread whose only labels are invalid gets neither the label list nor the reminder; error-only brief outputs skip the 9,500 limit; the cut line can say "pages listed above" when none are.
- Task 10: minor (deferred): the busy-home test would hang rather than fail if session_end stopped passing the lock timeout.
- Task 11: minor (deferred): action lines already done are dropped when a later install step fails with an ordinary error.
- Task 11: minor (deferred): new settings written 0644 to .ctx-new before being restricted to the original mode.
- Task 11: minor (deferred): `gitio.backup_path` is not git-related; test reads the fixture's private `_env()`.
- Task 11: minor (deferred): after a home moves, the old home's directories and allow rules stay in settings; a hook entry mixing our command with another is replaced whole.
- Task 12: minor (deferred): doctor prints a multi-line git error as several lines; the core.hooksPath FAIL names no fix; install still warns for a hooksPath that points at the home's own .git/hooks; `Setup.home` typed as object.
- Task 13: minor (deferred): `was_denied` matches denials by whole tool input, not call id; an empty memory folder can be left if the planting session fails; `&`/`|&` not treated as separators; quote parsing cuts at line breaks; fixture content and the claude command line are written twice (doctor.py and tests/live); doctor.py has grown to hold the live check.
- Final: parked — a session-end "home busy" failure with nothing to commit keeps showing until a later commit changes the thread — Ruling: real and deferred to plan 2; nothing builds on it.

## Decisions made during the build

Each was made by the controlling session where the plan was wrong or silent, with the design as the authority.

- Ruling: workers are headless `claude -p --agent ctx-implementer|ctx-reviewer --model claude-opus-5-5 --effort xhigh --permission-mode auto`, launched through `<workspace>/worker.sh <agent> <prompt-file> <result-json> [resume-session]` — the Agent tool has no model parameter and `.claude/agents/*.md` created mid-session are not loaded by it; verified a headless worker reports model claude-opus-5-5 — if wrong: workers are less visible in the UI; switch to Agent tool after a session restart.
- T1 ↔ Global  unbuilt subcommand exits 2; Global says errors exit 1  Ruling: exit 2 for "not built yet" stands as the plan's stated exception — it disappears as subcommands get built — cost if wrong: one test line |
- Ruling: check 8 (isolated config dir authenticates) failed as written and was replaced by "normal login + --settings <file> --setting-sources project,local" — it serves the same purpose (isolated settings) and needed no design change beyond test wording — if wrong: live tests would pick up user settings.
- Ruling: plan amended after Task 0: Bash(ctx *) instead of Bash(ctx:*); doctor gains a `location` check (home under /tmp fails) and `doctor.location_ok`; pytest.ini gets pythonpath; live harness flags fixed; instruction-file test compares only files inside the fixture home.
- Task 1: minor (deferred): `types.py`/`runpy.py` in cwd breaks `ctx` because the launcher uses `python3 -m` — Ruling: carried into Task 4 (which rewrites the launcher): run the program by script path so cwd is never on the import path — cost if wrong: one launcher line.
- Task 1: minor (deferred): `thread_at` mishandles case differences on macOS — Ruling: carried into Task 3 (Review Focus 2).
- Task 2: Ruling: keep `addopts = -p no:asyncio` in pytest.ini — the controller asked for it; it only silences a third-party plugin warning.
- Task 3: Ruling: a failed `ctx: open` commit (possible once Task 7 adds the pre-commit check) must be reported (exit 1 with the reason) and the directory kept; the next `ctx <name>` retries the commit before doing anything else, so every thread ends up with its `ctx: open` commit — the spec makes re-running `ctx <name>` the recovery path for a failed open — cost if wrong: Task 9's baseline needs a fallback. Carried into Task 7.
- Task 4: Ruling: herdr's own stderr line shown above ctx's one-line error is accepted — it is the only way the user sees why herdr failed — cost if wrong: fold it into one line later.
- Task 5: Ruling: two Minor findings are treated as confirmed gaps and sent to a fix round, because later tasks build on them: (a) a remote URL with embedded credentials would be committed and pushed with the home (spec: no secrets in the library); (b) `init` keeps `..` in stored roots, which Task 11 writes into additionalDirectories.
- Task 7: Ruling (plan defect, Important): the plan told `lint --staged` to run every working-tree rule over the whole home. The design says the pre-commit check runs "on staged files". Decided: under `--staged`, lint reads content from the index and reports only findings that concern the paths this commit changes (cross-file rules fire only when the commit changes a file they involve); whole-home health is plain `ctx lint` and `ctx doctor` — otherwise one damaged file anywhere blocks every open, save and session-end commit, and content staged-then-fixed-on-disk slips through — cost if wrong: a commit can leave the home with an unrelated lint finding, which `ctx lint`/doctor still report.
- Task 8: Ruling: two Minor findings go to a fix round as confirmed gaps: (a) the push runs inside the home lock and can wait on a credential prompt, which would freeze every ctx command in every thread; (b) a commit refused by the pre-commit check leaves ctx's paths staged, including a file flagged as a secret. Both conflict with the design's "no interruptions" and "block likely secrets" intent.
- Task 9: Ruling: accept `changed_since` built from `git diff <sha> HEAD` plus `git --no-optional-locks status` instead of the plan's `git diff <sha>` — plain diff rewrites .git/index on git 2.56, which breaks "brief changes no file" — cost if wrong: a file changed and restored since the checkpoint is still listed.
- Task 9: Ruling: `ctx brief <extra args>` exiting 1 stands; the hook never passes arguments.
- Task 9: Ruling: two Minor findings go to a fix round as confirmed gaps: (a) "Changed since" is uncapped, so a large scratch/ can push the brief past Claude Code's 10,000-character cutoff (F4), after which the session sees only a 2,000-character preview; (b) label names read from THREAD.md are not validated, so a hand-edited `../x` reads outside knowledge/.
- Task 10: Ruling (plan-mandated Important): the plan's test `test_session_end_commits_locally_and_never_pushes` cannot detect a push; fix the test with a real bare remote and assert it stays empty — the spec says session end commits locally with no push — cost if wrong: none.
- Task 10: Ruling: session-end's unbounded wait on the home lock is fixed now (bounded wait, then log and give up) although it touches gitio.py outside the task's file list — a hook killed mid-commit can leave .git/index.lock and block every later commit.
- Task 11: Ruling: the implementer's change to one plan test is correct — the plan's `Read(//{root}/**)` produced three slashes; F1 is `//` plus the path without its leading slash.
- Task 13: Ruling (plan-mandated Important ×2): (a) the plan's `t.denials == []` is stricter than the spec, which rules out denials of library reads and `ctx` commands only; the cheap model adds its own shell commands that are correctly blocked. Decided: fail only on denials of library reads/edits or `ctx` commands, and require an allowed `ctx index --check` call. (b) the plan's memory test cannot fail because a fresh fixture has no memory file. Decided: plant a memory file with a token for the fixture path, assert it is not loaded, add a control run with memory on that must see it, and clean up — cost if wrong: one extra session per run.
- Task 13: Ruling: `ctx doctor --live` must prove the hook, not only the outcome: require the page token in the session-start hook's output in the stream; apply the same denial rule as (a).
- Task 13: Ruling: the open failure exposes a product problem, not only a test problem — a `ctx` command that prints nothing on success invites an agent to append its own check, and in a real interactive session that compound command would raise a permission prompt, which the design forbids ("no prompts that interrupt work"). Decided: every agent-facing `ctx` subcommand prints one confirmation line on success where it used to print nothing (`ctx lint --staged`, used by the git hook, stays silent). This overrides the plan's "otherwise no output" for lint and the empty-stdout expectations for a current index. The test also counts a `ctx`-first denial only when every part of the command is a `ctx` call — cost if wrong: a few tests' expected strings.
- Final: Ruling: session-end commits only the thread directory, without rebuilding the index (final review Important) — the design says the session-end hook "commits the thread's files", and committing all of knowledge/ lets another thread's broken or unsaved note block or ride along in this thread's commit — cost if wrong: library edits made outside capture wait for the next `ctx save`.
- Final: Ruling: `help` becomes a reserved word and `ctx help` / `ctx --help` print a short usage — today `ctx help` silently creates and commits a thread named help; cheapest to reserve before any real home exists — cost if wrong: one more reserved name; the design's command list gains a word.
- Final: Ruling: ctx's own commits do not sign by default (`sign_commits: false` in config; true leaves git's behaviour alone) — a signing prompt on every open, save and session end would break the no-interruptions rule and hang the session-end hook — cost if wrong: a remote that requires signed commits rejects pushes until the user sets `sign_commits: true`.
- Final: Ruling: `ctx install` adds deny rules for editing `<home>/.git/**` and `<home>/.ctx/**` — the broad Edit allow rule otherwise lets an agent switch off the secret check or change system files without a prompt — cost if wrong: an agent that legitimately needs to touch those paths is blocked; the user can still do it by hand.
- Final: Ruling: session-end failures are surfaced in `ctx status`, the brief and `ctx doctor` — today they go only to .git/ctx-hook.log, which nothing reads — cost if wrong: one extra line of output.
- Final: Ruling: `ctx init` refuses a home under /tmp, and a relative `repo_paths` value is a config error — both fail silently later otherwise.
- Final: Ruling: a config ctx cannot use (bad JSON, relative repo_paths) now stops open, save and session-end with a one-line error — intended; it follows from reading `sign_commits` and from the repo_paths rule, and the failure is visible in status, brief and doctor — cost if wrong: a typo in config blocks commits until fixed.
- Final: parked — a session-end "home busy" failure with nothing to commit keeps showing until a later commit changes the thread — Ruling: real and deferred to plan 2; nothing builds on it.
