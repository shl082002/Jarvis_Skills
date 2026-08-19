from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from services import control, list_services


class ServiceTopologyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.workspace = Path(self.tmp.name)
        self.workroom = self.workspace / ".jarvis"
        self.workroom.mkdir()
        (self.workspace / "proxy").mkdir()
        (self.workspace / "corporate").mkdir()
        (self.workroom / "services.yml").write_text(
            "proxy:\n  dir: proxy\n  cmd: python3 -m http.server 8000\n  port: 8000\n"
            "corporate:\n  dir: corporate\n  cmd: python3 -m http.server 8000\n  port: 8000\n",
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_contested_port_has_one_owner(self) -> None:
        proxy_dir = str((self.workspace / "proxy").resolve())
        with patch("services._listener", return_value=("4321", proxy_dir)):
            items = list_services(self.workroom, tcp_only=True)["items"]
        self.assertEqual(items[0]["status"], "up")
        self.assertEqual(items[0]["port"], 8000)
        self.assertEqual(items[0]["pid"], 4321)
        self.assertEqual(items[1]["status"], "blocked")
        self.assertEqual(items[1]["owner"], "proxy")

    def test_owner_prefers_the_exact_service_over_a_parent_directory(self) -> None:
        nested = self.workspace / "proxy" / "web"
        nested.mkdir()
        with (self.workroom / "services.yml").open("a", encoding="utf-8") as registry:
            registry.write("nested-ui:\n  dir: proxy/web\n  cmd: demo\n  port: 9000\n")
        with patch("services._listener", return_value=("9876", str(nested.resolve()))):
            items = list_services(self.workroom, tcp_only=True)["items"]
        nested_item = next(item for item in items if item["name"] == "nested-ui")
        self.assertEqual(nested_item["status"], "up")
        self.assertEqual(nested_item["owner"], "nested-ui")

    def test_no_listener_is_down(self) -> None:
        with patch("services._listener", return_value=("", "")):
            items = list_services(self.workroom, tcp_only=True)["items"]
        self.assertTrue(all(item["status"] == "down" for item in items))

    def test_registered_external_runtime_owns_unique_published_port(self) -> None:
        with (self.workroom / "services.yml").open("a", encoding="utf-8") as registry:
            registry.write(
                "shared-service:\n"
                "  dir: shared\n"
                "  cmd: docker compose up -d\n"
                "  stop: docker compose stop\n"
                "  port: 8080\n"
            )
        (self.workspace / "shared").mkdir()
        with patch("services._listener", side_effect=lambda port: ("33205", "/Applications/Docker.app") if port == "8080" else ("", "")):
            items = list_services(self.workroom, tcp_only=True)["items"]
        shared = next(item for item in items if item["name"] == "shared-service")
        self.assertEqual(shared["status"], "up")
        self.assertEqual(shared["owner"], "shared-service")
        self.assertIn("Registered external-runtime listener", shared["detail"])

    def test_start_refuses_foreign_port_holder(self) -> None:
        proxy_dir = str((self.workspace / "proxy").resolve())
        with patch("services._port_listening", return_value=True), patch(
            "services._listener", return_value=("4321", proxy_dir)
        ):
            result = control(self.workroom, "corporate", "up")
        self.assertFalse(result["ok"])
        self.assertIn("owned by proxy", result["output"])


if __name__ == "__main__":
    unittest.main()
