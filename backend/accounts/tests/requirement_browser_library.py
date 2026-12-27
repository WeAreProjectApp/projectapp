"""The invented library in two phases, for the browser: enough of it to see order, groups and repetition."""
from accounts.services import requirement_visibility as sharing
from accounts.tests.requirement_category_helpers import classify, labels, send, with_discovery
from accounts.tests.requirement_test_data_helpers import add, phase, write
from content.models import BusinessProposal

PASSWORD = 'Estante*2026*'
# As long as the emails that people really use: on a phone they do not fit in one row.
READERS = (('Juan Sebastián Mora', 'juan.sebastian.mora@lectores.example.test'),
           ('Ana Lucía Vega', 'ana.lucia.vega@lectores.example.test'), ('Leo Paz', 'leo.paz@lectores.example.test'))
FIRST_PHASE = '''# Biblioteca del Parque

Notas del equipo que nunca salen del documento.

## MÓDULO 1 · Catálogo

### REQ-001 — Buscar un libro
**Módulo:** Catálogo · **Prioridad:** Alta
**Descripción:** La persona busca un libro por su título, su autor o su tema.
Los resultados dicen si hay un ejemplar disponible.

**Datos de prueba:**

- **Libro disponible:** El jardín de al lado · `LIB-0101`
- **Libro prestado:** Una casa en la colina · `LIB-0102`

**Rol:** Lector
**Qué puede hacer:**
- Buscar por título, autor o tema
- Filtrar por sala
**Qué puede ver:** Los libros del catálogo y cuántos ejemplares quedan
**Resultado esperado:** Aparece el libro **con su sala y su estante**.

### REQ-002 — Reservar un libro prestado
**Descripción:** El lector reserva un libro que otra persona tiene. Recibe un aviso cuando vuelve.

**Datos de prueba:**

- **Cuenta que reserva:** Leo Paz · `leo.paz@example.test`
- **Dónde:** Catálogo › Una casa en la colina

- **Cuenta que ya tiene dos reservas:** Sara Valentina Gil · `sara.valentina.gil@lectores.example.test`
- **Dónde:** Mi cuenta › Reservas
- **Datos para escribir:**
  - **Motivo:** Trabajo del colegio
  - **Fecha:** 15 de enero

- Usa siempre el botón «Reservar» de la ficha del libro.

**Rol:** Lector
**Qué puede hacer:** Reservar y cancelar su reserva
**Qué puede ver:** Su lugar en la fila
**Evento desencadenante:** El lector pulsa «Reservar» en un libro prestado.
**Flujo de trabajo:**
1. Se comprueba que el libro está prestado.
2. Se guarda el lugar en la fila:
   - quien reservó primero va delante
   - cada persona puede tener **dos reservas**
3. Se avisa por correo cuando el libro vuelve.
**Resultado esperado:** La reserva aparece con su lugar en la fila.

> Una tercera reserva se rechaza y dice por qué.

## MÓDULO 2 · Préstamos

### REQ-003 — Prestar un ejemplar
**Descripción:** El bibliotecario entrega un ejemplar y el sistema calcula cuándo debe volver.
**Rol:** Bibliotecario
**Qué puede hacer:** Registrar el préstamo y ajustar la fecha
**Qué puede ver:** Los préstamos de toda la biblioteca
**Resultado esperado:** El préstamo queda registrado con su fecha de devolución.

### REQ-004 — Avisar que un préstamo vence
**Descripción:** El sistema recuerda la devolución dos días antes.
**Evento desencadenante:** Faltan dos días para la fecha de devolución.
**Flujo de trabajo:**
1. Se buscan los préstamos que vencen.
2. Se envía un correo a cada lector.
**Resultado esperado:** Cada lector recibe un solo aviso por préstamo.

| Días que faltan | Qué se envía |
|---|---|
| 2 | Recordatorio |
| 0 | Último aviso |
'''
SECOND_PHASE = '''### REQ-001 — Renovar un préstamo
**Descripción:** El lector pide una semana más si nadie espera el libro.
**Rol:** Lector
**Qué puede hacer:** Renovar una vez
**Qué puede ver:** La nueva fecha
**Resultado esperado:** El préstamo muestra la fecha nueva.

### REQ-002 — Consultar el inventario
**Descripción:** El bibliotecario revisa los ejemplares de cada sala.
**Rol:** Bibliotecario
**Qué puede hacer:** Filtrar por sala y descargar la lista
**Qué puede ver:** Todos los ejemplares
**Resultado esperado:** El total coincide con la suma de las salas.
'''
READER, LIBRARIAN = ('roles', 'lector'), ('roles', 'bibliotecario')


def _proposal(title, markdown):
    return with_discovery(BusinessProposal.objects.create(
        title=title, client_name='Biblioteca ficticia', status='accepted'), markdown)


def browser_library(admin, project, *, shared):
    """Two phases of one project. The second one always stays private."""
    project.name = 'Biblioteca del Parque'
    project.save(update_fields=['name'])
    first = _proposal('Catálogo y préstamos', FIRST_PHASE)
    second = _proposal('Renovaciones e inventario', SECOND_PHASE)
    phase(project, first, admin, order=1)
    phase(project, second, admin, order=2)
    send(admin, {'project': project}, 'upsert', entries=[
        {'key': 'roles', 'name': 'Roles', 'name_en': 'Roles', 'order': 1},
        {'key': 'lector', 'category': 'roles', 'name': 'Lector', 'name_en': 'Reader', 'order': 1},
        {'key': 'bibliotecario', 'category': 'roles', 'name': 'Bibliotecario', 'name_en': 'Librarian', 'order': 2},
        {'key': 'modulos', 'name': 'Módulos', 'name_en': 'Modules', 'order': 2},
        {'key': 'catalogo', 'category': 'modulos', 'name': 'Catálogo', 'name_en': 'Catalogue', 'order': 1},
        {'key': 'prestamos', 'category': 'modulos', 'name': 'Préstamos', 'name_en': 'Loans', 'order': 2},
        {'key': 'equipo', 'name': 'Equipo', 'client_visible': False, 'order': 9},
        {'key': 'soporte', 'category': 'equipo', 'name': 'Soporte interno'},
    ])
    for proposal, req_id, keys in (
        (first, 'REQ-001', [READER, ('modulos', 'catalogo'), ('equipo', 'soporte')]),
        (first, 'REQ-002', [READER, LIBRARIAN, ('modulos', 'prestamos')]),
        (first, 'REQ-003', [LIBRARIAN, ('modulos', 'prestamos')]), (first, 'REQ-004', [('modulos', 'prestamos')]),
        (second, 'REQ-001', [READER, ('modulos', 'prestamos')]), (second, 'REQ-002', [LIBRARIAN, ('modulos', 'catalogo')]),
    ):
        classify(admin, {'proposal': proposal}, req_id, labels(*keys))
    write(admin, first,
          add({'general': True}, {'label': 'Dirección', 'value': 'https://pruebas.example.test'},
              {'label': 'Horario de pruebas', 'value': 'De 8:00 a 18:00. Los datos se restauran cada noche.'}),
          add({'category': 'roles', 'subcategory': 'lector'},
              {'label': 'Cuenta', 'value': 'Ana Ruiz · `ana.ruiz@example.test`', 'password': PASSWORD},
              {'label': 'Dónde', 'value': 'Catálogo › Buscar'}),
          add({'category': 'roles', 'subcategory': 'bibliotecario'},
              {'label': 'Cuenta', 'value': 'Nora Díaz · `nora.diaz@example.test`', 'password': PASSWORD},
              *({'label': 'Prestar a', 'value': f'{name} · `{email}`'} for name, email in READERS)),
          add({'category': 'equipo', 'subcategory': 'soporte'}, {'label': 'Nota interna', 'value': 'Sólo para el equipo'}))
    if shared:
        sharing.set_visibility(admin, {'shared': True}, first)
    return {'first': first.pk, 'second': second.pk, 'password': PASSWORD}
