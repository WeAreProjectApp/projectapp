"""The guide of the first visit to «Entregas». The team can change it in the panel, like the others."""
from django.db import migrations, models

SLUG = 'platform-delivery'
CONTENT = {
    'title_es': 'Cómo revisar tus entregas',
    'title_en': 'How to review your deliveries',
    'steps': [
        {'target': 'delivery-progress',
         'title_es': 'Esto es lo que vas a revisar', 'title_en': 'This is what you will review',
         'description_es': 'Cada caso es algo que acordamos y ya puedes probar. Aquí ves cuántos llevas y cuántos te faltan.',
         'description_en': 'Each requirement is something we agreed on that is ready to test. Here you see how many are done and how many are left.'},
        {'target': 'delivery-general-data',
         'title_es': 'Datos que sirven para todo', 'title_en': 'Data that works for everything',
         'description_es': 'Empieza por aquí: la dirección de pruebas y lo que usan todos los casos. El icono de copiar los deja listos para pegar.',
         'description_en': 'Start here: the test address and what every requirement uses. The copy icon gets them ready to paste.'},
        {'target': 'delivery-group-by',
         'title_es': 'Elige cómo verlos', 'title_en': 'Choose how to see them',
         'description_es': 'Son los mismos casos en otro orden: por rol, por módulo o como te quede más fácil.',
         'description_en': 'The same requirements in another order: by role, by module or whatever is easier for you.'},
        {'target': 'delivery-group-data',
         'title_es': 'Datos de este grupo', 'title_en': 'Data for this group',
         'description_es': 'Sirven para los casos que están debajo. Cada caso te dice cuáles usa.',
         'description_en': 'It works for the requirements below. Each one tells you which data it uses.'},
        {'target': 'delivery-case',
         'title_es': 'Todos los casos se leen igual', 'title_en': 'Every requirement reads the same way',
         'description_es': 'Primero qué es, después los pasos y al final el resultado esperado. Sigue los pasos en orden.',
         'description_en': 'What it is, then the steps, then the expected result. Follow the steps in order.'},
        {'target': 'delivery-case-data',
         'title_es': 'Con qué probarlo', 'title_en': 'What to test it with',
         'description_es': 'Aquí están los datos de este caso. Cada uno tiene su icono para copiarlo, y el ojo muestra lo que venga tapado.',
         'description_en': 'Here is the data for this requirement. Each one has an icon to copy it, and the eye shows whatever is covered.'},
        {'target': 'delivery-result',
         'title_es': 'Cuéntanos cómo te fue', 'title_en': 'Tell us how it went',
         'description_es': 'Aprueba si pasó lo que dice el resultado esperado. Si no, elige «Con observaciones» o «Rechazar» y escribe por qué: '
                           'lo corregimos y te avisamos. Puedes repetir esta guía en Ayuda.',
         'description_en': 'Approve it if what happened matches the expected result. If not, choose “With comments” or “Reject” and write why: '
                           'we fix it and let you know. You can repeat this guide in Help.'},
    ],
}


def seed(apps, schema_editor):
    db = schema_editor.connection.alias
    tour, created = apps.get_model('accounts', 'PlatformGuidedTour').objects.using(db).get_or_create(slug=SLUG, defaults={
        'context': 'delivery', 'kind': 'onboarding', 'priority': 0, 'draft': CONTENT, 'published_revision': 1, 'version': 1})
    if created:
        apps.get_model('accounts', 'PlatformGuidedTourRevision').objects.using(db).create(tour=tour, number=1, content=CONTENT)


class Migration(migrations.Migration):
    dependencies = [('accounts', '0102_deliveries_read_cases')]
    operations = [
        migrations.AlterField(
            model_name='platformguidedtour', name='context',
            field=models.CharField(choices=[('general', 'general'), ('project', 'project'), ('delivery', 'delivery'), ('voice', 'voice')], max_length=20)),
        migrations.RunPython(seed, migrations.RunPython.noop),
    ]
