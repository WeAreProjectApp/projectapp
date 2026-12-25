"""Dispatch configuration and durable delivery/return receipts for the QA launcher."""

import json
import os
import re
import secrets
import stat
import time
from hashlib import sha256

from dev_ready_environment import digest_json, ports_for_launch
from dev_ready_records import (
    QaError, event, events_at, is_text, private_directory, private_json, utc_ns, utc_text, write_json,
)

RETURN_REF = re.compile(r"[a-z0-9][a-z0-9-]{0,47}\.json")
SHA256 = re.compile(r"[a-f0-9]{64}")
MAX_RECEIPT_BYTES = 65536

INHERITED_SELECTORS = {
    "PROJECTAPP_QA_CASE_ID": "case_id",
    "PROJECTAPP_QA_ATTEMPT_ID": "attempt_id",
    "PROJECTAPP_QA_ASSIGNMENT_ID": "assignment_id",
    "FAKE_DATA_ROOT": "data_root",
}


def configuration(packet, attempt, args):
    topology = packet.get("topology", "nuxt_django")
    ports = packet.get("ports", {})
    overrides = {name: getattr(args, name + "_port", None) for name in ("frontend", "api", "https")}
    if any(number is not None and (name not in ports and "topology" in packet
                                  or name in ports and number != ports[name])
           for name, number in overrides.items()):
        raise QaError("El puerto indicado al lanzador difiere de la reserva del reparto.")
    config = {
        "round_id": packet.get("round_id"),
        "assignment_id": packet["assignment_id"], "attempt_id": attempt.name,
        "case_id": packet["case_id"], "owner": packet["owner"],
        "return_custodian": packet.get("return_custodian"),
        "sha": packet["sha"], "topology": topology, "ports": ports,
        "cold": bool(args.cold or packet.get("migration_criterion", False)),
        "source_root": str(attempt / "source"), "data_root": str(attempt / "data"),
        "profile": packet["profile"], "recipe": packet["recipe"],
        "contexts": packet["contexts"], "resources": packet["resources"],
        "destinations": {
            "email": str(attempt / "data/mail"), "media": str(attempt / "data/media"),
            "private_media": str(attempt / "data/private-media"), "payments": "disabled",
            "messaging": "disabled",
        },
    }
    for selector, key in INHERITED_SELECTORS.items():
        inherited = os.environ.get(selector)
        if inherited is not None and inherited != config[key]:
            raise QaError(f"El selector {selector} pertenece a otra preparación.")
    if topology == "nuxt_django":
        frontend, api = ports_for_launch(ports.get("frontend", overrides["frontend"]),
                                         ports.get("api", overrides["api"]))
        config.update(ports={"frontend": frontend, "api": api},
                      origin=f"http://127.0.0.1:{frontend}", api_origin=f"http://127.0.0.1:{api}")
    elif topology == "hosting_https":
        port = ports["https"]
        config.update(origin=f"https://127.0.0.1:{port}", api_origin="")
    else:
        config.update(origin="", api_origin="")
    config["sha256"] = digest_json(config)
    private_directory(attempt / "return-evidence", create=True)
    write_json(attempt / "configuration.json", config)
    return config


def verified_configuration(attempt):
    config = private_json(attempt / "configuration.json")
    expected = config.pop("sha256", None)
    if expected != digest_json(config) or (
        config.get("attempt_id"), config.get("assignment_id"), config.get("source_root"), config.get("data_root"),
    ) != (attempt.name, attempt.parent.name, str(attempt / "source"), str(attempt / "data")):
        raise QaError("El manifiesto no corresponde a los recursos del intento.")
    return {**config, "sha256": expected}


def resolve_configuration(attempt, corpus):
    config = verified_configuration(attempt)
    recipe = corpus["recipe"]
    if (recipe.get("profile") != config["profile"] or recipe.get("sha") != config["sha"]
            or any(recipe.get(field) != value for field, value in config["recipe"].items())):
        raise QaError("El perfil y la receta del corpus difieren del manifiesto.")
    baseline = corpus["baseline"]
    project = baseline.get("project") or {}
    history = baseline.get("documents", {}).get("history") or {}
    selectors = {"baseline_route": baseline["route"], "project_id": project.get("id"), "history_id": history.get("id")}
    actors = {actor["key"] for actor in baseline["actors"]}
    for context in config["contexts"]:
        original = context["route"]
        route = original
        for field, value in selectors.items():
            if value is not None:
                route = route.replace("{" + field + "}", str(value))
        if "{" in route or "}" in route or (context["mode"] == "prepare" and context["actor"] not in actors):
            raise QaError("El actor o la ruta efectiva del contexto no pertenece al corpus aprobado.")
        context["route_template"] = original
        context["route"] = route
    config["derived_from_sha256"] = config.pop("sha256")
    config["sha256"] = digest_json(config)
    write_json(attempt / "configuration.json", config)
    return config


def publication(attempt, packet, copy_id=None):
    path = attempt / "delivery.json"
    if path.exists():
        delivery = private_json(path)
        payload = {k: v for k, v in delivery.items() if k != "delivery_sha256"}
        config = verified_configuration(attempt)
        if (delivery.get("configuration_sha256") != config["sha256"]
                or delivery.get("delivery_sha256") != digest_json(payload)
                or (copy_id is not None and delivery.get("copy_id") != copy_id)):
            raise QaError("La entrega guardada no corresponde al manifiesto o la copia.")
    else:
        config = verified_configuration(attempt)
        delivery = {
            "phase": "delivery", "delivery_id": secrets.token_hex(16),
            "configuration_sha256": config["sha256"], "assignment_id": config["assignment_id"],
            "attempt_id": config["attempt_id"], "case_id": config["case_id"], "qa_owner": config["owner"],
            "return_custodian": config["return_custodian"],
            "assigned_at_utc": packet["assigned_at_utc"], "published_at_utc": utc_text(),
            "deadline_utc": utc_text(utc_ns(packet["assigned_at_utc"]) + packet["budget_seconds"] * 1_000_000_000),
            "sha": config["sha"], "copy_id": copy_id, "origin": config["origin"], "api_origin": config["api_origin"],
            "topology": config["topology"], "contexts": [item["id"] for item in config["contexts"]],
        }
        if config["topology"] == "hosting_https":
            runtime = private_json(attempt / "runtime.json")
            delivery["tls"] = {
                "certificate": "hosting-ca.pem", "sha256": runtime["ca_sha256"],
                "server_sha256": runtime["certificate_sha256"],
            }
        delivery["delivery_sha256"] = digest_json(delivery)
        write_json(path, delivery)
    if not any(row.get("delivery_id") == delivery["delivery_id"] for row in events_at(attempt)):
        event(attempt, "delivery", "launcher", **{k: v for k, v in delivery.items() if k != "phase"})
    return delivery


def check_delivery_receipt(receipt, delivery, *, require_current=True):
    for key in ("delivery_id", "delivery_sha256"):
        if receipt.get(key) != delivery[key]:
            raise QaError("El recibo pertenece a otra entrega o intento.")
    at = utc_ns(receipt.get("observed_at_utc"))
    cutoff = min(time.time_ns(), utc_ns(delivery["deadline_utc"])) if require_current else time.time_ns()
    if not utc_ns(delivery["published_at_utc"]) <= at <= cutoff:
        raise QaError("El recibo es anterior a la entrega, está vencido o tiene una hora futura.")


def _sealed_evidence(directory, name, expected_sha):
    if not isinstance(name, str) or not RETURN_REF.fullmatch(name):
        raise QaError("La referencia de evidencia debe identificar un recibo privado de este intento.")
    if not isinstance(expected_sha, str) or not SHA256.fullmatch(expected_sha):
        raise QaError("Hace falta la huella de la evidencia de devolución.")
    try:
        fd = os.open(directory / name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o600:
                raise QaError("La evidencia de devolución debe ser privada y pertenecer al custodio local.")
            raw = stream.read(MAX_RECEIPT_BYTES + 1)
    except OSError as error:
        raise QaError("El archivo de evidencia o custodia de la devolución no está disponible.") from error
    if len(raw) > MAX_RECEIPT_BYTES or sha256(raw).hexdigest() != expected_sha:
        raise QaError("La huella del recibo de devolución difiere de la evidencia acreditada.")
    try:
        proof = json.loads(raw)
    except (UnicodeError, ValueError) as error:
        raise QaError("La evidencia de devolución no conserva un recibo íntegro.") from error
    if not isinstance(proof, dict):
        raise QaError("La evidencia de devolución necesita un objeto de recibo.")
    return proof


def _return_evidence(attempt, receipt, delivery, identity):
    try:
        directory = private_directory(attempt / "return-evidence")
    except OSError as error:
        raise QaError("Falta el expediente privado de devolución.") from error
    qa = _sealed_evidence(directory, receipt.get("evidence_ref"), receipt.get("evidence_sha256"))
    custody = _sealed_evidence(directory, receipt.get("custody_ref"), receipt.get("custody_sha256"))
    for proof in (qa, custody):
        if any(proof.get(key) != value for key, value in identity.items()):
            raise QaError("El recibo de evidencia o custodia pertenece a otro titular o intento.")
        check_delivery_receipt(proof, delivery, require_current=False)
    if not utc_ns(qa["observed_at_utc"]) <= utc_ns(custody["observed_at_utc"]) <= utc_ns(receipt["observed_at_utc"]):
        raise QaError("Las marcas de QA, custodia y devolución no conservan su orden.")
    preflights = {
        context: digest_json(private_json(path))
        for context in delivery["contexts"]
        if (path := attempt / f"admitted-{context}.json").is_file()
    }
    if qa.get("kind") != "qa_release" or qa.get("contexts") != receipt["contexts"] or qa.get("preflights") != preflights:
        raise QaError("La entrega de QA no acredita los contextos y recibos de este intento.")
    if (custody.get("kind") != "custody_acceptance" or custody.get("accepted") is not True
            or not is_text(custody.get("custodian")) or custody["custodian"] != delivery["return_custodian"]
            or custody.get("qa_evidence_sha256") != receipt["evidence_sha256"]
            or custody.get("effects_reconciled") is not True or custody.get("retained") != []):
        raise QaError("La custodia aún tiene efectos inciertos, retenciones o una evidencia distinta.")


def return_intent(attempt, packet, receipt):
    delivery = publication(attempt, packet)
    identity = {
        key: delivery[key] for key in (
            "assignment_id", "attempt_id", "case_id", "copy_id", "sha", "delivery_id", "delivery_sha256",
        )
    }
    identity["qa_owner"] = packet["owner"]
    for key, value in identity.items():
        if receipt.get(key) != value:
            raise QaError("La devolución no pertenece al titular, intento y copia vigentes.")
    check_delivery_receipt(receipt, delivery, require_current=False)
    contexts = receipt.get("contexts")
    if not isinstance(contexts, list) or any(not isinstance(item, str) for item in contexts) or sorted(contexts) != sorted(delivery["contexts"]):
        raise QaError("QA todavía conserva un contexto o entregó un conjunto distinto.")
    if receipt.get("effects_reconciled") is not True or not receipt.get("evidence_ref") or not receipt.get("custody_ref"):
        raise QaError("La devolución requiere evidencia, custodia y conciliación de efectos.")
    if receipt.get("retained") != []:
        raise QaError("El intento conserva recursos bajo retención.")
    _return_evidence(attempt, receipt, delivery, identity)
    return receipt
