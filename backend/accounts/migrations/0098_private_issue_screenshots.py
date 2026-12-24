"""New screenshots use private storage; no stored file is moved."""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0097_requirement_catalog_metadata'),
    ]

    operations = [
        migrations.AlterField(
            model_name='bugreport',
            name='screenshot',
            field=models.ImageField(
                blank=True,
                help_text='Optimized automatically on upload (WhatsApp-like compression).',
                null=True,
                upload_to='private/bug_reports/',
            ),
        ),
        migrations.AlterField(
            model_name='changerequest',
            name='screenshot',
            field=models.ImageField(
                blank=True,
                help_text='Optimized automatically on upload (WhatsApp-like compression).',
                null=True,
                upload_to='private/change_requests/',
            ),
        ),
    ]
