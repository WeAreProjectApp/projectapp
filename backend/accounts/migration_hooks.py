"""What has to happen every time that ``migrate`` ends, whether or not it had something to apply."""
import logging
import sys

from django.db import DEFAULT_DB_ALIAS, connections

logger = logging.getLogger(__name__)
HOW = ('  Para verlas: manage.py requirement_cases check --texts\n'
       '  Para decidir cuál se queda: manage.py requirement_cases keep --form previous|cases --proposal N (o --catalog N)\n'
       '  La primera vez sólo enseña lo que se borraría.')


def bring_discoveries(sender, using=DEFAULT_DB_ALIAS, plan=None, verbosity=1, stdout=None, **kwargs):
    """Turn into cases whatever the previous version wrote while it was installed again.

    A deployment can go back by itself, and then somebody writes with the previous version. Nobody has to remember
    it: the next ``migrate`` brings it. If both versions wrote on the same discovery, neither is touched and the
    deployment goes on, but it says so here, in the log of the server and, until somebody decides, in the data
    integrity of the panel and in the discovery itself.
    """
    # ``flush`` sends the same signal without a plan. With migrations still to apply, the tables are not the ones of this code.
    if plan is None or using != DEFAULT_DB_ALIAS:
        return
    try:
        from accounts.services.requirement_conversion import catch_up
        done, stuck = catch_up() if _up_to_date(using) else ([], [])
    except Exception:  # noqa: BLE001 — a deployment never falls because of this step.
        logger.exception('The requirement discoveries could not be looked at after migrating')
        sys.stderr.write('Levantamientos: no se pudo mirar si la versión anterior escribió algo. El registro del servidor dice por qué.\n')
        return
    if done and verbosity and stdout:
        stdout.write(f"Levantamientos: lo que escribió la versión anterior ya está en sus casos ({', '.join(done)}).")
    if stuck:
        logger.error('Requirement discoveries that need a decision: %s', ' | '.join(stuck))
        sys.stderr.write('\n'.join(['ATENCIÓN · Levantamientos que esperan una decisión:', *(f'  {row}' for row in stuck), HOW, '']))


def _up_to_date(using):
    from django.db.migrations.executor import MigrationExecutor
    executor = MigrationExecutor(connections[using])
    return not executor.migration_plan(executor.loader.graph.leaf_nodes())
