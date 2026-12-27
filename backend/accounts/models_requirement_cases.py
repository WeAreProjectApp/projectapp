"""The requirements discovery as data: each case, what it says, the data to test it and what was signed.

A version holds exactly what closes when a client approves it: its text and its own test data. The case
keeps what the team may always adjust: its place, its internal notes, its categories and the data it uses.
Only ``accounts.services.requirement_cases`` writes cases and versions.
"""
from django.conf import settings
from django.db import models
from django.db.models import Exists, F, OuterRef, Q
from django.utils import timezone

from accounts.deletion import delete_with_owner
from accounts.models_requirement_categories import RequirementCatalog, RequirementCategory, RequirementSubcategory

CONTENT = ('title', 'description', 'roles', 'workflows', 'expected_result')


class RequirementCase(models.Model):
    """One thing that was agreed on and can be tested. Its code never changes."""

    proposal = models.ForeignKey('content.BusinessProposal', on_delete=models.CASCADE, related_name='requirement_cases')
    code = models.CharField(max_length=100)
    position = models.PositiveIntegerField(help_text='Place in the discovery. Texts and cases share one numbering.')
    module = models.CharField(max_length=300, blank=True, default='')
    priority = models.CharField(max_length=120, blank=True, default='')
    scope = models.TextField(blank=True, default='')
    verification = models.TextField(blank=True, default='')
    internal_notes = models.TextField(blank=True, default='')
    pointed_data = models.ManyToManyField('accounts.RequirementDatum', blank=True, related_name='pointed_by')
    withdrawn_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['position', 'pk']
        constraints = [models.UniqueConstraint(fields=['proposal', 'code'], name='req_case_code')]


class CaseVersionQuerySet(models.QuerySet):
    def current(self):
        """The version in force is the one with the highest number. No mark can be left on the wrong one."""
        newer = self.model.objects.filter(case=OuterRef('case'), number__gt=OuterRef('number'))
        return self.filter(~Exists(newer))

    def closed(self):
        """The ones that the client approved, now or before. Neither their text nor their own data change any more."""
        return self.filter(case__delivery__approved_version__gte=F('number'))

    def update(self, **values):
        # The marks also move with the own data, and the data of a closed one already refuse to change.
        if values.keys() - {'edition', 'changed_at'}:
            _refuse_closed(set(self.values_list('pk', flat=True)))
        # A text moves its marks, whoever writes it.
        if values.keys() & set(CONTENT):
            values = {'edition': F('edition') + 1, 'changed_at': timezone.now(), **values}
        return super().update(**values)


class RequirementCaseVersion(models.Model):
    """What a case says. There is another one only when an approved version is replaced."""

    case = models.ForeignKey(RequirementCase, on_delete=models.CASCADE, related_name='versions')
    number = models.PositiveSmallIntegerField(default=1)
    edition = models.PositiveIntegerField(default=1, help_text='Moves with every change of the text or of its own test data.')
    title = models.CharField(max_length=300)
    description = models.TextField(blank=True, default='')
    # [{name, actions, visibility}]
    roles = models.JSONField(default=list, blank=True)
    # [{trigger, note, steps: [text]}]
    workflows = models.JSONField(default=list, blank=True)
    expected_result = models.TextField(blank=True, default='')
    change_note = models.TextField(blank=True, default='', help_text='Why the approved version was replaced. Only for the team.')
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
                                   related_name='requirement_case_versions')
    created_at = models.DateTimeField(default=timezone.now)
    changed_at = models.DateTimeField(default=timezone.now)

    objects = CaseVersionQuerySet.as_manager()

    class Meta:
        ordering = ['number']
        constraints = [
            models.UniqueConstraint(fields=['case', 'number'], name='req_case_version_number'),
            models.CheckConstraint(condition=Q(number=1) | (Q(number__gt=1) & ~Q(change_note='')), name='req_case_version_note'),
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            saved = type(self).objects.filter(pk=self.pk).values(*CONTENT, 'change_note').first() or {}
            moved = {name for name, value in saved.items() if value != getattr(self, name)}
            if moved:
                _refuse_closed({self.pk})
            if moved & set(CONTENT):
                self.edition, self.changed_at = self.edition + 1, timezone.now()
                if kwargs.get('update_fields') is not None:
                    kwargs['update_fields'] = {*kwargs['update_fields'], 'edition', 'changed_at'}
        super().save(*args, **kwargs)


class RequirementDatumQuerySet(models.QuerySet):
    """The data of a case are part of what the client tests, so no write of them leaves its mark behind."""

    def _moving(self, write):
        versions = set(self.filter(case_version__isnull=False).values_list('case_version_id', flat=True))
        _refuse_closed(versions)
        result = write()
        _mark(versions)
        return result

    def update(self, **values):
        return self._moving(lambda: super(RequirementDatumQuerySet, self).update(**values))

    def delete(self):
        return self._moving(super().delete)

    delete.alters_data = True
    delete.queryset_only = True

    def bulk_create(self, objs, *args, **kwargs):
        # It is read twice, and whoever calls may hand over something that can only be read once.
        objs = list(objs)
        _refuse_closed({row.case_version_id for row in objs} - {None})
        result = super().bulk_create(objs, *args, **kwargs)
        _mark({row.case_version_id for row in result if row.case_version_id})
        return result


def _refuse_closed(versions):
    """The last door. The service refuses it before, with the cases and the reason in words."""
    if versions and RequirementCaseVersion.objects.closed().filter(pk__in=versions).exists():
        raise ValueError('A version of a case that the client approved cannot change.')


def _mark(versions):
    if versions:
        RequirementCaseVersion.objects.filter(pk__in=versions).update(edition=F('edition') + 1, changed_at=timezone.now())


class RequirementDatum(models.Model):
    """One datum to test with, kept once at the highest level that covers every case using it."""

    OWNERS = ('catalog', 'category', 'subcategory', 'case_version')

    catalog = models.ForeignKey(RequirementCatalog, null=True, on_delete=delete_with_owner, related_name='data')
    category = models.ForeignKey(RequirementCategory, null=True, on_delete=delete_with_owner, related_name='data')
    subcategory = models.ForeignKey(RequirementSubcategory, null=True, on_delete=delete_with_owner, related_name='data')
    case_version = models.ForeignKey(RequirementCaseVersion, null=True, on_delete=delete_with_owner, related_name='data')
    group = models.PositiveSmallIntegerField(default=1, help_text='Data that are read together, such as an account and where it is used.')
    position = models.PositiveSmallIntegerField(default=0)
    label = models.CharField(max_length=120, blank=True, default='')
    value = models.TextField(blank=True, default='')
    password_encrypted = models.TextField(blank=True, default='', help_text='Fernet token. No reading returns it.')

    objects = RequirementDatumQuerySet.as_manager()

    class Meta:
        ordering = ['position', 'pk']
        constraints = [models.CheckConstraint(condition=(
            Q(catalog__isnull=False, category__isnull=True, subcategory__isnull=True, case_version__isnull=True)
            | Q(catalog__isnull=True, category__isnull=False, subcategory__isnull=True, case_version__isnull=True)
            | Q(catalog__isnull=True, category__isnull=True, subcategory__isnull=False, case_version__isnull=True)
            | Q(catalog__isnull=True, category__isnull=True, subcategory__isnull=True, case_version__isnull=False)
        ), name='req_datum_one_owner')]

    def save(self, *args, **kwargs):
        _refuse_closed({self.case_version_id} - {None})
        super().save(*args, **kwargs)
        _mark({self.case_version_id} - {None})

    def delete(self, *args, **kwargs):
        version = self.case_version_id
        _refuse_closed({version} - {None})
        result = super().delete(*args, **kwargs)
        _mark({version} - {None})
        return result


class RequirementSection(models.Model):
    """A text of the discovery that is not a case, such as its scope, with the title that opens it."""

    proposal = models.ForeignKey('content.BusinessProposal', on_delete=models.CASCADE, related_name='requirement_sections')
    position = models.PositiveIntegerField()
    level = models.PositiveSmallIntegerField(default=0, help_text='Level of its title. 0 = it has none.')
    title = models.CharField(max_length=500, blank=True, default='')
    body = models.TextField(blank=True, default='')

    class Meta:
        ordering = ['position', 'pk']


class SignedCopyQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise ValueError('A signed copy cannot be edited.')

    def bulk_update(self, objs, fields, **kwargs):
        raise ValueError('A signed copy cannot be edited.')


class RequirementSignedCopy(models.Model):
    """The exact document that was in force when something was signed. It is only inserted, once per text."""

    proposal = models.ForeignKey('content.BusinessProposal', on_delete=models.PROTECT, related_name='requirement_signed_copies')
    signed_at = models.DateTimeField()
    schema_version = models.PositiveSmallIntegerField()
    markdown = models.TextField()
    revision = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = SignedCopyQuerySet.as_manager()

    class Meta:
        ordering = ['signed_at', 'pk']
        constraints = [models.UniqueConstraint(fields=['proposal', 'revision'], name='req_signed_copy_text')]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValueError('A signed copy cannot be edited.')
        super().save(*args, **{**kwargs, 'force_insert': True})
