#!/bin/bash
# WO-001 (A) — concurrency proof for the atomic seat claim in `gauntlet enlist`.
#
# Fires 5 concurrent enlists at 1 free seat and asserts EXACTLY ONE wins,
# across several rounds. Runs against a THROWAWAY root inside this worktree
# (the gauntlet script resolves ROOT as <root>/.jarvis/bin/../.., so we copy
# it into tmp/root/.jarvis/bin/ — the live workroom is never touched).
#
# Usage: bash tests/test-enlist-race.sh   (from the worktree root)
set -u

WT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TROOT="$WT/tests/tmp/enlist-race/root"
ROUNDS=10
RACERS=5

rm -rf "$WT/tests/tmp/enlist-race"
mkdir -p "$TROOT/.jarvis/bin"
cp "$WT/bin/gauntlet" "$TROOT/.jarvis/bin/gauntlet"
chmod +x "$TROOT/.jarvis/bin/gauntlet"
G="$TROOT/.jarvis/bin/gauntlet"
unset CLAUDE_SESSION_ID 2>/dev/null || true

"$G" open "WO-001 race test" >/dev/null || { echo "FATAL: gauntlet open failed"; exit 2; }

fail=0
for round in $(seq 1 "$ROUNDS"); do
  front="racer$round"
  out_dir="$WT/tests/tmp/enlist-race/round$round"
  mkdir -p "$out_dir"
  "$G" summon "$front" "race dummy" none "tests only" 1 >/dev/null \
    || { echo "FATAL: summon $front failed"; exit 2; }

  # fire N concurrent enlists at the one free seat, each with its own sid
  pids=""
  for i in $(seq 1 "$RACERS"); do
    ( "$G" enlist "$front" "" none "" "sid-r${round}-$i" \
        > "$out_dir/racer$i.out" 2>&1
      echo $? > "$out_dir/racer$i.rc" ) &
    pids="$pids $!"
  done
  wait $pids

  wins=0; denies=0; winner=""
  for i in $(seq 1 "$RACERS"); do
    rc=$(cat "$out_dir/racer$i.rc")
    if [ "$rc" = "0" ]; then wins=$((wins+1)); winner="sid-r${round}-$i"
    else
      grep -q "DENIED" "$out_dir/racer$i.out" && denies=$((denies+1))
    fi
  done

  claim=$(head -n1 "$TROOT/.jarvis/run/claims/$front" 2>/dev/null || echo "MISSING")
  rev=$(head -n1 "$TROOT/.jarvis/run/sessions/$winner" 2>/dev/null || echo "MISSING")
  sess_count=$(ls "$TROOT/.jarvis/run/sessions/" 2>/dev/null | grep -c "^sid-r${round}-" || true)

  status="OK"
  [ "$wins" -eq 1 ] || { status="FAIL(wins=$wins)"; fail=1; }
  [ "$denies" -eq $((RACERS-1)) ] || { status="$status FAIL(clean-denies=$denies, want $((RACERS-1)))"; fail=1; }
  [ "$claim" = "$winner" ] || { status="$status FAIL(claims/$front='$claim' != winner '$winner')"; fail=1; }
  [ "$rev" = "$front" ] || { status="$status FAIL(sessions/$winner='$rev' != '$front')"; fail=1; }
  [ "$sess_count" = "1" ] || { status="$status FAIL(reverse-map entries=$sess_count, want 1)"; fail=1; }

  echo "round $round: $RACERS racers -> wins=$wins denies=$denies winner=$winner claim=$claim reverse=$rev  [$status]"
done

echo ""
if [ "$fail" -eq 0 ]; then
  echo "PASS — every round: exactly 1 winner, $((RACERS-1)) clean DENIED refusals, forward+reverse maps consistent."
else
  echo "FAIL — see rounds above."
fi
exit "$fail"
