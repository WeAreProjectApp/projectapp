"""New uploads of these fields use private storage; no stored file is moved."""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('content', '0314_requirements_discovery_guide'),
    ]

    operations = [
        migrations.AlterField(
            model_name='companysettings',
            name='contractor_signature',
            field=models.ImageField(
                blank=True,
                help_text='Signature image for the contractor (displayed on contract PDFs). PNG with transparent background recommended.',
                null=True,
                upload_to='private/signatures/',
            ),
        ),
        migrations.AlterField(
            model_name='creditcardstatement',
            name='pdf_file',
            field=models.FileField(blank=True, null=True, upload_to='private/statements/%Y/%m/'),
        ),
        migrations.AlterField(
            model_name='diagnosticattachment',
            name='file',
            field=models.FileField(upload_to='private/diagnostics/%Y/%m/'),
        ),
        migrations.AlterField(
            model_name='document',
            name='generated_file',
            field=models.FileField(
                blank=True,
                default='',
                help_text='Immutable file generated and stored by a system workflow.',
                upload_to='private/generated/%Y/%m/',
            ),
        ),
        migrations.AlterField(
            model_name='proposaldocument',
            name='file',
            field=models.FileField(upload_to='private/proposals/'),
        ),
    ]
