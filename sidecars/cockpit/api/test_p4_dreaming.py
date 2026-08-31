"""Phase 4b dreaming tests."""
from __future__ import annotations

import json
import subprocess
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock

from dreaming import (
    enqueue_exams,
    in_night_window,
    load_queue,
    read_config,
    tick,
    write_work_order_json,
)
from dream_schedule import set_dream
from store import connect
from work_orders import create_work_order, get_work_order, list_work_orders


class P4DreamingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.wr = Path(self.tmp.name)
        (self.wr / "run" / "exams").mkdir(parents=True)
        (self.wr / "bin").mkdir()
        (self.wr / "bin" / "dream").write_text("#!/bin/bash\necho dream\n", encoding="utf-8")
        (self.wr / "bin" / "exam").write_text("#!/bin/bash\necho exam\n", encoding="utf-8")
        self.kit = Path(self.tmp.name) / "kit"
        exams = self.kit / "academy" / "exams" / "recert-pilot"
        exams.mkdir(parents=True)
        rubric = exams / "TEST-001.rubric.yaml"
        rubric.write_text(
            "exam_id: RECERT-TEST-001\nemployee: u\nfixture: fixtures/recert-template\n",
            encoding="utf-8",
        )
        queue = {
            "items": [
                {
                    "exam_id": "RECERT-TEST-001",
                    "employee": "u",
                    "rubric_path": "recert-pilot/TEST-001.rubric.yaml",
                }
            ]
        }
        (self.wr / "dream-queue.json").write_text(json.dumps(queue), encoding="utf-8")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_off_by_default(self) -> None:
        cfg = read_config(self.wr)
        self.assertFalse(cfg["on"])

    def test_night_window_wraps_midnight(self) -> None:
        cfg = {"night_start_hour": 22, "night_end_hour": 6}
        noon = datetime(2026, 8, 31, 12, 0, 0)
        self.assertFalse(in_night_window(cfg, now=noon))
        late = datetime(2026, 8, 31, 23, 0, 0)
        self.assertTrue(in_night_window(cfg, now=late))

    def test_tick_skips_when_disabled(self) -> None:
        report = tick(self.wr, kit_root=self.kit, force=False)
        self.assertEqual(report["skipped"], "disabled")
        self.assertEqual(report["promoted"], [])

    def test_force_enqueues_exam_only(self) -> None:
        create_work_order(self.wr, kind="internal", status="queued", work_order_id="WO-INT")
        report = tick(self.wr, kit_root=self.kit, force=True, runner=self._fake_runner)
        self.assertGreaterEqual(len(report["promoted"]), 1)
        wo = get_work_order(self.wr, report["promoted"][0])
        self.assertEqual(wo["kind"], "exam")
        internal = get_work_order(self.wr, "WO-INT")
        self.assertEqual(internal["status"], "queued")

    def test_claim_and_run_with_mock_exam(self) -> None:
        promoted = enqueue_exams(self.wr, self.kit, cfg={"max_enqueue_per_night": 1})
        self.assertEqual(len(promoted), 1)
        report = tick(self.wr, kit_root=self.kit, force=True, runner=self._fake_runner)
        self.assertEqual(len(report["claimed"]), 1)
        self.assertEqual(len(report["executed"]), 1)
        wo = get_work_order(self.wr, report["claimed"][0])
        self.assertEqual(wo["status"], "verdicted")

    def test_janitor_never_does_this(self) -> None:
        """Document boundary: tier (a) janitor must not enqueue — dreamer does."""
        from janitor import tick as janitor_tick

        create_work_order(self.wr, kind="exam", status="queued", work_order_id="WO-Q")
        j = janitor_tick(self.wr)
        self.assertEqual(j["promoted"], [])
        self.assertEqual(get_work_order(self.wr, "WO-Q")["status"], "queued")

    def test_disarm_persists_off(self) -> None:
        out = set_dream(self.wr, False)
        self.assertFalse(out["on"])

    @staticmethod
    def _fake_runner(cmd: list[str], env: dict[str, str]) -> subprocess.CompletedProcess:
        wo_json = Path(cmd[-1])
        data = json.loads(wo_json.read_text(encoding="utf-8"))
        sandbox = wo_json.parent / "sandbox-mock"
        sandbox.mkdir(exist_ok=True)
        verdict = sandbox / "verdict.json"
        verdict.write_text(
            json.dumps({"result": "pass", "exam_id": data.get("exam_id")}),
            encoding="utf-8",
        )
        data["status"] = "verdicted"
        data["attempt_id"] = "attempt-mock"
        data["sandbox_path"] = str(sandbox)
        data["verdict_path"] = str(verdict)
        wo_json.write_text(json.dumps(data, indent=2), encoding="utf-8")
        return subprocess.CompletedProcess(cmd, 0, stdout="ok", stderr="")


if __name__ == "__main__":
    unittest.main()
