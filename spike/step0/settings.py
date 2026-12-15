#!/usr/bin/env python3
"""Throwaway: writes the spike settings file. Usage: settings.py <spike-dir>"""
import json, sys, pathlib
d = pathlib.Path(sys.argv[1]).resolve(); h = d / "home"
def hook(name, **extra):
    return [{"hooks": [dict({"type": "command", "command": "'%s/hooks/%s'" % (h, name)}, **extra)]}]
s = {
    "permissions": {"additionalDirectories": [str(h)],
                    "allow": ["Read(/%s/**)" % h, "Edit(/%s/**)" % h]},
    "autoMemoryEnabled": False,
    "hooks": {"SessionStart": hook("session-start"), "PreCompact": hook("pre-compact"),
              "SessionEnd": hook("session-end", timeout=15),
              "InstructionsLoaded": hook("instructions-loaded")},
}
(d / "config").mkdir(exist_ok=True)
(d / "config" / "settings.json").write_text(json.dumps(s, indent=2) + "\n")
print(json.dumps(s["permissions"]))
