"""Immutable revisions for the active requirements discovery guide."""

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone


class RequirementsDiscoveryGuideVersion(models.Model):
    version = models.PositiveIntegerField(unique=True)
    content = models.JSONField()
    author = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name='+')
    credential = models.ForeignKey('content.McpCredential', null=True, on_delete=models.SET_NULL, related_name='+')
    author_label = models.CharField(max_length=255, default='Sistema')
    change_note = models.TextField()
    restored_from = models.ForeignKey('self', null=True, on_delete=models.PROTECT, related_name='+')
    created_at = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        ordering = ['-version']

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError('Las versiones de la guía son inmutables.')
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError('Las versiones de la guía no se eliminan.')


class RequirementsDiscoveryGuide(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    current_version = models.ForeignKey(
        RequirementsDiscoveryGuideVersion, null=True, on_delete=models.PROTECT, related_name='+',
    )

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(id=1), name='requirements_discovery_guide_singleton'),
        ]
