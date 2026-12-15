"""Labels: the closed set of repos, domains and kinds, and the labels a thread carries.

A label `<type>:<name>` exists exactly when its entry page,
`knowledge/<TYPES[type]>/<name>.md`, does. The page holds its description,
aliases and, for a repo, the remote it is cloned from.
"""

import re
from pathlib import Path
from typing import NamedTuple, Optional

from ctxlib import frontmatter, gitio, threads
from ctxlib.errors import CtxError

# Label type -> its directory under knowledge/, which is also the key notes list it under.
TYPES = {"repo": "repos", "domain": "domains", "kind": "kinds"}
NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
# Label type -> its key in THREAD.md. A thread has one kind at most.
THREAD_KEYS = {"repo": "repos", "domain": "domains", "kind": "kind"}
# The `user:password@` part of an http(s) URL. In scp-style and ssh URLs `git@`
# is a login name, not a secret, and stays.
HTTP_USERINFO_RE = re.compile(r"^(https?://)[^/?#]*@", re.IGNORECASE)
NEW_SUBJECT = "ctx: label {label}"      # the commit of a new label's entry page


class LabelInfo(NamedTuple):
    type: str
    name: str
    description: str
    aliases: list
    remote: str
    path: Path


def parse_label(text: str) -> tuple:
    """`("repo", "payments-api")` from `repo:payments-api`."""
    type_, colon, name = text.partition(":")
    if not colon or type_ not in TYPES:
        raise CtxError(f"not a label: {text}; use repo:, domain: or kind:")
    if not NAME_RE.fullmatch(name):
        raise CtxError(f"bad label name: {text}; use letters, digits, '.', '_' and '-'")
    return type_, name


def page_path(home, type: str, name: str) -> Path:
    return home.knowledge / TYPES[type] / f"{name}.md"


def norm_alias(s: str) -> str:
    """How aliases and names are compared: lower case, whitespace runs as one space, stripped."""
    return " ".join(s.lower().split())


def all_labels(home) -> list:
    """Every label with an entry page: repos, then domains, then kinds, each by name.

    A page whose frontmatter cannot be read still makes a label, with an empty
    description and no aliases; `ctx lint` reports the page.
    """
    found = []
    for type_, dirname in TYPES.items():
        folder = home.knowledge / dirname
        if not folder.is_dir():
            continue
        for path in sorted(folder.glob("*.md")):
            if path.is_file() and NAME_RE.fullmatch(path.stem):
                found.append(_read_page(type_, path))
    return found


def new_label(home, text: str, description: str, aliases: list) -> tuple:
    """Create the entry page of a new label from the command line's values.

    `(LabelInfo, notices)`, where notices are lines for the user about the
    remote: none was found, or credentials were removed from it. Refuses a
    label that exists (in any case), a name that is another label's alias, and
    an alias that is another label's alias or name.
    """
    type_, name = parse_label(text)
    description = _description(description)
    aliases = _aliases(aliases)
    existing = all_labels(home)
    by_alias, by_name = {}, {}
    for other in existing:
        if other.type == type_ and other.name.lower() == name.lower():
            raise CtxError(f"{_label(other)} already exists")
        by_name.setdefault(norm_alias(other.name), other)
        for alias in other.aliases:
            by_alias.setdefault(norm_alias(alias), other)
    if norm_alias(name) in by_alias:
        raise CtxError(f"name '{name}' is an alias of {_label(by_alias[norm_alias(name)])}")
    for alias in map(norm_alias, aliases):
        if alias in by_alias:
            raise CtxError(f"alias '{alias}' is already used by {_label(by_alias[alias])}")
        if alias in by_name:
            raise CtxError(f"alias '{alias}' is the name of {_label(by_name[alias])}")
    notices = []
    remote = _remote(home, name) if type_ == "repo" else ""
    if type_ == "repo" and not remote:
        notices.append(f"no remote recorded for {name}")
    if clean_remote(remote) != remote:
        remote = clean_remote(remote)
        notices.append(f"credentials removed from the remote recorded for {name}")
    path = write_page(home, type_, name, description, aliases, remote)
    return LabelInfo(type_, name, description, aliases, remote, path), notices


def commit_new(home, info: LabelInfo) -> Optional[str]:
    """Commit a new label's entry page and `knowledge/INDEX.md`, nothing else, so a thread that
    carries the label can be committed on its own. None once committed; else the first line of
    why not. Call it under the home's lock, after the index is rebuilt."""
    try:
        gitio.commit(home.root, [info.path, home.knowledge / "INDEX.md"],
                     NEW_SUBJECT.format(label=_label(info)), sign=home.config()["sign_commits"])
    except (CtxError, OSError) as e:
        return str(e).strip().split("\n")[0]
    return None


def write_page(home, type_: str, name: str, description: str, aliases=(), remote: str = "") -> Path:
    """Write a new entry page from the template; never replaces a file."""
    meta, body = frontmatter.parse((home.templates / "entry.md").read_text(encoding="utf-8"))
    meta.update(description=description, aliases=list(aliases), remote=remote)
    if type_ != "repo":
        meta.pop("remote")
    text = frontmatter.dump(meta, body.replace("{type}", type_).replace("{name}", name))
    path = page_path(home, type_, name)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(path, "x", encoding="utf-8") as f:
            f.write(text)
    except FileExistsError:
        raise CtxError(f"{type_}:{name} already exists") from None
    return path


def add_to_thread(home, thread_dir: Path, texts: list) -> list:
    """Record labels in the thread's THREAD.md; the entry page of each, in the order given.

    Every label must exist and the thread keeps one kind; otherwise nothing is written.
    """
    wanted = _unique(parse_label(t) for t in texts)
    known = {(label.type, label.name) for label in all_labels(home)}
    unknown = [f"{t}:{n}" for t, n in wanted if (t, n) not in known]
    if unknown:
        raise CtxError("unknown label(s): " + ", ".join(unknown))
    meta, _ = threads.read_meta(thread_dir)
    have = _thread_labels(meta, thread_dir)
    kinds = [n for t, n in wanted if t == "kind"]
    if len(kinds) > 1:
        raise CtxError("a thread has one kind; pick one of " + ", ".join("kind:" + k for k in kinds))
    if kinds and have["kind"] and have["kind"] != kinds:
        raise CtxError(f"thread already has kind:{have['kind'][0]}")
    for t, n in wanted:
        if n not in have[t]:
            have[t].append(n)
    _write_thread_labels(thread_dir, meta, have)
    return [page_path(home, t, n) for t, n in wanted]


def remove_from_thread(thread_dir: Path, texts: list) -> list:
    """Drop labels from the thread's THREAD.md; the labels dropped, as `<type>:<name>`, in the
    order given. Each must be on the thread, or nothing is written."""
    wanted = _unique(parse_label(t) for t in texts)
    meta, _ = threads.read_meta(thread_dir)
    have = _thread_labels(meta, thread_dir)
    missing = [f"{t}:{n}" for t, n in wanted if n not in have[t]]
    if missing:
        raise CtxError("thread does not have label(s): " + ", ".join(missing))
    for t, n in wanted:
        have[t] = [x for x in have[t] if x != n]
    _write_thread_labels(thread_dir, meta, have)
    return [f"{t}:{n}" for t, n in wanted]


def as_text(value) -> str:
    """A frontmatter value read as text: a list's items joined, a missing value empty."""
    if isinstance(value, list):
        return ", ".join(value)
    return value if isinstance(value, str) else ""


def as_list(value) -> list:
    """A frontmatter value read as a list: a single value is a list of one."""
    if isinstance(value, list):
        return value
    return [value] if isinstance(value, str) and value else []


def _label(info: LabelInfo) -> str:
    return f"{info.type}:{info.name}"


def page_info(type_: str, path: Path, meta: dict) -> LabelInfo:
    """The label the entry page at `path` makes, given its frontmatter (`{}` if unreadable)."""
    return LabelInfo(type_, path.stem, as_text(meta.get("description")), as_list(meta.get("aliases")),
                     as_text(meta.get("remote")), path)


def _read_page(type_: str, path: Path) -> LabelInfo:
    try:
        meta, _ = frontmatter.parse(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, frontmatter.FrontmatterError):
        meta = {}
    return page_info(type_, path, meta)


def _one_line(what: str, text: str) -> str:
    text = text.strip()
    if not text:
        raise CtxError(f"{what} is empty")
    if len(text.splitlines()) > 1:
        raise CtxError(f"{what} must be one line")
    return text


def _description(text: str) -> str:
    text = _one_line("the description", text)
    if text.startswith("["):
        raise CtxError("the description may not start with [")
    return text


def _aliases(given: list) -> list:
    """Stripped and checked; a repeat (compared through norm_alias) is dropped."""
    out, seen = [], set()
    for alias in given:
        alias = _one_line("an alias", alias)
        if any(c in alias for c in ",[]"):
            raise CtxError(f"alias '{alias}' may not contain a comma or a bracket")
        if norm_alias(alias) not in seen:
            seen.add(norm_alias(alias))
            out.append(alias)
    return out


def clean_remote(url: str) -> str:
    """`url` without the credentials an http(s) URL can carry (`https://user:token@host/...`),
    as a repo's entry page records it."""
    return HTTP_USERINFO_RE.sub(r"\1", url, count=1)


def _remote(home, name: str) -> str:
    """The URL of the checkout's `origin`, else of its only remote, as configured; else ""."""
    path = home.repo_path(name)
    if not path.is_absolute() or not (path / ".git").exists():
        return ""
    return gitio.remote_of(path)[1]


def _unique(items) -> list:
    out = []
    for item in items:
        if item not in out:
            out.append(item)
    return out


def _thread_labels(meta: dict, thread_dir: Path) -> dict:
    """Label type -> the names THREAD.md gives; `kind` as a list of at most one."""
    path = Path(thread_dir) / "THREAD.md"
    have = {}
    for type_, key in THREAD_KEYS.items():
        if type_ == "kind":
            value = meta.get(key, "")
            if not isinstance(value, str):
                raise CtxError(f"{path}: kind must be one value, not a list")
            have[type_] = [value] if value else []
        else:
            value = meta.get(key, [])
            if not isinstance(value, list):
                raise CtxError(f"{path}: {key} must be a list, like {key}: [a, b]")
            have[type_] = list(value)
    return have


def _write_thread_labels(thread_dir: Path, meta: dict, have: dict) -> None:
    new = dict(meta)
    for type_, key in THREAD_KEYS.items():
        new[key] = (have[type_] or [""])[0] if type_ == "kind" else have[type_]
    if new != meta:
        threads.write_meta(thread_dir, new)
