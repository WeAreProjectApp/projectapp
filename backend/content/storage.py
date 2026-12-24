"""Storage backends for content that must never be served from ``MEDIA_URL``."""

from django.core.files.storage import storages
from django.db.models.fields.files import FieldFile, ImageFieldFile

PRIVATE_DOCUMENT_PREFIX = 'private/'


def get_private_storage():
    """Resolve the private storage alias lazily for model ``FileField`` use."""

    return storages['private']


def is_private_document(name):
    """Tell whether a stored name belongs to the private document namespace."""
    return str(name or '').startswith(PRIVATE_DOCUMENT_PREFIX)


class _PrivateDocumentMixin:
    """
    Save every new file in private storage and read each one where it already is.

    The stored name decides: a name under ``PRIVATE_DOCUMENT_PREFIX`` is private
    and has no URL. Historical names keep the storage declared by their field,
    so no file is moved. ``upload_to`` must start with the private prefix.
    """

    @property
    def storage(self):
        return get_private_storage() if is_private_document(self.name) else self.field.storage

    @storage.setter
    def storage(self, value):
        """Ignore the assignment made by ``FieldFile.__init__``: the name decides."""

    @property
    def url(self):
        # Admin form widgets inspect this property; a private file has no URL.
        return None if is_private_document(self.name) else super().url

    def save(self, name, content, save=True):
        name = self.field.generate_filename(self.instance, name)
        self.name = get_private_storage().save(name, content, max_length=self.field.max_length)
        setattr(self.instance, self.field.attname, self.name)
        self._committed = True
        if save:
            self.instance.save()

    save.alters_data = True


class PrivateDocumentFile(_PrivateDocumentMixin, FieldFile):
    """``attr_class`` for a ``FileField`` whose new files are private."""


class PrivateDocumentImage(_PrivateDocumentMixin, ImageFieldFile):
    """``attr_class`` for an ``ImageField`` whose new files are private."""


def stored_document_file(model, field_name, name):
    """Bind a stored name to its field, for names kept outside a live row."""
    field = model._meta.get_field(field_name)
    return field.attr_class(None, field, name)
