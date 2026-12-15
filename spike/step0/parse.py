#!/usr/bin/env python3
"""Throwaway: summarises a claude -p stream-json file. Usage: parse.py <file>"""
import json, sys
tools, denied, hooks, result = [], [], [], None
for line in open(sys.argv[1]):
    line = line.strip()
    if not line.startswith("{"): continue
    try: m = json.loads(line)
    except ValueError: continue
    t = m.get("type")
    if t == "assistant":
        for c in m.get("message", {}).get("content", []):
            if c.get("type") == "tool_use":
                tools.append((c["name"], json.dumps(c.get("input"))[:160]))
    elif t == "system":
        st = m.get("subtype", "")
        if "hook" in st: hooks.append((st, m.get("hook_event") or m.get("hook_name") or ""))
        if "denied" in st: denied.append(m)
    elif t == "result":
        result = m
print("TOOLS", tools)
print("HOOK EVENTS", sorted(set(hooks)))
print("DENIED (stream)", len(denied))
if result:
    print("DENIALS (result)", result.get("permission_denials"))
    print("SESSION", result.get("session_id"), "COST", result.get("total_cost_usd"), "TURNS", result.get("num_turns"))
    print("RESULT", result.get("result"))
