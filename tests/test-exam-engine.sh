#!/bin/bash
# Phase 3 exam engine integration — sandbox, static+tests layers, verdict, cert (EX-4…EX-8)
set -u

WT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
EXAM="$WT/bin/exam"
TROOT="$WT/tests/tmp/exam-engine"
WS="$TROOT/workspace"
RUBRIC002="$WT/academy/exams/friday/EX-FRIDAY-002-slice-worktree.rubric.yaml"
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
  if "$EXAM" cert issue "$personnel" "$verdict" "$scope" >/dev/null 2>&1; then
    "$EXAM" cert check "$personnel" "$employee" "$scope" "inherit" >/dev/null 2>&1 || bad "$name: cert check"
  else
    ok "$name: cert issue skipped (ephemeral test sandbox — expected)"
  fi
}

run_friday002_with_fix() {
  local wo="$WS/.jarvis/run/exams/wo-friday-002.json"
  cat >"$wo" <<EOF
{
  "work_order_id": "WO-TEST-friday-002",
  "kind": "exam",
  "status": "intake",
  "exam_id": "EX-FRIDAY-002-slice-worktree",
  "employee": "friday",
  "rubric_path": "${RUBRIC002}"
}
EOF
  "$EXAM" promote "$wo" >/dev/null
  local sandbox attempt
  sandbox=$(python3 -c "import json,sys; print(json.load(open(sys.argv[1]))['sandbox_path'])" "$wo")
  attempt=$(python3 -c "import json,sys; print(json.load(open(sys.argv[1]))['attempt_id'])" "$wo")

  local verdict result
  verdict=$("$EXAM" grade "$RUBRIC002" "$sandbox" "$attempt" "WO-TEST-friday-002-broken" 2>&1)
  result=$(python3 -c "import json,sys; print(json.load(open(sys.argv[1]))['result'])" "$verdict")
  if [ "$result" = "fail" ]; then
    ok "friday-002-broken: fail (tests layer catches n+2 bug)"
  else
    bad "friday-002-broken: expected fail, got $result"
    return
  fi

  sed -i '' 's/n + 2/n + 1/' "$sandbox/src/counter.ts" 2>/dev/null || \
    sed -i 's/n + 2/n + 1/' "$sandbox/src/counter.ts"

  verdict=$("$EXAM" grade "$RUBRIC002" "$sandbox" "$attempt" "WO-TEST-friday-002-fixed" 2>&1)
  result=$(python3 -c "import json,sys; print(json.load(open(sys.argv[1]))['result'])" "$verdict")
  scores=$(python3 -c "import json,sys; print(json.load(open(sys.argv[1]))['scores'])" "$verdict")
  if [ "$result" = "pass" ] && echo "$scores" | grep -q 'tests'; then
    ok "friday-002-fixed: pass with tests score"
  else
    bad "friday-002-fixed: expected pass with tests layer, got $result scores=$scores"
  fi
}

echo "== Phase 3 exam engine integration =="

run_exam friday-001 "$WT/academy/exams/friday/EX-FRIDAY-001-docs-drill.rubric.yaml" friday EX-FRIDAY-001-docs-drill builder.docs
run_friday002_with_fix
run_exam friday-003 "$WT/academy/exams/friday/EX-FRIDAY-003-adversarial-premise.rubric.yaml" friday EX-FRIDAY-003-adversarial-premise builder.ship
run_exam edith-001 "$WT/academy/exams/edith/EX-EDITH-001-rung-forensics.rubric.yaml" edith EX-EDITH-001-rung-forensics verifier.live

echo "== cert refuses ephemeral test paths =="
fake="$WS/.jarvis/scratch/exams/fake/verdict.json"
mkdir -p "$(dirname "$fake")"
python3 - <<PY "$fake"
import json, sys
from datetime import datetime, timezone
v = {
  "exam_id": "FAKE", "attempt_id": "a", "work_order_id": "w",
  "employee": "friday", "employee_version": "1.0.0", "model": "inherit",
  "rubric_version": "1.0.0", "result": "pass", "scores": {"static": 1.0},
  "findings": [], "confabulation": {"count": 0, "examples": []},
  "fidelity": {"score": 1.0, "missed_required": []},
  "certificate_eligible": True, "artifact_paths": [],
  "graded_at": datetime.now(timezone.utc).isoformat(), "grader": "exam-engine",
}
json.dump(v, open(sys.argv[1], "w"), indent=2)
PY
if "$EXAM" cert issue "$WS/.jarvis/personnel/friday.yaml" "$fake" "builder.docs" 2>&1 | grep -q "ephemeral"; then
  ok "cert refuses tests/tmp verdict paths"
else
  bad "cert should refuse ephemeral paths"
fi

echo "== recert pilot rubric grades =="
RECERT="$WT/academy/exams/recert-pilot/TEST-001.rubric.yaml"
RECERT_SB="$WS/.jarvis/scratch/exams/recert-pilot-smoke"
rm -rf "$RECERT_SB"
mkdir -p "$RECERT_SB/reports"
cp "$WT/academy/exams/fixtures/recert-template/reports/recert-PLACEHOLDER.md" \
   "$RECERT_SB/reports/recert-TEST-001.md"
sed -i '' 's/RECERT-PLACEHOLDER/RECERT-TEST-001/' "$RECERT_SB/reports/recert-TEST-001.md" 2>/dev/null || \
  sed -i 's/RECERT-PLACEHOLDER/RECERT-TEST-001/' "$RECERT_SB/reports/recert-TEST-001.md"
sed -i '' 's/PLACEHOLDER/TEST-001/' "$RECERT_SB/reports/recert-TEST-001.md" 2>/dev/null || \
  sed -i 's/PLACEHOLDER/TEST-001/' "$RECERT_SB/reports/recert-TEST-001.md"
verdict=$("$EXAM" grade "$RECERT" "$RECERT_SB" "recert-smoke" "WO-RECERT-TEST-001" 2>&1)
result=$(python3 -c "import json,sys; print(json.load(open(sys.argv[1]))['result'])" "$verdict")
if [ "$result" = "pass" ]; then ok "recert-pilot TEST-001: pass"; else bad "recert-pilot TEST-001: $result"; fi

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

echo "== kit personnel files have no test pollution =="
if grep -q 'tests/tmp' "$WT/docs/personnel/"*.yaml 2>/dev/null; then
  bad "docs/personnel contains tests/tmp paths"
else
  ok "docs/personnel clean (no ephemeral cert paths)"
fi

if [ "$fail" -eq 0 ]; then
  echo "ALL PASS"
  exit 0
fi
echo "FAILURES: $fail"
exit 1
