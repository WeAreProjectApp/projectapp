"""Look at the conversion of the discoveries before it happens, repeat it, write the previous form to go back, or end a clash."""
from django.core.management.base import BaseCommand, CommandError

from accounts.services import requirement_conversion as conversion
from accounts.services import requirement_forms as forms
from content.utils import format_bogota_date

GOING_BACK = 'Listo. Ya se puede instalar la versión anterior: lee los levantamientos con lo último que se escribió.'
WHAT = {'written': 'el texto se escribió otra vez', 'same': 'el texto conserva sus bytes',
        'previous': 'conserva lo que escribió la versión anterior, que es lo último'}
FORMS = {conversion.PREVIOUS: 'Lo que escribió la versión anterior', conversion.CASES: 'Lo que dicen los casos'}
NOT_YET = 'Todavía no se borró nada. Para borrarlo, repite la misma orden con --confirm {}'


class Command(BaseCommand):
    help = (
        'check: dice en qué se convierte cada levantamiento, qué no cuadra y dónde cambiaron las dos versiones. No escribe ni '
        'necesita las tablas nuevas. convert: convierte lo pendiente; repetirlo no cambia nada, y migrate ya lo hace al terminar. '
        'restore: escribe la forma anterior con lo último, para instalar la versión anterior. '
        'keep: cuando cambiaron las dos, deja la que elijas en --form. La primera vez sólo muestra lo que se borraría.'
    )

    def add_arguments(self, parser):
        parser.add_argument('action', choices=['check', 'convert', 'restore', 'keep'])
        parser.add_argument('--proposal', type=int, help='Con check y keep: sólo el levantamiento de esta propuesta.')
        parser.add_argument('--catalog', type=int, help='Con check y keep: sólo los datos de prueba de este catálogo.')
        parser.add_argument('--texts', action='store_true', help='Con check: muestra también lo que dice cada versión donde son distintas.')
        parser.add_argument('--form', choices=[conversion.PREVIOUS, conversion.CASES], help='Con keep: la que se queda.')
        parser.add_argument('--confirm', default='', help='Con keep: la marca que sale al mostrar lo que se borraría. Si algo cambió, lo vuelve a mostrar.')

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
            # The first time there is nothing to compare with, and the tables may not exist yet.
            different, approved = conversion.compare(subject, config) if subject.last() else ([], [])
            if different and (cases or approved):
                clashes += 1
                self.stdout.write(self.style.ERROR(str(conversion.Clash(subject, different, approved))))
                if self.options['texts']:
                    for side in FORMS:
                        self._tell(subject, side, conversion.told(subject, side, different, config))
                if conversion.UNREADABLE in different:
                    self._show(conversion.inspect(subject.t, subject.proposal, config))
            elif isinstance(subject, forms.Levels):
                self.stdout.write(f'{subject.name} · datos de prueba de {len(subject.by_owner(conversion.PREVIOUS))} niveles por convertir')
            else:
                reading = conversion.inspect(subject.t, subject.proposal, config)
                failed += bool(reading.problems)
                self._show(reading, guide.read_guide()['version'])
        if clashes:
            raise CommandError(f'{clashes} esperan una decisión: di cuál se queda con «requirement_cases keep». No se escribió nada.')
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
        from accounts.models import Requirement
        delivered = Requirement.objects.filter(case__isnull=False).count()
        try:
            done = conversion.restore()
        except conversion.ConversionError as exc:
            self._show(exc.reading)
            raise CommandError('No se escribió nada: la versión anterior dejó un texto que no se puede leer.') from exc
        except conversion.Clash as exc:
            raise CommandError(f'{exc} No se escribió nada: decide cuál se queda con «requirement_cases keep».') from exc
        for proposal, what in done:
            self.stdout.write(f'Propuesta {proposal.pk} · {proposal.title} · {WHAT[what]}')
        if delivered:
            self.stdout.write(f'{delivered} casos entregados son ahora guías escritas a mano, con su estado y sus respuestas.')
        self.stdout.write(GOING_BACK)

    def _keep(self):
        side, seen = self.options['form'], self.options['confirm']
        if side is None or (self.options['proposal'] is None) == (self.options['catalog'] is None):
            raise CommandError('Indica --form previous o cases, y --proposal o --catalog con su número.')
        subject = next(iter(self._subjects()), None)
        try:
            decided = subject and conversion.keep(subject, side, seen)
        except conversion.ConversionError as exc:
            self._show(exc.reading)
            raise CommandError('No se cambió nada: ese texto no se puede convertir. Arriba dice en qué renglón está el problema. Corrígelo con '
                               'la versión anterior, o descártalo con --form cases, que primero lo enseña.') from exc
        except conversion.Clash as exc:
            raise CommandError(f'{exc} Usa --form cases: enseña lo que escribió la versión anterior, y con eso se crea la versión nueva.') from exc
        except conversion.Unconfirmed as exc:
            self._show_leaving(subject, side, exc)
            if seen:
                raise CommandError('Algo cambió desde que lo viste, así que no se borró nada. Arriba está lo de ahora, con su marca nueva.') from exc
            return
        if not decided:
            raise CommandError('Ahí no hay nada que decidir: ninguna de las dos espera a que alguien elija.')
        self.stdout.write(f'{subject.name}: se queda «{FORMS[side].lower()}». Las dos versiones dicen ya lo mismo.')

    def _show_leaving(self, subject, side, waiting):
        """It can be the last time that anybody reads it, so whoever decides sees all of it."""
        self.stdout.write(f'Se quedaría «{FORMS[side].lower()}». Se borraría esto:')
        self._tell(subject, conversion.CASES if side == conversion.PREVIOUS else conversion.PREVIOUS, waiting.parts)
        if not waiting.parts:
            self.stdout.write('Nada: la que se queda ya tiene todo lo de ésta.')
        if side == conversion.PREVIOUS and isinstance(subject, forms.Discovery):
            self.stdout.write('Un caso que está en las dos conserva sus notas internas y los datos de otro nivel que usa.')
        if lost := [f"{entry['label'] or 'sin nombre'}, en {part.name}" for part in waiting.parts for entry in part.data if entry['lost']]:
            self.stdout.write(f"Contraseñas que no se podrán recuperar: {'; '.join(lost)}.")
        self.stdout.write(NOT_YET.format(waiting.seen))

    def _tell(self, subject, side, parts):
        self.stdout.write(f'── {subject.name} · {FORMS[side]} ──')
        for part in parts:
            # The text of a case already opens with its code.
            name = '' if part.name in part.text else part.name
            rows = [f'{part.name} · sólo está aquí' if part.only_here else name, part.text.rstrip(), *map(_datum, part.data),
                    part.notes and f'Notas internas: {part.notes}', part.labels and f"Etiquetas: {', '.join(part.labels)}",
                    part.uses and 'Datos de otro nivel que usa:', *map(_datum, part.uses)]
            self.stdout.write('\n'.join(filter(None, rows)) + '\n\n')

    def _show(self, reading, version=None):
        proposal, parts = reading.proposal, reading.parts
        signed = f'firmado ({format_bogota_date(reading.signed_at)})' if reading.signed_at else 'sin firma'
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
    using = f" (lo usan {', '.join(entry['used_by'])})" if entry.get('used_by') else ''
    return f"  - {said}{' (con contraseña)' if entry.get('password_encrypted') else ''}{using}"
