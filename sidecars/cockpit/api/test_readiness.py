"""Reload-gap versus wedge readiness contract tests."""
from __future__ import annotations

import unittest

from readiness import ReloadCycle, classify_readiness


class ReadinessTests(unittest.TestCase):
    def test_reload_gap_is_bounded_then_listener_without_health_is_wedged(self) -> None:
        grace = classify_readiness(
            now=103.0, last_health_at=None, reload_started_at=100.0,
            reloader_alive=True, listener_present=False,
        )
        self.assertEqual(grace.state, "reloading")
        self.assertFalse(grace.ready)
        wedged = classify_readiness(
            now=106.0, last_health_at=None, reload_started_at=100.0,
            reloader_alive=True, listener_present=True,
        )
        self.assertEqual(wedged.state, "wedged")
        failed = classify_readiness(
            now=106.0, last_health_at=None, reload_started_at=100.0,
            reloader_alive=False, listener_present=False,
        )
        self.assertEqual(failed.state, "failed")

    def test_deterministic_uvicorn_reload_contract_requires_1012_new_worker_and_same_parent(self) -> None:
        cycle = ReloadCycle(reloader_pid=10, worker_pid=20, started_at=100.0)
        self.assertEqual(cycle.readiness(now=102.0, reloader_alive=True, listener_present=False).state, "reloading")
        cycle.observe_reloader(10)
        cycle.observe_websocket_close(1012)
        cycle.observe_replacement_health(worker_pid=21, observed_at=103.2)
        cycle.observe_websocket_reconnect(worker_pid=21, observed_at=103.25)
        ready = cycle.readiness(now=103.3, reloader_alive=True, listener_present=True)
        self.assertTrue(ready.ready)
        self.assertEqual(ready.state, "ready")
        self.assertTrue(cycle.accepted())

    def test_reload_contract_rejects_wrong_close_old_worker_and_changed_parent(self) -> None:
        cycle = ReloadCycle(reloader_pid=10, worker_pid=20, started_at=100.0)
        with self.assertRaisesRegex(ValueError, "1012"):
            cycle.observe_websocket_close(1000)
        with self.assertRaisesRegex(ValueError, "parent"):
            cycle.observe_reloader(11)
        cycle.observe_websocket_close(1012)
        with self.assertRaisesRegex(ValueError, "before replacement health"):
            cycle.observe_websocket_reconnect(worker_pid=21, observed_at=100.5)
        with self.assertRaisesRegex(ValueError, "different worker"):
            cycle.observe_replacement_health(worker_pid=20, observed_at=101.0)


if __name__ == "__main__":
    unittest.main()
