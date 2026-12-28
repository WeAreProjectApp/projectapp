"""
WSGI config for projectapp project.

It exposes the WSGI callable as a module-level variable named ``application``.

For more information on this file, see
https://docs.djangoproject.com/en/5.0/howto/deployment/wsgi/
"""

import os

from django.core.wsgi import get_wsgi_application
from django.urls import get_resolver

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'projectapp.settings_prod')

application = get_wsgi_application()

# Loads every route before the first request: Django leaves it for the first one of each worker, and it is most of what a
# start takes. The server asks for it with the same setting that loads the application once for all its workers (gunicorn
# --preload). Without that one, each worker would load them on its own, both at once, and not answer in time.
if os.environ.get('WSGI_LOAD_ROUTES') == '1':
    ROUTES = get_resolver().url_patterns
