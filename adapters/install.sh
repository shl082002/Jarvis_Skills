#!/usr/bin/env bash
# Jarvis Skills installer — wires the kit into a target project.
# Usage: install.sh <claude|cursor|codex|generic> [target-project-dir]
# Run from anywhere; target defaults to the current directory.
#
# PORTABILITY: every harness gets the same workroom + .jarvis/kit/ (agents,
# commands, skills, assets). Claude/Cursor extras are *projections* of that
# kit, not a second copy of the truth. New skills/commands are picked up by
# the globs below — do not add per-skill install lines. New *kinds* of
# artifact (sidecars, extra bins): see adapters/adding-surface.md.
set -euo pipefail

HARNESS="${1:-}"
TARGET="$(cd "${2:-.}" && pwd)"
KIT="$(cd "$(dirname "$0")/.." && pwd)"
COCKPIT_PORT_RAW="${JARVIS_COCKPIT_PORT:-3847}"

if [[ ! "$HARNESS" =~ ^(claude|cursor|codex|generic)$ ]]; then
  echo "Usage: install.sh <claude|cursor|codex|generic> [target-project-dir]" >&2
  exit 1
fi

validate_cockpit_port() {
  if [[ ! "$COCKPIT_PORT_RAW" =~ ^[0-9]+$ ]]; then
    echo "refusing install: JARVIS_COCKPIT_PORT must be a decimal integer from 1 to 65535" >&2
    exit 1
  fi
  if ! awk -v port="$COCKPIT_PORT_RAW" 'BEGIN { exit !(port >= 1 && port <= 65535) }'; then
    echo "refusing install: JARVIS_COCKPIT_PORT must be from 1 to 65535" >&2
    exit 1
  fi
  COCKPIT_PORT="$(awk -v port="$COCKPIT_PORT_RAW" 'BEGIN { printf "%d", port }')"
}

validate_existing_cockpit_service() {
  local registry="$TARGET/.jarvis/services.yml"
  [[ -f "$registry" ]] || return 0
  local count port command expected
  count="$(awk '/^cockpit:[[:space:]]*$/ { count++ } END { print count + 0 }' "$registry")"
  [[ "$count" -gt 0 ]] || return 0
  if [[ "$count" -ne 1 ]]; then
    echo "refusing install: services.yml must contain at most one cockpit service" >&2
    exit 1
  fi
  port="$(awk '
    /^cockpit:[[:space:]]*$/ { in_service=1; next }
    /^[A-Za-z0-9_-]+:[[:space:]]*$/ { in_service=0 }
    in_service && /^[[:space:]]+port:/ { sub(/^[[:space:]]+port:[[:space:]]*/, ""); print; exit }
  ' "$registry")"
  command="$(awk '
    /^cockpit:[[:space:]]*$/ { in_service=1; next }
    /^[A-Za-z0-9_-]+:[[:space:]]*$/ { in_service=0 }
    in_service && /^[[:space:]]+cmd:/ { sub(/^[[:space:]]+cmd:[[:space:]]*/, ""); print; exit }
  ' "$registry")"
  expected="env COCKPIT_PORT=$COCKPIT_PORT .jarvis/bin/cockpit serve .jarvis"
  if [[ "$port" != "$COCKPIT_PORT" || "$command" != "$expected" ]]; then
    echo "refusing install: existing cockpit service does not match requested port $COCKPIT_PORT" >&2
    exit 1
  fi
}

# Validate the requested port and any existing registry contract before the
# installer creates, refreshes, or stages a single target file.
validate_cockpit_port
validate_existing_cockpit_service

validate_existing_codex_control_plane() {
  [[ "$HARNESS" == "codex" ]] || return 0
  command -v python3 >/dev/null 2>&1 || {
    echo "Codex install requires python3 to establish the tracker safety policy" >&2
    exit 1
  }
  [[ -d "$TARGET/PCR_DOCS" ]] || {
    echo "refusing Codex/PCR install: PCR_DOCS directory is missing" >&2
    exit 1
  }
  local config="$TARGET/.jarvis/control-plane.json"
  [[ -f "$config" ]] || return 0
  python3 - "$config" <<'PY'
import json
import sys

path = sys.argv[1]
with open(path, encoding="utf-8") as handle:
    current = json.load(handle)
tracker = current.get("tracker") if isinstance(current, dict) else None
if (
    not isinstance(current, dict)
    or current.get("mode") != "codex-pcr"
    or current.get("durable_authority") != "PCR_DOCS"
    or not isinstance(tracker, dict)
    or tracker.get("mode") != "legacy-read-only"
):
    raise SystemExit(
        "refusing Codex install: existing control-plane.json does not freeze "
        "TRACKER.md or name PCR_DOCS as durable authority"
    )
PY
}

# Refuse an incompatible Codex policy before the installer writes anything.
validate_existing_codex_control_plane

echo "Installing Jarvis Skills ($HARNESS) into: $TARGET"

# ---- The workroom (all harnesses) -------------------------------------------
mkdir -p "$TARGET/.jarvis/memory" "$TARGET/.jarvis/chronicle" "$TARGET/.jarvis/reports" \
         "$TARGET/.jarvis/bin" "$TARGET/.jarvis/logs" "$TARGET/.jarvis/run" \
         "$TARGET/.jarvis/live" "$TARGET/.jarvis/inbox" "$TARGET/.jarvis/evidence"

stub() { [[ -f "$1" ]] || printf '%s\n' "$2" > "$1"; }

# Butler scripts are kit-owned code — refreshed on every install.
for b in svc gauntlet heimdall cockpit voice-inbox voice-say browse-env morning-open; do
  if [[ -f "$KIT/bin/$b" ]]; then
    cp "$KIT/bin/$b" "$TARGET/.jarvis/bin/$b"
    chmod +x "$TARGET/.jarvis/bin/$b"
  fi
done

# NB: no gauntlet.repos stub on purpose — with no config the gauntlet auto-detects
# sibling git repos and their dev lines. Write one only to override that.

stub "$TARGET/.jarvis/services.yml" "# services.yml — HAPPY's service registry (format: skills/services/SKILL.md)
# example-service:
#   dir: path/from/workspace/root
#   cmd: venv/bin/uvicorn app.main:app --port 8000
#   port: 8000
#   health: http://localhost:8000/health
#   notes: contested ports, env requirements, sharp edges"

ensure_cockpit_service() {
  local registry="$TARGET/.jarvis/services.yml"
  if awk '/^cockpit:[[:space:]]*$/ { found=1 } END { exit(found ? 0 : 1) }' "$registry"; then
    echo "  = services.yml: cockpit already registered on :$COCKPIT_PORT — left untouched"
    return
  fi
  # Append only. Existing entries, order, scalars, and comments remain byte-for-byte.
  printf '%s\n' '' \
    '# Jarvis Mission Control (TCP health only; never self-probe over HTTP).' \
    'cockpit:' \
    '  dir: .' \
    "  cmd: env COCKPIT_PORT=$COCKPIT_PORT .jarvis/bin/cockpit serve .jarvis" \
    "  port: $COCKPIT_PORT" \
    '  wait: 90' \
    '  notes: loopback-only Mission Control; stop through HAPPY or svc, never its own UI' \
    >> "$registry"
  echo "  + services.yml: cockpit :$COCKPIT_PORT appended without rewriting existing entries"
}

ensure_cockpit_service

stub "$TARGET/.jarvis/MEMORY.md" "# MEMORY — index (one line per memory; content lives in memory/)
<!-- - [Title](memory/file.md) — hook for when to open it -->"

stub "$TARGET/.jarvis/LEDGER.md" "# GIT LEDGER — every working branch, per repo (newest first)
<!-- Never rely on recall for branch names. Format: skills/git-ledger/SKILL.md -->"

if [[ "$HARNESS" != "codex" ]]; then
  stub "$TARGET/.jarvis/TRACKER.md" "# TRACKER — the one list · updated: never · next free ID: T-1
## NOW — being worked
## AWAITING — blocked on the principal or external
## NEXT — open, queued
## PARKED — deliberately deferred (each with a revisit condition)
## DONE — recent (pruned at day-close)"
fi

# Broadcast to every running session on every prompt (hooks/policy-notice.sh).
# Keep it SHORT — it is injected many times a day. Empty or absent = silence.
stub "$TARGET/.jarvis/POLICY.md" "# PERMISSION POLICY — live. Edit freely; every session sees it on its next prompt.
- Ordinary commands run without a prompt.
- PUSH is gated (law 17): no push without a fresh one-shot grant —
  \`.jarvis/bin/gauntlet push-ok \"<what and why>\"\`. One grant, one push, 10 minutes.
- Mainline pushes, force-pushes and sudo are refused even with a grant open.
- Remote shells (ssh/scp/sftp/rsync) have no grant path — the principal runs those.
# judgment_library: .jarvis/kit/assets/learning
# heimdall: localhost
# voice: off
# control_plane: sqlite
# verify: on_command"

if [[ "$HARNESS" != "codex" ]]; then
  stub "$TARGET/.jarvis/HANDOVER.md" "# HANDOVER — last updated: NEVER (fresh install)
## 1. Mission
(not yet set — first session should establish it with the principal)
## 2. State of the world
## 3. Next first task
Run the boot ritual; brief the principal; ask what we're building.
## 4. Open decisions
## 5. Landmines
## 6. Where everything is
MEMORY.md · LEDGER.md · chronicle/ · reports/ — all under .jarvis/"
fi

ensure_codex_control_plane() {
  local config="$TARGET/.jarvis/control-plane.json"
  python3 - "$config" <<'PY'
import json
import os
import sys

path = sys.argv[1]
expected = {
    "version": 1,
    "mode": "codex-pcr",
    "durable_authority": "PCR_DOCS",
    "tracker": {"mode": "legacy-read-only"},
    "pcr_root": "../PCR_DOCS",
}
if os.path.exists(path):
    with open(path, encoding="utf-8") as handle:
        current = json.load(handle)
    tracker = current.get("tracker") if isinstance(current, dict) else None
    if (
        not isinstance(current, dict)
        or current.get("mode") != "codex-pcr"
        or current.get("durable_authority") != "PCR_DOCS"
        or not isinstance(tracker, dict)
        or tracker.get("mode") != "legacy-read-only"
    ):
        raise SystemExit(
            "refusing Codex install: existing control-plane.json does not freeze "
            "TRACKER.md or name PCR_DOCS as durable authority"
        )
    print("  = control-plane.json: Codex/PCR safety policy already present")
else:
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(expected, handle, indent=2)
        handle.write("\n")
    os.replace(tmp, path)
    print("  + control-plane.json: PCR authority; legacy tracker read-only")
PY
}

if [[ "$HARNESS" == "codex" ]]; then
  command -v python3 >/dev/null 2>&1 || {
    echo "Codex install requires python3 to establish the tracker safety policy" >&2
    exit 1
  }
  ensure_codex_control_plane
fi

# ---- Portable kit stage (all harnesses) -------------------------------------
# File-first copy so Claude, Cursor, and a raw agent share one tree.
copy_filtered_tree() {
  local source="$1" destination="$2"
  mkdir -p "$destination"
  (
    cd "$source"
    find . \
      \( \( \
        -name .venv -o -name venv -o -name node_modules -o -name __pycache__ -o \
        -name .pytest_cache -o -name .mypy_cache -o -name .ruff_cache -o \
        -name .cache -o -name .tox -o -name .nox -o -name .vite -o \
        -name .parcel-cache -o -name .turbo \
      \) -prune \) -o \
      \( \( -name '*.pyc' -o -name '*.pyo' \) -prune \) -o \
      -print0 | tar --null --no-recursion -T - -cf -
  ) | (
    cd "$destination"
    tar -xf -
  )
}

stage_portable_kit() {
  mkdir -p "$TARGET/.jarvis/kit"
  for root in agents commands skills; do
    rm -rf "$TARGET/.jarvis/kit/$root"
    copy_filtered_tree "$KIT/$root" "$TARGET/.jarvis/kit/$root"
  done
  if [[ -d "$KIT/assets" ]]; then
    rm -rf "$TARGET/.jarvis/kit/assets"
    copy_filtered_tree "$KIT/assets" "$TARGET/.jarvis/kit/assets"
  fi
  if [[ -d "$KIT/sidecars" ]]; then
    rm -rf "$TARGET/.jarvis/kit/sidecars"
    copy_filtered_tree "$KIT/sidecars" "$TARGET/.jarvis/kit/sidecars"
  fi
  if [[ -d "$KIT/bin" ]]; then
    rm -rf "$TARGET/.jarvis/kit/bin"
    copy_filtered_tree "$KIT/bin" "$TARGET/.jarvis/kit/bin"
    chmod +x "$TARGET/.jarvis/kit/bin/"* 2>/dev/null || true
  fi
  echo "  + .jarvis/kit/{agents,commands,skills,assets,sidecars,bin} staged (portable)"
}

# ---- The charter (all harnesses) --------------------------------------------
if [[ ! -f "$TARGET/JARVIS.md" ]]; then
  cp "$KIT/JARVIS.md" "$TARGET/JARVIS.md"
  echo "  + JARVIS.md (edit the House Configuration block!)"
else
  echo "  = JARVIS.md already present — left untouched (amend, never fork)"
fi

# Cursor always-on rule must follow the *installed* charter so House Config
# (principal name, project lines) is not clobbered by the portable default.
cursor_charter_src() {
  if [[ -f "$TARGET/JARVIS.md" ]]; then
    echo "$TARGET/JARVIS.md"
  else
    echo "$KIT/JARVIS.md"
  fi
}

# ---- Wiring the hooks into .claude/settings.json ------------------------------
# MERGE, NEVER OVERWRITE. A target's settings.json may hold permissions, other
# hooks, MCP config, anything — all of it must survive. The rules:
#   · existing file is read and re-written whole; only our hook entries are added
#   · a timestamped .bak is taken before any write
#   · idempotent: a hook already wired (by basename) is left alone, never doubled
#   · ANY doubt — no python3, unreadable/malformed/non-object JSON — and we write
#     nothing at all and fall back to printing the manual block. A broken install
#     is recoverable; a destroyed settings.json is not.
wire_claude_hooks() {
  local settings="$1"
  command -v python3 >/dev/null 2>&1 || return 1
  python3 - "$settings" <<'PY'
import json, os, shutil, sys, time

path = sys.argv[1]

# event, matcher (None = no matcher key), hook scripts in order, timeout or None
WIRING = [
    ("SessionStart",     "startup|resume|clear|compact", ["gauntlet-summon.sh"],                    10),
    ("UserPromptSubmit", None,                           ["gauntlet-reminder.sh",
                                                          "policy-notice.sh"],                    None),
    ("PreToolUse",       "Bash",                         ["guard-push-ssh.sh"],                      10),
]
CMD = "$CLAUDE_PROJECT_DIR/.claude/hooks/%s"

try:
    data = {}
    existed = os.path.exists(path)
    if existed:
        with open(path) as f:
            raw = f.read().strip()
        if raw:
            data = json.loads(raw)          # malformed → exception → shell falls back
    if not isinstance(data, dict):
        raise ValueError("settings.json is not a JSON object")

    hooks = data.setdefault("hooks", {})
    if not isinstance(hooks, dict):
        raise ValueError("existing 'hooks' key is not an object")

    added, kept = [], []
    for event, matcher, scripts, timeout in WIRING:
        entries = hooks.setdefault(event, [])
        if not isinstance(entries, list):
            raise ValueError("existing hooks.%s is not an array" % event)
        for script in scripts:
            # Already wired? Match on basename so a differently-rooted path counts.
            wired = any(
                script in (h.get("command") or "")
                for g in entries if isinstance(g, dict)
                for h in (g.get("hooks") or []) if isinstance(h, dict)
            )
            if wired:
                kept.append("%s/%s" % (event, script))
                continue
            hook = {"type": "command", "command": CMD % script}
            if timeout:
                hook["timeout"] = timeout
            group = next((g for g in entries
                          if isinstance(g, dict) and g.get("matcher") == matcher), None)
            if group is None:
                group = {"hooks": []} if matcher is None else {"matcher": matcher, "hooks": []}
                entries.append(group)
            group.setdefault("hooks", []).append(hook)
            added.append("%s/%s" % (event, script))

    if added:
        if existed:
            shutil.copy2(path, path + ".bak-" + time.strftime("%Y%m%d-%H%M%S"))
        tmp = path + ".tmp"
        with open(tmp, "w") as f:
            json.dump(data, f, indent=2)
            f.write("\n")
        os.replace(tmp, path)               # atomic: never a half-written settings file
        print("wired: " + ", ".join(added))
        if existed:
            print("backup: " + os.path.basename(path) + ".bak-*")
    else:
        print("already wired: " + ", ".join(kept))
    if added and kept:
        print("left as-is: " + ", ".join(kept))
except Exception as e:
    print("merge refused: %s" % e, file=sys.stderr)
    sys.exit(1)
PY
}

# ---- Harness-specific wiring -------------------------------------------------
stage_portable_kit

case "$HARNESS" in
  claude)
    mkdir -p "$TARGET/.claude/agents" "$TARGET/.claude/commands" "$TARGET/.claude/skills"
    cp "$KIT/agents/"*.md "$TARGET/.claude/agents/"
    cp "$KIT/commands/"*.md "$TARGET/.claude/commands/"
    for d in "$KIT/skills/"*/; do
      name="$(basename "$d")"
      mkdir -p "$TARGET/.claude/skills/$name"
      cp "$d/SKILL.md" "$TARGET/.claude/skills/$name/SKILL.md"
    done
    mkdir -p "$TARGET/.claude/hooks"
    cp "$KIT/hooks/"*.sh "$TARGET/.claude/hooks/"
    chmod +x "$TARGET/.claude/hooks/"*.sh
    echo "  + .claude/{agents,commands,skills,hooks} populated (Claude projection)"
    if out="$(wire_claude_hooks "$TARGET/.claude/settings.json")"; then
      printf '%s\n' "$out" | sed 's/^/  + settings.json: /'
      echo "    (merged in place — every pre-existing key was preserved)"
    else
      echo "  ! Could NOT safely merge .claude/settings.json — nothing was written."
      echo "    Needs python3 and a valid JSON object; yours is missing or malformed."
      echo "    Hooks are COPIED but not WIRED — paste the settings.json block from"
      echo "    adapters/claude-code.md (§ Hooks) by hand."
    fi
    echo "  ! Add the charter pointer to CLAUDE.md (see adapters/claude-code.md)"
    echo "  ! New agent types may need a session restart to register"
    echo "  ! Hooks take effect on the NEXT session (settings are read at start)"
    ;;
  cursor)
    mkdir -p "$TARGET/.cursor/rules"
    _charter="$(cursor_charter_src)"
    { printf -- '---\ndescription: The Jarvis operating charter — binds every session\nalwaysApply: true\n---\n\n'
      cat "$_charter"
    } > "$TARGET/.cursor/rules/00-jarvis-charter.mdc"
    echo "  + .cursor/rules/00-jarvis-charter.mdc from $_charter"
    for d in "$KIT/skills/"*/; do
      name="$(basename "$d")"
      desc="$(sed -n 's/^description: //p' "$d/SKILL.md" | head -1)"
      { printf -- '---\ndescription: %s\nalwaysApply: false\n---\n\n' "$desc"
        awk 'NR==1 && /^---$/ {fm=1; next} fm==1 {if (/^---$/) fm=2; next} {print}' "$d/SKILL.md"
      } > "$TARGET/.cursor/rules/$name.mdc"
    done
    echo "  + .cursor/rules populated (charter always-on, skills on-demand)"
    mkdir -p "$TARGET/.cursor/hooks"
    if [[ -f "$KIT/hooks/mc-dispatch-stop.py" ]]; then
      cp "$KIT/hooks/mc-dispatch-stop.py" "$TARGET/.cursor/hooks/mc-dispatch-stop.py"
      chmod +x "$TARGET/.cursor/hooks/mc-dispatch-stop.py"
      echo "  + .cursor/hooks/mc-dispatch-stop.py (Deploy + Telegram ruling wake)"
    fi
    if [[ ! -f "$TARGET/.cursor/hooks.json" ]]; then
      printf '%s\n' '{
  "version": 1,
  "hooks": {
    "stop": [
      {
        "command": ".cursor/hooks/mc-dispatch-stop.py",
        "timeout": 8,
        "loop_limit": 3
      }
    ]
  }
}' > "$TARGET/.cursor/hooks.json"
      echo "  + .cursor/hooks.json (stop hook)"
    else
      echo "  = .cursor/hooks.json already present — left untouched"
    fi
    echo "  + .jarvis/kit already staged for hats/commands (same as Claude/generic)"
    ;;
  codex)
    mkdir -p "$TARGET/.agents/skills"
    added=0
    kept=0
    # Only project the skills that do not establish a competing continuity
    # system. The full kit remains staged for reference under .jarvis/kit.
    for name in browse ideate investigate judgment-library mission-control qa review services verify-live; do
      d="$KIT/skills/$name"
      if [[ -e "$TARGET/.agents/skills/$name" ]]; then
        kept=$((kept + 1))
        continue
      fi
      copy_filtered_tree "$d" "$TARGET/.agents/skills/$name"
      added=$((added + 1))
    done
    echo "  + Codex-compatible skills: $added added, $kept existing left untouched"
    echo "  = tracker/handover/boot/day-close continuity skills remain staged only"
    echo "  = .codex agents/config and existing PCR council skills left untouched"
    echo "  = TRACKER.md is a legacy archive; Mission Control Tasks link to PCR_DOCS"
    ;;
  generic)
    echo "  + generic: .jarvis/kit is the only projection — load JARVIS.md (see adapters/generic.md)"
    ;;
esac

if [[ "$HARNESS" == "codex" ]]; then
  echo "Done. Codex/PCR compatibility active; seed current initiatives explicitly through Mission Control."
else
  echo "Done. First session: run the boot ritual (commands/boot.md)."
fi
