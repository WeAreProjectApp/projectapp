from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('content', '0312_pocket_income_attribution')]

    operations = [
        migrations.AddField(
            model_name='businessproposal',
            name='requirements_discovery',
            field=models.JSONField(blank=True, default=dict, editable=False),
        ),
    ]
