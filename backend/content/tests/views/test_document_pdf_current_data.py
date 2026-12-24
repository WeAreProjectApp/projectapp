"""The PDF of a document names the title and the client the document has today."""
from io import BytesIO
from unittest.mock import patch

import pytest
from accounts.models import UserProfile
from django.contrib.auth import get_user_model
from django.urls import reverse
from pypdf import PdfReader
from rest_framework.test import APIClient

from content.models import Document, DocumentType
from content.services.document_content import build_content_json

pytestmark = pytest.mark.django_db


def _client(email, first_name, last_name):
    user = get_user_model().objects.create_user(
        username=email, email=email, first_name=first_name, last_name=last_name,
    )
    return UserProfile.objects.create(user=user, role=UserProfile.ROLE_CLIENT)


@pytest.fixture
def document(db):
    """A document as the editor leaves it: the parsed text carries its title and client."""
    document_type, _ = DocumentType.objects.get_or_create(
        code='markdown', defaults={'name': 'Markdown', 'label': 'Markdown'},
    )
    document = Document.objects.create(
        title='Acta inicial', client_name='Marta Vega', document_type=document_type,
        client_user=_client('anterior@acme.co', 'Marta', 'Vega').user, is_client_visible=True,
        content_markdown='# Alcance\n\nTexto del acta.',
        include_portada=False, include_contraportada=False,
    )
    document.content_json = build_content_json(document)
    document.content_json['meta']['subtitle'] = 'Para firmar'
    document.save(update_fields=['content_json'])
    return document


def _edit(admin_client, document, payload):
    """Save the fields the editor changed, and nothing else."""
    response = admin_client.patch(
        reverse('update-document', kwargs={'document_id': document.pk}), payload, format='json',
    )
    document.refresh_from_db()
    return response


def _portal_pdf(admin_client, document):
    """The file its client downloads from the portal."""
    portal = APIClient()
    portal.force_authenticate(document.client_user)
    return portal.get(f'/api/accounts/documents/{document.uuid}/pdf/').content


def _emailed_pdf(admin_client, document):
    """The file attached to an email sent from the panel."""
    with patch(
        'content.services.proposal_email_service.ProposalEmailService.send_standalone_branded_email',
        return_value=(True, []),
    ) as send:
        admin_client.post(reverse('send-standalone-email'), {
            'recipient_email': 'nueva@acme.co', 'subject': 'Acta', 'sections': ['Va el acta.'],
            'document_ids': [document.pk],
        }, format='json')
    _name, content, _mime_type = send.call_args.kwargs['attachments'][0]
    return content


def _pages(pdf):
    return [page.extract_text() for page in PdfReader(BytesIO(pdf)).pages]


both_files = pytest.mark.parametrize('received_pdf', [_portal_pdf, _emailed_pdf], ids=['portal', 'email'])


@both_files
def test_a_renamed_document_prints_its_new_title(admin_client, document, received_pdf):
    """Fails if the client receives a file with the title the text was parsed with."""
    response = _edit(admin_client, document, {'title': 'Acta de cierre'})

    title_page = _pages(received_pdf(admin_client, document))[0]

    assert response.status_code == 200
    assert 'Acta de cierre' in title_page
    assert 'Acta inicial' not in title_page


@both_files
def test_a_document_handed_to_another_client_names_the_new_one(admin_client, document, received_pdf):
    """Fails if the new client receives a file that names the previous one."""
    new_client = _client('nueva@acme.co', 'Laura', 'Rojas')
    response = _edit(admin_client, document, {'client': new_client.pk, 'project': None, 'folder_id': None})

    pages = _pages(received_pdf(admin_client, document))

    assert response.status_code == 200
    assert len(pages) > 1
    # The title page names the client, and so does the footer of every page.
    assert all('Laura Rojas' in page for page in pages)
    assert not any('Marta Vega' in page for page in pages)


def test_a_renamed_document_keeps_the_subtitle_written_for_its_pdf(admin_client, document):
    """Fails if bringing the title up to date drops what only the stored copy holds."""
    _edit(admin_client, document, {'title': 'Acta de cierre'})

    download = admin_client.get(reverse('download-document-pdf', kwargs={'document_id': document.pk}))

    title_page = _pages(download.content)[0]
    assert 'Acta de cierre' in title_page
    assert 'Para firmar' in title_page
