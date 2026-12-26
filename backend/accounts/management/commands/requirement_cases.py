"""Look at the conversion of the discoveries before it happens, repeat it, or write the old form to go back."""
from django.core.management.base import BaseCommand, CommandError

from accounts.services import requirement_conversion as conversion

GOING_BACK = 'Listo. Ya se puede instalar la versión anterior: lee los levantamientos con lo último que se escribió.'


class Command(BaseCommand):
    help = (
        'check: dice en qué se convierte cada levantamiento y qué no cuadra. No escribe ni necesita las tablas nuevas. '
        'convert: convierte lo pendiente; repetirlo no cambia nada. '
        'restore: escribe la forma anterior con lo último, para instalar la versión anterior.'
    )

    def add_arguments(self, parser):
        parser.add_argument('action', choices=['check', 'convert', 'restore'])

    def handle(self, *args, **options):
        getattr(self, options['action'])()

    def check(self):
        from content.services import proposal_requirements_guide as guide

        tables, config, failed = conversion.tables(), guide.current_grammar(), 0
        version = guide.read_guide()['version']
        for proposal in conversion.pending(tables):
            if conversion.untouched(tables, proposal):
                self.stdout.write(f'Propuesta {proposal.pk} · {proposal.title} · nadie la cambió desde que se volvió: sus casos siguen valiendo')
                continue
            reading = conversion.inspect(tables, proposal, config)
            failed += bool(reading.problems)
            self._show(reading, version)
        if failed:
            raise CommandError(f'{failed} levantamientos no se pueden convertir todavía. No se escribió nada.')
        self.stdout.write('No se escribió nada.')

    def convert(self):
        try:
            done = conversion.convert()
        except conversion.ConversionError as exc:
            self._show(exc.reading)
            raise CommandError('No se convirtió ninguno: todo quedó como estaba.') from exc
        self.stdout.write(f'{len(done)} levantamientos convertidos.')

    def restore(self):
        try:
            done = conversion.restore()
        except conversion.NewerOldForm as exc:
            raise CommandError(str(exc)) from exc
        for proposal, written in done:
            what = 'se escribió otra vez' if written else 'conserva sus bytes'
            self.stdout.write(f'Propuesta {proposal.pk} · {proposal.title} · el texto {what}')
        self.stdout.write(GOING_BACK)

    def _show(self, reading, version=None):
        proposal, parts = reading.proposal, reading.parts
        signed = f'firmado desde el {reading.signed_at:%d/%m/%Y}' if reading.signed_at else 'sin firma'
        head = f'Propuesta {proposal.pk} · {proposal.title} · {signed}'
        self.stdout.write(f'{head} · guía {version}' if version else head)
        self.stdout.write(f"  {len(parts['cases'])} casos · {len(parts['sections'])} textos · {reading.in_text} datos en el texto · "
                          f'{reading.saved} guardados aparte')
        for row in reading.apart:
            self.stdout.write(f'  {row}')
        for row in reading.warnings:
            self.stdout.write(f'  Revisar: {row}')
        for row in reading.problems:
            self.stdout.write(self.style.ERROR(f'  No cuadra: {row}'))
        if not reading.problems:
            self.stdout.write('  Cada palabra tiene su casa · se puede convertir')
