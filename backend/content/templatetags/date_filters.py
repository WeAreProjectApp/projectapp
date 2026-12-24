from django import template

from content.utils import format_bogota_date, format_bogota_datetime, today_bogota

register = template.Library()


@register.simple_tag
def bogota_year():
    """The current year in Bogotá, for the notice at the foot of the emails.

    ``{% now "Y" %}`` would follow the active time zone, which is UTC. It is text
    because Django does not convert it inside ``{% autoescape off %}``.
    """
    return str(today_bogota().year)


@register.filter
def bogota_date(value):
    """Format a datetime as 'Jue, 16 jul 2026' in Bogotá timezone."""
    return format_bogota_date(value)


@register.filter
def bogota_datetime(value):
    """Format a datetime as 'Lun, 3 ago 2026, 15:20' in Bogotá timezone."""
    return format_bogota_datetime(value)
