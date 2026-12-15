"""`ctx lint`: the home's checks, each an executable rule.

Plain `ctx lint` judges the working tree: every rule not marked staged-only, over every file.
`ctx lint --staged`, which the pre-commit hook runs, judges the commit instead:
- content comes from the index git gives the hook (for `git commit --only`, its temporary
  index) and from HEAD, never from the working tree;
- the staged-only rules run too;
- a finding is reported only if it concerns a path the commit changes, so a file broken on
  disk but left out of the commit blocks nothing.

A rule yields `(path, message)` for each problem it finds and `run` tags it with the rule's id.
A file a rule cannot read or parse is a finding, never a crash. Lint takes no lock: it runs
inside commits made under the home's lock.
"""

import re
from datetime import date
from pathlib import Path
from typing import NamedTuple, Optional

from ctxlib import frontmatter, gitio, index, labels, log, notes, threads
from ctxlib.errors import CtxError
from ctxlib.home import DEFAULTS, config_problems, parse_config


class Finding(NamedTuple):
    rule: str
    path: str           # relative to the home, `/`-separated
    message: str


class Doc(NamedTuple):
    """A file with frontmatter, as lint read it."""
    path: Path
    text: Optional[str]         # None when it cannot be read
    meta: Optional[dict]        # None when it cannot be read or parsed, or has no frontmatter
    problem: str                # why meta is None; "" otherwise


class Change(NamedTuple):
    """A path the commit adds (A), changes (M, T) or deletes (D), with its blob ids before
    and after; None where there is none."""
    status: str
    path: str
    old: Optional[str]
    new: Optional[str]


BASES = ("observed", "read", "told", "inferred")
NOTE_REQUIRED = ("title", "summary", "basis", "source", "created", "confirmed")
THREAD_KEYS = ("thread", "ticket", "status", "repos", "domains", "kind", "created", "closed")
DATE_KEYS = ("created", "confirmed", "closed")
DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
SHA_RE = re.compile(r"[0-9a-f]{40}")
DIR_RE = re.compile(r"([0-9]{2})-([0-9]{2})-([0-9]{2})-(.*)")
LOG_PATH_RE = re.compile(r"(threads|closed)/([^/]+)/LOG\.md")
CAP_KEYS = ("note_max_lines", "thread_max_lines", "contract_max_lines", "file_max_bytes")
SECRETS = (
    ("an AWS access key", re.compile(rb"AKIA[0-9A-Z]{16}")),
    ("a private key", re.compile(rb"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("a GitHub token", re.compile(rb"ghp_[A-Za-z0-9]{36}")),
    ("a Slack token", re.compile(rb"xox[baprs]-[A-Za-z0-9-]{10,}")),
    ("a password, secret, token or API key",
     re.compile(rb"(?i)(api[_-]?key|secret|token|password)\s*[:=]\s*['\"]?[A-Za-z0-9/+_-]{16,}")),
)


def run(home, staged: bool = False) -> list:
    """Every finding, rule by rule in RULES order. `staged` judges the commit (see above)."""
    scan = Scan(home, staged)
    if staged and not scan.changes:
        return []
    return [Finding(rule, scan.rel(path), message)
            for rule, check, staged_only in RULES if staged or not staged_only
            for path, message in check(scan)]


class _WorkingTree:
    """The files on disk."""

    def read(self, path: Path) -> bytes:
        return path.read_bytes()

    def is_file(self, path: Path) -> bool:
        return path.is_file()

    def files(self, folder: Path) -> list:
        return sorted(p for p in folder.iterdir() if p.is_file()) if folder.is_dir() else []

    def dirs(self, folder: Path) -> list:
        return sorted(p for p in folder.iterdir() if p.is_dir()) if folder.is_dir() else []


class _Index:
    """The files of the index the commit is made from. Blobs are fetched in batches and kept."""

    def __init__(self, root: Path):
        self.root = root
        self._entries = None
        self._blobs = {}                # blob id -> bytes, or None when git has no such blob

    def entries(self) -> dict:
        """`{path: blob id}` for each file at stage 0 (`git ls-files -s`); submodules left out."""
        if self._entries is None:
            self._entries = {}
            for record in gitio.git(self.root, "ls-files", "-s", "-z").split("\0"):
                meta, tab, path = record.partition("\t")
                fields = meta.split()           # mode, blob id, stage
                if tab and len(fields) == 3 and fields[2] == "0" and fields[0] != "160000":
                    self._entries[path] = fields[1]
        return self._entries

    def fetch(self, oids) -> None:
        """Read the blobs not read yet, in one `git cat-file --batch`."""
        missing = [oid for oid in dict.fromkeys(oids) if oid and oid not in self._blobs]
        found = gitio.cat_file(self.root, missing)
        for oid in missing:
            self._blobs[oid] = found.get(oid)

    def blob(self, oid: Optional[str]) -> Optional[bytes]:
        if oid is None:
            return None
        self.fetch([oid])
        return self._blobs[oid]

    def oid(self, rel: str) -> Optional[str]:
        return self.entries().get(rel)

    def read(self, path: Path) -> bytes:
        rel = path.relative_to(self.root).as_posix()
        data = self.blob(self.oid(rel))
        if data is None:
            raise FileNotFoundError(rel)
        return data

    def is_file(self, path: Path) -> bool:
        return self.oid(path.relative_to(self.root).as_posix()) is not None

    def files(self, folder: Path) -> list:
        prefix = folder.relative_to(self.root).as_posix() + "/"
        return sorted(self.root / rel for rel in self.entries()
                      if rel.startswith(prefix) and "/" not in rel[len(prefix):])

    def dirs(self, folder: Path) -> list:
        prefix = folder.relative_to(self.root).as_posix() + "/"
        return sorted({folder / rel[len(prefix):].split("/", 1)[0] for rel in self.entries()
                       if rel.startswith(prefix) and "/" in rel[len(prefix):]})


class Scan:
    """The home as the rules see it: the working tree, or under --staged the commit.
    Each file and each git answer is read once."""

    def __init__(self, home, staged: bool = False):
        self.home = home
        self.staged = staged
        self.disk = _WorkingTree()
        self.view = _Index(home.root) if staged else self.disk
        self._texts, self._docs, self._memo = {}, {}, {}
        self.head, self.changes, self.sizes = True, [], {}
        self.touched = self.changed_threads = frozenset()
        if staged:
            self._read_commit()

    def _read_commit(self) -> None:
        root = self.home.root
        self.head = bool(gitio.git(root, "rev-parse", "--verify", "-q", "HEAD", check=False).strip())
        if self.head:
            self.changes = _parse_raw_diff(gitio.git(root, "diff", "--cached", "--raw", "-z", "--no-renames",
                                                     "--no-abbrev", "HEAD"))
        else:                           # the first commit: every staged file is new
            self.changes = [Change("A", rel, None, oid) for rel, oid in self.view.entries().items()]
        self.touched = frozenset(c.path for c in self.changes)
        self.changed_threads = frozenset("/".join(c.path.split("/")[:2]) for c in self.changes
                                         if c.new and c.path.split("/")[0] in ("threads", "closed")
                                         and c.path.count("/") >= 2)
        if self.changes:
            self.sizes = gitio.cat_file(root, [c.new for c in self.changes if c.new], sizes_only=True)
            self._prefetch()

    def _prefetch(self) -> None:
        """Every blob the rules may read for this commit, in one `git cat-file --batch`. A changed
        file over the default byte cap is left out; a rule that needs it after all reads it then."""
        entries = self.view.entries()
        want = [c.new for c in self.changes]
        if self.knowledge_touched():    # index-stale and alias-collision read the whole library
            want += [oid for rel, oid in entries.items() if rel.startswith("knowledge/") and rel.endswith(".md")]
        want += [entries.get("archive.md"), entries.get("config.json")]
        for c in self.changes:
            m = LOG_PATH_RE.fullmatch(c.path)
            if m or c.path == "archive.md":
                want.append(c.old)
            if m and c.new is None:
                want.append(entries.get(_other_side(m)))
        limit = DEFAULTS["file_max_bytes"]
        self.view.fetch([oid for oid in want if oid and self.sizes.get(oid, 0) <= limit])

    # What a finding may be about.

    def rel(self, path) -> str:
        return path if isinstance(path, str) else path.relative_to(self.home.root).as_posix()

    def concerns(self, path) -> bool:
        """Whether a finding about `path` is reported: always by plain lint; under --staged only
        when the commit adds, changes or deletes that path."""
        return not self.staged or self.rel(path) in self.touched

    def concerns_thread(self, d: Path) -> bool:
        """Whether a finding about thread directory `d` is reported: under --staged only when the
        commit adds or changes a file in it."""
        return not self.staged or self.rel(d) in self.changed_threads

    def knowledge_touched(self) -> bool:
        return not self.staged or any(p.startswith("knowledge/") for p in self.touched)

    # The files.

    def read(self, path: Path) -> tuple:
        """`(text, "")`, or `(None, why)`."""
        if path not in self._texts:
            self._texts[path] = _read(self.view, path)
        return self._texts[path]

    def text(self, path: Path) -> Optional[str]:
        return self.read(path)[0]

    def doc(self, path: Path) -> Doc:
        if path not in self._docs:
            self._docs[path] = _load(path, *self.read(path))
        return self._docs[path]

    def note_paths(self) -> list:
        return self._once("notes", lambda: [p for p in self.view.files(self.home.notes) if p.name.endswith(".md")])

    def page_paths(self) -> list:
        """`(type, path)` of every entry page, as `labels.all_labels` finds them."""
        return self._once("pages", lambda: [
            (type_, p) for type_, dirname in labels.TYPES.items()
            for p in self.view.files(self.home.knowledge / dirname)
            if p.name.endswith(".md") and labels.NAME_RE.fullmatch(p.stem)])

    def label_infos(self) -> list:
        return self._once("labels", lambda: [labels.page_info(type_, p, self.doc(p).meta or {})
                                             for type_, p in self.page_paths()])

    def thread_dirs(self) -> list:
        """`(where, directory)` for every directory in threads/ and closed/, valid name or not."""
        return self._once("threads", lambda: [
            (where, d) for where, parent in (("threads", self.home.threads), ("closed", self.home.closed))
            for d in self.view.dirs(parent)])

    def thread_named(self, dated: str) -> Optional[Path]:
        """The directory in threads/ or closed/ named `dated`, ignoring letter case, as thread
        names are compared (threads/ first, should both have it); None when there is none."""
        dirs = self._once("thread_names", lambda: {d.name.lower(): d for _, d in reversed(self.thread_dirs())})
        return dirs.get(dated.lower())

    def archived(self, dated: str) -> bool:
        """Whether archive.md has a receipt for `dated`, ignoring letter case. An archive.md that
        cannot be read has none; thread-name reports it."""
        names = self._once("archived", lambda: threads.receipt_names(self.text(self.home.root / "archive.md") or ""))
        return dated.lower() in names

    def config(self) -> tuple:
        """`(cfg, source, problems)`: the defaults, then config.json (the commit's, under
        --staged), then this machine's config.local.json, never committed; `source` is the file
        each key that is not a default came from; `problems` are `(file, why)` for a file that
        could not be read or parsed, which is then ignored."""
        return self._once("config", self._read_config)

    def caps(self) -> tuple:
        """`(caps, problems)`: the size caps from the config (see `config`), with a default
        wherever they fail, and what is wrong with the config files or the caps."""
        return self._once("caps", self._read_caps)

    def _read_config(self) -> tuple:
        cfg, source, problems = dict(DEFAULTS), {}, []
        for name, view in (("config.json", self.view), ("config.local.json", self.disk)):
            path = self.home.root / name
            text, problem = self.read(path) if view is self.view else _read(view, path)
            if text is None:
                if problem != "missing":
                    problems.append((path, problem))
                continue
            try:
                data = parse_config(name, text)
            except CtxError as e:
                problems.append((path, f"{e}; ignoring it"))
                continue
            cfg.update(data)
            source.update(dict.fromkeys(data, path))
        return cfg, source, problems

    def _read_caps(self) -> tuple:
        cfg, source, problems = self.config()
        problems, caps = list(problems), {}
        for key in CAP_KEYS:
            value = cfg[key]
            if isinstance(value, bool) or not isinstance(value, int):
                problems.append((source[key], f"{key} is not a whole number; using {DEFAULTS[key]}"))
                value = DEFAULTS[key]
            caps[key] = value
        return caps, problems

    def _once(self, key, make):
        if key not in self._memo:
            self._memo[key] = make()
        return self._memo[key]


# The rules. Each skips what its run is not concerned with before reading it.

def note_frontmatter(scan):
    for path in scan.note_paths():
        if not scan.concerns(path):
            continue
        doc = scan.doc(path)
        if doc.meta is None:
            yield path, doc.problem
            continue
        for key in NOTE_REQUIRED:
            if not doc.meta.get(key):
                yield path, f"lacks {key}"
        basis = doc.meta.get("basis")
        if basis and basis not in BASES:
            yield path, f"basis is '{_shown(basis)}'; use observed, read, told or inferred"
        if not any(labels.as_list(doc.meta.get(key)) for key in labels.TYPES.values()):
            yield path, "has no label in repos, domains or kinds"


def label_missing(scan):
    known = {(type_, p.stem) for type_, p in scan.page_paths()}
    named = [(p, labels.TYPES) for p in scan.note_paths()] + \
            [(d / "THREAD.md", labels.THREAD_KEYS) for _, d in scan.thread_dirs()]
    for path, keys in named:
        if not scan.concerns(path):
            continue
        meta = scan.doc(path).meta
        if meta is None:
            continue
        for type_, key in keys.items():
            for name in labels.as_list(meta.get(key)):
                if (type_, name) not in known:
                    yield path, f"names {type_}:{name}, which has no entry page"


def note_source(scan):
    """`source` names a thread in threads/, closed/ or archive.md. A note without one is
    note-frontmatter's."""
    for path in scan.note_paths():
        if not scan.concerns(path):
            continue
        meta = scan.doc(path).meta
        source = meta.get("source") if meta is not None else None
        if not source:
            continue
        if not isinstance(source, str) or (scan.thread_named(source) is None and not scan.archived(source)):
            yield path, f"source '{_shown(source)}' is not a thread in threads/, closed/ or archive.md"


def citation(scan):
    """Each `thread:<dated>/keep/<file>` in a note names a file kept by an open or closed thread,
    or a thread in archive.md, whose files are no longer here. Code citations are not checked:
    the repo may not be on this machine."""
    for path in scan.note_paths():
        if not scan.concerns(path):
            continue
        text = scan.text(path)
        if text is None:
            continue
        for dated, file in dict.fromkeys(notes.thread_citations(text)):
            d = scan.thread_named(dated)
            if d is not None:
                if not _kept(scan, d, file):
                    yield path, f"cites thread:{dated}/keep/{file}, which does not exist"
            elif not scan.archived(dated):
                yield path, f"cites thread:{dated}, which is not a thread here"


def entry_frontmatter(scan):
    for _, path in scan.page_paths():
        if not scan.concerns(path):
            continue
        doc = scan.doc(path)
        if doc.meta is None:
            yield path, doc.problem
        elif not doc.meta.get("description"):
            yield path, "lacks description"
        if doc.text is None:
            continue
        start = doc.text.find(index.NOTES_START)
        if start < 0:
            yield path, f"lacks {index.NOTES_START}"
        elif doc.text.find(index.NOTES_END, start + len(index.NOTES_START)) < 0:
            yield path, f"lacks {index.NOTES_END}"


def alias_collision(scan):
    """Reported on the later label of a pair, in `labels.all_labels` order; under --staged only
    when the commit changes the page of either label."""
    if not any(scan.concerns(p) for _, p in scan.page_paths()):
        return
    by_name = {}
    for label in scan.label_infos():
        by_name.setdefault(labels.norm_alias(label.name), []).append(label)
    first = {}                          # normalised alias -> the first label that has it
    for label in scan.label_infos():
        own = set()
        for alias in label.aliases:
            norm = labels.norm_alias(alias)
            if norm in own:             # repeated on its own page: not a collision
                continue
            own.add(norm)
            for other in by_name.get(norm, []):
                if other.path != label.path and (scan.concerns(label.path) or scan.concerns(other.path)):
                    yield label.path, f"alias '{alias}' is the name of {_label(other)}"
            if norm not in first:
                first[norm] = label
            elif scan.concerns(label.path) or scan.concerns(first[norm].path):
                yield label.path, f"alias '{alias}' is also an alias of {_label(first[norm])}"


def date_format(scan):
    for path in [*scan.note_paths(), *(d / "THREAD.md" for _, d in scan.thread_dirs())]:
        if not scan.concerns(path):
            continue
        meta = scan.doc(path).meta
        if meta is None:
            continue
        for key in DATE_KEYS:
            if key in meta and not _is_date(meta[key]):
                yield path, f"{key} is '{_shown(meta[key])}', not YYYY-MM-DD"


def index_stale(scan):
    """Under --staged, only when the commit changes something under knowledge/."""
    if not scan.knowledge_touched():
        return
    notes = [(p, scan.doc(p).meta) for p in scan.note_paths() if scan.doc(p).meta is not None]
    for path in sorted(index.changes(scan.home, scan.label_infos(), notes, scan.text)):
        yield path, "out of date; run ctx index"


def thread_frontmatter(scan):
    for _, d in scan.thread_dirs():
        path = d / "THREAD.md"
        if not scan.concerns(path):
            continue
        doc = scan.doc(path)
        if doc.meta is None:
            yield path, doc.problem
            continue
        for key in THREAD_KEYS:
            if key not in doc.meta:
                yield path, f"lacks {key}"


def thread_location(scan):
    for where, d in scan.thread_dirs():
        path = d / "THREAD.md"
        if not scan.concerns(path):
            continue
        meta = scan.doc(path).meta
        if meta is None:
            continue
        want = "open" if where == "threads" else "closed"
        if "status" in meta and meta["status"] != want:
            yield path, f"status is '{_shown(meta['status'])}' in {where}/; expected {want}"
        if "thread" in meta and meta["thread"] != d.name:
            yield path, f"thread is '{_shown(meta['thread'])}', not the directory name {d.name}"


def thread_name(scan):
    """Under --staged, only for findings about a thread whose files the commit adds or changes."""
    dirs = [d for _, d in scan.thread_dirs()]
    if not any(scan.concerns_thread(d) for d in dirs):
        return
    users = {}                          # typed name, lower case -> the first directory using it
    for d in dirs:
        typed = _typed_name(d.name)
        if typed is None:
            if scan.concerns_thread(d):
                yield d, "not YY-MM-DD-<name>"
        elif typed.lower() not in users:
            users[typed.lower()] = d
        elif scan.concerns_thread(d) or scan.concerns_thread(users[typed.lower()]):
            yield d, f"typed name '{typed}' is also used by {scan.rel(users[typed.lower()])}"
    archive = scan.home.root / "archive.md"
    text, problem = scan.read(archive)
    if text is None:
        if problem != "missing" and scan.concerns(archive):
            yield archive, problem
        return
    archived = threads.receipt_names(text)
    for d in dirs:
        if scan.concerns_thread(d) and _typed_name(d.name) is not None and d.name.lower() in archived:
            yield d, f"{d.name} is in archive.md"


def archive_receipt(scan):
    """Each line of archive.md is a receipt (see `lifecycle.receipt`) with two dates and a full
    sha; under plain lint only, that commit holds the thread in closed/."""
    from ctxlib.lifecycle import parse_receipt      # lifecycle imports notes, which imports this
    path = scan.home.root / "archive.md"
    if not scan.concerns(path):
        return
    text = scan.text(path)
    if text is None:                                # thread-name reports it
        return
    for n, line in enumerate(text.splitlines(), start=1):
        receipt = parse_receipt(line)
        if receipt is None:
            yield path, f"line {n} is not a receipt (seven fields separated by ' | ')"
            continue
        for field in ("created", "closed"):
            if not (receipt[field] and _is_date(receipt[field])):
                yield path, f"line {n}: {field} is not a date"
        sha = receipt["commit"]
        if not SHA_RE.fullmatch(sha):
            yield path, f"line {n}: commit is not a full sha"
        elif not scan.staged and not gitio.git(scan.home.root, "rev-parse", "--verify", "-q",
                                               f"{sha}:closed/{receipt['thread']}", check=False):
            yield path, f"line {n}: commit {sha[:7]} does not hold closed/{receipt['thread']}"


def log_header(scan):
    for _, d in scan.thread_dirs():
        path = d / "LOG.md"
        if not scan.concerns(path):
            continue
        text, problem = scan.read(path)
        if text is None:
            if problem != "missing":
                yield path, problem
            continue
        for n, line in enumerate(text.splitlines(), start=1):    # line by line, as log.last_entry reads
            if line.startswith("## ") and not log.HEADER_RE.match(line):
                yield path, f"line {n} is not '## YYYY-MM-DD HH:MM <event>'"


def log_append_only(scan):
    """(staged only) The HEAD version of each LOG.md is a prefix of the staged one, followed
    across a move between threads/ and closed/. Deleting one needs a new archive.md receipt."""
    if not scan.head:
        return
    receipts = None
    for c in scan.changes:
        m = LOG_PATH_RE.fullmatch(c.path)
        if not m or c.old is None:
            continue
        old = scan.view.blob(c.old)
        if old is None:
            continue
        if c.new is not None:
            new = scan.view.blob(c.new)
            if new is not None and not new.startswith(old):
                yield c.path, "earlier entries changed; LOG.md is append-only"
            continue
        moved = _other_side(m)
        new = scan.view.blob(scan.view.oid(moved))
        if new is not None:
            if not new.startswith(old):
                yield moved, f"earlier entries of {c.path} changed; LOG.md is append-only"
            continue
        if receipts is None:
            receipts = _new_archive_lines(scan)
        dated = m.group(2)
        if not any(line.startswith(f"{dated} |".encode("utf-8")) for line in receipts):
            yield c.path, f"deleted without an archive.md receipt for {dated}"


def config_values(scan):
    """Values of the config ctx cannot use (`home.config_problems`), named against the file
    they came from."""
    cfg, source, _ = scan.config()
    for key, message in config_problems(cfg):
        if scan.concerns(source[key]):
            yield source[key], message


def size_cap(scan):
    caps, problems = scan.caps()
    for path, message in problems:
        if scan.concerns(path):
            yield path, message
    files = [(p, "note_max_lines") for p in scan.note_paths()] + \
            [(d / "THREAD.md", "thread_max_lines") for _, d in scan.thread_dirs()] + \
            [(scan.home.root / "CLAUDE.md", "contract_max_lines")]
    for path, key in files:
        if not scan.concerns(path):
            continue
        text = scan.text(path)
        if text is not None and len(text.splitlines()) > caps[key]:
            yield path, f"{len(text.splitlines())} lines; the cap is {caps[key]}"


def staged_size_cap(scan):
    cap = scan.caps()[0]["file_max_bytes"]
    for c in scan.changes:
        size = scan.sizes.get(c.new)
        if size is not None and size > cap:
            yield c.path, f"{size} bytes staged; the cap is {cap}"


def secret(scan):
    """(staged only) Never repeats what it matched: the output may be logged."""
    cap = scan.caps()[0]["file_max_bytes"]
    for c in scan.changes:
        size = scan.sizes.get(c.new)
        if size is None or size > cap:  # deleted, not a blob, or reported by size-cap and not read
            continue
        for n, kind in find_secrets(scan.view.blob(c.new) or b""):
            yield c.path, f"line {n} looks like {kind}"


# (id, check, staged only), in the order findings are printed.
RULES = (
    ("note-frontmatter", note_frontmatter, False),
    ("label-missing", label_missing, False),
    ("note-source", note_source, False),
    ("citation", citation, False),
    ("entry-frontmatter", entry_frontmatter, False),
    ("alias-collision", alias_collision, False),
    ("date-format", date_format, False),
    ("index-stale", index_stale, False),
    ("thread-frontmatter", thread_frontmatter, False),
    ("thread-location", thread_location, False),
    ("thread-name", thread_name, False),
    ("archive-receipt", archive_receipt, False),
    ("log-header", log_header, False),
    ("log-append-only", log_append_only, True),
    ("config", config_values, False),
    ("size-cap", size_cap, False),
    ("size-cap", staged_size_cap, True),
    ("secret", secret, True),
)


def find_secrets(data: bytes) -> list:
    """`(line number, kind)` for each line where a secret-looking string starts, in line order."""
    hits = {}
    for kind, pattern in SECRETS:
        for m in pattern.finditer(data):
            hits.setdefault(data.count(b"\n", 0, m.start()) + 1, kind)
    return sorted(hits.items())


def _parse_raw_diff(out: str) -> list:
    """`Change`s from `git diff --raw -z --no-abbrev`: `:<mode> <mode> <old> <new> <status>`,
    NUL, the path, NUL. Submodules and statuses other than A, M, T, D are left out."""
    parts, changes = out.split("\0"), []
    for i in range(0, len(parts) - 1, 2):
        fields = parts[i].lstrip(":").split()
        if len(fields) != 5:
            continue
        old_mode, new_mode, old, new, status = fields
        if status[:1] in ("A", "M", "T", "D") and "160000" not in (old_mode, new_mode):
            changes.append(Change(status[:1], parts[i + 1], old.strip("0") and old or None,
                                  new.strip("0") and new or None))
    return changes


def _other_side(m) -> str:
    """The LOG.md path a move between threads/ and closed/ gives the one `m` matched."""
    return f"{'closed' if m.group(1) == 'threads' else 'threads'}/{m.group(2)}/LOG.md"


def _new_archive_lines(scan) -> set:
    """The lines the commit adds to archive.md."""
    change = next((c for c in scan.changes if c.path == "archive.md"), None)
    if change is None or change.new is None:
        return set()
    old = set((scan.view.blob(change.old) or b"").splitlines())
    return {line for line in (scan.view.blob(change.new) or b"").splitlines() if line not in old}


def _kept(scan, thread_dir: Path, file: str) -> bool:
    """Whether `keep/<file>` is a file of the thread, each part spelled in the letter case the
    thread spells it: a case-insensitive disk would find `keep/Repro.sh` for `keep/repro.sh`,
    and the commit, which lint judges under --staged, would not. A file named through `.` or
    `..`, or with an empty part, is not."""
    parts = ["keep", *file.split("/")]
    if any(part in ("", ".", "..") for part in parts):
        return False
    folder = thread_dir
    for part in parts[:-1]:
        if folder / part not in scan.view.dirs(folder):
            return False
        folder = folder / part
    return folder / parts[-1] in scan.view.files(folder)


def _typed_name(dirname: str) -> Optional[str]:
    """The typed name in a thread directory name `YY-MM-DD-<name>`; None if it is not one."""
    m = DIR_RE.fullmatch(dirname)
    if not m or not threads.NAME_RE.fullmatch(m.group(4)):
        return None
    try:
        date(2000 + int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None
    return m.group(4)


def _is_date(value) -> bool:
    """Empty, or a real date written YYYY-MM-DD."""
    if value == "":
        return True
    if not isinstance(value, str) or not DATE_RE.fullmatch(value):
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def _load(path: Path, text: Optional[str], problem: str) -> Doc:
    if text is None:
        return Doc(path, None, None, problem)
    try:
        meta, _ = frontmatter.parse(text)
    except frontmatter.FrontmatterError as e:
        return Doc(path, text, None, str(e))
    if not meta:
        return Doc(path, text, None, "no frontmatter")
    return Doc(path, text, meta, "")


def _read(view, path: Path) -> tuple:
    """`(text, "")` exactly as stored, or `(None, why)` when it cannot be read as UTF-8."""
    try:
        return view.read(path).decode("utf-8"), ""
    except FileNotFoundError:
        return None, "missing"
    except (OSError, UnicodeDecodeError) as e:
        return None, _unreadable(e)


def _unreadable(e: Exception) -> str:
    if isinstance(e, UnicodeDecodeError):
        return "cannot read: not UTF-8 text"
    return f"cannot read: {getattr(e, 'strerror', None) or e}"


def _shown(value) -> str:
    """A frontmatter value as written: a list in brackets."""
    return f"[{', '.join(value)}]" if isinstance(value, list) else str(value)


def _label(info) -> str:
    return f"{info.type}:{info.name}"
