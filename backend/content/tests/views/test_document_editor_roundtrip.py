"""Persistence contracts for the Document Manager rich-text editor."""
from hashlib import sha256

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APIClient

from content.models import Document


pytestmark = pytest.mark.django_db


RICH_FORMAT = {'/content_markdown': 'markdown_html_v1'}
CLIENT_NOTES = [{'title': 'Entrega', 'content': 'Confirmar la recepción.'}]
EXTENDED_MARKDOWN = (
    '[TOC]\n\n# Alcance aprobado\n\n> [!NOTE]\n'
    '> Revisar el material antes de compartirlo.\n\n'
    '<p><span style="color: #ff0000"><mark '
    'style="background-color: #ffff00">Prioridad</mark></span> '
    '<u>vigente</u></p>\n\n'
    '<table><tbody><tr><th rowspan="2">Servicio</th><td colspan="2">Diseño</td>'
    '</tr><tr><td>UX</td><td>UI</td></tr></tbody></table>'
)
UPDATED_MARKDOWN = (
    '# Alcance actualizado\n\n<p><span style="color: #0000ff">Aprobado</span> '
    '<u>para publicación</u></p>\n\n<table><tbody><tr><th rowspan="2">Fase</th>'
    '<td colspan="2"><mark style="background-color: #ffff00">Entrega</mark>'
    '</td></tr><tr><td>Uno</td><td>Dos</td></tr></tbody></table>'
)


def _create_document(client, markdown, text_formats):
    return client.post(
        reverse('create-document-from-markdown'),
        {
            'title': 'Guía de entrega',
            'markdown': markdown,
            'text_formats': text_formats,
            'client_custom_notes': CLIENT_NOTES,
        },
        format='json',
    )


def test_create_from_markdown_reopens_extended_editorial_source(admin_client):
    """Falla si crear un documento rico cambia su fuente o metadatos al reabrirlo."""
    created = _create_document(admin_client, EXTENDED_MARKDOWN, RICH_FORMAT)
    document_id = created.json()['id']
    reopened = admin_client.get(reverse('retrieve-document', args=[document_id]))
    reopened_data = reopened.json()
    stored = Document.objects.get(pk=document_id)

    assert (created.status_code, reopened.status_code) == (201, 200)
    assert (stored.content_markdown, stored.text_formats, stored.client_custom_notes) == (
        EXTENDED_MARKDOWN, RICH_FORMAT, CLIENT_NOTES,
    )
    assert (
        reopened_data['content_markdown'], reopened_data['text_formats'],
        reopened_data['client_custom_notes'],
    ) == (EXTENDED_MARKDOWN, RICH_FORMAT, CLIENT_NOTES)


def test_patch_reopens_revised_rich_source_with_existing_private_notes(admin_client):
    """Falla si editar el cuerpo rico pierde las notas privadas que no formaban parte del cambio."""
    created = _create_document(admin_client, EXTENDED_MARKDOWN, RICH_FORMAT)
    document_id = created.json()['id']
    updated = admin_client.patch(
        reverse('update-document', args=[document_id]),
        {'content_markdown': UPDATED_MARKDOWN, 'text_formats': RICH_FORMAT},
        format='json',
    )
    reopened = admin_client.get(reverse('retrieve-document', args=[document_id]))

    assert (created.status_code, updated.status_code, reopened.status_code) == (201, 200, 200)
    assert (reopened.json()['content_markdown'], reopened.json()['text_formats']) == (
        UPDATED_MARKDOWN, RICH_FORMAT,
    )
    assert reopened.json()['client_custom_notes'] == CLIENT_NOTES


def test_detail_keeps_legacy_markdown_without_an_editorial_annotation(admin_client):
    """Falla si reabrir contenido legado inventa un perfil editorial que cambia su interpretación."""
    legacy_markdown = '# Archivo histórico\n\n**Texto existente**'
    created = _create_document(admin_client, legacy_markdown, {})
    document_id = created.json()['id']
    reopened = admin_client.get(reverse('retrieve-document', args=[document_id]))
    stored = Document.objects.get(pk=document_id)

    assert (created.status_code, reopened.status_code) == (201, 200)
    assert (stored.content_markdown, stored.text_formats) == (legacy_markdown, {})
    assert reopened.json().get('text_formats') is None
    assert reopened.json()['content_markdown'] == legacy_markdown


def test_patch_rejects_unsafe_rich_html_without_changing_document(admin_client):
    """Falla si un PATCH inseguro modifica la fuente segura que el editor ya había guardado."""
    created = _create_document(admin_client, EXTENDED_MARKDOWN, RICH_FORMAT)
    document_id = created.json()['id']
    original = Document.objects.get(pk=document_id)
    original_values = (
        original.content_markdown, original.text_formats, original.client_custom_notes,
    )
    rejected = admin_client.patch(
        reverse('update-document', args=[document_id]),
        {
            'content_markdown': '<script>alert(1)</script>',
            'text_formats': RICH_FORMAT,
        },
        format='json',
    )
    original.refresh_from_db()

    assert created.status_code == 201
    assert rejected.status_code == 400
    assert 'text_formats' in rejected.json()
    assert (
        original.content_markdown, original.text_formats, original.client_custom_notes,
    ) == original_values


def _markdown_fingerprint(markdown):
    encoded = markdown.encode('utf-8')
    return encoded, sha256(encoded).hexdigest()


def _document_revisions(client, document_id):
    response = client.get(reverse('entity-history-list', args=['document', document_id]))
    assert response.status_code == 200
    return response.json()['results']


def _document_revision(client, document_id, revision_id):
    response = client.get(reverse('entity-history-version', args=['document', document_id, revision_id]))
    assert response.status_code == 200
    return response.json()


def test_patch_restores_literal_markdown_in_detail_and_history(admin_client):
    without_lf = '# Acta ficticia\n\nÚltima línea.'
    original = without_lf + '\n'
    document = Document.objects.create(
        title='Acta ficticia', content_markdown=original, text_formats=RICH_FORMAT,
    )
    detail_url = reverse('retrieve-document', args=[document.pk])
    update_url = reverse('update-document', args=[document.pk])
    revisions = _document_revisions(admin_client, document.pk)
    earlier_sources = [(revisions[0]['id'], original)]

    for markdown in (without_lf, original):
        updated = admin_client.patch(update_url, {'content_markdown': markdown}, format='json')
        assert updated.status_code == 200
        document.refresh_from_db()
        detail = admin_client.get(detail_url)
        assert detail.status_code == 200
        current = _document_revisions(admin_client, document.pk)
        revision = _document_revision(admin_client, document.pk, current[0]['id'])

        expected = _markdown_fingerprint(markdown)
        assert {
            'database': _markdown_fingerprint(document.content_markdown),
            'detail': _markdown_fingerprint(detail.json()['content_markdown']),
            'snapshot': _markdown_fingerprint(revision['snapshot']['content_markdown']),
        } == {'database': expected, 'detail': expected, 'snapshot': expected}
        assert len(current) == len(revisions) + 1
        assert revision['previous_id'] == revisions[0]['id']
        earlier_sources.append((current[0]['id'], markdown))
        revisions = current

    for revision_id, markdown in earlier_sources[:-1]:
        revision = _document_revision(admin_client, document.pk, revision_id)
        assert _markdown_fingerprint(revision['snapshot']['content_markdown']) == _markdown_fingerprint(markdown)


def test_json_creation_keeps_the_final_line_feed(admin_client):
    markdown = '# Documento ficticio\n\nÚltima línea.\n'

    created = admin_client.post(reverse('create-document'), {
        'title': 'Documento ficticio', 'content_markdown': markdown,
    }, format='json')
    assert created.status_code == 201
    document_id = created.json()['id']
    detail = admin_client.get(reverse('retrieve-document', args=[document_id]))

    assert detail.status_code == 200
    expected = _markdown_fingerprint(markdown)
    assert _markdown_fingerprint(detail.json()['content_markdown']) == expected

    revisions = _document_revisions(admin_client, document_id)
    assert len(revisions) == 1
    first_revision = _document_revision(admin_client, document_id, revisions[0]['id'])
    assert first_revision['number'] == 1
    assert _markdown_fingerprint(first_revision['snapshot']['content_markdown']) == expected


def test_markdown_patch_requires_staff_and_leaves_existing_revision(admin_client):
    original = '# Documento ficticio\n'
    document = Document.objects.create(title='Documento ficticio', content_markdown=original)
    revisions = _document_revisions(admin_client, document.pk)
    update_url = reverse('update-document', args=[document.pk])
    customer = APIClient()
    customer.force_authenticate(get_user_model().objects.create_user(username='markdown-client'))

    for client, status in [(APIClient(), 401), (customer, 403)]:
        response = client.patch(update_url, {'content_markdown': '# Otro texto\n'}, format='json')
        assert response.status_code == status

    document.refresh_from_db()
    assert document.content_markdown == original
    assert _document_revisions(admin_client, document.pk) == revisions
