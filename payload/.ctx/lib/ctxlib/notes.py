"""Notes: `knowledge/notes/<slug>.md`, and the thread citations a note's text holds.

A thread drafts its notes in its own `filing/`: `<slug>.md` is a new note or a changed copy of
one, `<slug>.remove` (empty) asks for the note's removal. `ctx save --base` files them into the
library (`file`), so no half-written note is ever in the library another thread's save commits.
"""

import os
import re
from pathlib import Path
from typing import NamedTuple, Optional

from ctxlib import clock, frontmatter, gitio, labels, lint, save, threads
from ctxlib.errors import CtxError

FILING = "filing"                           # in a thread: its drafts; made when first needed
BASE = ".base"                              # in filing/: HEAD when its first draft was written
KEPT = "scratch/{slug}.proposed.md"         # where, in the thread, a refused draft is kept
SLUG_MAX = 60
# `thread:<dated-name>/keep/<file>`; the file ends at whitespace or a closing quote, bracket or
# backtick, and trailing sentence punctuation is not part of it (see `thread_citations`).
CITATION_RE = re.compile(r"(?<![\w-])thread:([^\s/]+)/keep/([^\s)\]>\"'`]+)")
CITATION_TRAILING = ".,;:"
PLACEHOLDER_RE = re.compile(r"\{([a-z]+)\}")


class Draft(NamedTuple):
    slug: str
    path: Path
    remove: bool            # a `.remove` marker, not a `.md` draft


def slug(title: str) -> str:
    """The note's file name without `.md`: the title in lower case, each run of characters
    outside a-z and 0-9 one hyphen, no hyphen at either end, at most SLUG_MAX characters."""
    text = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return text[:SLUG_MAX].strip("-")


def drafts(thread_dir: Path) -> list:
    """A Draft for each `<slug>.md` and `<slug>.remove` in the thread's filing/, by slug, a
    draft before a marker; any other file is ignored. [] when there is no filing/."""
    try:
        names = os.listdir(Path(thread_dir) / FILING)
    except FileNotFoundError:
        return []
    found = []
    for name in names:
        stem, _, ext = name.rpartition(".")
        if stem and ext in ("md", "remove"):
            found.append(Draft(stem, Path(thread_dir) / FILING / name, ext == "remove"))
    return sorted(found, key=lambda d: (d.slug, d.remove))


def new(home, thread_dir: Path, title: str, summary: str, label_texts: list, basis: str) -> Path:
    """Draft a new note in the thread's filing/ from the template; its path. The summary is
    filled in from the start, so the draft files with no edit. `source` is the thread's dated
    name, `tickets` its ticket if it has one, `created` and `confirmed` today. Everything is
    checked before anything is written; a library note of the same name, in any letter case, is
    refused, since that is an update, and so is a draft of that name."""
    title, summary = title.strip(), summary.strip()
    if len(title.splitlines()) > 1:
        raise CtxError("title must be one line")
    name = slug(title)
    if not name:
        raise CtxError("title has no letters or digits")
    if title.startswith("["):              # it would be read back as a list
        raise CtxError("title may not start with [")
    if not summary:
        raise CtxError("summary is empty")
    if len(summary.splitlines()) > 1:
        raise CtxError("summary must be one line")
    if summary.startswith("["):
        raise CtxError("summary may not start with [")
    if basis not in lint.BASES:
        raise CtxError("basis must be observed, read, told or inferred")
    wanted = _known_labels(home, label_texts)
    meta, _ = threads.read_meta(thread_dir)
    today = clock.today().isoformat()
    text = _fill((home.templates / "note.md").read_text(encoding="utf-8"), {
        "title": title,
        "summary": summary,
        **{key: ", ".join(n for t, n in wanted if t == type_) for type_, key in labels.TYPES.items()},
        "basis": basis,
        "source": Path(thread_dir).name,
        "tickets": ", ".join(labels.as_list(meta.get("ticket"))),
        "created": today,
        "confirmed": today,
    })
    text = frontmatter.dump(*frontmatter.parse(text))      # the canonical form, as THREAD.md's
    if _entry(home, f"{name}.md") is not None:
        raise CtxError(f"{_rel(home, home.notes / f'{name}.md')} exists; update that note instead")
    path = _filing(home, thread_dir) / f"{name}.md"
    try:
        with open(path, "x", encoding="utf-8") as f:
            f.write(text)
    except FileExistsError:
        raise CtxError(f"a draft of {name} is already in {FILING}/") from None
    return path


def find(home, name: str) -> Path:
    """The note `name` names: a slug, `<slug>.md`, or a path to the file in knowledge/notes/
    (absolute, or from the working directory or the home). Spelled as the disk spells it;
    letter case counts only when two files differ in nothing else."""
    folder, sep, base = name.rpartition("/")
    file = base if base.endswith(".md") else f"{base}.md"
    found = None if sep and not _is_notes_dir(home, folder or "/") else _entry(home, file)
    if found is None:
        raise CtxError(f"no note {name}")
    return found


def edit(home, thread_dir: Path, names: list) -> list:
    """Draft each note `names` names (see `find`), once each: a copy of the library file in the
    thread's filing/, unless a draft is already there, which is left as it is; a `.remove`
    marker for it goes. The drafts' paths, in the order given. Every name is found before
    anything is written."""
    found = list(dict.fromkeys(find(home, name) for name in names))
    folder = Path(thread_dir) / FILING
    paths = []
    for note in found:
        draft = folder / note.name
        if not os.path.lexists(draft):
            _filing(home, thread_dir)
            draft.write_bytes(note.read_bytes())
        (folder / f"{note.stem}.remove").unlink(missing_ok=True)
        paths.append(draft)
    return paths


def confirm(home, thread_dir: Path, names: list) -> list:
    """Draft each note `names` names as `edit` does, with `confirmed` in the draft set to today,
    whether the draft was just made or already there; the slugs. Only this moves a note's date.
    Every name is found, and every draft or note to be copied read, before anything is written;
    one whose frontmatter does not parse, or that has none, is a CtxError
    `nothing confirmed: <file>: <reason>; <what to do>`: fix the draft's frontmatter, or for a
    library note first draft it with `edit`, then confirm it again."""
    today = clock.today().isoformat()
    folder = Path(thread_dir) / FILING
    texts = {}
    for note in dict.fromkeys(find(home, name) for name in names):
        draft = folder / note.name
        if os.path.lexists(draft):
            meta, body = _parse_note(draft, f"nothing confirmed: {FILING}/{note.name}",
                                     "fix the draft's frontmatter, then confirm it again")
        else:
            meta, body = _parse_note(note, f"nothing confirmed: {_rel(home, note)}",
                                     "draft it with ctx note edit, fix the draft's frontmatter, "
                                     "then confirm it again")
        meta["confirmed"] = today
        texts[note.name] = frontmatter.dump(meta, body)
    paths = edit(home, thread_dir, names)
    for path in paths:
        path.write_text(texts[path.name], encoding="utf-8")
    return [path.stem for path in paths]


def remove(home, thread_dir: Path, names: list) -> list:
    """Mark each note `names` names for removal, once each: an empty `<slug>.remove` in the
    thread's filing/, in place of any draft of it; the slugs. Every name is found before
    anything is written."""
    found = list(dict.fromkeys(find(home, name) for name in names))
    folder = Path(thread_dir) / FILING
    for note in found:
        _filing(home, thread_dir)
        (folder / f"{note.stem}.remove").write_bytes(b"")
        (folder / note.name).unlink(missing_ok=True)
    return [note.stem for note in found]


def discard(thread_dir: Path, names: list) -> list:
    """Delete the draft and marker of each slug from the thread's filing/, and filing/ once it is
    empty; the slugs. A slug with neither is a CtxError, with nothing deleted."""
    found = {}
    for d in drafts(thread_dir):
        found.setdefault(d.slug, []).append(d.path)
    slugs = list(dict.fromkeys(names))
    for slug in slugs:
        if slug not in found:
            raise CtxError(f"no draft of {slug} in {FILING}/")
    for slug in slugs:
        for path in found[slug]:
            path.unlink()
    if not drafts(thread_dir):
        (Path(thread_dir) / FILING / BASE).unlink(missing_ok=True)
    _drop_if_empty(Path(thread_dir) / FILING)
    return slugs


def file(home, thread_dir: Path, base: str, undo: list) -> tuple:
    """`(filed, refused)`: move the thread's drafts into the library, in `drafts` order. Called
    under the home's lock; `base` is a full sha.

    A draft whose library note was added, changed or removed since the commit `filing/.base`
    records (or `base`, when that one is not an ancestor of it; see `_since`), or which
    the library holds in another letter case, is refused: a `.md` is kept at `KEPT`, replacing
    one there, a marker is deleted; `refused` gets `(note, kept or None)`, relative to the home.
    Otherwise a `.md` is written to the library with its dates as the draft has them (`new` and
    `confirm` set `confirmed`; an edit leaves it), and a marker deletes the note; `filed` gets the
    slug. A `.md` that does not parse is a CtxError naming it.
    Each draft leaves filing/; then `.base` goes, and filing/ once it is empty.

    Before it changes, creates or deletes a file it appends `(path, bytes or None)`, the file
    as it was, to `undo`, so the caller can put everything back."""
    filed, refused = [], []
    since = _since(home, thread_dir, base)
    for d in drafts(thread_dir):
        note = home.notes / f"{d.slug}.md"
        rel = _rel(home, note)
        found = _entry(home, note.name)
        if gitio.git(home.root, "diff", "--name-only", since, "HEAD", "--", rel).strip() or \
                (found is not None and found.name != note.name):
            kept = None
            if not d.remove:
                kept = Path(thread_dir) / KEPT.format(slug=d.slug)
                _change(kept, d.path.read_bytes(), undo)
            refused.append((rel, None if kept is None else _rel(home, kept)))
        elif d.remove:
            _change(note, None, undo)
            filed.append(d.slug)
        else:
            meta, body = _parse_note(d.path, f"nothing saved: {FILING}/{d.path.name}")
            _change(note, frontmatter.dump(meta, body).encode("utf-8"), undo)
            filed.append(d.slug)
        _change(d.path, None, undo)
    _change(Path(thread_dir) / FILING / BASE, None, undo)
    _drop_if_empty(Path(thread_dir) / FILING)
    return tuple(filed), tuple(refused)


def thread_citations(text: str) -> list:
    """`(dated, file)` for each `thread:<dated-name>/keep/<file>` in `text`, in order."""
    found = []
    for m in CITATION_RE.finditer(text):
        file = m.group(2).rstrip(CITATION_TRAILING)
        if file:
            found.append((m.group(1), file))
    return found


def _known_labels(home, texts: list) -> list:
    """`(type, name)` of each label given, once each in the order given; every one must exist."""
    wanted = list(dict.fromkeys(labels.parse_label(t) for t in texts))
    known = {(label.type, label.name) for label in labels.all_labels(home)}
    unknown = [f"{t}:{n}" for t, n in wanted if (t, n) not in known]
    if unknown:
        raise CtxError("unknown label(s): " + ", ".join(unknown))
    return wanted


def _fill(template: str, values: dict) -> str:
    """The template with each `{key}` replaced in one pass, so a value is never filled again."""
    return PLACEHOLDER_RE.sub(lambda m: values.get(m.group(1), m.group(0)), template)


def _entry(home, file: str) -> Optional[Path]:
    """The file in knowledge/notes/ named `file`; else the one named so ignoring letter case."""
    try:
        names = sorted(os.listdir(home.notes))
    except OSError:
        return None
    matches = [n for n in names if n.lower() == file.lower() and (home.notes / n).is_file()]
    exact = [n for n in matches if n == file]
    return home.notes / (exact or matches)[0] if matches else None


def _is_notes_dir(home, folder: str) -> bool:
    """Whether `folder`, as given or read from the home, is knowledge/notes/."""
    for candidate in (Path(folder), home.root / folder):
        try:
            if os.path.samefile(candidate, home.notes):
                return True
        except OSError:
            continue
    return False


def _filing(home, thread_dir: Path) -> Path:
    """The thread's filing/, made if need be. When it holds no draft yet, `.base` is set to the
    home's HEAD, the library the drafts about to be written are made from."""
    folder = Path(thread_dir) / FILING
    if not drafts(thread_dir):
        folder.mkdir(exist_ok=True)
        head = gitio.git(home.root, "rev-parse", "--verify", "HEAD").strip()
        (folder / BASE).write_text(head + "\n", encoding="utf-8")
    return folder


def _since(home, thread_dir: Path, base: str) -> str:
    """The commit drafts are judged against: the one filing/.base records when it is an ancestor
    of `base` (git names their merge base as it), else `base`, also when `.base` is missing or
    unreadable."""
    try:
        recorded = (Path(thread_dir) / FILING / BASE).read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError):
        return base
    if recorded and gitio.git(home.root, "merge-base", recorded, base, check=False).strip() == recorded:
        return recorded
    return base


def _parse_note(path: Path, where: str, then: str = "") -> tuple:
    """`(meta, body)` of the note or draft at `path`; one that does not parse, or has no
    frontmatter, is a CtxError `<where>: <reason>`, followed by `; <then>` when `then` is given."""
    next_step = f"; {then}" if then else ""
    try:
        meta, body = frontmatter.parse(path.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, frontmatter.FrontmatterError) as e:
        raise CtxError(f"{where}: {e}{next_step}") from None
    if not meta:
        raise CtxError(f"{where}: no frontmatter{next_step}")
    return meta, body


def _change(path: Path, data: Optional[bytes], undo: list) -> None:
    """Record the file at `path` in `undo`, then make it hold `data`, or remove it for None."""
    undo.append((path, save._read(path)))
    save._put(path, data)


def _drop_if_empty(folder: Path) -> None:
    try:
        folder.rmdir()
    except OSError:                         # not empty, or not there
        pass


def _rel(home, path: Path) -> str:
    return path.relative_to(home.root).as_posix()
