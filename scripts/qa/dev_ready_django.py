"""Observe the isolated Django application through its in-process client."""

import json
import os
import sys
from pathlib import Path


def main():
    os.environ["DJANGO_SETTINGS_MODULE"] = "projectapp.settings_fake_data"
    sys.path.insert(0, os.getcwd())
    import django

    django.setup()

    from django.test import Client
    from content.fake_qa_login import _actor, _permissions, _scope, prepared_context

    config_path, context_id = sys.argv[1:]
    config = json.loads(Path(config_path).read_text(encoding="utf-8"))
    root, manifest, copy = prepared_context(config["sha"])
    if str(root) != config["data_root"] or manifest["recipe"]["profile"] != config["profile"]:
        raise RuntimeError("El cliente Django no tiene el corpus del reparto.")
    if context_id == ":identity":
        print(json.dumps(copy))
        return

    context = next(item for item in config["contexts"] if item["id"] == context_id)
    route = context["route"]
    client = Client()
    permissions = {"panel_login": False, "company_accounting": False, "evaluate_requests": False}
    actor_key = context["actor"]
    if context["mode"] == "prepare":
        actor = _actor(manifest, actor_key, "prepare", "panel" if context["permissions"].get("panel_login") else "platform")
        project_id = manifest["baseline"]["project"]["id"] if "evaluate_requests" in context["permissions"] else None
        permissions.update(_permissions(actor, _scope(manifest, actor, None, project_id, None)))
        client.force_login(actor)
    if any(permissions[key] != value for key, value in context["permissions"].items()):
        raise RuntimeError("El cliente Django recibió permisos distintos del reparto.")
    response = client.get(route)
    request_actor = response.wsgi_request.user
    observed = request_actor.username if request_actor.is_authenticated else "anonymous"
    identity = client.get("/api/qa-role-context/")
    if (response.status_code != context.get("expected_status", 200) or observed != actor_key
            or identity.status_code != 200 or identity.json() != copy):
        raise RuntimeError("La carga del cliente Django no acredita ruta, actor y copia.")
    print(json.dumps({
        "context": context_id, "actor": observed, "status": response.status_code, "path": route,
        "copy": copy, "permissions": {key: permissions[key] for key in context["permissions"]},
    }))
    if client.cookies:
        client.logout()


if __name__ == "__main__":
    main()
