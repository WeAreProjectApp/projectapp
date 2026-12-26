"""The readable part of a public link, which is made from the name of the client."""

from django.utils.text import slugify

# A link has no room for a very long name and carries only its beginning. This
# many letters are enough to recognise it: two clients do not share them.
NAME_START = 60


def _names_client(slug, name):
    """Whether a link carries the name of the client, or the beginning of a very long one."""
    if len(name) > NAME_START:
        return f'-{name[:NAME_START]}' in f'-{slug}'
    return f'-{name}-' in f'-{slug}-'


def _already_shared(record):
    """Whether somebody may have the link: it was sent, opened, or taken out of draft by hand."""
    sent_at = getattr(record, 'sent_at', None) or getattr(record, 'initial_sent_at', None)
    unsent = (record.Status.DRAFT, record.Status.EXPIRED)
    return bool(sent_at or record.view_count or record.status not in unsent)


def follow_client_in_link(record, previous_client_id, previous_name):
    """
    Make the link of a proposal or a diagnostic again for the client it was just handed to.

    Its handle comes from the client name, so the next client would open a link
    that names the previous one. It is made again only while it names
    ``previous_name`` and nobody has it yet: a link that left may be in use, and
    any other handle was written on purpose.
    """
    previous = slugify(previous_name or '')
    if record.client_id == previous_client_id or not previous:
        return
    if not _names_client(record.slug, previous) or _already_shared(record):
        return
    # Without a handle, the model writes the one of its client.
    record.slug = ''
    record.save(update_fields=['slug'])
