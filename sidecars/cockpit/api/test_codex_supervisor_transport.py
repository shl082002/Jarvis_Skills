"""Dedicated supervisor HTTP/auth/idempotency/process ownership tests."""
from __future__ import annotations

import json
import os
import stat
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from mission_service import MissionFeatures, configured_mission_service
from providers.base import (
    JsonRpcId, ProviderContinuationReceipt, ProviderInteractionReceipt, ProviderInterruptReceipt,
    ProviderStartReceipt, ProviderUnavailable,
)
from providers.codex.daemon import InteractionInbox, build_server, ensure_token_file, serve
from providers.codex.protocol import PINNED_CODEX_CLI_VERSION, ProtocolCompatibility
from providers.codex.transport import CodexSupervisorClient, validate_token_file
from providers.codex.transport import HEALTH_TIMEOUT_SECONDS, SupervisorHealthCache


class FakeOwnedProvider:
    def __init__(self, *, delay: float = 0, epoch: str = "transport-test") -> None:
        self.starts = 0
        self.responses = 0
        self.response_ids: list[JsonRpcId] = []
        self.stopped = False
        self.delay = delay
        self.epoch = epoch
        self.last_start: dict[str, str] = {}

    def health(self) -> dict:
        return {"state": "ready", "provider": "codex", "protocol_version": PINNED_CODEX_CLI_VERSION,
                "connection_epoch": self.epoch}

    def start_mission(self, *, mission_id: str, cwd: str, objective: str,
                      idempotency_key: str, persona_prompt: str = "",
                      persona_digest: str = "") -> ProviderStartReceipt:
        self.starts += 1
        self.last_start = {"objective": objective, "persona_prompt": persona_prompt,
                           "persona_digest": persona_digest}
        if self.delay:
            time.sleep(self.delay)
        manifest = ProtocolCompatibility.pinned_manifest()
        return ProviderStartReceipt(
            provider="codex", protocol_version=PINNED_CODEX_CLI_VERSION,
            thread_id=f"thread-{mission_id}", turn_id=f"turn-{mission_id}",
            connection_epoch=self.epoch, initialized_user_agent=f"Codex Desktop/{PINNED_CODEX_CLI_VERSION}",
            schema_digest=manifest["aggregate_sha256"],
            observations=({"method": "turn/started", "params": {"threadId": f"thread-{mission_id}"}},),
        )

    def respond_interaction(self, *, provider_request_id: JsonRpcId, interaction_kind: str,
                            response: dict, idempotency_key: str) -> ProviderInteractionReceipt:
        self.responses += 1
        self.response_ids.append(provider_request_id)
        return ProviderInteractionReceipt(
            provider_request_id=provider_request_id, connection_epoch="transport-test",
            written=True, observed_ack=False, receipt=f"stdio-written:{provider_request_id}",
        )

    def interrupt_mission(self, *, thread_id: str, turn_id: str,
                          idempotency_key: str) -> ProviderInterruptReceipt:
        return ProviderInterruptReceipt(thread_id, turn_id, "transport-test", True, False)

    def continue_mission(self, *, thread_id: str, previous_turn_id: str, objective: str,
                         idempotency_key: str) -> ProviderContinuationReceipt:
        return ProviderContinuationReceipt(
            thread_id, previous_turn_id, "turn-next", "transport-test", True,
        )

    def stop(self) -> None:
        self.stopped = True


class RunningServer:
    def __init__(self, root: Path, provider: FakeOwnedProvider, *, state_file: Path | None = None) -> None:
        self.provider = provider
        self.token_file = root / "supervisor.token"
        self.state_file = state_file or root / "supervisor-state.json"
        self.server = build_server(
            provider=provider, token_file=self.token_file, state_file=self.state_file,
            port=0, allow_test_port=True,
        )
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=serve, args=(self.server, provider), daemon=True)
        self.thread.start()
        self.client = CodexSupervisorClient(
            token_file=self.token_file, base_url=f"http://127.0.0.1:{self.port}",
            attempts=2, timeout=2, allow_test_port=True,
        )

    def close(self) -> None:
        self.server.shutdown()
        self.thread.join(timeout=5)
        if self.thread.is_alive():
            raise AssertionError("supervisor HTTP thread did not stop")


class SupervisorTransportTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_token_is_random_owner_only_absolute_and_symlinks_fail(self) -> None:
        token_path = self.root / "run" / "token"
        token = ensure_token_file(token_path)
        self.assertGreaterEqual(len(token), 32)
        self.assertEqual(stat.S_IMODE(token_path.stat().st_mode), 0o600)
        self.assertEqual(validate_token_file(token_path), token)
        token_path.chmod(0o640)
        with self.assertRaises(PermissionError):
            validate_token_file(token_path)
        token_path.chmod(0o600)
        link = self.root / "token-link"
        link.symlink_to(token_path)
        with self.assertRaisesRegex(ValueError, "symlink"):
            validate_token_file(link)
        with self.assertRaisesRegex(ValueError, "absolute"):
            ensure_token_file(Path("relative-token"))

    def test_loopback_transport_health_auth_and_no_cors(self) -> None:
        running = RunningServer(self.root, FakeOwnedProvider())
        try:
            health = running.client.health()
            self.assertEqual(health["state"], "ready")
            request = urllib.request.Request(
                f"http://127.0.0.1:{running.port}/v1/missions/start",
                data=json.dumps({
                    "mission_id": "M-1", "cwd": "/tmp", "objective": "test",
                    "idempotency_key": "start-1",
                }).encode(), headers={"Content-Type": "application/json"}, method="POST",
            )
            with self.assertRaises(urllib.error.HTTPError) as caught:
                urllib.request.urlopen(request, timeout=2)
            self.assertEqual(caught.exception.code, 401)
            self.assertIsNone(caught.exception.headers.get("Access-Control-Allow-Origin"))
        finally:
            running.close()
        self.assertTrue(running.provider.stopped)

    def test_start_is_idempotent_across_transport_and_daemon_restart(self) -> None:
        state = self.root / "state.json"
        first_provider = FakeOwnedProvider()
        first = RunningServer(self.root, first_provider, state_file=state)
        try:
            one = first.client.start_mission(
                mission_id="M-1", cwd="/tmp", objective="test", idempotency_key="start-1"
            )
            two = first.client.start_mission(
                mission_id="M-1", cwd="/tmp", objective="test", idempotency_key="start-1"
            )
            self.assertEqual(one.thread_id, two.thread_id)
            self.assertEqual(first_provider.starts, 1)
        finally:
            first.close()
        self.assertEqual(stat.S_IMODE(state.stat().st_mode), 0o600)

        second_provider = FakeOwnedProvider()
        second = RunningServer(self.root, second_provider, state_file=state)
        try:
            restored = second.client.start_mission(
                mission_id="M-1", cwd="/tmp", objective="test", idempotency_key="start-1"
            )
            self.assertEqual(restored.thread_id, one.thread_id)
            self.assertEqual(second_provider.starts, 0)
        finally:
            second.close()

    def test_concurrent_duplicate_requests_share_one_inflight_command(self) -> None:
        provider = FakeOwnedProvider(delay=0.05)
        running = RunningServer(self.root, provider)
        try:
            def start(_: int) -> str:
                return running.client.start_mission(
                    mission_id="M-concurrent", cwd="/tmp", objective="test",
                    idempotency_key="same-command",
                ).thread_id

            with ThreadPoolExecutor(max_workers=5) as pool:
                threads = list(pool.map(start, range(5)))
            self.assertEqual(set(threads), {"thread-M-concurrent"})
            self.assertEqual(provider.starts, 1)
        finally:
            running.close()

    def test_interaction_response_is_authenticated_typed_and_idempotent(self) -> None:
        provider = FakeOwnedProvider()
        running = RunningServer(self.root, provider)
        try:
            first = running.client.respond_interaction(
                provider_request_id="rpc-q", interaction_kind="question",
                response={"answers": {"project": {"answers": ["AI_Con"]}}}, idempotency_key="answer-1",
            )
            second = running.client.respond_interaction(
                provider_request_id="rpc-q", interaction_kind="question",
                response={"answers": {"project": {"answers": ["AI_Con"]}}}, idempotency_key="answer-1",
            )
            self.assertTrue(first.written)
            self.assertFalse(first.observed_ack)
            self.assertEqual(second.receipt, first.receipt)
            self.assertEqual(provider.responses, 1)
            running.server.interactions.observe({
                "kind": "request", "method": "item/tool/requestUserInput",
                "payload": {"id": "rpc-next", "params": {"turnId": "turn-1"}},
            })
            feed = running.client.interactions(after=0)
            self.assertEqual(feed["cursor"], 1)
            self.assertEqual(feed["items"][0]["observation"]["method"], "item/tool/requestUserInput")
            self.assertEqual(running.client.interactions(after=1)["items"], [])
        finally:
            running.close()

    def test_numeric_zero_interaction_id_reaches_provider_exactly_and_is_idempotent(self) -> None:
        provider = FakeOwnedProvider()
        running = RunningServer(self.root, provider)
        try:
            first = running.client.respond_interaction(
                provider_request_id=0, interaction_kind="approval",
                response={"decision": "decline"}, idempotency_key="numeric-zero",
            )
            duplicate = running.client.respond_interaction(
                provider_request_id=0, interaction_kind="approval",
                response={"decision": "decline"}, idempotency_key="numeric-zero",
            )
            string_zero = running.client.respond_interaction(
                provider_request_id="0", interaction_kind="approval",
                response={"decision": "decline"}, idempotency_key="string-zero",
            )
            self.assertEqual(first.provider_request_id, 0)
            self.assertEqual(duplicate.receipt, first.receipt)
            self.assertEqual(string_zero.provider_request_id, "0")
            self.assertEqual(provider.response_ids, [0, "0"])
            self.assertEqual(provider.responses, 2)
            with self.assertRaisesRegex(ProviderUnavailable, "string or integer"):
                running.client.respond_interaction(
                    provider_request_id=True, interaction_kind="approval",
                    response={"decision": "decline"}, idempotency_key="boolean-id",
                )
        finally:
            running.close()

    def test_interrupt_continue_transport_and_event_inbox_survive_restart(self) -> None:
        running = RunningServer(self.root, FakeOwnedProvider())
        try:
            interrupted = running.client.interrupt_mission(
                thread_id="thread-1", turn_id="turn-1", idempotency_key="interrupt-1",
            )
            continued = running.client.continue_mission(
                thread_id="thread-1", previous_turn_id="turn-1", objective="continue",
                idempotency_key="continue-1",
            )
            self.assertTrue(interrupted.written)
            self.assertFalse(interrupted.observed_interrupted)
            self.assertEqual(continued.thread_id, "thread-1")
            self.assertEqual(continued.turn_id, "turn-next")
        finally:
            port = running.port
            running.close()

        # serve() closes the socket before returning, so an immediate same-port bind succeeds.
        rebound = build_server(
            provider=FakeOwnedProvider(), token_file=self.root / "rebind-token",
            state_file=self.root / "rebind-state", port=port, allow_test_port=True,
        )
        rebound.server_close(); rebound.commands.stop()

        event_file = self.root / "events.json"
        first = InteractionInbox(state_file=event_file)
        first.observe({"method": "turn/completed", "connection_epoch": "epoch-1", "payload": {}})
        restored = InteractionInbox(state_file=event_file)
        self.assertEqual(restored.after(0)["cursor"], 1)
        self.assertEqual(restored.after(0)["items"][0]["observation"]["method"], "turn/completed")

    def test_event_inbox_exposes_cursor_window_and_gap(self) -> None:
        inbox = InteractionInbox(max_items=2)
        for index in range(3):
            inbox.observe({"method": "warning", "connection_epoch": "epoch-1", "payload": {"index": index}})
        feed = inbox.after(0)
        self.assertEqual(feed["oldest_cursor"], 2)
        self.assertEqual(feed["latest_cursor"], 3)
        self.assertTrue(feed["gap"])
        self.assertFalse(inbox.after(1)["gap"])
        self.assertEqual(feed["connection_epoch"], "epoch-1")

    def test_port_collision_refuses_before_service_start(self) -> None:
        token = self.root / "token"
        state = self.root / "state"
        first = build_server(
            provider=FakeOwnedProvider(), token_file=token, state_file=state,
            port=0, allow_test_port=True,
        )
        port = first.server_address[1]
        try:
            with self.assertRaisesRegex(RuntimeError, "refuses occupied port"):
                build_server(
                    provider=FakeOwnedProvider(), token_file=token,
                    state_file=self.root / "other-state", port=port, allow_test_port=True,
                )
        finally:
            first.server_close()
            first.commands.stop()

    def test_client_disconnect_retries_then_reports_unavailable(self) -> None:
        token_path = self.root / "token"
        ensure_token_file(token_path)
        client = CodexSupervisorClient(token_file=token_path, attempts=2)
        with patch("urllib.request.urlopen", side_effect=urllib.error.URLError("connection refused")) as opened:
            health = client.health()
        self.assertEqual(opened.call_count, 1)
        self.assertEqual(health["state"], "unavailable")
        self.assertIn("1 attempts", health["reason"])
        self.assertIsNotNone(health["last_error"])

    def test_health_probe_uses_subsecond_budget_and_cache_never_fakes_ready_after_error(self) -> None:
        token_path = self.root / "token"
        ensure_token_file(token_path)
        cache = SupervisorHealthCache(ttl=60)
        client = CodexSupervisorClient(token_file=token_path, health_cache=cache)

        class Response:
            def __enter__(self): return self
            def __exit__(self, *_): return False
            def read(self): return b'{"state":"ready"}'

        with patch("urllib.request.urlopen", return_value=Response()) as opened:
            first = client.health()
            second = client.health()
        self.assertEqual(first["state"], "ready")
        self.assertEqual(second["probe_state"], "cached")
        self.assertEqual(opened.call_count, 1)
        self.assertEqual(opened.call_args.kwargs["timeout"], HEALTH_TIMEOUT_SECONDS)
        self.assertIsNotNone(first["last_success_at"])

        failing = CodexSupervisorClient(
            token_file=token_path, health_cache=SupervisorHealthCache(ttl=0)
        )
        with patch("urllib.request.urlopen", side_effect=[Response(), urllib.error.URLError("stalled")]):
            good = failing.health()
            bad = failing.health()
        self.assertEqual(good["state"], "ready")
        self.assertEqual(bad["state"], "unavailable")
        self.assertEqual(bad["last_known_state"], "ready")
        self.assertIsNotNone(bad["last_success_at"])
        self.assertIn("stalled", bad["last_error"])

    def test_api_configuration_selects_client_without_spawning_child(self) -> None:
        workroom = self.root / ".jarvis"
        workroom.mkdir()
        token_path = workroom / "run/token"
        with patch.dict(os.environ, {"JARVIS_CODEX_SUPERVISOR_TOKEN_FILE": str(token_path)}):
            service = configured_mission_service(
                workroom, features=MissionFeatures(True, True, False)
            )
        self.assertIsInstance(service.provider, CodexSupervisorClient)
        self.assertFalse(hasattr(service.provider, "start"))
        with patch.dict(os.environ, {"JARVIS_CODEX_SUPERVISOR_URL": "http://0.0.0.0:5681"}):
            invalid = configured_mission_service(
                workroom, features=MissionFeatures(True, True, False)
            )
        self.assertEqual(invalid.provider.health()["state"], "disabled")
        self.assertIn("invalid supervisor configuration", invalid.provider.health()["reason"])


if __name__ == "__main__":
    unittest.main()
