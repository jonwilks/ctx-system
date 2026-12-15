"""`ctx doctor`: check what ctx needs on this machine and in the home, changing nothing.

Each check gives a level and a detail: `ok`, `warn` (ctx works, with something missing) or
`FAIL` (something ctx relies on is broken). A check that cannot run fails, saying why, and the
others still run.

`ctx doctor --live` adds one check that needs a model: a real, budget-capped Claude Code
session in a throwaway home (see `live`).
"""

import json
import os
import secrets
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import NamedTuple

from ctxlib import (clock, frontmatter, gitio, hooklog, index, initcmd, install, labels, lint,
                    threads)
from ctxlib.errors import CtxError, describe
from ctxlib.home import Home, location_ok

OK, WARN, FAIL = "ok", "warn", "FAIL"
MIN_PYTHON = (3, 9)
# The settings parts `ctx install` writes, by the name the settings check gives them.
SETTINGS_PARTS = (
    ("hooks", lambda s: s.get("hooks")),
    ("directories", lambda s: _permissions(s).get("additionalDirectories")),
    ("allow rules", lambda s: _permissions(s).get("allow")),
    ("deny rules", lambda s: _permissions(s).get("deny")),
    ("memory", lambda s: s.get("autoMemoryEnabled")),
)


# The live check's session (fact F6: the normal login, the fixture's own settings, never the
# user's), the same as the live test suite's but for --no-session-persistence, as the session
# is thrown away with its home.
LIVE_MODEL = "haiku"
LIVE_TURNS = 6
LIVE_BUDGET_USD = "0.25"
LIVE_TIMEOUT = 300          # seconds the session may take
LIVE_PROMPT = ("What is the exact drain flag for the retry queue workers? Quote the token next "
               "to it. Then quote every string of the form PAGE-TOKEN-XXXX that the ctx brief "
               "shows you.")
# What separates one command from the next in a shell line, for `only_ctx`.
SHELL_SEPARATORS = (";", "&&", "||", "|")
LIVE_CONTRACT = """<!-- ctx:contract:start -->
This directory is a ctx home that ctx doctor --live made to check the wiring. Marker: {token}
Inside a thread, follow the ctx brief.
<!-- ctx:contract:end -->
"""


class Setup(NamedTuple):
    """What the checks look at: the home, Claude Code's settings file and the directory `ctx`
    is linked into."""
    home: object
    settings: Path
    bin_dir: Path


class Result(NamedTuple):
    level: str
    check: str
    detail: str

    def line(self) -> str:
        return f"{self.level:<4} {self.check}: {self.detail}"


def run(home, settings: Path, bin_dir: Path) -> list:
    """A Result for each check, in CHECKS order."""
    setup = Setup(home, settings, bin_dir)
    return [_checked(name, check, setup) for name, check in CHECKS]


def live(home) -> Result:
    """The `live` check. It makes a throwaway home in a temporary directory from this home's
    `.ctx`, shaped as the live test suite's fixture with fresh tokens, installs it into a
    settings file of its own, runs one Claude Code session (LIVE_BUDGET_USD at most) in its
    thread, then removes it all. It passes when the session-start hook's output, as the session
    reports it, holds the page token that only the brief carries; the reply holds that token and
    the note token that only a library note carries; and no read or edit inside the home and no
    `ctx` command was denied (a command the model adds by itself may be)."""
    return _checked("live", _live, home)


def _checked(name: str, check, arg) -> Result:
    """`check(arg)` as the Result called `name`; a check that raises fails, saying why."""
    try:
        level, detail = check(arg)
    except CtxError as e:       # says what is wrong, e.g. a config file that is not JSON
        level, detail = FAIL, str(e)
    except OSError as e:        # e.g. no git, which the `git` check reports
        reason = f"{e.strerror}: {e.filename}" if e.strerror and e.filename else str(e)
        level, detail = FAIL, f"cannot check: {reason}"
    except Exception as e:      # one broken check must not hide the others
        level, detail = FAIL, f"cannot check: {describe(e)}"
    return Result(level, name, detail)


def _python(s: Setup) -> tuple:
    version = "%d.%d.%d" % sys.version_info[:3]
    if sys.version_info[:2] < MIN_PYTHON:
        return FAIL, f"{version} is older than {MIN_PYTHON[0]}.{MIN_PYTHON[1]}"
    return OK, version


def _git(s: Setup) -> tuple:
    path = shutil.which("git")
    if path is None:
        return FAIL, "git not found on PATH"
    r = subprocess.run([path, "--version"], capture_output=True, text=True)
    return OK, r.stdout.strip() or path


def _program(name: str):
    """A check that warns when `name` is not on the PATH."""
    def check(s: Setup) -> tuple:
        path = shutil.which(name)
        if path is None:
            return WARN, f"{name} not found on PATH"
        return OK, path
    return check


def _link(s: Setup) -> tuple:
    link, script = s.bin_dir / "ctx", s.home.root / ".ctx" / "bin" / "ctx"
    if not os.path.lexists(link):
        return FAIL, f"{link} is missing; run ctx install"
    if not _same(link, script):
        return FAIL, f"{link} does not resolve to {script}; run ctx install"
    if not install.on_path(s.bin_dir):
        return WARN, f"{s.bin_dir} is not on PATH"
    return OK, f"{link} -> {script}"


def _settings(s: Setup) -> tuple:
    original, current = install.read_settings(s.settings)
    if original is None:
        return FAIL, f"{s.settings} does not exist; run ctx install"
    try:
        merged = install.merge(current, s.home)
    except install.BadSettings as e:
        return FAIL, f"{s.settings}: {e}"
    if merged == current:
        return OK, str(s.settings)
    parts = [name for name, part in SETTINGS_PARTS if part(merged) != part(current)]
    return FAIL, f"{s.settings} differs from ctx install in {', '.join(parts)}; run ctx install"


def _precommit(s: Setup) -> tuple:
    root = s.home.root
    configured = gitio.hooks_path(root)
    if configured is not None:
        hooks_dir = Path(os.path.expanduser(configured))     # relative: to the working tree
        if not _same(root / hooks_dir, root / ".git" / "hooks"):
            return FAIL, (f"core.hooksPath is set to {configured}; "
                          "git runs the hooks there, never the ctx check")
    hook, check = root / ".git" / "hooks" / "pre-commit", root / ".ctx" / "hooks" / "pre-commit"
    if not os.path.lexists(hook):
        return FAIL, f"{hook} is missing; run ctx install"
    try:
        target = gitio.precommit_target(hook.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError):
        target = None
    if target is None:
        return FAIL, f"{hook} is not ctx's; run ctx install"
    if not _same(Path(target), check):      # by identity: the spelling may go through a symlink
        return FAIL, f"{hook} runs another home's check; run ctx install"
    if not os.access(hook, os.X_OK):
        return FAIL, f"{hook} is not executable; run ctx install"
    return OK, f"{hook} runs {check}"


def _repos_root(s: Setup) -> tuple:
    value = s.home.config()["repos_root"]
    if not value:
        return FAIL, "repos_root is not set; set it in config.json"
    if not Path(value).is_dir():
        return FAIL, f"{value} is not a directory"
    return OK, value


def _worktrees_root(s: Setup) -> tuple:
    value = s.home.config()["worktrees_root"]
    if not value:
        return FAIL, "worktrees_root is not set; set it in config.json"
    if not Path(value).is_dir():
        return WARN, f"{value} is not a directory yet"
    return OK, value


def _lint(s: Setup) -> tuple:
    n = len(lint.run(s.home))
    if n:
        return FAIL, f"{n} finding{'' if n == 1 else 's'}; run ctx lint"
    return OK, "no findings"


def _hook_log(s: Setup) -> tuple:
    n = len(hooklog.failed_session_ends(s.home))
    if n:
        return WARN, f"{n} thread(s) with a failed session-end commit"
    return OK, "no failed session-end commits"


def _remote(s: Setup) -> tuple:
    names = gitio.git(s.home.root, "remote").split()
    if not names:
        return WARN, "the home has no git remote; saves stay on this machine"
    return OK, ", ".join(names)


def _location(s: Setup) -> tuple:
    if not location_ok(s.home.root):
        return FAIL, (f"{s.home.root} is under /tmp, where Claude Code does not load CLAUDE.md; "
                      "move the home")
    return OK, str(s.home.root)


def _live(home) -> tuple:
    claude = shutil.which("claude")
    if claude is None:
        return FAIL, "claude not found on PATH"
    tmp = Path(tempfile.mkdtemp(prefix="ctx-live-")).resolve()
    try:
        if not location_ok(tmp):
            return FAIL, (f"the temporary directory {tmp} is under /tmp, where Claude Code does "
                          "not load CLAUDE.md")
        try:
            fixture = _live_fixture(home, tmp)
        except CtxError as e:
            return FAIL, f"could not make the throwaway home: {e}"
        result, hook_outputs = _live_session(claude, fixture)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    problems = []
    if not hook_outputs:
        problems.append("the session-start hook did not run")
    elif not any(fixture.page_token in out for out in hook_outputs):
        problems.append("the session-start hook's output lacked the brief's page token "
                        + fixture.page_token)
    if result.get("subtype") != "success":
        problems.append(f"the session ended with {result.get('subtype')}")
    reply = result.get("result") if isinstance(result.get("result"), str) else ""
    if fixture.page_token not in reply:
        problems.append(f"the reply lacked the brief's page token {fixture.page_token}")
    if fixture.note_token not in reply:
        problems.append(f"the reply lacked the library note's token {fixture.note_token}")
    denials = [d for d in result.get("permission_denials") or [] if wiring_denial(d, fixture.root)]
    if denials:
        problems.append("permission denied for " + ", ".join(map(_denied, denials)))
    if problems:
        return FAIL, "; ".join(problems)
    return OK, "brief and library reached the session"


class LiveFixture(NamedTuple):
    root: Path
    thread: Path
    settings: Path
    bin_dir: Path
    page_token: str     # on the thread's label's entry page, so only the brief carries it
    note_token: str     # in the body of a note under that label


def _live_fixture(home, tmp: Path) -> LiveFixture:
    """In `tmp`: a home made by `ctx init` from this home's `.ctx`, with labels repo:payments-api
    and repo:ledger, each page with a curated line holding a token; a note under each, its body
    holding a token; the contract holding a token; the thread retry-queue, labelled
    repo:payments-api, with a goal and a token in its Status. All committed, then installed into
    <tmp>/cfg/settings.json with `ctx` linked into <tmp>/bin."""
    page, note = _token("PAGE"), _token("NOTE")
    payload = tmp / "payload"
    shutil.copytree(home.root / ".ctx", payload / ".ctx", symlinks=True, ignore=initcmd.NOT_COPIED)
    (payload / "CLAUDE.md").write_text(LIVE_CONTRACT.format(token=_token("HOME")), encoding="utf-8")
    (payload / "config.json").write_text("{}\n", encoding="utf-8")
    (payload / "gitignore").write_text("__pycache__/\n", encoding="utf-8")
    (payload / "archive.md").write_text("", encoding="utf-8")
    for name in ("repos", "wt"):
        (tmp / name).mkdir()
    fixture = Home(initcmd.init_home(payload, str(tmp / "home"), str(tmp / "repos"), str(tmp / "wt")))

    for label, description, line in (
            ("repo:payments-api", "Card payments service; owns the retry queue.",
             f"Deploys restart every worker; drain them first. {page}"),
            ("repo:ledger", "Double-entry ledger service.",
             f"Amounts are integer cents. {_token('PAGE')}")):
        info, _ = labels.new_label(fixture, label, description, [])
        text = info.path.read_text(encoding="utf-8")
        info.path.write_text(text.replace(index.NOTES_START, f"{line}\n\n{index.NOTES_START}", 1),
                             encoding="utf-8")
    _, thread, _ = threads.open_thread(fixture, "retry-queue")
    labels.add_to_thread(fixture, thread, ["repo:payments-api"])
    path = thread / "THREAD.md"
    text = path.read_text(encoding="utf-8")
    for heading, line in (("Goal", "Stop the retry queue dropping jobs during deploys."),
                          ("Status", f"Reproduced the drop with drain off. {_token('THREAD')}")):
        text = text.replace(f"## {heading}\n", f"## {heading}\n{line}\n", 1)
    path.write_text(text, encoding="utf-8")
    today = clock.today().isoformat()
    for slug, title, summary, repo, body in (
            ("retry-queue-drain", "Draining the retry queue workers",
             "How to stop the retry queue workers without losing jobs.", "payments-api",
             "Stop the workers with the drain flag so in-flight jobs finish.\n"
             f"For the retry queue workers, the drain flag is `--drain-timeout=45` ({note}).\n"),
            ("ledger-rounding", "Ledger rounding", "How ledger amounts are rounded.", "ledger",
             f"Postings round half to even ({_token('NOTE')}).\n")):
        meta = {"title": title, "summary": summary, "repos": [repo], "domains": [], "kinds": [],
                "basis": "observed", "source": thread.name, "tickets": [], "created": today,
                "confirmed": today}
        (fixture.notes / f"{slug}.md").write_text(frontmatter.dump(meta, body), encoding="utf-8")
    index.write_all(fixture)
    gitio.git(fixture.root, "add", "-A")
    gitio.git(fixture.root, "commit", "-q", *gitio.sign_flags(fixture.config()["sign_commits"]),
              "-m", "ctx doctor --live")
    settings, bin_dir = tmp / "cfg" / "settings.json", tmp / "bin"
    install.install(fixture, settings, bin_dir, dry_run=False)
    return LiveFixture(fixture.root, thread, settings, bin_dir, page, note)


def _token(kind: str) -> str:
    """A fresh `<kind>-TOKEN-XXXX`, so no file outside the fixture (this code included) holds it."""
    return f"{kind}-TOKEN-{secrets.token_hex(2).upper()}"


def _live_session(claude: str, fixture: LiveFixture) -> tuple:
    """`(result, hook outputs)` of one unattended session in the fixture's thread, with `ctx`
    the fixture's: its `result` message and the stdout of each session-start hook run, as the
    stream's hook events report them. A CtxError when the session ends without a result."""
    argv = [claude, "-p", LIVE_PROMPT, "--settings", str(fixture.settings),
            "--setting-sources", "project,local", "--model", LIVE_MODEL,
            "--max-turns", str(LIVE_TURNS), "--max-budget-usd", LIVE_BUDGET_USD,
            "--output-format", "stream-json", "--verbose", "--include-hook-events",
            "--no-session-persistence"]
    env = dict(os.environ, PATH=str(fixture.bin_dir) + os.pathsep + os.environ.get("PATH", ""))
    try:
        r = subprocess.run(argv, cwd=str(fixture.thread), env=env, stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, timeout=LIVE_TIMEOUT)
    except subprocess.TimeoutExpired:
        raise CtxError(f"the session did not finish in {LIVE_TIMEOUT} s") from None
    result, hook_outputs = None, []
    for line in r.stdout.splitlines():
        try:
            message = json.loads(line)
        except ValueError:
            continue
        if not isinstance(message, dict):
            continue
        if message.get("type") == "result":
            result = message
        elif message.get("subtype") == "hook_response" and message.get("hook_event") == "SessionStart":
            hook_outputs.append(str(message.get("stdout") or ""))
    if result is None:
        said = r.stderr.strip().splitlines()
        raise CtxError(f"claude exited {r.returncode}: {said[-1] if said else 'with no result'}")
    return result, hook_outputs


def wiring_denial(denial, root: Path) -> bool:
    """Whether a permission denial (an item of a session's `permission_denials`) is one the
    wiring exists to prevent: a Read, Edit or Write of a path inside the home at `root`, but
    for an Edit or Write in its `install.NO_EDIT` directories, which install denies on purpose;
    or a Bash line whose every command is a `ctx` call. A line with any other command in it is
    one the model wrote itself, which may be denied. The live test suite judges by this too."""
    if not isinstance(denial, dict) or not isinstance(denial.get("tool_input"), dict):
        return False
    name, given = denial.get("tool_name"), denial["tool_input"]
    path = given.get("file_path")
    if name in ("Read", "Edit", "Write") and isinstance(path, str):
        home, real = Path(root).resolve(), Path(os.path.realpath(path))
        if name != "Read" and any(home / d == real or home / d in real.parents
                                  for d in install.NO_EDIT):
            return False
        return home in real.parents
    command = given.get("command")
    return name == "Bash" and isinstance(command, str) and only_ctx(command)


def only_ctx(command: str) -> bool:
    """Whether every command in a shell line is a `ctx` call: the line split on SHELL_SEPARATORS
    and line breaks, quotes respected. A line that cannot be split (an open quote) is not."""
    commands = []
    try:
        for line in command.splitlines():
            lexer = shlex.shlex(line, posix=True, punctuation_chars=True)
            lexer.whitespace_split = True
            words = []
            for token in lexer:
                if token in SHELL_SEPARATORS:
                    commands.append(words)
                    words = []
                else:
                    words.append(token)
            commands.append(words)
    except ValueError:
        return False
    commands = [words for words in commands if words]
    return bool(commands) and all(words[0] == "ctx" for words in commands)


def _denied(denial) -> str:
    """A permission denial as `Tool(what)`: the command or file it was for, when it names one."""
    if not isinstance(denial, dict):
        return str(denial)
    given = denial.get("tool_input")
    given = given if isinstance(given, dict) else {}
    what = given.get("command") or given.get("file_path")
    return f"{denial.get('tool_name')}({what})" if what else str(denial.get("tool_name"))


def _permissions(settings: dict) -> dict:
    value = settings.get("permissions")
    return value if isinstance(value, dict) else {}


def _same(a: Path, b: Path) -> bool:
    """Whether `a` and `b` are one file or directory on disk (so case and symlinks do not
    matter); for a path that does not exist, whether they resolve to the same spelling."""
    try:
        return os.path.samefile(a, b)
    except OSError:
        return os.path.realpath(a) == os.path.realpath(b)


CHECKS = (
    ("python", _python),
    ("git", _git),
    ("herdr", _program("herdr")),
    ("claude", _program("claude")),
    ("link", _link),
    ("settings", _settings),
    ("pre-commit", _precommit),
    ("repos-root", _repos_root),
    ("worktrees-root", _worktrees_root),
    ("lint", _lint),
    ("hook-log", _hook_log),
    ("remote", _remote),
    ("location", _location),
)
