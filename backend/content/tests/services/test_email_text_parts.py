"""The plain-text part of an email is not HTML: what it prints goes out as it was written.

Django escapes every value by default, so an amount such as 5'000.000, a client
called "D'Angelo & Hijos" or a link with two parameters reached the inbox with
HTML codes in the middle.
"""
from pathlib import Path

import pytest
from django.template.base import VariableNode
from django.template.defaulttags import AutoEscapeControlNode
from django.template.library import SimpleNode
from django.template.loader import get_template, render_to_string

from content.utils import format_cop_email

BACKEND_DIR = Path(__file__).resolve().parents[3]
TEXT_TEMPLATES = sorted(
    path.as_posix().split('/templates/', 1)[1]
    for path in BACKEND_DIR.glob('*/templates/**/*.txt')
)
PRINTING_NODES = (VariableNode, SimpleNode)


def values_escaped_as_html(name):
    """The values a template prints outside every {% autoescape off %} block."""
    nodes = get_template(name).template.nodelist
    as_written = [
        node
        for block in nodes.get_nodes_by_type(AutoEscapeControlNode) if not block.setting
        for node in block.nodelist.get_nodes_by_type(PRINTING_NODES)
    ]
    return [
        node.token.contents
        for node in nodes.get_nodes_by_type(PRINTING_NODES) if node not in as_written
    ]


@pytest.mark.parametrize('name', TEXT_TEMPLATES)
def test_a_text_template_escapes_none_of_its_values(name):
    """Fails if a text template, old or new, prints a value with HTML codes."""
    assert values_escaped_as_html(name) == []


def test_the_text_of_a_proposal_email_reads_as_it_was_written():
    """Fails if a name, a title, an amount or a link reaches the client with HTML codes."""
    body = render_to_string('emails/proposal_sent_client.txt', {
        'client_name': "D'Angelo & Hijos",
        'title': 'Tienda "La 14"',
        'total_investment': format_cop_email(5000000),
        'currency': 'COP',
        'proposal_url': 'https://example.test/proposal/?a=1&b=2',
    })

    assert "Hola D'Angelo & Hijos," in body
    assert 'Tienda "La 14"' in body
    assert "Inversión: $ 5'000.000 COP" in body
    assert 'https://example.test/proposal/?a=1&b=2' in body
