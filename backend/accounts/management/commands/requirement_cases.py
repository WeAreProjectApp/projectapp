"""Look at the conversion of the discoveries before it happens, repeat it, write the previous form to go back, or end a clash."""
from django.core.management.base import BaseCommand, CommandError

from accounts.services import requirement_conversion as conversion
from accounts.services import requirement_forms as forms
from content.services import discovery_document as document

GOING_BACK = 'Listo. Ya se puede instalar la versión anterior: lee los levantamientos con lo último que se escribió.'
WHAT = {'written': 'el texto se escribió otra vez', 'same': 'el texto conserva sus bytes',
        'previous': 'conserva lo que escribió la versión anterior, que es lo último'}
FORMS = {conversion.PREVIOUS: 'Lo que escribió la versión anterior', conversion.CASES: 'Lo que dicen los casos'}


class Command(BaseCommand):
    help = (
        'check: dice en qué se convierte cada levantamiento, qué no cuadra y dónde cambiaron las dos versiones. No escribe ni '
        'necesita las tablas nuevas. convert: convierte lo pendiente; repetirlo no cambia nada, y migrate ya lo hace al terminar. '
        'restore: escribe la forma anterior con lo último, para instalar la versión anterior. '
        'keep: cuando cambiaron las dos, deja la que elijas en --form, y muestra lo que no se queda.'
    )

    def add_arguments(self, parser):
        parser.add_argument('action', choices=['check', 'convert', 'restore', 'keep'])
        parser.add_argument('--proposal', type=int, help='Con check y keep: sólo el levantamiento de esta propuesta.')
        parser.add_argument('--catalog', type=int, help='Con check y keep: sólo los datos de prueba de este catálogo.')
        parser.add_argument('--texts', action='store_true', help='Con check: muestra también lo que dice cada versión donde son distintas.')
        parser.add_argument('--form', choices=[conversion.PREVIOUS, conversion.CASES], help='Con keep: la que se queda.')

    def handle(self, *args, **options):
        self.options = options
        # Django calls «check» on every command before it runs, so no action may take that name.
        getattr(self, f"_{options['action']}")()

    def _subjects(self):
        proposal, catalog = self.options['proposal'], self.options['catalog']
        found = forms.subjects(forms.tables())
        if proposal is None and catalog is None:
            return found
        return [subject for subject in found if subject.pk == {'proposal': proposal, 'catalog': catalog}[subject.option]]

    def _check(self):
        from content.services import proposal_requirements_guide as guide

        config, failed, clashes = None, 0, 0
        for subject in self._subjects():
            previous, cases = forms.moved(subject)
            if not previous:
                continue
            config = config or guide.current_grammar()
            if cases and (different := conversion.different(subject, config)):
                clashes += 1
                self.stdout.write(self.style.ERROR(str(conversion.Clash(subject, different))))
                if self.options['texts']:
                    self._show_forms(subject, different, config)
            elif isinstance(subject, forms.Levels):
                self.stdout.write(f'{subject.name} · datos de prueba de {len(subject.by_owner(conversion.PREVIOUS))} niveles por convertir')
            else:
                reading = conversion.inspect(subject.t, subject.proposal, config)
                failed += bool(reading.problems)
                self._show(reading, guide.read_guide()['version'])
        if clashes:
            raise CommandError(f'{clashes} cambiaron en las dos versiones. Decide cuál se queda con «requirement_cases keep». No se escribió nada.')
        if failed:
            raise CommandError(f'{failed} levantamientos no se pueden convertir todavía. No se escribió nada.')
        self.stdout.write('No se escribió nada.')

    def _convert(self):
        try:
            done = conversion.convert()
        except conversion.ConversionError as exc:
            self._show(exc.reading)
            raise CommandError('No se convirtió ninguno: todo quedó como estaba.') from exc
        except conversion.Clash as exc:
            raise CommandError(f'{exc} No se convirtió ninguno: decide cuál se queda con «requirement_cases keep».') from exc
        self.stdout.write(f'{sum(isinstance(subject, forms.Discovery) for subject in done)} levantamientos convertidos.')

    def _restore(self):
        try:
            done = conversion.restore()
        except conversion.ConversionError as exc:
            self._show(exc.reading)
            raise CommandError('No se escribió nada: la versión anterior dejó un texto que no se puede leer.') from exc
        except conversion.Clash as exc:
            raise CommandError(f'{exc} No se escribió nada: decide cuál se queda con «requirement_cases keep».') from exc
        for proposal, what in done:
            self.stdout.write(f'Propuesta {proposal.pk} · {proposal.title} · {WHAT[what]}')
        self.stdout.write(GOING_BACK)

    def _keep(self):
        from content.services.proposal_requirements_guide import current_grammar

        side = self.options['form']
        if side is None or (self.options['proposal'] is None) == (self.options['catalog'] is None):
            raise CommandError('Indica --form previous o cases, y --proposal o --catalog con su número.')
        subject, config = next(iter(self._subjects()), None), current_grammar()
        if subject is None or forms.moved(subject) != (True, True) or not (different := conversion.different(subject, config)):
            raise CommandError('Ahí no cambiaron las dos versiones: no hay nada que decidir.')
        loses = conversion.CASES if side == conversion.PREVIOUS else conversion.PREVIOUS
        # It is the last time that anybody can read it, so whoever decides gets a copy.
        self._show_forms(subject, different, config, only=loses)
        try:
            conversion.keep(subject, side)
        except conversion.ConversionError as exc:
            self._show(exc.reading)
            raise CommandError('No se cambió nada: ese texto no se puede convertir.') from exc
        self.stdout.write(f'{subject.name}: se queda «{FORMS[side].lower()}». Las dos versiones dicen ya lo mismo.')

    def _show_forms(self, subject, different, config, only=None):
        for side in (only,) if only else FORMS:
            self.stdout.write(f'── {subject.name} · {FORMS[side]} ──')
            if isinstance(subject, forms.Levels):
                for owner, entries in subject.by_owner(side).items():
                    if (name := conversion.level_name(owner)) in different:
                        self.stdout.write('\n'.join([name, *map(_datum, entries)]))
                continue
            parts = forms.saved(subject.t, subject.proposal) if side == conversion.CASES else conversion.inspect(subject.t, subject.proposal, config).parts
            for case in parts['cases']:
                if case['code'] in different:
                    written = document.write({'cases': [case], 'sections': []}, config, lang=subject.proposal.language)
                    self.stdout.write('\n'.join([written, *map(_datum, case['test_data'])]))
            if conversion.TEXTS in different:
                self.stdout.write(document.write({'cases': [], 'sections': parts['sections']}, config))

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


def _datum(entry):
    """One datum in a row. A password is announced and never shown."""
    said = ': '.join(filter(None, (entry['label'], entry['value'])))
    return f"  - {said}{' (con contraseña)' if entry.get('password_encrypted') else ''}"
