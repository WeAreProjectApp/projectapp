"""How rows that must always have an owner are deleted with it."""
from django.db import models


def delete_with_owner(collector, field, sub_objs, using):
    """CASCADE without emptying the key first.

    Django empties the key of a dependent row before deleting it. A CHECK that asks for an owner rejects
    that step in MySQL, which looks at every one of them. SQLite waits, so its tests would never fail.
    """
    collector.collect(sub_objs, source=field.remote_field.model, source_attr=field.name,
                      nullable=False, fail_on_restricted=False)


# Whoever asks what follows a row to its end has to look for both.
CASCADES = (models.CASCADE, delete_with_owner)
