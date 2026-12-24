"""The PDF of a document names the title and the client the document has today."""
from io import BytesIO

import pytest
from accounts.models import UserProfile
from django.contrib.auth import get_user_model
from django.urls import reverse
from pypdf import PdfReader

from content.models import Document, DocumentType
from content.services.document_content import build_content_json

pytestmark = pytest.mark.django_db


@pytest.fixture
def document(db):
    """A document as the editor leaves it: the parsed text carries its title and client."""
    document_type, _ = DocumentType.objects.get_or_create(
        code='markdown', defaults={'name': 'Markdown', 'label': 'Markdown'},
    )
    document = Document.objects.create(
        title='Acta inicial', client_name='Estudio Anterior', document_type=document_type,
        content_markdown='# Alcance\n\nTexto del acta.',
        include_portada=False, include_contraportada=False,
    )
    document.content_json = build_content_json(document)
    document.content_json['meta']['subtitle'] = 'Para firmar'
    document.save(update_fields=['content_json'])
    return document


@pytest.fixture
def new_client(db):
    user = get_user_model().objects.create_user(
        username='nueva@acme.co', email='nueva@acme.co', first_name='Laura', last_name='Rojas',
    )
    return UserProfile.objects.create(user=user, cedula='1049654583')


def _edit(admin_client, document, payload):
    return admin_client.patch(
        reverse('update-document', kwargs={'document_id': document.pk}), payload, format='json',
    )


def _pdf_pages(admin_client, document):
    response = admin_client.get(reverse('download-document-pdf', kwargs={'document_id': document.pk}))
    return [page.extract_text() for page in PdfReader(BytesIO(response.content)).pages]


def test_a_renamed_document_prints_its_new_title(admin_client, document):
    """Fails if the title page keeps the title the text was parsed with."""
    response = _edit(admin_client, document, {'title': 'Acta de cierre'})

    title_page = _pdf_pages(admin_client, document)[0]

    assert response.status_code == 200
    assert 'Acta de cierre' in title_page
    assert 'Acta inicial' not in title_page


def test_a_document_handed_to_another_client_names_the_new_one(admin_client, document, new_client):
    """Fails if the new client downloads a PDF that names the previous one."""
    response = _edit(admin_client, document, {'client': new_client.pk, 'project': None, 'folder_id': None})

    pages = _pdf_pages(admin_client, document)

    assert response.status_code == 200
    assert len(pages) > 1
    # The title page names the client, and so does the footer of every page.
    assert all('Laura Rojas' in page for page in pages)
    assert not any('Estudio Anterior' in page for page in pages)


def test_a_renamed_document_keeps_the_subtitle_written_for_its_pdf(admin_client, document):
    """Fails if bringing the title up to date drops what only the stored copy holds."""
    _edit(admin_client, document, {'title': 'Acta de cierre'})

    title_page = _pdf_pages(admin_client, document)[0]

    assert 'Acta de cierre' in title_page
    assert 'Para firmar' in title_page
