"""Version preparation and owned processes for ProjectApp's isolated QA launcher."""

import base64
import hashlib
import http.client
import json
import os
import re
import secrets
import shutil
import signal
import socket
import sqlite3
import subprocess
import sys
import time
from collections import namedtuple
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from pathlib import Path
from urllib.parse import urlencode, urlsplit

from dev_ready_records import (
    QaError, SHA, event, locked, private_directory, private_json, utc_text, write_json,
)

SETTINGS = "projectapp.settings_fake_data"
BOOT_PATH = Path("/proc/sys/kernel/random/boot_id")
RUNTIME_FIELDS = ("origin", "api_origin", "copy_id", "sha", "boot_id", "runtime", "launch_id")
DEV_TOOLS = ("git", "ss", "tar")
ProcessIdentity = namedtuple("ProcessIdentity", "group session started")
PYTHON_PACKAGES = """
import importlib.metadata as m, json, sqlite3, sys
packages = sorted((d.metadata['Name'].lower(), d.version) for d in m.distributions())
print(json.dumps([sys.implementation.cache_tag, sqlite3.sqlite_version, packages]))
"""


class BudgetExceeded(QaError):
    """A check ran out of time before it could decide compatibility."""


class PreparationProcessesPending(QaError):
    """Own preparation processes still need a verified return."""

    def __init__(self, message, groups):
        super().__init__(message)
        self.groups = groups


def digest_file(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def digest_json(value):
    return hashlib.sha256(json.dumps(value, separators=(",", ":"), sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def boot_id():
    return BOOT_PATH.read_text().strip()


def remaining(deadline):
    seconds = deadline - time.monotonic()
    if seconds <= 0:
        raise BudgetExceeded("Se agotó el presupuesto operativo del intento.")
    return seconds


def minimal_env(node=None):
    env = {
        "PATH": os.defpath, "HOME": str(Path.home()), "LANG": "C.UTF-8",
        "DJANGO_ENV": "development", "PYTHONDONTWRITEBYTECODE": "1",
        "PIP_CONFIG_FILE": os.devnull, "PIP_DISABLE_PIP_VERSION_CHECK": "1", "PIP_NO_INPUT": "1",
        # npm rejects loading the same path for both sources.
        "NPM_CONFIG_USERCONFIG": os.devnull, "NPM_CONFIG_GLOBALCONFIG": "/dev/projectapp-qa-npmrc-unused",
        "NPM_CONFIG_UPDATE_NOTIFIER": "false", "NPM_CONFIG_FUND": "false",
    }
    distro = os.environ.get("WSL_DISTRO_NAME")
    if distro and re.fullmatch(r"[a-zA-Z0-9_.-]{1,64}", distro):
        env["WSL_DISTRO_NAME"] = distro
    if node:
        env["PATH"] = str(node.parent) + os.pathsep + env["PATH"]
    return env


def runtime_env(data, origin="", api="", marker="", node=None):
    env = minimal_env(node)
    env.update(FAKE_DATA_ROOT=str(data), RECAPTCHA_ENABLED="false")
    if origin:
        env["DJANGO_CSRF_TRUSTED_ORIGINS"] = origin
    if api:
        env.update(DJANGO_DEV_TARGET=api, NUXT_PUBLIC_RECAPTCHA_ENABLED="false", NUXT_DEVTOOLS_ENABLED="false")
    if marker:
        env["QA_ADMISSION_RUNTIME_FILE"] = str(marker)
    return env


def command(args, *, cwd, env, deadline, label, log=None, payload=None):
    remaining(deadline)
    kwargs = {"stderr": subprocess.PIPE, "stdout": subprocess.PIPE, "text": True, "start_new_session": True,
              "stdin": subprocess.PIPE if payload is not None else subprocess.DEVNULL}
    stream = None
    try:
        if log is not None:
            fd = os.open(log, os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW, 0o600)
            stream = os.fdopen(fd, "a", encoding="utf-8")
            kwargs.update(stdout=stream, stderr=subprocess.STDOUT)
        earliest_start = int(time.clock_gettime(time.CLOCK_BOOTTIME) * os.sysconf("SC_CLK_TCK"))
        process = subprocess.Popen(args, cwd=cwd, env=env, **kwargs)
    except OSError:
        if stream:
            stream.close()
        raise QaError(f"Falló el inicio de {label}. Consulta la evidencia privada de la etapa.") from None

    identity = proc_stat(process.pid)
    record = {
        "pid": process.pid, "group": process.pid, "cwd": str(cwd), "boot_id": boot_id(),
        "start_time": identity.started if identity else earliest_start,
    }
    try:
        stdout, _ = process.communicate(input=payload, timeout=remaining(deadline))
        if process.returncode != 0:
            raise QaError(f"Falló {label}. Consulta la evidencia privada de la etapa.")
        if log is not None and launch_group(record):
            raise QaError(f"{label} terminó con procesos de preparación aún activos.")
    except (subprocess.TimeoutExpired, QaError, OSError, KeyboardInterrupt) as error:
        try:
            drain_group(record, time.monotonic() + 5)
        except (QaError, OSError):
            raise PreparationProcessesPending(f"{label} conserva procesos pendientes de cierre.", [record]) from None
        if isinstance(error, subprocess.TimeoutExpired):
            raise BudgetExceeded(f"Se agotó el presupuesto durante {label}.") from None
        raise
    finally:
        process.poll()
        for pipe in (process.stdin, process.stdout, process.stderr):
            if pipe is not None:
                pipe.close()
        if stream:
            stream.close()
    return stdout.strip() if log is None else None


def git(repo, deadline, *args):
    return command(["git", *args], cwd=repo, env=minimal_env(), deadline=deadline, label="la lectura de Git")


def git_checkout(repo, destination, sha, deadline):
    git(repo, deadline, "clone", "--quiet", "--shared", "--no-checkout", "--", str(repo), str(destination))
    git(destination, deadline, "checkout", "--quiet", "--detach", sha)
    if git(destination, deadline, "rev-parse", "HEAD") != sha:
        raise QaError("El checkout nuevo difiere del SHA del reparto.")
    refuse_env_files(destination)


def refuse_env_files(source):
    for marker in ("backend/.env", "frontend/.env", "frontend/.env.local"):
        if os.path.lexists(source / marker):
            raise QaError("El runtime QA necesita una copia sin archivos .env operativos.")


def toolchain(node_arg, repo, deadline, *, frontend=True):
    if sys.version_info[:2] != (3, 12):
        raise QaError("Usa Python 3.12, como en el CI de ProjectApp.")
    if any(shutil.which(tool, path=os.defpath) is None for tool in DEV_TOOLS):
        raise QaError("Faltan herramientas locales de Git, tar o sockets en WSL.")
    python = {
        "python": sys.version.split()[0], "python_binary": str(Path(sys.executable).resolve()),
        "architecture": os.uname().machine, "system": sys.platform, "sqlite": sqlite3.sqlite_version,
    }
    if not frontend:
        return None, python
    selected = node_arg or shutil.which("node")
    if not selected:
        raise QaError("Indica el binario Node 22 con --node.")
    node = Path(selected).resolve(strict=True)
    npm = node.parent / "npm"
    env = minimal_env(node)
    node_version = command([node, "--version"], cwd=repo, env=env, deadline=deadline, label="la versión de Node")
    if not node_version.startswith("v22."):
        raise QaError("El ensayo usa Node 22, como el CI de ProjectApp.")
    npm_version = command([npm, "--version"], cwd=repo, env=env, deadline=deadline, label="la versión de npm")
    return node, {
        **python, "node": node_version, "npm": npm_version, "node_binary": str(node),
    }


def version_inputs(repo, sha, tools, deadline):
    if not SHA.fullmatch(sha) or git(repo, deadline, "rev-parse", sha + "^{commit}") != sha:
        raise QaError("La revisión debe ser un commit disponible y exacto.")
    files = [
        "backend/requirements.txt", "frontend/package-lock.json", "contracts/platform-features.json",
        "backend/projectapp/settings_fake_data.py", "backend/content/management/commands/prepare_fake_qa.py",
        "backend/content/fake_qa_profiles.py",
    ]
    objects = {name: git(repo, deadline, "rev-parse", f"{sha}:{name}") for name in files}
    migrations = git(repo, deadline, "ls-tree", "-r", sha, "backend")
    paths = [line for line in migrations.splitlines() if "/migrations/" in line]
    if not paths:
        raise QaError("No se pudo acreditar el grafo de migraciones.")
    return {"sha": sha, "objects": objects, "migrations": digest_json(paths), "toolchain": tools,
            "settings": SETTINGS, "excluded_python_packages": ["mysqlclient"], "schema_version": 3}


def new_data_root(data):
    private_directory(data, create=True)
    private = private_directory(data / "private", create=True)
    for name, contents in (
        ("django-key", secrets.token_urlsafe(64).encode()),
        ("access-key", base64.urlsafe_b64encode(secrets.token_bytes(32))),
    ):
        fd = os.open(private / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "wb") as stream:
            stream.write(contents)


def manage(python, source, args, env, deadline, *, log=None, timing=None):
    invocation = [python, "manage.py", *args, "--settings=" + SETTINGS]
    timer = shutil.which("time", path=os.defpath) if timing else None
    if timer:
        invocation = [timer, "-o", timing, "-f", "%e %U %S %F %I %O", *invocation]
    return command(
        invocation,
        cwd=source / "backend", env=env, deadline=deadline, label=f"Django {args[0]}", log=log,
    )


def inspect_sqlite(path, *, clean=False):
    if not path.is_file() or path.is_symlink() or any(os.path.lexists(str(path) + suffix) for suffix in ("-wal", "-shm", "-journal")):
        raise QaError("La plantilla SQLite necesita un archivo íntegro, sin escrituras pendientes.")
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)) as database:
        if database.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise QaError("La comprobación de integridad de SQLite falló.")
        if clean and any(database.execute(f"SELECT 1 FROM {table} LIMIT 1").fetchone() for table in ("auth_user", "django_session")):
            raise QaError("La plantilla SQLite contiene actores o sesiones.")
        migrations = database.execute("SELECT app, name FROM django_migrations ORDER BY app, name").fetchall()
        objects = database.execute("SELECT type, name, sql FROM sqlite_schema ORDER BY type, name").fetchall()
    if not migrations:
        raise QaError("La plantilla SQLite no tiene migraciones acreditadas.")
    return digest_json({"migrations": migrations, "objects": objects})


def restore_sqlite(template, destination):
    fd = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    os.close(fd)
    with closing(sqlite3.connect(template.as_uri() + "?mode=ro&immutable=1", uri=True)) as original:
        with closing(sqlite3.connect(destination)) as copy:
            original.backup(copy)
    current, saved = destination.stat(), template.stat()
    if (current.st_dev, current.st_ino) == (saved.st_dev, saved.st_ino):
        raise QaError("La base del intento comparte el inodo de la plantilla.")
    return inspect_sqlite(destination, clean=True)


def python_inventory(python, path, deadline):
    result = command(
        [python, "-c", PYTHON_PACKAGES], cwd=path, env=minimal_env(), deadline=deadline, label="el inventario Python",
    )
    return digest_json(json.loads(result))


def check_version(path, inputs, deadline):
    manifest = private_json(path / "manifest.json")
    template, packages, python = path / "schema.sqlite3", path / "node-modules.tar", path / "python/bin/python"
    if manifest["inputs"] != inputs or digest_file(template) != manifest["sqlite_sha256"]:
        raise QaError("La versión preparada cambió de contrato o huella SQLite.")
    node_sha = digest_file(packages) if inputs["toolchain"].get("node") else None
    if node_sha != manifest["node_modules_sha256"] or python_inventory(python, path, deadline) != manifest["python_inventory"]:
        raise QaError("La versión preparada cambió de dependencias.")
    if inspect_sqlite(template, clean=True) != manifest["schema"]:
        raise QaError("La versión preparada cambió de esquema.")
    remaining(deadline)
    return manifest


@contextmanager
def timed_phase(directory, stage, evidence=None):
    start = time.clock_gettime_ns(time.CLOCK_BOOTTIME)
    event(directory, "phase_start", "launcher", stage=stage, evidence=evidence)
    status = "incomplete"
    try:
        yield
        status = "complete"
    finally:
        event(directory, "phase_end", "launcher", stage=stage, status=status, evidence=evidence,
              elapsed_ns=time.clock_gettime_ns(time.CLOCK_BOOTTIME) - start)


def install_frontend(path, checkout, node, deadline, *, archive):
    frontend = checkout / "frontend"
    packages = path / "node-modules.tar"
    node_env = minimal_env(node)
    log = path / "frontend-prepare.log"
    with timed_phase(path, "node_dependencies", log.name):
        command([node.parent / "npm", "ci", "--ignore-scripts", "--prefer-offline"], cwd=frontend, env=node_env,
                deadline=deadline, label="las dependencias Node", log=log)
    installed_lock = digest_file(frontend / "node_modules/.package-lock.json")
    archive_digest = None
    if archive:
        with timed_phase(path, "node_archive", packages.name):
            command(["tar", "-cf", packages, "node_modules"], cwd=frontend, env=node_env,
                    deadline=deadline, label="el empaquetado de dependencias", log=log)
            packages.chmod(0o400)
            archive_digest = digest_file(packages)
    return {"node_modules_sha256": archive_digest, "installed_node_lock_sha256": installed_lock}


def schema_timing(path):
    if not path.exists():
        return "N/D"
    fields = ("elapsed_s", "user_cpu_s", "system_cpu_s", "major_faults", "file_inputs", "file_outputs")
    return dict(zip(fields, path.read_text().split(), strict=True))


def prepare_backend(path, checkout, data, deadline, schema_source=None):
    python = path / "python/bin/python"
    log = path / "prepare.log"
    env = minimal_env()
    with timed_phase(path, "python_dependencies", log.name):
        command([sys.executable, "-m", "venv", path / "python"], cwd=path, env=env, deadline=deadline,
                label="el venv", log=log)
        locked_requirements = (checkout / "backend/requirements.txt").read_text().splitlines(keepends=True)
        requirements = path / "requirements-sqlite.txt"
        # QA DEV uses SQLite exclusively. It does not need the native MySQL client.
        requirements.write_text("".join(line for line in locked_requirements if not line.startswith("mysqlclient==")))
        command([python, "-m", "pip", "install", "--require-hashes", "-r", requirements], cwd=path, env=env,
                deadline=deadline, label="las dependencias Python", log=log)
        command([python, "-m", "pip", "check"], cwd=path, env=env, deadline=deadline,
                label="la compatibilidad Python", log=log)
    timing = path / "sqlite-migrate.time"
    if schema_source is None:
        schema_log = path / "sqlite-migrate.log"
        with timed_phase(path, "sqlite_migrations", schema_log.name):
            manage(python, checkout, ["migrate", "--noinput", "--verbosity", "0"], runtime_env(data),
                   deadline, log=schema_log, timing=timing)
    else:
        with timed_phase(path, "sqlite_schema_reuse", schema_source["artifact"] + "/manifest.json"):
            if restore_sqlite(schema_source["path"], data / "db.sqlite3") != schema_source["schema"]:
                raise QaError("El esquema recuperado cambió durante la cualificación.")
    return {"sqlite_migration_usage": schema_timing(timing), "python_inventory": python_inventory(python, path, deadline)}


def qualify_dependencies(path, checkout, data, node, deadline, *, archive, schema_source=None):
    if node is None:
        return {
            **prepare_backend(path, checkout, data, deadline, schema_source),
            "node_modules_sha256": None, "installed_node_lock_sha256": None,
        }
    # SQLite migrations require the Python environment. Node installation and
    # any warm-cache archive use independent files in the same isolated checkout.
    with ThreadPoolExecutor(max_workers=2) as workers:
        backend = workers.submit(prepare_backend, path, checkout, data, deadline, schema_source)
        frontend = workers.submit(install_frontend, path, checkout, node, deadline, archive=archive)
        results, failures = {}, []
        for phase in (backend, frontend):
            try:
                results.update(phase.result())
            except Exception as error:
                failures.append(error)
    pending = [group for error in failures if isinstance(error, PreparationProcessesPending) for group in error.groups]
    if pending:
        raise PreparationProcessesPending("La versión conserva procesos de preparación pendientes.", pending)
    if failures:
        raise failures[0]
    return results


def build_version(path, repo, inputs, node, deadline, *, cold_checkout=None, schema_source=None):
    start = utc_text()
    event(path, "prepare_start", "launcher")
    checkout = cold_checkout if cold_checkout is not None else path / "source"
    data = path / "schema-data"
    with timed_phase(path, "code_checkout"):
        git_checkout(repo, checkout, inputs["sha"], deadline)
    new_data_root(data)
    dependencies = qualify_dependencies(path, checkout, data, node, deadline,
                                        archive=cold_checkout is None, schema_source=schema_source)
    template = path / "schema.sqlite3"
    (data / "db.sqlite3").replace(template)
    template.chmod(0o400)
    schema = inspect_sqlite(template, clean=True)
    sqlite_sha = digest_file(template)
    # A cold checkout already belongs to its attempt and has its own modules.
    # Only the reusable version needs a package archive for future attempts.
    if cold_checkout is None:
        shutil.rmtree(checkout)
    shutil.rmtree(data)
    manifest = {
        "inputs": inputs, "schema": schema, "sqlite_sha256": sqlite_sha,
        **dependencies, "cold_checkout": str(cold_checkout) if cold_checkout is not None else None,
        "sqlite_schema_source": {key: value for key, value in schema_source.items() if key != "path"}
        if schema_source else None,
        "started_at_utc": start, "complete_at_utc": utc_text(),
    }
    write_json(path / "manifest.json", manifest)
    event(path, "prepare_complete", "launcher", evidence="manifest.json")
    return manifest


def reusable_generation(versions, key, current, inputs, deadline):
    generation = None
    try:
        pointer = private_json(current)
        if pointer.get("state") == "invalidated":
            return None
        if pointer.get("state") != "qualified":
            raise QaError("La selección de versión no tiene un estado cualificado.")
        generation = pointer["artifact"]
        if not isinstance(generation, str) or not re.fullmatch(re.escape(key) + r"-gen-[0-9a-f]{12}", generation):
            raise QaError("La referencia preparada no pertenece a esta versión.")
        path = private_directory(versions / generation)
        return path, check_version(path, inputs, deadline)
    except BudgetExceeded:
        raise
    except (QaError, OSError, ValueError, KeyError, sqlite3.Error) as error:
        # Existing attempts keep using the absolute path of their generation.
        # Invalidation affects only future lookups through the selection file.
        event(versions, "version_invalidated", "launcher", version=key, reason=type(error).__name__)
        write_json(current, {"state": "invalidated"})


def qualified_cold_schema(versions, key, artifact, inputs, deadline):
    if not re.fullmatch(re.escape(key) + r"-cold-[0-9a-f]{12}", artifact):
        raise QaError("La plantilla fría indicada pertenece a otra revisión o contrato.")
    path = private_directory(versions / artifact)
    manifest = private_json(path / "manifest.json")
    evidence = path / "schema.sqlite3"
    if (not manifest.get("cold_checkout") or manifest["inputs"] != inputs
            or digest_file(evidence) != manifest["sqlite_sha256"]
            or inspect_sqlite(evidence, clean=True) != manifest["schema"]):
        raise QaError("La plantilla fría no conserva su huella o esquema limpio.")
    remaining(deadline)
    return {
        "artifact": artifact, "path": evidence, "schema": manifest["schema"],
        "sha256": manifest["sqlite_sha256"], "prepared_from_utc": manifest["started_at_utc"],
        "prepared_to_utc": manifest["complete_at_utc"],
    }


def prepare_version(root, repo, sha, node_arg, deadline, *, reuse, cold_checkout=None,
                    from_cold_artifact=None, frontend=True):
    node, tools = toolchain(node_arg, repo, deadline, frontend=frontend)
    inputs = version_inputs(repo, sha, tools, deadline)
    key = digest_json(inputs)
    versions = root / "versions"
    generation = key + ("-gen-" if reuse else "-cold-") + secrets.token_hex(6)
    lock = versions / ((key if reuse else generation) + ".lock")
    with locked(lock, wait=False):
        if from_cold_artifact is not None and not reuse:
            raise QaError("La ruta fría necesita construir su propio esquema.")
        schema_source = qualified_cold_schema(versions, key, from_cold_artifact, inputs, deadline) if from_cold_artifact else None
        for pending_file in versions.glob(key + "-*/preparation-processes.json"):
            clear_pending_preparation(pending_file.parent)
        current = versions / (key + ".current.json")
        if reuse and current.exists():
            reusable = reusable_generation(versions, key, current, inputs, deadline)
            if reusable:
                return (*reusable, node, "reused")
        path = private_directory(versions / generation, create=True)
        try:
            manifest = build_version(path, repo, inputs, node, deadline, cold_checkout=cold_checkout,
                                     schema_source=schema_source)
        except (QaError, OSError, ValueError, sqlite3.Error) as error:
            message = str(error) if isinstance(error, QaError) else type(error).__name__
            if isinstance(error, PreparationProcessesPending):
                write_json(path / "preparation-processes.json", {"groups": error.groups})
            event(path, "prepare_failed", "launcher", reason=message)
            raise
        if reuse:
            write_json(current, {"state": "qualified", "artifact": generation})
        return path, manifest, node, "built"


def prepare_copy(repo, attempt, packet, version, manifest, deadline):
    source, data = attempt / "source", attempt / "data"
    python = version / "python/bin/python"
    log = attempt / "prepare.log"
    if manifest.get("cold_checkout") is not None:
        if (Path(manifest["cold_checkout"]) != source or git(source, deadline, "rev-parse", "HEAD") != packet["sha"]
                or (manifest["installed_node_lock_sha256"] is not None and
                    digest_file(source / "frontend/node_modules/.package-lock.json") != manifest["installed_node_lock_sha256"])):
            raise QaError("El checkout frío o sus dependencias difieren de la copia del intento.")
        refuse_env_files(source)
    else:
        with timed_phase(attempt, "code_checkout"):
            git_checkout(repo, source, packet["sha"], deadline)
        if manifest["node_modules_sha256"] is not None:
            with timed_phase(attempt, "frontend_restore"):
                command(["tar", "-xf", version / "node-modules.tar"], cwd=source / "frontend", env=minimal_env(),
                        deadline=deadline, label="la restauración de dependencias Node", log=log)
    with timed_phase(attempt, "sqlite_restore"):
        new_data_root(data)
        database = data / "db.sqlite3"
        template = version / "schema.sqlite3"
        if digest_file(template) != manifest["sqlite_sha256"]:
            raise QaError("La plantilla SQLite perdió la huella de la versión.")
        if restore_sqlite(template, database) != manifest["schema"] or digest_file(template) != manifest["sqlite_sha256"]:
            raise QaError("El esquema restaurado no coincide con la versión.")
    recipe = packet["recipe"]
    with timed_phase(attempt, "fixture_generation", log.name):
        manage(python, source, [
            "prepare_fake_qa", "--profile", packet["profile"], "--expected-sha", packet["sha"],
            "--count", str(recipe["count"]), "--seed", str(recipe["seed"]), "--anchor-date", recipe["anchor_date"],
        ], runtime_env(data), deadline, log=log)
    corpus = private_json(data / "qa-manifest.json")
    actual = database.stat()
    if (corpus["copy"]["database_inode"] != actual.st_ino or corpus["copy"]["database_device"] != actual.st_dev
            or corpus["recipe"]["sha"] != packet["sha"] or database.resolve() != database):
        raise QaError("El corpus no pertenece al archivo SQLite del intento.")
    return corpus


def ports_for_launch(frontend=None, backend=None):
    with socket.socket() as frontend_socket, socket.socket() as backend_socket:
        try:
            frontend_socket.bind(("127.0.0.1", frontend or 0))
            backend_socket.bind(("127.0.0.1", backend or 0))
        except (OSError, OverflowError):
            raise QaError("Un puerto reservado de la copia está ocupado o no es válido.") from None
        return frontend_socket.getsockname()[1], backend_socket.getsockname()[1]


def proc_stat(pid):
    try:
        fields = Path(f"/proc/{pid}/stat").read_text().rsplit(")", maxsplit=1)[1].split()
        if fields[0] == "Z":
            return None
        return ProcessIdentity(int(fields[2]), int(fields[3]), int(fields[19]))
    except (FileNotFoundError, ProcessLookupError):
        return None


def launch_child(args):
    # Record ownership in the same PID that will exec the server.
    record_file, working_directory, *command_args = args
    current = os.getpid()
    identity = proc_stat(current)
    os.chdir(working_directory)
    write_json(Path(record_file), {
        "pid": current, "group": identity.group, "start_time": identity.started, "cwd": working_directory,
        "boot_id": boot_id(), "started_at_utc": utc_text(),
    })
    os.execve(command_args[0], command_args, os.environ)


def spawn(attempt, component, args, cwd, env, deadline):
    path = attempt / (component + ".process.json")
    if os.path.lexists(path):
        raise QaError("El intento ya tiene un proceso registrado para este servicio.")
    log = attempt / (component + ".log")
    fd = os.open(log, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "a", encoding="utf-8") as stream:
        process = subprocess.Popen(
            [sys.executable, Path(__file__).resolve(), "_child", path, cwd, *args],
            cwd=cwd, env=env, stdout=stream, stderr=subprocess.STDOUT, start_new_session=True,
        )
    try:
        while not path.exists():
            if process.poll() is not None:
                raise QaError(f"Falló el arranque de {component}.")
            time.sleep(min(0.05, remaining(deadline)))
    except BaseException:
        # This Popen child is ours even if it exited before writing its marker.
        if process.poll() is None:
            process.terminate()
        raise
    record = private_json(path)
    event(attempt, "service_start", "wsl", component=component, observed_at=record["started_at_utc"],
          process={key: record[key] for key in ("pid", "group", "start_time", "cwd", "boot_id")})


def owned_process(record):
    return (
        record["group"] == record["pid"] and record["boot_id"] == boot_id()
        and proc_stat(record["pid"]) == ProcessIdentity(record["group"], record["group"], int(record["start_time"]))
    )


def listener_rows(attempt, port, deadline):
    rows = command(
        ["ss", "-H", "-ltnp", f"sport = :{port}"], cwd=attempt, env=minimal_env(),
        deadline=deadline, label="el puerto reservado de QA DEV",
    )
    return rows.splitlines()


def owned_listener(attempt, component, port, deadline):
    path = attempt / (component + ".process.json")
    if not path.exists():
        return False
    record = private_json(path)
    if not owned_process(record):
        return False
    rows = listener_rows(attempt, port, deadline)
    if not rows:
        return False
    for row in rows:
        bind = row.split()[3]
        pids = [int(value) for value in re.findall(r"pid=(\d+)", row)]
        if bind != f"127.0.0.1:{port}" or not pids or any(
            (state := proc_stat(pid)) is None or state.group != record["group"] or state.session != record["group"] for pid in pids
        ):
            raise QaError(f"El puerto de {component} no pertenece exclusivamente al intento.")
    return True


class ReleaseBlocked(QaError):
    def __init__(self, message, released):
        super().__init__(message)
        self.released = released


def launch_group(record):
    if record["boot_id"] != boot_id():
        return {}
    group = record["group"]
    members = {}
    for entry in Path("/proc").iterdir():
        if not entry.name.isdecimal():
            continue
        pid = int(entry.name)
        identity = proc_stat(pid)
        if identity is None or identity.group != group:
            continue
        try:
            owner = entry.stat().st_uid
            workdir = Path(os.readlink(entry / "cwd"))
        except (FileNotFoundError, ProcessLookupError):
            continue
        except PermissionError:
            raise QaError("No se pudo verificar un integrante del grupo del servicio.") from None
        if (identity.session != group or identity.started < int(record["start_time"]) or owner != os.getuid()
                or not workdir.is_relative_to(Path(record["cwd"]))):
            raise QaError("El grupo contiene un proceso que no se puede atribuir al intento.")
        members[pid] = identity
    return members


def stop_owned_members(members):
    for pid, identity in members.items():
        try:
            fd = os.pidfd_open(pid)
        except ProcessLookupError:
            continue
        try:
            if proc_stat(pid) == identity:
                signal.pidfd_send_signal(fd, signal.SIGTERM)
        except ProcessLookupError:
            pass
        finally:
            os.close(fd)


def drain_group(record, deadline):
    notified = set()
    while True:
        members = launch_group(record)
        if not members:
            return
        if time.monotonic() >= deadline:
            raise QaError("El grupo sigue activo después del cierre controlado.")
        newly_seen = {pid: identity for pid, identity in members.items() if (pid, identity) not in notified}
        stop_owned_members(newly_seen)
        notified.update(newly_seen.items())
        time.sleep(0.1)


def clear_pending_preparation(directory):
    pending = directory / "preparation-processes.json"
    if not pending.exists():
        return
    groups = private_json(pending)["groups"]
    if groups:
        try:
            for record in groups:
                drain_group(record, time.monotonic() + 5)
        except (QaError, OSError):
            raise PreparationProcessesPending("Aún hay una etapa de preparación activa.", groups) from None
        write_json(pending, {"groups": []})


def release_services(attempt):
    pending = None
    try:
        clear_pending_preparation(attempt)
    except PreparationProcessesPending as error:
        pending = error
    runtime_file = attempt / "runtime.json"
    runtime = private_json(runtime_file) if runtime_file.exists() else {}
    finished, blocked = {}, []
    if runtime.get("topology") == "hosting_https":
        services = (("hosting", "origin"),)
    elif runtime.get("topology") == "django":
        services = ()
    else:
        services = (("nuxt", "origin"), ("django", "api_origin"))
    for component, origin_key in services:
        record_file = attempt / (component + ".process.json")
        record = private_json(record_file) if record_file.exists() else None
        origin = urlsplit(runtime.get(origin_key, ""))
        if not origin.port and not record:
            continue
        try:
            if origin.hostname != "127.0.0.1" or not origin.port:
                raise QaError("No se puede acreditar el puerto reservado en el entorno local.")
            if record:
                drain_group(record, time.monotonic() + 5)
            if listener_rows(attempt, origin.port, time.monotonic() + 2):
                raise QaError("El puerto tiene un listener ajeno o de procedencia pendiente.")
            finished[component] = {"group_empty": True, "port": origin.port, "port_free": True}
        except (QaError, OSError) as error:
            blocked.append(f"{component} · {error if isinstance(error, QaError) else type(error).__name__}")
    if pending:
        blocked.append(str(pending))
    if blocked:
        raise ReleaseBlocked(" / ".join(blocked), finished)
    return finished


def get_json(origin, route, deadline):
    url = urlsplit(origin)
    if url.scheme != "http" or url.hostname != "127.0.0.1" or not url.port:
        raise QaError("Las comprobaciones de runtime requieren un origen loopback propio.")
    connection = http.client.HTTPConnection(url.hostname, url.port, timeout=min(4, remaining(deadline)))
    try:
        connection.request("GET", route, headers={"Cache-Control": "no-cache"})
        response = connection.getresponse()
        if response.status != 200:
            return None
        payload = json.loads(response.read(65537))
        return payload if isinstance(payload, dict) else None
    except (OSError, ValueError, http.client.HTTPException):
        return None
    finally:
        connection.close()


def same_marker(served, marker, component):
    return (
        served is not None and served.get("component") == component and served.get("schema_version") == 1
        and bool(re.fullmatch(r"[0-9a-f]{32}", str(served.get("instance_id", ""))))
        and all(served.get(field) == marker[field] for field in RUNTIME_FIELDS)
    )


def verify_runtime(attempt, runtime, deadline, *, wait=False):
    origin, api_origin = runtime["origin"], runtime["api_origin"]
    marker = private_json(Path(runtime["marker"]))
    available = set()
    while True:
        remaining(deadline)
        if marker["boot_id"] != boot_id():
            raise QaError("Los servicios pertenecen a otro arranque de WSL.")
        django_owned = owned_listener(attempt, "django", urlsplit(api_origin).port, deadline)
        nuxt_owned = owned_listener(attempt, "nuxt", urlsplit(origin).port, deadline)
        direct = get_json(api_origin, "/api/qa-admission-runtime/", deadline) if django_owned else None
        nuxt = get_json(origin, "/__qa/admission/identity", deadline) if nuxt_owned else None
        if direct is not None and not same_marker(direct, marker, "django"):
            raise QaError("El runtime directo de Django difiere de la copia.")
        if nuxt is not None and not same_marker(nuxt, marker, "nuxt"):
            raise QaError("El runtime de Nuxt difiere de la copia.")
        if wait:
            for component, server in (("django", direct), ("nuxt", nuxt)):
                if same_marker(server, marker, component) and component not in available:
                    event(attempt, "service_available", "wsl", component=component, identity=server)
                    available.add(component)
        if same_marker(direct, marker, "django") and same_marker(nuxt, marker, "nuxt"):
            proxied = get_json(origin, "/api/qa-admission-runtime/", deadline)
            version = get_json(origin, "/api/version/", deadline)
            copy = get_json(origin, "/api/qa-role-context/", deadline)
            if proxied is not None and proxied != direct:
                raise QaError("Nuxt apunta a un Django diferente.")
            if version is not None and version != {"schema_version": 1, "project": "projectapp", "commit": marker["sha"]}:
                raise QaError("La versión API disponible difiere del reparto.")
            if copy is not None and copy != {"id": marker["copy_id"], "sha": marker["sha"]}:
                raise QaError("El contexto servido corresponde a otra copia.")
            if proxied == direct and version and copy:
                return {"nuxt": nuxt, "django": direct}
        if not wait:
            raise QaError("Falta disponibilidad comprobable de los servicios del intento.")
        for component in ("django", "nuxt"):
            if not owned_process(private_json(attempt / (component + ".process.json"))):
                raise QaError(f"{component} terminó antes de acreditar disponibilidad.")
        time.sleep(min(0.25, remaining(deadline)))


def launch_services(attempt, packet, version, node, deadline, frontend_port=None, api_port=None):
    source, data = attempt / "source", attempt / "data"
    python = version / "python/bin/python"
    frontend_port, api_port = ports_for_launch(frontend_port, api_port)
    origin, api_origin = f"http://127.0.0.1:{frontend_port}", f"http://127.0.0.1:{api_port}"
    marker = manage(python, source, ["prepare_qa_admission", "--expected-sha", packet["sha"], "--origin", origin,
                                     "--api-origin", api_origin], runtime_env(data, origin), deadline)
    marker_path = Path(marker)
    if marker_path.parent != data / "private":
        raise QaError("El marcador de arranque no quedó en la raíz de este intento.")
    state = {
        "origin": origin, "api_origin": api_origin, "marker": marker,
        "version": str(version), "node": str(node),
    }
    write_json(attempt / "runtime.json", state)
    env = runtime_env(data, origin, api_origin, marker, node)
    spawn(attempt, "django", [python, "manage.py", "runserver", f"127.0.0.1:{api_port}", "--noreload",
                              "--settings=" + SETTINGS], source / "backend", env, deadline)
    spawn(attempt, "nuxt", [node.parent / "npm", "run", "dev", "--", "--host", "127.0.0.1",
                            "--strictPort", "--port", str(frontend_port)], source / "frontend", env, deadline)
    return state


def check_binding(origin, binding, deadline):
    query = urlencode({
        "case": binding["case_id"], "attempt": binding["attempt_id"],
        "browser_instance": binding["browser_instance"], "assignment_sha256": digest_json(binding),
    })
    if get_json(origin, "/api/qa-admission-binding/?" + query, deadline) != {"matched": True}:
        raise QaError("El vínculo de la instancia titular dejó de ser válido.")


if __name__ == "__main__" and sys.argv[1:2] == ["_child"]:
    launch_child(sys.argv[2:])
