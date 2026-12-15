"""`ctx worktree`: a thread's own git worktree of a repo's code.

The worktree of thread `<dated>` for `repo:<repo>` is `<worktrees_root>/<dated>/<repo>`, a
linked worktree of the repo's main checkout (`Home.repo_path`), on a branch of its own. ctx
never changes the main checkout's working tree or current branch: it may clone a missing one,
fetch into it and add or remove its linked worktrees, nothing else. Git commands that reach a
network go through `gitio.net`, so they never prompt and have a time limit.
"""

import os
import re
import shutil
from pathlib import Path
from typing import Callable, NamedTuple, Optional

from ctxlib import frontmatter, gitio, labels, repostate, threads
from ctxlib.errors import CtxError
from ctxlib.home import BRANCH_PLACEHOLDERS

NOT_SET = "worktrees_root is not set in config.json"


class State(NamedTuple):
    repo: str
    path: Path
    branch: str                 # "" when detached
    head: str                   # full sha
    uncommitted: int            # lines of `git status --porcelain --untracked-files=all`
    unpushed: Optional[int]     # commits on no branch of the remote; None when there is no remote
    on_remote: bool             # whether refs/remotes/<remote>/<branch> exists


class Added(NamedTuple):
    path: Path
    branch: str
    how: str                    # how the branch came to be checked out there


class Removed(NamedTuple):
    path: Path
    branch: str


class Unreadable(CtxError):
    """A work tree git cannot read; `reason` says why, without naming the path."""

    def __init__(self, path: Path, reason: str):
        super().__init__(f"git cannot read the worktree {path}: {reason}")
        self.reason = reason


def path_for(home, dated: str, repo: str) -> Path:
    """`<worktrees_root>/<dated>/<repo>`; a CtxError when worktrees_root is not set."""
    root = _root(home)
    if root is None:
        raise CtxError(NOT_SET)
    return root / dated / repo


def paths(home, thread_dir: Path) -> list:
    """The git work trees directly under `<worktrees_root>/<dated>/`, by name: each directory
    there with a `.git` entry (one without is no work tree). `[]` when worktrees_root is unset
    or that directory is absent; a CtxError naming it when it cannot be listed."""
    root = _root(home)
    if root is None:
        return []
    folder = root / Path(thread_dir).name
    try:
        if not folder.is_dir():
            return []
        return [path for path in sorted(folder.iterdir(), key=lambda p: p.name)
                if path.is_dir() and os.path.lexists(path / ".git")]
    except OSError as e:
        raise CtxError(f"cannot read {folder}: {e.strerror or e}") from None


def states(home, thread_dir: Path) -> list:
    """The State of each of `paths(home, thread_dir)`; Unreadable for the first one git cannot
    read. Takes no lock (every git call is `--no-optional-locks`)."""
    return [state(path) for path in paths(home, thread_dir)]


def add(home, thread_dir: Path, repo: str, branch: Optional[str],
        notify: Callable[[str], None]) -> Added:
    """Make the thread's worktree of `repo:<repo>`, or find it made (see the module's doc).

    The branch is `branch`, else the one THREAD.md's Repo state records for the repo, else
    `branch_for`'s. One that exists locally is checked out; else one on the checkout's
    remote, tracking it; else a new branch, with no upstream, from the remote's freshly
    fetched default branch (with a notice when Repo state's branch was not found). A name
    from `branch_for` with no local branch but one on the remote is refused instead, after
    the fetch and before the worktree or the label is made: it may be someone else's.
    A missing main checkout is cloned from the entry page's remote first; a fetch that fails
    is a notice, not an error. The thread gains the label `repo:<repo>` if it lacks it. Each
    notice, a line for the user that is not an error, goes to `notify` as it happens.
    """
    thread_dir = Path(thread_dir)
    page = labels.page_path(home, "repo", repo)
    # The name as the page's file spells it: a case-insensitive disk finds PAYMENTS-API.md too.
    if not labels.NAME_RE.fullmatch(repo) or not page.is_file() or page.name not in os.listdir(page.parent):
        raise CtxError(f"unknown label: repo:{repo}")
    recorded = _recorded_remote(page)
    path = path_for(home, thread_dir.name, repo)
    checkout = _checkout(home, repo)
    if os.path.lexists(path):
        if not _same_repo(path, checkout):
            raise CtxError(f"{path} exists and is not a worktree of {repo}")
        _label(home, thread_dir, repo, notify)
        return Added(path, _branch(path), "worktree was already there")

    recorded_branch = "" if branch else _recorded_branch(thread_dir, repo)
    from_format = not branch and not recorded_branch
    branch = branch or recorded_branch or branch_for(home, thread_dir, repo)
    if not os.path.lexists(checkout):
        if not recorded:
            raise CtxError(f"{repo} is not on this machine and repo:{repo} records no remote to clone")
        _clone(repo, recorded, checkout)
        notify(f"cloned {recorded} into {checkout}")
    if _git_dir(checkout) is None:
        raise CtxError(f"{checkout} is not a git checkout")
    remote, url = gitio.remote_of(checkout)
    if not remote and gitio.git(checkout, "remote", check=False).split():
        raise CtxError(f"{checkout} has several remotes and none is named origin")
    url = labels.clean_remote(url)
    if recorded and url != recorded:
        has = f"remote {url}" if url else "no remote"
        raise CtxError(f"{checkout} has {has}, but repo:{repo} records {recorded}")
    if remote:
        error = gitio.net(checkout, ["fetch", "-q", remote], gitio.FETCH_TIMEOUT)
        if error is not None:
            notify(f"could not fetch {repo}: {error}; using what is here")

    if _has_ref(checkout, f"refs/heads/{branch}"):
        options, ref, how = [], branch, "checked out (it already existed)"
    elif remote and _has_ref(checkout, f"refs/remotes/{remote}/{branch}"):
        if from_format:                     # nobody named it: it may be someone else's branch
            raise CtxError(f"branch {branch} is already on {remote} and this thread has no record "
                           f"of it; ask the user, then pass --branch {branch} to work on it or "
                           "--branch with another name")
        options, ref = ["--track", "-b", branch], f"{remote}/{branch}"
        how = f"checked out from {ref}"
    else:
        # --no-track: a new branch never has the default branch as its upstream, so a bare
        # `git push` from the worktree cannot go to it.
        options, ref = ["--no-track", "-b", branch], _start(checkout, remote)
        how = f"new, from {ref}"
        if recorded_branch:
            where = remote or "this machine"
            notify(f"branch {branch} from Repo state is no longer on {where}; "
                   f"started it again from {ref}")
    path.parent.mkdir(parents=True, exist_ok=True)
    registered = _registration(checkout, path)
    if registered is not None:
        # Its folder was deleted by hand (it is not there, see above) but git still lists it,
        # and would refuse to add it again. Only this registration goes: the user's own
        # worktrees on a drive not mounted now stay listed.
        gitio.git(checkout, "worktree", "remove", "--force", "--", registered, check=False)
    # Through gitio.net: a checkout can run filters (Git LFS) that reach a network.
    error = gitio.net(checkout, ["worktree", "add", "-q", *options, "--", str(path), ref],
                      gitio.CLONE_TIMEOUT)
    if error is not None:
        raise CtxError(f"could not add the worktree: {error}")
    _label(home, thread_dir, repo, notify)
    return Added(path, branch, how)


def branch_for(home, thread_dir: Path, repo: str) -> str:
    """The branch `branch_format` from the config names for the thread's worktree of `repo`;
    a CtxError when it needs a ticket the thread lacks, or gives a name git does not accept."""
    dated = Path(thread_dir).name
    ticket = labels.as_text(threads.read_meta(thread_dir)[0].get("ticket"))
    values = dict(zip(BRANCH_PLACEHOLDERS, (threads.typed_name(dated), dated, ticket, repo)))
    fmt = home.config()["branch_format"]
    if "{ticket}" in fmt and not ticket:
        raise CtxError("branch_format uses {ticket}, but this thread has no ticket; pass --branch")
    branch = re.sub(r"\{([^{}]*)\}", lambda m: values[m.group(1)], fmt)
    if gitio.git(home.root, "check-ref-format", "--branch", branch, check=False).strip() != branch:
        raise CtxError(f"branch_format gives '{branch}', which git does not accept; pass --branch")
    return branch


def _label(home, thread_dir: Path, repo: str, notify: Callable[[str], None]) -> None:
    """Label the thread `repo:<repo>` if it lacks the label, telling `notify`. Run whether the
    worktree was made now or was already there, so an add that stopped before this step gets
    the label from the next one."""
    with gitio.locked(home.root):           # for this write only, never a clone or a fetch
        meta, _ = threads.read_meta(thread_dir)
        if repo in labels.as_list(meta.get(labels.THREAD_KEYS["repo"])):
            return
        labels.add_to_thread(home, thread_dir, [f"repo:{repo}"])
    notify(f"added label repo:{repo} to this thread")


def remove(home, thread_dir: Path, repo: str) -> Removed:
    """Remove the thread's worktree of `repo`, keeping its branch, and `<worktrees_root>/<dated>`
    once it is empty. Refused while it has uncommitted or unpushed work."""
    path = path_for(home, Path(thread_dir).name, repo)
    if not labels.NAME_RE.fullmatch(repo) or not os.path.lexists(path / ".git"):
        raise CtxError(f"no worktree for {repo} in this thread")
    found = state(path)
    if found.uncommitted > 0 or (found.unpushed or 0) > 0:
        raise CtxError(f"{repo}: {found.uncommitted} uncommitted, {found.unpushed or 0} unpushed; "
                       "not removed")
    gitio.git(_checkout(home, repo), "worktree", "remove", "--", str(path))
    try:
        path.parent.rmdir()
    except OSError:                         # not empty: other repos' worktrees are there
        pass
    return Removed(path, found.branch)


def _root(home) -> Optional[Path]:
    """worktrees_root from the config; None when it is not set."""
    value = home.config()["worktrees_root"]
    if not value:
        return None
    if not os.path.isabs(value):
        raise CtxError(f"worktrees_root must be an absolute path: {value}")
    return Path(value)


def _checkout(home, repo: str) -> Path:
    """The repo's main checkout, `Home.repo_path`; a CtxError when that is not absolute (no
    repos_root, or a relative one)."""
    path = home.repo_path(repo)
    if not path.is_absolute():
        value = home.config()["repos_root"]
        raise CtxError(f"repos_root must be an absolute path: {value}" if value
                       else "repos_root is not set in config.json")
    return path


def _recorded_branch(thread_dir: Path, repo: str) -> str:
    """The branch THREAD.md's Repo state records for `repo`; "" for none, or a detached HEAD.
    A CtxError when THREAD.md cannot be read."""
    recorded = repostate.read(threads.read_meta(thread_dir)[1]).get(repo)
    return recorded.branch if recorded else ""


def _recorded_remote(page: Path) -> str:
    """The `remote` the repo's entry page records; "" for none."""
    try:
        meta, _ = frontmatter.parse(page.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, frontmatter.FrontmatterError) as e:
        raise CtxError(f"cannot read {page}: {getattr(e, 'strerror', None) or e}") from None
    return labels.as_text(meta.get("remote")).strip()


def _clone(repo: str, url: str, checkout: Path) -> None:
    """Clone `url` into `checkout`, which does not exist. A clone stopped at its time limit
    leaves no half-made checkout behind (git removes one after any other failure itself)."""
    checkout.parent.mkdir(parents=True, exist_ok=True)
    error = gitio.net(checkout.parent, ["clone", "-q", "--", url, str(checkout)], gitio.CLONE_TIMEOUT)
    if error is None:
        return
    if error.startswith("timed out") and os.path.isdir(checkout):
        shutil.rmtree(checkout, ignore_errors=True)
    raise CtxError(f"could not clone {repo}: {error}")


def state(path: Path) -> State:
    """The State of the work tree at `path`, read with no lock taken; Unreadable, with git's
    reason in one line, when git cannot read it or a git command there fails."""
    try:
        return _read_state(path)
    except Unreadable:
        raise
    except CtxError as e:                   # `git <command> failed: <git's message>`
        raise Unreadable(path, _main_line(str(e).split(" failed: ", 1)[-1])) from None


def _read_state(path: Path) -> State:
    def git(*args, check=True) -> str:
        return gitio.git(path, "--no-optional-locks", *args, check=check)

    out = git("rev-parse", "--show-toplevel", "HEAD").splitlines()
    if len(out) != 2 or not _same(Path(out[0]), path):
        raise Unreadable(path, "it has no repository of its own")
    branch = git("symbolic-ref", "-q", "--short", "HEAD", check=False).strip()
    uncommitted = len(git("status", "--porcelain", "--untracked-files=all").splitlines())
    remote, _ = gitio.remote_of(path)
    unpushed = None
    if remote:
        unpushed = int(git("rev-list", "--count", "HEAD", "--not", f"--remotes={remote}").strip())
    on_remote = bool(remote and branch and git("rev-parse", "--verify", "-q",
                                               f"refs/remotes/{remote}/{branch}", check=False).strip())
    return State(path.name, path, branch, out[1].strip(), uncommitted, unpushed, on_remote)


def ignored(path: Path) -> list:
    """The git-ignored files and directories in the work tree at `path`, as
    `git status --porcelain --ignored` prints them (its `!!` lines). Takes no lock."""
    out = gitio.git(path, "--no-optional-locks", "status", "--porcelain", "--ignored")
    return [line[3:] for line in out.splitlines() if line.startswith("!! ")]


def _start(checkout: Path, remote: str) -> str:
    """Where a new branch starts: the remote's default branch (its HEAD, else main, else
    master), else the checkout's current branch, else its detached HEAD."""
    if remote:
        default = gitio.git(checkout, "symbolic-ref", "-q", "--short", f"refs/remotes/{remote}/HEAD",
                            check=False).strip()
        if default and _has_ref(checkout, f"refs/remotes/{default}"):
            return default
        for name in ("main", "master"):
            if _has_ref(checkout, f"refs/remotes/{remote}/{name}"):
                return f"{remote}/{name}"
    return _branch(checkout) or "HEAD"


def _branch(path: Path) -> str:
    """The branch checked out at `path`; "" when detached."""
    return gitio.git(path, "symbolic-ref", "-q", "--short", "HEAD", check=False).strip()


def _registration(checkout: Path, path: Path) -> Optional[str]:
    """`path` as git lists it among the checkout's worktrees; None when it is not listed. Git
    records a worktree by its real path, so both sides are compared that way."""
    listed = gitio.git(checkout, "worktree", "list", "--porcelain", check=False).splitlines()
    want = os.path.realpath(path)
    return next((line[len("worktree "):] for line in listed
                 if line.startswith("worktree ") and os.path.realpath(line[len("worktree "):]) == want),
                None)


def _has_ref(root: Path, ref: str) -> bool:
    return bool(gitio.git(root, "rev-parse", "--verify", "-q", ref, check=False).strip())


def _git_dir(path: Path) -> Optional[Path]:
    """The common git directory of the work tree whose top is `path`; None when `path` is not
    the top of a work tree git can read (not there, not a repository, or inside another one)."""
    out = gitio.git(path, "rev-parse", "--show-toplevel", "--git-common-dir", check=False).splitlines()
    if len(out) != 2 or not _same(Path(out[0]), path):
        return None
    return path / out[1]                    # git gives it relative to `path`, or absolute


def _same_repo(path: Path, checkout: Path) -> bool:
    """Whether `path` is the top of a work tree of the repository whose main checkout is `checkout`."""
    mine, theirs = _git_dir(path), _git_dir(checkout)
    return mine is not None and theirs is not None and _same(mine, theirs)


def _same(a: Path, b: Path) -> bool:
    try:
        return os.path.samefile(a, b)
    except OSError:
        return False


def _main_line(text: str) -> str:
    """Git's `fatal:` line if it gave one, else its first line that is not blank."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return next((line for line in lines if line.startswith("fatal: ")), lines[0] if lines else text)
