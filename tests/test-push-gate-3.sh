#!/bin/bash
# WO-003 — push-gate hardening II, proved through the hook's real stdin-JSON
# interface. (F) the gate FAILS CLOSED: any path on which it cannot judge —
# python3 missing, the judge crashing, an unreadable payload, an empty or
# foreign verdict — is a DENY, never a silent allow; (C) backslash-newline
# line continuations are normalised before judgment, so a mainline push split
# across lines is still a mainline push; (G) GitHub mutations via `gh` are
# grant-gated like a feature push, and repo deletion is hard-denied.
# Uses a THROWAWAY workroom via CLAUDE_PROJECT_DIR and throwaway shims under
# tests/tmp — the live workroom is never touched and nothing leaves this
# machine (fixture upstreams synthesized with update-ref; no push, no gh call).
#
# Usage: bash tests/test-push-gate-3.sh   (from the worktree root)
set -u

WT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
HOOK="$WT/hooks/guard-push-ssh.sh"
BASE="$WT/tests/tmp/push-gate-3"
TROOT="$BASE/root"
GRANT="$TROOT/.jarvis/run/PUSH_GRANT"
PUSHLOG="$TROOT/.jarvis/run/push-log"

rm -rf "$BASE"
mkdir -p "$TROOT/.jarvis/run"

fail=0
LAST_OUT=""; LAST_RC=0
j() { python3 -c 'import json,sys; print(json.dumps(sys.argv[1]))' "$1"; }
judge() { # judge <name> <expect: DENY-substr | SILENT> <out> <rc>
  local name="$1" expect="$2" out="$3" rc="$4"
  LAST_OUT="$out"; LAST_RC="$rc"
  if [ "$expect" = "SILENT" ]; then
    if [ -z "$out" ] && [ "$rc" -eq 0 ]; then echo "  ok   $name: silent (allowed), exit $rc"; else
      echo "  FAIL $name: expected silence + exit 0, got exit $rc: ${out:-<empty>}"; fail=1; fi
  else
    if printf '%s' "$out" | grep -q '"permissionDecision": *"deny"' \
       && printf '%s' "$out" | grep -qF "$expect"; then
      echo "  ok   $name: denied with expected message (exit $rc)"
    else
      echo "  FAIL $name: expected deny containing [$expect], got exit $rc: ${out:-<empty>}"; fail=1
    fi
  fi
}
t() { # t <name> <expect> <command-payload> [cwd]
  local name="$1" expect="$2" cmd="$3" cwd="${4:-/nonexistent}" out rc
  out=$(printf '{"tool_input":{"command":%s},"cwd":%s}' "$(j "$cmd")" "$(j "$cwd")" \
        | CLAUDE_PROJECT_DIR="$TROOT" /bin/bash "$HOOK" 2>&1); rc=$?
  judge "$name" "$expect" "$out" "$rc"
}
raw() { # raw <name> <expect> <raw-stdin-bytes> [PATH-override]
  local name="$1" expect="$2" stdin="$3" path="${4:-$PATH}" out rc
  out=$(printf '%s' "$stdin" | PATH="$path" CLAUDE_PROJECT_DIR="$TROOT" /bin/bash "$HOOK" 2>&1); rc=$?
  judge "$name" "$expect" "$out" "$rc"
}
rc_is() { # rc_is <name> <expected exit status of the hook>
  if [ "$LAST_RC" -eq "$2" ]; then echo "  ok   $1: hook exit status $LAST_RC"; else
    echo "  FAIL $1: expected hook exit $2, got $LAST_RC"; fail=1; fi
}
json_ok() { # the deny on stdout must be VALID JSON the harness can parse
  if printf '%s\n' "$LAST_OUT" | grep '^{' | head -n1 \
       | python3 -c 'import json,sys; d=json.load(sys.stdin); assert d["hookSpecificOutput"]["permissionDecision"]=="deny"' 2>/dev/null
  then echo "  ok   $1: deny JSON is valid and parses to permissionDecision=deny"; else
    echo "  FAIL $1: deny JSON did not parse: $LAST_OUT"; fail=1; fi
}
grant_open()   { echo "wo-003 test grant" > "$GRANT"; }
grant_intact() { if [ -f "$GRANT" ]; then echo "  ok   grant intact ($1)"; else
                   echo "  FAIL grant consumed by a deny ($1)"; fail=1; grant_open; fi; }
grant_eaten()  { if [ ! -f "$GRANT" ]; then echo "  ok   grant consumed ($1)"; else
                   echo "  FAIL grant NOT consumed by allowed action ($1)"; fail=1; rm -f "$GRANT"; fi; }

# ── fixture repos for bare-push resolution (upstreams synthesized, no pushes) ──
mk_repo() { # mk_repo <dir> <branch> [<upstream-branch>]
  local d="$1" br="$2" up="${3:-}"
  git init -q -b "$br" "$d"
  git -C "$d" -c user.name=t -c user.email=t@t commit -q --allow-empty -m fixture
  if [ -n "$up" ]; then
    git -C "$d" remote add origin "$BASE/nowhere.git"
    git -C "$d" update-ref "refs/remotes/origin/$up" HEAD
    git -C "$d" branch -q --set-upstream-to="origin/$up" "$br"
  fi
}
mk_repo "$BASE/repo-feat"   "feat-wo3" "feat-wo3"    # feature branch, feature upstream
mk_repo "$BASE/repo-mainup" "feat-up"  "dev"         # feature branch, MAINLINE upstream

# ── interpreter shims: a python3 that is broken / lying / absent ─────────────
BADPY="$BASE/badpy"; LIEPY="$BASE/liepy"; GARBPY="$BASE/garbpy"; NOPY="$BASE/nopy"
mkdir -p "$BADPY" "$LIEPY" "$GARBPY" "$NOPY"
printf '#!/bin/sh\necho "Traceback (most recent call last):" >&2\necho "SyntaxError: deliberately broken interpreter" >&2\nexit 1\n' > "$BADPY/python3"
printf '#!/bin/sh\nexit 0\n' > "$LIEPY/python3"                       # exits 0, says nothing
printf '#!/bin/sh\necho "hello world"\nexit 0\n' > "$GARBPY/python3"  # exits 0, says nonsense
chmod +x "$BADPY/python3" "$LIEPY/python3" "$GARBPY/python3"
for b in tr cut cat; do ln -s "$(command -v "$b")" "$NOPY/$b"; done   # the wrapper's own tools, NO python3

PAYLOAD_LS='{"tool_input":{"command":"ls -la"},"cwd":"/nonexistent"}'
PAYLOAD_PUSH='{"tool_input":{"command":"git push origin feat-x"},"cwd":"/nonexistent"}'

echo "== (F1) the happy path is unchanged: benign silent, judged denies exit 0 =="
t "benign ls"                    "SILENT" "ls -la && git status"
t "grep for push word"           "SILENT" "grep -rn pushState src/"
t "one-push no grant"            "No grant is open" "git push origin feat-x"
rc_is "judged deny" 0
json_ok "judged deny"
grant_open
t "single granted push"          "SILENT" "git push origin feat-x"
grant_eaten "single granted push"
if grep -q "GRANTED" "$PUSHLOG" 2>/dev/null; then echo "  ok   push-log records the grant: $(tail -n1 "$PUSHLOG")"
else echo "  FAIL push-log missing GRANTED line"; fail=1; fi
raw "other tool's payload (tool_name=Read)" "SILENT" '{"tool_name":"Read","tool_input":{"file_path":"/x"},"cwd":"/nonexistent"}'
raw "payload without cwd"        "SILENT" '{"tool_input":{"command":"ls"}}'
raw "empty command string"       "SILENT" '{"tool_input":{"command":""},"cwd":"/nonexistent"}'

echo "== (F2) a payload the gate cannot read is a DENY, never a silent allow =="
grant_open
raw "garbage payload (not JSON)"        "GATE FAILED CLOSED" 'this is not json {{{'
rc_is "garbage payload" 0; json_ok "garbage payload"
raw "empty stdin"                       "GATE FAILED CLOSED" ''
raw "JSON array, not object"            "GATE FAILED CLOSED" '["git","push"]'
raw "JSON without tool_input"           "GATE FAILED CLOSED" '{"cwd":"/nonexistent"}'
raw "JSON without command"              "GATE FAILED CLOSED" '{"tool_input":{},"cwd":"/nonexistent"}'
raw "command is a number, not a string" "GATE FAILED CLOSED" '{"tool_input":{"command":42},"cwd":"/nonexistent"}'
raw "command is null"                   "GATE FAILED CLOSED" '{"tool_input":{"command":null},"cwd":"/nonexistent"}'
raw "truncated JSON"                    "GATE FAILED CLOSED" '{"tool_input":{"command":"git push origin main"'
grant_intact "unreadable payloads never touch the grant"

echo "== (F3) a broken, lying or absent interpreter is a DENY with the blocking exit code =="
raw "broken python3 (exit 1 + traceback), push" "GATE FAILED CLOSED" "$PAYLOAD_PUSH" "$BADPY:$PATH"
rc_is "broken python3, push" 2; json_ok "broken python3, push"
if printf '%s' "$LAST_OUT" | grep -q "exit status 1"; then echo "  ok   broken python3: reason carries the interpreter's exit status"
else echo "  FAIL broken python3: reason lacks exit status: $LAST_OUT"; fail=1; fi
raw "broken python3, benign ls"                 "GATE FAILED CLOSED" "$PAYLOAD_LS" "$BADPY:$PATH"
rc_is "broken python3, benign" 2
raw "lying python3 (exit 0, no verdict), push"  "GATE FAILED CLOSED" "$PAYLOAD_PUSH" "$LIEPY:$PATH"
rc_is "lying python3" 2
if printf '%s' "$LAST_OUT" | grep -q "returned no verdict"; then echo "  ok   lying python3: silence is not an allow"
else echo "  FAIL lying python3: $LAST_OUT"; fail=1; fi
raw "garbage python3 (exit 0, nonsense), push"  "GATE FAILED CLOSED" "$PAYLOAD_PUSH" "$GARBPY:$PATH"
rc_is "garbage python3" 2
raw "python3 absent, push"                      "python3 is not installed" "$PAYLOAD_PUSH" "$NOPY"
rc_is "python3 absent, push" 2; json_ok "python3 absent"
raw "python3 absent, benign ls (WO-003: no unjudged pass-through)" "python3 is not installed" "$PAYLOAD_LS" "$NOPY"
rc_is "python3 absent, benign" 2
grant_intact "interpreter failures never touch the grant"

echo "== (F4) an exception inside the judge is a DENY, not a crash =="
# PUSH_GRANT as a DIRECTORY: getmtime works, open() fails (caught), os.remove()
# raises outside any try — the judge's own exception path, on the real interface.
rm -f "$GRANT"; mkdir -p "$GRANT"
t "judge raises (grant token is a directory)" "judge raised" "git push origin feat-x"
rc_is "judge raises" 0; json_ok "judge raises"
if [ -d "$GRANT" ]; then echo "  ok   the broken token was left in place for a human to look at"; else
  echo "  FAIL the judge removed the directory token"; fail=1; fi
rm -rf "$GRANT"
t "after the exception, a normal deny still works" "No grant is open" "git push origin feat-x"

echo "== (F5) the bare-push resolution budget fits the 10s hook timeout =="
# both git calls are capped at 3s (was 5s): worst case 6s + interpreter start.
if grep -q 'timeout=3)' "$HOOK" && ! grep -q 'timeout=5)' "$HOOK"; then
  echo "  ok   git calls capped at 3s each"; else echo "  FAIL git call timeout not capped at 3s"; fail=1; fi
grant_open
t "bare push, feature-tracking (resolution still works)" "SILENT" "git push" "$BASE/repo-feat"
grant_eaten "bare feature push"
grant_open
t "bare push, mainline upstream (resolution still denies)" "mainline" "git push" "$BASE/repo-mainup"
grant_intact "bare mainline-upstream"
t "bare push, unresolvable (resolution failure = deny)" "could not be resolved" "git push" "/nonexistent"
grant_intact "bare unresolvable"
rm -f "$GRANT"

echo "== (C) backslash-newline continuations join before judgment (EDITH WO-002 §7) =="
# Literal `\` then newline — what the shell joins into one argv before running.
# Without the pre-pass these two were SILENT (one even CONSUMED a grant).
grant_open
t "C1 git push origin \\⏎main (mainline via continued refspec)" "mainline" $'git push origin \\\nmain'
grant_intact "C1 must not consume a grant"
grant_open
t "C2 git \\⏎push origin main (mainline via continued verb)" "mainline" $'git \\\npush origin main'
grant_intact "C2 must not consume a grant"
rm -f "$GRANT"   # hard-denies leave the token; clear before the no-grant rows
t "C3 continued mainline, no grant" "mainline" $'git push origin \\\nmain'
# feature branch continued still needs / consumes a grant like a normal push
t "C4 continued feature, no grant" "No grant is open" $'git push origin \\\nfeat-x'
grant_open
t "C5 continued feature, with grant" "SILENT" $'git push origin \\\nfeat-x'
grant_eaten "C5 continued feature"
# wrapped form already denied via shell_word; keep as regression
t "C6 wrapped continued mainline (shell_word path)" "mainline" $'sh -c "git push origin \\\nmain"'
# benign continuation must stay silent
t "C7 benign echo continued" "SILENT" $'echo hello \\\nworld'
# remote shell split across a continuation
t "C8 continued remote shell" "REMOTE SHELL REFUSED" $'ssh \\\nhost uptime'
rm -f "$GRANT"

echo "== (G) GitHub CLI mutations — hard-deny destroy, grant-gate the rest (HOWARD F10) =="
# Read-only stays silent; no network — the hook judges command text only.
t "G1 gh pr view (read-only)"              "SILENT" "gh pr view 1"
t "G2 gh pr list"                          "SILENT" "gh pr list"
t "G3 gh repo view"                        "SILENT" "gh repo view owner/repo"
t "G4 gh api GET (default)"                "SILENT" "gh api repos/o/r"
t "G5 gh api explicit GET"                 "SILENT" "gh api -X GET repos/o/r"

# Grant-gated: pr merge / release family
t "G6 gh pr merge, no grant"               "No grant is open" "gh pr merge 1"
grant_open
: > "$PUSHLOG"
t "G7 gh pr merge, with grant"             "SILENT" "gh pr merge 1"
grant_eaten "G7 gh pr merge"
if grep -q "GRANTED" "$PUSHLOG" 2>/dev/null && grep -q "gh pr merge" "$PUSHLOG" 2>/dev/null
then echo "  ok   G7 push-log records gh pr merge: $(tail -n1 "$PUSHLOG")"
else echo "  FAIL G7 push-log missing gh grant line: $(cat "$PUSHLOG" 2>/dev/null)"; fail=1; fi
t "G8 gh release create, no grant"         "No grant is open" "gh release create v0"
t "G9 gh release upload, no grant"         "No grant is open" "gh release upload v0 ./a"

# Hard-deny: repo delete — grant never clears
grant_open
t "G10 gh repo delete, with grant"         "repo delete" "gh repo delete owner/repo"
grant_intact "G10 destroy-class must not consume"
rm -f "$GRANT"
t "G11 gh repo delete, no grant"           "repo delete" "gh repo delete owner/repo"
t "G12 wrapped gh repo delete"             "repo delete" "sh -c 'gh repo delete o/r'"
grant_open
t "G13 eval gh repo delete"                "repo delete" 'eval "gh repo delete o/r"'
grant_intact "G13 eval destroy"
rm -f "$GRANT"

# gh api by method (HOWARD F10)
t "G14 gh api -X POST, no grant"           "No grant is open" "gh api -X POST repos/o/r/issues -f title=t"
grant_open
t "G15 gh api --method PATCH, with grant"  "SILENT" "gh api --method PATCH repos/o/r -f name=n"
grant_eaten "G15 gh api PATCH"
# Destroy-class: DELETE of repos/<owner>/<repo> is hard-denied (same as gh repo delete)
grant_open
t "G16 gh api -X DELETE repos/o/r (destroy-class)" "repo delete" "gh api -X DELETE repos/o/r"
grant_intact "G16 api DELETE repo root"
rm -f "$GRANT"
# EDITH F-A2: leading-slash API path must still be destroy-class (never grant-clear)
grant_open
t "G16b gh api -X DELETE /repos/o/r (leading slash, with grant)" "repo delete" \
  "gh api -X DELETE /repos/o/r"
grant_intact "G16b leading-slash destroy must not consume"
rm -f "$GRANT"
t "G16c gh api -X DELETE /repos/o/r (leading slash, no grant)" "repo delete" \
  "gh api -X DELETE /repos/o/r"
t "G17 gh api -X DELETE repos/o/r/issues/1 (gated, not destroy)" "No grant is open" \
  "gh api -X DELETE repos/o/r/issues/1"
grant_open
t "G18 gh api DELETE issue, with grant"    "SILENT" "gh api -X DELETE repos/o/r/issues/1"
grant_eaten "G18 gated api DELETE"

# One grant = one gated action (push + gh, or two gh)
grant_open
t "G19 multi: gh pr merge && git push"     "MULTIPLE PUSHES REFUSED" \
  "gh pr merge 1 && git push origin feat-x"
grant_intact "G19 multi push+gh"
grant_open
t "G20 multi: two gh mutations"            "MULTIPLE PUSHES REFUSED" \
  "gh pr merge 1 && gh release create v0"
grant_intact "G20 multi two gh"
rm -f "$GRANT"

# Regression: (F)/(C) still hold after (G)
t "G21 regress benign"                     "SILENT" "ls -la"
t "G22 regress push no grant"              "No grant is open" "git push origin feat-x"
grant_open
t "G23 regress continued mainline"         "mainline" $'git push origin \\\nmain'
grant_intact "G23 continued mainline"

echo ""
if [ "$fail" -eq 0 ]; then echo "PASS — all WO-003 push-gate assertions held."
else echo "FAIL — see above."; fi
exit "$fail"
