#!/bin/bash
# PreToolUse(Bash) — charter law 17 + law 3. The one-shot push gate.
#
# THE POLICY:
#   · Every ordinary command runs with NO prompt.
#   · A feature-branch push runs ONLY against a fresh one-shot grant, opened on
#     the principal's ask and CONSUMED by that single push. No grant → refused.
#   · Mainline pushes, force-pushes and sudo are hard-denied. A grant NEVER
#     clears them.
#   · Remote shells are refused (no grant path; the principal runs them).
#
# WHY A HOOK, NOT PERMISSION RULES:
#   `allow: ["Bash"]` keeps the day promptless, but it OUTRANKS every `ask` — from
#   rules AND from hooks (measured twice, 5 Aug 2026). Rules are prefix matches too,
#   so `Bash(git push:*)` cannot match `git -C <path> push`. A hook sees the whole
#   string and its deny is honoured unconditionally.
#
# THE BARE-PUSH HOLE (found live, 5 Aug — the most dangerous bug in this gate):
#   `git push` with no refspec targets the CURRENT branch's upstream. The branch
#   name never appears in the command, so text matching cannot see it — a bare push
#   from a `development`-tracking tree sailed through. Fix: when no explicit refspec
#   is given, RESOLVE the real target from the repo (HEAD + @{u}) and judge that.
#   Resolution failure is treated as mainline: refuse rather than guess.
#
# EVALUATION ORDER (WO-002): every hard-deny class — sudo, remote shells, force,
#   mainline — is judged against the WHOLE command (wrapped strings included)
#   BEFORE any allow/exit path. A command containing one granted push AND one
#   hard-denied element is denied outright; a grant can never smuggle a remote
#   shell riding the same command line.
#
# WRAPPED COMMANDS (WO-002): sh/bash/zsh -c "…" and eval carry commands inside
#   quoted strings that the separator-anchored patterns cannot see. The carried
#   string is resolved and judged under the SAME rules as a bare command; when
#   it cannot be confidently resolved (run-time $-expansion, backticks,
#   unterminated quotes, a missing -c string), the gate REFUSES rather than
#   guesses — its own bare-push doctrine, applied to wrappers.
#
# PORTABILITY: nothing here is project-bound. The grant token and the audit log
#   live under the workroom (`<root>/.jarvis/run/`), and the root is resolved from
#   CLAUDE_PROJECT_DIR, falling back to two levels up from this hook file.

set -e
INPUT=$(cat)

# Workspace root: the harness sets CLAUDE_PROJECT_DIR; otherwise this hook lives
# at <root>/.claude/hooks/, so two levels up is the root.
ROOT="${CLAUDE_PROJECT_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"

# The gate is written in python3 (no third-party imports). If python3 is missing the
# gate cannot evaluate anything — so it must FAIL CLOSED on the commands that leave
# this machine, never fail open. Everything else still runs untouched.
if ! command -v python3 >/dev/null 2>&1; then
  case "$INPUT" in
    *push*|*ssh*|*scp*|*sftp*|*rsync*|*sudo*)
      printf '%s\n' '{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"deny","permissionDecisionReason":"GATE UNAVAILABLE — python3 is not installed, so the law 17 push gate cannot evaluate this command. Refusing rather than guessing. Install python3, or have the principal run this command."}}'
      ;;
  esac
  exit 0
fi

python3 - "$INPUT" "$ROOT" <<'PY'
import json, os, re, shlex, subprocess, sys, time

ROOT    = sys.argv[2] if len(sys.argv) > 2 else os.getcwd()
GRANT   = os.path.join(ROOT, ".jarvis", "run", "PUSH_GRANT")
PUSHLOG = os.path.join(ROOT, ".jarvis", "run", "push-log")
CLI     = os.path.join(ROOT, ".jarvis", "bin", "gauntlet")
TTL     = 600
MAINLINE = {"main", "master", "dev", "development", "trunk", "release", "prod", "production"}

try:
    payload = json.loads(sys.argv[1])
    cmd = payload.get("tool_input", {}).get("command", "") or ""
except Exception:
    sys.exit(0)

def out(decision, reason):
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": decision,
        "permissionDecisionReason": reason}}))
    sys.exit(0)

SEP = r'(?:^|[;&|(\n]|\$\()\s*'
ANY_PUSH = re.compile(SEP + r'git\s+(?:(?:-C|-c)\s+\S+\s+|--\S+(?:=\S+)?\s+)*push(?:\s|$)')
REMOTE   = re.compile(SEP + r'(?:ssh|scp|sftp|rsync)(?:\s|$)')
WRAPPED  = re.compile(SEP + r'(?:timeout\s+\S+|env(?:\s+\w+=\S+)+|nohup|nice(?:\s+-n\s*\S+)?'
                            r'|stdbuf\s+\S+|xargs(?:\s+-\S+)*|command|exec)\s+(?:ssh|scp|sftp|rsync)(?:\s|$)')
SUDO     = re.compile(SEP + r'sudo(?:\s|$)')
FORCE    = re.compile(r'--force(?:-with-lease)?(?:\s|$)|(?:^|\s)-f(?:\s|$)')

# ── wrapper visibility (WO-002) ──────────────────────────────────────────────
# A shell invocation at a command position (optionally behind the usual
# prefix wrappers) whose -c string must be resolved and judged; likewise eval.
WRAP_PRE = (r'(?:(?:command|exec|nohup)\s+|(?:timeout|stdbuf)\s+\S+\s+'
            r'|nice(?:\s+-n\s*\S+)?\s+|xargs(?:\s+-\S+)*\s+'
            r'|env(?:\s+-\S+)*(?:\s+\w+=\S*)*\s+)*')
SHELL_AT = re.compile(SEP + WRAP_PRE + r'(?:[\w./-]*/)?(?:sh|bash|zsh|dash|ksh)(?=\s|$)')
EVAL_AT  = re.compile(SEP + r'eval(?=\s|$)')
EXPAND   = re.compile(r'[$`]')
CFLAG    = re.compile(r'^-[A-Za-z]*c[A-Za-z]*$')   # short-option cluster carrying -c
MAXDEPTH = 5

pushes = []          # (statement, context_text) for every push found at any depth

def refuse_wrapped(why, frag):
    out("deny", "WRAPPED COMMAND REFUSED — a shell/eval wrapper carries a command "
                "string this gate cannot confidently resolve (" + why + "):\n  "
                + frag.strip()[:160] + "\nThe gate refuses rather than guesses "
                "(law 17). Run the inner command directly — unwrapped — so it can "
                "be judged. No grant was consumed.")

def statement_of(text, m):
    """The single statement containing this match."""
    start = m.start()
    end = len(text)
    for sep in (';', '&&', '||', '|', '\n'):
        i = text.find(sep, m.end())
        if i != -1:
            end = min(end, i)
    return text[start:end]

def target_dir(text, seg):
    """Where the push will actually run."""
    m = re.search(r'git\s+-C\s+(\S+|"[^"]*"|\'[^\']*\')', seg)
    if m:
        return m.group(1).strip('"\'')
    m = re.search(r'(?:^|[;&|(\n])\s*cd\s+(\S+|"[^"]*"|\'[^\']*\')', text)
    if m:
        return m.group(1).strip('"\'')
    return payload.get("cwd") or os.getcwd()

def git(d, *args):
    try:
        r = subprocess.run(["git", "-C", d, *args], capture_output=True, text=True, timeout=5)
        return r.stdout.strip() if r.returncode == 0 else ""
    except Exception:
        return ""

def explicit_refspecs(seg):
    """Non-flag args after `push`, minus the remote → the refspecs actually named."""
    try:
        toks = shlex.split(seg)
    except Exception:
        toks = seg.split()
    if "push" not in toks:
        return None
    rest = toks[toks.index("push") + 1:]
    VALUED = {"--repo", "-o", "--push-option", "--receive-pack", "--exec"}
    pos, skip = [], False
    for t in rest:
        if skip:
            skip = False; continue
        if t in VALUED:
            skip = True; continue
        if t.startswith("-"):
            continue
        pos.append(t)
    return pos[1:] if len(pos) >= 1 else []      # drop the remote

def shell_arg(tail):
    """Parse the argv after a shell word. Returns (kind, payload, lo, hi), spans
       in tail coordinates. kind: 'noc' — no -c string (script file / stdin:
       not this gate's class), 'inner' — the -c command string, resolved,
       'refuse' — -c present but its string cannot be confidently resolved."""
    i, n = 0, len(tail)
    saw_c = no_more_flags = skip_value = False
    while i < n:
        c = tail[i]
        if c in ' \t':
            i += 1; continue
        if c in ';&|\n)':
            break
        if skip_value:                            # value of -o/+o/-O/+O
            j = i
            while j < n and tail[j] not in ' \t;&|\n':
                j += 1
            skip_value = False
            i = j; continue
        if c in '-+' and not no_more_flags:
            j = i
            while j < n and tail[j] not in ' \t;&|\n"\'':
                j += 1
            flag = tail[i:j]
            if flag == '--':
                no_more_flags = True
            elif flag in ('-o', '+o', '-O', '+O'):
                skip_value = True
            elif CFLAG.match(flag):
                saw_c = True
            i = j; continue
        if c == '"':
            m = re.match(r'"((?:[^"\\]|\\.)*)"', tail[i:], re.S)
            if not m:
                return ('refuse', 'an unterminated double quote', i, n)
            return (('inner' if saw_c else 'noc'),
                    re.sub(r'\\(.)', r'\1', m.group(1)), i, i + m.end())
        if c == "'":
            m = re.match(r"'([^']*)'", tail[i:], re.S)
            if not m:
                return ('refuse', 'an unterminated single quote', i, n)
            return (('inner' if saw_c else 'noc'), m.group(1), i, i + m.end())
        j = i
        while j < n and tail[j] not in ' \t;&|\n':
            j += 1
        return (('inner' if saw_c else 'noc'), tail[i:j], i, j)
    if saw_c:
        return ('refuse', 'no command string follows -c', 0, n)
    return ('noc', '', 0, n)

def scan(text, depth):
    """The hard-deny sweep over one command text — wrapped strings included —
       plus push collection. Denies exit immediately; NO allow decision here,
       so every deny class is evaluated before any exit-0 path can run."""
    if depth >= MAXDEPTH:
        refuse_wrapped("wrappers nested too deep to resolve", text)
    if SUDO.search(text):
        out("deny", "sudo is hard-denied by charter law 17.")
    if REMOTE.search(text) or WRAPPED.search(text):
        out("deny",
            "REMOTE SHELL REFUSED — law 17: entering another host is always asked for, "
            "and nothing can prompt while every command is allowed. Command:\n  "
            + text.strip())
    masked = list(text)
    for m in SHELL_AT.finditer(text):
        if ''.join(masked[m.start():m.end()]) != text[m.start():m.end()]:
            continue                # sits inside an already-resolved wrapped string
        kind, inner, lo, hi = shell_arg(text[m.end():])
        lo += m.end(); hi += m.end()
        if kind == 'noc':
            continue                # script-file/stdin form — not the -c class
        if kind == 'refuse':
            refuse_wrapped(inner, text[m.start():hi])
        if EXPAND.search(inner):
            refuse_wrapped("its command string contains $-expansion or backticks, "
                           "decided only at run time", text[m.start():hi])
        for k in range(lo, hi):
            masked[k] = ' '
        scan(inner, depth + 1)
    text2 = ''.join(masked)
    for m in EVAL_AT.finditer(text2):
        lo = m.end(); hi = len(text2); q = None; k = lo
        while k < len(text2):
            ch = text2[k]
            if q:
                if q == '"' and ch == '\\':
                    k += 1
                elif ch == q:
                    q = None
            elif ch in '"\'':
                q = ch
            elif ch in ';&|\n':
                hi = k; break
            k += 1
        rest = text2[lo:hi].strip()
        if not rest:
            continue
        if q is not None:
            refuse_wrapped("an unterminated quote after eval", rest)
        if EXPAND.search(rest):
            refuse_wrapped("eval of text composed only at run time", rest)
        try:
            inner = ' '.join(shlex.split(rest))
        except Exception:
            refuse_wrapped("an eval argument that cannot be parsed", rest)
        for k in range(lo, hi):
            masked[k] = ' '
        scan(inner, depth + 1)
    mtext = ''.join(masked)
    for m in ANY_PUSH.finditer(mtext):
        pushes.append((statement_of(mtext, m), mtext))

# ── phase 1: hard-deny sweep of the ENTIRE command, wrappers included ────────
scan(cmd, 0)

# ── phase 2: the push rules — reached only with zero hard denials ────────────
if pushes:
    # one grant = one push: a command carrying N pushes must not consume one
    # grant and run all N. Counted and refused BEFORE any grant is touched.
    if len(pushes) > 1:
        out("deny", f"MULTIPLE PUSHES REFUSED — this command contains {len(pushes)} push "
                    "invocations, and one grant covers one push — split the commands "
                    "and run each push separately, each against its own fresh grant. "
                    "No grant was consumed.")
    seg, ctx = pushes[0]

    # ── hard denials that no grant can clear ──────────────────────────────────
    if FORCE.search(seg):
        out("deny", "Force-push is hard-denied by law 17. A push grant does NOT clear this.")

    refspecs = explicit_refspecs(seg)

    if refspecs:
        # judge every named destination (handles src:dst and bare branch names)
        for rs in refspecs:
            dst = rs.split(":")[-1].lstrip("+")
            dst = re.sub(r'^refs/heads/', '', dst)
            if dst.lower() in MAINLINE:
                out("deny", f"Direct push to a mainline ('{dst}') is hard-denied "
                            f"(law 3: feature branches only). A push grant does NOT clear this.")
    else:
        # ── NO refspec → resolve the real target. This is the bare-push hole. ──
        d = target_dir(ctx, seg)
        head = git(d, "rev-parse", "--abbrev-ref", "HEAD")
        up   = git(d, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}")
        upbr = up.split("/", 1)[1] if "/" in up else ""
        if not head:
            out("deny",
                "PUSH REFUSED — this push names no branch, and the target repository "
                f"could not be resolved (looked in: {d}). Refusing rather than guessing: "
                "a bare push follows the current branch's upstream, which may be a "
                "mainline. Name the branch explicitly:  git push origin <feature-branch>")
        if head.lower() in MAINLINE or upbr.lower() in MAINLINE:
            out("deny",
                f"Direct push to a mainline is hard-denied (law 3). This push names no "
                f"branch, so it would follow HEAD → '{head}'"
                + (f" (upstream '{up}')" if up else "") +
                ". A push grant does NOT clear this. Push a feature branch instead.")

    # ── the one-shot grant ────────────────────────────────────────────────────
    if os.path.exists(GRANT):
        age = time.time() - os.path.getmtime(GRANT)
        try:
            reason = open(GRANT).read().strip() or "(no reason recorded)"
        except Exception:
            reason = "(unreadable)"
        os.remove(GRANT)                       # CONSUMED — one push, one grant
        if age <= TTL:
            try:
                os.makedirs(os.path.dirname(PUSHLOG), exist_ok=True)
                with open(PUSHLOG, "a") as f:
                    f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} | GRANTED ({int(age)}s old) "
                            f"| {reason} | {' '.join(cmd.split())[:300]}\n")
            except Exception:
                pass
            sys.exit(0)                        # silent → the blanket allow runs it
        out("deny", f"PUSH REFUSED — the grant was {int(age//60)}m old and grants expire "
                    f"after {TTL//60}m. It has been cleared. Ask the principal again.")

    out("deny",
        "PUSH REFUSED — law 3: the principal pushes, asked freshly every single time.\n"
        "No grant is open. If the principal has JUST asked for this push, open a "
        "one-shot grant and retry:\n"
        f"  {CLI} push-ok \"<what is being pushed and why>\"\n"
        "The grant covers ONE push, expires in 10 minutes, and is consumed on use. "
        "Mainline and force-pushes are refused even with a grant.")

# everything else → silent, so the blanket allow keeps the day promptless.
PY

exit 0
