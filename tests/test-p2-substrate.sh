#!/usr/bin/env bash
# test-p2-substrate.sh — Phase 2 substrate gate
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
KIT="$(cd "$HERE/.." && pwd)"
API="$KIT/sidecars/cockpit/api"

cd "$API"
python3 -m pytest test_store.py test_p2_substrate.py -q
echo "P2 substrate: ALL PASS"
