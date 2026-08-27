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

echo "== (H2b) a wrapped push/remote shell composed at run time is REFUSED, never guessed =="
grant_open
t "sh -c with \$var"       "WRAPPED COMMAND REFUSED" 'sh -c "git push origin $BRANCH"'
grant_intact "sh -c \$var"
t "sh -c glued \"\$BR\""   "WRAPPED COMMAND REFUSED" 'sh -c '"'"'git push origin '"'"'"$BR"' "$BASE/repo-feat"
grant_intact "glued \$BR"
t "sh -c \$(…) naming push" "WRAPPED COMMAND REFUSED" 'sh -c "$(echo git push origin main)"'
grant_intact "\$(…) push"
t "eval \$X ssh"           "WRAPPED COMMAND REFUSED" 'eval "$PRE ssh host uptime"'
grant_intact "eval \$X ssh"
t "sh -c missing string"   "WRAPPED COMMAND REFUSED" 'sh -c'
t "sh -c unterminated"     "WRAPPED COMMAND REFUSED" "sh -c 'git push origin feat"
t "sh -c unterminated glue" "WRAPPED COMMAND REFUSED" "sh -c 'git push origin feat-x'\"; git status"
grant_intact "unterminated glue"
# run-time text that names NOTHING gated is benign — it must NOT be refused
# (the EXPAND false-positive class EDITH measured on 73a39ee: 3 -> 11 denials)
t "bash -c whole-\$var (no token)" "SILENT" 'bash -c "$CMD"'
t "sh -c backticks (no token)"     "SILENT" 'sh -c "`build-cmd`"'
t "eval composed (no token)"       "SILENT" 'eval "$(get-cmd)"'
grant_intact "benign run-time text"

echo "== (H2e) CONCATENATED / glued -c strings — EDITH's ALLOWED rows, verbatim, now DENY =="
grant_open
t "row1 sh -c 'git push'\" origin main\""  "mainline" 'sh -c '"'"'git push'"'"'" origin main"' "$BASE/repo-feat"
grant_intact "row1"
t "row2 sh -c \"git push origin \"main"    "mainline" 'sh -c "git push origin "main' "$BASE/repo-feat"
grant_intact "row2"
t "row3 sh -c 'git push origin '\"\$BR\""  "REFUSED"  'sh -c '"'"'git push origin '"'"'"$BR"' "$BASE/repo-feat"
grant_intact "row3"
t "row4 'feat-x'\$'\\n''ssh host'"         "REMOTE SHELL REFUSED" "sh -c 'git push origin feat-x'\$'\\n''ssh host'"
grant_intact "row4 (H1 via H2)"
t "row4b 'feat-x'\" && ssh host\""         "REMOTE SHELL REFUSED" "sh -c 'git push origin feat-x'\" && ssh host\""
grant_intact "row4b"
t "row5 sh -c git\\ push\\ origin\\ main"  "mainline" 'sh -c git\ push\ origin\ main'
grant_intact "row5"
t "row6 sh -c git' push origin main'"      "mainline" "sh -c git' push origin main'"
grant_intact "row6"
rm -f "$GRANT"
t "row7 = row5, NO grant"                  "mainline" 'sh -c git\ push\ origin\ main'
t "row8 = row6, NO grant"                  "mainline" "sh -c git' push origin main'"
t "glued feature push, no grant"           "No grant is open" "sh -c git' push origin feat-x'"
grant_open
t "glued feature push, granted"            "SILENT" "sh -c 'git push origin 'feat-x"
grant_eaten "glued feature push"
grant_open
t "glued force flag"                       "Force-push" "sh -c 'git push '--force' origin feat-x'"
grant_intact "glued force"
t "dq-escaped nest, mainline"              "mainline" 'bash -c "sh -c \"git push origin main\""'
grant_intact "dq-escaped nest"
t "\$'…' whole string, mainline"           "mainline" "sh -c \$'git push origin main'"
grant_intact "\$'…' whole"

echo "== (H2f) wrapped BARE push resolves against the OUTER cd (EDITH rows 9-10) =="
grant_open
t "row9  cd mainup && sh -c 'git push'"    "mainline" "cd $BASE/repo-mainup && sh -c 'git push'" "$BASE/repo-feat"
grant_intact "row9"
t "row10 cd mainup && eval 'git push'"     "mainline" "cd $BASE/repo-mainup && eval 'git push'" "$BASE/repo-feat"
grant_intact "row10"
t "cd feat && sh -c 'git push' (control)"  "SILENT" "cd $BASE/repo-feat && sh -c 'git push'" "$BASE/repo-mainup"
grant_eaten "cd feat wrapped bare"
grant_open
t "outer cd feat, inner cd mainup"         "could not be resolved" "cd $BASE/repo-feat && sh -c 'cd $BASE/repo-mainup && git push'" "/nonexistent"
grant_intact "two distinct cd"
t "cd AFTER the push does not count"       "mainline" "git push && cd $BASE/repo-feat" "$BASE/repo-mainup"
grant_intact "cd after push"
t "same cd twice is not ambiguous"         "SILENT" "cd $BASE/repo-feat && sh -c 'cd $BASE/repo-feat && git push'" "/nonexistent"
grant_eaten "same cd twice"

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
t "sh -c ''"               "SILENT" "sh -c ''"
t "bash -c git status"     "SILENT" "bash -c 'git status && git log -1'"

echo "== (H2g) benign run-time text stays SILENT (EDITH's EXPAND false-positive class) =="
grant_open
t "bash -c 'echo \$HOME'"           "SILENT" 'bash -c '"'"'echo $HOME'"'"
t "bash -c \"npm … --env=\$E\""     "SILENT" 'bash -c "npm run build -- --env=$NODE_ENV"'
t "eval \"\$(brew shellenv)\""      "SILENT" 'eval "$(brew shellenv)"'
t "eval \"\$(direnv hook zsh)\""    "SILENT" 'eval "$(direnv hook zsh)"'
t "eval \"\$(pyenv init -)\""       "SILENT" 'eval "$(pyenv init -)"'
t "eval \"\$(ssh-agent -s)\""       "SILENT" 'eval "$(ssh-agent -s)"'
t "timeout 10 bash -c 'curl \$URL'" "SILENT" 'timeout 10 bash -c '"'"'curl -s $URL | head'"'"
t "xargs sh -c 'wc -l \"\$@\"' _"   "SILENT" 'ls | xargs sh -c '"'"'wc -l "$@"'"'"' _'
t "bash -c \"cat \$HOME/.ssh/config\"" "SILENT" 'bash -c "cat $HOME/.ssh/config"'
t "bash -c 'ssh-add \$KEY'"         "SILENT" 'bash -c '"'"'ssh-add $KEY'"'"
t "heredoc script: bash -c \"echo \$HOME\"" "SILENT" $'cat > x.sh <<\'EOF\'\n#!/bin/bash\nbash -c "echo $HOME"\nEOF'
t "heredoc script: eval \"\$(ssh-agent -s)\"" "SILENT" $'cat > x.sh <<\'EOF\'\neval "$(ssh-agent -s)"\nEOF'
t "heredoc script: sh -c \"\$CMD\"" "SILENT" $'cat > x.sh <<\'EOF\'\nsh -c "$CMD"\nEOF'
grant_intact "benign run-time text never touches the grant"
rm -f "$GRANT"

echo "== (S) shim probe: the shell really delivers what the gate now judges =="
# git/ssh are SHIMMED first on PATH and only echo their argv — nothing runs for
# real. Each probe is a payload the gate DENIES above; this proves the denial
# was of a real push/remote shell, not of a phantom. (EDITH's probe pattern.)
SHIM="$BASE/shim"; mkdir -p "$SHIM"
printf '#!/bin/sh\necho "SHIM-git argv: [$*]"\n' > "$SHIM/git"
printf '#!/bin/sh\necho "SHIM-ssh argv: [$*]"\n' > "$SHIM/ssh"
chmod +x "$SHIM/git" "$SHIM/ssh"
probe() { # probe <name> <payload> <expected shim output substring>
  local out
  out=$(cd "$BASE" && BR=main PATH="$SHIM:$PATH" bash -c "$2" 2>&1)
  if printf '%s' "$out" | grep -qF "$3"; then
    echo "  ok   shim: $1 -> $(printf '%s' "$out" | grep -F 'SHIM-' | tr '\n' ' ')"
  else echo "  FAIL shim: $1: expected [$3], shell delivered: $out"; fail=1; fi
}
probe "row1"  'sh -c '"'"'git push'"'"'" origin main"'         "SHIM-git argv: [push origin main]"
probe "row2"  'sh -c "git push origin "main'                    "SHIM-git argv: [push origin main]"
probe "row3"  'sh -c '"'"'git push origin '"'"'"$BR"'           "SHIM-git argv: [push origin main]"
probe "row4"  "sh -c 'git push origin feat-x'\$'\\n''ssh host'" "SHIM-ssh argv: [host]"
probe "row5"  'sh -c git\ push\ origin\ main'                   "SHIM-git argv: [push origin main]"
probe "row6"  "sh -c git' push origin main'"                    "SHIM-git argv: [push origin main]"
probe "row9"  "cd $BASE/repo-mainup && sh -c 'pwd; git push'"  "repo-mainup"
probe "row9 push" "cd $BASE/repo-mainup && sh -c 'pwd; git push'" "SHIM-git argv: [push]"
probe "\$'…' whole" "sh -c \$'git push origin main'"            "SHIM-git argv: [push origin main]"
probe "glued force" "sh -c 'git push '--force' origin feat-x'"  "SHIM-git argv: [push --force origin feat-x]"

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
