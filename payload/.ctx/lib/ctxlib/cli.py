"""Entry point: `ctx --root <home> <command> [args]`, called by .ctx/bin/ctx."""

import argparse
import json
import sys
from pathlib import Path

from ctxlib import (brief, doctor, gitio, hooks, index, initcmd, install, labels, lifecycle, lint,
                    log, notes, report, repostate, save, status, threads, upgrade, worktree)
from ctxlib.errors import CtxError, describe
from ctxlib.home import Home

# The line a command prints when it succeeds and has nothing else to say. An agent that sees no
# output adds its own check (`; echo $?`), which a permission rule for `ctx` does not cover.
INDEX_CURRENT = "index is current"
LINT_CLEAN = "lint: clean"
DETACHED = repostate.DETACHED       # a worktree's branch when its HEAD is on none

# Frozen: these words are also the reserved thread names.
SUBCOMMANDS = ("init", "upgrade", "install", "doctor", "brief", "status", "save", "label",
               "log", "note", "index", "lint", "report", "worktree", "close", "reopen",
               "archive", "restore", "hook", "help")
HELP_FLAGS = ("-h", "--help")       # also print the usage
# `ctx help`: how to open a thread, then each built subcommand (its synopsis and what it does).
USAGE_HEAD = """\
usage: ctx <name>        open the thread <name> (letters, digits, hyphens), resume it, or offer to reopen it
       ctx               the same as ctx status
       ctx <command> ...

commands:"""
USAGE = (
    ("init <path>", "make a new home at <path>"),
    ("upgrade <home>", "replace a home's system files with this payload's"),
    ("install", "wire this home into Claude Code and link ctx onto the PATH"),
    ("doctor [--live]", "check what ctx needs on this machine and in the home"),
    ("brief", "what a session in this thread needs to know"),
    ("status", "each open thread's unsaved changes and last checkpoint"),
    ("save [--checkpoint] [--base <commit>]", "commit this thread and the library, then push the home"),
    ("label add|remove|new", "this thread's labels; new makes an entry page"),
    ('log <event> "<text>"', "add an entry to this thread's LOG.md"),
    ("note new|edit|confirm|remove|discard|base", "draft notes in this thread; a save with --base files them"),
    ("index [--check]", "rebuild the library's index and entry-page lists"),
    ("lint", "run the home's checks"),
    ("report", "what needs tidying: stale notes, duplicates, cold threads"),
    ("worktree add|list|remove", "this thread's worktree of a repo's code"),
    ("close [--check] [--base <commit>] [--keep F] [--drop F]",
     "close this thread: keep THREAD.md, LOG.md and keep/"),
    ("reopen <thread>", "bring a closed thread back and open its workspace"),
    ("archive <thread> ...", "remove closed threads, leaving a receipt in archive.md"),
    ("restore <thread>", "bring an archived thread back into closed/"),
    ("hook <name>", "what Claude Code's hooks run"),
    ("help", "print this"),
)


class ArgParser(argparse.ArgumentParser):
    """An argument parser whose usage errors are CtxErrors."""

    def error(self, message):
        command = self.prog.split(" ", 1)[-1]  # "ctx init" -> "init"; main adds "ctx: "
        raise CtxError(f"{command}: {message}")


def cmd_help(root: Path, args: list) -> int:
    """Print the usage. Needs no home and takes no lock, so it works anywhere."""
    print(USAGE_HEAD)
    width = max(len(synopsis) for synopsis, _ in USAGE)
    for synopsis, text in USAGE:
        print(f"  {synopsis:<{width}}  {text}")
    return 0


def cmd_init(root: Path, args: list) -> int:
    p = ArgParser(prog="ctx init")
    p.add_argument("path")
    p.add_argument("--repos-root")
    p.add_argument("--worktrees-root")
    a = p.parse_args(args)
    print(initcmd.init_home(root, a.path, a.repos_root, a.worktrees_root))
    return 0


def cmd_upgrade(root: Path, args: list) -> int:
    """Run with the payload's own ctx, as init is: `root` is the payload."""
    p = ArgParser(prog="ctx upgrade")
    p.add_argument("home")
    a = p.parse_args(args)
    old, new, commit = upgrade.upgrade(root, a.home)
    if commit is None:
        print(f"{a.home} is already at {new}; nothing changed")
    else:
        print(f"upgraded {a.home}: {old} -> {new} ({commit[:7]})")
    return 0


def cmd_brief(root: Path, args: list) -> int:
    """Print the brief for the working directory. Exits 0 whatever the home's state, so a
    session start never fails on it; a problem the brief cannot show is one line on stderr."""
    ArgParser(prog="ctx brief").parse_args(args)
    try:
        cwd = Path.cwd()
    except OSError:                         # the directory was removed: in no thread
        return 0
    try:
        text = brief.render(Home(root), cwd)
    except Exception as e:
        fail(describe(e))
        return 0
    print(text, end="")
    return 0


def cmd_install(root: Path, args: list) -> int:
    p = ArgParser(prog="ctx install")
    p.add_argument("--settings")
    p.add_argument("--bin-dir")
    p.add_argument("--dry-run", action="store_true")
    a = p.parse_args(args)
    home = Home.require(root)
    settings, bin_dir = install_targets(a)
    code = 0
    try:
        lines = install.install(home, settings, bin_dir, a.dry_run)
    except install.LinkRefused as e:
        lines, code = e.lines, fail(str(e))
    if not lines and not code:
        lines = ["nothing to change"]
    for line in lines:
        print(line)
    for notice in install.notices(home, bin_dir):
        print(f"ctx: {notice}", file=sys.stderr)
    return code


def install_targets(a: argparse.Namespace) -> tuple:
    """The settings file and the directory for the `ctx` link that `--settings` and `--bin-dir`
    name, else Claude Code's user settings and ~/.local/bin; both absolute."""
    settings = Path(a.settings).expanduser() if a.settings else install.default_settings()
    bin_dir = Path(a.bin_dir or install.DEFAULT_BIN_DIR).expanduser()
    return settings.absolute(), bin_dir.absolute()


def cmd_label(root: Path, args: list) -> int:
    home = Home.require(root)
    action = args[0] if args else ""
    if action == "new":
        p = ArgParser(prog="ctx label new")
        p.add_argument("label")
        p.add_argument("description")
        p.add_argument("--alias", action="append", default=[])
        a = p.parse_args(args[1:])
        with gitio.locked(home.root):
            info, notices = labels.new_label(home, a.label, a.description, a.alias)
            index.write_all(home)
            why_not = labels.commit_new(home, info)
        if why_not is not None:
            notices.append(f"{info.type}:{info.name} was made but not committed: {why_not}")
        for notice in notices:
            print(f"ctx: {notice}", file=sys.stderr)
        print(info.path.absolute())
        return 0
    if action in ("add", "remove"):
        p = ArgParser(prog=f"ctx label {action}")
        p.add_argument("label", nargs="+")
        a = p.parse_args(args[1:])
        thread = thread_here(home)
        if action == "add":
            for page in labels.add_to_thread(home, thread, a.label):
                print(page.absolute())
        else:
            print("removed " + ", ".join(labels.remove_from_thread(thread, a.label)))
        return 0
    raise CtxError("usage: ctx label new|add|remove ...")


def cmd_hook(root: Path, args: list) -> int:
    """A Claude Code hook, `ctx hook <name>` (see hooks.py). Given a hook's name, it exits 0
    whatever happens, so no session is held up by it; a problem is one line on stderr."""
    if len(args) != 1 or args[0] not in hooks.NAMES:
        raise CtxError(f"usage: ctx hook {'|'.join(hooks.NAMES)}")
    try:
        print(hooks.run(Home(root), args[0], hooks.session_dir(hooks.read_input())), end="")
    except Exception as e:
        fail(describe(e))
    return 0


def cmd_index(root: Path, args: list) -> int:
    p = ArgParser(prog="ctx index")
    p.add_argument("--check", action="store_true")
    a = p.parse_args(args)
    home = Home.require(root)
    if a.check:
        changed = sorted(index.pending(home))
    else:
        with gitio.locked(home.root):
            changed = index.write_all(home)
    for path in changed:
        print(path.relative_to(home.root).as_posix())
    if not changed:
        print(INDEX_CURRENT)
    return 1 if a.check and changed else 0


def cmd_lint(root: Path, args: list) -> int:
    p = ArgParser(prog="ctx lint")
    p.add_argument("--staged", action="store_true")
    a = p.parse_args(args)
    # No lock: the pre-commit hook runs this inside commits made under the home's lock.
    findings = lint.run(Home.require(root), staged=a.staged)
    for f in findings:
        print(f"{f.rule}: {f.path}: {f.message}")
    if not findings and not a.staged:       # the pre-commit hook's run stays silent
        print(LINT_CLEAN)
    return 1 if findings else 0


def cmd_report(root: Path, args: list) -> int:
    ArgParser(prog="ctx report").parse_args(args)
    for line in report.lines(Home.require(root)):
        print(line)
    return 0


def cmd_log(root: Path, args: list) -> int:
    # Read by hand, not by argparse, which would take text such as "--drain" for an option.
    home = Home.require(root)
    if len(args) != 2:
        raise CtxError(f'usage: ctx log <{"|".join(log.AGENT_EVENTS)}> "<text>"')
    event, text = args
    if event not in log.EVENTS:
        raise CtxError(f"unknown log event: {event}")
    if event not in log.AGENT_EVENTS:
        raise CtxError(f"{event} is written by ctx itself")
    if not text.strip():
        raise CtxError("log text is empty")
    with gitio.locked(home.root):       # ctx close moves a thread under this lock, never mid-append
        log.append(thread_here(home), event, text)
    print(f"logged {event}")
    return 0


def cmd_note(root: Path, args: list) -> int:
    """In a thread, drafts in its filing/: `new "<title>" --summary "<line>" --labels <label> ...
    --basis <basis>`, `edit <note> ...`, `confirm <note> ...`, `remove <note> ...` and
    `discard <slug> ...`. Anywhere, `base`: the home commit a capture proposal is built on, for
    `ctx save --base`, which files the drafts."""
    home = Home.require(root)
    action = args[0] if args else ""
    if action == "new":
        p = ArgParser(prog="ctx note new")
        p.add_argument("title")
        p.add_argument("--summary", required=True)
        p.add_argument("--labels", nargs="+", required=True)
        p.add_argument("--basis", required=True)
        a = p.parse_args(args[1:])
        with gitio.locked(home.root):
            path = notes.new(home, thread_here(home), a.title, a.summary, a.labels, a.basis)
        print(path.absolute())
        return 0
    if action in ("edit", "confirm", "remove", "discard"):
        p = ArgParser(prog=f"ctx note {action}")
        p.add_argument("names", nargs="+", metavar="slug" if action == "discard" else "note")
        names = p.parse_args(args[1:]).names
        with gitio.locked(home.root):           # ctx close moves a thread under this lock
            thread = thread_here(home)
            if action == "edit":
                lines = [str(path.absolute()) for path in notes.edit(home, thread, names)]
            elif action == "discard":
                lines = ["discarded " + ", ".join(notes.discard(thread, names))]
            else:
                draft = notes.confirm if action == "confirm" else notes.remove
                lines = [f"will {action} " + ", ".join(draft(home, thread, names))]
        for line in lines:
            print(line)
        return 0
    if action == "base":
        ArgParser(prog="ctx note base").parse_args(args[1:])
        print(gitio.git(home.root, "rev-parse", "--verify", "HEAD").strip())
        return 0
    raise CtxError("usage: ctx note new|edit|confirm|remove|discard|base ...")


def cmd_save(root: Path, args: list) -> int:
    p = ArgParser(prog="ctx save")
    p.add_argument("--checkpoint", action="store_true")
    p.add_argument("--no-push", action="store_true")
    p.add_argument("--base")
    a = p.parse_args(args)
    home = Home.require(root)
    thread = thread_here(home)
    base = None if a.base is None else save.base_commit(home, a.base)
    r = save.save(home, thread, checkpoint=a.checkpoint, push=not a.no_push, base=base)
    print(("nothing to save" if r.commit is None else f"saved {r.commit[:7]}") + pushed(r))
    for s in r.code:                        # ctx never pushes code; it says what is not pushed
        pushed_count = "no remote" if s.unpushed is None else f"{s.unpushed} unpushed"
        print(f"code not pushed: {s.repo} ({s.uncommitted} uncommitted, {pushed_count})")
    print_filing(r, base)
    for notice in r.notices:
        print(f"ctx: {notice}", file=sys.stderr)
    return 0


def cmd_close(root: Path, args: list) -> int:
    """`ctx close [--base <commit>] [--keep F]... [--drop F]... [--no-push]` closes the thread
    the working directory is in or whose worktree it is in; `--check` lists what a close would
    meet. Exit 1 when a refused note stops the close."""
    p = ArgParser(prog="ctx close")
    p.add_argument("--check", action="store_true")
    p.add_argument("--base")
    p.add_argument("--keep", action="append", default=[])
    p.add_argument("--drop", action="append", default=[])
    p.add_argument("--no-push", action="store_true")
    a = p.parse_args(args)
    home = Home.require(root)
    thread = thread_here(home)
    if a.check:
        for line in lifecycle.check(home, thread):
            print(line)
        return 0
    base = None if a.base is None else save.base_commit(home, a.base)
    r = lifecycle.close(home, thread, base, not a.no_push, tuple(a.keep), tuple(a.drop))
    saved = f"saved {r.commit[:7]}" + pushed(r)
    print(saved if r.refused else f"closed {r.dated}, {saved}")
    print_filing(r, base)
    if r.refused:
        return fail(f"not closed: {len(r.refused)} note(s) refused; "
                    "propose them again, then close again")
    for s in r.left:
        print(f"left in place: {s.repo}  {s.path}  {lifecycle.work(s)}")
    for notice in r.notices:
        print(f"ctx: {notice}", file=sys.stderr)
    return 0


def cmd_reopen(root: Path, args: list) -> int:
    """`ctx reopen <thread>` prints `<dated>\t<path>`, as `__open` does; the launcher then opens
    the thread's workspace."""
    if len(args) != 1:
        raise CtxError("usage: ctx reopen <thread>")
    path = lifecycle.reopen(Home.require(root), args[0])
    print(f"{path.name}\t{path.absolute()}")
    return 0


def cmd_archive(root: Path, args: list) -> int:
    """`ctx archive <thread> ...`: one line per thread, with the commit to restore it from."""
    if not args:
        raise CtxError("usage: ctx archive <thread> ...")
    for dated, commit in lifecycle.archive(Home.require(root), args):
        print(f"archived {dated}; restore commit {commit[:7]}")
    return 0


def cmd_restore(root: Path, args: list) -> int:
    if len(args) != 1:
        raise CtxError("usage: ctx restore <thread>")
    path = lifecycle.restore(Home.require(root), args[0])
    print(f"restored {path.name} to closed/")
    return 0


def pushed(r) -> str:
    """What a save's or close's first line adds about the push: `, pushed to <remote>`,
    `, not pushed: <why>`, or nothing."""
    if r.pushed_to:
        return f", pushed to {r.pushed_to}"
    return f", not pushed: {r.not_pushed}" if r.not_pushed else ""


def print_filing(r, base: str) -> None:
    """A save's or close's `filed:` line, then a `refused:` line for each note refused."""
    if r.filed:
        print("filed: " + ", ".join(r.filed))
    for note, kept in r.refused:            # the library's version stays; the draft is kept
        refusal = f"refused: {note} changed since {base[:7]}"
        print(refusal if kept is None else f"{refusal}; your draft is in {kept}")


def cmd_status(root: Path, args: list) -> int:
    ArgParser(prog="ctx status").parse_args(args)
    for line in status.lines(Home.require(root)):
        print(line)
    return 0


def cmd_worktree(root: Path, args: list) -> int:
    """`add <repo> [--branch NAME]`, `list` and `remove <repo>`, for the thread the working
    directory is in or whose worktree it is in."""
    home = Home.require(root)
    action = args[0] if args else ""
    if action == "add":
        p = ArgParser(prog="ctx worktree add")
        p.add_argument("repo")
        p.add_argument("--branch")
        a = p.parse_args(args[1:])
        added = worktree.add(home, thread_here(home), a.repo, a.branch,
                             lambda notice: print(f"ctx: {notice}", file=sys.stderr))
        print(added.path)
        print(f"branch {added.branch or DETACHED}: {added.how}")
        return 0
    if action == "list":
        ArgParser(prog="ctx worktree list").parse_args(args[1:])
        found = worktree.states(home, thread_here(home))
        for s in found:
            pushed = "no remote" if s.unpushed is None else f"{s.unpushed} unpushed"
            print(f"{s.repo}  {s.path}  {s.branch or DETACHED}  {s.head[:7]}  "
                  f"{s.uncommitted} uncommitted  {pushed}")
        if not found:
            print("no worktrees")
        return 0
    if action == "remove":
        p = ArgParser(prog="ctx worktree remove")
        p.add_argument("repo")
        a = p.parse_args(args[1:])
        removed = worktree.remove(home, thread_here(home), a.repo)
        print(f"removed {removed.path}; branch {removed.branch or DETACHED} kept")
        return 0
    raise CtxError("usage: ctx worktree add <repo> [--branch NAME] | list | remove <repo>")


def cmd_doctor(root: Path, args: list) -> int:
    """One line per check; exit 1 if any FAILs. Changes nothing. `--live` adds the check that
    runs a real session, last, once the other lines are out."""
    p = ArgParser(prog="ctx doctor")
    p.add_argument("--settings")
    p.add_argument("--bin-dir")
    p.add_argument("--live", action="store_true")
    a = p.parse_args(args)
    home = Home.require(root)
    results = doctor.run(home, *install_targets(a))
    for result in results:
        print(result.line())
    if a.live:
        sys.stdout.flush()
        results.append(doctor.live(home))
        print(results[-1].line())
    return 1 if any(r.level == doctor.FAIL for r in results) else 0


def cmd_open(root: Path, args: list) -> int:
    """Print `<dated>\t<path>` of the thread opened; for a closed one, exit 3 and print
    `<dated>\t<closed date>`, so the launcher can offer to reopen it."""
    if len(args) != 1:
        raise CtxError("usage: ctx __open <name>")
    try:
        dated, path, _ = threads.open_thread(Home.require(root), args[0])
    except threads.Closed as e:
        print(f"{e.dated}\t{e.closed_on}")
        return 3
    print(f"{dated}\t{path.absolute()}")
    return 0


def cmd_is_subcommand(root: Path, args: list) -> int:
    if len(args) != 1:
        raise CtxError("usage: ctx __is-subcommand <word>")
    return 0 if args[0] in SUBCOMMANDS else 1


def cmd_workspace_ids(root: Path, args: list) -> int:
    """Read `herdr workspace list` JSON on stdin; print the id of each workspace labelled args[0]."""
    if len(args) != 1:
        raise CtxError("usage: ctx __workspace-ids <label>")
    try:
        workspaces = json.load(sys.stdin)["result"]["workspaces"]
    except (ValueError, LookupError, TypeError):
        workspaces = None
    if not isinstance(workspaces, list) or \
            not all(isinstance(w, dict) and "workspace_id" in w for w in workspaces):
        raise CtxError("herdr workspace list printed something other than a list of workspaces")
    for w in workspaces:
        if w.get("label") == args[0]:
            print(w["workspace_id"])
    return 0


COMMANDS = {
    "archive": cmd_archive,
    "brief": cmd_brief,
    "close": cmd_close,
    "doctor": cmd_doctor,
    "help": cmd_help,
    "hook": cmd_hook,
    "index": cmd_index,
    "init": cmd_init,
    "install": cmd_install,
    "label": cmd_label,
    "lint": cmd_lint,
    "log": cmd_log,
    "note": cmd_note,
    "reopen": cmd_reopen,
    "report": cmd_report,
    "restore": cmd_restore,
    "save": cmd_save,
    "status": cmd_status,
    "upgrade": cmd_upgrade,
    "worktree": cmd_worktree,
}
HIDDEN = {
    "__is-subcommand": cmd_is_subcommand,
    "__open": cmd_open,
    "__workspace-ids": cmd_workspace_ids,
}


def thread_here(home: Home) -> Path:
    """The open thread the working directory is in, or whose worktree it is in."""
    try:
        cwd = Path.cwd()
    except OSError:                         # the directory was removed
        cwd = None
    thread = home.thread_for(cwd) if cwd is not None else None
    if thread is None:
        raise CtxError("not inside a thread")
    return thread


def main(argv: list) -> int:
    try:
        if len(argv) < 2 or argv[0] != "--root":
            raise CtxError("run ctx through its launcher, .ctx/bin/ctx")
        root, args = Path(argv[1]), list(argv[2:]) or ["status"]
        word = "help" if args[0] in HELP_FLAGS else args[0]
        handler = COMMANDS.get(word) or HIDDEN.get(word)
        if handler is not None:
            return handler(root, args[1:])
        raise CtxError(f"unknown command: {word}")
    except CtxError as e:
        return fail(str(e))
    except KeyboardInterrupt:  # Ctrl-C: the shell's usual status, no traceback
        return 130
    except Exception as e:  # no traceback reaches the user
        return fail(describe(e))


def fail(message: str) -> int:
    print("ctx: " + " ".join(message.splitlines()), file=sys.stderr)
    return 1
