import re
from pathlib import Path

import pytest

from conftest import add, set_section
from ctxlib import repostate, threads, worktree
from ctxlib.errors import CtxError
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

def test_a_checkpoint_keeps_the_line_of_a_repo_with_no_worktree_here(wt):
    """A new laptop: Repo state records a branch pushed from elsewhere, and a checkpoint runs
    before the worktree is added again."""
    sha = wt.upstream_commit("payments-api", "src/drain.py", "DRAIN = True\n", branch="fix-drain")
    recorded = f"- payments-api | fix-drain | {sha[:12]} | 0 uncommitted | 0 unpushed | on remote"
    set_section(wt.thread, "Repo state", recorded)
    assert wt.run("save", "--checkpoint", cwd=wt.thread).returncode == 0
    assert section(wt.thread) == recorded
    r = add(wt)
    assert r.returncode == 0, r.stderr
    assert r.stdout.splitlines()[1] == "branch fix-drain: checked out from origin/fix-drain"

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


# Beyond the brief: the line, reading it back, and writing the section into any THREAD.md.

SHA = "0123456789abcdef0123456789abcdef01234567"

def state(repo="payments-api", branch="retry-queue", uncommitted=0, unpushed=0, on_remote=False):
    return worktree.State(repo, Path("/wt") / repo, branch, SHA, uncommitted, unpushed, on_remote)

def test_line_forms():
    assert repostate.line(state()) == \
        "- payments-api | retry-queue | 0123456789ab | 0 uncommitted | 0 unpushed | local only"
    assert repostate.line(state(branch="", uncommitted=2, unpushed=None)) == \
        "- payments-api | (detached) | 0123456789ab | 2 uncommitted | no remote | local only"
    assert repostate.line(state(branch="fix/a|b", unpushed=3, on_remote=True)) == \
        "- payments-api | fix/a|b | 0123456789ab | 0 uncommitted | 3 unpushed | on remote"

def test_read_gives_back_what_line_wrote_and_skips_the_rest():
    states = [state(), state("ledger", "", 2, None), state("billing", "fix/a|b", 0, 3, True)]
    body = ("## Status\n- payments-api | main | 999999999999 | 0 uncommitted | 0 unpushed | on remote\n\n"
            "## Repo state\n" + "".join(repostate.line(s) + "\n" for s in states) +
            "- broken | x\nsome words\n- other | b | nothex | 0 uncommitted | 0 unpushed | on remote\n\n"
            "## To capture\n- ignored | b | 0123456 | 0 uncommitted | 0 unpushed | on remote\n")
    assert repostate.read(body) == {
        "payments-api": repostate.Recorded("retry-queue", SHA[:12], 0, 0, False),
        "ledger": repostate.Recorded("", SHA[:12], 2, None, False),
        "billing": repostate.Recorded("fix/a|b", SHA[:12], 0, 3, True)}

def test_read_without_the_heading_is_empty():
    assert repostate.read("## Status\n- payments-api | b | 0123456789ab | 0 uncommitted | 0 unpushed | on remote\n") == {}
    assert repostate.read("## Repo state\n") == {}

def thread_file(tmp_path, body: str) -> Path:
    (tmp_path / "THREAD.md").write_bytes(("---\nthread: 26-12-11-x\n---\n" + body).encode())
    return tmp_path

def test_write_replaces_the_line_of_each_repo_given_and_keeps_the_others(tmp_path):
    old = "- payments-api | b | 0123456789ab | 0 uncommitted | 0 unpushed | on remote"
    gone = "- ledger | fix-drain | 0123456 | 1 uncommitted | 0 unpushed | on remote"     # no worktree here
    d = thread_file(tmp_path, f"## Repo state\n{old}\n{gone}\n\n\n## To capture\n")
    assert repostate.write(d, [state()]) is True
    assert (d / "THREAD.md").read_text().endswith(
        f"## Repo state\n{repostate.line(state())}\n{gone}\n\n## To capture\n")
    assert repostate.write(d, []) is False

def test_write_a_missing_heading_at_the_end(tmp_path):
    d = thread_file(tmp_path, "## Goal\nFind it.")         # no line break at the end
    assert repostate.write(d, [state()]) is True
    assert (d / "THREAD.md").read_text().endswith("## Goal\nFind it.\n\n## Repo state\n" + repostate.line(state()) + "\n")
    assert repostate.write(d, [state()]) is False

def test_write_with_no_worktrees_and_no_heading_adds_the_heading(tmp_path):
    d = thread_file(tmp_path, "## Goal\n\n")
    assert repostate.write(d, []) is True
    assert (d / "THREAD.md").read_text().endswith("## Goal\n\n## Repo state\n")
    assert repostate.write(d, []) is False

def test_write_the_last_section_of_the_file(tmp_path):
    d = thread_file(tmp_path, "## Repo state\n- payments-api | b | 0123456789ab | 0 uncommitted | 0 unpushed | on remote\n")
    assert repostate.write(d, [state()]) is True
    assert (d / "THREAD.md").read_text().endswith("## Repo state\n" + repostate.line(state()) + "\n")

def test_write_keeps_every_other_byte(tmp_path):
    body = "## Goal\r\nFind it.\r\n\r\n## Repo state\r\n\r\n## To capture\r\n- aé\r\n"
    d = thread_file(tmp_path, body)
    raw = (d / "THREAD.md").read_bytes()
    assert repostate.write(d, [state()]) is True
    new = (d / "THREAD.md").read_bytes()
    head, tail = raw.split(b"## Repo state\r\n")
    assert new == head + b"## Repo state\r\n" + (repostate.line(state()) + "\n\n").encode() + tail[2:]

def test_write_refuses_a_thread_file_it_cannot_read(tmp_path):
    (tmp_path / "THREAD.md").write_text("## Repo state\n\n## To capture\n")
    with pytest.raises(CtxError, match="has no frontmatter"):
        repostate.write(tmp_path, [state()])
    assert (tmp_path / "THREAD.md").read_text() == "## Repo state\n\n## To capture\n"


# The section ends at the next heading of any level outside a code fence.

def test_write_keeps_a_heading_of_any_level_after_the_section(tmp_path):
    for heading in ("# Notes", "### Sub", "###### Deep"):
        d = thread_file(tmp_path, f"## Repo state\n- payments-api | b | 0123456789ab | 0 uncommitted | 0 unpushed | on remote\n"
                                  f"\n{heading}\nkeep me\n")
        assert repostate.write(d, [state()]) is True
        assert (d / "THREAD.md").read_text().endswith(f"## Repo state\n{repostate.line(state())}\n\n{heading}\nkeep me\n")

def test_read_stops_at_a_heading_of_any_level(tmp_path):
    body = "## Repo state\n# Notes\n" + repostate.line(state()) + "\n"
    assert repostate.read(body) == {}

def test_a_code_fence_in_the_section_is_part_of_it(tmp_path):
    d = thread_file(tmp_path, "## Repo state\n```sh\n# not a heading\n## nor this\n```\n\n## To capture\nkeep me\n")
    assert repostate.write(d, [state()]) is True
    assert (d / "THREAD.md").read_text().endswith(f"## Repo state\n{repostate.line(state())}\n\n## To capture\nkeep me\n")

def test_a_fence_never_closed_hides_no_heading(tmp_path):
    d = thread_file(tmp_path, "## Repo state\n~~~\n\n## To capture\nkeep me\n")
    assert repostate.write(d, [state()]) is True
    assert (d / "THREAD.md").read_text().endswith(f"## Repo state\n{repostate.line(state())}\n\n## To capture\nkeep me\n")

def test_a_repo_state_heading_inside_a_fence_is_not_the_section(tmp_path):
    fenced = "## Pointers\n````md\n## Repo state\n" + repostate.line(state("ledger")) + "\n```\n````\n\n"
    d = thread_file(tmp_path, fenced + "## Repo state\n\n## To capture\n")
    assert repostate.read(threads.read_meta(d)[1]) == {}
    assert repostate.write(d, [state()]) is True
    assert (d / "THREAD.md").read_text().endswith(fenced + f"## Repo state\n{repostate.line(state())}\n\n## To capture\n")
