#!/usr/bin/env bash
# test-p4-phase.sh — Phase 4 lean verification gate (4a+4b+4c)
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
KIT="$(cd "$HERE/.." && pwd)"
API="$KIT/sidecars/cockpit/api"
WR="${JARVIS_WORKROOM:-$(cd "$KIT/.." && pwd)/.jarvis}"

fail=0
ok() { echo "  ok   $1"; }
bad() { echo "  FAIL $1"; fail=1; }

echo "== Phase 4 unit tests =="
cd "$API"
python3 -m unittest test_p4_janitor test_p4_dreaming test_p4_digest -q || fail=1
ok "unit tests"

echo "== Janitor status =="
if "$KIT/bin/janitor" status "$WR" >/dev/null 2>&1; then
  ok "janitor status"
else
  bad "janitor status"
fi

echo "== Dream status =="
if "$KIT/bin/dream" status "$WR" >/dev/null 2>&1; then
  ok "dream status"
else
  bad "dream status"
fi

echo "== Digest write =="
if path=$("$KIT/bin/digest" write "$WR" 2>&1) && [[ -f "$path" ]]; then
  ok "digest write → $path"
else
  bad "digest write"
fi

echo "== Janitor tick invariant (no promote/claim) =="
tick_out=$("$KIT/bin/janitor" tick "$WR" 2>&1 || true)
if echo "$tick_out" | python3 -c "import json,sys; d=json.load(sys.stdin); sys.exit(0 if d.get('promoted')==[] and d.get('claimed')==[] else 1)"; then
  ok "janitor tick tier-a invariant"
else
  bad "janitor tick promoted/claimed not empty: $tick_out"
fi

if [[ "$fail" -eq 0 ]]; then
  echo "PHASE4 LEAN: ALL PASS"
  exit 0
fi
echo "PHASE4 LEAN: FAILURES"
exit 1
