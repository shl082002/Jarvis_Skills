#!/bin/bash
# WO-002 — push-gate smuggle holes, proved through the hook's real stdin-JSON
# interface. (H1) a granted push must not smuggle a remote shell in the same
# command; (H2) sh/bash/zsh -c strings and eval must be judged under the same
# rules, refusing when unresolvable. Uses a THROWAWAY workroom via
# CLAUDE_PROJECT_DIR and throwaway fixture repos under tests/tmp — the live
# workroom is never touched and nothing leaves this machine (fixture upstreams
# are synthesized with update-ref; no push of any kind is performed).
#
# Usage: bash tests/test-push-gate-2.sh   (from the worktree root)
set -u

WT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
HOOK="$WT/hooks/guard-push-ssh.sh"
BASE="$WT/tests/tmp/push-gate-2"
TROOT="$BASE/root"
GRANT="$TROOT/.jarvis/run/PUSH_GRANT"
PUSHLOG="$TROOT/.jarvis/run/push-log"

rm -rf "$BASE"
mkdir -p "$TROOT/.jarvis/run"

fail=0
t() { # t <name> <expect: DENY-substr | SILENT> <command-payload> [cwd]
  local name="$1" expect="$2" cmd="$3" cwd="${4:-/nonexistent}" out
  out=$(printf '{"tool_input":{"command":%s},"cwd":%s}' \
        "$(python3 -c 'import json,sys; print(json.dumps(sys.argv[1]))' "$cmd")" \
        "$(python3 -c 'import json,sys; print(json.dumps(sys.argv[1]))' "$cwd")" \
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
grant_open()   { echo "wo-002 test grant" > "$GRANT"; }
grant_intact() { if [ -f "$GRANT" ]; then echo "  ok   grant intact ($1)"; else
                   echo "  FAIL grant consumed by a deny ($1)"; fail=1; grant_open; fi; }
grant_eaten()  { if [ ! -f "$GRANT" ]; then echo "  ok   grant consumed ($1)"; else
                   echo "  FAIL grant NOT consumed by allowed push ($1)"; fail=1; rm -f "$GRANT"; fi; }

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
mk_repo "$BASE/repo-feat"     "feat-wo2"  "feat-wo2"   # feature branch, feature upstream
mk_repo "$BASE/repo-mainup"   "feat-up"   "dev"        # feature branch, MAINLINE upstream
mk_repo "$BASE/repo-onmain"   "main"                   # sitting on a mainline

echo "== (H1) a granted push must not smuggle a remote shell =="
grant_open
t "push && ssh"            "REMOTE SHELL REFUSED" 'git push origin feat-x && ssh host.example.com uptime'
grant_intact "push && ssh"
t "ssh && push (reversed)" "REMOTE SHELL REFUSED" 'ssh host.example.com uptime && git push origin feat-x'
grant_intact "ssh && push"
t "push ; scp"             "REMOTE SHELL REFUSED" 'git push origin feat-x; scp file host:/tmp/'
grant_intact "push ; scp"
t "push && rsync"          "REMOTE SHELL REFUSED" 'git push origin feat-x && rsync -a . host:/x'
grant_intact "push && rsync"
t "push && nohup ssh"      "REMOTE SHELL REFUSED" 'git push origin feat-x && nohup ssh host uptime'
grant_intact "push && nohup ssh"
rm -f "$GRANT"
t "push && ssh, no grant"  "REMOTE SHELL REFUSED" 'git push origin feat-x && ssh host uptime'

echo "== (H2a) wrapped pushes are judged under the same rules =="
grant_open
t "sh -c granted push"     "SILENT" 'sh -c "git push origin feat-x"'
grant_eaten "sh -c granted push"
if grep -qF 'sh -c "git push origin feat-x"' "$PUSHLOG" 2>/dev/null; then
  echo "  ok   push-log records the wrapped push: $(tail -n1 "$PUSHLOG")"
else echo "  FAIL push-log missing wrapped-push line"; fail=1; fi
t "sh -c push, no grant"   "No grant is open" 'sh -c "git push origin feat-x"'
grant_open
t "bash -c mainline"       "mainline" "bash -c 'git push origin main'"
grant_intact "bash -c mainline"
t "zsh -c force"           "Force-push" "zsh -c 'git push --force origin feat-x'"
grant_intact "zsh -c force"
t "sh -c two pushes"       "MULTIPLE PUSHES REFUSED" "sh -c 'git push origin a && git push origin b'"
grant_intact "sh -c two pushes"
t "push && sh -c push"     "MULTIPLE PUSHES REFUSED" "git push origin feat-x && sh -c 'git push origin b'"
grant_intact "push && sh -c push"
t "nested sh -c mainline"  "mainline" "sh -c 'sh -c \"git push origin master\"'"
grant_intact "nested sh -c"
t "env-prefixed bash -c"   "mainline" "env FOO=1 bash -c 'git push origin dev'"
grant_intact "env-prefixed"
t "timeout-prefixed sh -c" "mainline" "timeout 5 sh -c 'git push origin production'"
grant_intact "timeout-prefixed"
t "path-prefixed shell"    "mainline" "/bin/bash -c 'git push origin main'"
grant_intact "path-prefixed"
t "sh -c ssh inside"       "REMOTE SHELL REFUSED" "sh -c 'ssh host uptime'"
t "sh -c sudo inside"      "sudo is hard-denied" "sh -c 'sudo rm -rf /x'"
t "compound inner, 1 push" "SILENT" "sh -c 'cd /tmp && git push origin feat-x'"
grant_eaten "compound inner counted as ONE push"

echo "== (H2b) unresolvable wrapped content is REFUSED, never guessed =="
grant_open
t "sh -c with \$var"       "WRAPPED COMMAND REFUSED" 'sh -c "git push origin $BRANCH"'
grant_intact "sh -c \$var"
t "bash -c whole-\$var"    "WRAPPED COMMAND REFUSED" 'bash -c "$CMD"'
grant_intact "bash -c \$CMD"
t "sh -c backticks"        "WRAPPED COMMAND REFUSED" 'sh -c "`build-cmd`"'
grant_intact "backticks"
t "sh -c missing string"   "WRAPPED COMMAND REFUSED" 'sh -c'
t "sh -c unterminated"     "WRAPPED COMMAND REFUSED" "sh -c 'git push origin feat"
t "eval composed text"     "WRAPPED COMMAND REFUSED" 'eval "$(get-cmd)"'
grant_intact "eval composed"

echo "== (H2c) eval carries the same rules =="
grant_open
t "eval granted push"      "SILENT" 'eval "git push origin feat-x"'
grant_eaten "eval granted push"
t "eval unquoted mainline" "mainline" 'eval git push origin main'
t "eval push, no grant"    "No grant is open" 'eval "git push origin feat-x"'

echo "== (H2d) benign wrapped traffic stays silent =="
t "sh -c echo"             "SILENT" "sh -c 'echo hello'"
t "bash -c build"          "SILENT" 'bash -c "npm run build"'
t "sh script file"         "SILENT" "sh scripts/setup.sh"
t "bare eval"              "SILENT" "eval"
t "exec bash (interactive)" "SILENT" "exec bash"

echo "== (R) regressions: every WO-001-era behavior preserved =="
rm -f "$GRANT"
t "benign compound"        "SILENT" "ls -la && git status"
t "grep for push word"     "SILENT" "grep -rn pushState src/"
t "one-push no grant"      "No grant is open" "git push origin feat-x"
grant_open
t "two-push &&"            "one grant covers one push" "git push origin feat-x && git push origin feat-y"
grant_intact "two-push"
t "mainline push"          "mainline" "git push origin main"
grant_intact "mainline"
t "force push"             "Force-push" "git push --force origin feat-x"
grant_intact "force"
t "single granted push"    "SILENT" "git push origin feat-x"
grant_eaten "single granted push"
t "ssh alone"              "REMOTE SHELL REFUSED" "ssh host.example.com uptime"
t "sudo alone"             "sudo is hard-denied" "sudo rm -rf /x"

echo "== (R2) bare-push resolution preserved (fixture repos, cwd-driven) =="
grant_open
t "bare push, feature-tracking"  "SILENT" "git push" "$BASE/repo-feat"
grant_eaten "bare feature push"
grant_open
t "bare push, mainline upstream" "mainline" "git push" "$BASE/repo-mainup"
grant_intact "bare mainline-upstream"
t "bare push, on main"           "mainline" "git push" "$BASE/repo-onmain"
grant_intact "bare on-main"
t "bare push, unresolvable"      "could not be resolved" "git push" "/nonexistent"
grant_intact "bare unresolvable"
t "wrapped bare push, unresolvable" "could not be resolved" "sh -c 'git push'" "/nonexistent"
grant_intact "wrapped bare"
rm -f "$GRANT"

echo ""
if [ "$fail" -eq 0 ]; then echo "PASS — all WO-002 push-gate assertions held."
else echo "FAIL — see above."; fi
exit "$fail"
