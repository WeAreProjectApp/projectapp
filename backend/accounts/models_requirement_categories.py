"""Classification is independent of signed content and delivery versions."""
from django.conf import settings
from django.db import models
from django.db.models import Q

from accounts.deletion import delete_with_owner
from accounts.retention import RetainedProjectModel


class RequirementCatalog(RetainedProjectModel):
    project = models.OneToOneField('accounts.Project', on_delete=models.PROTECT, null=True)
    proposal = models.OneToOneField('content.BusinessProposal', on_delete=delete_with_owner, null=True)
    revision = models.PositiveBigIntegerField(default=0)

    class Meta:
        constraints = [models.CheckConstraint(
            condition=(
                Q(project__isnull=False, proposal__isnull=True, retention_context__isnull=True)
                | Q(project__isnull=True, proposal__isnull=False, retention_context__isnull=True)
                | Q(project__isnull=True, proposal__isnull=True, retention_context__isnull=False)
            ),
            name='req_catalog_one_owner',
        )]


class CatalogEntry(models.Model):
    key = models.SlugField(max_length=80)
    name = models.CharField(max_length=120)
    name_es = models.CharField(max_length=120, blank=True, default='')
    name_en = models.CharField(max_length=120, blank=True, default='')
    description = models.TextField(blank=True, default='')
    aliases = models.JSONField(default=list, blank=True)
    order = models.PositiveIntegerField(default=0)
    archived = models.BooleanField(default=False)

    class Meta:
        abstract = True
        ordering = ['order', 'pk']


class RequirementCategory(CatalogEntry):
    catalog = models.ForeignKey(RequirementCatalog, on_delete=models.CASCADE, related_name='categories')
    selection = models.CharField(max_length=8, default='multiple', choices=[('single', 'Una'), ('multiple', 'Varias')])
    required = models.BooleanField(default=False)
    client_visible = models.BooleanField(default=True)
    derive_from = models.CharField(max_length=16, blank=True, default='', choices=[
        ('role_labels', 'Roles'), ('module_labels', 'Módulos'), ('scope_items', 'Ítems de alcance'),
    ])

    class Meta(CatalogEntry.Meta):
        constraints = [models.UniqueConstraint(fields=['catalog', 'key'], name='req_category_key')]


class RequirementSubcategory(CatalogEntry):
    category = models.ForeignKey(RequirementCategory, on_delete=models.CASCADE, related_name='subcategories')

    class Meta(CatalogEntry.Meta):
        constraints = [models.UniqueConstraint(fields=['category', 'key'], name='req_subcategory_key')]


class RequirementTestData(models.Model):
    """How test data were kept before each datum had its own row, in ``RequirementDatum``.

    Nothing reads it. It stays as it was when the discovery became data so that
    ``requirement_cases restore`` can go back, and leaves with that possibility.
    """

    catalog = models.OneToOneField(RequirementCatalog, null=True, on_delete=delete_with_owner, related_name='test_data')
    category = models.OneToOneField(RequirementCategory, null=True, on_delete=delete_with_owner, related_name='test_data')
    subcategory = models.OneToOneField(RequirementSubcategory, null=True, on_delete=delete_with_owner, related_name='test_data')
    proposal = models.ForeignKey('content.BusinessProposal', null=True, on_delete=delete_with_owner)
    req_id = models.CharField(max_length=100, blank=True, default='')
    # [{id, group, label, value, password_encrypted?}]. A password is always a Fernet token.
    entries = models.JSONField(default=list)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=(
                Q(catalog__isnull=False, category__isnull=True, subcategory__isnull=True, proposal__isnull=True, req_id='')
                | Q(catalog__isnull=True, category__isnull=False, subcategory__isnull=True, proposal__isnull=True, req_id='')
                | Q(catalog__isnull=True, category__isnull=True, subcategory__isnull=False, proposal__isnull=True, req_id='')
                | (Q(catalog__isnull=True, category__isnull=True, subcategory__isnull=True, proposal__isnull=False)
                   & ~Q(req_id=''))
            ), name='req_test_data_one_target'),
            models.UniqueConstraint(fields=['proposal', 'req_id'], name='req_test_data_case'),
        ]


class RequirementAssignment(models.Model):
    """In which subcategory a case is, or a guide that was written by hand.

    ``proposal`` and ``req_id`` named the case before it had its own row. They only serve to go back.
    """

    case = models.ForeignKey('accounts.RequirementCase', null=True, on_delete=delete_with_owner, related_name='assignments')
    proposal = models.ForeignKey('content.BusinessProposal', null=True, on_delete=delete_with_owner)
    req_id = models.CharField(max_length=100, blank=True, default='')
    delivery_requirement = models.ForeignKey('accounts.Requirement', null=True, on_delete=delete_with_owner)
    subcategory = models.ForeignKey(RequirementSubcategory, on_delete=models.RESTRICT, related_name='assignments')
    source = models.CharField(max_length=12, choices=[(s, s) for s in ('manual', 'markdown', 'derived', 'import')])
    author = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=(
                (Q(delivery_requirement__isnull=True) & (
                    Q(case__isnull=False, proposal__isnull=True, req_id='')
                    | (Q(proposal__isnull=False) & ~Q(req_id=''))))
                | Q(delivery_requirement__isnull=False, case__isnull=True, proposal__isnull=True, req_id='')
            ), name='req_assignment_one_target'),
            models.UniqueConstraint(fields=['case', 'subcategory'], name='req_assignment_case'),
            models.UniqueConstraint(fields=['proposal', 'req_id', 'subcategory'], name='req_assignment_discovery'),
            models.UniqueConstraint(fields=['delivery_requirement', 'subcategory'], name='req_assignment_delivery'),
        ]


class RequirementCategoryEvent(models.Model):
    catalog = models.ForeignKey(RequirementCatalog, on_delete=models.CASCADE, related_name='events')
    author = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)
    action = models.CharField(max_length=32)
    detail = models.JSONField()


class RequirementCategoryRequest(models.Model):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    request_id = models.CharField(max_length=100)
    digest = models.CharField(max_length=64)
    result = models.JSONField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=['actor', 'request_id'], name='req_category_request')]


class DiscoveryReference(models.Model):
    requirement = models.OneToOneField('accounts.Requirement', on_delete=models.CASCADE)
    proposal = models.ForeignKey('content.BusinessProposal', on_delete=models.PROTECT)
    req_id = models.CharField(max_length=100)
    revision = models.CharField(max_length=64)
