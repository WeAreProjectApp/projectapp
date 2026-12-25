"""Regression tests for immutable dispatches and private DEV readiness."""

import copy
import importlib.util
import os
import signal
import shutil
import socket
import subprocess
import sqlite3
import sys
import tempfile
import time
from threading import Barrier
import unittest
from contextlib import closing, contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from dev_ready_environment import (
    BudgetExceeded, PreparationProcessesPending, boot_id, digest_file, digest_json, inspect_sqlite,
    install_frontend, ports_for_launch, prepare_backend, prepare_copy, prepare_version, qualified_cold_schema,
    manage, minimal_env, proc_stat, qualify_dependencies, release_services, restore_sqlite,
)
from dev_ready_handoff import check_delivery_receipt, configuration, publication, verified_configuration
from dev_ready_records import (
    OBJECTIVE, QaError, clock_difference, event, events_at, interval, private_directory, private_json, register_attempt, report, state_root,
    target_status, update_state, utc_text, write_json,
)

LAUNCHER_FILE = Path(__file__).with_name("dev-ready.py")
LAUNCHER_SPEC = importlib.util.spec_from_file_location("dev_ready_launcher", LAUNCHER_FILE)
launcher = importlib.util.module_from_spec(LAUNCHER_SPEC)
LAUNCHER_SPEC.loader.exec_module(launcher)
BASE_SHA = "a" * 40
R = "2026-01-01T00:00:00.000000001Z"


@contextmanager
def closing_pidfd(pid):
    fd = os.pidfd_open(pid)
    try:
        yield fd
    finally:
        os.close(fd)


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


class SandboxTest(unittest.TestCase):
    def setUp(self):
        self.area = tempfile.TemporaryDirectory()
        self.addCleanup(self.area.cleanup)
        self.root = state_root(Path(self.area.name).resolve(), launcher.REPO)
        self.packet = dispatch()


class HandoffTests(SandboxTest):
    def setUp(self):
        super().setUp()
        self.packet.update(topology="django", ports={}, return_custodian="bitacora",
                           assigned_at_utc=utc_text(time.time_ns() - 100_000_000))
        self.packet["contexts"] = [
            {"id": context, "actor": "anonymous", "mode": "public", "route": "/api/qa-role-context/",
             "permissions": {"panel_login": False}, "capabilities": []}
            for context in ("public-a", "public-b")
        ]
        self.args = SimpleNamespace(cold=False, frontend_port=None, api_port=None, https_port=None)

    def prepare(self):
        assignment, attempt, _ = register_attempt(self.root, self.packet, "try-one")
        config = configuration(self.packet, attempt, self.args)
        return assignment, attempt, config

    def test_rejects_inherited_case_before_creating_resources(self):
        assignment, attempt, _ = register_attempt(self.root, self.packet, "try-one")
        with patch.dict(os.environ, {"PROJECTAPP_QA_CASE_ID": "other-case"}):
            with self.assertRaisesRegex(QaError, "PROJECTAPP_QA_CASE_ID"):
                configuration(self.packet, attempt, self.args)
        self.assertFalse((attempt / "configuration.json").exists())
        self.assertFalse((attempt / "data").exists())
        self.assertEqual(report(assignment)["assigned_at_utc"], self.packet["assigned_at_utc"])
        cfg = configuration(self.packet, attempt, self.args)
        self.assertEqual(cfg["ports"], {})
        self.assertEqual(cfg["destinations"]["email"], str(attempt / "data/mail"))

    def test_checks_effective_topology_port_and_cold_selection(self):
        packet = self.packet
        packet.update(topology="hosting_https", ports={"https": 14385}, migration_criterion=True)
        packet["contexts"] = [{
            **packet["contexts"][0], "route": "/hosting-fixture/deep", "browser_ref": "hosting-titular",
        }]
        _, attempt, _ = register_attempt(self.root, packet, "hosting-one")
        with self.assertRaisesRegex(QaError, "puerto indicado"):
            configuration(packet, attempt, SimpleNamespace(**{**vars(self.args), "https_port": 14386}))
        config = configuration(packet, attempt, self.args)
        self.assertTrue(config["cold"])
        self.assertEqual(config["origin"], "https://127.0.0.1:14385")
        self.assertEqual(config["ports"], {"https": 14385})
        write_json(attempt / "configuration.json", {**config, "case_id": "alien"})
        with self.assertRaisesRegex(QaError, "manifiesto"):
            verified_configuration(attempt)

    def test_delivery_reuses_the_event_and_creates_a_new_id_on_retry(self):
        assignment, attempt, _ = self.prepare()
        first = publication(attempt, self.packet, "copy-one")
        self.assertEqual(publication(attempt, self.packet), first)
        self.assertEqual(sum(row["phase"] == "delivery" for row in events_at(attempt)), 1)
        with self.assertRaisesRegex(QaError, "manifiesto o la copia"):
            publication(attempt, self.packet, "other-copy")
        update_state(self.root, assignment, attempt.name, "retryable")
        _, second, _ = register_attempt(self.root, self.packet, "try-two", "try-one", "verified-release")
        configuration(self.packet, second, self.args)
        newer = publication(second, self.packet, "copy-two")
        self.assertNotEqual(first["delivery_id"], newer["delivery_id"])
        self.assertEqual(newer["assigned_at_utc"], first["assigned_at_utc"])
        with self.assertRaisesRegex(QaError, "otra entrega"):
            check_delivery_receipt({**first, "observed_at_utc": utc_text()}, newer)
        with self.assertRaisesRegex(QaError, "anterior"):
            check_delivery_receipt({**newer, "observed_at_utc": first["published_at_utc"]}, newer)

    def test_django_admission_publishes_once_after_both_client_probes(self):
        assignment, attempt, _ = self.prepare()
        write_json(attempt / "runtime.json", {"topology": "django", "origin": "", "api_origin": ""})
        publication(attempt, self.packet, "copy-one")
        update_state(self.root, assignment, attempt.name, "available")

        def client_receipt(*args):
            return {
                "context": args[2], "copy": {"id": "copy-one", "sha": BASE_SHA}, "status": 200,
                "path": "/api/qa-role-context/", "actor": "anonymous", "permissions": {"panel_login": False},
            }

        with (
            patch.object(launcher, "observe_services", return_value={"django": {"copy_id": "copy-one", "sha": BASE_SHA}}),
            patch.object(launcher, "backend_probe", side_effect=client_receipt) as client_probe,
        ):
            args = SimpleNamespace(id=assignment.name, attempt=attempt.name, receipt=None, context="public-a")
            pending = launcher.admit(self.root, args)
            self.assertEqual(pending["contexts_pending"], ["public-b"])
            self.assertIsNone(report(assignment)["first_valid_dev_ready"])
            args.context = "public-b"
            with patch.object(launcher, "update_state", side_effect=RuntimeError("after-ready-event")):
                with self.assertRaisesRegex(RuntimeError, "after-ready-event"):
                    launcher.admit(self.root, args)
            self.assertEqual(report(assignment)["state"]["status"], "available")
            first_l = report(assignment)["first_valid_dev_ready"]
            ready = launcher.admit(self.root, args)
            self.assertEqual(ready, first_l)
            self.assertEqual(report(assignment)["state"]["status"], "dev_ready")
            previous = private_json(attempt / "admitted-public-b.json")
            self.assertEqual(launcher.admit(self.root, args), ready)
            self.assertEqual(client_probe.call_count, 2)
            self.assertEqual(private_json(attempt / "admitted-public-b.json"), previous)
            supplied = attempt / "other-receipt.json"
            write_json(supplied, {**previous, "observed_at_utc": utc_text()})
            args.receipt = supplied
            with self.assertRaisesRegex(QaError, "otro recibo"):
                launcher.admit(self.root, args)
            self.assertEqual(client_probe.call_count, 2)
        self.assertEqual(ready["phase"], "dev_ready")
        self.assertEqual(sum(row["phase"] == "preflight" for row in events_at(attempt)), 2)
        self.assertEqual(sum(row["phase"] == "dev_ready" for row in events_at(attempt)), 1)

    def test_return_rejects_retention_and_resumes_after_windows_releases_its_listener(self):
        assignment, attempt, _ = self.prepare()
        delivery = publication(attempt, self.packet, "copy-one")
        update_state(self.root, assignment, attempt.name, "available")
        receipt = {
            **delivery, "observed_at_utc": utc_text(), "effects_reconciled": True,
            "evidence_ref": "qa-evidence.json", "custody_ref": "accepted-by-binnacle.json",
            "evidence_sha256": "0" * 64, "custody_sha256": "0" * 64, "retained": [],
        }
        path = attempt / "return-request.json"
        args = SimpleNamespace(id=assignment.name, attempt=attempt.name, receipt=path, for_retry=False,
                               source="qa-return-event", verdict_ref="verdict")
        release = {"applicable": True, "listeners": []}
        with (
            patch.object(launcher, "release_services", return_value={}) as release_wsgi,
            patch.object(launcher, "windows_listener_inventory", side_effect=[
                {"applicable": True, "listeners": [{"LocalPort": 14385}]}, release,
            ]) as observe_win,
        ):
            for invalid, message in [
                ({"qa_owner": "other"}, "titular"),
                ({"effects_reconciled": False}, "conciliación"),
                ({"contexts": ["public-a"]}, "contexto"),
                ({"retained": ["owned-window"]}, "retención"),
            ]:
                write_json(path, {**receipt, **invalid})
                with self.assertRaisesRegex(QaError, message):
                    launcher.return_assignment(self.root, args)
            release_wsgi.assert_not_called()
            write_json(path, receipt)
            with self.assertRaisesRegex(QaError, "no está disponible"):
                launcher.return_assignment(self.root, args)
            release_wsgi.assert_not_called()
            evidence = attempt / "return-evidence" / receipt["evidence_ref"]
            custody = attempt / "return-evidence" / receipt["custody_ref"]
            write_json(evidence, {**delivery, "observed_at_utc": utc_text(), "kind": "qa_release", "preflights": {}})
            receipt["evidence_sha256"] = digest_file(evidence)
            acceptance = {
                **delivery, "observed_at_utc": utc_text(), "kind": "custody_acceptance",
                "qa_evidence_sha256": receipt["evidence_sha256"], "accepted": True, "custodian": "bitacora",
                "effects_reconciled": True, "retained": [],
            }
            write_json(custody, acceptance)
            receipt["custody_sha256"] = digest_file(custody)
            receipt["observed_at_utc"] = utc_text()
            write_json(path, receipt)
            write_json(custody, {**acceptance, "retained": ["browser-a"]})
            with self.assertRaisesRegex(QaError, "huella"):
                launcher.return_assignment(self.root, args)
            receipt["custody_sha256"] = digest_file(custody)
            write_json(path, receipt)
            with self.assertRaisesRegex(QaError, "retenciones"):
                launcher.return_assignment(self.root, args)
            release_wsgi.assert_not_called()
            write_json(custody, acceptance)
            receipt["custody_sha256"] = digest_file(custody)
            write_json(path, receipt)
            with self.assertRaisesRegex(QaError, "Windows conserva"):
                launcher.return_assignment(self.root, args)
            self.assertEqual(report(assignment)["state"]["status"], "interrupted")
            with patch.object(launcher, "update_state", side_effect=RuntimeError("after-return-event")):
                with self.assertRaisesRegex(RuntimeError, "after-return-event"):
                    launcher.return_assignment(self.root, args)
            pending = report(assignment)
            self.assertEqual(pending["state"]["status"], "interrupted")
            first_d = [entry for entry in events_at(attempt) if entry["phase"] == "return"][0]
            result = launcher.return_assignment(self.root, args)
            self.assertEqual(result["state"]["returned_at_utc"], first_d["at_utc"])
            self.assertEqual(launcher.return_assignment(self.root, args), result)
            self.assertEqual(observe_win.call_count, 2)
            self.assertEqual(release_wsgi.call_count, 2)
        returns = [row for row in events_at(attempt) if row["phase"] == "return"]
        self.assertEqual(len(returns), 1)
        self.assertEqual(returns[0]["return_id"], delivery["delivery_id"])
        self.assertEqual(returns[0]["windows"], release)

    def test_operational_threshold_and_precision(self):
        self.assertEqual(target_status("359.999000000", threshold=OBJECTIVE), "cumple")
        self.assertEqual(target_status("360.000000000", threshold=OBJECTIVE), "fuera_de_meta")
        self.assertEqual(target_status("359.999000000", 1_000_000, threshold=OBJECTIVE), "N/D")
        self.assertEqual(target_status("359.999000000"), "fuera_de_meta")


class DispatchTests(SandboxTest):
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
        event(second, "dev_ready", "wsl", observed_at="2026-01-01T00:05:04.000000001Z")
        result = report(assignment)
        self.assertEqual(result["seconds_from_assignment"], "304.000000000")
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

    def test_keeps_dispatch_when_local_clock_precedes_its_timestamp(self):
        self.packet["assigned_at_utc"] = "2099-01-01T00:00:00.000000000Z"
        with self.assertRaisesRegex(QaError, "reparto efectivo en el futuro"):
            register_attempt(self.root, self.packet, "try-one")
        directory = self.root / "assignments" / self.packet["assignment_id"]
        self.assertEqual(report(directory)["assigned_at_utc"], self.packet["assigned_at_utc"])

    def test_requires_a_sourced_external_return_time(self):
        self.packet["predecessor"] = {
            "assignment_id": "external", "return_ref": "external-return", "verdict_ref": "external-verdict",
        }
        with self.assertRaisesRegex(QaError, "hora UTC acreditada"):
            register_attempt(self.root, self.packet, "try-one")
        self.packet["predecessor"]["returned_at_utc"] = "2025-12-31T23:55:00Z"
        assignment, _, _ = register_attempt(self.root, self.packet, "try-one")
        self.assertEqual(report(assignment)["assigned_at_utc"], R)

    def test_reports_an_uncertain_threshold_when_same_boot_clocks_disagree(self):
        initial = {
            "boot_id": "wsl-boot", "recorded_at_utc": "2026-01-01T00:00:00.000000000Z",
            "boottime_ns": 1_000_000_000, "clock_uncertainty_ns": 15,
        }
        final = {
            **initial, "recorded_at_utc": "2026-01-01T00:04:59.950000000Z",
            "boottime_ns": 301_120_000_000,
        }
        clocks = clock_difference(initial, final)
        self.assertEqual(clocks["difference_ns"], -170_000_000)
        self.assertEqual(target_status("299.950000000", clocks["uncertainty_for_threshold_ns"]), "N/D")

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

    def test_preserves_a_port_owned_by_another_process_group(self):
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen()
            port = listener.getsockname()[1]
            write_json(self.root / "runtime.json", {"origin": f"http://127.0.0.1:{port}"})
            with self.assertRaisesRegex(QaError, "listener ajeno"):
                release_services(self.root)
            self.assertEqual(listener.getsockopt(socket.SOL_SOCKET, socket.SO_ACCEPTCONN), 1)

    def test_closes_own_listener_after_the_parent_exited(self):
        script = """import subprocess, sys
child_code = "import socket, time; server = socket.socket(); server.bind(('127.0.0.1', 0)); server.listen(); print(server.getsockname()[1], flush=True); time.sleep(60)"
child = subprocess.Popen([sys.executable, '-c', child_code], stdout=subprocess.PIPE, text=True)
print(child.pid, child.stdout.readline().strip(), flush=True)
sys.stdin.read(1)
"""
        with subprocess.Popen([sys.executable, "-c", script], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              cwd=self.root, text=True, start_new_session=True) as leader:
            identity = proc_stat(leader.pid)
            output, _ = leader.communicate(input="x", timeout=10)
            pid, port = (int(value) for value in output.split())
            with closing_pidfd(pid) as child:
                try:
                    write_json(self.root / "runtime.json", {"origin": f"http://127.0.0.1:{port}"})
                    write_json(self.root / "nuxt.process.json", {
                        "pid": leader.pid, "group": leader.pid, "start_time": identity.started,
                        "cwd": str(self.root), "boot_id": boot_id(),
                    })
                    result = release_services(self.root)
                    self.assertEqual(result["nuxt"], {"group_empty": True, "port": port, "port_free": True})
                finally:
                    try:
                        signal.pidfd_send_signal(child, signal.SIGTERM)
                    except ProcessLookupError:
                        pass

    def test_does_not_consume_an_incompatible_prepared_version(self):
        module = sys.modules["dev_ready_environment"]

        def create(path, repo, inputs, node, deadline, *, cold_checkout=None, schema_source=None):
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
        self.assertNotEqual(first, second)
        self.assertEqual(mode, "built")
        self.assertFalse((second / "version-marker").exists())
        self.assertTrue((first / "version-marker").exists())
        selected = next((self.root / "versions").glob("*.current.json"))
        self.assertEqual(private_json(selected)["artifact"], second.name)
        self.assertEqual(private_json(second / "manifest.json"), inputs)

    def test_node_install_and_backend_preparation_can_overlap(self):
        module = sys.modules["dev_ready_environment"]
        meeting = Barrier(2, timeout=3)

        def backend(*args):
            meeting.wait()
            return {"sqlite_migration_usage": "sample"}

        def frontend(*args, **kwargs):
            meeting.wait()
            return {"installed_node_lock_sha256": "sample"}

        with patch.object(module, "prepare_backend", side_effect=backend), patch.object(
            module, "install_frontend", side_effect=frontend,
        ):
            result = qualify_dependencies(self.root, self.root, self.root, Path("/usr/bin/node"), 0, archive=False)
        self.assertEqual(result, {"sqlite_migration_usage": "sample", "installed_node_lock_sha256": "sample"})

    def test_cold_frontend_keeps_modules_in_its_checkout(self):
        module = sys.modules["dev_ready_environment"]
        frontend = self.root / "frontend"
        frontend.mkdir()
        commands = []

        def fake_command(args, **kwargs):
            commands.append(args[1])
            modules = frontend / "node_modules"
            modules.mkdir()
            (modules / ".package-lock.json").write_text("{}")

        with patch.object(module, "command", side_effect=fake_command):
            evidence = install_frontend(self.root, self.root, Path("/usr/bin/node"), 0, archive=False)
        self.assertEqual(commands, ["ci"])
        self.assertIsNone(evidence["node_modules_sha256"])
        self.assertFalse((self.root / "node-modules.tar").exists())

    def test_cold_copy_fills_its_private_data_without_a_second_checkout(self):
        module = sys.modules["dev_ready_environment"]
        source = self.root / "source"
        modules = source / "frontend/node_modules"
        modules.mkdir(parents=True)
        lock = modules / ".package-lock.json"
        lock.write_text("{}")
        template = self.root / "schema.sqlite3"
        template.write_bytes(b"verified test schema")
        manifest = {
            "cold_checkout": str(source), "installed_node_lock_sha256": digest_file(lock),
            "schema": "test", "sqlite_sha256": digest_file(template),
        }

        def restore(template, database):
            database.touch()
            return "test"

        def seed(python, checkout, args, env, deadline, **kwargs):
            data = self.root / "data"
            identity = (data / "db.sqlite3").stat()
            write_json(data / "qa-manifest.json", {"recipe": {"sha": BASE_SHA},
                       "copy": {"database_inode": identity.st_ino, "database_device": identity.st_dev}})

        with (
            patch.object(module, "git", return_value=BASE_SHA),
            patch.object(module, "git_checkout", side_effect=AssertionError("second checkout")),
            patch.object(module, "command", side_effect=AssertionError("archive restoration")),
            patch.object(module, "restore_sqlite", side_effect=restore),
            patch.object(module, "manage", side_effect=seed),
        ):
            result = prepare_copy(launcher.REPO, self.root, self.packet, self.root, manifest, 0)
        self.assertEqual(result["recipe"]["sha"], BASE_SHA)
        self.assertTrue(lock.exists())
        self.assertTrue((self.root / "data/db.sqlite3").is_file())

    def test_verification_timeout_preserves_the_selected_generation(self):
        module = sys.modules["dev_ready_environment"]
        inputs = {"sha": BASE_SHA}
        node = Path("/usr/bin/node")
        with (
            patch.object(module, "toolchain", return_value=(node, {})),
            patch.object(module, "version_inputs", return_value=inputs),
            patch.object(module, "build_version", return_value=inputs) as build,
            patch.object(module, "check_version", side_effect=BudgetExceeded("timeout")) as check,
        ):
            first, _, _, _ = prepare_version(self.root, launcher.REPO, BASE_SHA, None, 0, reuse=True)
            with self.assertRaises(BudgetExceeded):
                prepare_version(self.root, launcher.REPO, BASE_SHA, None, 0, reuse=True)
            check.side_effect = None
            check.return_value = inputs
            second, _, _, mode = prepare_version(self.root, launcher.REPO, BASE_SHA, None, 0, reuse=True)
        self.assertEqual(first, second)
        self.assertEqual(mode, "reused")
        self.assertEqual(build.call_count, 1)


class PreparationTests(SandboxTest):
    @unittest.skipUnless(shutil.which("time", path=os.defpath), "requires GNU Time")
    def test_migration_cannot_write_after_the_timed_budget_expires(self):
        source = self.root / "source"
        backend = source / "backend"
        backend.mkdir(parents=True)
        marker = backend / "late-write"
        (backend / "manage.py").write_text(
            "import time\nfrom pathlib import Path\ntime.sleep(0.60)\nPath('late-write').write_text('unexpected')\n"
        )

        with self.assertRaises(BudgetExceeded):
            manage(sys.executable, source, ["migrate"], minimal_env(), time.monotonic() + 0.25,
                   log=self.root / "migrate.log", timing=self.root / "migrate.time")

        time.sleep(0.65)
        self.assertFalse(marker.exists())


    def test_start_holds_reservation_when_a_preparation_group_is_active(self):
        packet_path = self.root / "dispatch-input.json"
        write_json(packet_path, self.packet)
        args = SimpleNamespace(assignment=packet_path, attempt="try-one", retry_of=None, reason=None, node=None, cold=True)
        active_group = {"test": "sourced process marker"}
        blocked = PreparationProcessesPending("Migración propia pendiente.", [active_group])
        module = sys.modules["dev_ready_environment"]
        with patch.object(launcher, "prepare_version", side_effect=blocked), patch.object(
            module, "drain_group", side_effect=QaError("La migración sigue activa."),
        ):
            with self.assertRaises(PreparationProcessesPending):
                launcher.start(self.root, args)

        path = self.root / "assignments" / self.packet["assignment_id"]
        status = report(path)
        self.assertEqual(status["assigned_at_utc"], self.packet["assigned_at_utc"])
        self.assertEqual(status["state"]["status"], "interrupted")
        self.assertEqual(private_json(path / "try-one/preparation-processes.json")["groups"], [active_group])
        with self.assertRaisesRegex(QaError, "recuperar el intento anterior"):
            register_attempt(self.root, self.packet, "try-two", "try-one", "intento anterior pendiente")

    def cold_schema(self):
        versions = self.root / "versions"
        inputs = {"sha": BASE_SHA}
        key = digest_json(inputs)
        cold = private_directory(versions / (key + "-cold-" + "1" * 12), create=True)
        schema = cold / "schema.sqlite3"
        with closing(sqlite3.connect(schema)) as seed:
            seed.executescript("""
                CREATE TABLE auth_user (id INTEGER);
                CREATE TABLE django_session (id INTEGER);
                CREATE TABLE django_migrations (app TEXT, name TEXT);
                INSERT INTO django_migrations VALUES ('auth','0001_initial');
            """)
        manifest = {
            "inputs": inputs, "schema": inspect_sqlite(schema, clean=True), "sqlite_sha256": digest_file(schema),
            "started_at_utc": R, "complete_at_utc": utc_text(), "cold_checkout": "/checkout",
        }
        write_json(cold / "manifest.json", manifest)
        return versions, cold, inputs, manifest

    def test_qualifies_the_clean_schema_of_the_same_version(self):
        versions, cold, inputs, manifest = self.cold_schema()
        evidence = qualified_cold_schema(versions, digest_json(inputs), cold.name, inputs, time.monotonic() + 5)
        self.assertEqual(evidence["sha256"], manifest["sqlite_sha256"])
        self.assertEqual(evidence["prepared_from_utc"], R)
        self.assertEqual(evidence["path"], cold / "schema.sqlite3")

    def test_rejects_a_cold_schema_containing_an_actor(self):
        versions, cold, inputs, manifest = self.cold_schema()
        schema = cold / "schema.sqlite3"
        with closing(sqlite3.connect(schema)) as database:
            database.execute("INSERT INTO auth_user VALUES (1)")
            database.commit()
        write_json(cold / "manifest.json", {**manifest, "sqlite_sha256": digest_file(schema)})
        with self.assertRaisesRegex(QaError, "contiene actores"):
            qualified_cold_schema(versions, digest_json(inputs), cold.name, inputs, time.monotonic() + 5)


    def test_preparation_restores_the_qualified_schema_without_replaying_migrations(self):
        module = sys.modules["dev_ready_environment"]
        versions, cold, inputs, manifest = self.cold_schema()
        evidence = qualified_cold_schema(versions, digest_json(inputs), cold.name, inputs, time.monotonic() + 5)
        work = private_directory(self.root / "prepared", create=True)
        data = private_directory(work / "schema-data", create=True)
        checkout = work / "source"
        (checkout / "backend").mkdir(parents=True)
        (checkout / "backend/requirements.txt").write_text("")
        with (
            patch.object(module, "command", return_value=""),
            patch.object(module, "python_inventory", return_value="qualified"),
            patch.object(module, "manage", side_effect=AssertionError("replayed migrations")),
        ):
            prepare_backend(work, checkout, data, time.monotonic() + 5, schema_source=evidence)
        restored = data / "db.sqlite3"
        self.assertEqual(inspect_sqlite(restored, clean=True), manifest["schema"])
        self.assertEqual(digest_file(cold / "schema.sqlite3"), manifest["sqlite_sha256"])
        self.assertNotEqual(restored.stat().st_ino, (cold / "schema.sqlite3").stat().st_ino)


if __name__ == "__main__":
    unittest.main()
