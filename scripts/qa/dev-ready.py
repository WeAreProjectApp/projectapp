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
    PreparationProcessesPending, check_binding, command, launch_services, manage, prepare_copy, prepare_version,
    release_services, remaining, runtime_env, verify_runtime,
)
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


def record_contexts(attempt, packet, corpus, runtime, deadline):
    baseline = corpus["baseline"]
    for context in packet["contexts"]:
        route = context["route"].replace("{baseline_route}", baseline["route"])
        project = baseline.get("project")
        if project and "{project_id}" in route:
            route = route.replace("{project_id}", str(project["id"]))
        if "{history_id}" in route:
            document = baseline.get("documents", {}).get("history", {})
            if not document.get("id"):
                raise QaError("El corpus no ofrece el documento testigo solicitado.")
            route = route.replace("{history_id}", str(document["id"]))
        case = packet["case_id"] + "-" + context["id"]
        args = [
            "--expected-sha", packet["sha"], "--case", case, "--actor", context["actor"],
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
        return report(assignment)
    deadline = budget(packet)
    with locked(attempt / ".operation.lock", wait=False):
        if private_json(assignment / "state.json") != {"attempt_id": attempt.name, "status": "starting"}:
            raise QaError("El reparto ya cambió de estado antes de iniciar la copia.")
        try:
            event(attempt, "input_inventory", "wsl", declared=packet["preexisting_inputs"],
                  npm_download_cache=(Path.home() / ".npm/_cacache").is_dir(),
                  pip_download_cache=(Path.home() / ".cache/pip").is_dir())
            version, manifest, node, mode = prepare_version(
                root, REPO, packet["sha"], args.node, deadline, reuse=not args.cold,
                cold_checkout=attempt / "source" if args.cold else None,
            )
            event(attempt, "version_qualified", "launcher", mode=mode, cold_requested=args.cold, artifact=version.name,
                  prepared_from_utc=manifest["started_at_utc"], prepared_to_utc=manifest["complete_at_utc"],
                  toolchain=manifest["inputs"]["toolchain"], schema=manifest["schema"],
                  sqlite_sha256=manifest["sqlite_sha256"], node_modules_sha256=manifest["node_modules_sha256"],
                  installed_node_lock_sha256=manifest["installed_node_lock_sha256"],
                  sqlite_migration_usage=manifest["sqlite_migration_usage"],
                  sqlite_schema_source=manifest["sqlite_schema_source"],
                  version_phases=[row for row in events_at(version) if row["phase"] in {"phase_start", "phase_end"}])
            corpus = prepare_copy(REPO, attempt, packet, version, manifest, deadline)
            runtime = launch_services(attempt, packet, version, node, deadline, args.frontend_port, args.api_port)
            record_contexts(attempt, packet, corpus, runtime, deadline)
            event(attempt, "data_ready", "wsl", evidence="data/qa-manifest.json", database={
                "device": corpus["copy"]["database_device"], "inode": corpus["copy"]["database_inode"],
                "recipe": corpus["recipe"],
            })
            identity = verify_runtime(attempt, runtime, deadline, wait=True)
            event(attempt, "services_available", "wsl", identity=identity)
            if args.retry_of:
                event(attempt, "recovery", "wsl", previous_attempt=args.retry_of, identity=identity)
            update_state(root, assignment, attempt.name, "available")
        except (QaError, OSError, ValueError, sqlite3.Error, KeyboardInterrupt) as error:
            close_after_failure(root, assignment, attempt, error)
            raise
    return {
        "phase": "services_available", "assignment_id": assignment.name, "attempt_id": attempt.name,
        "origin": runtime["origin"], "api_origin": runtime["api_origin"],
        "sha": packet["sha"], "copy_id": identity["django"]["copy_id"],
        "contexts": [ctx["id"] for ctx in packet["contexts"]], "browser_probe": runtime["origin"] + "/__qa/admission",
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
    identity = verify_runtime(attempt, runtime, deadline)
    for context, path in received.items():
        check_preflight(attempt, runtime, identity, context, private_json(path), deadline)
    for prior in events_at(attempt):
        if prior["phase"] == "dev_ready":
            update_state(root, assignment, attempt.name, "dev_ready")
            return prior
    remaining(deadline)
    final = event(attempt, "dev_ready", "launcher", assignment_id=assignment.name, attempt_id=attempt.name,
                  sha=packet["sha"], copy_id=proof["copy_id"], origin=runtime["origin"], api_origin=runtime["api_origin"],
                  contexts=list(received), assigned_at_utc=packet["assigned_at_utc"], dispatch_source=packet["source"])
    update_state(root, assignment, attempt.name, "dev_ready")
    return final


def admit(root, args):
    assignment, attempt, packet = read_attempt(root, args)
    context = reference(args.context, "contexto")
    with locked(attempt / ".operation.lock", wait=False):
        require_available(assignment, attempt)
        deadline = budget(packet)
        runtime = private_json(attempt / "runtime.json")
        try:
            identity = verify_runtime(attempt, runtime, deadline)
        except QaError as error:
            event(attempt, "runtime_unavailable", "wsl", reason=str(error))
            update_state(root, assignment, attempt.name, "interrupted")
            raise
        try:
            proof = check_preflight(attempt, runtime, identity, context, json_input(args.receipt), deadline)
            path = attempt / f"admitted-{context}.json"
            if not path.exists() or private_json(path) != proof:
                command([runtime["node"], attempt / "source/frontend/qa/admission-receipts.js", "append"],
                        cwd=attempt, env=environment(attempt, runtime), deadline=deadline,
                        label="el registro de admisión #627", payload=json.dumps(proof))
                write_json(path, proof)
                event(attempt, "preflight", "navegador", observed_at=proof["observed_at_utc"], context=context, receipt=proof)
            return publish_if_complete(root, assignment, attempt, packet, runtime, proof, deadline)
        except (QaError, OSError, ValueError) as error:
            event(attempt, "admission_blocked", "launcher", context=context, reason=reason_for(error))
            raise


def return_assignment(root, args):
    assignment, attempt, _ = read_attempt(root, args)
    with locked(attempt / ".operation.lock", wait=False):
        state = private_json(assignment / "state.json")
        if state["status"] == "returned":
            return report(assignment)
        try:
            services = release_services(attempt)
        except QaError as error:
            event(attempt, "release_pending", "launcher", reason=str(error), released=getattr(error, "released", {}))
            update_state(root, assignment, attempt.name, "interrupted")
            raise
        at = utc_text()
        action = "recovery_checkpoint" if args.for_retry else "return"
        event(attempt, action, args.source, observed_at=at, released=services, verdict_ref=args.verdict_ref)
        status = "retryable" if args.for_retry else "returned"
        update_state(root, assignment, attempt.name, status, return_ref=args.source,
                     returned_at_utc=at, verdict_ref=args.verdict_ref)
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
        from_cold_artifact=args.from_cold_artifact,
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
    prepare_cmd.set_defaults(handler=prepare)

    start_cmd = tasks.add_parser("start")
    start_cmd.add_argument("--assignment", required=True, type=Path)
    start_cmd.add_argument("--attempt", required=True)
    start_cmd.add_argument("--cold", action="store_true")
    start_cmd.add_argument("--retry-of")
    start_cmd.add_argument("--reason")
    start_cmd.add_argument("--frontend-port", type=int)
    start_cmd.add_argument("--api-port", type=int)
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
            task.add_argument("--receipt", required=True, type=Path)
        if name in {"return", "note"}:
            task.add_argument("--source", required=True)
        if name == "return":
            task.add_argument("--for-retry", action="store_true")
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
