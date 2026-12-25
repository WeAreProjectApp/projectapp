"""Serve the real Hosting presentation middleware on one isolated TLS listener."""

import json
import os
import re
import secrets
import ssl
import sys
from pathlib import Path
from urllib.parse import urlsplit
from wsgiref.simple_server import make_server

from dev_ready_records import private_json, utc_text, write_json


def main():
    os.environ["DJANGO_SETTINGS_MODULE"] = "projectapp.settings_fake_data"
    sys.path.insert(0, os.getcwd())
    import django

    django.setup()
    from django.conf import settings
    from django.core.handlers.wsgi import WSGIRequest
    from django.http import HttpResponse, JsonResponse

    from hosting_guard.middleware import HostingControlMiddleware

    config_path, identity_path, certificate, key, state_path = map(Path, sys.argv[1:])
    config = json.loads(config_path.read_text(encoding="utf-8"))
    identity = json.loads(identity_path.read_text(encoding="utf-8"))
    origin = urlsplit(config["origin"])
    if origin.scheme != "https" or origin.hostname != "127.0.0.1" or origin.port != config["ports"]["https"]:
        raise RuntimeError("El adaptador necesita el origen HTTPS reservado del intento.")
    settings.DEBUG = False
    settings.HOSTING_CONTROL_ENABLED = True
    settings.HOSTING_CONTROL_TARGET = config["case_id"]
    settings.HOSTING_CONTROL_STATE_FILE = state_path

    def document(request):
        if request.path == "/api/qa-runtime/hosting-presentation":
            return JsonResponse(identity, headers={"Cache-Control": "no-store"})
        if request.path not in {"/hosting-fixture/deep", "/hosting-fixture/other", "/panel/hosting-fixture"}:
            return HttpResponse(status=404)
        return HttpResponse(
            '<!doctype html><html lang="es"><head><meta charset="utf-8"><title>Hosting QA</title></head>'
            '<body><main id="product">Producto disponible <a href="/hosting-fixture/other">Página interna</a>'
            '</main></body></html>'
        )

    application = HostingControlMiddleware(document)

    def wsgi(environ, start_response):
        request = WSGIRequest(environ)
        response = application(request)
        context_id = request.GET.get("qa_context", "")
        if request.method == "GET" and re.fullmatch(r"[a-z0-9][a-z0-9-]{0,47}", context_id):
            binding_path = config_path.parent / f"binding-{context_id}.json"
            if binding_path.is_file():
                binding = private_json(binding_path)
                if request.path == binding["route"] and request.GET.get("qa_challenge") == binding["challenge"]:
                    state = private_json(state_path)
                    sample = {
                        "token": secrets.token_hex(24), "observed_at_utc": utc_text(),
                        "challenge": binding["challenge"], "identity": identity, "path": request.path,
                        "status": response.status_code, "state_digest": state["digest"],
                    }
                    write_json(config_path.parent / f"hosting-sample-{context_id}.json", sample)
                    response["X-QA-Browser-Receipt"] = sample["token"]
        start_response(f"{response.status_code} {response.reason_phrase}", list(response.items()))
        return response

    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(certificate, key)
    with make_server(origin.hostname, origin.port, wsgi) as server:
        server.base_environ["HTTPS"] = "on"
        server.socket = context.wrap_socket(server.socket, server_side=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
