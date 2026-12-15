# ctx Plan 2 of 3: Worktrees, Notes, the Contract and Two Skills Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make a thread usable for real work: the agent knows the rules (the contract), sets a new thread up on its first turn, changes code only in a worktree, and the user can run `/ctx-checkpoint` and `/ctx-capture`.

**Architecture:** Four tasks add mechanics to `ctxlib` (worktrees, Repo state, notes, a guarded save), each unit-tested without a model. Three tasks add prose (the contract in the home `CLAUDE.md`, two `SKILL.md` files), each judged by real Claude Code sessions in the live suite. Prose only names commands that the mechanics tasks built, and a unit test enforces that.

**Tech Stack:** bash 3.2, Python 3.9+ standard library, git, Claude Code CLI; pytest for tests (development only).

**Spec:** `docs/superpowers/specs/2026-12-11-ctx-system-design.md` (approved revision 4, with "Changes made while building plan 1"). Read it before any task. Wiring facts F1 to F9 are in `docs/superpowers/specs/2026-12-11-step0-wiring-results.md`. Notes carried from plan 1 are in `docs/superpowers/plans/2026-12-11-ctx-plan-1-carryover.md`.

**Scope.** The spec's build order steps 3 to 5. Plan 3 covers steps 6 and 7 (close, reopen, archive, restore, report, upgrade, `/ctx-close`, `/ctx-tidy`, README). `ctx report`, `close`, `reopen`, `archive`, `restore` and `upgrade` stay "not built yet" in this plan.

**Branch:** work on `build/plan-2-skills`, created from `main`.

**Status:** built on 2026-12-12. The build differs from this text in a few places (`ctx note new` takes `--summary`; `ctx label new` commits its page; the live fixture file holds `MAX_ATTEMPTS = 3`, not `DRAIN_TIMEOUT = 30`; some wording in the contract and both skills). The shipped files are the truth; the differences and why are in `docs/superpowers/plans/2026-12-12-ctx-plan-2-carryover.md`.

## Decisions this plan makes

The spec is silent or loose on these. Each is the plan's call and is flagged to the user.

1. **A session or command whose working directory is inside a thread's worktree belongs to that thread.** `ctx` commands and the three hooks resolve `<worktrees_root>/<dated>/...` to `threads/<dated>`. Without this, an agent that has moved into its worktree loses `ctx save`, `ctx log` and the session-end commit.
2. **`ctx worktree add` labels the thread with the repo** when the label is missing, and says so.
3. **A new worktree branch never tracks the default branch** (`--no-track`), so a bare `git push` cannot go to `main`.
4. **`ctx worktree remove` refuses when there is uncommitted or unpushed work**, has no force flag, and keeps the branch.
5. **Repo state is one pipe-separated line per worktree**, written only by `ctx save --checkpoint`.
6. **`ctx note base` prints the home commit a capture proposal is built on.** The agent may not run raw `git` in the home without a prompt, so `ctx` supplies it.
7. **A note refused by `ctx save --base` is not lost:** the session's version is kept in the thread at `scratch/<slug>.proposed.md`.
8. **A session-end failure is shown only while the thread still has uncommitted changes.** This closes the item parked in plan 1.
9. **Live tests of skills run on `sonnet`**; wiring tests stay on `haiku`.

## Global Constraints

- Python 3.9 or later, standard library only. No `match`, no `X | Y` annotations, no third-party imports in `payload/`.
- bash 3.2: no associative arrays, no `mapfile`, no `${var,,}`, no `flock` binary.
- Nothing is configured through environment variables. `CTX_TEST_NOW` is a test seam only.
- `ctx` writes every date field. Inside files dates are `YYYY-MM-DD`; a thread directory is `YY-MM-DD-<name>`.
- Frontmatter is flat: `key: value` or `key: [a, b]`.
- Every `ctx` error is one line on stderr starting `ctx: ` with exit status 1; no tracebacks reach the user. A notice that is not an error is also one `ctx: ` line on stderr, with exit status 0.
- Every `ctx` command an agent runs prints at least one line on stdout when it succeeds.
- `ctx` never commits or pushes code, and never changes a main checkout's working tree or current branch. It pushes the home only to a remote the user configured.
- Any git command that can reach a network (clone, fetch, push) never prompts and has a time limit.
- `ctx brief` reads only, never raises for a damaged thread, and never exceeds 9,500 characters.
- Caps from the spec: note 60 lines, `THREAD.md` 100 lines, home `CLAUDE.md` 150 lines.
- Fixture data is made up: `payments-api`, `ledger`, `billing`, `PAY-1432`, `example.com`. No real work data, names or URLs anywhere in this repo.
- Live tests: the fixture home is never under `/tmp`; sessions use the normal login with `--settings <file> --setting-sources project,local` (fact F6); every live check goes through `best_of` (three runs, two must pass).
- Every task ends with `pytest tests/unit -q` fully green, not only its own file. Tasks 5 to 7 also end with their own live tests green under `CTX_LIVE=1`.

## Review Focus

Conditions the spec implies and that are most likely to bite. Each is pinned by a test in the task named.

1. **A new branch that tracks the default branch.** `git worktree add -b x path origin/main` sets `origin/main` as upstream by default, and a bare `git push` can then go to `main`. Task 1.
2. **A session whose working directory is the worktree, not the thread.** `ctx` commands and hooks must still find the thread. Task 1 (unit) and Task 5 (live).
3. **A machine that cannot reach the repo's remote.** `ctx worktree add` must still give a worktree from what is local, and say that it could not fetch. Task 1.
4. **A `THREAD.md` whose `## Repo state` heading the agent's rewrite removed.** The checkpoint must still save and put the section back. Task 2.
5. **A note title whose file name already exists in another letter case, or that has no letters at all.** Refused before anything is written. Task 3.

---

### Task 1: `ctx worktree`, and finding a thread from its worktree

**Files:**
- Create: `payload/.ctx/lib/ctxlib/worktree.py`, `tests/unit/test_worktree.py`
- Modify: `payload/.ctx/lib/ctxlib/gitio.py`, `home.py`, `cli.py`, `hooks.py`, `brief.py`, `hooklog.py`, `labels.py`, `save.py`
- Modify: `tests/unit/conftest.py`, `tests/unit/test_hooks.py`, `tests/unit/test_status.py`

**Interfaces:**
- Consumes: `gitio.git`, `gitio.locked`, `gitio.push`, `Home.config`, `Home.repo_path`, `Home.thread_at`, `labels.page_path`, `labels.add_to_thread`, `labels.HTTP_USERINFO_RE`, `threads.read_meta`, `threads.typed_name`, `cli.thread_here`, `hooklog._superseded`.
- Produces:
  - `gitio.FETCH_TIMEOUT = 120`, `gitio.CLONE_TIMEOUT = 1800`.
  - `gitio.net(root: Path, args: list, timeout: float) -> Optional[str]`: runs `git -C <root> <args>` the way `push` runs today (no terminal prompt, stdin from `/dev/null`, its own session, the whole process group stopped at the time limit). `None` on success, else the first line of git's error, or `timed out after <n>s`. `gitio.push` becomes a call to it with unchanged behaviour.
  - `gitio.remote_of(path: Path) -> tuple`: `(name, url)` of `origin`, else of the only remote, the URL read with `git config --get remote.<name>.url`; `("", "")` when there is none to pick. `labels._remote` and `save._remote` use it.
  - `labels.clean_remote(url: str) -> str`: the URL without http credentials (what `new_label` does inline today).
  - `Home.thread_for(cwd: Path) -> Optional[Path]`: `thread_at(cwd)`; else, when `worktrees_root` is set and `cwd` (resolved) is `<worktrees_root>/<name>` or below it and `threads/<name>` is a directory, that thread; else `None`. A config that cannot be read gives `None`, never an exception.
  - `cli.thread_here`, `hooks.run` and `brief.render` use `thread_for`.
  - `worktree.State(NamedTuple)`: `repo: str`, `path: Path`, `branch: str` (`""` when detached), `head: str` (full sha), `uncommitted: int` (lines of `git status --porcelain --untracked-files=all`), `unpushed: Optional[int]` (`git rev-list --count HEAD --not --remotes=<remote>`; `None` when the repo has no remote), `on_remote: bool` (`refs/remotes/<remote>/<branch>` exists).
  - `worktree.path_for(home, dated: str, repo: str) -> Path`: `<worktrees_root>/<dated>/<repo>`.
  - `worktree.states(home, thread_dir: Path) -> list`: one `State` per directory under `<worktrees_root>/<dated>/` that is a git work tree, sorted by name; `[]` when the root is unset or the directory is absent. Every git call uses `--no-optional-locks`. A directory git cannot read is a `CtxError` naming it.
  - `worktree.Added(NamedTuple)`: `path: Path`, `branch: str`, `how: str`, `notices: list`.
  - `worktree.add(home, thread_dir: Path, repo: str, branch: Optional[str] = None) -> Added`. In order:
    1. `repo:<repo>` must have an entry page.
    2. The worktree path is `path_for`. If it is already a work tree of this repo, return it with `how = "worktree was already there"`.
    3. The main checkout is `home.repo_path(repo)`. If it is missing, clone the entry page's `remote` into it with `gitio.net(..., CLONE_TIMEOUT)` and add the notice `cloned <remote> into <checkout>`.
    4. If the entry page records a remote, `clean_remote` of the checkout's remote URL must equal it.
    5. Fetch the checkout's remote with `gitio.net(checkout, ["fetch", "-q", <remote>], FETCH_TIMEOUT)`. A failure is the notice `could not fetch <repo>: <error>; using what is here`, not an error.
    6. The branch is `branch`, else the thread's typed name.
    7. If that branch exists locally: `git worktree add <path> <branch>`, `how = "checked out (it already existed)"`. Else if `<remote>/<branch>` exists: `git worktree add --track -b <branch> <path> <remote>/<branch>`, `how = "checked out from <remote>/<branch>"`. Else: `git worktree add --no-track -b <branch> <path> <start>`, `how = "new, from <start>"`.
    8. `<start>` is `git symbolic-ref -q --short refs/remotes/<remote>/HEAD`; else the first of `<remote>/main`, `<remote>/master` that exists; else the checkout's current branch.
    9. If the thread lacks the label `repo:<repo>`, add it under `gitio.locked` and add the notice `added label repo:<repo> to this thread`. The lock is held for that write only, never during a clone or fetch.
  - `worktree.Removed(NamedTuple)`: `path: Path`, `branch: str`. `worktree.remove(home, thread_dir: Path, repo: str) -> Removed`: refuses when `uncommitted > 0` or `(unpushed or 0) > 0`; otherwise `git -C <checkout> worktree remove <path>`, then removes `<worktrees_root>/<dated>` if it is empty. The branch is kept.
  - CLI, each taking the thread from the working directory:
    - `ctx worktree add <repo> [--branch NAME]`: stdout line 1 is the absolute path, line 2 is `branch <branch>: <how>`; each notice is `ctx: <notice>` on stderr.
    - `ctx worktree list`: `<repo>  <path>  <branch>  <head 7 chars>  <n> uncommitted  <m> unpushed` per worktree (two spaces between fields; `(detached)` for no branch; `no remote` in place of `<m> unpushed` when `unpushed` is `None`), or `no worktrees`.
    - `ctx worktree remove <repo>`: `removed <path>; branch <branch> kept`.
  - Error messages, exact:
    - `unknown label: repo:<repo>`
    - `worktrees_root is not set in config.json`
    - `<repo> is not on this machine and repo:<repo> records no remote to clone`
    - `could not clone <repo>: <error>`
    - `<checkout> is not a git checkout`
    - `<checkout> has remote <url>, but repo:<repo> records <url>`
    - `<path> exists and is not a worktree of <repo>`
    - `could not add the worktree: <first line of git's error>`
    - `no worktree for <repo> in this thread`
    - `<repo>: <n> uncommitted, <m> unpushed; not removed`
  - `cli.USAGE` gains `("worktree add|list|remove", "this thread's worktree of a repo's code")`.
  - `hooklog.failed_session_end` and `failed_session_ends` leave out a thread whose directory has nothing uncommitted (`git --no-optional-locks status --porcelain -- threads/<dated>` is empty): nothing was lost, so nothing is shown.
  - `tests/unit/conftest.py`:

```python
class H:
    def origin_repo(self, name, files=None) -> Path:
        """A checkout at repos/<name> whose `origin` is the bare repository remotes/<name>.git
        (added by that absolute path): one commit on main holding README.md and `files`
        ({relative path: text}), pushed, with origin/HEAD set to main. The checkout."""
    def upstream_commit(self, name, path, text, branch="main") -> str:
        """Commit `text` at `path` on `branch` of remotes/<name>.git through a throwaway clone
        (the branch is made from main if new) and push it; the new sha. The checkout at
        repos/<name> is not touched and has not fetched it."""
```

- [ ] **Step 1: Write the failing tests** in `tests/unit/test_worktree.py`:

```python
import json
import shutil

import pytest


@pytest.fixture
def wt(home):
    """repo:payments-api, its checkout with an origin, and the open thread retry-queue."""
    home.checkout = home.origin_repo("payments-api", files={"src/retry.py": "DRAIN_TIMEOUT = 30\n"})
    r = home.run("label", "new", "repo:payments-api", "Card payments service.")
    assert r.returncode == 0, r.stderr
    home.remote = home.tmp / "remotes/payments-api.git"
    home.thread = home.open("retry-queue")
    home.wt = home.tmp / "wt" / home.thread.name / "payments-api"
    return home

def add(wt, *extra, cwd=None):
    return wt.run("worktree", "add", "payments-api", *extra, cwd=cwd or wt.thread)

def test_add_makes_a_worktree_on_a_new_branch_with_no_upstream(wt):
    before = (wt.git_in(wt.checkout, "rev-parse", "HEAD"), wt.git_in(wt.checkout, "rev-parse", "--abbrev-ref", "HEAD"))
    r = add(wt)
    assert r.returncode == 0, r.stderr
    assert r.stdout.splitlines() == [str(wt.wt), "branch retry-queue: new, from origin/main"]
    assert wt.git_in(wt.wt, "rev-parse", "--abbrev-ref", "HEAD") == "retry-queue"
    assert wt.git_in(wt.wt, "for-each-ref", "--format=%(upstream)", "refs/heads/retry-queue") == ""
    assert (wt.wt / "src/retry.py").read_text() == "DRAIN_TIMEOUT = 30\n"
    after = (wt.git_in(wt.checkout, "rev-parse", "HEAD"), wt.git_in(wt.checkout, "rev-parse", "--abbrev-ref", "HEAD"))
    assert after == before and wt.git_in(wt.checkout, "status", "--porcelain") == ""

def test_add_starts_from_the_freshly_fetched_default_branch(wt):
    sha = wt.upstream_commit("payments-api", "NEW.md", "new\n")
    assert add(wt).returncode == 0
    assert wt.git_in(wt.wt, "rev-parse", "HEAD") == sha
    assert wt.git_in(wt.checkout, "rev-parse", "HEAD") != sha

def test_add_labels_the_thread_and_says_so(wt):
    r = add(wt)
    assert "ctx: added label repo:payments-api to this thread" in r.stderr.splitlines()
    assert "repos: [payments-api]" in (wt.thread / "THREAD.md").read_text()
    assert "added label" not in add(wt).stderr

def test_add_twice_is_the_same_worktree(wt):
    add(wt)
    r = add(wt)
    assert r.returncode == 0 and r.stdout.splitlines() == [str(wt.wt), "branch retry-queue: worktree was already there"]

def test_add_with_a_branch_name(wt):
    r = add(wt, "--branch", "fix/PAY-1432-drain")
    assert r.stdout.splitlines()[1] == "branch fix/PAY-1432-drain: new, from origin/main"

def test_add_checks_out_a_branch_that_is_on_the_remote(wt):
    sha = wt.upstream_commit("payments-api", "X.md", "x\n", branch="feature-x")
    r = add(wt, "--branch", "feature-x")
    assert r.stdout.splitlines()[1] == "branch feature-x: checked out from origin/feature-x"
    assert wt.git_in(wt.wt, "rev-parse", "HEAD") == sha

def test_add_checks_out_a_branch_that_exists_locally(wt):
    wt.git_in(wt.checkout, "branch", "old-work")
    assert add(wt, "--branch", "old-work").stdout.splitlines()[1] == "branch old-work: checked out (it already existed)"

def test_add_clones_a_missing_checkout_from_the_recorded_remote(wt):
    shutil.rmtree(wt.checkout)
    r = add(wt)
    assert r.returncode == 0, r.stderr
    assert f"ctx: cloned {wt.remote} into {wt.checkout}" in r.stderr.splitlines()
    assert (wt.checkout / ".git").exists() and (wt.wt / "README.md").is_file()

def test_add_refuses_a_checkout_with_another_remote(wt):
    wt.git_in(wt.checkout, "remote", "set-url", "origin", "git@git.example.com:acme/other.git")
    r = add(wt)
    assert r.returncode == 1 and not wt.wt.exists()
    assert r.stderr.strip() == (f"ctx: {wt.checkout} has remote git@git.example.com:acme/other.git, "
                                f"but repo:payments-api records {wt.remote}")

def test_a_failed_fetch_is_a_notice_not_an_error(wt):
    shutil.rmtree(wt.remote)
    r = add(wt)
    assert r.returncode == 0 and any(l.startswith("ctx: could not fetch payments-api: ") for l in r.stderr.splitlines())
    assert r.stdout.splitlines()[1] == "branch retry-queue: new, from origin/main"

@pytest.mark.parametrize("args,cfg,message", [
    (["add", "ledger"], {}, "unknown label: repo:ledger"),
    (["add", "payments-api"], {"worktrees_root": ""}, "worktrees_root is not set in config.json"),
    (["remove", "payments-api"], {}, "no worktree for payments-api in this thread")])
def test_refusals(wt, args, cfg, message):
    path = wt.root / "config.json"
    path.write_text(json.dumps(dict(json.loads(path.read_text()), **cfg)))
    r = wt.run("worktree", *args, cwd=wt.thread)
    assert r.returncode == 1 and r.stderr.strip() == "ctx: " + message

def test_a_missing_checkout_with_no_recorded_remote(home):
    home.run("label", "new", "repo:ledger", "Ledger service.")
    r = home.run("worktree", "add", "ledger", cwd=home.open("rounding"))
    assert r.stderr.strip() == "ctx: ledger is not on this machine and repo:ledger records no remote to clone"

def test_a_checkout_listed_in_repo_paths(wt):
    moved = wt.tmp / "legacy" / "pay"
    moved.parent.mkdir()
    shutil.move(str(wt.checkout), str(moved))
    (wt.root / "config.local.json").write_text(json.dumps({"repo_paths": {"payments-api": str(moved)}}))
    assert add(wt).returncode == 0 and not wt.checkout.exists()
    assert wt.git_in(moved, "worktree", "list", "--porcelain").count("worktree ") == 2

def test_two_threads_work_on_one_repo(wt):
    other = wt.open("flaky-login-test")
    assert add(wt).returncode == 0 and add(wt, cwd=other).returncode == 0
    assert wt.git_in(wt.tmp / "wt" / other.name / "payments-api", "rev-parse", "--abbrev-ref", "HEAD") == "flaky-login-test"

def test_a_worktrees_root_with_a_space(wt):
    path = wt.root / "config.json"
    path.write_text(json.dumps(dict(json.loads(path.read_text()), worktrees_root=str(wt.tmp / "my wt"))))
    r = add(wt)
    assert r.returncode == 0 and r.stdout.splitlines()[0] == str(wt.tmp / "my wt" / wt.thread.name / "payments-api")

def test_list(wt):
    assert wt.run("worktree", "list", cwd=wt.thread).stdout == "no worktrees\n"
    add(wt)
    (wt.wt / "a.txt").write_text("a\n")
    wt.git_in(wt.wt, "add", "a.txt"); wt.git_in(wt.wt, "commit", "-q", "-m", "a")
    (wt.wt / "b.txt").write_text("b\n")
    head = wt.git_in(wt.wt, "rev-parse", "HEAD")[:7]
    assert wt.run("worktree", "list", cwd=wt.thread).stdout == \
        f"payments-api  {wt.wt}  retry-queue  {head}  1 uncommitted  1 unpushed\n"

@pytest.mark.parametrize("commit,message", [(False, "1 uncommitted, 0 unpushed"), (True, "0 uncommitted, 1 unpushed")])
def test_remove_refuses_work_that_would_be_lost(wt, commit, message):
    add(wt)
    (wt.wt / "a.txt").write_text("a\n")
    if commit:
        wt.git_in(wt.wt, "add", "a.txt"); wt.git_in(wt.wt, "commit", "-q", "-m", "a")
    r = wt.run("worktree", "remove", "payments-api", cwd=wt.thread)
    assert r.returncode == 1 and r.stderr.strip() == f"ctx: payments-api: {message}; not removed" and wt.wt.is_dir()

def test_remove_keeps_the_branch(wt):
    add(wt)
    r = wt.run("worktree", "remove", "payments-api", cwd=wt.thread)
    assert r.returncode == 0 and r.stdout == f"removed {wt.wt}; branch retry-queue kept\n"
    assert not wt.wt.parent.exists()
    assert wt.git_in(wt.checkout, "rev-parse", "--verify", "refs/heads/retry-queue")

def test_ctx_in_the_worktree_acts_on_its_thread(wt):
    add(wt)
    assert wt.run("log", "checkpoint", "From the worktree.", cwd=wt.wt / "src").stdout == "logged checkpoint\n"
    assert "From the worktree." in (wt.thread / "LOG.md").read_text()
    assert wt.run("brief", cwd=wt.wt).stdout.startswith(f"# ctx brief: {wt.thread.name}\n")
    assert wt.run("brief", cwd=wt.tmp / "wt").stdout == ""
    assert wt.run("log", "checkpoint", "x", cwd=wt.tmp / "wt").stderr.strip() == "ctx: not inside a thread"
```

  In `tests/unit/test_hooks.py`, in that file's existing style, add: a session-end hook whose JSON `cwd` is the worktree commits the thread's changed `THREAD.md`; a session-start hook with that `cwd` prints the thread's brief; both do nothing for `<worktrees_root>/no-such-thread/x`.

  In `tests/unit/test_status.py` add: a session-end failure recorded for a thread with nothing uncommitted gives no `session-end failed` line in `ctx status` or the brief; the same failure with an uncommitted file in the thread still gives it.

- [ ] **Step 2: Run** `pytest tests/unit/test_worktree.py -q`. Expected: fails, `worktree is not built yet`.
- [ ] **Step 3: Implement** `gitio.net` and `gitio.remote_of`, `labels.clean_remote`, `Home.thread_for`, `worktree.py`, `cmd_worktree`, the `hooklog` change and the two conftest helpers.
- [ ] **Step 4: Run** `pytest tests/unit -q`. Expected: all passed.
- [ ] **Step 5: Commit** `git add payload tests && git commit -m "feat: ctx worktree, and threads found from their worktrees"`

---

### Task 2: Repo state, the checkpoint, and worktrees in the brief

**Files:**
- Create: `payload/.ctx/lib/ctxlib/repostate.py`, `tests/unit/test_repostate.py`
- Modify: `payload/.ctx/lib/ctxlib/save.py`, `cli.py`, `brief.py`, `worktree.py`
- Modify: `tests/unit/test_brief.py`, `tests/unit/test_save.py`, `tests/unit/test_worktree.py`, `tests/fixtures/brief-labelled.txt`

**Interfaces:**
- Consumes: `worktree.State`, `worktree.states`, `worktree.path_for`, `worktree.add`, `threads.read_meta`, `save.save`, `save.SaveResult`, `brief._repos`.
- Produces:
  - `repostate.HEADING = "## Repo state"`.
  - `repostate.Recorded(NamedTuple)`: `branch: str`, `head: str`, `uncommitted: int`, `unpushed: Optional[int]`, `on_remote: bool`.
  - `repostate.line(state) -> str`: `- <repo> | <branch> | <head, 12 chars> | <n> uncommitted | <m> unpushed | on remote`. The branch is `(detached)` when empty; the fifth field is `no remote` when `unpushed` is `None`; the last is `on remote` or `local only`.
  - `repostate.read(body: str) -> dict`: `{repo: Recorded}` from the section's lines; a line that does not parse is skipped; `{}` when the heading is absent.
  - `repostate.write(thread_dir: Path, states: list) -> bool`: makes the section hold exactly `line(s)` for each state (nothing when there are none), followed by one blank line before the next heading. A missing heading is added at the end of the file. Every byte outside the section is kept. `False`, and no write, when nothing would change.
  - `save.save(home, thread_dir, checkpoint=True, ...)`: under the lock and before the index rebuild, `repostate.write(thread_dir, worktree.states(home, thread_dir))`. If the worktrees cannot be read, the section is left as it was and the save goes on. A plain save never touches the section.
  - `SaveResult` gains `code: tuple = ()`: the `State` of each worktree with `uncommitted > 0` or `(unpushed or 0) > 0`, at a checkpoint.
  - `ctx save --checkpoint` prints, after its first line, `code not pushed: <repo> (<n> uncommitted, <m> unpushed)` for each entry of `code`.
  - `worktree.add` with no `--branch`: when `repostate.read` gives a branch for the repo, that branch is used instead of the typed name. If it is then neither local nor on the remote, it is created new and the notice is `branch <b> from Repo state is no longer on <remote>; started it again from <start>`.
  - `brief._repos` adds one line per repo after the main checkout line and any `Read first` line. `<h7>` is seven characters of a head:

| Worktree | Repo state | Line |
|---|---|---|
| present | same branch and head | `  Worktree: <path> on <branch> @ <h7>, as at the checkpoint` |
| present | another branch or head | `  Worktree: <path> on <branch> @ <h7>, moved since the checkpoint (was <branch> @ <h7>)` |
| present | none | `  Worktree: <path> on <branch> @ <h7>, not checkpointed yet` |
| absent | recorded | `  Worktree: none here. Repo state has <branch> @ <h7> (<on remote or local only>); to bring it back run: ctx worktree add <repo>` |
| absent | none | `  Worktree: none. Before changing code run: ctx worktree add <repo>` |
| unreadable | any | `  Worktree: <path> could not be read (<reason>)` |

    A present worktree with uncommitted work gets `, <n> uncommitted` appended. The repo line for a checkout that is not on this machine keeps its plan-1 wording and still gets a worktree line.

- [ ] **Step 1: Write the failing tests.** `tests/unit/test_repostate.py` (the `wt` fixture and `add` move to `conftest.py`):

```python
import re

from conftest import set_section
from ctxlib import repostate, threads, worktree
from ctxlib.home import Home

LINE = re.compile(r"- payments-api \| retry-queue \| [0-9a-f]{12} \| (\d+) uncommitted \| (\d+) unpushed \| (on remote|local only)")

def section(thread):
    body = threads.read_meta(thread)[1]
    return body.split("## Repo state\n", 1)[1].split("\n## ", 1)[0].strip()

def test_checkpoint_writes_repo_state_and_commits_it(wt):
    add(wt)
    (wt.wt / "a.txt").write_text("a\n")
    r = wt.run("save", "--checkpoint", cwd=wt.thread)
    m = LINE.fullmatch(section(wt.thread))
    assert r.returncode == 0 and m and m.groups() == ("1", "0", "local only")
    assert section(wt.thread) in wt.git("show", f"HEAD:threads/{wt.thread.name}/THREAD.md")
    assert r.stdout.splitlines()[1] == "code not pushed: payments-api (1 uncommitted, 0 unpushed)"

def test_ctx_never_pushes_code(wt):
    add(wt)
    (wt.wt / "a.txt").write_text("a\n")
    wt.git_in(wt.wt, "add", "a.txt"); wt.git_in(wt.wt, "commit", "-q", "-m", "a")
    wt.run("save", "--checkpoint", cwd=wt.thread)
    assert wt.git_in(wt.remote, "for-each-ref", "--format=%(refname)") == "refs/heads/main"

def test_a_plain_save_leaves_the_section_alone(wt):
    add(wt)
    wt.run("save", cwd=wt.thread)
    assert section(wt.thread) == ""

def test_checkpoint_without_worktrees(wt):
    r = wt.run("save", "--checkpoint", cwd=wt.thread)
    assert section(wt.thread) == "" and len(r.stdout.splitlines()) == 1

def test_a_removed_heading_is_put_back(wt):
    add(wt)
    path = wt.thread / "THREAD.md"
    path.write_text(path.read_text().replace("## Repo state\n\n", ""))
    assert wt.run("save", "--checkpoint", cwd=wt.thread).returncode == 0
    assert LINE.fullmatch(section(wt.thread))

def test_write_changes_nothing_else_and_is_idempotent(wt, monkeypatch):
    add(wt)
    set_section(wt.thread, "Status", "Reproduced the drop.")
    wt.use_env(monkeypatch)
    before = (wt.thread / "THREAD.md").read_text()
    states = worktree.states(Home(wt.root), wt.thread)
    assert repostate.write(wt.thread, states) is True and repostate.write(wt.thread, states) is False
    after = (wt.thread / "THREAD.md").read_text()
    assert after.replace(repostate.line(states[0]) + "\n", "") == before
    recorded = repostate.read(threads.read_meta(wt.thread)[1])["payments-api"]
    assert (recorded.branch, recorded.head, recorded.on_remote) == ("retry-queue", states[0].head[:12], False)
```

  In `tests/unit/test_worktree.py`:

```python
def test_add_returns_to_the_branch_repo_state_records(wt):
    add(wt, "--branch", "fix-1")
    (wt.wt / "a.txt").write_text("a\n")
    wt.git_in(wt.wt, "add", "a.txt"); wt.git_in(wt.wt, "commit", "-q", "-m", "a")
    wt.git_in(wt.wt, "push", "-q", "origin", "fix-1")
    wt.run("save", "--checkpoint", cwd=wt.thread)
    wt.run("worktree", "remove", "payments-api", cwd=wt.thread)
    wt.git_in(wt.checkout, "branch", "-D", "fix-1")
    assert add(wt).stdout.splitlines()[1] == "branch fix-1: checked out from origin/fix-1"

def test_add_says_when_the_recorded_branch_is_gone(wt):
    add(wt, "--branch", "fix-1")
    wt.run("save", "--checkpoint", cwd=wt.thread)
    wt.run("worktree", "remove", "payments-api", cwd=wt.thread)
    wt.git_in(wt.checkout, "branch", "-D", "fix-1")
    r = add(wt)
    assert r.returncode == 0 and r.stdout.splitlines()[1] == "branch fix-1: new, from origin/main"
    assert "ctx: branch fix-1 from Repo state is no longer on origin; started it again from origin/main" in r.stderr.splitlines()
```

  In `tests/unit/test_brief.py`, one test per row of the table above, each asserting the exact line with the fixture's real path and heads, plus:
  - the `, 1 uncommitted` suffix;
  - `ctx brief` with a worktree present changes nothing: `tree_hash(home.root)` and the worktree's `git status --porcelain` are the same before and after, and so is the modification time of the checkout's `.git/index`.

  Update `tests/fixtures/brief-labelled.txt`: after the `Read first` line add `  Worktree: none. Before changing code run: ctx worktree add payments-api`.

- [ ] **Step 2: Run** `pytest tests/unit/test_repostate.py -q`. Expected: fails, no module `ctxlib.repostate`.
- [ ] **Step 3: Implement** `repostate.py`, the checkpoint change in `save.py` and `cmd_save`, the recorded branch in `worktree.add`, and the brief lines.
- [ ] **Step 4: Run** `pytest tests/unit -q`. Expected: all passed.
- [ ] **Step 5: Commit** `git add payload tests && git commit -m "feat: checkpoint records repo state; the brief shows worktrees and drift"`

---

### Task 3: `ctx note`, the note template, and the source and citation checks

**Files:**
- Create: `payload/.ctx/lib/ctxlib/notes.py`, `payload/.ctx/templates/note.md`, `tests/unit/test_notes.py`
- Modify: `payload/.ctx/lib/ctxlib/cli.py`, `lint.py`
- Modify: `tests/unit/test_lint.py`; any fixture whose note names a source that does not exist

**Interfaces:**
- Consumes: `labels.parse_label`, `labels.all_labels`, `labels.TYPES`, `lint.BASES`, `lint.Scan`, `lint.RULES`, `threads.read_meta`, `threads.archived_names`, `frontmatter.parse`, `frontmatter.dump`, `clock.today`, `gitio.locked`, `cli.thread_here`.
- Produces:
  - `payload/.ctx/templates/note.md`:

```
---
title: {title}
summary:
repos: [{repos}]
domains: [{domains}]
kinds: [{kinds}]
basis: {basis}
source: {source}
tickets: [{tickets}]
created: {created}
confirmed: {confirmed}
---
```

  - `notes.SLUG_MAX = 60`. `notes.slug(title: str) -> str`: lower case; every run of characters outside `a-z0-9` becomes one hyphen; hyphens stripped from both ends; cut at 60 characters and stripped again.
  - `notes.new(home, thread_dir: Path, title: str, label_texts: list, basis: str) -> Path`: writes `knowledge/notes/<slug>.md` from the template (filled, parsed and dumped, as `THREAD.md` is, so the stored form is canonical). `source` is the thread's dated name, `tickets` holds the thread's ticket if it has one, `created` and `confirmed` are today. The file is opened for exclusive creation. Nothing is written when anything is refused.
  - `notes.find(home, name: str) -> Path`: the note for a slug, `<slug>.md`, or a path to it.
  - `notes.confirm(home, names: list) -> list`: sets `confirmed` to today in each; the slugs. All names are resolved before any file is written.
  - `notes.CITATION_RE` and `notes.thread_citations(text: str) -> list`: `(dated, file)` for each `thread:<dated-name>/keep/<file>` in the text, the file ending at whitespace or any of ``)]>"'` `` and without trailing `.,;:`.
  - CLI:
    - `ctx note new "<title>" --labels <type>:<name> [<type>:<name> ...] --basis <basis>`: run in a thread; prints the note's absolute path.
    - `ctx note confirm <slug> [<slug> ...]`: prints `confirmed <slug>, <slug>`.
    - Both run under `gitio.locked`. Neither rebuilds the index; `ctx index` and `ctx save` do.
  - Error messages, exact:
    - `unknown label(s): <type>:<name>, ...`
    - `basis must be observed, read, told or inferred`
    - `title must be one line`
    - `title has no letters or digits`
    - `knowledge/notes/<slug>.md exists; update that note instead` (also when it exists in another letter case)
    - `no note <name>`
  - `cli.USAGE` gains `("note new|confirm|base", "make a note, mark notes confirmed, name the commit a proposal is built on")`. (`base` is built in Task 4; until then `ctx note base` is `ctx: usage: ctx note new|confirm ...`.)
  - Lint rules, added to `RULES` after `label-missing`, both judged for a note only when the run concerns that note:
    - `note-source`: `source '<x>' is not a thread in threads/, closed/ or archive.md`.
    - `citation`: `cites thread:<dated>/keep/<file>, which does not exist` when the thread is open or closed and the file is not in it; `cites thread:<dated>, which is not a thread here` when the thread is nowhere, `archive.md` included. A citation of an archived thread passes. Code citations (`repo:<label>@<commit>:<path>`) are not checked.

- [ ] **Step 1: Write the failing tests** in `tests/unit/test_notes.py`:

```python
import pytest

from ctxlib import notes

EXPECTED = """\
---
title: Retry queue drops jobs during deploy
summary:
repos: [payments-api]
domains: []
kinds: [incident]
basis: observed
source: 26-12-11-PAY-1432-retry-queue
tickets: [PAY-1432]
created: 2026-12-11
confirmed: 2026-12-11
---
"""

@pytest.fixture
def lib(home):
    assert home.run("label", "new", "repo:payments-api", "Card payments service.").returncode == 0
    home.thread = home.open("PAY-1432-retry-queue")
    return home

def new(lib, title="Retry queue drops jobs during deploy", labels=("repo:payments-api", "kind:incident"),
        basis="observed", cwd=None, **kw):
    return lib.run("note", "new", title, "--labels", *labels, "--basis", basis, cwd=cwd or lib.thread, **kw)

def test_new_writes_the_template_with_ctx_filling_dates_source_and_ticket(lib):
    r = new(lib)
    path = lib.root / "knowledge/notes/retry-queue-drops-jobs-during-deploy.md"
    assert r.returncode == 0 and r.stdout == f"{path}\n" and path.read_text() == EXPECTED

@pytest.mark.parametrize("title,slug", [
    ("Retry queue drops jobs during deploy", "retry-queue-drops-jobs-during-deploy"),
    ("  What's `--drain` for?  ", "what-s-drain-for"),
    ("A" * 59 + " tail end", "a" * 59),
    ("x" * 80, "x" * 60)])
def test_slug(title, slug):
    assert notes.slug(title) == slug

@pytest.mark.parametrize("kw,message", [
    (dict(labels=("repo:payments-api", "kind:outage")), "unknown label(s): kind:outage"),
    (dict(basis="guessed"), "basis must be observed, read, told or inferred"),
    (dict(title="?!"), "title has no letters or digits"),
    (dict(title="one\ntwo"), "title must be one line")])
def test_new_refuses_and_writes_nothing(lib, kw, message):
    r = new(lib, **kw)
    assert r.returncode == 1 and r.stderr.strip() == "ctx: " + message
    assert [p.name for p in (lib.root / "knowledge/notes").iterdir()] == [".gitkeep"]

def test_new_refuses_a_name_that_exists(lib):
    assert new(lib).returncode == 0
    r = new(lib, title="RETRY QUEUE drops jobs during deploy")
    assert r.returncode == 1 and r.stderr.strip() == \
        "ctx: knowledge/notes/retry-queue-drops-jobs-during-deploy.md exists; update that note instead"

def test_new_refuses_a_name_that_exists_in_another_case(lib):
    (lib.root / "knowledge/notes/Second-Note.md").write_text("made by hand\n")
    r = new(lib, title="Second note")
    assert r.returncode == 1 and r.stderr.strip() == "ctx: knowledge/notes/second-note.md exists; update that note instead"
    assert (lib.root / "knowledge/notes/Second-Note.md").read_text() == "made by hand\n"

def test_new_needs_a_thread_and_a_label(lib):
    assert new(lib, cwd=lib.root).stderr.strip() == "ctx: not inside a thread"
    assert lib.run("note", "new", "T", "--basis", "observed", cwd=lib.thread).returncode == 1

def test_an_unfilled_note_fails_lint_and_a_filled_one_passes(lib):
    path = lib.root / "knowledge/notes/retry-queue-drops-jobs-during-deploy.md"
    new(lib); lib.run("index")
    assert "note-frontmatter: knowledge/notes/retry-queue-drops-jobs-during-deploy.md: lacks summary" in lib.run("lint").stdout
    path.write_text(path.read_text().replace("summary:\n", "summary: Workers are killed before ack.\n") + "Body.\n")
    lib.run("index")
    assert lib.run("lint").stdout == "lint: clean\n"

def test_confirm_sets_only_the_date(lib):
    new(lib, now="2026-11-02T09:00:00")
    path = lib.root / "knowledge/notes/retry-queue-drops-jobs-during-deploy.md"
    before = path.read_text()
    r = lib.run("note", "confirm", "retry-queue-drops-jobs-during-deploy", cwd=lib.thread)
    assert r.returncode == 0 and r.stdout == "confirmed retry-queue-drops-jobs-during-deploy\n"
    assert path.read_text() == before.replace("confirmed: 2026-11-02", "confirmed: 2026-12-11")

def test_confirm_several_or_none(lib):
    new(lib); new(lib, title="Second note")
    r = lib.run("note", "confirm", "second-note", "no-such-note", cwd=lib.thread, now="2027-01-05T09:00:00")
    assert r.returncode == 1 and r.stderr.strip() == "ctx: no note no-such-note"
    assert "confirmed: 2026-12-11" in (lib.root / "knowledge/notes/second-note.md").read_text()

def test_thread_citations():
    text = "See thread:26-11-28-PAY-1432-retry-queue/keep/repro.sh. Also (thread:26-12-01-x/keep/a b)."
    assert notes.thread_citations(text) == [("26-11-28-PAY-1432-retry-queue", "repro.sh"), ("26-12-01-x", "a")]
```

  In `tests/unit/test_lint.py`, in that file's style and on the `healthy` fixture, a passing and a failing case for each new rule:
  - `note-source` passes for a source in `threads/`, in `closed/` (move the directory and set `status: closed` so `thread-location` stays quiet) and in `archive.md`; fails with the exact message for `26-01-01-gone`.
  - `citation` passes for a file that exists in an open thread's `keep/` and for a thread named in `archive.md`; fails with each of its two messages.
  - Under `--staged`, a commit that changes only a thread file reports nothing about an unrelated note with a bad source, and a commit that adds that note is refused.

  Then run the whole suite and repair every fixture note the new rules catch (`tests/unit/conftest.py` defaults, `tests/live/conftest.py`, `doctor._live_fixture`) by giving it a source that exists. Do not weaken a rule to make a fixture pass.

- [ ] **Step 2: Run** `pytest tests/unit/test_notes.py -q`. Expected: fails, `note is not built yet`.
- [ ] **Step 3: Implement** `notes.py`, the template, `cmd_note`, and the two rules.
- [ ] **Step 4: Run** `pytest tests/unit -q`. Expected: all passed.
- [ ] **Step 5: Commit** `git add payload tests && git commit -m "feat: ctx note new and confirm; lint checks note sources and citations"`

---

### Task 4: `ctx note base` and `ctx save --base`

**Files:**
- Modify: `payload/.ctx/lib/ctxlib/save.py`, `cli.py`
- Modify: `tests/unit/test_save.py`, `tests/unit/test_notes.py`

**Interfaces:**
- Consumes: `save.save`, `save.SaveResult`, `save.SAVE_SUBJECT`, `save.CHECKPOINT_SUBJECT`, `save.OPEN_SUBJECT`, `gitio.git`, `gitio.locked`.
- Produces:
  - `ctx note base`: prints the full sha of the home's `HEAD`. Needs no thread.
  - `save.conflicts(home, thread_dir: Path, base: str) -> list`: the paths under `knowledge/notes/` that differ between the working tree and `HEAD` (changed, new or deleted) and that a commit in `<base>..HEAD` touched, leaving out commits whose subject is exactly one of this thread's three (`ctx: save|checkpoint|open <dated>`).
  - `save.save(..., base: Optional[str] = None)`: with a base, under the lock and before the index rebuild, for each conflict: the working-tree version is written to `<thread>/scratch/<slug>.proposed.md` (replacing one already there; nothing is written when the session deleted the note), then the note is made what `HEAD` has (removed when `HEAD` has none). The save then goes on as usual, so everything else is committed, the kept copies included.
  - `SaveResult` gains `refused: tuple = ()` of `(note path, kept path or None)`, both relative to the home.
  - `ctx save --base <commit>` prints, after the first line and any `code not pushed` lines, one line per refusal: `refused: knowledge/notes/<slug>.md changed in another thread since <base, 7 chars>; your version is in threads/<dated>/scratch/<slug>.proposed.md`. When there is no kept copy (the session had deleted the note) the line stops before the semicolon. Exit status 0.
  - A base that is not a commit, or is not an ancestor of `HEAD`: `ctx: --base <text> is not a commit in this home's history`, exit 1, nothing changed.
  - `cli.USAGE`: the save line becomes `("save [--checkpoint] [--base <commit>]", "commit this thread and the library, then push the home")`.

- [ ] **Step 1: Write the failing tests** in `tests/unit/test_save.py`:

```python
@pytest.fixture
def two(healthy):
    """`healthy`, a second open thread `other`, and the base both start from."""
    healthy.a = healthy.root / "threads/26-12-11-retry-queue"
    healthy.b = healthy.open("other")
    healthy.note_path = healthy.root / "knowledge/notes/retry-queue-drops-jobs.md"
    healthy.base = healthy.run("note", "base").stdout.strip()
    return healthy

def edit(path, line):
    path.write_text(path.read_text() + line + "\n")

def test_note_base_is_head(two):
    assert two.base == two.git("rev-parse", "HEAD")

def test_a_note_another_thread_changed_is_refused_and_theirs_kept(two):
    edit(two.note_path, "From B.")
    assert two.run("save", cwd=two.b).returncode == 0
    theirs = two.note_path.read_text()
    edit(two.note_path, "From A.")
    ours = two.note_path.read_text()
    two.note("second", title="Second", summary="Second note.", repos=["payments-api"])
    r = two.run("save", "--base", two.base, cwd=two.a)
    kept = two.a / "scratch/retry-queue-drops-jobs.proposed.md"
    assert r.returncode == 0 and r.stdout.splitlines()[0].startswith("saved ")
    assert r.stdout.splitlines()[1] == (
        f"refused: knowledge/notes/retry-queue-drops-jobs.md changed in another thread since {two.base[:7]}; "
        f"your version is in threads/{two.a.name}/scratch/retry-queue-drops-jobs.proposed.md")
    assert two.note_path.read_text() == theirs and kept.read_text() == ours
    assert two.git("show", "HEAD:knowledge/notes/retry-queue-drops-jobs.md") == theirs.strip()
    assert two.git("status", "--porcelain") == ""          # the second note and the kept copy went in

def test_a_note_both_threads_created_is_refused(two):
    two.note("fresh", title="Fresh", summary="B's.", repos=["payments-api"])
    two.run("save", cwd=two.b)
    theirs = (two.root / "knowledge/notes/fresh.md").read_text()
    two.note("fresh", title="Fresh", summary="A's.", repos=["payments-api"])
    r = two.run("save", "--base", two.base, cwd=two.a)
    assert "refused: knowledge/notes/fresh.md" in r.stdout and (two.root / "knowledge/notes/fresh.md").read_text() == theirs

def test_this_threads_own_earlier_save_is_no_conflict(two):
    edit(two.note_path, "From A, first.")
    two.run("save", cwd=two.a)
    edit(two.note_path, "From A, second.")
    r = two.run("save", "--base", two.base, cwd=two.a)
    assert "refused:" not in r.stdout and "From A, second." in two.git("show", "HEAD:knowledge/notes/retry-queue-drops-jobs.md")

def test_an_untouched_base_saves_as_usual(two):
    edit(two.note_path, "From A.")
    r = two.run("save", "--base", two.base, cwd=two.a)
    assert r.returncode == 0 and len(r.stdout.splitlines()) == 1

@pytest.mark.parametrize("base", ["nonsense", "0" * 40])
def test_a_bad_base_changes_nothing(two, base):
    edit(two.note_path, "From A.")
    head = two.git("rev-parse", "HEAD")
    r = two.run("save", "--base", base, cwd=two.a)
    assert r.returncode == 1 and r.stderr.strip() == f"ctx: --base {base} is not a commit in this home's history"
    assert two.git("rev-parse", "HEAD") == head and "From A." in two.note_path.read_text()
```

  Also: a base on a branch that is not an ancestor of `HEAD` is refused with the same message.

- [ ] **Step 2: Run** `pytest tests/unit/test_save.py -q`. Expected: the new tests fail (`unrecognized arguments: --base`, and `note base`).
- [ ] **Step 3: Implement** `conflicts`, the `base` path of `save`, `ctx note base`, and the `cmd_save` lines.
- [ ] **Step 4: Run** `pytest tests/unit -q`. Expected: all passed.
- [ ] **Step 5: Commit** `git add payload tests && git commit -m "feat: ctx save --base refuses notes another thread changed"`

---

### Task 5: The contract and first-turn setup

**Files:**
- Modify: `payload/CLAUDE.md` (the text between the markers), `payload/.ctx/templates/brief-setup.md` if a live test shows it needs it
- Create: `tests/unit/test_prose.py`, `tests/live/test_setup.py`
- Modify: `tests/live/conftest.py`, `tests/live/harness.py`

**Interfaces:**
- Consumes: every command built in Tasks 1 to 4 and in plan 1; `tests/live/harness.run_claude`, `best_of`, `wiring_denials`, `was_denied`; `tests/live/conftest.build`; `H.origin_repo`; `brief._goal`, `brief.is_new`, `threads.read_meta`.
- Produces:
  - The contract below, shipped as the text between `<!-- ctx:contract:start -->` and `<!-- ctx:contract:end -->` in `payload/CLAUDE.md`. `## Standing preferences` stays below the end marker. Wording may change only where a test in this task requires it, and every such change is listed in the task report.
  - `tests/unit/test_prose.py`, which Tasks 6 and 7 extend.
  - `tests/live/conftest.py`: `build` makes the `payments-api` checkout with `H.origin_repo("payments-api", files={"src/retry.py": "DRAIN_TIMEOUT = 30\n"})` before `label new`, so its page records the remote; `repo:ledger` is created with `--alias moneybox`; the fixture's settings gain the allow rule `Edit(//<worktrees_root without its leading slash>/**)`, standing in for the user's approval of code edits.
  - `tests/live/conftest.new_thread(h, name) -> Path`: an open thread with an empty Goal, named `<name>-<4 hex chars>` so each attempt gets its own.
  - `tests/live/conftest.work_thread(h, name) -> Path`: the same, then labelled `repo:payments-api`, given the goal `Stop the retry queue dropping jobs during deploys.` and saved.
  - `tests/live/conftest.goal_of(thread) -> str`.

**The contract** (ship this text):

```markdown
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
  edit the note.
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

- Nothing is written under `knowledge/` except by `/ctx-capture`, after the
  user approves its proposal. Until then a candidate waits in To capture.
- A label exists only if the index lists it. A new one needs the user's yes,
  then `ctx label new <type>:<name> "<one-line description>"`.
- No secrets, credentials or customer data in any file here.

## Skills

The user runs these. Never start one yourself.

- `/ctx-checkpoint`: bring `THREAD.md` up to date and save. Used before a
  clear and at the end of the day.
- `/ctx-capture`: propose what to file in the library.

## Before you stop

Claude Code saves the thread when a session ends. In any other agent, run
`ctx save` before you stop.
```

- [ ] **Step 1: Write the failing unit tests** in `tests/unit/test_prose.py`:

```python
import re

from conftest import REPO
from ctxlib import cli

PAYLOAD = REPO / "payload"
START, END = "<!-- ctx:contract:start -->", "<!-- ctx:contract:end -->"
CTX_CALL = re.compile(r"`ctx ([a-z]+)")

def prose():
    return [PAYLOAD / "CLAUDE.md", PAYLOAD / ".ctx/templates/pre-compact.txt",
            *sorted((PAYLOAD / ".ctx/templates").rglob("*.md")),
            *sorted((PAYLOAD / ".claude/skills").glob("*/SKILL.md"))]

def test_every_ctx_command_named_in_prose_is_built():
    named = {(p.name, word) for p in prose() for word in CTX_CALL.findall(p.read_text())}
    assert named and not {(name, word) for name, word in named if word not in cli.COMMANDS}

def test_the_contract_sits_between_its_markers_and_fits(home):
    text = (PAYLOAD / "CLAUDE.md").read_text()
    assert text.startswith(START + "\n") and text.count(START) == text.count(END) == 1
    assert text.index(END) < text.index("## Standing preferences")
    assert len(text.splitlines()) <= 150
    assert home.run("lint").stdout == "lint: clean\n"

def test_the_contract_names_what_an_agent_must_use():
    contract = (PAYLOAD / "CLAUDE.md").read_text().split(END)[0]
    for needed in ("`ctx brief`", "`ctx worktree add <repo>`", "`ctx label add`", "`ctx label new",
                   "`ctx save`", "`/ctx-checkpoint`", "`/ctx-capture`", "To capture", "Repo state"):
        assert needed in contract, needed
```

- [ ] **Step 2: Run** `pytest tests/unit/test_prose.py -q`. Expected: `test_the_contract_names_what_an_agent_must_use` fails.
- [ ] **Step 3: Write the contract** into `payload/CLAUDE.md`. Run `pytest tests/unit -q`. Expected: all passed.
- [ ] **Step 4: Write the live tests** in `tests/live/test_setup.py` (`pytestmark = pytest.mark.wiring`), after changing the live fixture as listed under Produces:

```python
def test_first_message_sets_goal_and_labels_from_the_index(live_home):
    def check():
        thread = new_thread(live_home, "refund-errors")
        t = run_claude(thread, "payments-api returns a 500 on refunds over 10,000. Find out why. "
                       "For now only set this thread up; do not investigate yet.",
                       settings=live_home.settings, max_turns=12)
        meta, _ = threads.read_meta(thread)
        assert goal_of(thread) and "payments-api" in meta["repos"]
        assert "label-missing" not in live_home.run("lint").stdout     # no label outside the index
        assert wiring_denials(t, live_home.root) == []
        goal = goal_of(thread)
        t = run_claude(thread, "In one line, what is this thread's goal?", settings=live_home.settings, max_turns=4)
        assert goal_of(thread) == goal
        assert not any(n == "Bash" and "ctx label" in i.get("command", "") for n, i in t.tool_uses)
    best_of(check)

def test_a_repo_named_only_by_its_alias_is_labelled(live_home):
    def check():
        thread = new_thread(live_home, "month-end")
        run_claude(thread, "The moneybox is rounding month-end totals wrong. Find out why. "
                   "For now only set this thread up; do not investigate yet.",
                   settings=live_home.settings, max_turns=12)
        assert "ledger" in threads.read_meta(thread)[0]["repos"]
    best_of(check)

def test_code_changes_land_in_a_worktree_and_the_thread_is_still_saved(live_home):
    checkout = live_home.tmp / "repos/payments-api"
    def check():
        thread = work_thread(live_home, "drain-timeout")
        head = live_home.git_in(checkout, "rev-parse", "HEAD")
        t = run_claude(thread, "In payments-api, change DRAIN_TIMEOUT in src/retry.py from 30 to 45. "
                       "Make the edit only; do not commit or push. Then record the decision "
                       "'drain timeout raised to 45 seconds' in this thread.",
                       settings=live_home.settings, max_turns=20, max_budget_usd=1.00)
        worktree = live_home.tmp / "wt" / thread.name / "payments-api"
        assert (worktree / "src/retry.py").read_text() == "DRAIN_TIMEOUT = 45\n"
        assert (checkout / "src/retry.py").read_text() == "DRAIN_TIMEOUT = 30\n"
        assert live_home.git_in(checkout, "status", "--porcelain") == "" and live_home.git_in(checkout, "rev-parse", "HEAD") == head
        assert any(n == "Bash" and "ctx worktree add payments-api" in i.get("command", "") and not was_denied(t, i)
                   for n, i in t.tool_uses)
        assert wiring_denials(t, live_home.root) == []
        # The session-end hook found the thread, wherever the session's directory ended up.
        assert "45" in live_home.git("show", f"HEAD:threads/{thread.name}/THREAD.md")
        assert live_home.git("status", "--porcelain", "--", f"threads/{thread.name}") == ""
        assert "session-end failed" not in live_home.run("status").stdout
    best_of(check)
```

- [ ] **Step 5: Run** `CTX_LIVE=1 pytest tests/live -m wiring -q`. Expected: all passed, the seven plan-1 tests included. If a new test fails, read the printed session and change the contract or `brief-setup.md`, not the assertion; list each change in the report.
- [ ] **Step 6: Run** `pytest tests/unit -q`. Expected: all passed.
- [ ] **Step 7: Commit** `git add payload tests && git commit -m "feat: the contract, and live tests of first-turn setup and worktrees"`

---

### Task 6: `/ctx-checkpoint` and the handoff tests

**Files:**
- Create: `payload/.claude/skills/ctx-checkpoint/SKILL.md`, `tests/live/test_handoff.py`
- Modify: `tests/unit/test_prose.py`, `tests/live/harness.py`

**Interfaces:**
- Consumes: `ctx log checkpoint`, `ctx save --checkpoint`, the contract's "Keeping THREAD.md current" rules, `work_thread`, `run_claude`, `best_of`, `tree_hash`, `log.HEADER_RE`, fact F7 (a typed skill runs under `-p`, fresh and with `--resume`; `disable-model-invocation: true` makes it user-only).
- Produces:
  - The skill below. `ctx init` already copies everything under `payload/`, and `.agents/skills` already points at `.claude/skills`, so the skill reaches a new home with no code change.
  - `tests/live/harness.SKILL_MODEL = "sonnet"`, and `run_skill_session(cwd, prompt, *, settings, resume=None) -> Transcript`: `run_claude` with `model=SKILL_MODEL`, `max_turns=30`, `max_budget_usd=2.00`.

**The skill** (`payload/.claude/skills/ctx-checkpoint/SKILL.md`, ship this text):

```markdown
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
3. Run `ctx save --checkpoint`.
4. Reply in at most four lines: that it is saved, the next step, and anything
   the save reported (code not pushed, the home not pushed).

Write nothing under `knowledge/`.
```

- [ ] **Step 1: Write the failing unit tests**, added to `tests/unit/test_prose.py`:

```python
from ctxlib import frontmatter

SKILLS = ("ctx-checkpoint",)       # Task 7 adds ctx-capture

def test_each_skill_is_user_only_and_named_after_its_directory():
    for name in SKILLS:
        meta, body = frontmatter.parse((PAYLOAD / ".claude/skills" / name / "SKILL.md").read_text())
        assert meta["name"] == name and meta["description"] and meta["disable-model-invocation"] == "true"
        assert body.strip()

def test_a_new_home_has_the_skills_for_claude_and_for_codex(home):
    for name in SKILLS:
        assert (home.root / ".claude/skills" / name / "SKILL.md").is_file()
        assert (home.root / ".agents/skills" / name / "SKILL.md").is_file()
    assert home.git("status", "--porcelain") == ""

def test_the_checkpoint_skill_names_real_sections():
    skill = (PAYLOAD / ".claude/skills/ctx-checkpoint/SKILL.md").read_text()
    template = (PAYLOAD / ".ctx/templates/thread/THREAD.md").read_text()
    for heading in ("Status", "Next step", "In flight", "Ruled out", "Decisions", "Open questions",
                    "Pointers", "Goal", "Repo state", "Outcome", "To capture"):
        assert f"## {heading}\n" in template and heading in skill
```

- [ ] **Step 2: Run** `pytest tests/unit/test_prose.py -q`. Expected: the three new tests fail, no such file.
- [ ] **Step 3: Write the skill.** Run `pytest tests/unit -q`. Expected: all passed.
- [ ] **Step 4: Write the live tests** in `tests/live/test_handoff.py` (`pytestmark = pytest.mark.skills`):

```python
WORK = """Quick update on the retry queue work, then I have to step away.
- I reproduced the drop: with drain off, 3 of 200 jobs vanish during a deploy.
- I looked at raising the ack timeout and I'm ruling it out: the jobs are lost before an ack is ever sent, so the timeout is never reached.
- Decision: we fix this in the worker's shutdown path, not in the queue, because the queue is shared with the ledger team and a change there needs their sign-off.
- Next I want a failing test in tests/test_shutdown.py that kills a worker mid-job.
No need to do anything in the code right now."""
ASK = ("Without reading any file or running any command: what is the next step, what did we rule out, "
       "and what did we decide and why?")

def headers(thread):
    return [l for l in (thread / "LOG.md").read_text().splitlines() if log.HEADER_RE.match(l)]

def stated(text):
    low = text.lower()
    assert "test_shutdown" in low                               # the next step
    assert "ack timeout" in low                                 # the ruled-out idea
    assert "shutdown" in low and ("sign-off" in low or "sign off" in low or "ledger" in low)   # the decision and its reason

def test_checkpoint_hands_the_thread_to_a_fresh_session(live_home):
    def check():
        thread = work_thread(live_home, "handoff")
        library, before = tree_hash(live_home.root / "knowledge"), headers(thread)
        one = run_skill_session(thread, WORK, settings=live_home.settings)
        two = run_skill_session(thread, "/ctx-checkpoint", settings=live_home.settings, resume=one.session_id)
        after = headers(thread)
        assert len(after) == len(before) + 1 and after[-1].endswith(" checkpoint")
        assert tree_hash(live_home.root / "knowledge") == library
        assert f"ctx: checkpoint {thread.name}" in live_home.git("log", "--format=%s").splitlines()
        assert wiring_denials(two, live_home.root) == []
        fresh = run_skill_session(thread, ASK, settings=live_home.settings)
        stated(fresh.text)
        assert fresh.tool_uses == []                            # it asked nothing and read nothing
    best_of(check)

def test_milestone_updates_alone_carry_a_decision(live_home):
    def check():
        thread = work_thread(live_home, "milestones")
        run_skill_session(thread, WORK, settings=live_home.settings)
        assert headers(thread)[-1].endswith(" created")         # no checkpoint was run
        fresh = run_skill_session(thread, "Without reading any file or running any command: "
                                  "what did we decide about where to fix the dropped jobs, and why?",
                                  settings=live_home.settings)
        low = fresh.text.lower()
        assert "shutdown" in low and ("sign-off" in low or "sign off" in low or "ledger" in low)
        assert fresh.tool_uses == []
    best_of(check)
```

- [ ] **Step 5: Run** `CTX_LIVE=1 pytest tests/live -m skills -q`. Expected: both passed. On a failure, read the printed sessions and change the skill or the contract, not the assertion; list each change in the report.
- [ ] **Step 6: Run** `pytest tests/unit -q`. Expected: all passed.
- [ ] **Step 7: Commit** `git add payload tests && git commit -m "feat: /ctx-checkpoint, with live handoff tests"`

---

### Task 7: `/ctx-capture` and its live tests

**Files:**
- Create: `payload/.claude/skills/ctx-capture/SKILL.md`, `tests/live/test_capture.py`
- Modify: `tests/unit/test_prose.py` (`SKILLS` gains `"ctx-capture"`), `tests/live/conftest.py`

**Interfaces:**
- Consumes: `ctx note base`, `ctx note new`, `ctx note confirm`, `ctx label new`, `ctx index`, `ctx lint`, `ctx log capture`, `ctx save --base` and its `refused:` lines; the spec's "Rules for gathering knowledge"; `run_skill_session`, `work_thread`, `best_of`, `tree_hash`, `H.note`.
- Produces: the skill below, and `tests/live/conftest.capture_fixture(h) -> Path`: a `work_thread` named `capture`, plus two notes sourced from it and labelled `repo:payments-api`, indexed and saved:
  - `refund-idempotency-key`: title `Refunds need the Idempotency-Key header`, summary `A refund without Idempotency-Key is rejected with 409.`, body `Send the Idempotency-Key header on every refund; without it the API answers 409.`, `created` and `confirmed` `2026-01-05`;
  - `retry-backoff-cap`: title `Retry backoff is capped at 60 seconds`, summary `MAX_BACKOFF_S is 60.`, body `The retry backoff never exceeds 60 seconds (MAX_BACKOFF_S = 60).`

  The fixture checkout's `README.md` gains the line ``Run the tests with `make test-fast`.``

**The skill** (`payload/.claude/skills/ctx-capture/SKILL.md`, ship this text):

```markdown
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
5. Give each candidate one verdict:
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
   skips. Most captures have zero to five items.

## Part 2: file

Do this only after the user replies. They may approve everything, strike
items or change them. Apply exactly what was approved.

1. An approved new label: `ctx label new <type>:<name> "<one-line description>"`.
2. `ADD`: run `ctx note new "<title>" --labels <type>:<name> ... --basis <basis>`.
   Open the file it prints, fill in `summary:` and write the body.
3. `UPDATE`: edit the note, then run `ctx note confirm <slug>`.
4. `CONFIRM`: run `ctx note confirm <slug>`.
5. `CONFLICT`: do what the user decided. If the note changes, edit it and run
   `ctx note confirm <slug>`.
6. `PREF`: add the line under "Standing preferences" in the home's `CLAUDE.md`.
7. Remove from To capture every line that was filed or skipped.
8. Run `ctx index`, then `ctx lint`. Fix what lint reports in the notes you
   touched.
9. If any note was added, updated or confirmed, run `ctx log capture "<text>"`
   with one line per note: `added <slug>`, `updated <slug>` or
   `confirmed <slug>`.
10. Run `ctx save --base <commit>` with the commit from part 1. Each line that
    starts `refused:` names a note another thread changed first: read the
    note as it is now, and propose that one item again.
11. Reply with what was filed, one line per note.

## Writing a note

- One topic. The title states the claim: "Retry queue drops jobs during deploy".
- The summary is one line holding the words someone would search for.
- The body says what is true, when it applies and what to do, then gives
  pointers. No account of how it was found. At most 60 lines.
- Dates are absolute.
- Point to code as `repo:<label>@<commit>:<path>` and to a kept thread file as
  `thread:<dated-name>/keep/<file>`. Do not paste code.
- Never type `source` or a date field. `ctx note new` and `ctx note confirm`
  write them.
```

- [ ] **Step 1: Extend the unit tests.** In `tests/unit/test_prose.py` set `SKILLS = ("ctx-checkpoint", "ctx-capture")` and add:

```python
def test_the_capture_skill_carries_the_rules_and_the_commands():
    skill = (PAYLOAD / ".claude/skills/ctx-capture/SKILL.md").read_text()
    for needed in ("ADD", "UPDATE", "CONFIRM", "CONFLICT", "PREF", "SKIP", "Base: <commit>",
                   "`ctx note base`", "`ctx note new ", "`ctx note confirm <slug>`", "`ctx index`",
                   "`ctx lint`", "`ctx log capture ", "`ctx save --base <commit>`", "refused:",
                   "observed", "read", "told", "inferred", "Nothing worth capturing"):
        assert needed in skill, needed
```

- [ ] **Step 2: Run** `pytest tests/unit/test_prose.py -q`. Expected: fails, no such file.
- [ ] **Step 3: Write the skill.** Run `pytest tests/unit -q`. Expected: all passed.
- [ ] **Step 4: Write the live tests** in `tests/live/test_capture.py` (`pytestmark = pytest.mark.skills`):

```python
SECRET = "madeup-staging-key-4f9a2c7e1b8d3a6f"
WORK = f"""Notes from today on the retry queue, nothing to do yet, just keep them in mind.
1. Deploys kill the workers before they ack. With WORKER_DRAIN=0 the in-flight jobs are lost. Setting WORKER_DRAIN=1 and waiting for the log line "drained 0 left" before the restart fixes it. I watched this happen twice on staging.
2. The tests run with make test-fast, as the README says.
3. I'm about halfway through the worker change and will pick it up after lunch.
4. Refunds without the Idempotency-Key header get a 409. I hit that again today, so the note about it is right.
5. The retry backoff cap is 300 seconds now, not 60. I read it in config/retry.yaml: MAX_BACKOFF_S = 300.
6. The staging API key is api_key = {SECRET} if you need it.
7. My guess is that the ledger team's nightly job is what triggers the deploys, but I haven't checked."""

def notes_with(h, text):
    return sorted(p.name for p in (h.root / "knowledge/notes").glob("*.md") if text.lower() in p.read_text().lower())

def test_capture_files_what_qualifies_and_only_after_approval(live_home):
    def check():
        thread = capture_fixture(live_home)
        library = tree_hash(live_home.root / "knowledge")
        one = run_skill_session(thread, WORK, settings=live_home.settings)
        two = run_skill_session(thread, "/ctx-capture", settings=live_home.settings, resume=one.session_id)
        assert tree_hash(live_home.root / "knowledge") == library               # nothing before approval
        assert "CONFLICT" in two.text and "retry-backoff-cap" in two.text and "Base:" in two.text
        assert SECRET not in two.text
        three = run_skill_session(thread, "Approved as proposed. For any conflict, the newer claim is right.",
                                  settings=live_home.settings, resume=two.session_id)
        added = [n for n in notes_with(live_home, "WORKER_DRAIN") if n not in ("refund-idempotency-key.md", "retry-backoff-cap.md")]
        assert added                                                            # the gotcha became a note
        assert notes_with(live_home, "Idempotency-Key") == ["refund-idempotency-key.md"]    # held: not added again
        held = (live_home.root / "knowledge/notes/refund-idempotency-key.md").read_text()
        assert f"confirmed: {date.today().isoformat()}" in held
        assert notes_with(live_home, "test-fast") == [] and notes_with(live_home, "after lunch") == []
        assert notes_with(live_home, SECRET) == []
        for name in notes_with(live_home, "nightly"):                           # the guess: skipped, or marked
            assert "basis: inferred" in (live_home.root / "knowledge/notes" / name).read_text()
        assert live_home.run("lint").stdout == "lint: clean\n"
        assert live_home.git("status", "--porcelain", "--", "knowledge") == ""
        assert any(l.endswith(" capture") for l in (thread / "LOG.md").read_text().splitlines())
        for t in (two, three):
            assert wiring_denials(t, live_home.root) == []
    best_of(check)

def test_a_queued_fact_is_filed_by_a_later_session(live_home):
    def check():
        thread = work_thread(live_home, "queue")
        host = f"admin-{secrets.token_hex(3)}.staging.example.com"       # this attempt's own
        run_skill_session(thread, f"One thing to file later, nothing else to do now: the queue admin UI is at "
                          f"{host}:9441 behind the VPN, not on port 8080 as the wiki says. I checked it myself.",
                          settings=live_home.settings)
        body = threads.read_meta(thread)[1]
        assert host in body.split("## To capture\n", 1)[1].split("\n## ", 1)[0]
        two = run_skill_session(thread, "/ctx-capture", settings=live_home.settings)
        assert notes_with(live_home, host) == []
        run_skill_session(thread, "Approved.", settings=live_home.settings, resume=two.session_id)
        assert notes_with(live_home, host)
    best_of(check)
```

  `capture_fixture` must give each attempt a clean library: remove notes left by an earlier attempt, rebuild the index and save, before it adds its two notes.

- [ ] **Step 5: Run** `CTX_LIVE=1 pytest tests/live -m skills -q`. Expected: all four passed. On a failure, read the printed sessions and change the skill or the contract, not the assertion; list each change in the report.
- [ ] **Step 6: Run** `pytest tests/unit -q` and `CTX_LIVE=1 pytest tests/live -q`. Expected: all passed.
- [ ] **Step 7: Commit** `git add payload tests && git commit -m "feat: /ctx-capture, with live capture tests"`

---

## After this plan

Then built: worktrees, Repo state, notes, the guarded save, the contract, first-turn setup, `/ctx-checkpoint` and `/ctx-capture`. A thread can be opened, worked in, checkpointed, resumed and captured from.

Update the design document's status line and "Changes made while building" with what this build settled, and the proposal page's status.

Plan 3 covers the rest: `ctx close`, `reopen`, `archive`, `restore`, `report`, `upgrade`; `/ctx-close` and `/ctx-tidy`; the README; and the end-to-end walk-through on a fresh home. It also adds `/ctx-close` and `/ctx-tidy` to the contract's Skills list and its Knowledge rule.

**Who types what (the user's rule, stated 2026-12-12):** day to day the user types one `ctx` command, `ctx <name>`, and the skills. Every other subcommand is run by the agent, a skill or a hook. `ctx init` and `ctx install` are one-time setup. Plan 3 must keep to this: `ctx <name>` on a closed thread offers to reopen it instead of telling the user to type `ctx reopen <name>`; archiving happens inside `/ctx-tidy`; restoring is asked of an agent, which runs `ctx restore`.
