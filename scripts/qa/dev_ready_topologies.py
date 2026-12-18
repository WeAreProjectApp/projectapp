"""Admission probes for Django and the isolated one-listener Hosting topology."""

import http.client
import json
import secrets
import stat
import ssl
import time
from pathlib import Path
from urllib.parse import urlsplit

from dev_ready_environment import (
    boot_id, command, digest_file, digest_json, launch_services, minimal_env, owned_listener,
    owned_process, remaining, runtime_env, spawn, verify_runtime,
)
from dev_ready_records import QaError, private_json, utc_text, write_json

SCRIPTS = Path(__file__).resolve().parent


def backend_probe(attempt, runtime, context, deadline):
    env = runtime_env(attempt / "data")
    return json.loads(command([
        Path(runtime["version"]) / "python/bin/python", SCRIPTS / "dev_ready_django.py",
        attempt / "configuration.json", context,
    ], cwd=attempt / "source/backend", env=env, deadline=deadline, label="el cliente local de Django"))


def backend_files(attempt):
    data = attempt / "data"
    database = data / "db.sqlite3"
    try:
        info = database.lstat()
        manifest = digest_file(data / "qa-manifest.json")
    except OSError as error:
        raise QaError("La copia Django perdió su archivo o el manifiesto acreditado.") from error
    if not stat.S_ISREG(info.st_mode) or stat.S_IMODE(info.st_mode) != 0o600:
        raise QaError("La copia Django perdió el archivo privado del intento.")
    return {"device": info.st_dev, "inode": info.st_ino, "manifest_sha256": manifest}


def https_observed(runtime, route, deadline):
    origin = urlsplit(runtime["origin"])
    if origin.scheme != "https" or origin.hostname != "127.0.0.1" or origin.port != runtime["port"]:
        raise QaError("La sonda HTTPS difiere del puerto reservado.")
    ssl_context = ssl.create_default_context(cafile=runtime.get("ca_certificate", runtime["certificate"]))
    conn = http.client.HTTPSConnection(origin.hostname, origin.port, timeout=min(4, remaining(deadline)),
                                       context=ssl_context)
    try:
        conn.request("GET", route, headers={"Accept": "application/json", "Cache-Control": "no-cache"})
        resp = conn.getresponse()
        return json.loads(resp.read(65537)) if resp.status == 200 else None
    except (OSError, ValueError, http.client.HTTPException):
        return None
    finally:
        conn.close()


def hosting_certificates(attempt, env, deadline):
    ca, ca_key = attempt / "hosting-ca.pem", attempt / "hosting-ca-key.pem"
    certificate, key = attempt / "hosting-certificate.pem", attempt / "hosting-key.pem"
    csr, extensions = attempt / "hosting.csr", attempt / "hosting-extensions.cnf"
    extensions.write_text(
        "basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature,keyEncipherment\n"
        "extendedKeyUsage=serverAuth\nsubjectAltName=IP:127.0.0.1\n", encoding="ascii",
    )
    commands = (
        ["openssl", "req", "-x509", "-nodes", "-newkey", "rsa:2048", "-days", "1",
         "-subj", "/CN=ProjectApp QA Hosting CA", "-addext", "basicConstraints=critical,CA:TRUE,pathlen:0",
         "-addext", "keyUsage=critical,keyCertSign,cRLSign", "-keyout", ca_key, "-out", ca],
        ["openssl", "req", "-new", "-nodes", "-newkey", "rsa:2048",
         "-subj", "/CN=127.0.0.1", "-keyout", key, "-out", csr],
        ["openssl", "x509", "-req", "-in", csr, "-days", "1", "-CA", ca, "-CAkey", ca_key,
         "-CAcreateserial", "-extfile", extensions, "-out", certificate],
    )
    for invocation in commands:
        command(invocation, cwd=attempt, env=env, deadline=deadline, label="el certificado local del adaptador")
    return ca, certificate, key


def _hosting_runtime(attempt, runtime, config, deadline):
    env = runtime_env(attempt / "data", config["origin"])
    identity = backend_probe(attempt, runtime, ":identity", deadline)
    marker = {
        "copy_id": identity["id"], "sha": identity["sha"], "attempt_id": config["attempt_id"],
        "origin": config["origin"], "configuration_sha256": config["sha256"],
        "topology": config["topology"], "boot_id": boot_id(), "launch_id": secrets.token_hex(16),
    }
    marker_path = attempt / "hosting-identity.json"
    write_json(marker_path, marker)
    ca, certificate, key = hosting_certificates(attempt, env, deadline)
    state = {
        "schema": 1, "environment": "production", "target_key": config["case_id"],
        "origins": [config["origin"]], "version": 1, "mode": "normal",
        "message": {"title": "", "text": ""},
    }
    state["digest"] = digest_json(state)
    state_path = attempt / "hosting-state.json"
    write_json(state_path, state)
    runtime.update(certificate=str(certificate), certificate_sha256=digest_file(certificate),
                   ca_certificate=str(ca), ca_sha256=digest_file(ca),
                   port=config["ports"]["https"], marker=str(marker_path), state_path=str(state_path))
    write_json(attempt / "runtime.json", runtime)
    spawn(attempt, "hosting", [
        Path(runtime["version"]) / "python/bin/python", SCRIPTS / "dev_ready_hosting.py",
        attempt / "configuration.json", marker_path, certificate, key, state_path,
    ], attempt / "source/backend", env, deadline)


def start_services(attempt, packet, version, node, deadline, config):
    if config["topology"] == "nuxt_django":
        return launch_services(attempt, packet, version, node, deadline,
                               config["ports"]["frontend"], config["ports"]["api"])
    runtime = {
        "version": str(version), "topology": config["topology"],
        "origin": config["origin"], "api_origin": config["api_origin"],
    }
    if config["topology"] == "hosting_https":
        _hosting_runtime(attempt, runtime, config, deadline)
    else:
        identity = backend_probe(attempt, runtime, ":identity", deadline)
        runtime["identity"] = identity
        runtime["files"] = backend_files(attempt)
        write_json(attempt / "runtime.json", runtime)
    return runtime


def observe_services(attempt, runtime, deadline, *, wait=False):
    topology = runtime.get("topology", "nuxt_django")
    if topology == "nuxt_django":
        return verify_runtime(attempt, runtime, deadline, wait=wait)
    if topology == "django":
        identity = runtime["identity"]
        if "files" in runtime:
            matches = backend_files(attempt) == runtime["files"]
        else:
            matches = backend_probe(attempt, runtime, ":identity", deadline) == identity
        if not matches:
            raise QaError("El cliente Django abrió otra copia.")
        return {"django": {"copy_id": identity["id"], "sha": identity["sha"]}}
    marker = private_json(Path(runtime["marker"]))
    if (marker["boot_id"] != boot_id() or digest_file(Path(runtime["certificate"])) != runtime["certificate_sha256"]
            or ("ca_certificate" in runtime and digest_file(Path(runtime["ca_certificate"])) != runtime["ca_sha256"])):
        raise QaError("El arranque o el certificado no corresponde al adaptador del intento.")
    while True:
        if owned_listener(attempt, "hosting", runtime["port"], deadline):
            observed = https_observed(runtime, "/api/qa-runtime/hosting-presentation", deadline)
            if observed is not None and observed != marker:
                raise QaError("El origen HTTPS sirve otro intento.")
            state = https_observed(runtime, "/__hosting/state", deadline)
            if observed == marker and state and state.get("ready") and state.get("adapter_version") == 1:
                if (state["target_key"] != private_json(attempt / "configuration.json")["case_id"]
                        or state["origins"] != [runtime["origin"]]):
                    raise QaError("El destino del adaptador no corresponde al reparto.")
                return {"hosting": marker, "state": state}
        if not wait or not owned_process(private_json(attempt / "hosting.process.json")):
            raise QaError("El adaptador HTTPS del intento no está disponible.")
        time.sleep(min(0.1, remaining(deadline)))


def windows_listener_inventory(ports, directory):
    """Independently observe Windows listeners for the ports reserved in WSL."""
    is_wsl = "microsoft" in Path("/proc/sys/kernel/osrelease").read_text().casefold()
    if not is_wsl:
        return {"applicable": False, "listeners": []}
    if not ports:
        return {"applicable": True, "listeners": []}
    executable = Path("/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe")
    if not executable.is_file():
        raise QaError("No hay una consulta de listeners de Windows para este host WSL.")
    reserved = ",".join(str(int(port)) for port in ports)
    query = (
        "$ErrorActionPreference='Stop'; "
        "$links=@(Get-NetTCPConnection -State Listen | "
        f"Where-Object {{ $_.LocalPort -in @({reserved}) }} | "
        "Select-Object -Property LocalAddress,LocalPort,OwningProcess); "
        "ConvertTo-Json -Compress -InputObject $links"
    )
    raw = command([executable, "-NoProfile", "-NonInteractive", "-Command", query], cwd=directory,
                  env=minimal_env(), deadline=time.monotonic() + 12, label="el saldo de listeners en Windows")
    return {"applicable": True, "listeners": json.loads(raw)}
