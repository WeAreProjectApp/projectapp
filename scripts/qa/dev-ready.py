#!/usr/bin/env python3
"""Prepare, start, admit and return an isolated ProjectApp QA DEV assignment."""

import argparse
import json
import os
import re
import sqlite3
import sys
import time
from pathlib import Path

from dev_ready_environment import (
    PreparationProcessesPending, check_binding, command, digest_json, manage, prepare_copy, prepare_version,
    release_services, remaining, runtime_env, verify_runtime,
)
from dev_ready_handoff import (
    check_delivery_receipt, configuration, publication, resolve_configuration, return_intent, verified_configuration,
)
from dev_ready_topologies import backend_probe, observe_services, start_services, windows_listener_inventory
from dev_ready_records import (
    QaError, SECOND, event, events_at, is_text, json_input, locked, private_json,
    reference, register_attempt, report, state_root, update_state, utc_ns, utc_text, write_json,
)

REPO = Path(__file__).resolve().parents[2]


def budget(packet):
    elapsed = (time.time_ns() - utc_ns(packet["assigned_at_utc"])) / SECOND
    return time.monotonic() + packet["budget_seconds"] - elapsed


def reason_for(error):
    return str(error) if isinstance(error, QaError) else type(error).__name__


def record_contexts(attempt, config, runtime, deadline):
    for context in config["contexts"]:
        route = context["route"]
        case = config["case_id"] + "-" + context["id"]
        args = [
            "--expected-sha", config["sha"], "--case", case, "--actor", context["actor"],
            "--origin", runtime["origin"], "--route", route, "--mode", context["mode"],
        ]
        env = environment(attempt, runtime)
        fixture = json.loads(manage(python_for(runtime), attempt / "source", ["qa_login_fixture", "issue", *args], env, deadline))
        if any(fixture["permissions"].get(key) != value for key, value in context["permissions"].items()):
            raise QaError("El fixture no cumple los permisos aprobados en el guion.")
        write_json(attempt / f"context-{context['id']}.json", {
            "id": context["id"], "case": case, "browser_ref": context["browser_ref"], "arguments": args,
            "capabilities": context["capabilities"], "origin": runtime["origin"], "route": route,
            "copy_id": fixture["copy"]["id"], "expires_at": fixture["expires_at"],
        })


def environment(attempt, runtime):
    return runtime_env(attempt / "data", runtime["origin"], runtime["api_origin"], runtime["marker"], Path(runtime["node"]))


def python_for(runtime):
    return Path(runtime["version"]) / "python/bin/python"


def close_after_failure(root, assignment, attempt, error):
    if isinstance(error, PreparationProcessesPending):
        write_json(attempt / "preparation-processes.json", {"groups": error.groups})
    event(attempt, "failure", "launcher", reason=reason_for(error))
    try:
        released = release_services(attempt)
    except QaError as rejected:
        event(attempt, "release_pending", "launcher", reason=str(rejected), released=getattr(rejected, "released", {}))
        update_state(root, assignment, attempt.name, "interrupted")
        return
    event(attempt, "interruption", "launcher", released=released)
    update_state(root, assignment, attempt.name, "retryable")


def start(root, args):
    packet = json_input(args.assignment)
    assignment, attempt, new = register_attempt(root, packet, args.attempt, args.retry_of, args.reason)
    if not new:
        with locked(attempt / ".operation.lock", wait=False):
            if (attempt / "delivery.json").is_file():
                state = private_json(assignment / "state.json")["status"]
                if state == "starting":
                    runtime = private_json(attempt / "runtime.json")
                    identity = observe_services(attempt, runtime, budget(packet))
                    delivery = publication(attempt, packet, identity.get("hosting", identity.get("django"))["copy_id"])
                    update_state(root, assignment, attempt.name, "available")
                    return delivery
                if state in {"available", "dev_ready"}:
                    return publication(attempt, packet)
            return report(assignment)
    deadline = budget(packet)
    with locked(attempt / ".operation.lock", wait=False):
        if private_json(assignment / "state.json") != {"attempt_id": attempt.name, "status": "starting"}:
            raise QaError("El reparto ya cambió de estado antes de iniciar la copia.")
        try:
            config = configuration(packet, attempt, args)
            if config["ports"] and "topology" in packet:
                inventory = windows_listener_inventory(config["ports"].values(), attempt)
                if inventory["listeners"]:
                    raise QaError("Windows ya tiene un listener en la reserva del reparto.")
            event(attempt, "configuration_verified", "launcher", topology=config["topology"],
                  sha256=config["sha256"], ports=config["ports"])
            event(attempt, "input_inventory", "wsl", declared=packet["preexisting_inputs"],
                  npm_download_cache=(Path.home() / ".npm/_cacache").is_dir(),
                  pip_download_cache=(Path.home() / ".cache/pip").is_dir())
            version, manifest, node, mode = prepare_version(
                root, REPO, packet["sha"], args.node, deadline, reuse=not config["cold"],
                cold_checkout=attempt / "source" if config["cold"] else None,
                frontend=config["topology"] == "nuxt_django",
            )
            event(attempt, "version_qualified", "launcher", mode=mode, cold_requested=config["cold"], artifact=version.name,
                  prepared_from_utc=manifest["started_at_utc"], prepared_to_utc=manifest["complete_at_utc"],
                  toolchain=manifest["inputs"]["toolchain"], schema=manifest["schema"],
                  sqlite_sha256=manifest["sqlite_sha256"], node_modules_sha256=manifest["node_modules_sha256"],
                  installed_node_lock_sha256=manifest["installed_node_lock_sha256"],
                  sqlite_migration_usage=manifest["sqlite_migration_usage"],
                  sqlite_schema_source=manifest["sqlite_schema_source"],
                  version_phases=[row for row in events_at(version) if row["phase"] in {"phase_start", "phase_end"}])
            corpus = prepare_copy(REPO, attempt, packet, version, manifest, deadline)
            config = resolve_configuration(attempt, corpus)
            event(attempt, "configuration_bound", "launcher", sha256=config["sha256"])
            if config["topology"] == "nuxt_django":
                record_contexts(attempt, config, {
                    "origin": config["origin"], "api_origin": config["api_origin"],
                    "marker": "", "node": str(node), "version": str(version),
                }, deadline)
            runtime = start_services(attempt, packet, version, node, deadline, config)
            event(attempt, "data_ready", "wsl", evidence="data/qa-manifest.json", database={
                "device": corpus["copy"]["database_device"], "inode": corpus["copy"]["database_inode"],
                "recipe": corpus["recipe"],
            })
            identity = observe_services(attempt, runtime, deadline, wait=True)
            event(attempt, "services_available", "wsl", identity=identity)
            if args.retry_of:
                event(attempt, "recovery", "wsl", previous_attempt=args.retry_of, identity=identity)
            copy_id = identity.get("hosting", identity.get("django"))["copy_id"]
            delivery = publication(attempt, packet, copy_id)
            update_state(root, assignment, attempt.name, "available")
        except (QaError, OSError, ValueError, sqlite3.Error, KeyboardInterrupt) as error:
            close_after_failure(root, assignment, attempt, error)
            raise
    return {
        "phase": "services_available", "assignment_id": assignment.name, "attempt_id": attempt.name,
        "origin": runtime["origin"], "api_origin": runtime["api_origin"],
        "sha": packet["sha"], "copy_id": copy_id, "topology": config["topology"], "delivery": delivery,
        "contexts": delivery["contexts"], "browser_probe": {
            "nuxt_django": runtime["origin"] + "/__qa/admission",
            "hosting_https": runtime["origin"] + "/api/qa-runtime/hosting-presentation",
            "django": None,
        }[config["topology"]],
    }


def read_attempt(root, args):
    assignment = root / "assignments" / reference(args.id, "reparto")
    attempt = assignment / reference(args.attempt, "intento")
    state = private_json(assignment / "state.json")
    if state["attempt_id"] != attempt.name:
        raise QaError("El intento indicado ya no controla el reparto. Consulta report.")
    return assignment, attempt, private_json(assignment / "packet.json")


def require_available(assignment, attempt):
    state = private_json(assignment / "state.json")
    if state["attempt_id"] != attempt.name or state["status"] not in {"available", "dev_ready"}:
        raise QaError("El intento necesita servicios disponibles y vigentes.")


def bind(root, args):
    assignment, attempt, packet = read_attempt(root, args)
    context = reference(args.context, "contexto")
    if not re.fullmatch(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", args.browser_instance):
        raise QaError("Indica la instancia visible en el navegador titular.")
    runtime = private_json(attempt / "runtime.json")
    if runtime.get("topology") == "django":
        raise QaError("El cliente Django acredita el contexto mediante admit.")
    if runtime.get("topology") == "hosting_https":
        with locked(attempt / ".operation.lock", wait=False):
            require_available(assignment, attempt)
            return bind_hosting(attempt, packet, context, args.browser_instance, runtime)
    proof_sha256 = args.prepare_proof_sha256
    if proof_sha256 is not None and not re.fullmatch(r"[a-f0-9]{64}", proof_sha256):
        raise QaError("Indica la huella de preparación del mismo navegador titular.")
    with locked(attempt / ".operation.lock", wait=False):
        require_available(assignment, attempt)
        deadline = budget(packet)
        ctx = private_json(attempt / f"context-{context}.json")
        runtime = private_json(attempt / "runtime.json")
        verify_runtime(attempt, runtime, deadline)
        path = attempt / f"binding-{context}.json"
        if path.exists():
            saved = private_json(path)
            if (
                saved["binding"]["browser_instance"] != args.browser_instance
                or saved.get("prepare_proof_sha256") != proof_sha256
            ):
                raise QaError("El contexto ya tiene una instancia vinculada. Usa un intento nuevo.")
            check_binding(runtime["origin"], saved["binding"], deadline)
            return saved["binding"]
        for other in attempt.glob("binding-*.json"):
            if private_json(other)["binding"]["browser_instance"] == args.browser_instance:
                raise QaError("Cada contexto requerido necesita su propia instancia.")
        parameters = [
            "bind_qa_admission", *ctx["arguments"], "--attempt", attempt.name,
            "--browser", ctx["browser_ref"], "--browser-instance", args.browser_instance,
        ]
        if proof_sha256 is not None:
            parameters.extend(["--prepare-proof-sha256", proof_sha256])
        for capability in ctx["capabilities"]:
            parameters.extend(["--require", capability])
        binding = json.loads(manage(python_for(runtime), attempt / "source", parameters, environment(attempt, runtime), deadline))
        check_binding(runtime["origin"], binding, deadline)
        at = utc_text()
        saved = {"binding": binding, "bound_at_utc": at}
        if proof_sha256 is not None:
            saved["prepare_proof_sha256"] = proof_sha256
        write_json(path, saved)
        event(attempt, "browser_bound", "wsl", observed_at=at, context=context, browser_ref=ctx["browser_ref"])
        return binding


def bind_hosting(attempt, packet, context, browser_instance, runtime):
    import secrets

    config = next((item for item in packet["contexts"] if item["id"] == context), None)
    if config is None:
        raise QaError("El contexto HTTPS no pertenece al reparto.")
    observe_services(attempt, runtime, budget(packet))
    path = attempt / f"binding-{context}.json"
    if path.exists():
        saved = private_json(path)
        if saved["browser_instance"] != browser_instance:
            raise QaError("Ya se vinculó otra pestaña a este contexto.")
        return saved
    if any(private_json(other)["browser_instance"] == browser_instance for other in attempt.glob("binding-*.json")):
        raise QaError("Cada contexto HTTPS necesita una pestaña diferenciada.")
    saved = {
        "context": context, "browser_ref": config["browser_ref"], "browser_instance": browser_instance,
        "challenge": secrets.token_hex(16), "bound_at_utc": utc_text(), "route": config["route"],
        "origin": runtime["origin"], "delivery": publication(attempt, packet),
    }
    write_json(path, saved)
    event(attempt, "browser_bound", "windows", context=context, browser_ref=config["browser_ref"])
    return saved


def check_special_preflight(attempt, runtime, identity, context, receipt, deadline):
    if runtime.get("topology") == "django":
        declared = next(item for item in verified_configuration(attempt)["contexts"] if item["id"] == context)
        client = receipt.get("client")
        live = identity["django"]
        if (not isinstance(client, dict) or client.get("copy") != {"id": live["copy_id"], "sha": live["sha"]}
                or live["copy_id"] != receipt.get("copy_id")):
            raise QaError("El recibo corresponde a otra copia de Django.")
        if (client.get("context") != context or client.get("path") != declared["route"]
                or client.get("actor") != declared["actor"] or client.get("permissions") != declared["permissions"]
                or client.get("status") != declared.get("expected_status", 200)):
            raise QaError("El recibo no acredita la ruta y el actor del cliente Django.")
        return receipt
    binding_file = attempt / f"binding-{context}.json"
    if not binding_file.exists():
        raise QaError("Falta el vínculo con la pestaña titular de Hosting.")
    binding = private_json(binding_file)
    sample_path = attempt / f"hosting-sample-{context}.json"
    if not sample_path.exists():
        raise QaError("El adaptador HTTPS aún no acredita la navegación del contexto.")
    sample = private_json(sample_path)
    proof = receipt.get("browser", {})
    marker = identity["hosting"]
    state = identity["state"]
    expected = {
        "browser_instance": binding["browser_instance"], "browser_ref": binding["browser_ref"],
        "challenge": binding["challenge"], "origin": binding["origin"], "route": binding["route"],
        "token": sample["token"],
        "status": 503 if state["mode"] == "suspended" and not binding["route"].startswith("/panel/") else 200,
        "actor": "anonymous", "identity": marker, "state_digest": state["digest"],
        "state_version": state["version"], "document_loaded": True,
    }
    if (receipt.get("copy_id") != marker["copy_id"] or not isinstance(proof, dict)
            or any(proof.get(key) != value for key, value in expected.items())
            or sample["challenge"] != binding["challenge"] or sample["identity"] != marker
            or sample["path"] != binding["route"] or sample["status"] != expected["status"]
            or sample["state_digest"] != state["digest"]
            or not utc_ns(binding["bound_at_utc"]) <= utc_ns(sample["observed_at_utc"]) <= utc_ns(receipt["observed_at_utc"])):
        raise QaError("El recibo HTTPS no acredita documento, pestaña, destino y copia del reparto.")
    return receipt


def check_preflight(attempt, runtime, identity, context, receipt, deadline):
    path = attempt / f"binding-{context}.json"
    if not path.exists():
        raise QaError("Falta el vínculo al navegador titular del contexto.")
    saved = private_json(path)
    binding = saved["binding"]
    check_binding(runtime["origin"], binding, deadline)
    args = [runtime["node"], attempt / "source/frontend/qa/admission-receipts.js", "validate-delivery"]
    result = json.loads(command(args, cwd=attempt, env=environment(attempt, runtime), deadline=deadline,
                                label="la validación del recibo titular", payload=json.dumps({
                                    "receipt": receipt, "runtime": identity, "binding": binding,
                                    "not_before": saved["bound_at_utc"],
                                })))
    if not result["valid"] or utc_ns(result["receipt"]["observed_at_utc"]) < utc_ns(saved["bound_at_utc"]):
        event(attempt, "preflight_rejected", "wsl", context=context, observed=result["receipt"])
        raise QaError("El preflight no acredita el contexto, su vigencia o el runtime del intento.")
    return result["receipt"]


def publish_if_complete(root, assignment, attempt, packet, runtime, proof, deadline):
    received = {ctx["id"]: attempt / f"admitted-{ctx['id']}.json" for ctx in packet["contexts"]}
    pending = [context for context, path in received.items() if not path.exists()]
    if pending:
        return {"phase": "preflight", "contexts_pending": pending}
    special = runtime.get("topology") in {"django", "hosting_https"}
    identity = observe_services(attempt, runtime, deadline) if special else verify_runtime(attempt, runtime, deadline)
    delivery = publication(attempt, packet) if (attempt / "delivery.json").exists() else None
    for context, path in received.items():
        receipt = private_json(path)
        if delivery and 'topology' in packet:
            check_delivery_receipt(receipt, delivery)
        validation = check_special_preflight if special else check_preflight
        validation(attempt, runtime, identity, context, receipt, deadline)
    for prior in events_at(attempt):
        if prior["phase"] == "dev_ready":
            update_state(root, assignment, attempt.name, "dev_ready")
            return prior
    remaining(deadline)
    final = event(attempt, "dev_ready", "launcher", assignment_id=assignment.name, attempt_id=attempt.name,
                  sha=packet["sha"], copy_id=proof["copy_id"], origin=runtime["origin"], api_origin=runtime["api_origin"],
                  contexts=list(received), assigned_at_utc=packet["assigned_at_utc"], dispatch_source=packet["source"],
                  delivery_id=delivery["delivery_id"] if delivery else None)
    update_state(root, assignment, attempt.name, "dev_ready")
    return final


def admit(root, args):
    assignment, attempt, packet = read_attempt(root, args)
    context = reference(args.context, "contexto")
    with locked(attempt / ".operation.lock", wait=False):
        require_available(assignment, attempt)
        if context not in {item["id"] for item in packet["contexts"]}:
            raise QaError("El contexto no pertenece al reparto.")
        deadline = budget(packet)
        runtime = private_json(attempt / "runtime.json")
        delivery = publication(attempt, packet) if (attempt / "delivery.json").exists() else None
        path = attempt / f"admitted-{context}.json"
        incoming = json_input(args.receipt) if args.receipt is not None else None
        if path.exists():
            proof = private_json(path)
            if incoming is not None:
                if delivery and 'topology' in packet:
                    check_delivery_receipt(incoming, delivery)
                stamp = proof.get("receipt_sha256") or digest_json(proof)
                if digest_json(incoming) != stamp:
                    raise QaError("Ya se admitió otro recibo para este contexto y entrega.")
            recorded = events_at(attempt)
            prior = next((entry for entry in recorded if entry["phase"] == "dev_ready"), None)
            if prior:
                update_state(root, assignment, attempt.name, "dev_ready")
                return prior
            if not any(entry["phase"] == "preflight" and entry.get("context") == context for entry in recorded):
                event(attempt, "preflight", "receipt-recovery", observed_at=proof["observed_at_utc"],
                      context=context, receipt=proof)
            return publish_if_complete(root, assignment, attempt, packet, runtime, proof, deadline)
        try:
            identity = observe_services(attempt, runtime, deadline)
        except QaError as error:
            event(attempt, "runtime_unavailable", "wsl", reason=str(error))
            update_state(root, assignment, attempt.name, "interrupted")
            raise
        try:
            special = runtime.get("topology") in {"django", "hosting_https"}
            if incoming is not None:
                receipt = incoming
                if runtime.get("topology") == "django":
                    actual = backend_probe(attempt, runtime, context, deadline)
                    if receipt.get("client") != actual:
                        raise QaError("El recibo externo difiere de la observación del cliente Django.")
            elif runtime.get("topology") == "django" and delivery:
                client = backend_probe(attempt, runtime, context, deadline)
                receipt = {
                    "client": client, "copy_id": client["copy"]["id"],
                    "observed_at_utc": utc_text(), "delivery_id": delivery["delivery_id"],
                    "delivery_sha256": delivery["delivery_sha256"],
                }
            else:
                raise QaError("Falta el recibo de la comprobación del cliente titular.")
            if delivery and 'topology' in packet:
                check_delivery_receipt(receipt, delivery)
            validation = check_special_preflight if special else check_preflight
            proof = validation(attempt, runtime, identity, context, receipt, deadline)
            if delivery:
                proof.update(delivery_id=delivery["delivery_id"], delivery_sha256=delivery["delivery_sha256"])
            if not special:
                command([runtime["node"], attempt / "source/frontend/qa/admission-receipts.js", "append"],
                        cwd=attempt, env=environment(attempt, runtime), deadline=deadline,
                        label="el registro de admisión #627", payload=json.dumps(proof))
            proof["receipt_sha256"] = digest_json(incoming if incoming is not None else receipt)
            write_json(path, proof)
            client_name = "django-client" if runtime.get("topology") == "django" else "navegador"
            event(attempt, "preflight", client_name, observed_at=proof["observed_at_utc"], context=context, receipt=proof)
            return publish_if_complete(root, assignment, attempt, packet, runtime, proof, deadline)
        except (QaError, OSError, ValueError) as error:
            event(attempt, "admission_blocked", "launcher", context=context, reason=reason_for(error))
            raise


def return_assignment(root, args):
    assignment, attempt, packet = read_attempt(root, args)
    with locked(attempt / ".operation.lock", wait=False):
        state = private_json(assignment / "state.json")
        receipt = None
        needs_receipt = (attempt / "delivery.json").exists() and "topology" in packet
        if needs_receipt:
            if args.receipt is None:
                raise QaError("Hace falta la devolución del titular con evidencia y custodia conciliadas.")
            receipt = return_intent(attempt, packet, json_input(args.receipt))
        if state["status"] == "returned":
            return report(assignment)
        action = "recovery_checkpoint" if args.for_retry else "return"
        return_id = receipt["delivery_id"] if receipt else None
        result = next((entry for entry in events_at(attempt)
                       if entry["phase"] == action and entry.get("return_id") == return_id), None)
        if result is None:
            services = {}
            try:
                services = release_services(attempt)
                ports = verified_configuration(attempt)["ports"].values() if (attempt / "configuration.json").exists() else ()
                windows = windows_listener_inventory(ports, attempt)
                if windows["listeners"]:
                    raise QaError("Windows conserva un listener reservado para este intento.")
            except (QaError, OSError, ValueError) as error:
                event(attempt, "release_pending", "launcher", reason=reason_for(error), return_id=return_id,
                      released=getattr(error, "released", services))
                update_state(root, assignment, attempt.name, "interrupted")
                raise
            evidence = {key: receipt[key] for key in ("custody_ref", "evidence_ref", "evidence_sha256", "custody_sha256")} if receipt else {}
            result = event(attempt, action, args.source, released=services, windows=windows,
                           verdict_ref=args.verdict_ref, return_id=return_id, **evidence)
        status = "retryable" if args.for_retry else "returned"
        update_state(root, assignment, attempt.name, status, return_ref=result["source"],
                     returned_at_utc=result["at_utc"], verdict_ref=result.get("verdict_ref"))
    return report(assignment)


def note(root, args):
    assignment, attempt, _ = read_attempt(root, args)
    with locked(attempt / ".operation.lock", wait=False):
        state = private_json(assignment / "state.json")
        if args.phase == "first_action" and state["status"] != "dev_ready":
            raise QaError("El primer acto requiere el DEV LISTO vigente del reparto.")
        if args.phase == "first_action":
            delivery = next(row for row in events_at(attempt) if row["phase"] == "dev_ready")
            if utc_ns(args.at) < utc_ns(delivery["at_utc"]):
                raise QaError("El primer acto observado precede a DEV LISTO.")
        end = args.until
        if end is not None and utc_ns(end) < utc_ns(args.at):
            raise QaError("El fin de la espera precede a su inicio.")
        return event(attempt, args.phase, args.source, observed_at=args.at, reason=args.reason, until_utc=end)


def prepare(root, args):
    path, manifest, _, mode = prepare_version(
        root, REPO, args.sha, args.node, time.monotonic() + args.budget_seconds, reuse=True,
        from_cold_artifact=args.from_cold_artifact, frontend=args.topology == "nuxt_django",
    )
    return {"artifact": path.name, "mode": mode, **manifest}


def show(root, args):
    return report(root / "assignments" / reference(args.id, "reparto"))


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True, help="Dedicated private WSL directory created with mktemp -d")
    parser.add_argument("--node", help="Absolute path to the Node 22 binary, if absent from PATH")
    tasks = parser.add_subparsers(dest="action", required=True)

    prepare_cmd = tasks.add_parser("prepare-version")
    prepare_cmd.add_argument("--sha", required=True)
    prepare_cmd.add_argument("--budget-seconds", required=True, type=int)
    prepare_cmd.add_argument("--from-cold-artifact", help="Reuse the verified empty schema of a cold run of this SHA")
    prepare_cmd.add_argument("--topology", choices=("django", "hosting_https", "nuxt_django"), default="nuxt_django")
    prepare_cmd.set_defaults(handler=prepare)

    start_cmd = tasks.add_parser("start")
    start_cmd.add_argument("--assignment", required=True, type=Path)
    start_cmd.add_argument("--attempt", required=True)
    start_cmd.add_argument("--cold", action="store_true")
    start_cmd.add_argument("--retry-of")
    start_cmd.add_argument("--reason")
    start_cmd.add_argument("--frontend-port", type=int)
    start_cmd.add_argument("--api-port", type=int)
    start_cmd.add_argument("--https-port", type=int)
    start_cmd.set_defaults(handler=start)

    for name, handler in (("bind", bind), ("admit", admit), ("return", return_assignment), ("note", note), ("report", show)):
        task = tasks.add_parser(name)
        task.add_argument("--id", required=True)
        task.set_defaults(handler=handler)
        if name != "report":
            task.add_argument("--attempt", required=True)
        if name in {"bind", "admit"}:
            task.add_argument("--context", required=True)
        if name == "bind":
            task.add_argument("--browser-instance", required=True)
            task.add_argument("--prepare-proof-sha256")
        if name == "admit":
            task.add_argument("--receipt", type=Path)
        if name in {"return", "note"}:
            task.add_argument("--source", required=True)
        if name == "return":
            task.add_argument("--for-retry", action="store_true")
            task.add_argument("--receipt", type=Path)
            task.add_argument("--verdict-ref")
        if name == "note":
            task.add_argument("--at", required=True)
            task.add_argument("--until")
            task.add_argument("--phase", choices=("first_action", "wait", "verdict"), required=True)
            task.add_argument("--reason", required=True)
    return parser.parse_args()


def main():
    os.umask(0o077)
    args = parse_args()
    try:
        for key in ("source", "reason", "verdict_ref"):
            value = getattr(args, key, None)
            if value is not None and not is_text(value):
                raise QaError(f"Referencia inválida para {key}.")
        root = state_root(args.root, REPO)
        print(json.dumps(args.handler(root, args), ensure_ascii=False))
    except (QaError, OSError, ValueError, sqlite3.Error, KeyboardInterrupt) as error:
        print("QA DEV · " + reason_for(error), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
