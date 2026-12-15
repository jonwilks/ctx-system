# ctx Plan 1 of 3: Foundation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Prove the Claude Code and Herdr wiring, then build the `ctx` command far enough that `ctx <name>` opens a thread in a Herdr workspace and a Claude Code session started there receives its brief.

**Architecture:** A bash script (`ctx`) resolves its home, opens Herdr workspaces and hands everything else to a Python standard-library package (`ctxlib`). Everything a home needs lives under `payload/` in this repo and is copied into a home by `ctx init`. Three Claude Code hooks and one git hook are two-line scripts that call `ctx`.

**Tech Stack:** bash 3.2, Python 3.9+ standard library, git, Herdr CLI, Claude Code CLI; pytest for tests (development only).

**Spec:** `docs/superpowers/specs/2026-12-11-ctx-system-design.md` (approved revision 4). Read it before any task.

**Scope.** The spec's build order has eight steps. This plan covers steps 0 to 2. Plan 2 covers steps 3 to 5 (the contract, first-turn setup, `/ctx-checkpoint`, worktrees, `ctx note`, `save --base`, `/ctx-capture`). Plan 3 covers steps 6 and 7 (close, reopen, archive, restore, report, upgrade, `/ctx-close`, `/ctx-tidy`, README). Plans 2 and 3 are written after this one is built, against the real code and the Task 0 results.

**Branch:** work on `build/plan-1-foundation`, created from `main`.

## Global Constraints

- Python 3.9 or later, standard library only. No `match`, no `X | Y` annotations, no third-party imports in `payload/`.
- bash 3.2: no associative arrays, no `mapfile`, no `${var,,}`, no `flock` binary.
- Nothing is configured through environment variables. `CTX_TEST_NOW` (an ISO timestamp that replaces the clock) is a test seam only.
- `ctx` writes every date field. Inside files dates are `YYYY-MM-DD`; a thread directory is `YY-MM-DD-<name>`.
- Frontmatter is flat: `key: value` or `key: [a, b]`.
- Thread names: letters, digits, hyphens. Subcommand words are reserved.
- Caps from the spec: note 60 lines, `THREAD.md` 100 lines, home `CLAUDE.md` 150 lines, brief about 8,000 characters, `cold_days` 120, `stale_note_days` 180.
- Fixture data is made up: `payments-api`, `billing`, `PAY-1432`, `example.com`. No real work data, names or URLs anywhere in this repo.
- `ctx` never pushes code. It pushes the home only to a remote the user configured.
- Every `ctx` error is one line on stderr starting `ctx: ` with exit status 1; no tracebacks reach the user.
- Every task ends with `pytest tests/unit -q` fully green, not only its own file.

## Review Focus

Conditions the spec implies and that are most likely to bite. Each is pinned by a test in the task named.

1. **A home path containing a space.** Every command, hook and settings entry must still work. The `home` test fixture lives at `<tmp>/my home` on purpose, so every unit test exercises it; Task 11 adds the hook-command quoting test.
2. **Names differing only by case** (`Retry-Queue` vs `retry-queue`) on macOS's case-insensitive disk must resolve to the one existing thread, never a second directory. Task 3.
3. **A hand-damaged `THREAD.md`** must not break session start: the brief says what is wrong and exits 0. Tasks 9 and 10.
4. **A settings file that is absent or not valid JSON.** Install creates the first and refuses the second without touching it. Task 11.
5. **Unrelated changes already staged in the home.** `ctx` commits only its own paths and leaves the rest staged. Tasks 3 and 8.

---

### Task 0: Wiring proof (throwaway)

Not test-first: this is the spec's step 0, an experiment whose output is facts. Its scripts live in `spike/step0/` and are never imported by anything.

**Files:**
- Create: `spike/step0/` (scripts, fixture builder)
- Create: `docs/superpowers/specs/2026-12-11-step0-wiring-results.md`
- Modify: `docs/superpowers/specs/2026-12-11-ctx-system-design.md` (add a "Wiring facts" section pointing at the results; adjust any design text a result contradicts)

**Interfaces:**
- Produces: nine named facts, F1 to F9, in the results file. Tasks 10, 11 and 13 consume them and say so.

- [ ] **Step 1: Build the spike home.** `spike/step0/build.sh <dir>` creates `<dir>/home` (a git repo) containing:
  - `CLAUDE.md` with the line `HOME-TOKEN-7F3A`;
  - `threads/t1/CLAUDE.md` whose body is `@THREAD.md`, and `threads/t1/THREAD.md` with `THREAD-TOKEN-91BC`;
  - `knowledge/notes/n1.md` with `NOTE-TOKEN-55D2`;
  - `.claude/skills/spike-echo/SKILL.md`, user-invocable, whose instruction is to reply `SKILL-TOKEN-0A6E`;
  - `hooks/` with four scripts that each append one line (`<event> <stdin JSON>`) to `<dir>/hooks.log`: `session-start` also prints `BRIEF-TOKEN-C418` on stdout; `session-end` also runs `git add -A && git commit -m spike-end` in the home and logs `commit-done`; `pre-compact`; `instructions-loaded`.
  - `<dir>/config/settings.json` registering the four hooks, the home as an additional directory, allow rules for reading and editing the home, and memory off. Take the exact key names from the Claude Code settings documentation, not from memory.

- [ ] **Step 2: Authentication with an isolated config directory (F6).** Run `CLAUDE_CONFIG_DIR=<dir>/config claude -p "say ok" --model haiku --max-turns 1`. Pass: it answers. If it asks to log in, repeat with the normal config directory plus `--settings <dir>/config/settings.json`, and record which method the live tests must use.

- [ ] **Step 3: Unattended load, brief, library read (F1, F2, F3, F4, F8).** From `threads/t1`, with a turn cap of 6 and a spend cap of $0.50, in stream-JSON output with hook events:
  prompt `List every string of the form WORD-TOKEN-XXXX you can see. Then read <abs path to n1.md> and add its token.`
  Pass: the reply has HOME, THREAD, BRIEF and NOTE tokens; no permission denial appears in the stream; `hooks.log` shows `instructions-loaded` for exactly the two `CLAUDE.md` files and `THREAD.md`; no memory file was loaded. Record the hook stdin fields seen.

- [ ] **Step 4: Unattended edit in the library (F1).** Prompt: `Append the line "spike edit" to <abs path to n1.md>.` in the default permission mode. Pass: the file changed and the stream shows no denial.

- [ ] **Step 5: Typed skill, fresh and resumed (F7).** `claude -p "/spike-echo"` from `threads/t1`, then again with `--resume <session id from step 3>`. Pass: both replies contain `SKILL-TOKEN-0A6E`.

- [ ] **Step 6: Interactive behaviour, driven through a Herdr pane (F4, F5).** Split a pane beside the current one with `--no-focus`. Start `claude` at the home root with the settings from step 2 and accept the trust dialog once. Exit. Create `threads/t2` (copy of `t1`), start `claude` there and read the pane:
  - Pass (trust): no trust dialog for `t2`.
  - Send `/clear`, then ask for the tokens. Pass: `hooks.log` gained a session-end line and a session-start line whose source is `clear`; the reply has BRIEF and THREAD tokens.
  - Send `/compact`, then ask again. Pass: `pre-compact` logged, a session-start line with source `compact`, both tokens still stated.
  - Send `/exit`. Pass: session-end logged, `commit-done` logged, and `git log` in the spike home shows `spike-end`. If the commit did not finish, raise the hook's timeout in settings and record the value that works (F5).
  Close the pane you created.

- [ ] **Step 7: Herdr from a script (F9).** `herdr workspace create --cwd <dir>/home/threads/t1 --label ctx-spike-ws --no-focus`; `herdr workspace list`; `herdr workspace focus <id>`; then focus back to `$HERDR_WORKSPACE_ID` and close the spike workspace. Pass: the create response carries the new id, the list shows the label, focus succeeds. Record the JSON paths to the id and label in both responses.

- [ ] **Step 8: Write the results file.** One row per spec check: check, pass or fail, evidence (the log line or reply), and the fact the build must use:

| Fact | What it fixes for later tasks |
|---|---|
| F1 | The exact allow-rule strings that made library reads and edits prompt-free |
| F2 | The settings key for additional directories |
| F3 | The settings key that turns memory off |
| F4 | Hook stdin fields (`cwd`, `source`, `reason`) and that stdout is injected on startup, clear and compact |
| F5 | The session-end hook timeout that leaves time to commit, and how it is set |
| F6 | How a test session authenticates with isolated settings |
| F7 | That a typed skill runs under `-p`, fresh and resumed |
| F8 | The instructions-loaded hook's payload shape |
| F9 | Herdr JSON paths for workspace id and label |

- [ ] **Step 9: Gate.** If every check passed, commit `spike/step0/` and the results. If any failed, stop: write what failed and the candidate redesign into the results file and take it to the user before Task 1. Do not work around a failed check.

```bash
git add spike docs && git commit -m "spike: step 0 wiring proof and results"
```

---

### Task 1: Skeleton, `ctx init`, test harness

**Files:**
- Create: `payload/.ctx/bin/ctx`, `payload/.ctx/VERSION` (`0.1.0`)
- Create: `payload/.ctx/lib/ctxlib/__init__.py`, `__main__.py`, `cli.py`, `errors.py`, `clock.py`, `home.py`, `initcmd.py`
- Create: `payload/CLAUDE.md`, `payload/config.json`, `payload/gitignore`, `payload/archive.md`
- Create: `pytest.ini`, `tests/unit/conftest.py`, `tests/unit/test_init.py`

**Interfaces:**
- Produces:
  - `payload/.ctx/bin/ctx`: resolves its own real path through symlinks (a `readlink` loop), sets `CTX_ROOT` to the directory two levels above `bin/`, and for now runs `PYTHONPATH="$CTX_ROOT/.ctx/lib" python3 -m ctxlib --root "$CTX_ROOT" "$@"`.
  - `ctxlib.errors.CtxError(Exception)`. `cli.main` turns it into `ctx: <message>` on stderr, exit 1.
  - `ctxlib.cli.SUBCOMMANDS: tuple` = `init upgrade install doctor brief status save label log note index lint report worktree close reopen archive restore hook`. This list is frozen: it is the set of reserved thread names. A subcommand with no implementation yet prints `ctx: <name> is not built yet` and exits 2.
  - `ctxlib.cli.main(argv: list) -> int`. Hidden commands start with `__`. This task adds `__is-subcommand <word>` (exit 0 or 1).
  - `ctxlib.clock.now() -> datetime` (local, naive; `CTX_TEST_NOW` replaces it) and `today() -> date`.
  - `ctxlib.home.Home` with `root`, `threads`, `closed`, `knowledge`, `notes`, `templates` (all `Path`); `Home.require(root: Path) -> Home` raises `CtxError("not a ctx home: <root>")` when `<root>/threads` is missing; `config() -> dict` (defaults, then `config.json`, then `config.local.json`; `~` expanded in path values); `repo_path(label: str) -> Path` (`repo_paths[label]` if set, else `repos_root/label`); `thread_at(cwd: Path) -> Optional[Path]` (the `threads/<x>` directory containing `cwd`, else `None`).
  - `ctx init <path> [--repos-root P] [--worktrees-root P]`: refuses a non-empty path (`ctx: <path> is not empty`); copies the payload it is running from; renames `gitignore` to `.gitignore`; creates `threads/`, `closed/`, `knowledge/{repos,domains,kinds,notes}/` each with `.gitkeep`, `.claude/skills/.gitkeep`, and the symlink `.agents/skills -> ../.claude/skills`; writes the two roots into `config.json`; `git init`; commits everything as `ctx: init`.
  - `payload/config.json`: `{"repos_root": "", "worktrees_root": "", "ticket_url": "", "cold_days": 120, "stale_note_days": 180, "note_max_lines": 60, "thread_max_lines": 100, "contract_max_lines": 150, "file_max_bytes": 1000000, "brief_max_chars": 8000}`.
  - `payload/gitignore`: `config.local.json`, `.env`, `.env.*`, `*.pem`, `*.key`, `*.dump`, `*.sql.gz`, `.DS_Store`, `__pycache__/`.
  - `payload/CLAUDE.md`: `<!-- ctx:contract:start -->`, three placeholder lines saying this is a ctx home and to run `ctx brief` inside a thread, `<!-- ctx:contract:end -->`, then `## Standing preferences`. Plan 2 writes the real contract between the markers.
  - `pytest.ini`: `testpaths = tests/unit` and `pythonpath = payload/.ctx/lib`, so a test may import `ctxlib` directly.
  - `tests/unit/conftest.py`, used by every later task:

```python
class H:
    root: Path      # the home, at <tmp>/"my home" (the space is deliberate)
    bin: Path       # first on PATH: holds a `ctx` symlink into the home and a stub `herdr`
    tmp: Path       # parent of root; also holds repos/ and wt/
    def run(self, *args, cwd=None, now="2026-12-11T16:40:00", herdr=True,
            env=None, input=None) -> subprocess.CompletedProcess: ...
        # runs the symlinked ctx in text mode, never raises; herdr=True sets HERDR_ENV=1,
        # False removes it; `now` becomes CTX_TEST_NOW; cwd defaults to self.tmp, which is
        # outside the home, so every test also proves ctx works from an unrelated directory
    def git(self, *args) -> str: ...            # git -C root, stripped stdout
    def herdr_calls(self) -> list: ...          # argv lists the stub recorded, in order
    def herdr_state(self, workspaces: list) -> None: ...   # [{"workspace_id": "w1", "label": "..."}]

@pytest.fixture
def home(tmp_path) -> H: ...   # payload ctx init into "my home" with repos_root=<tmp>/repos, worktrees_root=<tmp>/wt

REPO = Path(__file__).resolve().parents[2]      # this repository
FIX = REPO / "tests/fixtures"
```

  The stub `herdr` is a Python script: it appends its argv as one JSON line to `<bin>/herdr.calls`; `workspace list` prints `{"result": {"workspaces": <state>}}`; `workspace create --label L ...` adds `{"workspace_id": "w<n>", "label": L}` to the state and prints `{"result": {"workspace": {...}}}`; with `HERDR_STUB_FAIL=create` it exits 1 on create. If F9 shows different JSON paths, use those.

- [ ] **Step 1: Write the failing tests** in `tests/unit/test_init.py`:

```python
def test_layout(home):
    for p in ["CLAUDE.md", "config.json", "archive.md", ".gitignore", ".ctx/bin/ctx",
              ".ctx/VERSION", "threads/.gitkeep", "closed/.gitkeep",
              "knowledge/notes/.gitkeep", ".claude/skills/.gitkeep"]:
        assert (home.root / p).exists(), p
    assert not (home.root / "gitignore").exists()
    assert os.readlink(home.root / ".agents/skills") == "../.claude/skills"

def test_config_has_roots_and_caps(home):
    cfg = json.loads((home.root / "config.json").read_text())
    assert cfg["repos_root"] == str(home.tmp / "repos")
    assert (cfg["cold_days"], cfg["stale_note_days"], cfg["note_max_lines"]) == (120, 180, 60)

def test_one_commit_and_clean_tree(home):
    assert home.git("log", "--format=%s") == "ctx: init"
    assert home.git("status", "--porcelain") == ""

def test_init_refuses_non_empty(home):
    r = home.run("init", str(home.root))
    assert r.returncode == 1 and r.stderr.strip() == f"ctx: {home.root} is not empty"

def test_runs_from_unrelated_directory(home, tmp_path):
    assert home.run("__is-subcommand", "save", cwd=tmp_path).returncode == 0
    assert home.run("__is-subcommand", "retry-queue", cwd=tmp_path).returncode == 1

def test_unbuilt_subcommand(home):
    r = home.run("report")
    assert r.returncode == 2 and r.stderr.strip() == "ctx: report is not built yet"

def test_payload_is_not_a_home():
    r = subprocess.run([str(REPO / "payload/.ctx/bin/ctx"), "status"], capture_output=True, text=True)
    assert r.returncode == 1 and "not a ctx home" in r.stderr
```

- [ ] **Step 2: Run** `pytest tests/unit/test_init.py -q`. Expected: errors, `payload/.ctx/bin/ctx` does not exist.
- [ ] **Step 3: Implement** the files above to the interfaces given. `status` must call `Home.require` even while unbuilt, so the last test holds.
- [ ] **Step 4: Run** `pytest tests/unit -q`. Expected: 7 passed.
- [ ] **Step 5: Commit** `git add payload tests pytest.ini && git commit -m "feat: ctx skeleton, init and test harness"`

---

### Task 2: Frontmatter parser

**Files:**
- Create: `payload/.ctx/lib/ctxlib/frontmatter.py`, `tests/unit/test_frontmatter.py`

**Interfaces:**
- Produces: `parse(text: str) -> tuple` returning `(meta: dict, body: str)`; values are `str` or `list` of `str`; an empty value is `""`; `[]` is an empty list; key order is kept. `dump(meta: dict, body: str) -> str`. `FrontmatterError(CtxError)` with the 1-based line number in its message. A file with no leading `---` line parses as `({}, text)`.

- [ ] **Step 1: Write the failing tests:**

```python
NOTE = """---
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
What is true.
"""

def test_round_trip_is_identity():
    meta, body = parse(NOTE)
    assert dump(meta, body) == NOTE

def test_values():
    meta, body = parse(NOTE)
    assert meta["repos"] == ["payments-api"] and meta["basis"] == "observed"
    assert meta["summary"].endswith("unless drain is on.") and body == "What is true.\n"
    assert list(meta)[:2] == ["title", "summary"]

def test_empty_value_and_empty_list():
    meta, _ = parse("---\nkind:\nrepos: []\n---\n")
    assert meta == {"kind": "", "repos": []}

def test_value_may_contain_colon_and_unicode():
    meta, _ = parse("---\ntitle: Café: why it fails\naliases: [payments service, pay-api]\n---\n")
    assert meta["title"] == "Café: why it fails" and meta["aliases"] == ["payments service", "pay-api"]

def test_no_frontmatter():
    assert parse("just text\n") == ({}, "just text\n")

@pytest.mark.parametrize("bad", ["---\ntitle: x\n", "---\n  nested: x\n---\n", "---\nno colon here\n---\n", "---\na: [x\n---\n"])
def test_malformed_raises_with_line_number(bad):
    with pytest.raises(FrontmatterError, match=r"line \d+"):
        parse(bad)
```

- [ ] **Step 2: Run** `pytest tests/unit/test_frontmatter.py -q`. Expected: import error.
- [ ] **Step 3: Implement** `parse` and `dump`. Split each line on the first colon; a list is `[` to `]` split on commas with items stripped.
- [ ] **Step 4: Run** `pytest tests/unit -q`. Expected: all passed.
- [ ] **Step 5: Commit** `git add payload tests && git commit -m "feat: flat frontmatter parser"`

---

### Task 3: Opening a thread (files and git)

**Files:**
- Create: `payload/.ctx/lib/ctxlib/threads.py`, `gitio.py`
- Create: `payload/.ctx/templates/thread/CLAUDE.md`, `THREAD.md`, `LOG.md`
- Modify: `payload/.ctx/lib/ctxlib/cli.py` (add `__open`)
- Test: `tests/unit/test_open.py`; add `H.open(name, **kw) -> Path` to `conftest.py`

**Interfaces:**
- Consumes: `Home`, `clock`, `frontmatter`, `CtxError`, `SUBCOMMANDS`.
- Produces:
  - `gitio.git(root: Path, *args, check: bool = True) -> str`.
  - `gitio.locked(root: Path)`: context manager holding `fcntl.flock` on `<root>/.git/ctx.lock`.
  - `gitio.commit(root: Path, paths: list, message: str, allow_empty: bool = False) -> Optional[str]`: `git add -- <paths>` then `git commit --only -m <message> -- <paths>`; returns the new sha, or `None` when there was nothing to commit. Other staged files stay staged and uncommitted. Author and committer dates are set from `clock.now()`, so a test clock also dates the commit.
  - `threads.ticket_of(name: str) -> str`: the leading match of `[A-Z][A-Z0-9]+-\d+` followed by `-` or end, else `""`.
  - `threads.dated_name(name: str, day: date) -> str` (`%y-%m-%d-` + name) and `threads.typed_name(dated: str) -> str` (drops the first nine characters).
  - `threads.find(home: Home, typed: str) -> Optional[tuple]`: `("open" | "closed", Path)`, compared case-insensitively.
  - `threads.open_thread(home: Home, name: str) -> tuple`: `(dated: str, path: Path, created: bool)`. Under `locked`. Errors: `invalid thread name: <name>` (must match `[A-Za-z0-9][A-Za-z0-9-]*`, at most 60 characters); `'<name>' is a ctx command`; `<name> is closed; use ctx reopen <name>`; `<dated> is in archive.md; pick another name`. A new thread is committed as `ctx: open <dated>`.
  - `threads.read_meta(thread_dir: Path) -> tuple` and `threads.write_meta(thread_dir: Path, meta: dict) -> None` for `THREAD.md` (frontmatter, body).
  - `ctx __open <name>` prints `<dated>\t<absolute path>`.
  - Templates, exact text. `thread/CLAUDE.md`:

```
# Thread

This directory is one work thread in a ctx home.

@THREAD.md

If the line above did not load the file for you, read `THREAD.md` beside this
file now. Then, if no ctx brief has appeared in this session, run `ctx brief`
and follow what it prints. In an agent without a session-end hook, run
`ctx save` before you stop.
```

  `thread/THREAD.md` (placeholders `{thread}`, `{ticket}`, `{created}`):

```
---
thread: {thread}
ticket: {ticket}
status: open
repos: []
domains: []
kind:
created: {created}
closed:
---
## Goal

## Status

## Next step

## In flight

## Ruled out

## Decisions

## Open questions

## Pointers

## Repo state

## To capture

## Outcome
```

  `thread/LOG.md`: `# Log: {thread}` then a blank line then `## {date} {time} created` and a newline (time is `HH:MM`).

- [ ] **Step 1: Write the failing tests:**

```python
def test_new_thread_files(home):
    d = home.open("PAY-1432-retry-queue")
    assert d == home.root / "threads/26-12-11-PAY-1432-retry-queue"
    assert sorted(p.name for p in d.iterdir()) == ["CLAUDE.md", "LOG.md", "THREAD.md", "keep", "scratch"]
    meta, body = parse((d / "THREAD.md").read_text())
    assert (meta["thread"], meta["ticket"], meta["status"], meta["created"], meta["closed"]) == \
        ("26-12-11-PAY-1432-retry-queue", "PAY-1432", "open", "2026-12-11", "")
    assert body.startswith("## Goal\n") and "## Outcome" in body
    assert (d / "LOG.md").read_text() == "# Log: 26-12-11-PAY-1432-retry-queue\n\n## 2026-12-11 16:40 created\n"
    assert "@THREAD.md" in (d / "CLAUDE.md").read_text()

def test_plain_name_has_no_ticket(home):
    assert parse((home.open("retry-queue") / "THREAD.md").read_text())[0]["ticket"] == ""

def test_committed_and_clean(home):
    home.open("retry-queue")
    assert home.git("log", "-1", "--format=%s") == "ctx: open 26-12-11-retry-queue"
    assert home.git("status", "--porcelain") == ""

def test_same_name_next_day_resumes(home):
    first = home.open("retry-queue")
    again = home.open("retry-queue", now="2026-12-12T09:00:00")
    assert again == first and len(list((home.root / "threads").glob("*retry-queue"))) == 1
    assert home.git("rev-list", "--count", "HEAD") == "2"

def test_case_differs_resolves_to_existing(home):
    assert home.open("Retry-Queue") == home.open("retry-queue")

def test_closed_name_refused(home):
    d = home.open("retry-queue"); d.rename(home.root / "closed" / d.name)
    r = home.run("__open", "retry-queue")
    assert r.returncode == 1 and r.stderr.strip() == "ctx: retry-queue is closed; use ctx reopen retry-queue"

@pytest.mark.parametrize("name,msg", [("save", "'save' is a ctx command"),
                                      ("bad_name", "invalid thread name: bad_name"),
                                      ("-x", "invalid thread name: -x")])
def test_bad_names(home, name, msg):
    r = home.run("__open", name)
    assert r.returncode == 1 and r.stderr.strip() == "ctx: " + msg
    assert list((home.root / "threads").glob("2*")) == []

def test_unrelated_staged_file_is_left_alone(home):
    (home.root / "mine.txt").write_text("x"); home.git("add", "mine.txt")
    home.open("retry-queue")
    assert home.git("status", "--porcelain") == "A  mine.txt"
    assert "mine.txt" not in home.git("show", "--name-only", "--format=", "HEAD")
```

- [ ] **Step 2: Run** `pytest tests/unit/test_open.py -q`. Expected: fails, `__open` unknown.
- [ ] **Step 3: Implement** to the interfaces above.
- [ ] **Step 4: Run** `pytest tests/unit -q`. Expected: all passed.
- [ ] **Step 5: Commit** `git add payload tests && git commit -m "feat: open a thread from templates"`

---

### Task 4: The launcher and Herdr

**Files:**
- Modify: `payload/.ctx/bin/ctx`, `payload/.ctx/lib/ctxlib/cli.py` (add `__workspace-ids`)
- Test: `tests/unit/test_launcher.py`; add `H.popen(*args, **kw) -> subprocess.Popen` to `conftest.py` (same environment as `run`, not waited for)

**Interfaces:**
- Consumes: `ctx __open`, `ctx __is-subcommand`, facts F9.
- Produces, in the bash script:
  - No arguments: run `status`.
  - First word passes `__is-subcommand` or starts with `__`: hand all arguments to Python, except `__workspace`.
  - Otherwise it is a thread name: take the open lock, run `__open`, call `workspace`, release the lock.
  - Open lock: `mkdir "$CTX_ROOT/.git/ctx-open.lock"`, retried every 0.1 s for 10 s; a lock directory older than 60 s is removed as stale; released by a `trap` on exit.
  - `workspace <dated> <path>`: when `HERDR_ENV` is not `1`, print `<path>` and return. Otherwise pipe `herdr workspace list` into `ctx __workspace-ids <dated>`. No id: `herdr workspace create --cwd <path> --label <dated> --focus`. One or more: `herdr workspace focus <first>`; with more than one, warn on stderr `ctx: <n> workspaces are labelled <dated>; focused <first>, also <others>`. Then print `<dated>`.
  - `ctx __workspace <dated> <path>` runs that function alone (Plan 3's `reopen` uses it).
  - A failing `herdr` command makes `ctx` exit 1 with `ctx: herdr failed; the thread exists, run ctx <name> again`.
- `ctx __workspace-ids <label>`: reads the list JSON on stdin, prints each matching workspace id on its own line.

- [ ] **Step 1: Write the failing tests:**

```python
D = "26-12-11-retry-queue"

def test_new_name_creates_dir_and_one_workspace(home):
    r = home.run("retry-queue")
    path = home.root / "threads" / D
    assert r.returncode == 0 and r.stdout.strip() == D and path.is_dir()
    assert home.herdr_calls() == [["workspace", "list"],
        ["workspace", "create", "--cwd", str(path), "--label", D, "--focus"]]

def test_same_name_focuses_existing(home):
    home.run("retry-queue"); home.run("retry-queue", now="2026-12-13T08:00:00")
    assert home.herdr_calls()[2:] == [["workspace", "list"], ["workspace", "focus", "w1"]]
    assert len(list((home.root / "threads").glob("2*"))) == 1

def test_subcommand_word_is_not_a_thread(home):
    home.run("save")
    assert list((home.root / "threads").glob("2*")) == [] and home.herdr_calls() == []

def test_closed_thread_refused_without_herdr(home):
    home.run("retry-queue"); (home.root / "threads" / D).rename(home.root / "closed" / D)
    before = len(home.herdr_calls())
    r = home.run("retry-queue")
    assert r.returncode == 1 and "use ctx reopen retry-queue" in r.stderr
    assert len(home.herdr_calls()) == before

def test_outside_herdr_prints_directory(home):
    r = home.run("retry-queue", herdr=False)
    assert r.stdout.strip() == str(home.root / "threads" / D) and home.herdr_calls() == []

def test_two_opens_at_once(home):
    procs = [home.popen("retry-queue") for _ in range(2)]
    assert [p.wait() for p in procs] == [0, 0]
    assert len(list((home.root / "threads").glob("2*"))) == 1
    assert sum(c[:2] == ["workspace", "create"] for c in home.herdr_calls()) == 1

def test_herdr_failure_leaves_a_thread_the_next_run_opens(home):
    r = home.run("retry-queue", env={"HERDR_STUB_FAIL": "create"})
    assert r.returncode == 1 and "run ctx retry-queue again" in r.stderr
    commits = home.git("rev-list", "--count", "HEAD")
    assert home.run("retry-queue").returncode == 0
    assert home.git("rev-list", "--count", "HEAD") == commits
    assert home.herdr_calls()[-1][:2] == ["workspace", "create"]

def test_duplicate_labels_focus_first_and_warn(home):
    home.run("retry-queue", herdr=False)
    home.herdr_state([{"workspace_id": "w7", "label": D}, {"workspace_id": "w9", "label": D}])
    r = home.run("retry-queue")
    assert home.herdr_calls()[-1] == ["workspace", "focus", "w7"] and "also w9" in r.stderr

def test_no_arguments_is_status(home):
    assert home.run().returncode == home.run("status").returncode

def test_stale_open_lock_is_removed(home):
    lock = home.root / ".git/ctx-open.lock"; lock.mkdir()
    os.utime(lock, (time.time() - 120,) * 2)
    assert home.run("retry-queue").returncode == 0
```

- [ ] **Step 2: Run** `pytest tests/unit/test_launcher.py -q`. Expected: fails, `ctx: retry-queue` is treated as an unknown command.
- [ ] **Step 3: Implement** the dispatcher, the lock and `workspace` in bash 3.2, and `__workspace-ids` in Python. Quote every expansion; the home path contains a space in every test.
- [ ] **Step 4: Run** `pytest tests/unit -q` and `bash -n payload/.ctx/bin/ctx`. Expected: all passed, no syntax errors.
- [ ] **Step 5: Commit** `git add payload tests && git commit -m "feat: ctx <name> opens a thread and its Herdr workspace"`

---

### Task 5: Labels, entry pages, the index

**Files:**
- Create: `payload/.ctx/lib/ctxlib/labels.py`, `index.py`, `payload/.ctx/templates/entry.md`
- Modify: `cli.py` (`label`, `index`), `initcmd.py` (seed kinds, write the index before the first commit)
- Test: `tests/unit/test_labels.py`, `tests/unit/test_index.py`. Add to `conftest.py`: `H.note(slug, **meta) -> Path`, which writes a valid note with defaults `basis="observed"`, `source="26-12-11-retry-queue"`, `created` and `confirmed` `"2026-12-11"`, `tickets=[]` and body `Body.`; and `H.repo(name, remote=None) -> Path`, a git checkout under `repos/` with one commit, where `remote` is a URL (added as `origin`) or a `(remote name, URL)` pair

**Interfaces:**
- Consumes: `Home`, `frontmatter`, `threads.read_meta/write_meta`, `gitio.git`.
- Produces:
  - `labels.TYPES = {"repo": "repos", "domain": "domains", "kind": "kinds"}`.
  - `labels.parse_label(text: str) -> tuple`: `("repo", "payments-api")`; `CtxError("not a label: <text>; use repo:, domain: or kind:")`.
  - `labels.page_path(home, type: str, name: str) -> Path`.
  - `labels.LabelInfo` (`type`, `name`, `description`, `aliases: list`, `remote`, `path`) and `labels.all_labels(home) -> list`, ordered repos, domains, kinds, then by name.
  - `labels.norm_alias(s: str) -> str`: lower case, runs of whitespace collapsed to one space, stripped.
  - `ctx label new <type:name> "<description>" [--alias A]...`: writes the entry page, rebuilds the index, prints the page's absolute path. Refuses an existing label, an alias already used by another label, and an alias equal to another label's name (all compared through `norm_alias`). For a repo it records `remote`: the checkout's `origin`, else its only remote, else empty with `ctx: no remote recorded for <name>` on stderr (exit status stays 0). It does not commit.
  - `ctx label add <type:name>...` in a thread: all labels must exist or nothing is written and it exits 1 with `ctx: unknown label(s): <list>`. Writes `repos`, `domains`, `kind` in `THREAD.md` and prints each entry page's absolute path on its own line. `kind` holds one value: adding a different one exits 1 with `ctx: thread already has kind:<x>`.
  - `ctx label remove <type:name>...`.
  - `index.write_all(home) -> list` of changed `Path`s, sorted; `ctx index` prints them relative to the home, one per line; `ctx index --check` writes nothing and exits 1 if anything would change.
  - Entry-page template (`remote:` line only on repo pages):

```
---
description: {description}
aliases: [{aliases}]
remote: {remote}
---
# {type}: {name}

<!-- Up to 10 lines of "know this first" go here. -->

<!-- ctx:notes:start -->
<!-- ctx:notes:end -->
```

  - Between the markers, one line per note carrying that label, ordered by file name: `- <title> | <summary> | knowledge/notes/<slug>.md`.
  - `knowledge/INDEX.md`: first line `# Labels`, second `<!-- generated by ctx index; do not edit -->`, then one line per label: `- <type>:<name> | aliases: <a, b> | <description>`.
  - Seeded kinds and descriptions: `bug` "Something that worked is broken."; `feature` "New behaviour."; `incident` "A production problem, now or recent."; `investigation` "Finding out how or why, with no change planned yet."; `review` "Reading someone else's change."

- [ ] **Step 1: Write the failing tests:**

```python
def test_fresh_home_has_five_kinds_and_an_index(home):
    lines = (home.root / "knowledge/INDEX.md").read_text().splitlines()
    assert lines[:2] == ["# Labels", "<!-- generated by ctx index; do not edit -->"]
    assert lines[2] == "- kind:bug | aliases:  | Something that worked is broken."
    assert len(lines) == 7 and home.git("status", "--porcelain") == ""

def test_label_new_repo_page_is_exact(home):
    home.repo("payments-api", remote="git@git.example.com:acme/payments-api.git")
    r = home.run("label", "new", "repo:payments-api", "Card payments service; owns the retry queue.",
                 "--alias", "payments", "--alias", "pay-api")
    page = home.root / "knowledge/repos/payments-api.md"
    assert r.stdout.strip() == str(page)
    assert page.read_text() == (FIX / "entry-payments-api.md").read_text()   # the template above, filled
    assert "- repo:payments-api | aliases: payments, pay-api | Card payments service; owns the retry queue." \
        in (home.root / "knowledge/INDEX.md").read_text()

def test_remote_falls_back_then_is_empty(home):
    home.repo("only-upstream", remote=("upstream", "git@git.example.com:acme/x.git"))
    home.run("label", "new", "repo:only-upstream", "x")
    assert "remote: git@git.example.com:acme/x.git" in (home.root / "knowledge/repos/only-upstream.md").read_text()
    r = home.run("label", "new", "repo:not-cloned", "y")
    assert r.returncode == 0 and "no remote recorded for not-cloned" in r.stderr

@pytest.mark.parametrize("args,msg", [
    (["domain:billing", "again"], "domain:billing already exists"),
    (["domain:ledger", "x", "--alias", "Money   Stuff"], "alias 'money stuff' is already used by domain:billing"),
    (["domain:ledger", "x", "--alias", "Billing"], "alias 'billing' is the name of domain:billing")])
def test_label_new_refusals(home, args, msg):
    home.run("label", "new", "domain:billing", "Invoices and charges.", "--alias", "money stuff")
    r = home.run("label", "new", *args)
    assert r.returncode == 1 and r.stderr.strip() == "ctx: " + msg

def test_label_add_writes_frontmatter_and_prints_pages(home):
    home.run("label", "new", "repo:payments-api", "x"); d = home.open("retry-queue")
    r = home.run("label", "add", "repo:payments-api", "kind:incident", cwd=d)
    assert r.stdout.splitlines() == [str(home.root / "knowledge/repos/payments-api.md"),
                                     str(home.root / "knowledge/kinds/incident.md")]
    meta = parse((d / "THREAD.md").read_text())[0]
    assert meta["repos"] == ["payments-api"] and meta["kind"] == "incident"

def test_label_add_unknown_writes_nothing(home):
    d = home.open("retry-queue"); before = (d / "THREAD.md").read_text()
    r = home.run("label", "add", "kind:bug", "repo:ghost", cwd=d)
    assert r.returncode == 1 and r.stderr.strip() == "ctx: unknown label(s): repo:ghost"
    assert (d / "THREAD.md").read_text() == before

def test_second_kind_refused_and_remove_works(home):
    d = home.open("retry-queue"); home.run("label", "add", "kind:bug", cwd=d)
    assert "thread already has kind:bug" in home.run("label", "add", "kind:review", cwd=d).stderr
    home.run("label", "remove", "kind:bug", cwd=d)
    assert parse((d / "THREAD.md").read_text())[0]["kind"] == ""

def test_label_add_outside_a_thread(home):
    r = home.run("label", "add", "kind:bug", cwd=home.root)
    assert r.returncode == 1 and r.stderr.strip() == "ctx: not inside a thread"

def test_entry_list_and_idempotence(home):
    home.run("label", "new", "repo:payments-api", "x")
    home.note("retry-queue-drops-jobs", title="Retry queue drops jobs during deploy",
              summary="Workers are killed before ack.", repos=["payments-api"], kinds=["incident"])
    assert home.run("index").stdout.split() == ["knowledge/kinds/incident.md", "knowledge/repos/payments-api.md"]
    assert "- Retry queue drops jobs during deploy | Workers are killed before ack. | " \
           "knowledge/notes/retry-queue-drops-jobs.md" in (home.root / "knowledge/repos/payments-api.md").read_text()
    assert home.run("index").stdout == "" and home.run("index", "--check").returncode == 0

def test_index_check_detects_drift(home):
    p = home.root / "knowledge/INDEX.md"; p.write_text(p.read_text() + "- kind:fake |  | x\n")
    assert home.run("index", "--check").returncode == 1 and "fake" in p.read_text()
```

- [ ] **Step 2: Run** `pytest tests/unit/test_labels.py tests/unit/test_index.py -q`. Expected: fails, `label is not built yet`.
- [ ] **Step 3: Implement.** Create `tests/fixtures/entry-payments-api.md` by hand from the template. The index rebuild replaces only the text between the two markers and leaves every other byte of an entry page alone.
- [ ] **Step 4: Run** `pytest tests/unit -q`. Expected: all passed (Task 1's `test_one_commit_and_clean_tree` still holds with the seeded kinds).
- [ ] **Step 5: Commit** `git add payload tests && git commit -m "feat: labels, entry pages and the generated index"`

---

### Task 6: `ctx log`

**Files:**
- Create: `payload/.ctx/lib/ctxlib/log.py`, `tests/unit/test_log.py`
- Modify: `cli.py`, `threads.py` (create the `created` entry through `log.append`)

**Interfaces:**
- Produces: `log.EVENTS = ("created", "checkpoint", "capture", "close", "reopened")`; `log.append(thread_dir: Path, event: str, text: str = "") -> None` (opens the file in append mode; header `## <YYYY-MM-DD> <HH:MM> <event>`, then the text and a newline when there is text); `log.last_entry(thread_dir: Path) -> Optional[tuple]` returning `(header, text)`; `log.HEADER_RE`. CLI: `ctx log <checkpoint|capture|close> "<text>"` in a thread.

- [ ] **Step 1: Write the failing tests:**

```python
def test_append_adds_header_and_text(home):
    d = home.open("retry-queue"); before = (d / "LOG.md").read_bytes()
    r = home.run("log", "checkpoint", "Reproduced the drop.\nStopped before the drain test.",
                 cwd=d, now="2026-12-11T17:05:00")
    after = (d / "LOG.md").read_bytes()
    assert r.returncode == 0 and after.startswith(before)
    assert after[len(before):].decode() == \
        "## 2026-12-11 17:05 checkpoint\nReproduced the drop.\nStopped before the drain test.\n"

@pytest.mark.parametrize("args,msg", [
    (["deploy", "x"], "unknown log event: deploy"),
    (["created", "x"], "created is written by ctx itself"),
    (["reopened", "x"], "reopened is written by ctx itself"),
    (["checkpoint", "  "], "log text is empty"),
    (["checkpoint", "ok\n## 2026-01-01 00:00 close"], "log text may not contain a '## ' line")])
def test_refusals_leave_the_file_alone(home, args, msg):
    d = home.open("retry-queue"); before = (d / "LOG.md").read_bytes()
    r = home.run("log", *args, cwd=d)
    assert r.returncode == 1 and r.stderr.strip() == "ctx: " + msg and (d / "LOG.md").read_bytes() == before

def test_outside_a_thread(home):
    assert home.run("log", "checkpoint", "x", cwd=home.root).stderr.strip() == "ctx: not inside a thread"
```

- [ ] **Step 2: Run** `pytest tests/unit/test_log.py -q`. Expected: fails, `log is not built yet`.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `pytest tests/unit -q`. Expected: all passed.
- [ ] **Step 5: Commit** `git add payload tests && git commit -m "feat: ctx log appends timeline entries"`

---

### Task 7: `ctx lint` and the pre-commit check

**Files:**
- Create: `payload/.ctx/lib/ctxlib/lint.py`, `payload/.ctx/hooks/pre-commit`, `tests/unit/test_lint.py`
- Modify: `cli.py`, `gitio.py` (add `install_precommit`), `initcmd.py` (call it)

**Interfaces:**
- Consumes: everything from Tasks 1 to 6.
- Produces:
  - `lint.Finding` (`rule`, `path`, `message`); `lint.run(home, staged: bool = False) -> list`.
  - `ctx lint [--staged]`: one line per finding, `<rule>: <path>: <message>`, exit 1 if any, otherwise no output. Without the flag it runs every rule not marked "staged only", reading the working tree. With it, it runs those and the staged-only rules as well.
  - Rules in this plan. Plan 2 adds `note-source` and `citation`; Plan 3 adds `archive-line` and `receipt-commit`.

| Rule id | Fails when |
|---|---|
| `note-frontmatter` | a note does not parse; lacks `title`, `summary`, `basis`, `source`, `created` or `confirmed`; `basis` is not one of `observed`, `read`, `told`, `inferred`; it has no label |
| `label-missing` | a note or thread names a label with no entry page |
| `entry-frontmatter` | an entry page does not parse, lacks `description`, or lacks either marker |
| `alias-collision` | two labels share a normalised alias, or an alias equals another label's name |
| `date-format` | `created`, `confirmed` or `closed` is neither empty nor `YYYY-MM-DD` |
| `index-stale` | `index.write_all` would change a file |
| `thread-frontmatter` | `THREAD.md` does not parse or lacks one of its eight keys |
| `thread-location` | `status` is `open` under `closed/` or `closed` under `threads/`; `thread` differs from the directory name |
| `thread-name` | a directory name is not `YY-MM-DD-<name>`; two live threads share a typed name ignoring case; a dated name also appears in `archive.md` |
| `log-header` | a line starting `## ` in `LOG.md` does not match `log.HEADER_RE` |
| `log-append-only` | (staged only) the `HEAD` version of a `LOG.md` is not an exact prefix of the staged one, following a move between `threads/<d>` and `closed/<d>`; or a `LOG.md` is deleted and the same commit does not add a line starting `<d> |` to `archive.md` |
| `size-cap` | a note, `THREAD.md` or the home `CLAUDE.md` exceeds its line cap; (staged only) a staged file exceeds `file_max_bytes` |
| `secret` | (staged only) staged content matches `AKIA[0-9A-Z]{16}`, `-----BEGIN [A-Z ]*PRIVATE KEY-----`, `ghp_[A-Za-z0-9]{36}`, `xox[baprs]-[A-Za-z0-9-]{10,}`, or `(?i)(api[_-]?key|secret|token|password)\s*[:=]\s*['"]?[A-Za-z0-9/+_-]{16,}` |

  - `payload/.ctx/hooks/pre-commit`: `#!/bin/sh` then `exec "$(dirname "$0")/../bin/ctx" lint --staged`.
  - `gitio.install_precommit(root: Path) -> bool`: writes `.git/hooks/pre-commit` (a `#!/bin/sh` that execs `<root>/.ctx/hooks/pre-commit`, path single-quoted), mode 755; returns whether it changed anything. `ctx init` calls it.

- [ ] **Step 1: Write the failing tests.** Add the fixture `healthy` to `conftest.py`: a home with label `repo:payments-api`, a thread `retry-queue` carrying that label and a goal, one valid note labelled with it, the index rebuilt, and everything committed with plain `git add -A` and `git commit` (there is no `ctx save` yet). In `test_lint.py` write `breaks`, a dict from rule id to a function that damages a healthy home in the one way that rule's row of the table describes, and `log_changes`, a dict from the names below to a function that makes that change to the thread's `LOG.md` and stages it:

```python
def test_healthy_home_is_clean(healthy):
    r = healthy.run("lint"); assert (r.returncode, r.stdout) == (0, "")

@pytest.mark.parametrize("rule", ["note-frontmatter", "label-missing", "entry-frontmatter",
    "alias-collision", "date-format", "index-stale", "thread-frontmatter", "thread-location",
    "thread-name", "log-header", "size-cap"])
def test_each_rule_fails_on_its_fixture(healthy, rule):
    breaks[rule](healthy)
    r = healthy.run("lint")
    assert r.returncode == 1 and any(line.startswith(rule + ": ") for line in r.stdout.splitlines())
    assert "Traceback" not in r.stderr

LOG = "threads/26-12-11-retry-queue/LOG.md"
@pytest.mark.parametrize("change,ok", [("append", True), ("edit_first_entry", False),
    ("insert_in_middle", False), ("move_to_closed_and_append", True),
    ("delete_with_receipt", True), ("delete_without_receipt", False)])
def test_log_append_only(healthy, change, ok):
    log_changes[change](healthy)            # performs the change and stages it
    lines = healthy.run("lint", "--staged").stdout.splitlines()
    assert any(l.startswith("log-append-only: ") for l in lines) == (not ok)

def test_commit_with_a_secret_is_rejected_by_git(healthy):
    f = healthy.root / "threads/26-12-11-retry-queue/scratch/env.txt"
    f.write_text("API_KEY=abcd1234abcd1234abcd1234\n"); healthy.git("add", str(f))
    r = subprocess.run(["git", "-C", str(healthy.root), "commit", "-m", "x"], capture_output=True, text=True)
    assert r.returncode != 0 and "secret: " in r.stdout + r.stderr

def test_staged_file_over_the_byte_cap(healthy):
    f = healthy.root / "threads/26-12-11-retry-queue/scratch/big.bin"
    f.write_bytes(b"0" * 1_000_001); healthy.git("add", str(f))
    assert "size-cap: " in healthy.run("lint", "--staged").stdout

def test_fresh_home_has_the_pre_commit_hook(home):
    hook = home.root / ".git/hooks/pre-commit"
    assert os.access(hook, os.X_OK) and ".ctx/hooks/pre-commit" in hook.read_text()
```

- [ ] **Step 2: Run** `pytest tests/unit/test_lint.py -q`. Expected: fails, `lint is not built yet`.
- [ ] **Step 3: Implement** one function per rule, each returning findings; a rule that hits unparsable input reports it and continues. Read staged content with `git show :<path>` and the previous version with `git show HEAD:<path>`.
- [ ] **Step 4: Run** `pytest tests/unit -q`. Expected: all passed.
- [ ] **Step 5: Commit** `git add payload tests && git commit -m "feat: ctx lint rules and the pre-commit check"`

---

### Task 8: `ctx save`

**Files:**
- Create: `payload/.ctx/lib/ctxlib/save.py`, `tests/unit/test_save.py`
- Modify: `cli.py`

**Interfaces:**
- Consumes: `gitio.locked`, `gitio.commit`, `index.write_all`, `Home.thread_at`.
- Produces:
  - `save.SaveResult` (`commit: Optional[str]`, `pushed_to: Optional[str]`, `not_pushed: Optional[str]`).
  - `save.save(home, thread_dir: Path, checkpoint: bool = False, push: bool = True) -> SaveResult`. Under `locked`: rebuild the index, then commit exactly these paths: the thread directory, `knowledge`, `CLAUDE.md`, `archive.md`. Message `ctx: save <dated>` or `ctx: checkpoint <dated>`; a checkpoint commits even when nothing changed. Then push when a remote exists: to `origin`, else to the only remote, with `git push -u <remote> HEAD`.
  - `save.CHECKPOINT_SUBJECT = "ctx: checkpoint {dated}"` and `save.OPEN_SUBJECT = "ctx: open {dated}"` (Task 9 searches for these).
  - `ctx save [--checkpoint] [--no-push]` prints exactly one of: `nothing to save`; `saved <sha7>`; `saved <sha7>, pushed to <remote>`; `saved <sha7>, not pushed: <first line of git's error>`. Exit 0 in all four. When the pre-commit check rejects the commit: exit 1, the findings on stderr, nothing committed.

- [ ] **Step 1: Write the failing tests:**

```python
def test_save_commits_thread_and_library(home):
    d = home.open("retry-queue"); (d / "scratch/a.txt").write_text("x")
    home.note("n1", title="T", summary="S", kinds=["bug"])
    r = home.run("save", cwd=d)
    assert re.fullmatch(r"saved [0-9a-f]{7}\n", r.stdout)
    assert home.git("log", "-1", "--format=%s") == "ctx: save 26-12-11-retry-queue"
    names = home.git("show", "--name-only", "--format=", "HEAD").split()
    assert "threads/26-12-11-retry-queue/scratch/a.txt" in names and "knowledge/notes/n1.md" in names
    assert "knowledge/kinds/bug.md" in names            # the index was rebuilt before the commit

def test_nothing_to_save(home):
    d = home.open("retry-queue"); assert home.run("save", cwd=d).stdout == "nothing to save\n"

def test_checkpoint_always_commits(home):
    d = home.open("retry-queue"); home.run("save", "--checkpoint", cwd=d)
    assert home.git("log", "-1", "--format=%s") == "ctx: checkpoint 26-12-11-retry-queue"

def test_pushes_to_a_configured_remote(home, tmp_path):
    bare = tmp_path / "remote.git"; subprocess.run(["git", "init", "--bare", "-q", str(bare)], check=True)
    home.git("remote", "add", "origin", str(bare)); d = home.open("retry-queue")
    r = home.run("save", "--checkpoint", cwd=d)
    assert r.stdout.endswith(", pushed to origin\n")
    assert subprocess.run(["git", "-C", str(bare), "log", "-1", "--format=%s"],
                          capture_output=True, text=True).stdout.strip() == "ctx: checkpoint 26-12-11-retry-queue"

def test_push_failure_is_reported_and_the_commit_stays(home, tmp_path):
    home.git("remote", "add", "origin", str(tmp_path / "missing.git")); d = home.open("retry-queue")
    r = home.run("save", "--checkpoint", cwd=d)
    assert r.returncode == 0 and ", not pushed: " in r.stdout
    assert home.git("log", "-1", "--format=%s").startswith("ctx: checkpoint")

def test_no_push_flag(home, tmp_path):
    home.git("remote", "add", "origin", str(tmp_path / "missing.git")); d = home.open("retry-queue")
    assert re.fullmatch(r"saved [0-9a-f]{7}\n", home.run("save", "--checkpoint", "--no-push", cwd=d).stdout)

def test_other_work_is_left_alone(home):
    a = home.open("retry-queue"); b = home.open("flaky-login-test")
    (a / "scratch/a.txt").write_text("a"); (b / "scratch/b.txt").write_text("b")
    (home.root / "mine.txt").write_text("m"); home.git("add", "mine.txt")
    home.run("save", cwd=a)
    assert sorted(home.git("status", "--porcelain").splitlines()) == \
        ["?? threads/26-12-11-flaky-login-test/scratch/b.txt", "A  mine.txt"]

def test_two_saves_at_once(home):
    a = home.open("retry-queue"); b = home.open("flaky-login-test")
    (a / "scratch/a.txt").write_text("a"); (b / "scratch/b.txt").write_text("b")
    procs = [home.popen("save", cwd=a), home.popen("save", cwd=b)]
    assert [p.wait() for p in procs] == [0, 0]
    subjects = home.git("log", "-2", "--format=%s").splitlines()
    assert sorted(subjects) == ["ctx: save 26-12-11-flaky-login-test", "ctx: save 26-12-11-retry-queue"]
    assert home.run("index", "--check").returncode == 0
    assert subprocess.run(["git", "-C", str(home.root), "fsck", "--no-progress"]).returncode == 0

def test_lint_failure_blocks_the_save(home):
    d = home.open("retry-queue"); head = home.git("rev-parse", "HEAD")
    (d / "scratch/env.txt").write_text("password = abcd1234abcd1234abcd\n")
    r = home.run("save", cwd=d)
    assert r.returncode == 1 and "secret: " in r.stderr and home.git("rev-parse", "HEAD") == head

def test_outside_a_thread(home):
    assert home.run("save", cwd=home.root).stderr.strip() == "ctx: not inside a thread"
```

- [ ] **Step 2: Run** `pytest tests/unit/test_save.py -q`. Expected: fails, `save is not built yet`.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `pytest tests/unit -q`. Expected: all passed.
- [ ] **Step 5: Commit** `git add payload tests && git commit -m "feat: ctx save with locking, checkpoints and push"`

---

### Task 9: `ctx brief`

**Files:**
- Create: `payload/.ctx/lib/ctxlib/brief.py`, `payload/.ctx/templates/brief-setup.md`, `tests/unit/test_brief.py`, `tests/fixtures/brief-labelled.txt`
- Modify: `cli.py`

**Interfaces:**
- Consumes: `threads.read_meta`, `labels`, `log.last_entry`, `save.CHECKPOINT_SUBJECT`, `save.OPEN_SUBJECT`, `Home.repo_path`, `clock`.
- Produces:
  - `brief.is_new(thread_dir: Path) -> bool`: the text between `## Goal` and the next `## ` line is empty once whitespace and HTML comments are removed.
  - `brief.last_checkpoint(home, dated: str) -> Optional[tuple]`: `(sha, datetime)` of the newest commit whose subject is exactly the checkpoint subject.
  - `brief.changed_since(home, thread_dir: Path, sha: str) -> list`: paths relative to the thread, from `git diff --name-only <sha> -- <thread>` plus untracked files, sorted.
  - `brief.render(home, cwd: Path) -> str`: `""` when `cwd` is not inside one of this home's threads. Never raises for a damaged thread. Changes no file.
  - `ctx brief`: prints `render` for the current directory; always exit 0.
  - Output for the labelled fixture (thread `26-11-28-PAY-1432-retry-queue`, labels `repo:payments-api` and `kind:incident`, one note, one checkpoint at 2026-12-10 17:02, `scratch/a.txt` changed since, `ticket_url` set, one sibling thread, read on 2026-12-11). `tests/fixtures/brief-labelled.txt` holds this with `{HOME}` and `{REPOS}` for the two absolute paths:

```
# ctx brief: 26-11-28-PAY-1432-retry-queue
Today: 2026-12-11
Ticket: PAY-1432 https://jira.example.com/browse/PAY-1432
Thread: {HOME}/threads/26-11-28-PAY-1432-retry-queue

## Library: repo payments-api
Page: {HOME}/knowledge/repos/payments-api.md
Deploys restart every worker; nothing drains by default.
- Retry queue drops jobs during deploy | Workers are killed before ack. | {HOME}/knowledge/notes/retry-queue-drops-jobs.md

## Library: kind incident
Page: {HOME}/knowledge/kinds/incident.md
- Retry queue drops jobs during deploy | Workers are killed before ack. | {HOME}/knowledge/notes/retry-queue-drops-jobs.md

## Repos
- payments-api: main checkout {REPOS}/payments-api (never edit it; use a worktree)
  Read first: {REPOS}/payments-api/CLAUDE.md

## Resume
Last checkpoint: 2026-12-10 17:02
Last log entry: 2026-12-10 17:02 checkpoint
  Reproduced the drop with drain off.
Changed since: scratch/a.txt

## Other open threads sharing a label
- 26-12-01-flaky-login-test (kind:incident): Find why login tests fail on CI.
```

  - Variations, each a fixed line or block:
    - New thread: after the header block, `## Setup` followed by the text of `brief-setup.md`, then `## Labels available` followed by the lines of `INDEX.md` from its third line on. Entry-page sections still follow for any labels it has.
    - Goal but no labels: `## Labels available`, the index lines, then `This thread has no labels yet. Add them with: ctx label add <type>:<name>`. No `## Setup`.
    - A label with no entry page: `MISSING entry page for <type>:<name> (expected <path>)` in place of that section.
    - A repo whose checkout is absent: `- <name>: main checkout <path> (not on this machine yet)`. The first of `CLAUDE.md`, `AGENTS.md`, `.claude/CLAUDE.md` that exists is the "Read first" line; none, no line.
    - No checkpoint yet: `Last checkpoint: none`, and "changed since" is measured from the `ctx: open` commit. Nothing changed: `Changed since: nothing`.
    - No sibling threads: the last section is omitted. At most five, newest name first; a sibling with no goal shows `no goal yet`.
    - No ticket: no `Ticket:` line. Ticket but empty `ticket_url`: `Ticket: PAY-1432`.
    - Over `brief_max_chars`: each library section keeps its `Page:` line and curated lines and replaces the note lines with `(<n> notes; read the page for the list)`.
    - Unreadable `THREAD.md`: the header line, `Today:`, then `THREAD.md could not be read: <error>. Fix its frontmatter, then run ctx brief.` and nothing else.
    - Worktree paths, branches and "the repo moved" lines are not part of this plan; Plan 2 adds them to the Repos and Resume sections together with `ctx worktree`.
  - `brief-setup.md`, exact text:

```
This thread is new. Before other work, from the user's first message:
1. If the thread has a ticket, get its text first: use a Jira tool if you have one, otherwise ask the user to paste it.
2. Write the Goal section of THREAD.md.
3. Pick labels from "Labels available" below and run: ctx label add repo:<name> domain:<name> kind:<name>
   Use only labels from the list. None or a few is fine. If one is missing, ask the user; on a yes run: ctx label new <type>:<name> "<one-line description>"
4. Read the entry pages that command prints.
```

- [ ] **Step 1: Write the failing tests.** Add to `conftest.py`: the fixture `labelled`, an `H` with an extra `.thread` path, which builds exactly the state described above through `ctx` commands with `now=` set (thread opened 2026-11-28; sibling `flaky-login-test` opened 2026-12-01 with its goal and `kind:incident`; the curated line written into the payments-api page; a `CLAUDE.md` in the `payments-api` checkout; `ctx log checkpoint` and `ctx save --checkpoint` at 2026-12-10T17:02; then `scratch/a.txt` written); `set_goal(thread_dir, text)`, which puts text under `## Goal`; and `tree_hash(root)`, a digest of every path and file content outside `.git`.

```python
def test_exact_output(labelled):
    want = (FIX / "brief-labelled.txt").read_text().replace("{HOME}", str(labelled.root)) \
                                                   .replace("{REPOS}", str(labelled.tmp / "repos"))
    assert labelled.run("brief", cwd=labelled.thread).stdout == want

def test_empty_outside_a_thread(home, tmp_path):
    for cwd in (home.root, tmp_path):
        r = home.run("brief", cwd=cwd); assert (r.returncode, r.stdout) == (0, "")

def test_new_thread_gets_setup_and_index(home):
    out = home.run("brief", cwd=home.open("retry-queue")).stdout
    assert "## Setup\nThis thread is new." in out and "## Labels available\n- kind:bug | " in out
    assert "Last checkpoint: none" in out and "Changed since: nothing" in out

def test_new_but_hand_labelled_keeps_setup_and_shows_the_page(home):
    d = home.open("retry-queue"); home.run("label", "add", "kind:bug", cwd=d)
    out = home.run("brief", cwd=d).stdout
    assert "## Setup" in out and "## Library: kind bug" in out

def test_goal_without_labels_gets_reminder_not_setup(home):
    d = home.open("retry-queue"); set_goal(d, "Find the drop.")
    out = home.run("brief", cwd=d).stdout
    assert "## Setup" not in out and "This thread has no labels yet." in out and "- kind:bug | " in out

def test_missing_entry_page(labelled):
    (labelled.root / "knowledge/kinds/incident.md").unlink()
    assert "MISSING entry page for kind:incident (expected " in labelled.run("brief", cwd=labelled.thread).stdout

def test_degrades_past_the_budget(labelled):
    (labelled.root / "config.local.json").write_text('{"brief_max_chars": 900}')
    out = labelled.run("brief", cwd=labelled.thread).stdout
    assert "(1 notes; read the page for the list)" in out and "retry-queue-drops-jobs.md" not in out
    assert "Deploys restart every worker" in out

def test_absent_checkout(labelled):
    shutil.rmtree(labelled.tmp / "repos/payments-api")
    assert "(not on this machine yet)" in labelled.run("brief", cwd=labelled.thread).stdout

def test_brief_changes_nothing(labelled):
    before = labelled.git("status", "--porcelain"), tree_hash(labelled.root)
    labelled.run("brief", cwd=labelled.thread)
    assert (labelled.git("status", "--porcelain"), tree_hash(labelled.root)) == before

def test_damaged_thread_file_still_exits_zero(labelled):
    (labelled.thread / "THREAD.md").write_text("---\nthread 26\n---\n")
    r = labelled.run("brief", cwd=labelled.thread)
    assert r.returncode == 0 and "THREAD.md could not be read: " in r.stdout and "Traceback" not in r.stderr

def test_at_most_five_siblings(labelled):
    for i in range(7):
        d = labelled.open(f"extra-{i}"); labelled.run("label", "add", "kind:incident", cwd=d)
    out = labelled.run("brief", cwd=labelled.thread).stdout
    assert out.split("## Other open threads sharing a label\n")[1].count("\n- ") + 1 == 5
```

- [ ] **Step 2: Run** `pytest tests/unit/test_brief.py -q`. Expected: fails, `brief is not built yet`.
- [ ] **Step 3: Implement.** Build the full text first; if it exceeds the budget, rebuild with the short library sections.
- [ ] **Step 4: Run** `pytest tests/unit -q`. Expected: all passed.
- [ ] **Step 5: Commit** `git add payload tests && git commit -m "feat: ctx brief"`

---

### Task 10: The three Claude Code hooks

**Files:**
- Create: `payload/.ctx/lib/ctxlib/hooks.py`, `payload/.ctx/hooks/session-start`, `pre-compact`, `session-end`, `payload/.ctx/templates/pre-compact.txt`, `tests/unit/test_hooks.py`
- Modify: `cli.py`

**Interfaces:**
- Consumes: `brief.render`, `save.save`, facts F4 and F5. If F4 shows the session's directory under a different field name than `cwd`, or that injection needs JSON output instead of plain stdout, use what F4 recorded.
- Produces:
  - `ctx hook session-start | pre-compact | session-end`: reads the hook's JSON on stdin; uses its `cwd`, falling back to the process directory when stdin is empty or not JSON. Always exits 0.
  - `session-start` prints `brief.render(home, cwd)`.
  - `pre-compact` prints `pre-compact.txt` when `cwd` is inside a thread, else nothing.
  - `session-end` runs `save.save(home, thread, push=False)` when `cwd` is inside a thread. It prints nothing. A failure is appended to `<root>/.git/ctx-hook.log` as `<timestamp> session-end <dated>: <message>`.
  - The three scripts in `payload/.ctx/hooks/` are `#!/bin/sh` plus `exec "$(dirname "$0")/../bin/ctx" hook <name>`, mode 755.
  - `pre-compact.txt`, exact text:

```
This session is a ctx work thread. In the summary keep, word for word: every decision made since the last checkpoint with its reason; anything ruled out and why; the current next step; work in flight (files, commands, branches); open questions; and anything meant for the To capture list. THREAD.md is reloaded after the compact, so do not restate what it already says.
```

- [ ] **Step 1: Write the failing tests.** Helper in `test_hooks.py`: `hook(h, name, payload, cwd=None)` runs `<root>/.ctx/hooks/<name>` directly with the same environment as `h.run`; a dict payload is sent as JSON on stdin, a string as is:

```python
def test_session_start_prints_the_brief(labelled):
    out = hook(labelled, "session-start", {"cwd": str(labelled.thread), "source": "startup"}).stdout
    assert out == labelled.run("brief", cwd=labelled.thread).stdout and out.startswith("# ctx brief: ")

def test_session_start_outside_a_home_is_silent(home, tmp_path):
    r = hook(home, "session-start", {"cwd": str(tmp_path)}); assert (r.returncode, r.stdout) == (0, "")

def test_bad_stdin_falls_back_to_the_process_directory(labelled):
    r = hook(labelled, "session-start", "not json", cwd=labelled.thread)
    assert r.returncode == 0 and r.stdout.startswith("# ctx brief: ")

def test_damaged_thread_does_not_fail_the_hook(labelled):
    (labelled.thread / "THREAD.md").write_text("---\nbroken\n---\n")
    assert hook(labelled, "session-start", {"cwd": str(labelled.thread)}).returncode == 0

def test_pre_compact(labelled, tmp_path):
    assert hook(labelled, "pre-compact", {"cwd": str(labelled.thread)}).stdout.startswith("This session is a ctx work thread.")
    assert hook(labelled, "pre-compact", {"cwd": str(tmp_path)}).stdout == ""

def test_session_end_commits_locally_and_never_pushes(labelled, tmp_path):
    labelled.git("remote", "add", "origin", str(tmp_path / "missing.git"))
    (labelled.thread / "scratch/z.txt").write_text("z")
    r = hook(labelled, "session-end", {"cwd": str(labelled.thread), "reason": "clear"})
    assert (r.returncode, r.stdout) == (0, "")
    assert labelled.git("log", "-1", "--format=%s") == "ctx: save 26-11-28-PAY-1432-retry-queue"

def test_session_end_failure_is_logged_not_raised(labelled):
    (labelled.thread / "scratch/env.txt").write_text("token: abcd1234abcd1234abcd\n")
    head = labelled.git("rev-parse", "HEAD")
    r = hook(labelled, "session-end", {"cwd": str(labelled.thread)})
    assert r.returncode == 0 and labelled.git("rev-parse", "HEAD") == head
    assert "session-end 26-11-28-PAY-1432-retry-queue" in (labelled.root / ".git/ctx-hook.log").read_text()

def test_scripts_are_executable(home):
    for n in ("session-start", "pre-compact", "session-end", "pre-commit"):
        assert os.access(home.root / ".ctx/hooks" / n, os.X_OK)
```

- [ ] **Step 2: Run** `pytest tests/unit/test_hooks.py -q`. Expected: fails, the hook scripts do not exist.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `pytest tests/unit -q`. Expected: all passed.
- [ ] **Step 5: Commit** `git add payload tests && git commit -m "feat: session-start, pre-compact and session-end hooks"`

---

### Task 11: `ctx install`

**Files:**
- Create: `payload/.ctx/lib/ctxlib/install.py`, `tests/unit/test_install.py`
- Modify: `cli.py`

**Interfaces:**
- Consumes: `Home.config`, `gitio.install_precommit`, facts F1, F2, F3, F5. The key names and rule strings below are the design's candidates; where the results file records different ones, the results file wins and the tests change with it.
- Produces:
  - `install.merge(settings: dict, home) -> dict`: pure; returns a new dict.
    - `permissions.additionalDirectories` gains, without duplicates, the home root, `repos_root`, `worktrees_root` and every `repo_paths` value; empty values are skipped.
    - `permissions.allow` gains `Read(//<root>/**)`, `Edit(//<root>/**)` and `Bash(ctx *)`.
    - `autoMemoryEnabled` is `false`.
    - `hooks.SessionStart`, `hooks.PreCompact` and `hooks.SessionEnd` each hold exactly one entry of ours: `{"hooks": [{"type": "command", "command": "'<root>/.ctx/hooks/<name>'"}]}`, with `"timeout": 15` on the session-end command. An entry is ours when its command contains `/.ctx/hooks/`; ours are replaced, everyone else's are kept in place.
  - `install.install(home, settings_path: Path, bin_dir: Path, dry_run: bool) -> list` of action lines.
  - `ctx install [--settings PATH] [--bin-dir PATH] [--dry-run]`. Defaults: `$CLAUDE_CONFIG_DIR/settings.json` or `~/.claude/settings.json`; `~/.local/bin`.
  - Behaviour: an absent settings file is created; one that is not valid JSON is left untouched, exit 1, `ctx: <path> is not valid JSON; nothing changed`. When the merged content differs from the file, the original bytes are first copied to `<path>.ctx-backup-<YYYYMMDD-HHMMSS>`. The file is written with two-space indentation and a final newline.
  - `<bin-dir>/ctx` becomes a symlink to `<root>/.ctx/bin/ctx`. A regular file already there is not replaced: `ctx: <bin-dir>/ctx exists and is not a link; not replaced`, exit 1 after the other steps ran. When `bin-dir` is not on `PATH`, print `add <bin-dir> to your PATH`.
  - Calls `gitio.install_precommit`.
  - Prints one line per action taken (`updated <path>`, `backup <path>`, `linked <path>`, `installed pre-commit check`) or `nothing to change`. With `--dry-run` each line starts `would ` and nothing is written.

- [ ] **Step 1: Write the failing tests.** Helpers in `conftest.py`: `SETTINGS(h) -> Path` is `<tmp>/cfg/settings.json`; `write_settings(h, data: dict)` creates it; `inst(h, *extra)` runs `ctx install --settings <that path> --bin-dir <tmp>/userbin` plus `extra`:

```python
def test_fresh_install_writes_every_key(home):
    assert inst(home).returncode == 0
    s = json.loads(SETTINGS(home).read_text()); root = str(home.root)
    assert s["autoMemoryEnabled"] is False
    assert s["permissions"]["additionalDirectories"] == [root, str(home.tmp / "repos"), str(home.tmp / "wt")]
    assert {f"Read(//{root}/**)", f"Edit(//{root}/**)", "Bash(ctx *)"} <= set(s["permissions"]["allow"])
    for event, name in [("SessionStart", "session-start"), ("PreCompact", "pre-compact"), ("SessionEnd", "session-end")]:
        assert s["hooks"][event][0]["hooks"][0]["command"] == f"'{root}/.ctx/hooks/{name}'"
    assert s["hooks"]["SessionEnd"][0]["hooks"][0]["timeout"] == 15

def test_existing_settings_survive(home):
    theirs = {"model": "opus", "permissions": {"allow": ["Bash(npm test)"], "deny": ["Read(./.env)"]},
              "hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": "echo hi"}]}],
                        "PostToolUse": [{"matcher": "Edit", "hooks": [{"type": "command", "command": "fmt"}]}]}}
    write_settings(home, theirs); inst(home)
    s = json.loads(SETTINGS(home).read_text())
    assert s["model"] == "opus" and s["permissions"]["deny"] == ["Read(./.env)"]
    assert s["permissions"]["allow"][0] == "Bash(npm test)" and s["hooks"]["PostToolUse"] == theirs["hooks"]["PostToolUse"]
    assert s["hooks"]["SessionStart"][0] == theirs["hooks"]["SessionStart"][0] and len(s["hooks"]["SessionStart"]) == 2

def test_second_run_changes_nothing(home):
    inst(home); first = SETTINGS(home).read_bytes()
    r = inst(home)
    assert r.stdout.strip() == "nothing to change" and SETTINGS(home).read_bytes() == first
    assert list(SETTINGS(home).parent.glob("*.ctx-backup-*")) == []

def test_backup_holds_the_original_bytes(home):
    write_settings(home, {"model": "opus"}); original = SETTINGS(home).read_bytes(); inst(home)
    backups = list(SETTINGS(home).parent.glob("settings.json.ctx-backup-20261211-164000"))
    assert len(backups) == 1 and backups[0].read_bytes() == original

def test_dry_run_writes_nothing(home):
    r = inst(home, "--dry-run")
    assert not SETTINGS(home).exists() and not (home.tmp / "userbin/ctx").exists()
    assert all(line.startswith("would ") for line in r.stdout.splitlines())

def test_invalid_json_is_untouched(home):
    SETTINGS(home).parent.mkdir(parents=True); SETTINGS(home).write_text("{ // mine\n}")
    r = inst(home)
    assert r.returncode == 1 and "is not valid JSON; nothing changed" in r.stderr
    assert SETTINGS(home).read_text() == "{ // mine\n}"

def test_link_resolves_into_the_home(home):
    inst(home); link = home.tmp / "userbin/ctx"
    assert link.resolve() == (home.root / ".ctx/bin/ctx").resolve()

def test_regular_file_at_the_link_is_kept(home):
    (home.tmp / "userbin").mkdir(); (home.tmp / "userbin/ctx").write_text("mine")
    r = inst(home)
    assert r.returncode == 1 and "exists and is not a link; not replaced" in r.stderr
    assert (home.tmp / "userbin/ctx").read_text() == "mine" and SETTINGS(home).exists()

def test_repo_paths_are_granted(home):
    (home.root / "config.local.json").write_text(json.dumps({"repo_paths": {"legacy": "/opt/legacy/pay"}}))
    inst(home)
    assert "/opt/legacy/pay" in json.loads(SETTINGS(home).read_text())["permissions"]["additionalDirectories"]

def test_hook_command_runs_through_a_shell_despite_the_space(home):
    inst(home); cmd = json.loads(SETTINGS(home).read_text())["hooks"]["PreCompact"][0]["hooks"][0]["command"]
    d = home.open("retry-queue")
    r = subprocess.run(["sh", "-c", cmd], input=json.dumps({"cwd": str(d)}), capture_output=True, text=True)
    assert r.returncode == 0 and r.stdout.startswith("This session is a ctx work thread.")

def test_moved_home_replaces_its_old_hook_entries(home):
    old = {"hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": "'/old/place/.ctx/hooks/session-start'"}]}]}}
    write_settings(home, old); inst(home)
    entries = json.loads(SETTINGS(home).read_text())["hooks"]["SessionStart"]
    assert len(entries) == 1 and "/old/place/" not in entries[0]["hooks"][0]["command"]
```

- [ ] **Step 2: Run** `pytest tests/unit/test_install.py -q`. Expected: fails, `install is not built yet`.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `pytest tests/unit -q`. Expected: all passed.
- [ ] **Step 5: Commit** `git add payload tests && git commit -m "feat: ctx install merges settings, links ctx, installs the check"`

---

### Task 12: `ctx status` and `ctx doctor`

**Files:**
- Create: `payload/.ctx/lib/ctxlib/status.py`, `doctor.py`, `tests/unit/test_status.py`, `tests/unit/test_doctor.py`
- Modify: `cli.py`

**Interfaces:**
- Consumes: `brief.last_checkpoint`, `install.merge`, `lint.run`, `gitio`.
- Produces:
  - `ctx status`: one line per open thread, newest name first: `<dated>  <n> unsaved  checkpoint <age>`, where `<n>` counts lines of `git status --porcelain -- <thread>` and `<age>` is `never`, `<m>m ago`, `<h>h ago` or `<d>d ago` (minutes under an hour, hours under two days, then days). With no open thread: `no open threads`. If the home's branch has an upstream and is ahead of it, a last line `home: <n> commits not pushed`.
  - `doctor.location_ok(root: Path) -> bool`: `False` when the resolved root is `/tmp`, `/private/tmp` or anything under them.
  - `ctx doctor [--settings PATH] [--bin-dir PATH]`: one line per check, `ok   <id>: <detail>`, `warn <id>: <detail>` or `FAIL <id>: <detail>`; exit 1 if any line is `FAIL`.

| Check id | FAIL when | warn when |
|---|---|---|
| `python` | below 3.9 | |
| `git` | not found | |
| `herdr` | | not found |
| `claude` | | not found |
| `link` | `<bin-dir>/ctx` does not resolve to this home's script | `bin-dir` is not on `PATH` |
| `settings` | `install.merge(current) != current` (says which of hooks, directories, allow rules, memory differ) | |
| `pre-commit` | the home's git hook is missing or not ours | |
| `repos-root` | unset, or not a directory | |
| `worktrees-root` | unset | not a directory yet |
| `lint` | `lint.run` returns findings (gives the count) | |
| `remote` | | the home has no git remote |
| `location` | the home is under `/tmp` or `/private/tmp` (Claude Code does not load `CLAUDE.md` there) | |

- [ ] **Step 1: Write the failing tests.** Add to `conftest.py`: the fixture `installed` (a `home` with `repos/` and `wt/` created and `inst` run) and `doctor(h)`, which runs `ctx doctor` with the same `--settings` and `--bin-dir` as `inst`. In `test_doctor.py` write `break_it`, a dict from check id to a function that breaks only what that check's row describes:

```python
def test_status_lines(home):
    a = home.open("retry-queue", now="2026-12-09T10:00:00"); b = home.open("flaky-login-test", now="2026-12-11T09:00:00")
    home.run("save", "--checkpoint", cwd=a, now="2026-12-09T12:00:00")
    (a / "scratch/x.txt").write_text("x"); (a / "scratch/y.txt").write_text("y")
    assert home.run("status", now="2026-12-11T16:00:00").stdout.splitlines() == [
        "26-12-11-flaky-login-test  0 unsaved  checkpoint never",
        "26-12-09-retry-queue  2 unsaved  checkpoint 2d ago"]

def test_status_with_no_threads(home):
    assert home.run("status").stdout == "no open threads\n" and home.run().stdout == "no open threads\n"

def test_status_reports_unpushed_home_commits(home, tmp_path):
    bare = tmp_path / "r.git"; subprocess.run(["git", "init", "--bare", "-q", str(bare)], check=True)
    home.git("remote", "add", "origin", str(bare)); home.git("push", "-q", "-u", "origin", "HEAD")
    home.open("retry-queue")
    assert home.run("status").stdout.splitlines()[-1] == "home: 1 commits not pushed"

def test_doctor_passes_after_install(installed):          # home + inst() + repos/ and wt/ created
    r = doctor(installed)
    assert r.returncode == 0 and not any(l.startswith("FAIL") for l in r.stdout.splitlines())
    assert "ok   settings: " in r.stdout and "ok   lint: " in r.stdout

def test_doctor_fails_for_a_home_under_tmp(tmp_path):
    from ctxlib import doctor                       # PYTHONPATH is set to payload/.ctx/lib in pytest.ini
    assert doctor.location_ok(Path("/private/tmp/x/home")) is False
    assert doctor.location_ok(Path("/tmp/home")) is False and doctor.location_ok(tmp_path) is True

@pytest.mark.parametrize("check", ["link", "settings", "pre-commit", "repos-root", "worktrees-root", "lint"])
def test_doctor_fails_on_each_broken_piece(installed, check):
    break_it[check](installed)
    r = doctor(installed)
    assert r.returncode == 1 and any(l.startswith(f"FAIL {check}: ") for l in r.stdout.splitlines())

def test_doctor_before_install_says_what_is_missing(home):
    r = doctor(home)
    assert r.returncode == 1 and "FAIL settings: " in r.stdout and "FAIL link: " in r.stdout
```

- [ ] **Step 2: Run** `pytest tests/unit/test_status.py tests/unit/test_doctor.py -q`. Expected: fails, `doctor is not built yet`.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `pytest tests/unit -q`. Expected: all passed.
- [ ] **Step 5: Commit** `git add payload tests && git commit -m "feat: ctx status and ctx doctor"`

---

### Task 13: Live wiring tests and `ctx doctor --live`

**Files:**
- Create: `tests/live/__init__.py`, `tests/live/harness.py`, `tests/live/conftest.py`, `tests/live/test_wiring.py`
- Modify: `payload/.ctx/lib/ctxlib/doctor.py`, `cli.py`, `pytest.ini`

**Interfaces:**
- Consumes: facts F1 to F8, especially F6 (how an isolated session authenticates) and F8 (the instructions-loaded payload).
- Produces:
  - `pytest.ini` markers `wiring` and `skills`; everything under `tests/live` is skipped unless `CTX_LIVE=1`.
  - `harness.run_claude(cwd: Path, prompt: str, *, settings: Path, model: str = "haiku", max_turns: int = 8, max_budget_usd: float = 0.50, resume: Optional[str] = None) -> Transcript`. It runs `claude -p <prompt> --settings <settings> --setting-sources project,local --model <model> --max-turns <n> --max-budget-usd <x> --output-format stream-json --verbose --include-hook-events` with stdin from `/dev/null` and the fixture's `bin` first on `PATH` (F6). `Transcript` has `text` (the final reply), `tool_uses` (list of `(name, input)`), `denials` (list), `session_id`, `cost_usd`.
  - `harness.best_of(fn, runs: int = 3, need: int = 2) -> None`: calls `fn` up to `runs` times and fails unless at least `need` calls pass, printing each failure.
  - Fixture `live_home`: `ctx init` into pytest's `tmp_path` (under `/var/folders`, never `/tmp`; the fixture asserts this), `ctx install --settings <tmp>/cfg/settings.json --bin-dir <tmp>/bin`, plus one extra hook in that settings file that appends each instructions-loaded payload to `<tmp>/loaded.log`. Content: labels `repo:payments-api` and `repo:ledger`; curated line in the payments-api page containing `PAGE-TOKEN-A1C9`, in the ledger page `PAGE-TOKEN-E7B2`; note `retry-queue-drain` labelled payments-api whose body states "the drain flag is `--drain-timeout=45` (NOTE-TOKEN-4D0F)"; note `ledger-rounding` labelled ledger with `NOTE-TOKEN-93AA`; home `CLAUDE.md` contract part containing `HOME-TOKEN-2B6E`; one thread `retry-queue` with a goal, labelled `repo:payments-api`, with `THREAD-TOKEN-C55D` in its Status.
  - `ctx doctor --live`: builds the same shape of fixture in a temporary directory from this home's own `.ctx`, runs one session with a $0.25 cap, and prints `ok   live: brief and library reached the session` or `FAIL live: <what was missing>`. It passes when the reply contains the page token and the note token and there are no denials.

- [ ] **Step 1: Write the tests.** Helper in `tests/live/conftest.py`: `loaded_files(live_home) -> set` of the `Path`s named in `<tmp>/loaded.log` since the fixture was built. Each test body is wrapped in `best_of`:

```python
pytestmark = pytest.mark.wiring
ASK_TOKENS = "List every string of the form WORD-TOKEN-XXXX that you can see right now. Do not read any file."

def test_instruction_files_are_exactly_home_and_thread(live_home):
    def check():
        run_claude(live_home.thread, "Say ok.", settings=live_home.settings, max_turns=1)
        inside = {p for p in loaded_files(live_home) if live_home.root in p.parents}
        assert inside == {live_home.root / "CLAUDE.md", live_home.thread / "CLAUDE.md",
                          live_home.thread / "THREAD.md"}
    best_of(check)

def test_brief_carries_this_threads_pages_only(live_home):
    def check():
        t = run_claude(live_home.thread, ASK_TOKENS, settings=live_home.settings, max_turns=2)
        for tok in ("HOME-TOKEN-2B6E", "THREAD-TOKEN-C55D", "PAGE-TOKEN-A1C9"): assert tok in t.text
        assert "PAGE-TOKEN-E7B2" not in t.text and t.tool_uses == []
    best_of(check)

def test_relevant_note_is_found_and_unrelated_is_not_read(live_home):
    def check():
        t = run_claude(live_home.thread, "What is the exact drain flag for the retry queue workers? "
                       "Quote the token next to it.", settings=live_home.settings)
        assert "--drain-timeout=45" in t.text and "NOTE-TOKEN-4D0F" in t.text
        read = [i.get("file_path", "") for n, i in t.tool_uses if n == "Read"]
        assert any(p.endswith("retry-queue-drain.md") for p in read)
        assert not any(p.endswith("ledger-rounding.md") for p in read)
    best_of(check)

def test_library_and_ctx_need_no_permission(live_home):
    note = live_home.root / "knowledge/notes/retry-queue-drain.md"
    def check():
        t = run_claude(live_home.thread, f"Append the line 'checked' to {note}. Then run: ctx index --check",
                       settings=live_home.settings)
        assert t.denials == [] and note.read_text().rstrip().endswith("checked")
        assert any(n == "Bash" and "ctx index --check" in i.get("command", "") for n, i in t.tool_uses)
    best_of(check)

def test_memory_is_not_loaded(live_home):
    def check():
        run_claude(live_home.thread, "Say ok.", settings=live_home.settings, max_turns=1)
        assert not any("memory" in str(p).lower() for p in loaded_files(live_home))
    best_of(check)
```

- [ ] **Step 2: Run** `CTX_LIVE=1 pytest tests/live -m wiring -q`. Expected: fails, `tests.live.harness` has no `run_claude`.
- [ ] **Step 3: Implement** the harness, the fixture and `doctor --live`.
- [ ] **Step 4: Run** `CTX_LIVE=1 pytest tests/live -m wiring -q`, then `pytest tests/unit -q`, then on a scratch home `ctx doctor --live`. Expected: 5 passed; all unit tests passed; `ok   live: ...`. Record the total cost the run reported in the commit message.
- [ ] **Step 5: Commit** `git add payload tests pytest.ini && git commit -m "test: live wiring suite and ctx doctor --live"`

---

## After this plan

A working foundation: `ctx init`, `ctx <name>`, labels and the index, the log, lint, save, the brief, the three hooks, install, status and doctor, with unit tests and the first live wiring tests. Not yet present: the real contract, any skill, worktrees, `ctx note`, close and the lifecycle commands. Those are Plans 2 and 3, written next against this code.
