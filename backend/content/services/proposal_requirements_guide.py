"""Active bilingual guide, with revision-bound changes and read-only defaults."""

import json
from copy import deepcopy
from datetime import datetime, timezone
from functools import lru_cache
from hashlib import sha256
from pathlib import Path

from django.db import transaction
from rest_framework.exceptions import PermissionDenied

from content.models import RequirementsDiscoveryGuide, RequirementsDiscoveryGuideVersion
from content.services import proposal_requirements_grammar as grammar

LANGUAGES = ('es', 'en')
DEFAULT_DATE = datetime(2026, 12, 15, tzinfo=timezone.utc)
PROMPTS_PATH = Path(__file__).resolve().parents[3] / 'contracts' / 'proposal-editor-prompts.json'
LOCALIZED_FIELDS = ('prompt', 'template')
MAX_GUIDE_TEXT = 200_000


class GuideError(Exception):
    def __init__(self, message, *, code='VALIDATION_ERROR', details=None):
        super().__init__(message)
        self.code = code
        self.details = details or {}


@lru_cache(maxsize=1)
def _prompts():
    return {key: '\n'.join(lines) for key, lines in json.loads(PROMPTS_PATH.read_text(encoding='utf-8')).items()}


def editor_prompt(document):
    return _prompts()[document]


@lru_cache(maxsize=1)
def _defaults():
    syntax = grammar.DEFAULT_GRAMMAR
    return {
        'prompt': {lang: editor_prompt(f'requirements_discovery_{lang}') for lang in LANGUAGES},
        'template': {lang: grammar.markup_template(syntax, lang) for lang in LANGUAGES},
        'schema': grammar.schema_for(syntax),
    }


def _default_version():
    return RequirementsDiscoveryGuideVersion(
        version=1, content=_defaults(), author_label='Sistema', created_at=DEFAULT_DATE,
        change_note='Guía inicial del levantamiento.',
    )


def _current():
    guide = RequirementsDiscoveryGuide.objects.select_related('current_version').filter(pk=1).first()
    return guide.current_version if guide and guide.current_version else _default_version()


def _etag(revision):
    content = json.dumps(revision.content, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    return sha256(f'{revision.version}\0{content}'.encode()).hexdigest()


def _metadata(revision):
    return {
        'version': revision.version, 'version_id': revision.version, 'etag': _etag(revision),
        'updated_at': revision.created_at.isoformat(), 'change_note': revision.change_note,
        'author': revision.author_label,
        'restored_from_version_id': revision.restored_from.version if revision.restored_from_id else None,
    }


def language(lang):
    if lang not in LANGUAGES:
        raise GuideError('Usa es o en.', code='INVALID_LANGUAGE', details={'path': 'lang'})
    return lang


def read_guide(lang='es'):
    lang = language(lang)
    revision = _current()
    current = revision.content
    return {
        **_metadata(revision), 'lang': lang, 'schema_version': 2 if 'categories' in current['schema'][grammar.GRAMMAR_KEY]['labels'] else grammar.SCHEMA_VERSION,
        'prompt': current['prompt'][lang], 'template': current['template'][lang],
        'schema': deepcopy(current['schema']),
        'grammar': deepcopy(current['schema'][grammar.GRAMMAR_KEY]),
        'grammar_rules': grammar.grammar_rules(lang),
    }


def current_grammar():
    return _current().content['schema'][grammar.GRAMMAR_KEY]


def _admin(actor):
    if actor is None or not actor.is_active or not actor.is_staff:
        raise PermissionDenied('Administrar la guía requiere un administrador.')


def list_versions(actor, *, offset=0, limit=20, include_content=False):
    _admin(actor)
    if type(offset) is not int or offset < 0 or type(limit) is not int or not 1 <= limit <= 50 or type(include_content) is not bool:
        raise GuideError('Usa offset >= 0, limit entre 1 y 50 e include_content booleano.')
    queryset = RequirementsDiscoveryGuideVersion.objects.select_related('restored_from')
    total = queryset.count()
    rows = list(queryset[offset:offset + limit]) if total else ([] if offset else [_default_version()])
    return {
        'total': total or 1,
        'versions': [
            {**_metadata(row), **({'content': deepcopy(row.content)} if include_content else {})}
            for row in rows
        ],
    }


def _match(arguments, current):
    expected = arguments.get('if_match')
    if not isinstance(expected, str) or not expected.strip():
        raise GuideError('Incluye el ETag vigente en if_match.', details={'path': 'if_match'})
    expected = expected.strip()
    if expected.startswith('"') and expected.endswith('"'):
        expected = expected[1:-1]
    if expected != _etag(current):
        raise GuideError('La guía cambió. Consulta el ETag vigente.', code='STALE_VERSION',
                         details={'current_etag': _etag(current)})
    note = arguments.get('change_note')
    if not isinstance(note, str) or not 1 <= len(note.strip()) <= 4000:
        raise GuideError('Escribe una nota de cambio de hasta 4000 caracteres.', details={'path': 'change_note'})
    return note.strip()


def _localized(value, lang):
    entries = {lang: value} if isinstance(value, str) else value
    if not isinstance(entries, dict) or not entries or set(entries) - set(LANGUAGES):
        raise GuideError('Usa texto para lang o un objeto con es y en.')
    if any(not isinstance(text, str) or not text.strip() or len(text) > MAX_GUIDE_TEXT or '\x00' in text for text in entries.values()):
        raise GuideError('Usa texto UTF-8 no vacío en cada idioma.')
    try:
        for text in entries.values():
            text.encode('utf-8')
    except UnicodeEncodeError as exc:
        raise GuideError('Usa texto UTF-8 no vacío en cada idioma.') from exc
    return entries


def _validate_templates(content):
    syntax = content['schema'][grammar.GRAMMAR_KEY]
    for lang in LANGUAGES:
        markdown = content['template'][lang]
        report = grammar.diagnose(markdown, syntax, lang=lang)
        if not report['valid'] or not {'role', 'workflow'} <= grammar.template_examples(markdown, syntax):
            raise GuideError(f'La plantilla {lang} requiere un ejemplo válido de rol y otro de flujo.',
                             details={'lang': lang, **report})


def _candidate(arguments, current, *, restore):
    note = _match(arguments, current)
    if restore:
        if set(arguments) - {'if_match', 'change_note', 'version_id'}:
            raise GuideError('Hay argumentos desconocidos para restaurar la guía.')
        version = arguments.get('version_id')
        if type(version) is not int or version < 1:
            raise GuideError('Usa un identificador de versión positivo.', details={'path': 'version_id'})
        try:
            previous = RequirementsDiscoveryGuideVersion.objects.get(version=version)
        except RequirementsDiscoveryGuideVersion.DoesNotExist as exc:
            if version != 1:
                raise GuideError('La versión de guía no existe.', code='NOT_FOUND') from exc
            previous = _default_version()
        return note, previous.content, previous
    fields = set(arguments) & {'prompt', 'template', 'schema'}
    if not fields or set(arguments) - fields - {'if_match', 'change_note', 'lang'}:
        raise GuideError('Incluye prompt, schema o template junto con if_match y change_note.')
    lang = language(arguments.get('lang', 'es'))
    content = deepcopy(current.content)
    for field in LOCALIZED_FIELDS:
        if field in fields:
            content[field].update(_localized(arguments[field], lang))
    if 'schema' in fields:
        try:
            syntax = grammar.grammar_from_schema(arguments['schema'], current.content['schema'])
        except ValueError as exc:
            raise GuideError(str(exc), details={'path': 'schema'}) from exc
        content['schema'] = grammar.schema_for(syntax)
    _validate_templates(content)
    return note, content, None


def resource_etags(_arguments=None):
    return {'requirements_discovery_guide': _etag(_current())}


def preview(arguments, *, actor, restore=False):
    _admin(actor)
    current = _current()
    note, content, restored = _candidate(arguments, current, restore=restore)
    return {
        'current': _metadata(current), 'change_note': note,
        'changed': [field for field in content if content[field] != current.content[field]],
        'restore_version_id': restored.version if restored else None,
    }


@transaction.atomic
def apply(arguments, *, actor, credential=None, restore=False):
    _admin(actor)
    guide, _ = RequirementsDiscoveryGuide.objects.get_or_create(pk=1)
    guide = RequirementsDiscoveryGuide.objects.select_for_update().get(pk=guide.pk)
    current = guide.current_version or _default_version()
    note, content, restored = _candidate(arguments, current, restore=restore)
    if content == current.content and restored is None:
        return {'applied': True, 'changed': False, **_metadata(current)}
    if current.pk is None:
        current.save(force_insert=True)
        if restored is not None and restored.pk is None:
            restored = current
    revision = RequirementsDiscoveryGuideVersion.objects.create(
        version=current.version + 1, content=content, change_note=note, author=actor,
        credential=credential, author_label=actor.get_username(), restored_from=restored,
    )
    guide.current_version = revision
    guide.save(update_fields=['current_version'])
    return {'applied': True, 'changed': True, **_metadata(revision)}
