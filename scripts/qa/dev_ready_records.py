"""Private dispatch records and elapsed-time calculation for ProjectApp QA DEV."""

import calendar
import fcntl
import json
import os
import re
import stat
import time
from contextlib import contextmanager
from datetime import date, datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import urlsplit

REFERENCE = re.compile(r"[a-z0-9][a-z0-9-]{0,47}")
SHA = re.compile(r"[0-9a-f]{40}")
UTC = re.compile(r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.(\d{1,9}))?Z")
SECOND = 1_000_000_000
SLA = 300 * SECOND
OBJECTIVE = 360 * SECOND
TOPOLOGIES = {'django': (), 'hosting_https': ('https',), 'nuxt_django': ('frontend', 'api')}
ROOT_MARKER = {"project": "projectapp", "schema_version": 1}
DISPATCH_KEYS = ("assignment_id", "case_id", "sha", "assigned_at_utc", "source")
REQUIRED_TEXT = ("script_ref", "modality", "owner", "return_condition")
PERMISSIONS = {"panel_login", "company_accounting", "evaluate_requests"}
CAPABILITIES = {"file_select", "download"}


class QaError(Exception):
    """An operational error with a message safe for the receipt."""


def utc_text(ns=None):
    seconds, nanos = divmod(time.time_ns() if ns is None else ns, SECOND)
    return datetime.fromtimestamp(seconds, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S") + f".{nanos:09d}Z"


def utc_ns(value):
    match = UTC.fullmatch(value) if isinstance(value, str) else None
    if not match:
        raise QaError("Indica una marca UTC con precisión y zona Z.")
    try:
        seconds = calendar.timegm(datetime.fromisoformat(match[1]).utctimetuple())
    except ValueError:
        raise QaError("La marca UTC no es válida.") from None
    return seconds * SECOND + int((match[2] or "").ljust(9, "0"))


def reference(value, field):
    if not isinstance(value, str) or not REFERENCE.fullmatch(value):
        raise QaError(f"Identificador inválido para {field}.")
    return value


def is_text(value):
    return isinstance(value, str) and 0 < len(value) <= 512 and all(char.isprintable() for char in value)


def json_input(path):
    with path.open(encoding="utf-8") as stream:
        try:
            value = json.loads(stream.read(65537))
        except ValueError:
            raise QaError("El JSON del encargo o recibo no es válido.") from None
    if not isinstance(value, dict):
        raise QaError("El encargo o recibo requiere un objeto JSON.")
    return value


def private_directory(path, create=False):
    if create:
        path.mkdir(mode=0o700, exist_ok=True)
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
        raise QaError("La raíz y sus carpetas deben ser propias, privadas y sin enlaces.")
    return path


@contextmanager
def locked(path, *, wait=True):
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o600:
            raise QaError("El bloqueo de QA DEV debe ser un archivo privado propio.")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))
        except BlockingIOError:
            raise QaError("Otra operación está usando estos recursos de QA DEV.") from None
        yield
    finally:
        os.close(fd)


def private_json(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, encoding="utf-8") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o600:
            raise QaError("El expediente no conserva el propietario o los permisos.")
        try:
            result = json.load(stream)
        except ValueError:
            raise QaError("El expediente no conserva un JSON íntegro.") from None
    if not isinstance(result, dict):
        raise QaError("El expediente no conserva un objeto JSON.")
    return result


def write_json(path, value):
    with NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", delete=False) as stream:
        temporary = Path(stream.name)
        try:
            json.dump(value, stream, ensure_ascii=False, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
            temporary.replace(path)
            fd = os.open(path.parent, os.O_DIRECTORY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
        finally:
            temporary.unlink(missing_ok=True)


def state_root(path, repo):
    if os.environ.get("DJANGO_ENV") == "production":
        raise QaError("La entrada pertenece exclusivamente a QA DEV aislado.")
    if not path.is_absolute() or path.resolve() != path or path.is_relative_to(repo) or repo.is_relative_to(path):
        raise QaError("Usa una raíz absoluta dedicada y externa a la copia de código.")
    private_directory(path)
    with locked(path / ".workspace.lock"):
        marker = path / "qa-dev-ready.json"
        if not marker.exists():
            if any(entry.name != ".workspace.lock" for entry in path.iterdir()):
                raise QaError("La raíz nueva de QA DEV debe estar vacía.")
            write_json(marker, ROOT_MARKER)
        if private_json(marker) != ROOT_MARKER:
            raise QaError("La raíz pertenece a otro expediente.")
        private_directory(path / "assignments", create=True)
        private_directory(path / "versions", create=True)
    return path


def dispatch_identity(packet):
    reference(packet.get("assignment_id"), "reparto")
    reference(packet.get("case_id"), "caso")
    if not SHA.fullmatch(str(packet.get("sha", ""))) or not is_text(packet.get("source")):
        raise QaError("El reparto necesita SHA completo y fuente efectiva.")
    utc_ns(packet.get("assigned_at_utc"))
    return {key: packet[key] for key in DISPATCH_KEYS}


def validate_context(context, case, topology='nuxt_django'):
    if not isinstance(context, dict):
        raise QaError("Cada contexto necesita un objeto de asignación.")
    context_id = reference(context.get("id"), "contexto")
    if topology != "django":
        reference(context.get("browser_ref"), "navegador")
    if len(case + "-" + context_id) > 64:
        raise QaError("La referencia del fixture supera el límite de ProjectApp.")
    modes = {"prepare", "public"} if topology != "nuxt_django" else {"prepare", "login", "register", "recover"}
    if context.get("mode") not in modes or (topology == "hosting_https" and context["mode"] != "public"):
        raise QaError("Falta modalidad de acceso del contexto.")
    actor = context.get("actor")
    if not (actor == "anonymous" if context["mode"] == "public" else
            re.fullmatch(r"[a-z0-9._+-]+@example\.test", str(actor or ""))):
        raise QaError("Usa un actor sintético del catálogo de ProjectApp.")
    route = context.get("route")
    if not is_text(route) or not route.startswith("/") or route.startswith("//") or "\\" in route:
        raise QaError("Falta la ruta interna del contexto.")
    if topology == "django" and not route.startswith("/api/"):
        raise QaError("El cliente Django requiere una ruta interna de API.")
    if topology == "hosting_https" and urlsplit(route).path not in (
        "/hosting-fixture/deep", "/hosting-fixture/other", "/panel/hosting-fixture",
    ):
        raise QaError("Hosting requiere un documento del adaptador ficticio.")
    if type(context.get("expected_status", 200)) is not int or not 100 <= context.get("expected_status", 200) < 600:
        raise QaError("Indica un estado HTTP esperado para el contexto.")
    permissions = context.get("permissions")
    if not isinstance(permissions, dict) or not permissions or any(
        key not in PERMISSIONS or type(value) is not bool for key, value in permissions.items()
    ):
        raise QaError("Declara los permisos esperados del contexto.")
    capabilities = context.get("capabilities")
    if not isinstance(capabilities, list) or any(not isinstance(value, str) or value not in CAPABILITIES for value in capabilities):
        raise QaError("Declara las capacidades exigidas, incluso si la lista está vacía.")
    return context_id


def validate_packet(packet):
    if utc_ns(packet.get("assigned_at_utc")) > time.time_ns():
        raise QaError("El reloj local sitúa el reparto efectivo en el futuro.")
    if packet.get("schema_version") != 1 or any(not is_text(packet.get(key)) for key in REQUIRED_TEXT):
        raise QaError("Faltan guion, modalidad, titular o condición de devolución del reparto.")
    reference(packet.get("slot"), "dupla o titular")
    resources = packet.get("resources")
    if not isinstance(resources, list) or not resources:
        raise QaError("Falta la reserva autorizada de recursos.")
    for resource in resources:
        reference(resource, "reserva")
    if type(packet.get("budget_seconds")) is not int or packet["budget_seconds"] < 1:
        raise QaError("Falta el presupuesto operativo del ensayo.")
    upstream = packet.get("preexisting_inputs")
    if not isinstance(upstream, list) or any(not is_text(item) for item in upstream):
        raise QaError("Declara los insumos existentes al reparto, incluso si la lista está vacía.")
    recipe = packet.get("recipe")
    if (packet.get("profile") not in {"b04", "staff", "su"} or not isinstance(recipe, dict)
            or type(recipe.get("count")) is not int or recipe["count"] < 1
            or type(recipe.get("seed")) is not int):
        raise QaError("Declara perfil, volumen y semilla de la receta ficticia.")
    try:
        anchor = recipe.get("anchor_date", "")
        if date.fromisoformat(anchor).isoformat() != anchor:
            raise ValueError
    except (TypeError, ValueError):
        raise QaError("Declara una fecha ancla ISO válida.") from None
    contexts = packet.get("contexts")
    if not isinstance(contexts, list) or not contexts:
        raise QaError("El guion debe identificar todos los contextos requeridos.")
    topology = packet.get("topology", "nuxt_django")
    if not isinstance(topology, str) or topology not in TOPOLOGIES:
        raise QaError("Indica una topología QA admitida.")
    ports = packet.get("ports", {})
    if (not isinstance(ports, dict) or ("topology" in packet and set(ports) != set(TOPOLOGIES[topology]))
            or any(type(port) is not int or not 1024 <= port <= 65535 for port in ports.values())
            or len(set(ports.values())) != len(ports)):
        raise QaError("La reserva de puertos no corresponde a la topología.")
    if 'topology' in packet and not is_text(packet.get("return_custodian")):
        raise QaError("El reparto debe indicar el custodio de la devolución.")
    if type(packet.get("migration_criterion", False)) is not bool:
        raise QaError("El criterio de migraciones debe declararse como booleano.")
    ids = [validate_context(context, packet["case_id"], topology) for context in contexts]
    if len(set(ids)) != len(ids):
        raise QaError("Los contextos del reparto deben ser distintos.")
    if topology != 'django' and len({context['browser_ref'] for context in contexts}) != len(contexts):
        raise QaError("Cada contexto requiere una reserva de navegador diferenciada.")
    predecessor = packet.get("predecessor")
    if predecessor is not None:
        if not isinstance(predecessor, dict) or any(not is_text(predecessor.get(key)) for key in ("verdict_ref", "return_ref")):
            raise QaError("Faltan dictamen y devolución acreditados del precedente.")
        reference(predecessor.get("assignment_id"), "reparto anterior")
        if predecessor["assignment_id"] == packet["assignment_id"]:
            raise QaError("El caso no puede depender de su propio reparto.")
        returned_at = predecessor.get("returned_at_utc")
        if returned_at is None:
            raise QaError("Falta la hora UTC acreditada de devolución del precedente.")
        if utc_ns(returned_at) > utc_ns(packet["assigned_at_utc"]):
            raise QaError("La devolución acreditada debe preceder al reparto del sucesor.")


def clock_sample():
    first = time.clock_gettime_ns(time.CLOCK_BOOTTIME)
    wall = time.time_ns()
    last = time.clock_gettime_ns(time.CLOCK_BOOTTIME)
    return {
        "recorded_at_utc": utc_text(wall), "boottime_ns": (first + last) // 2,
        "clock_uncertainty_ns": (last - first + 1) // 2,
        "boot_id": Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
    }


def event(directory, phase, source, *, observed_at=None, **details):
    events_file = directory / "events.json"
    with locked(directory / ".events.lock"):
        events = private_json(events_file)["events"] if events_file.exists() else []
        clock = clock_sample()
        timestamp = observed_at or clock["recorded_at_utc"]
        utc_ns(timestamp)
        row = {
            "phase": phase, "at_utc": timestamp, "source": source,
            **clock, **details,
        }
        write_json(events_file, {"events": [*events, row]})
        return row


def events_at(directory):
    path = directory / "events.json"
    return private_json(path)["events"] if path.exists() else []


def enforce_predecessor(root, packet):
    predecessor = packet.get("predecessor")
    if predecessor:
        prior = root / "assignments" / predecessor["assignment_id"] / "state.json"
        if prior.exists():
            state = private_json(prior)
            if state["status"] != "returned" or state.get("return_ref") != predecessor["return_ref"]:
                raise QaError("La devolución del precedente aún no está acreditada.")
            if utc_ns(predecessor["returned_at_utc"]) != utc_ns(state.get("returned_at_utc")):
                raise QaError("La hora de devolución no coincide con el cierre del precedente.")
            if state.get("verdict_ref") != predecessor["verdict_ref"]:
                raise QaError("El dictamen del precedente no coincide con su devolución.")


def enforce_exclusivity(root, packet):
    for state_file in (root / "assignments").glob("*/state.json"):
        if state_file.parent.name == packet["assignment_id"]:
            continue
        state = private_json(state_file)
        if state["status"] == "returned":
            continue
        other = private_json(state_file.parent / "packet.json")
        if (other["case_id"] == packet["case_id"] or other["slot"] == packet["slot"]
                or set(other["resources"]) & set(packet["resources"])
                or set(other.get("ports", {}).values()) & set(packet.get("ports", {}).values())):
            raise QaError("Hay un caso activo o una reserva que coincide con el reparto.")


def register_attempt(root, packet, attempt_id, retry_of=None, reason=None):
    identity = dispatch_identity(packet)
    assignment = root / "assignments" / identity["assignment_id"]
    reference(attempt_id, "intento")
    with locked(root / ".dispatch.lock"):
        private_directory(assignment, create=True)
        dispatch_path = assignment / "dispatch.json"
        if dispatch_path.exists():
            if private_json(dispatch_path) != identity:
                raise QaError("El reparto ya tiene un caso, SHA, fuente y hora originales.")
        else:
            write_json(dispatch_path, identity)
            event(assignment, "assignment", identity["source"], observed_at=identity["assigned_at_utc"])
        try:
            validate_packet(packet)
            enforce_predecessor(root, packet)
            enforce_exclusivity(root, packet)
        except QaError as error:
            event(assignment, "dispatch_blocked", "launcher", reason=str(error), attempt_id=attempt_id)
            raise

        packet_path = assignment / "packet.json"
        if packet_path.exists() and private_json(packet_path) != packet:
            raise QaError("El contenido del reparto ya validado cambió.")
        state_path = assignment / "state.json"
        state = private_json(state_path) if state_path.exists() else {}
        attempt = assignment / attempt_id
        if state.get("status") == "returned":
            raise QaError("El reparto fue devuelto. Hace falta otro encargo.")
        if attempt.exists() and state.get("attempt_id") == attempt_id:
            return assignment, attempt, False
        if attempt.exists():
            raise QaError("El identificador de intento ya se usó.")
        if state:
            if state.get("status") != "retryable" or retry_of != state.get("attempt_id") or not is_text(reason):
                raise QaError("Para reintentar hace falta recuperar el intento anterior e indicar la causa.")
        elif retry_of is not None:
            raise QaError("El reparto aún no tiene intento anterior.")
        private_directory(attempt, create=True)
        if not packet_path.exists():
            write_json(packet_path, packet)
        if state:
            event(assignment, "retry", "launcher", previous_attempt=retry_of, attempt_id=attempt_id, reason=reason)
        write_json(state_path, {"attempt_id": attempt_id, "status": "starting"})
        event(attempt, "start", "launcher", attempt_id=attempt_id)
        return assignment, attempt, True


def update_state(root, assignment, attempt_id, status, **details):
    path = assignment / "state.json"
    with locked(root / ".dispatch.lock"):
        if private_json(path)["attempt_id"] != attempt_id:
            raise QaError("El intento ya no controla el reparto.")
        write_json(path, {"status": status, "attempt_id": attempt_id, **details})


def interval(end, start):
    if end is None or start is None:
        return "N/D"
    duration = utc_ns(end) - utc_ns(start)
    if duration < 0:
        return "N/D"
    seconds, nanos = divmod(duration, SECOND)
    return f"{seconds}.{nanos:09d}"


def source_resolution(value):
    match = UTC.fullmatch(value)
    return 10 ** (9 - len(match[2] or "")) - 1


def clock_difference(first, last):
    if (not first or not last or first.get("boot_id") != last.get("boot_id")
            or "clock_uncertainty_ns" not in first or "clock_uncertainty_ns" not in last):
        return None
    utc_delta = utc_ns(last["recorded_at_utc"]) - utc_ns(first["recorded_at_utc"])
    boot_delta = last["boottime_ns"] - first["boottime_ns"]
    drift = utc_delta - boot_delta
    tolerance = first["clock_uncertainty_ns"] + last["clock_uncertainty_ns"]
    return {
        "boot_id": last["boot_id"], "utc_delta_ns": utc_delta, "boottime_delta_ns": boot_delta,
        "difference_ns": drift, "tolerance_ns": tolerance,
        "uncertainty_for_threshold_ns": abs(drift) + tolerance if abs(drift) > tolerance else 0,
    }


def target_status(elapsed, uncertainty_ns=0, *, threshold=SLA):
    if elapsed == "N/D":
        return "N/D"
    whole, fraction = elapsed.split(".")
    measured = int(whole) * SECOND + int(fraction)
    if measured + uncertainty_ns < threshold:
        return "cumple"
    if measured - uncertainty_ns >= threshold:
        return "fuera_de_meta"
    return "N/D"


def report(assignment):
    dispatch = private_json(assignment / "dispatch.json")
    state_path = assignment / "state.json"
    state = private_json(state_path) if state_path.exists() else {"status": "incomplete"}
    packet_path = assignment / "packet.json"
    packet = private_json(packet_path) if packet_path.exists() else {}
    returned_at = (packet.get("predecessor") or {}).get("returned_at_utc")
    sequence = events_at(assignment)
    attempts = {
        path.name: events_at(path) for path in sorted(assignment.iterdir())
        if path.is_dir() and REFERENCE.fullmatch(path.name)
    }
    deliveries = [entry for entries in attempts.values() for entry in entries if entry["phase"] == "dev_ready"]
    first = min(deliveries, key=lambda item: utc_ns(item["at_utc"])) if deliveries else None
    elapsed = interval(first["at_utc"] if first else None, dispatch["assigned_at_utc"])
    original = next((row for row in sequence if row["phase"] == "assignment"), None)
    clocks = clock_difference(original, first)
    uncertainty = (clocks or {}).get("uncertainty_for_threshold_ns", 0)
    if first:
        uncertainty += source_resolution(dispatch["assigned_at_utc"]) + source_resolution(first["at_utc"])
    timing = {}
    for attempt_id, rows in attempts.items():
        marks = {}
        for row in rows:
            marks.setdefault(row["phase"], row["at_utc"])
        initial, data_ready = marks.get("start"), marks.get("data_ready")
        ready, action = marks.get("dev_ready"), marks.get("first_action")
        available = marks.get("services_available")
        browser = {}
        for row in rows:
            if row["phase"] in {"browser_bound", "preflight"}:
                browser.setdefault(row["context"], {}).setdefault(row["phase"], row["at_utc"])
        timing[attempt_id] = {
            "R_to_I": interval(initial, dispatch["assigned_at_utc"]),
            "I_to_F": interval(data_ready, initial), "F_to_L": interval(ready, data_ready),
            "L_to_A": interval(action, ready), "R_to_A": interval(action, dispatch["assigned_at_utc"]),
            "S_to_L": interval(ready, available),
            "browser_by_context": {
                context: {
                    "S_to_preflight": interval(values.get("preflight"), available),
                    "binding_to_preflight": interval(values.get("preflight"), values.get("browser_bound")),
                } for context, values in browser.items()
            },
        }
    return {
        **dispatch, "state": state, "first_valid_dev_ready": first,
        "seconds_D_to_R": interval(dispatch["assigned_at_utc"], returned_at) if packet.get("predecessor") else "N/A",
        "seconds_D_to_L": interval(first["at_utc"] if first else None, returned_at) if packet.get("predecessor") else "N/A",
        "timing_by_attempt": timing, "preexisting_inputs": packet.get("preexisting_inputs", "N/D"),
        "seconds_from_assignment": elapsed, "target": target_status(elapsed, uncertainty) if first else "inconclusa",
        "objective_360_seconds": target_status(elapsed, uncertainty, threshold=OBJECTIVE) if first else "inconclusa",
        "clock_comparison": clocks or "N/D", "threshold_uncertainty_ns": uncertainty,
        "dispatch_events": sequence, "attempts": attempts,
    }
