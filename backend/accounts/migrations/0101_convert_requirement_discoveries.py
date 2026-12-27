"""Turn the text of each discovery into its cases. It proves itself and stops if anything does not match."""
from django.db import migrations


def convert(apps, schema_editor):
    # The same function as «requirement_cases convert», with the tables of this migration.
    from accounts.services import requirement_conversion as conversion, requirement_forms as forms

    conversion.convert(forms.tables(apps))


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0100_requirement_cases'),
        ('content', '0315_private_document_files'),
    ]

    # To go back, run «requirement_cases restore» with this version and then install the previous one.
    operations = [migrations.RunPython(convert, migrations.RunPython.noop)]
