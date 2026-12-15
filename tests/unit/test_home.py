import json
import os
import re
from datetime import date, datetime
from pathlib import Path

import pytest

from ctxlib import clock
from ctxlib.errors import CtxError
from ctxlib.home import Home


def test_require_refuses_a_directory_without_threads(tmp_path):
    with pytest.raises(CtxError, match="^" + re.escape(f"not a ctx home: {tmp_path}") + "$"):
        Home.require(tmp_path)


def test_paths(home):
    h = Home.require(home.root)
    assert (h.threads, h.closed, h.knowledge, h.notes, h.templates) == (
        home.root / "threads", home.root / "closed", home.root / "knowledge",
        home.root / "knowledge/notes", home.root / ".ctx/templates")


def test_config_layers_defaults_file_and_local(home):
    cfg_path = home.root / "config.json"
    cfg = json.loads(cfg_path.read_text())
    del cfg["cold_days"]
    cfg["repos_root"] = "~/src"
    cfg_path.write_text(json.dumps(cfg))
    (home.root / "config.local.json").write_text(json.dumps(
        {"stale_note_days": 30, "repo_paths": {"payments-api": "~/legacy/payments"}}))
    got = Home.require(home.root).config()
    assert got["cold_days"] == 120
    assert got["stale_note_days"] == 30
    assert got["repos_root"] == os.path.expanduser("~/src")
    assert got["repo_paths"] == {"payments-api": os.path.expanduser("~/legacy/payments")}


def test_config_that_is_not_json_is_a_ctx_error(home):
    (home.root / "config.local.json").write_text("{nope")
    with pytest.raises(CtxError, match="^config.local.json is not valid JSON"):
        Home.require(home.root).config()


def test_repo_path(home):
    (home.root / "config.local.json").write_text(json.dumps({"repo_paths": {"billing": "/opt/billing"}}))
    h = Home.require(home.root)
    assert h.repo_path("billing") == Path("/opt/billing")
    assert h.repo_path("payments-api") == home.tmp / "repos/payments-api"


def test_thread_at(home):
    h = Home.require(home.root)
    t = home.root / "threads/26-12-11-retry-queue"
    (t / "scratch/deep").mkdir(parents=True)
    assert h.thread_at(t) == t
    assert h.thread_at(t / "scratch/deep") == t
    assert h.thread_at(home.root / "threads") is None
    assert h.thread_at(home.root / "knowledge") is None
    assert h.thread_at(home.tmp) is None


def test_thread_at_finds_the_real_directory_whatever_the_case(home):
    if not (home.root / "THREADS").exists():
        pytest.skip("this file system tells case apart")
    h = Home.require(home.root)
    t = home.root / "threads/26-12-11-retry-queue"
    (t / "scratch").mkdir(parents=True)
    assert h.thread_at(home.tmp / "MY HOME/Threads/26-12-11-retry-queue/scratch") == t
    got = h.thread_at(home.root / "threads/26-12-11-Retry-Queue/Scratch")
    assert got == t and got.name == "26-12-11-retry-queue"     # Path equality is case-sensitive


def test_thread_at_follows_symlinks_and_ignores_what_is_not_there(home):
    h = Home.require(home.root)
    t = home.root / "threads/26-12-11-retry-queue"
    (t / "scratch").mkdir(parents=True)
    (home.tmp / "link").symlink_to(home.root)
    assert h.thread_at(home.tmp / "link/threads/26-12-11-retry-queue/scratch") == t
    assert h.thread_at(home.root / "threads/26-12-11-gone/scratch") is None
    assert h.thread_at(home.root / "closed/26-12-11-retry-queue") is None


def test_clock_uses_the_test_seam(monkeypatch):
    monkeypatch.setenv("CTX_TEST_NOW", "2026-12-11T16:40:00")
    assert clock.now() == datetime(2026, 12, 11, 16, 40)
    assert clock.today() == date(2026, 12, 11)
    monkeypatch.delenv("CTX_TEST_NOW")
    assert clock.now().tzinfo is None


@pytest.mark.parametrize("value", ["legacy/pay", "./pay", "", 7, None])
def test_a_repo_path_that_is_not_absolute_is_a_config_error(home, value):
    (home.root / "config.local.json").write_text(json.dumps({"repo_paths": {"ok": "~/pay", "legacy": value}}))
    with pytest.raises(CtxError, match=r"^repo_paths\.legacy must be an absolute path$"):
        Home.require(home.root).config()


@pytest.mark.parametrize("key", ["worktrees_root", "repos_root"])
@pytest.mark.parametrize("value", [5, ["/w"], None, True])
def test_a_root_that_is_not_a_string_is_a_config_error(home, key, value):
    (home.root / "config.local.json").write_text(json.dumps({key: value}))
    with pytest.raises(CtxError, match=f"^{key} must be a string$"):
        Home.require(home.root).config()


def test_sign_commits_is_off_unless_the_config_turns_it_on(home):
    assert Home.require(home.root).config()["sign_commits"] is False
    assert json.loads((home.root / "config.json").read_text())["sign_commits"] is False
    (home.root / "config.local.json").write_text('{"sign_commits": true}')
    assert Home.require(home.root).config()["sign_commits"] is True
    (home.root / "config.local.json").write_text('{"sign_commits": "no"}')
    with pytest.raises(CtxError, match="^sign_commits must be true or false$"):
        Home.require(home.root).config()


def test_the_payload_config_holds_the_defaults():
    from conftest import REPO
    from ctxlib.home import DEFAULTS
    payload = json.loads((REPO / "payload/config.json").read_text())
    assert payload == {k: v for k, v in DEFAULTS.items() if k != "repo_paths"}


@pytest.mark.parametrize("value,message", [
    (5, "branch_format must be a string"),
    ("{nmae}", "branch_format has an unknown placeholder {nmae}"),
    ("fixed", "branch_format must use {name} or {thread}")])
def test_a_branch_format_ctx_cannot_use_is_a_config_error(home, value, message):
    assert Home.require(home.root).config()["branch_format"] == "{name}"
    (home.root / "config.local.json").write_text(json.dumps({"branch_format": value}))
    with pytest.raises(CtxError) as e:
        Home.require(home.root).config()
    assert str(e.value) == message
