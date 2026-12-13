"""Regression tests for immutable dispatches and private DEV readiness."""

import copy
import importlib.util
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from dev_ready_environment import inspect_sqlite, ports_for_launch, prepare_version, restore_sqlite
from dev_ready_records import (
    QaError, event, interval, private_json, register_attempt, report, state_root,
    target_status, update_state, write_json,
)

LAUNCHER_FILE = Path(__file__).with_name("dev-ready.py")
LAUNCHER_SPEC = importlib.util.spec_from_file_location("dev_ready_launcher", LAUNCHER_FILE)
launcher = importlib.util.module_from_spec(LAUNCHER_SPEC)
LAUNCHER_SPEC.loader.exec_module(launcher)
BASE_SHA = "a" * 40
R = "2026-01-01T00:00:00.000000001Z"


def dispatch(assignment_id="assignment-one", case_id="qa-382-t01"):
    return {
        "schema_version": 1, "assignment_id": assignment_id, "case_id": case_id, "sha": BASE_SHA,
        "assigned_at_utc": R, "source": "codex-dispatch", "script_ref": "guion-tecnico",
        "modality": "technical", "owner": "qa-titular", "return_condition": "cierre-y-devolucion",
        "slot": "dupla-a", "resources": [assignment_id], "budget_seconds": 600,
        "preexisting_inputs": ["checkout Git con objetos de la base"],
        "profile": "b04", "recipe": {"count": 2, "seed": 231, "anchor_date": "2026-01-01"},
        "contexts": [{
            "id": "staff", "browser_ref": "titular-a", "actor": "qa-staff@example.test",
            "mode": "prepare", "route": "/es-co/panel/documents", "capabilities": [],
            "permissions": {"panel_login": True},
        }],
    }


class DispatchTests(unittest.TestCase):
    def setUp(self):
        self.area = tempfile.TemporaryDirectory()
        self.addCleanup(self.area.cleanup)
        self.root = state_root(Path(self.area.name).resolve(), launcher.REPO)
        self.packet = dispatch()

    def test_preserves_original_timestamp_when_packet_is_incomplete(self):
        incomplete = {key: self.packet[key] for key in
                      ("assignment_id", "case_id", "sha", "assigned_at_utc", "source")}
        with self.assertRaisesRegex(QaError, "Faltan guion"):
            register_attempt(self.root, incomplete, "try-one")
        directory = self.root / "assignments" / self.packet["assignment_id"]
        self.assertEqual(report(directory)["dispatch_events"][1]["phase"], "dispatch_blocked")
        assignment, _, _ = register_attempt(self.root, self.packet, "try-one")
        self.assertEqual(report(assignment)["assigned_at_utc"], R)

    def test_reuses_identical_registration(self):
        assignment, attempt, created = register_attempt(self.root, self.packet, "try-one")
        self.assertTrue(created)
        self.assertEqual(register_attempt(self.root, self.packet, "try-one"), (assignment, attempt, False))
        self.assertEqual(len(report(assignment)["attempts"]["try-one"]), 1)

    def test_rejects_overwriting_original_timestamp(self):
        register_attempt(self.root, self.packet, "try-one")
        changed = {**self.packet, "assigned_at_utc": "2026-01-01T00:00:01Z"}
        with self.assertRaisesRegex(QaError, "hora originales"):
            register_attempt(self.root, changed, "try-one")

    def test_recovery_counts_original_assignment_time(self):
        assignment, first, _ = register_attempt(self.root, self.packet, "try-one")
        event(first, "failure", "wsl", reason="django")
        update_state(self.root, assignment, "try-one", "retryable")
        with self.assertRaisesRegex(QaError, "indicar la causa"):
            register_attempt(self.root, self.packet, "try-two")
        _, second, _ = register_attempt(self.root, self.packet, "try-two", "try-one", "django-recovered")
        event(second, "dev_ready", "wsl", observed_at="2026-01-01T00:05:00.000000001Z")
        result = report(assignment)
        self.assertEqual(result["seconds_from_assignment"], "300.000000000")
        self.assertEqual(result["target"], "fuera_de_meta")
        self.assertEqual(set(result["attempts"]), {"try-one", "try-two"})

    def test_keeps_next_assignment_pending_until_return(self):
        assignment, _, _ = register_attempt(self.root, self.packet, "try-one")
        next_packet = dispatch("assignment-two", "qa-382-t02")
        with self.assertRaisesRegex(QaError, "caso activo"):
            register_attempt(self.root, next_packet, "next-try")
        earlier = "2025-12-31T23:55:00Z"
        next_packet["predecessor"] = {
            "assignment_id": assignment.name, "return_ref": "return-one", "verdict_ref": "verdict-one",
            "returned_at_utc": earlier,
        }
        with self.assertRaisesRegex(QaError, "devolución del precedente"):
            register_attempt(self.root, next_packet, "next-try")
        update_state(self.root, assignment, "try-one", "returned",
                     return_ref="return-one", verdict_ref="verdict-one", returned_at_utc=earlier)
        successor, _, _ = register_attempt(self.root, next_packet, "next-try")
        self.assertEqual(report(successor)["assigned_at_utc"], R)

    def test_does_not_claim_ready_until_all_contexts_are_present(self):
        packet = copy.deepcopy(self.packet)
        second = {**packet["contexts"][0], "id": "client", "browser_ref": "titular-b"}
        packet["contexts"].append(second)
        assignment, attempt, _ = register_attempt(self.root, packet, "try-one")
        proof = {"copy_id": "copy-test"}
        runtime = {"origin": "http://127.0.0.1:12345", "api_origin": "http://127.0.0.1:12346"}
        write_json(attempt / "admitted-staff.json", proof)
        result = launcher.publish_if_complete(self.root, assignment, attempt, packet, runtime, proof, 0)
        self.assertEqual(result["contexts_pending"], ["client"])
        self.assertIsNone(report(assignment)["first_valid_dev_ready"])

    def test_threshold_preserves_fractional_boundary(self):
        self.assertEqual(target_status(interval("2026-01-01T00:05:00.000000000Z", R)), "cumple")
        self.assertEqual(target_status(interval("2026-01-01T00:05:00.000000001Z", R)), "fuera_de_meta")
        self.assertEqual(target_status(interval(None, R)), "N/D")

    def test_isolates_two_sqlite_copies(self):
        source = self.root / "source.sqlite3"
        with closing(sqlite3.connect(source)) as seed:
            seed.executescript("""
                CREATE TABLE auth_user (id INTEGER);
                CREATE TABLE django_session (id INTEGER);
                CREATE TABLE django_migrations (app TEXT, name TEXT);
                INSERT INTO django_migrations VALUES ('auth','0001_initial');
            """)
        first, second = self.root / "first.sqlite3", self.root / "second.sqlite3"
        schema = inspect_sqlite(source, clean=True)
        self.assertEqual(restore_sqlite(source, first), schema)
        self.assertEqual(restore_sqlite(source, second), schema)
        with closing(sqlite3.connect(first)) as database:
            database.execute("INSERT INTO auth_user VALUES (1)")
            database.commit()
        self.assertEqual(inspect_sqlite(second, clean=True), schema)
        self.assertEqual(inspect_sqlite(source, clean=True), schema)
        self.assertEqual(len({path.stat().st_ino for path in (source, first, second)}), 3)

    def test_rejects_crossed_port_reservations(self):
        with self.assertRaisesRegex(QaError, "ocupado"):
            ports_for_launch(41317, 41317)

    def test_does_not_consume_an_incompatible_prepared_version(self):
        module = sys.modules["dev_ready_environment"]

        def create(path, repo, inputs, node, deadline):
            write_json(path / "manifest.json", inputs)
            return inputs

        inputs = {"sha": BASE_SHA, "contract": "version-one"}
        node = Path("/usr/bin/node")
        with (
            patch.object(module, "toolchain", return_value=(node, {})),
            patch.object(module, "version_inputs", return_value=inputs),
            patch.object(module, "build_version", side_effect=create),
            patch.object(module, "check_version", side_effect=QaError("bad template")),
        ):
            first, _, _, _ = prepare_version(self.root, launcher.REPO, BASE_SHA, None, 0, reuse=True)
            (first / "version-marker").touch()
            second, _, _, mode = prepare_version(self.root, launcher.REPO, BASE_SHA, None, 0, reuse=True)
        self.assertEqual(first, second)
        self.assertEqual(mode, "built")
        self.assertFalse((second / "version-marker").exists())
        abandoned = next((self.root / "versions").glob("*-invalid-*"))
        self.assertTrue((abandoned / "version-marker").exists())
        self.assertEqual(private_json(second / "manifest.json"), inputs)


if __name__ == "__main__":
    unittest.main()
