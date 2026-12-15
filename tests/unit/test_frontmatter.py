import re

import pytest

from ctxlib.errors import CtxError
from ctxlib.frontmatter import FrontmatterError, dump, parse

NOTE = """---
title: Retry queue drops jobs during deploy
summary: Workers are killed before ack; in-flight jobs are lost unless drain is on.
repos: [payments-api]
domains: [billing]
kinds: [incident]
basis: observed
source: 26-11-28-PAY-1432-retry-queue
tickets: [PAY-1432]
created: 2026-11-28
confirmed: 2026-12-02
---
What is true.
"""

def test_round_trip_is_identity():
    meta, body = parse(NOTE)
    assert dump(meta, body) == NOTE

def test_values():
    meta, body = parse(NOTE)
    assert meta["repos"] == ["payments-api"] and meta["basis"] == "observed"
    assert meta["summary"].endswith("unless drain is on.") and body == "What is true.\n"
    assert list(meta)[:2] == ["title", "summary"]

def test_empty_value_and_empty_list():
    meta, _ = parse("---\nkind:\nrepos: []\n---\n")
    assert meta == {"kind": "", "repos": []}

def test_value_may_contain_colon_and_unicode():
    meta, _ = parse("---\ntitle: Café: why it fails\naliases: [payments service, pay-api]\n---\n")
    assert meta["title"] == "Café: why it fails" and meta["aliases"] == ["payments service", "pay-api"]

def test_no_frontmatter():
    assert parse("just text\n") == ({}, "just text\n")

@pytest.mark.parametrize("bad", ["---\ntitle: x\n", "---\n  nested: x\n---\n", "---\nno colon here\n---\n", "---\na: [x\n---\n"])
def test_malformed_raises_with_line_number(bad):
    with pytest.raises(FrontmatterError, match=r"line \d+"):
        parse(bad)


# Beyond the brief: the exact line, the edge cases, and what dump refuses.

@pytest.mark.parametrize("bad,line", [
    ("---\ntitle: x\n", 1),                         # never closed: blame the opening line
    ("---\ntitle: x\n  nested: y\n---\n", 3),
    ("---\ntitle: x\nthread 26\n---\n", 3),
    ("---\ntitle: x\nbad key: y\n---\n", 3),
    ("---\ntitle: x\n: y\n---\n", 3),
    ("---\na: [x\n---\n", 2),
    ("---\na: [x, , y]\n---\n", 2),
    ("---\na: [x,]\n---\n", 2),
    ("---\na: [x, [y]]\n---\n", 2),
    ("---\ntitle: x\nkind: a\ntitle: y\n---\n", 4),  # duplicate key
])
def test_error_names_the_offending_line(bad, line):
    with pytest.raises(FrontmatterError, match=r"^line %d: " % line):
        parse(bad)

def test_frontmatter_error_is_a_ctx_error():
    assert issubclass(FrontmatterError, CtxError)

def test_empty_text_and_lone_fence():
    assert parse("") == ({}, "")
    with pytest.raises(FrontmatterError, match="^line 1: "):
        parse("---")

def test_list_items_are_stripped_and_blank_list_is_empty():
    meta, _ = parse("---\na: [ x ,y,  z w ]\nb: [ ]\n---\n")
    assert meta == {"a": ["x", "y", "z w"], "b": []}

def test_value_is_stripped_and_may_hold_a_url():
    meta, _ = parse("---\nremote:   git@git.example.com:acme/payments-api.git  \nk:x\n---\n")
    assert meta == {"remote": "git@git.example.com:acme/payments-api.git", "k": "x"}

def test_brackets_only_make_a_list_at_both_ends():
    meta, _ = parse("---\ntitle: see PAY-1432 [done]\n---\n")
    assert meta["title"] == "see PAY-1432 [done]"

def test_blank_lines_inside_frontmatter_are_skipped():
    meta, body = parse("---\ntitle: x\n\nkind: bug\n---\nbody\n")
    assert (meta, body) == ({"title": "x", "kind": "bug"}, "body\n")

def test_body_is_kept_exactly_including_later_fences():
    text = "---\ntitle: x\n---\n\n---\nnot: frontmatter\n---\nend"
    assert parse(text) == ({"title": "x"}, "\n---\nnot: frontmatter\n---\nend")

def test_text_starting_with_something_else_is_all_body():
    for text in ("----\ntitle: x\n----\n", "\n---\ntitle: x\n---\n", "title: x\n"):
        assert parse(text) == ({}, text)

def test_dump_writes_canonical_form():
    meta = {"thread": "26-12-11-retry-queue", "ticket": "", "repos": [], "domains": ["billing", "ledger"]}
    text = dump(meta, "# Goal\n")
    assert text == ("---\nthread: 26-12-11-retry-queue\nticket:\nrepos: []\n"
                    "domains: [billing, ledger]\n---\n# Goal\n")
    assert parse(text) == (meta, "# Goal\n")

def test_dump_of_no_keys_still_fences_the_body():
    assert dump({}, "---\nlooks: like frontmatter\n---\n") == "---\n---\n---\nlooks: like frontmatter\n---\n"
    assert parse(dump({}, "---\nx: y\n---\n")) == ({}, "---\nx: y\n---\n")

@pytest.mark.parametrize("meta,problem", [
    ({"bad key": "x"}, "key 'bad key'"),
    ({"title": "two\nlines"}, "line break"),
    ({"title": " padded"}, "whitespace"),
    ({"title": "[WIP] retry"}, "starts with ["),
    ({"aliases": ["a, b"]}, "comma"),
    ({"aliases": ["a", ""]}, "empty"),
    ({"aliases": ["[a]"]}, "bracket"),
    ({"aliases": [" a"]}, "whitespace"),
    ({"aliases": ["a\nb"]}, "line break"),
])
def test_dump_refuses_what_parse_would_not_read_back(meta, problem):
    with pytest.raises(FrontmatterError, match=re.escape(problem)):
        dump(meta, "")

@pytest.mark.parametrize("value", [3, None, ["a", 1]])
def test_dump_refuses_values_that_are_not_strings_or_lists_of_strings(value):
    with pytest.raises(TypeError):
        dump({"k": value}, "")
