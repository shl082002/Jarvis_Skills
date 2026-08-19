"""Pinned Codex App Server Slice 0 protocol evidence tests."""
from __future__ import annotations

import json
import unittest
from pathlib import Path

from providers.codex.protocol import (
    PINNED_CODEX_CLI_VERSION,
    ProtocolCompatibility,
    ProtocolError,
    normalize_observation,
    parse_jsonrpc_line,
)

HERE = Path(__file__).parent / "providers/codex"


class CodexProtocolTests(unittest.TestCase):
    def fixture_lines(self, name: str) -> list[str]:
        return (HERE / "fixtures" / name).read_text(encoding="utf-8").splitlines()

    def test_all_sanitized_fixtures_parse_and_normalize(self) -> None:
        observations = [
            normalize_observation(line, connection_epoch="fixture-1")
            for name in ("initialize.jsonl", "thread-turn.jsonl", "interactions.jsonl")
            for line in self.fixture_lines(name)
        ]
        self.assertTrue(all(item["schema_version"] == 1 for item in observations))
        self.assertIn("server_request", {item["kind"] for item in observations})
        turn = next(item for item in observations if item["method"] == "turn/started")
        self.assertEqual(turn["thread_id"], "thread-fixture")
        self.assertIsNone(turn["request_id"])

    def test_unknown_notification_is_lossless_and_deterministic(self) -> None:
        raw = '{"method":"future/newEvent","params":{"threadId":"t","value":7}}'
        first = normalize_observation(raw, connection_epoch="epoch-a")
        second = normalize_observation(raw, connection_epoch="epoch-a")
        self.assertEqual(first["payload"]["params"]["value"], 7)
        self.assertEqual(first["dedupe_key"], second["dedupe_key"])
        other = normalize_observation(raw, connection_epoch="epoch-b")
        self.assertNotEqual(first["dedupe_key"], other["dedupe_key"])

    def test_secrets_are_redacted_before_observation(self) -> None:
        raw = json.dumps({
            "method": "warning",
            "params": {
                "authorization": "Bearer abc.def",
                "apiKey": "also-secret",
                "message": "OPENAI_API_KEY=super-secret",
                "nested": {"refresh_token": "never-store"},
            },
        })
        payload = normalize_observation(raw, connection_epoch="e")["payload"]
        self.assertEqual(payload["params"]["authorization"], "[REDACTED]")
        self.assertEqual(payload["params"]["apiKey"], "[REDACTED]")
        self.assertEqual(payload["params"]["message"], "OPENAI_API_KEY=[REDACTED]")
        self.assertEqual(payload["params"]["nested"]["refresh_token"], "[REDACTED]")

    def test_parser_rejects_ambiguous_or_malformed_frames(self) -> None:
        invalid = [
            "", "[]", "{}", '{"id":null,"result":{}}', '{"id":true,"result":{}}',
            '{"id":1,"result":{},"error":{}}',
            '{"method":"turn/started","params":[]}',
            '{"method":"a"}\n{"method":"b"}',
        ]
        for raw in invalid:
            with self.subTest(raw=raw), self.assertRaises(ProtocolError):
                parse_jsonrpc_line(raw)

    def test_command_gate_fails_closed_on_version_schema_or_runtime_drift(self) -> None:
        manifest = ProtocolCompatibility.pinned_manifest()
        exact = ProtocolCompatibility(
            PINNED_CODEX_CLI_VERSION,
            manifest["aggregate_sha256"],
            f"Codex Desktop/{PINNED_CODEX_CLI_VERSION}",
        )
        self.assertTrue(exact.command_gate()[0])
        self.assertFalse(ProtocolCompatibility("newer", manifest["aggregate_sha256"]).command_gate()[0])
        self.assertFalse(ProtocolCompatibility(PINNED_CODEX_CLI_VERSION, "bad").command_gate()[0])
        wrong_agent = ProtocolCompatibility(
            PINNED_CODEX_CLI_VERSION, manifest["aggregate_sha256"], "Codex Desktop/newer"
        )
        self.assertFalse(wrong_agent.command_gate()[0])


if __name__ == "__main__":
    unittest.main()
