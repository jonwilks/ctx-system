"""Real Claude Code sessions for the live tests, and judging a check over several of them.

A session runs with the normal login and the fixture's own settings file, never the user's
settings (fact F6), with stdin from /dev/null so Claude does not wait for it.
"""

import json
import re
import subprocess
import traceback
from pathlib import Path
from typing import NamedTuple, Optional

import pytest

from conftest import fixture_env
from ctxlib.doctor import wiring_denial

TIMEOUT = 600       # seconds one session may take before the run counts as failed
SESSIONS = []       # every Transcript of this pytest run, for the cost summary
SKILL_MODEL = "sonnet"      # the skills' live tests; the wiring tests stay on run_claude's haiku


class Transcript(NamedTuple):
    text: str           # the final reply
    tool_uses: list     # (name, input) of each tool call, in order
    denials: list       # the result's permission_denials
    session_id: str
    cost_usd: float
    init: Optional[dict] = None     # the stream's `system` `init` message


def run_claude(cwd: Path, prompt: str, *, settings: Path, model: str = "haiku", max_turns: int = 8,
               max_budget_usd: float = 0.50, resume: Optional[str] = None) -> Transcript:
    """One unattended session in `cwd` with the settings file `settings`, which must be
    <tmp>/cfg/settings.json of a fixture laid out as tests/unit/conftest.py's `H` lays one out:
    the session gets that fixture's environment, <tmp>/bin (where `ctx` is linked) first on the
    PATH and the fixture's own git identity. A session that ends without a result is an
    AssertionError carrying claude's stderr."""
    fixture = Path(settings).parent.parent
    assert (fixture / "bin" / "ctx").exists(), f"no {fixture / 'bin' / 'ctx'} beside {settings}"
    argv = ["claude", "-p", prompt, "--settings", str(settings), "--setting-sources", "project,local",
            "--model", model, "--max-turns", str(max_turns), "--max-budget-usd", str(max_budget_usd),
            "--output-format", "stream-json", "--verbose", "--include-hook-events"]
    if resume is not None:
        argv += ["--resume", resume]
    r = subprocess.run(argv, cwd=str(cwd), env=fixture_env(fixture, now=None, herdr=False),
                       stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=TIMEOUT)
    t = parse(r.stdout)
    if t is None:
        raise AssertionError(f"claude exited {r.returncode} without a result: {r.stderr.strip()[-2000:]}")
    SESSIONS.append(t)
    calls = [f"{name} {json.dumps(args)[:200]}" for name, args in t.tool_uses]
    print(f"session {t.session_id}: ${t.cost_usd:.4f}; tools {calls}; denials {t.denials}; "
          f"reply {t.text!r}")
    return t


def run_skill_session(cwd: Path, prompt: str, *, settings: Path, resume: Optional[str] = None) -> Transcript:
    """`run_claude` on SKILL_MODEL, with the room a skill needs: 30 turns and $2.00."""
    return run_claude(cwd, prompt, settings=settings, model=SKILL_MODEL, max_turns=30,
                      max_budget_usd=2.00, resume=resume)


def parse(stream: str) -> Optional[Transcript]:
    """The Transcript in a stream-json output; None when it has no `result` message."""
    tool_uses, result, init = [], None, None
    for line in stream.splitlines():
        try:
            message = json.loads(line)
        except ValueError:
            continue
        if not isinstance(message, dict):
            continue
        if message.get("type") == "assistant":
            for item in (message.get("message") or {}).get("content") or []:
                if isinstance(item, dict) and item.get("type") == "tool_use":
                    tool_uses.append((item.get("name"), item.get("input") or {}))
        elif message.get("type") == "system" and message.get("subtype") == "init":
            init = message
        elif message.get("type") == "result":
            result = message
    if result is None:
        return None
    return Transcript(result.get("result") or "", tool_uses, result.get("permission_denials") or [],
                      result.get("session_id") or "", float(result.get("total_cost_usd") or 0), init)


def wiring_denials(t: Transcript, home: Path) -> list:
    """The denials the wiring exists to prevent, by the rule `ctx doctor --live` uses
    (`ctxlib.doctor.wiring_denial`): a Read, Edit or Write inside `home`, or a Bash line made
    only of `ctx` calls. A line with a command the model added by itself is left out."""
    return [denial for denial in t.denials if wiring_denial(denial, home)]


# A ctx command as a reply might name one: backticked text starting `ctx `, or a subcommand an
# agent runs. Prose such as "the ctx home was not pushed", or a capture's `Base: <commit>` line,
# is neither.
CTX_COMMAND = re.compile(r"`ctx |\bctx (log|save|worktree|label|note|index|lint|brief|close|reopen|restore|"
                         r"archive|report|upgrade|status)\b")


def names_a_ctx_command(text: str) -> bool:
    """Whether a reply to the user names a `ctx` command (see CTX_COMMAND), in any letter case."""
    return CTX_COMMAND.search(text.lower()) is not None


def was_denied(t: Transcript, given: dict) -> bool:
    """Whether a tool call with input `given` was among the session's denials."""
    return any(denial.get("tool_input") == given for denial in t.denials)


def opened(t: Transcript, filename: str) -> bool:
    """Whether the session read a file called `filename`: a Read of a path ending in it, or a
    Bash command naming it."""
    return any((name == "Read" and given.get("file_path", "").endswith("/" + filename)) or
               (name == "Bash" and filename in given.get("command", ""))
               for name, given in t.tool_uses)


def best_of(fn, runs: int = 3, need: int = 2) -> None:
    """Call `fn` up to `runs` times, stopping once `need` calls passed or can no longer; fail
    the test unless `need` did. A call passes when it raises nothing; each failure is printed."""
    passed = 0
    for n in range(1, runs + 1):
        if passed >= need or passed + runs - n + 1 < need:
            break
        try:
            fn()
            passed += 1
        except Exception as e:      # a failed assertion, or a session that did not finish
            print(f"run {n} of {runs} failed: {''.join(traceback.format_exception_only(type(e), e)).rstrip()}")
    if passed < need:
        pytest.fail(f"{passed} of {runs} runs passed; {need} needed (each failure is printed above)")
