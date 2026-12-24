"""What each tool of articles, portfolio, QR cards and Linktree takes: the fields that its Panel view reads, and no others."""
from content.mcp.editorial_schemas import TEXT_FORMATS_SCHEMA
from content.mcp.schema_policy import closed_object
from content.mcp.schemas.panel_inputs import choice, flag, number, reads, text, writes
from content.models import Linktree, LinktreeButton, QRCard
from content.models.linktree import COLOR_VALIDATOR
from content.services.editorial_format import FORMATS

_ARTICLE_ID = {'description': 'Id del artículo, de list_blog_posts.'}
_WORK_ID = {'description': 'Id del trabajo, de list_portfolio_works.'}
_CARD_ID = {'format': 'uuid', 'description': 'Id de la tarjeta QR, de list_qr_cards.'}
_LINKTREE_ID = {'format': 'uuid', 'description': 'Id del Linktree, de list_linktrees.'}
_FILE = ('asset_id',)  # Without it, the view answers that there is no image.


def _section(about, **more):
    """One part of a portfolio page, with the keys that the page shows."""
    return closed_object({
        'title': text('Título de la sección. Vacío, la página pone el suyo.'),
        'description': text('Texto de la sección.'),
        'highlights': {'type': 'array', 'items': {'type': 'string'}, 'description': 'Puntos de la lista, uno por elemento.'},
        'text_formats': {
            'type': 'object', 'additionalProperties': {'type': 'string', 'enum': list(FORMATS)},
            'description': 'Formato de los textos de esta sección, por su ruta en ella: {"/description": "markdown_html_v1"}. Sin él, se ven tal cual.',
        },
        **more,
    }, description=about)


def _content(language):
    return closed_object({
        'problem': _section('El desafío del cliente.'),
        'solution': _section('Lo que se construyó.'),
        'results': _section('Lo que se logró.', testimonial_video_url=text(
            'Testimonio en video, de YouTube o Vimeo. Vacío, no se muestra.',
        )),
    }, ('problem', 'solution', 'results'), (
        f'Contenido de la página en {language}. Van siempre las 3 secciones; al actualizar, reemplazan a las anteriores.'
    ))


_PORTFOLIO_JSON = {
    'title_es': text('Título en español.', minLength=1, maxLength=255),
    'title_en': text('Título en inglés.', minLength=1, maxLength=255),
    'excerpt_es': text('Frase corta en español, debajo del título de su página.'),
    'excerpt_en': text('Frase corta en inglés, debajo del título de su página.'),
    'content_json_es': _content('español'),
    'content_json_en': _content('inglés'),
    'project_url': text('Dirección del sitio que se hizo, con https://. La abre el botón Visitar Sitio.', format='uri', maxLength=500),
    'cover_image_url': text('Dirección de una imagen de portada. Sólo se usa si no hay un archivo subido con upload_portfolio_cover.', maxLength=500),
    'is_published': flag('true lo muestra en el sitio y false lo deja como borrador. Al crear, false.'),
    'order': {'type': 'integer', 'minimum': 0, 'description': 'Posición en el portafolio: el menor va primero. Al crear, 0.'},
    'meta_title_es': text('Título en español al compartir la página. Vacío, se usa title_es.', maxLength=255),
    'meta_title_en': text('Título en inglés al compartir la página. Vacío, se usa title_en.', maxLength=255),
    'meta_description_es': text('Descripción en español para los buscadores. Vacía, se usa excerpt_es.'),
    'meta_description_en': text('Descripción en inglés para los buscadores. Vacía, se usa excerpt_en.'),
    'meta_keywords_es': text('Palabras clave en español, separadas por comas.', maxLength=500),
    'meta_keywords_en': text('Palabras clave en inglés, separadas por comas.', maxLength=500),
}
_PORTFOLIO_WORK = {
    **_PORTFOLIO_JSON,
    'slug': text(
        'Nombre en la dirección pública, /portfolio-works/<slug>: letras, números, guiones y guiones bajos. '
        'Vacío, sale del título. Si cambia, la dirección anterior deja de abrir.', maxLength=255,
    ),
    'category_title_es': text('Categoría en español, de uso interno: el sitio no la muestra.', maxLength=255),
    'category_title_en': text('Categoría en inglés, de uso interno: el sitio no la muestra.', maxLength=255),
    'published_at': text(
        'Fecha que ordena el portafolio y leen los buscadores, en ISO 8601 con zona horaria. No programa nada: '
        'lo que lo muestra es is_published. Si falta al publicar, queda la de ese momento.',
        type=['string', 'null'], format='date-time',
    ),
    'text_formats': {**TEXT_FORMATS_SCHEMA, 'description': (
        'Formato de los textos del contenido, por su ruta desde el trabajo: '
        '{"/content_json_es/problem/description": "markdown_html_v1"}. Omitirlo conserva el que tenían.'
    )},
}
_QR_CARD = {
    'name': text('Nombre interno de la tarjeta en el Panel.', minLength=1, maxLength=255),
    'destination_type': choice(
        'A dónde lleva el código: con url, a destination_url; con linktree, al Linktree del campo linktree. Al crear, url.',
        *QRCard.DestinationType.values,
    ),
    'destination_url': text(
        'Dirección que abre el código con destination_type=url, con https://. Vacía, avisa que no está configurado.', maxLength=500,
    ),
    'linktree': text(
        'Id del Linktree que abre el código con destination_type=linktree, de list_linktrees; null lo quita.',
        type=['string', 'null'], format='uuid',
    ),
    'is_active': flag('false avisa a quien escanea que el enlace no está disponible. Al crear, true.'),
}


def _color(what):
    return text(
        f'{what} en el tema básico, como #001713. Con una plantilla publicada, lo define ella.',
        pattern=COLOR_VALIDATOR.regex.pattern,
    )


_BUTTON = closed_object({
    'tier': choice(
        'primary es el principal; featured, el destacado; pair, uno de los 2 que comparten renglón; row, una fila. Omitido, row.',
        *LinktreeButton.Tier.values,
    ),
    'action': choice(
        'Qué hace. vcard descarga el contacto e install guarda la tarjeta en el teléfono: esas 2 no usan href. Omitida, web.',
        *LinktreeButton.Action.values,
    ),
    'label': text('Texto del botón.', minLength=1, maxLength=80),
    'href': text('A dónde lleva: https://, mailto: o tel:. Vacío, el botón se ve como PENDIENTE.', maxLength=500),
    'icon': text('Ícono, sólo con action=custom. Las demás acciones traen el suyo.', maxLength=40),
    'order': {'type': 'integer', 'minimum': 0, 'description': 'Posición. Omitida, la que tiene en esta lista.'},
    'is_active': flag('false lo guarda sin mostrarlo. Omitido, true.'),
}, ('label',))
_LINKTREE = {
    'handle': text(
        'Nombre en la dirección pública, /lk/@<handle>: de 3 a 30 minúsculas, números, puntos, guiones y guiones bajos, '
        'y empieza con letra o número.', minLength=1, maxLength=32,
    ),
    'name': text('Nombre interno en el Panel.', minLength=1, maxLength=255),
    'kind': choice(
        'personal muestra la foto, el nombre y el cargo; company, el logo y las 2 líneas de la frase. Al crear, personal.',
        *Linktree.Kind.values,
    ),
    'project': number('Id del proyecto al que se asocia; null lo desvincula.', type=['integer', 'null']),
    'display_name': text('Nombre que se ve en la tarjeta personal y en el título de la página.', maxLength=120),
    'role': text('Cargo, debajo del nombre en la tarjeta personal; también va en el contacto.', maxLength=120),
    'bio': text('Presentación breve.'),
    'claim_line_1': text('Primera línea de la frase de una tarjeta company.', maxLength=120),
    'claim_line_2': text('Segunda línea de esa frase, resaltada.', maxLength=120),
    'badge_text': text('Etiqueta de arriba, por ejemplo el nombre de un evento. Vacía, no se muestra.', maxLength=40),
    'footer_tagline': text('Frase del pie. Al crear, si falta, la de ProjectApp; vacía, no se muestra.', maxLength=80),
    'show_brand_header': flag('Muestra el logo de la tarjeta o, si no tiene, la marca ProjectApp. Al crear, true.'),
    'background_color': _color('Fondo'),
    'accent_color': _color('Acento y botones'),
    'text_color': _color('Texto principal'),
    'muted_color': _color('Texto secundario'),
    'button_text_color': _color('Texto del botón principal'),
    'font_family': text(
        'Tipografía de Google Fonts en el tema básico, como Ubuntu. Con una plantilla publicada, la define ella.',
        pattern='^[A-Za-z][A-Za-z0-9 -]{0,99}$',
    ),
    'pwa_enabled': flag('Muestra el bloque para guardar la tarjeta en el teléfono. Al crear, true.'),
    'pwa_title': text('Título de ese bloque.', maxLength=120),
    'pwa_description': text('Texto de ese bloque.', maxLength=200),
    'vcard_first_name': text('Nombre del contacto que descarga el botón vcard. Vacío, se usa display_name.', maxLength=80),
    'vcard_last_name': text('Apellido del contacto.', maxLength=80),
    'vcard_org': text('Organización del contacto; vacía, no va. Al crear, si falta, la marca ProjectApp.', maxLength=120),
    'vcard_email': text('Correo del contacto. Vacío, no va.', maxLength=254),
    'vcard_tel': text('Teléfono del contacto. Vacío, no va.', maxLength=30),
    'vcard_url': text('Sitio web del contacto, con https://. Vacío, no va.', maxLength=200),
    'is_active': flag('false deja de mostrar la página, y sus códigos QR avisan que no está configurada. Al crear, true.'),
    'buttons': {
        'type': 'array', 'items': _BUTTON,
        'description': (
            'Todos los botones, en orden: reemplazan a los anteriores. De los activos, 1 primary, '
            'hasta 1 featured, 2 pair o ninguno, y hasta 6 row.'
        ),
    },
}

CONTENT_BRIDGE_SCHEMAS = {
    'duplicate_blog_post': writes(post_id=_ARTICLE_ID),
    'publish_blog_to_linkedin': writes({
        'lang': choice('Idioma del resumen, el título y la descripción que se publican.', 'es', 'en', default='en'),
    }, post_id=_ARTICLE_ID),
    'upload_blog_cover': writes(required=_FILE, post_id=_ARTICLE_ID),
    'list_portfolio_works': reads(),
    'get_portfolio_work': reads(work_id=_WORK_ID),
    'get_portfolio_template': reads(),
    'create_portfolio_work': writes(_PORTFOLIO_WORK, ('title_es', 'title_en', 'project_url')),
    'create_portfolio_from_json': writes(_PORTFOLIO_JSON, ('title_es', 'title_en', 'content_json_es', 'project_url')),
    'update_portfolio_work': writes(_PORTFOLIO_WORK, work_id=_WORK_ID),
    'duplicate_portfolio_work': writes(work_id=_WORK_ID),
    'delete_portfolio_work': writes(work_id=_WORK_ID),
    'upload_portfolio_cover': writes(required=_FILE, work_id=_WORK_ID),
    'list_qr_cards': reads(),
    'create_qr_card': writes(_QR_CARD, ('name',)),
    'update_qr_card': writes(_QR_CARD, card_id=_CARD_ID),
    'delete_qr_card': writes(card_id=_CARD_ID),
    'list_linktrees': reads(),
    'get_linktree': reads(linktree_id=_LINKTREE_ID),
    'create_linktree': writes(_LINKTREE, ('handle', 'name')),
    'update_linktree': writes(_LINKTREE, linktree_id=_LINKTREE_ID),
    'delete_linktree': writes(linktree_id=_LINKTREE_ID),
    'upload_linktree_logo': writes(required=_FILE, linktree_id=_LINKTREE_ID),
    'remove_linktree_logo': writes(linktree_id=_LINKTREE_ID),
    'upload_linktree_avatar': writes(required=_FILE, linktree_id=_LINKTREE_ID),
}
