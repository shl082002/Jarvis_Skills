#!/bin/bash
# WO-001 (B) — one grant = one push, proved through the hook's real stdin-JSON
# interface. Uses a THROWAWAY workroom via CLAUDE_PROJECT_DIR (the hook resolves
# ROOT from it); the live workroom is never touched.
#
# Usage: bash tests/test-push-gate.sh   (from the worktree root)
set -u

WT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
HOOK="$WT/hooks/guard-push-ssh.sh"
TROOT="$WT/tests/tmp/push-gate/root"
GRANT="$TROOT/.jarvis/run/PUSH_GRANT"
PUSHLOG="$TROOT/.jarvis/run/push-log"

rm -rf "$WT/tests/tmp/push-gate"
mkdir -p "$TROOT/.jarvis/run"

fail=0
t() { # t <name> <expect: DENY-substr | SILENT> <command-payload>
  local name="$1" expect="$2" cmd="$3" out
  out=$(printf '{"tool_input":{"command":%s},"cwd":"/nonexistent"}' \
        "$(python3 -c 'import json,sys; print(json.dumps(sys.argv[1]))' "$cmd")" \
        | CLAUDE_PROJECT_DIR="$TROOT" bash "$HOOK" 2>&1)
  if [ "$expect" = "SILENT" ]; then
    if [ -z "$out" ]; then echo "  ok   $name: silent (allowed)"; else
      echo "  FAIL $name: expected silence, got: $out"; fail=1; fi
  else
    if printf '%s' "$out" | grep -q '"permissionDecision": *"deny"' \
       && printf '%s' "$out" | grep -qF "$expect"; then
      echo "  ok   $name: denied with expected message"
    else
      echo "  FAIL $name: expected deny containing [$expect], got: ${out:-<empty>}"; fail=1
    fi
  fi
  LAST_OUT="$out"
}

echo "== (B1) two pushes, grant open -> DENY before consumption =="
echo "wo-001 test grant" > "$GRANT"
t "two-push &&" "one grant covers one push" "git push origin feat-x && git push origin feat-y"
echo "  raw deny JSON: $LAST_OUT"
if [ -f "$GRANT" ]; then echo "  ok   grant NOT consumed (file still present)"
else echo "  FAIL grant was consumed by the denied command"; fail=1; fi
t "two-push ;"  "one grant covers one push" "git push origin a; git -C /tmp/x push origin b"
[ -f "$GRANT" ] || { echo "  FAIL grant consumed"; fail=1; }

echo "== (B2) one push, grant open -> silent allow, grant consumed, logged =="
t "one-push granted" "SILENT" "git push origin feat-x"
if [ ! -f "$GRANT" ]; then echo "  ok   grant consumed (file gone)"
else echo "  FAIL grant still present after granted push"; fail=1; fi
if grep -q "GRANTED" "$PUSHLOG" 2>/dev/null; then
  echo "  ok   push-log records the grant: $(tail -n1 "$PUSHLOG")"
else echo "  FAIL push-log missing GRANTED line"; fail=1; fi

echo "== (B3) regressions: prior behavior preserved =="
t "one-push no grant"  "No grant is open" "git push origin feat-x"
echo "wo-001 test grant" > "$GRANT"
t "mainline push"      "mainline" "git push origin main"
t "force push"         "Force-push" "git push --force origin feat-x"
[ -f "$GRANT" ] && echo "  ok   grant untouched by hard denials" || { echo "  FAIL grant eaten by hard denial"; fail=1; }
rm -f "$GRANT"
t "ssh"                "REMOTE SHELL REFUSED" "ssh host.example.com uptime"
t "sudo"               "sudo is hard-denied" "sudo rm -rf /x"
t "plain command"      "SILENT" "ls -la && git status"
t "grep for push word" "SILENT" "grep -rn pushState src/"

echo ""
if [ "$fail" -eq 0 ]; then echo "PASS — all push-gate assertions held."
else echo "FAIL — see above."; fi
exit "$fail"
