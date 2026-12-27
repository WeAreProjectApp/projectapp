"""The year at the foot of the emails is the current one in Bogotá.

It used to be written by hand in every template, so it would have stayed behind
after New Year without any test noticing.
"""
import re
from pathlib import Path

from django.conf import settings
from django.template import Context, Template
from freezegun import freeze_time

EMAIL_TEMPLATE_DIRS = ('content/templates/emails', 'accounts/templates/emails')


@freeze_time('2027-01-01 04:59:59')  # December 31, 23:59:59 in Bogotá
def test_year_is_still_the_old_one_before_midnight_in_bogota():
    assert Template('© {% bogota_year %}').render(Context()) == '© 2026'


@freeze_time('2027-01-01 05:00:00')  # January 1, 00:00:00 in Bogotá
def test_year_changes_at_midnight_in_bogota():
    assert Template('© {% bogota_year %}').render(Context()) == '© 2027'


@freeze_time('2027-01-01 05:00:00')
def test_year_is_written_with_autoescape_off_too():
    """Fails if the tag returns a number: Django cannot join it there, and the email is not sent."""
    source = '{% autoescape off %}© {% bogota_year %}{% endautoescape %}'

    assert Template(source).render(Context()) == '© 2027'


def test_no_email_template_writes_the_year_by_hand():
    templates = [
        path
        for folder in EMAIL_TEMPLATE_DIRS
        for path in (Path(settings.BASE_DIR) / folder).iterdir()
        if path.suffix in {'.html', '.txt'}
    ]
    with_notice = {path.name: path.read_text(encoding='utf-8') for path in templates}
    with_notice = {name: text for name, text in with_notice.items() if '©' in text or '&copy;' in text}

    assert '_branded_footer.html' in with_notice
    assert [name for name, text in with_notice.items() if re.search(r'(©|&copy;)\s*20\d\d', text)] == []
