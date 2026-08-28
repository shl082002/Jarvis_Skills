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
#   Rules are prefix matches: `Bash(git push:*)` cannot match `git -C <path> push`,
#   and no rule can see a push carried inside `sh -c "…"`. A hook sees the whole
#   string and its deny is honoured unconditionally. The grant is a TOKEN rather
#   than an `ask` because a token is one-shot by construction — "approved once"
#   can never become "approved from now on" (law 17) — not because an ask is
#   unreachable.
#   ❌ CORRECTION 2026-08-28 (HOWARD walls review 001, F2 · law 4): this header
#   used to claim that `allow: ["Bash"]` "OUTRANKS every ask — from rules AND from
#   hooks (measured twice, 5 Aug 2026)". The harness's current documentation says
#   the opposite: rules evaluate deny → ask → allow, an `ask` prompts even when a
#   broader `allow` matches, and a hook's `allow` never bypasses an `ask`. The
#   5 Aug measurement was most likely confounded by an UNTRUSTED FOLDER (project
#   allow rules are held until the trust dialog is accepted, which makes an ask
#   look as if it lost). The retracted claim is no longer a reason for anything
#   here; re-measure in a trusted folder, dated, before restating any precedence
#   fact. The old deny text "nothing can prompt while every command is allowed"
#   is retracted with it.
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
#   string is resolved — every adjacent segment of the word glued as the shell
#   glues it ('a'"b", git\ push, 'x'$'\n''y') — and judged under the SAME
#   rules as a bare command, a wrapped bare push resolving against the OUTER
#   `cd` too. Unterminated quotes or a missing -c string always refuse. A
#   string composed at run time ($-expansion, backticks) refuses ONLY when it
#   names a push or remote shell: `eval "$(brew shellenv)"` stays silent, while
#   `sh -c 'git push origin '"$BR"` is refused rather than guessed.
#
# FAIL CLOSED (WO-003, HOWARD F3): "allow" is an AFFIRMATIVE verdict, never the
#   absence of one. The python judge must print exactly `ALLOW` for a command to
#   pass; a judged deny is the JSON below on exit 0 (the path proven live). Every
#   other outcome — python3 missing, the judge crashing, an unparsable payload, an
#   empty or foreign verdict, a bash error in this wrapper — is a DENY emitted by
#   pure bash: deny JSON on stdout, the reason on stderr, and exit 2, which the
#   harness documents as the blocking code ("exit 2 blocks whether or not you
#   print JSON"; exit 1 with no valid JSON is a NON-blocking error and the tool
#   call proceeds). A hook that reaches the harness timeout renders no decision
#   at all, so the judge keeps its own I/O short: the two git calls on the
#   bare-push path are capped at 3s each (hook timeout in settings: 10s).
#
# LINE CONTINUATIONS (WO-003 C, EDITH WO-002 §7): bash joins a line that ends in
#   `\` immediately before a newline into the next line before parsing. The
#   top-level judge used to treat that bare `\n` as a statement boundary, so
#   `git push origin \`⏎`main` looked like a non-mainline refspec `\` (and with
#   a grant, CONSUMED it then ran a mainline push), and `git \`⏎`push origin main`
#   never even matched ANY_PUSH. The same glue already runs inside quoted -c
#   strings via shell_word(); the top-level pre-pass now drops every `\`⏎ before
#   SEP / statement_of / ANY_PUSH, so the gate judges what the shell will run.
#
# GITHUB CLI (WO-003 G, HOWARD F10 / item C): mutating `gh` must not be a silent
#   hole beside the push gate. Same scan()/shell_word path as wrapped pushes —
#   no parallel parser. Classes:
#     · HARD-DENY (grant never clears): `gh repo delete …`, and `gh api` with
#       method DELETE whose path is exactly `repos/<owner>/<repo>` (destroy-class,
#       same act as `gh repo delete`).
#     · GRANT-GATED (same PUSH_GRANT token, consume-once, TTL, push-log):
#       `gh pr merge …`, any `gh release …`, and other mutating `gh api` methods
#       (`-X`/`--method` POST|PUT|PATCH|DELETE that are not the destroy-class
#       above). Default `gh api` (GET) and read-only verbs (`gh pr view`,
#       `gh repo view`, …) stay SILENT.
#     · One grant = one gated action: N pushes and/or gated gh mutations in one
#       command → MULTIPLE refusal, grant intact (extends the multi-push rule).
#
# PORTABILITY: nothing here is project-bound. The grant token and the audit log
#   live under the workroom (`<root>/.jarvis/run/`), and the root is resolved from
#   CLAUDE_PROJECT_DIR, falling back to two levels up from this hook file.
#
# GRANT CONSUME ORDER (P2 — approvals table + file token):
#   1. Prefer control.db: call store.consume_approval(kind=pre_push) when the
#      cockpit API is discoverable and a pending unexpired row exists.
#   2. Then delete `.jarvis/run/PUSH_GRANT` (WO-002 live path / backward compat).
#   DB-first avoids: file deleted → DB consume fails → approval row left pending
#   while the push already ran. If DB consume still fails after we would have
#   spent the file token, log loudly and do NOT re-open the push (fail closed).
#   Missing store/API or no pending row is silent — file-only grants still work.

set -u

# Last-resort deny, pure bash: no python, no jq, no temp file. The detail is
# sanitised (no quotes, backslashes or newlines) so the JSON is valid by
# construction; exit 2 blocks even if the JSON were ever rejected. The ERR trap
# is cleared first so a failure inside here cannot recurse.
fail_closed() {
  trap - ERR
  local detail
  detail=$(printf '%s' "$1" | tr -d '"\\' | tr '\r\n\t' '   ' | cut -c1-300) || detail="(detail unavailable)"
  printf '%s\n' "{\"hookSpecificOutput\":{\"hookEventName\":\"PreToolUse\",\"permissionDecision\":\"deny\",\"permissionDecisionReason\":\"GATE FAILED CLOSED — the law 17 push gate could not judge this command, so it refuses rather than guesses (nothing was consumed). ${detail}\"}}"
  printf 'GATE FAILED CLOSED — %s\n' "$detail" >&2
  exit 2
}
trap 'fail_closed "unexpected error in the hook wrapper (bash line $LINENO)"' ERR

INPUT=$(cat) || INPUT=""

# Workspace root: the harness sets CLAUDE_PROJECT_DIR; otherwise this hook lives
# at <root>/.claude/hooks/, so two levels up is the root.
ROOT="${CLAUDE_PROJECT_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"

# The gate is written in python3 (no third-party imports). Without python3 the
# gate cannot judge ANY command, so it fails closed on all of them (WO-003; the
# WO-001 wrapper let non-push text through unjudged).
command -v python3 >/dev/null 2>&1 \
  || fail_closed "python3 is not installed, so the gate cannot evaluate any command. Install python3, or have the principal run this command by hand."

# The judge lives in a function: bash 3.2 cannot parse a heredoc with backticks
# directly inside $(…), but parses it fine as a function body.
gate() {
python3 - "$INPUT" "$ROOT" <<'PY'
import json, os, re, shlex, subprocess, sys, time

ROOT    = (sys.argv[2] if len(sys.argv) > 2 else "") or os.getcwd()
GRANT   = os.path.join(ROOT, ".jarvis", "run", "PUSH_GRANT")
PUSHLOG = os.path.join(ROOT, ".jarvis", "run", "push-log")
CLI     = os.path.join(ROOT, ".jarvis", "bin", "gauntlet")
TTL     = 600
MAINLINE = {"main", "master", "dev", "development", "trunk", "release", "prod", "production"}

def out(decision, reason):
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": decision,
        "permissionDecisionReason": reason}}))
    sys.exit(0)

def allow():
    """The ONLY way a command passes: an affirmative verdict the wrapper checks
       for byte-for-byte. Silence, a crash or anything else is a deny."""
    print("ALLOW")
    sys.exit(0)

# The payload is judged, never assumed: a payload this gate cannot read is a
# DENY (WO-003) — the old `except: exit 0` was a silent allow (HOWARD F3).
# Non-Bash tools are not this gate's class: identify the tool FIRST, then require
# Bash's command field — otherwise a Read/Edit payload (no `command`) falsely
# fails closed before the tool check (WO-003 F1 regression).
try:
    payload = json.loads(sys.argv[1] if len(sys.argv) > 1 else "")
    if not isinstance(payload, dict):
        raise TypeError("payload is not a JSON object")
    tool = payload.get("tool_name") or "Bash"
    if tool != "Bash":
        allow()                     # another tool's payload: not this gate's class
    cmd = payload["tool_input"]["command"]
    if not isinstance(cmd, str):
        raise TypeError("tool_input.command is not a string")
except Exception as e:
    out("deny", "GATE FAILED CLOSED — the hook payload could not be read (%s: %s), so the "
                "law 17 push gate cannot judge this command and refuses rather than guesses. "
                "Nothing was consumed." % (type(e).__name__, str(e)[:120]))

SEP = r'(?:^|[;&|(\n]|\$\()\s*'
GITPUSH  = r'git\s+(?:(?:-C|-c)\s+\S+\s+|--\S+(?:=\S+)?\s+)*push'
ANY_PUSH = re.compile(SEP + GITPUSH + r'(?:\s|$)')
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
# A gated word anywhere in a wrapped string (no separator anchoring — the text
# may be a glued fragment). Run-time composition is refused ONLY when one of
# these is present; `eval "$(brew shellenv)"` and friends must stay silent.
# gh: destroy + grant-gated families (merge/release/api) — read-only gh stays out.
TOKEN    = re.compile(r'(?<![\w-])' + GITPUSH + r'(?![\w-])'
                      r'|(?<![\w./-])(?:ssh|scp|sftp|rsync|sudo)(?![\w-])'
                      r'|(?<![\w-])gh\s+(?:repo\s+delete|pr\s+merge|release|api)(?![\w-])')
CFLAG    = re.compile(r'^-[A-Za-z]*c[A-Za-z]*$')   # short-option cluster carrying -c
MAXDEPTH = 5
ANSI     = {'n': '\n', 't': '\t', 'r': '\r', 'a': '\a', 'b': '\b', 'f': '\f', 'v': '\v',
            'e': '\x1b', 'E': '\x1b', '\\': '\\', "'": "'", '"': '"', '?': '?', '0': '\0'}

# GitHub CLI (WO-003 G) — SEP-anchored `gh` at a command position.
GH_AT           = re.compile(SEP + r'gh(?=\s|$)')
GH_MUT_METHODS  = frozenset({'POST', 'PUT', 'PATCH', 'DELETE'})
GH_API_VALUED   = frozenset({
    '-X', '--method', '-F', '-f', '-H', '--header', '--hostname',
    '-q', '--jq', '-t', '--template', '--cache', '--input',
    '-R', '--raw-field', '--field',
})
# Destroy-class via REST: DELETE repos/<owner>/<repo> (no further path).
GH_REPO_API_PATH = re.compile(r'^repos/[^/]+/[^/]+/?$')

pushes = []          # (statement, context_text) for every push found at any depth
gh_gated = []        # statement texts for grant-gated gh mutations

def refuse_wrapped(why, frag):
    out("deny", "WRAPPED COMMAND REFUSED — a shell/eval wrapper carries a command "
                "string this gate cannot confidently resolve (" + why + "):\n  "
                + frag.strip()[:160] + "\nThe gate refuses rather than guesses "
                "(law 17). Run the inner command directly — unwrapped — so it can "
                "be judged. No grant was consumed.")

def deny_gh_repo_delete(seg):
    out("deny",
        "GITHUB REPO DELETE REFUSED — `gh repo delete` (and destroy-class "
        "`gh api` DELETE of repos/<owner>/<repo>) is hard-denied. A push grant "
        "does NOT clear this. The principal deletes repositories by hand, "
        "outside this gate. Command:\n  " + seg.strip()[:200])

def gh_api_method_path(api_args):
    """Parse `gh api` argv after the `api` token → (METHOD, path_or_None)."""
    method, path, i = 'GET', None, 0
    while i < len(api_args):
        t = api_args[i]
        if t in ('-X', '--method') and i + 1 < len(api_args):
            method = api_args[i + 1].upper(); i += 2; continue
        if t.startswith('--method='):
            method = t.split('=', 1)[1].upper(); i += 1; continue
        if t.startswith('-X') and len(t) > 2:
            method = t[2:].upper(); i += 1; continue
        if t.startswith('-') and t != '-':
            if '=' in t:
                i += 1; continue
            if t in GH_API_VALUED and i + 1 < len(api_args) and not api_args[i + 1].startswith('-'):
                i += 2; continue
            i += 1; continue
        path = t
        break
    return method, path

def classify_gh(seg):
    """'hard' (destroy), 'gate' (needs PUSH_GRANT), or None (read-only / other)."""
    try:
        toks = shlex.split(seg)
    except Exception:
        toks = seg.split()
    if 'gh' not in toks:
        return None
    rest = toks[toks.index('gh') + 1:]
    if not rest:
        return None
    if len(rest) >= 2 and rest[0] == 'repo' and rest[1] == 'delete':
        return 'hard'
    if len(rest) >= 2 and rest[0] == 'pr' and rest[1] == 'merge':
        return 'gate'
    if rest[0] == 'release':
        return 'gate'                       # whole family — create/upload/delete/…
    if rest[0] == 'api':
        method, path = gh_api_method_path(rest[1:])
        if method not in GH_MUT_METHODS:
            return None                     # default GET / explicit read
        if method == 'DELETE' and path:
            # gh accepts /repos/...; strip one leading slash so destroy-class
            # matches (EDITH F-A2). Trailing slash already covered by regex.
            norm = path[1:] if path.startswith('/') else path
            if GH_REPO_API_PATH.match(norm):
                return 'hard'               # destroy-class via REST
        return 'gate'
    return None

def join_continuations(text):
    """Bash line continuation: a backslash immediately before a newline is
       removed (with the newline), joining the lines. Applied at the top level
       before SEP/statement_of/ANY_PUSH so a continued mainline push is seen as
       the mainline push the shell will run (EDITH WO-002 §7 / WO-003 C). The
       same drop already happens inside quoted -c words via shell_word()."""
    return text.replace('\\\n', '')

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
    cds = [c.strip('"\'') for c in
           re.findall(r'(?:^|[;&|(\n])\s*cd\s+(\S+|"[^"]*"|\'[^\']*\')', text)]
    if len(set(cds)) > 1:                 # outer cd vs inner cd: refuse, don't guess
        return "<unresolvable: several cd targets: " + ", ".join(cds) + ">"
    if cds:
        return cds[0]
    return payload.get("cwd") or os.getcwd()

def git(d, *args):
    try:
        r = subprocess.run(["git", "-C", d, *args], capture_output=True, text=True, timeout=3)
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

def ansi_c(body):
    """$'…' (ANSI-C quoting) is static — decode it instead of refusing it."""
    def rep(m):
        s = m.group(1)
        if s[0] == 'x' and len(s) > 1:      return chr(int(s[1:], 16))
        if s[0] in 'uU' and len(s) > 1:     return chr(int(s[1:], 16))
        if s[0] in '01234567':              return chr(int(s, 8) & 0xFF)
        return ANSI.get(s, '\\' + s)
    return re.sub(r'\\(x[0-9A-Fa-f]{1,2}|u[0-9A-Fa-f]{1,4}|U[0-9A-Fa-f]{1,8}|[0-7]{1,3}|.)',
                  rep, body, flags=re.S)

def subst_end(s, j):
    """End (exclusive) of the $(…) / ${…} / `…` starting at s[j]; -1 if open."""
    if s[j] == '`':
        k = s.find('`', j + 1)
        return -1 if k < 0 else k + 1
    open_, close = ('(', ')') if s[j + 1] == '(' else ('{', '}')
    depth, k = 0, j + 1
    while k < len(s):
        if s[k] == open_:    depth += 1
        elif s[k] == close:
            depth -= 1
            if depth == 0:
                return k + 1
        k += 1
    return -1

def shell_word(tail, i):
    """Glue ONE shell word starting at tail[i] exactly as the shell glues it:
       every adjacent "…" '…' $'…' bare and \\-escaped segment becomes one
       string ('a'"b"c, git\\ push, 'x'$'\\n''y'). Judging only the first
       segment let the rest ride through unseen (EDITH, WO-002 rework).
       Returns (word, end) — or (None, why) when a quote/substitution is open.
       Substitution bodies are kept verbatim so TOKEN can see inside them."""
    n = len(tail); parts = []; j = i
    while j < n and tail[j] not in ' \t\n;&|()<>':
        ch = tail[j]
        if ch == "'":
            k = tail.find("'", j + 1)
            if k < 0:
                return None, 'an unterminated single quote'
            parts.append(tail[j + 1:k]); j = k + 1
        elif tail.startswith("$'", j):
            m = re.match(r"\$'((?:[^'\\]|\\.)*)'", tail[j:], re.S)
            if not m:
                return None, 'an unterminated single quote'
            parts.append(ansi_c(m.group(1))); j += m.end()
        elif ch == '"' or tail.startswith('$"', j):
            j += 2 if ch == '$' else 1
            while j < n and tail[j] != '"':
                if tail[j] == '\\' and j + 1 < n:
                    nxt = tail[j + 1]
                    if nxt != '\n':
                        parts.append(nxt if nxt in '$`"\\' else tail[j:j + 2])
                    j += 2
                elif tail.startswith('$(', j) or tail.startswith('${', j) or tail[j] == '`':
                    k = subst_end(tail, j)
                    if k < 0:
                        return None, 'an unterminated substitution'
                    parts.append(tail[j:k]); j = k
                else:
                    parts.append(tail[j]); j += 1
            if j >= n:
                return None, 'an unterminated double quote'
            j += 1
        elif ch == '\\':
            if j + 1 < n and tail[j + 1] != '\n':
                parts.append(tail[j + 1])
            j += 2
        elif tail.startswith('$(', j) or tail.startswith('${', j) or ch == '`':
            k = subst_end(tail, j)
            if k < 0:
                return None, 'an unterminated substitution'
            parts.append(tail[j:k]); j = k
        else:
            parts.append(ch); j += 1
    return ''.join(parts), j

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
        # the operand is ONE shell word — glue every adjacent segment of it
        word, end = shell_word(tail, i)
        if word is None:
            return ('refuse', end, i, n)
        return (('inner' if saw_c else 'noc'), word, i, end)
    if saw_c:
        return ('refuse', 'no command string follows -c', 0, n)
    return ('noc', '', 0, n)

def scan(text, depth, parents=()):
    """The hard-deny sweep over one command text — wrapped strings included —
       plus push collection. Denies exit immediately; NO allow decision here,
       so every deny class is evaluated before any exit-0 path can run.
       `parents`: the enclosing texts up to the wrapper, outermost first — a
       bare push inside a wrapper is resolved against the outer `cd` too."""
    if depth >= MAXDEPTH:
        refuse_wrapped("wrappers nested too deep to resolve", text)
    if SUDO.search(text):
        out("deny", "sudo is hard-denied by charter law 17.")
    if REMOTE.search(text) or WRAPPED.search(text):
        out("deny",
            "REMOTE SHELL REFUSED — law 17: entering another host is the principal's "
            "own act; this gate has no grant path for it. Command:\n  "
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
        if EXPAND.search(inner) and TOKEN.search(inner):
            refuse_wrapped("its command string names a push, remote shell, or gated "
                           "gh mutation but is composed only at run time "
                           "($-expansion or backticks)",
                           text[m.start():hi])
        for k in range(lo, hi):
            masked[k] = ' '
        scan(inner, depth + 1, parents + (text[:m.start()],))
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
            if TOKEN.search(rest):
                refuse_wrapped("eval of a push, remote shell, or gated gh mutation "
                               "composed only at run time", rest)
            continue                # run-time text naming nothing gated: benign
        try:
            inner = ' '.join(shlex.split(rest))
        except Exception:
            refuse_wrapped("an eval argument that cannot be parsed", rest)
        for k in range(lo, hi):
            masked[k] = ' '
        scan(inner, depth + 1, parents + (text2[:m.start()],))
    mtext = ''.join(masked)
    for m in ANY_PUSH.finditer(mtext):
        # context = every enclosing text up to the wrapper, then this text up
        # to the push: a `cd` AFTER the push never decides where it runs.
        pushes.append((statement_of(mtext, m), '\n'.join(parents + (mtext[:m.start()],))))
    for m in GH_AT.finditer(mtext):
        seg = statement_of(mtext, m)
        kind = classify_gh(seg)
        if kind == 'hard':
            deny_gh_repo_delete(seg)
        if kind == 'gate':
            gh_gated.append(seg)

def _store_api_dir():
    """Locate sidecars/cockpit/api (installed kit or kit-as-ROOT). None if absent."""
    for cand in (
        os.path.join(ROOT, ".jarvis", "kit", "sidecars", "cockpit", "api"),
        os.path.join(ROOT, "kit", "sidecars", "cockpit", "api"),
        os.path.join(ROOT, "sidecars", "cockpit", "api"),
    ):
        if os.path.isfile(os.path.join(cand, "store.py")):
            return cand
    return None

def _consume_db_pre_push():
    """Best-effort: mark pending pre_push approval consumed via store.consume_approval.
       Never raises — missing API/DB is the WO-002 file-only path. Loud log on failure."""
    api = _store_api_dir()
    if not api:
        return None
    wr = os.path.join(ROOT, ".jarvis")
    try:
        if api not in sys.path:
            sys.path.insert(0, api)
        from pathlib import Path
        from store import consume_approval
        return consume_approval(Path(wr), kind="pre_push")
    except Exception as e:
        msg = ("APPROVAL DB CONSUME FAILED — file token still governs; do not re-open "
               "this push if the file was already spent. %s: %s"
               % (type(e).__name__, str(e)[:160]))
        print(msg, file=sys.stderr)
        try:
            os.makedirs(os.path.dirname(PUSHLOG), exist_ok=True)
            with open(PUSHLOG, "a") as f:
                f.write("%s | %s\n" % (time.strftime('%Y-%m-%d %H:%M:%S'), msg))
        except Exception:
            pass
        return None

def consume_grant_or_deny():
    """Shared one-shot grant path for a single push OR a single gated gh action.
       Consumes the token on sight (expired or not); logs only when still fresh.
       Order: control.db approval first (when available), then PUSH_GRANT file."""
    if os.path.exists(GRANT):
        age = time.time() - os.path.getmtime(GRANT)
        try:
            reason = open(GRANT).read().strip() or "(no reason recorded)"
        except Exception:
            reason = "(unreadable)"
        # DB first (pending pre_push → status=consumed), then file — see header.
        _consume_db_pre_push()
        os.remove(GRANT)                       # CONSUMED — one action, one grant
        if age <= TTL:
            try:
                os.makedirs(os.path.dirname(PUSHLOG), exist_ok=True)
                with open(PUSHLOG, "a") as f:
                    f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} | GRANTED ({int(age)}s old) "
                            f"| {reason} | {' '.join(cmd.split())[:300]}\n")
            except Exception:
                pass
            allow()                            # granted: the wrapper stays silent
        out("deny", f"PUSH REFUSED — the grant was {int(age//60)}m old and grants expire "
                    f"after {TTL//60}m. It has been cleared. Ask the principal again.")

    out("deny",
        "PUSH REFUSED — law 3 / law 17: the principal authorises each push or "
        "mutating GitHub CLI action freshly, via a one-shot grant.\n"
        "No grant is open. If the principal has JUST asked for this action, open a "
        "one-shot grant and retry:\n"
        f"  {CLI} push-ok \"<what is being done and why>\"\n"
        "The grant covers ONE gated action (one push, or one mutating gh), expires "
        "in 10 minutes, and is consumed on use. Mainline, force-pushes, and "
        "`gh repo delete` / destroy-class `gh api` DELETE are refused even with a grant.")

def judge():
    # ── phase 0: join bash line continuations before any SEP/\n split ────────
    text = join_continuations(cmd)

    # ── phase 1: hard-deny sweep of the ENTIRE command, wrappers included ────
    scan(text, 0)

    # ── phase 2: grant-gated actions — reached only with zero hard denials ───
    n_gated = len(pushes) + len(gh_gated)
    if n_gated == 0:
        return
    # one grant = one gated action: N pushes and/or gated gh mutations must not
    # consume one grant and run all N. Counted and refused BEFORE any grant touch.
    if n_gated > 1:
        out("deny", f"MULTIPLE PUSHES REFUSED — this command contains {n_gated} grant-gated "
                    "actions (git push and/or mutating gh), and one grant covers one push "
                    "(or one mutating gh action) — split the commands and run each "
                    "separately, each against its own fresh grant. No grant was consumed.")

    # Single gated gh mutation (no push): same token, same consume, same log.
    if not pushes:
        consume_grant_or_deny()
        return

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
    consume_grant_or_deny()

# Any exception the judge raises is a DENY, never a crash the harness would
# treat as "non-blocking, proceed" (HOWARD F3). SystemExit from out()/allow()
# is not an Exception and passes through untouched.
try:
    judge()
except Exception as e:
    out("deny", "GATE FAILED CLOSED — the push gate's judge raised %s: %s. It refuses "
                "rather than guesses; nothing was consumed. Command:\n  %s"
                % (type(e).__name__, str(e)[:160], cmd.strip()[:200]))

# everything else → the affirmative ALLOW, so the wrapper stays silent and the
# blanket allow keeps the day promptless.
allow()
PY
}
VERDICT=$(gate) || fail_closed "the gate's judge did not complete (python3 exit status $?)"

case "$VERDICT" in
  ALLOW)                      exit 0 ;;                          # silent → normal permission flow
  '{"hookSpecificOutput"'*)   printf '%s\n' "$VERDICT"; exit 0 ;; # a judged deny (proven-live path)
  *)                          fail_closed "the judge returned no verdict: ${VERDICT:-<empty>}" ;;
esac
