from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('content', '0311_collection_account_presentation'),
    ]

    operations = [
        migrations.AddField(
            model_name='pocketmovement',
            name='income_attribution',
            field=models.CharField(
                blank=True,
                choices=[('company', 'Empresa'), ('gustavo', 'Gustavo'), ('carlos', 'Carlos')],
                max_length=10,
                null=True,
            ),
        ),
    ]
