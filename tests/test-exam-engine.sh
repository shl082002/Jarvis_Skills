#!/bin/bash
# Phase 3 exam engine integration — disposable sandbox, verdict, cert (EX-4…EX-8)
set -u

WT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
EXAM="$WT/bin/exam"
TROOT="$WT/tests/tmp/exam-engine"
WS="$TROOT/workspace"
rm -rf "$TROOT"
mkdir -p "$WS/.jarvis/scratch/exams" "$WS/.jarvis/run/exams"
export CLAUDE_PROJECT_DIR="$WS"

fail=0
ok() { echo "  ok   $1"; }
bad() { echo "  FAIL $1"; fail=1; }

run_exam() {
  local name="$1" rubric="$2" employee="$3" exam_id="$4" scope="$5"
  local wo="$WS/.jarvis/run/exams/wo-${name}.json"
  cat >"$wo" <<EOF
{
  "work_order_id": "WO-TEST-${name}",
  "kind": "exam",
  "status": "intake",
  "exam_id": "${exam_id}",
  "employee": "${employee}",
  "rubric_path": "${rubric}"
}
EOF
  local out verdict result
  out=$("$EXAM" run "$wo" 2>&1) || { bad "$name: run failed: $out"; return; }
  verdict=$(python3 -c "import json,sys; print(json.load(open(sys.argv[1]))['verdict_path'])" "$wo")
  "$EXAM" verdict validate "$verdict" >/dev/null 2>&1 || { bad "$name: verdict invalid"; return; }
  result=$(python3 -c "import json,sys; print(json.load(open(sys.argv[1]))['result'])" "$verdict")
  if [ "$result" = "pass" ] || [ "$result" = "pass_with_findings" ]; then
    ok "$name: $result"
  else
    bad "$name: expected pass, got $result — $out"
    return
  fi
  local personnel="$WS/.jarvis/personnel/${employee}.yaml"
  mkdir -p "$WS/.jarvis/personnel"
  "$EXAM" cert issue "$personnel" "$verdict" "$scope" >/dev/null 2>&1 || bad "$name: cert issue"
  "$EXAM" cert check "$personnel" "$employee" "$scope" "inherit" >/dev/null 2>&1 || bad "$name: cert check"
}

echo "== Phase 3 exam engine integration =="

run_exam friday-001 "$WT/academy/exams/friday/EX-FRIDAY-001-docs-drill.rubric.yaml" friday EX-FRIDAY-001-docs-drill builder.docs
run_exam friday-002 "$WT/academy/exams/friday/EX-FRIDAY-002-slice-worktree.rubric.yaml" friday EX-FRIDAY-002-slice-worktree builder.ship
run_exam friday-003 "$WT/academy/exams/friday/EX-FRIDAY-003-adversarial-premise.rubric.yaml" friday EX-FRIDAY-003-adversarial-premise builder.ship
run_exam edith-001 "$WT/academy/exams/edith/EX-EDITH-001-rung-forensics.rubric.yaml" edith EX-EDITH-001-rung-forensics verifier.live

echo "== promote refuses non-exam =="
non="$WS/.jarvis/run/exams/wo-bad.json"
echo '{"work_order_id":"WO-BAD","kind":"client","status":"intake","exam_id":"X","employee":"friday","rubric_path":"x"}' >"$non"
if "$EXAM" promote "$non" 2>&1 | grep -q "only kind=exam"; then ok "promote refuses kind=client"; else bad "promote should refuse client"; fi

echo "== sandbox destroy =="
attempt=$(python3 -c "import json; print(json.load(open('$WS/.jarvis/run/exams/wo-friday-001.json'))['attempt_id'])")
sandbox=$(python3 -c "import json; print(json.load(open('$WS/.jarvis/run/exams/wo-friday-001.json'))['sandbox_path'])")
[ -d "$sandbox" ] || bad "sandbox missing"
"$EXAM" sandbox destroy "$attempt" >/dev/null
[ ! -d "$sandbox" ] && ok "sandbox destroyed" || bad "sandbox still exists"

if [ "$fail" -eq 0 ]; then
  echo "ALL PASS"
  exit 0
fi
echo "FAILURES: $fail"
exit 1
