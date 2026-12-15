"""Shared test harness: a fresh ctx home per test, driven through its own `ctx`."""

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

from ctxlib import frontmatter, labels

REPO = Path(__file__).resolve().parents[2]      # this repository
FIX = REPO / "tests/fixtures"
PAYLOAD_CTX = REPO / "payload/.ctx/bin/ctx"
NOW = "2026-12-11T16:40:00"
# Where an entry page's curated lines go, in a page fresh from the template.
CURATED_PLACEHOLDER = '<!-- Up to 10 lines of "know this first" go here. -->'

# H.note: a note's fields in order, and the values a test need not give.
NOTE_KEYS = ("title", "summary", "repos", "domains", "kinds", "basis", "source", "tickets",
             "created", "confirmed")
NOTE_DEFAULTS = {"repos": [], "domains": [], "kinds": [], "basis": "observed",
                 "source": "26-12-11-retry-queue", "tickets": [], "created": "2026-12-11",
                 "confirmed": "2026-12-11"}

# Tests use their own git identity and settings, never the user's.
GITCONFIG = """\
[user]
\tname = ctx test
\temail = ctx-test@example.com
[init]
\tdefaultBranch = main
"""

# Stands in for the Herdr CLI. Records every call and keeps a workspace list
# beside itself; the JSON shapes are the ones measured from the real herdr.
HERDR_STUB = r'''#!/usr/bin/env python3
import json, os, sys

here = os.path.dirname(os.path.abspath(__file__))
state_path = os.path.join(here, "herdr.state.json")
args = sys.argv[1:]
with open(os.path.join(here, "herdr.calls"), "a") as f:
    f.write(json.dumps(args) + "\n")
if args[1:2] == [os.environ.get("HERDR_STUB_FAIL")]:      # e.g. HERDR_STUB_FAIL=create
    sys.stderr.write("herdr stub: %s failed\n" % args[1])
    sys.exit(1)

def load():
    if not os.path.exists(state_path):
        return []
    with open(state_path) as f:
        return json.load(f)

if args[:2] == ["workspace", "list"]:
    print(json.dumps({"result": {"workspaces": load()}}))
elif args[:2] == ["workspace", "create"]:
    label = args[args.index("--label") + 1] if "--label" in args else ""
    state = load()
    ids = {w["workspace_id"] for w in state}
    n = len(state) + 1
    while "w%d" % n in ids:
        n += 1
    ws = {"workspace_id": "w%d" % n, "label": label}
    state.append(ws)
    with open(state_path, "w") as f:
        json.dump(state, f)
    print(json.dumps({"result": {"workspace": ws}}))
else:
    print(json.dumps({"result": {}}))
'''

# Stands in for Claude Code in `ctx doctor --live`. Records each call beside itself: its
# arguments, directory and stdin, the first PATH entry, where `ctx` leads, the settings it was
# given and the `ctx brief` there. Runs the settings' SessionStart hook as Claude Code would and
# reports its output in a hook_response event. Replies as claude.mode beside it says:
#   ok                  the page and note tokens it finds in the fixture
#   no-note             the page token only
#   hook-without-token  both tokens, but the hook's reported output lacks the page token
#   no-hook             both tokens, and no hook event
#   deny-ctx, deny-read, deny-other   both tokens, and one denial: of `ctx index --check`, of a
#                       Read of the note, or of `echo hi`
#   fail                no result, exit 1
CLAUDE_STUB = r'''#!/usr/bin/env python3
import json, os, re, shutil, subprocess, sys

here = os.path.dirname(os.path.abspath(__file__))
args = sys.argv[1:]
cwd = os.getcwd()
home = os.path.dirname(os.path.dirname(cwd))           # <home>/threads/<dated>
with open(args[args.index("--settings") + 1]) as f:
    settings = json.load(f)
call = {"argv": args, "cwd": cwd, "stdin": sys.stdin.read(),
        "path0": os.environ["PATH"].split(os.pathsep)[0],
        "ctx": os.path.realpath(shutil.which("ctx")), "settings": settings,
        "brief": subprocess.run(["ctx", "brief"], capture_output=True, text=True).stdout}
with open(os.path.join(here, "claude.calls"), "a") as f:
    f.write(json.dumps(call) + "\n")
mode_file = os.path.join(here, "claude.mode")
mode = open(mode_file).read().strip() if os.path.exists(mode_file) else "ok"
if mode == "fail":
    sys.stderr.write("claude stub: something broke\n")
    sys.exit(1)

def token(rel, kind):
    with open(os.path.join(home, rel)) as f:
        return re.search(kind + r"-TOKEN-[0-9A-F]{4}", f.read()).group(0)

page = token("knowledge/repos/payments-api.md", "PAGE")
note = token("knowledge/notes/retry-queue-drain.md", "NOTE")
print(json.dumps({"type": "system", "subtype": "init"}))
if mode != "no-hook":
    command = settings["hooks"]["SessionStart"][0]["hooks"][0]["command"]
    hook = subprocess.run(command, shell=True, capture_output=True, text=True,
                          input=json.dumps({"cwd": cwd, "hook_event_name": "SessionStart",
                                            "source": "startup"}))
    out = hook.stdout.replace(page, "") if mode == "hook-without-token" else hook.stdout
    print(json.dumps({"type": "system", "subtype": "hook_response", "hook_name": "SessionStart:startup",
                      "hook_event": "SessionStart", "output": out, "stdout": out, "stderr": hook.stderr,
                      "exit_code": hook.returncode, "outcome": "success"}))
denied = {"deny-ctx": ("Bash", {"command": "ctx index --check"}),
          "deny-read": ("Read", {"file_path": os.path.join(home, "knowledge/notes/retry-queue-drain.md")}),
          "deny-other": ("Bash", {"command": "echo hi"})}.get(mode)
denials = [{"tool_name": denied[0], "tool_use_id": "t1", "tool_input": denied[1]}] if denied else []
print(json.dumps({"type": "result", "subtype": "success", "is_error": False,
                  "result": page if mode == "no-note" else "%s and %s" % (page, note),
                  "permission_denials": denials, "session_id": "stub", "total_cost_usd": 0.01}))
'''


def fixture_env(tmp: Path, now=NOW, herdr=True, env=None) -> dict:
    """The environment a process gets in the fixture at `tmp` (see H): this process's without
    git's variables, git given the fixture's own identity and settings (<tmp>/.gitconfig),
    <tmp>/bin first on the PATH, CTX_TEST_NOW set to `now` (None: the real clock), HERDR_ENV=1
    when `herdr`; then `env` on top."""
    e = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    e.update(GIT_CONFIG_GLOBAL=str(tmp / ".gitconfig"), GIT_CONFIG_NOSYSTEM="1")
    e["PATH"] = str(tmp / "bin") + os.pathsep + os.environ.get("PATH", "")
    e.pop("CTX_TEST_NOW", None)
    if now is not None:
        e["CTX_TEST_NOW"] = now
    e.pop("HERDR_ENV", None)
    if herdr:
        e["HERDR_ENV"] = "1"
    e.update(env or {})
    return e


class H:
    """A ctx home at <tmp>/"my home" (the space is deliberate), plus its surroundings."""

    def __init__(self, tmp: Path):
        self.tmp = tmp                      # parent of root; also holds repos/ and wt/
        self.root = tmp / "my home"
        self.bin = tmp / "bin"              # first on PATH: `ctx` symlink and stub `herdr`
        self.bin.mkdir()
        stub = self.bin / "herdr"
        stub.write_text(HERDR_STUB)
        stub.chmod(0o755)
        self.gitconfig = tmp / ".gitconfig"
        self.gitconfig.write_text(GITCONFIG)
        self.procs = []                     # started by popen; reaped when the test ends

    def _env(self, now=NOW, herdr=True, env=None) -> dict:
        return fixture_env(self.tmp, now, herdr, env)

    def _exec(self, argv, cwd=None, now=NOW, herdr=True, env=None, input=None):
        return subprocess.run(argv, cwd=str(cwd or self.tmp), env=self._env(now, herdr, env),
                              input=input, capture_output=True, text=True)

    def run(self, *args, cwd=None, now=NOW, herdr=True, env=None, input=None) -> subprocess.CompletedProcess:
        """Run the symlinked ctx; never raises. cwd defaults to tmp, outside the home."""
        return self._exec([str(self.bin / "ctx"), *args], cwd, now, herdr, env, input)

    def run_from(self, payload: Path, *args, **kw) -> subprocess.CompletedProcess:
        """Run `<payload>/.ctx/bin/ctx` as `run` runs the home's."""
        return self._exec([str(payload / ".ctx/bin/ctx"), *args], **kw)

    def popen(self, *args, cwd=None, now=NOW, herdr=True, env=None) -> subprocess.Popen:
        """Start the symlinked ctx as `run` would, without waiting; stdout and stderr are pipes."""
        p = subprocess.Popen([str(self.bin / "ctx"), *args], cwd=str(cwd or self.tmp),
                             env=self._env(now, herdr, env), stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, text=True)
        self.procs.append(p)
        return p

    def reap(self) -> None:
        """Stop what popen started and is still running, and close its pipes."""
        for p in self.procs:
            if p.poll() is None:
                p.kill()
            with p:                         # closes the pipes and waits
                pass

    def open(self, name, **kw) -> Path:
        """`ctx __open <name>`, which must succeed; the thread directory it printed."""
        r = self.run("__open", name, **kw)
        assert r.returncode == 0, r.stderr
        dated, path = r.stdout.rstrip("\n").split("\t")
        assert Path(path).name == dated, r.stdout
        return Path(path)

    def use_env(self, monkeypatch, now=NOW) -> None:
        """Give this test process the environment `run` gives ctx, for in-process calls."""
        env = self._env(now)
        for k in list(os.environ):
            if k not in env:
                monkeypatch.delenv(k)
        for k, v in env.items():
            monkeypatch.setenv(k, v)

    def git(self, *args) -> str:
        """git in the home; its stripped stdout. A failure fails the test."""
        return self.git_in(self.root, *args)

    def git_in(self, path, *args) -> str:
        r = subprocess.run(["git", "-C", str(path), *args], env=self._env(),
                           capture_output=True, text=True)
        if r.returncode != 0:
            raise AssertionError(f"git {' '.join(args)} failed: {r.stderr.strip()}")
        return r.stdout.strip()

    def repo(self, name, remote=None) -> Path:
        """A checkout at repos/<name> with one commit. `remote` is a URL, added as
        `origin`, or a `(remote name, URL)` pair."""
        path = self.tmp / "repos" / name
        path.mkdir(parents=True)
        self.git_in(path, "init", "-q")
        (path / "README.md").write_text(f"# {name}\n")
        self.git_in(path, "add", "README.md")
        self.git_in(path, "commit", "-q", "-m", "first")
        if remote is not None:
            remote_name, url = remote if isinstance(remote, tuple) else ("origin", remote)
            self.git_in(path, "remote", "add", remote_name, url)
        return path

    def origin_repo(self, name, files=None) -> Path:
        """A checkout at repos/<name> whose `origin` is the bare repository remotes/<name>.git
        (added by that absolute path): one commit on main holding README.md and `files`
        ({relative path: text}), pushed, with origin/HEAD set to main. The checkout."""
        remote = self.tmp / "remotes" / f"{name}.git"
        remote.parent.mkdir(parents=True, exist_ok=True)
        self.git_in(self.tmp, "init", "-q", "--bare", str(remote))
        path = self.tmp / "repos" / name
        path.mkdir(parents=True)
        self.git_in(path, "init", "-q")
        for rel, text in {"README.md": f"# {name}\n", **(files or {})}.items():
            (path / rel).parent.mkdir(parents=True, exist_ok=True)
            (path / rel).write_text(text)
        self.git_in(path, "add", "-A")
        self.git_in(path, "commit", "-q", "-m", "first")
        self.git_in(path, "remote", "add", "origin", str(remote))
        self.git_in(path, "push", "-q", "-u", "origin", "main")
        self.git_in(path, "remote", "set-head", "origin", "main")
        return path

    def upstream_commit(self, name, path, text, branch="main") -> str:
        """Commit `text` at `path` on `branch` of remotes/<name>.git through a throwaway clone
        (the branch is made from main if new) and push it; the new sha. The checkout at
        repos/<name> is not touched and has not fetched it."""
        clone = Path(tempfile.mkdtemp(dir=self.tmp, prefix="upstream-"))
        try:
            self.git_in(self.tmp, "clone", "-q", str(self.tmp / "remotes" / f"{name}.git"), str(clone))
            known = self.git_in(clone, "ls-remote", "--heads", "origin", f"refs/heads/{branch}")
            self.git_in(clone, "checkout", "-q", "-B", branch, f"origin/{branch if known else 'main'}")
            (clone / path).parent.mkdir(parents=True, exist_ok=True)
            (clone / path).write_text(text)
            self.git_in(clone, "add", "--", path)
            self.git_in(clone, "commit", "-q", "-m", f"upstream: {path}")
            self.git_in(clone, "push", "-q", "origin", f"HEAD:refs/heads/{branch}")
            return self.git_in(clone, "rev-parse", "HEAD")
        finally:
            shutil.rmtree(clone)

    def note(self, slug, body="Body.\n", **meta) -> Path:
        """Write knowledge/notes/<slug>.md, a valid note once `title`, `summary` and a
        label are given; `meta` overrides the defaults. Keys in a note's order."""
        values = dict(NOTE_DEFAULTS, **meta)
        ordered = {k: values.pop(k) for k in NOTE_KEYS if k in values}
        ordered.update(values)
        path = self.root / "knowledge/notes" / f"{slug}.md"
        path.write_text(frontmatter.dump(ordered, body))
        return path

    def curate(self, label, line) -> Path:
        """Put `line` where an entry page's curated lines go, in place of the template's
        placeholder; the page. `label` is `<type>:<name>` and must exist."""
        type_, name = label.split(":", 1)
        page = self.root / "knowledge" / labels.TYPES[type_] / f"{name}.md"
        text = page.read_text()
        assert CURATED_PLACEHOLDER in text, page
        page.write_text(text.replace(CURATED_PLACEHOLDER, line, 1))
        return page

    def stub_claude(self, mode="ok") -> None:
        """Put CLAUDE_STUB in H.bin as `claude`, replying as `mode` says."""
        stub = self.bin / "claude"
        stub.write_text(CLAUDE_STUB)
        stub.chmod(0o755)
        (self.bin / "claude.mode").write_text(mode + "\n")

    def claude_calls(self) -> list:
        calls = self.bin / "claude.calls"
        if not calls.exists():
            return []
        return [json.loads(line) for line in calls.read_text().splitlines()]

    def herdr_calls(self) -> list:
        calls = self.bin / "herdr.calls"
        if not calls.exists():
            return []
        return [json.loads(line) for line in calls.read_text().splitlines()]

    def herdr_state(self, workspaces: list) -> None:
        (self.bin / "herdr.state.json").write_text(json.dumps(workspaces))


def make_home(tmp: Path) -> H:
    """A fresh home at <tmp>/"my home", made by `ctx init` from the payload, with repos_root
    <tmp>/repos and worktrees_root <tmp>/wt (neither created), and `ctx` linked into H.bin."""
    h = H(tmp)
    r = h._exec([str(PAYLOAD_CTX), "init", str(h.root),
                 "--repos-root", str(tmp / "repos"), "--worktrees-root", str(tmp / "wt")])
    assert r.returncode == 0, r.stderr
    (h.bin / "ctx").symlink_to(h.root / ".ctx/bin/ctx")
    return h


@pytest.fixture
def home(tmp_path):
    h = make_home(tmp_path)
    yield h
    h.reap()


@pytest.fixture
def installed(home):
    """A `home` with <tmp>/repos and <tmp>/wt created and `inst` run."""
    (home.tmp / "repos").mkdir(exist_ok=True)
    (home.tmp / "wt").mkdir(exist_ok=True)
    r = inst(home)
    assert r.returncode == 0, r.stderr
    return home


@pytest.fixture
def healthy(home):
    """A home `ctx lint` passes: label repo:payments-api; thread retry-queue carrying it,
    with a goal; one note under it; the index rebuilt; all committed with plain git
    (through the pre-commit check)."""
    r = home.run("label", "new", "repo:payments-api", "Card payments service; owns the retry queue.",
                 "--alias", "payments", "--alias", "pay-api")
    assert r.returncode == 0, r.stderr
    d = home.open("retry-queue")
    r = home.run("label", "add", "repo:payments-api", cwd=d)
    assert r.returncode == 0, r.stderr
    set_goal(d, "Stop the retry queue dropping jobs during deploys.")
    home.note("retry-queue-drops-jobs", title="Retry queue drops jobs during deploy",
              summary="Workers are killed before ack; in-flight jobs are lost unless drain is on.",
              repos=["payments-api"])
    r = home.run("index")
    assert r.returncode == 0, r.stderr
    home.git("add", "-A")
    home.git("commit", "-q", "-m", "healthy home")
    return home


@pytest.fixture
def labelled(home):
    """The home tests/fixtures/brief-labelled.txt describes, built through ctx with each step
    dated: `ticket_url` set; label repo:payments-api with a curated line on its page and a
    CLAUDE.md in its checkout; thread PAY-1432-retry-queue opened 2026-11-28, labelled
    repo:payments-api and kind:incident, with a goal; sibling flaky-login-test opened
    2026-12-01, labelled kind:incident, with a goal; one note under both labels; a checkpoint,
    logged and saved, at 2026-12-10 17:02; then scratch/a.txt written and left unsaved.
    `.thread` is the thread's directory."""
    def ctx(*args, now, cwd=None):
        r = home.run(*args, now=now, cwd=cwd)
        assert r.returncode == 0, r.stderr

    checkout = home.repo("payments-api", remote="git@git.example.com:acme/payments-api.git")
    (checkout / "CLAUDE.md").write_text("# payments-api\n")
    config = home.root / "config.json"
    cfg = json.loads(config.read_text())
    cfg["ticket_url"] = "https://jira.example.com/browse/{key}"
    config.write_text(json.dumps(cfg, indent=2) + "\n")
    home.git("commit", "-q", "-m", "set ticket_url", "--", "config.json")

    day = "2026-11-28T09:00:00"
    ctx("label", "new", "repo:payments-api", "Card payments service; owns the retry queue.",
        "--alias", "payments", "--alias", "pay-api", now=day)
    home.curate("repo:payments-api", "Deploys restart every worker; nothing drains by default.")
    thread = home.open("PAY-1432-retry-queue", now=day)
    ctx("label", "add", "repo:payments-api", "kind:incident", cwd=thread, now=day)
    set_goal(thread, "Stop the retry queue dropping jobs during deploys.")
    ctx("save", cwd=thread, now="2026-11-28T09:30:00")

    day = "2026-12-01T10:00:00"
    sibling = home.open("flaky-login-test", now=day)
    ctx("label", "add", "kind:incident", cwd=sibling, now=day)
    set_goal(sibling, "Find why login tests fail on CI.")
    ctx("save", cwd=sibling, now="2026-12-01T10:30:00")

    home.note("retry-queue-drops-jobs", title="Retry queue drops jobs during deploy",
              summary="Workers are killed before ack.", repos=["payments-api"], kinds=["incident"],
              source=thread.name, tickets=["PAY-1432"], created="2026-12-02", confirmed="2026-12-02")
    ctx("save", cwd=thread, now="2026-12-02T11:00:00")

    day = "2026-12-10T17:02:00"
    ctx("log", "checkpoint", "Reproduced the drop with drain off.", cwd=thread, now=day)
    ctx("save", "--checkpoint", cwd=thread, now=day)
    (thread / "scratch/a.txt").write_text("a\n")
    home.thread = thread
    return home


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


def add(wt, *extra, cwd=None) -> subprocess.CompletedProcess:
    """`ctx worktree add payments-api` with `extra` arguments, in the thread unless `cwd`."""
    return wt.run("worktree", "add", "payments-api", *extra, cwd=cwd or wt.thread)


@pytest.fixture
def done(wt):
    """`wt`, its thread labelled repo:payments-api, with a goal and an Outcome, one kept file,
    one scratch file, all saved."""
    assert wt.run("label", "add", "repo:payments-api", cwd=wt.thread).returncode == 0
    set_section(wt.thread, "Goal", "Stop the retry queue dropping jobs during deploys.")
    set_section(wt.thread, "Outcome", "Fixed in the worker's shutdown path.\nMerged on 2026-12-10.\nThird line.")
    (wt.thread / "keep/repro.sh").write_text("echo repro\n")
    (wt.thread / "scratch/raw.log").write_text("noise\n")
    assert wt.run("save", cwd=wt.thread).returncode == 0
    wt.closed = wt.root / "closed" / wt.thread.name
    return wt


def close(done, *args) -> subprocess.CompletedProcess:
    """`ctx close` with `args`, in the `done` thread."""
    return done.run("close", *args, cwd=done.thread)


def SETTINGS(h) -> Path:
    """The Claude Code settings file `inst` installs into: <tmp>/cfg/settings.json."""
    return h.tmp / "cfg" / "settings.json"


def write_settings(h, data: dict) -> None:
    """Write `data` as SETTINGS(h), making its directory."""
    path = SETTINGS(h)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n")


def BIN_DIR(h) -> Path:
    """Where `inst` links `ctx`: <tmp>/userbin, which is not on the PATH."""
    return h.tmp / "userbin"


def inst(h, *extra, **kw) -> subprocess.CompletedProcess:
    """`ctx install` into SETTINGS(h), linking `ctx` into BIN_DIR(h); `kw` goes to `h.run`."""
    return h.run("install", "--settings", str(SETTINGS(h)), "--bin-dir", str(BIN_DIR(h)),
                 *extra, **kw)


def doctor(h, *extra, **kw) -> subprocess.CompletedProcess:
    """`ctx doctor` with the `--settings` and `--bin-dir` that `inst` uses; `kw` goes to `h.run`."""
    return h.run("doctor", "--settings", str(SETTINGS(h)), "--bin-dir", str(BIN_DIR(h)),
                 *extra, **kw)


def set_goal(thread_dir: Path, text: str) -> None:
    """Put `text` under `## Goal` in the thread's THREAD.md."""
    set_section(thread_dir, "Goal", text)


def set_section(thread_dir: Path, heading: str, text: str) -> None:
    """Make `text` all that is under `## <heading>` in the thread's THREAD.md, with a blank line
    before the next heading."""
    path = Path(thread_dir) / "THREAD.md"
    head, found, rest = path.read_text().partition(f"## {heading}\n")
    assert found, heading
    _, nxt, tail = ("\n" + rest).partition("\n## ")
    path.write_text(head + found + text + "\n" + (f"\n## {tail}" if nxt else ""))


def tree_hash(root: Path) -> str:
    """A digest of every path under `root` outside `.git`: each file's bytes, each symlink's target."""
    digest = hashlib.sha256()
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d != ".git")
        for name in sorted(dirnames + filenames):
            path = Path(dirpath) / name
            digest.update(path.relative_to(root).as_posix().encode() + b"\0")
            if path.is_symlink():
                digest.update(os.readlink(path).encode())
            elif path.is_file():
                digest.update(path.read_bytes())
            digest.update(b"\0")
    return digest.hexdigest()
