#!/bin/bash
# Throwaway: builds the step 0 spike home under <dir>. Usage: build.sh <dir>
set -e
D="$1"; [ -n "$D" ] || { echo "usage: build.sh <dir>"; exit 1; }
rm -rf "$D"; mkdir -p "$D/home/threads/t1" "$D/home/knowledge/notes" \
  "$D/home/.claude/skills/spike-echo" "$D/home/hooks" "$D/config"
H="$D/home"
printf '# Spike home\n\nHome marker: HOME-TOKEN-7F3A\n' > "$H/CLAUDE.md"
printf '# Thread t1\n\n@THREAD.md\n' > "$H/threads/t1/CLAUDE.md"
printf '# Thread state\n\nThread marker: THREAD-TOKEN-91BC\n' > "$H/threads/t1/THREAD.md"
printf '# Note n1\n\nNote marker: NOTE-TOKEN-55D2\n' > "$H/knowledge/notes/n1.md"
cat > "$H/.claude/skills/spike-echo/SKILL.md" <<'S'
---
name: spike-echo
description: Spike check. Replies with a fixed token.
disable-model-invocation: true
---
Reply with exactly this and nothing else: SKILL-TOKEN-0A6E
S
LOG="$D/hooks.log"
for ev in session-start pre-compact session-end instructions-loaded; do
  f="$H/hooks/$ev"
  {
    echo '#!/bin/bash'
    echo "IN=\$(cat)"
    echo "echo \"$ev \$IN\" >> '$LOG'"
    [ "$ev" = session-start ] && echo 'echo "Brief marker: BRIEF-TOKEN-C418"'
    [ "$ev" = pre-compact ] && echo 'echo "Keep the string COMPACT-TOKEN-D2F7 in the summary."'
    if [ "$ev" = session-end ]; then
      echo "cd '$H' && git add -A >/dev/null 2>&1 && git commit -q -m spike-end >/dev/null 2>&1"
      echo "echo \"commit-done \$(date +%T)\" >> '$LOG'"
    fi
    echo 'exit 0'
  } > "$f"; chmod +x "$f"
done
( cd "$H" && git init -q && git add -A && git commit -q -m "spike home" )
echo "$D"
