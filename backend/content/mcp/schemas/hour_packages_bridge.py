"""What each tool of the requirement packages takes: the fields that its Panel view reads, and no others."""
from content.mcp.schemas.panel_inputs import asked, choice, money, number, reads, writes
from content.models import HourPackageSettings, Nationality

_PACKAGE_ID = {'description': 'Id del paquete, de list_hour_packages.'}


def _country(description, **limits):
    return choice(f'{description} COL es Colombia; USA, Estados Unidos, y EXT, los demás.', *Nationality.values, **limits)


def _size_price(size):
    return money(f'Valor en COP de un requerimiento {size}, mayor que cero. También cambia en la calculadora.', minimum=0.01)


def _alliance(size):
    return number(
        f'Requerimientos {size} que incluye por mes una alianza de 5 años nueva. Entre los 3 tamaños, al menos uno.', minimum=0,
    )


def _hourly_rate(currency, country):
    return money(
        f'Valor de la hora en {currency} de los paquetes por horas de {country}, los anteriores: si cambia, cambia en todos.',
        minimum=0.01,
    )


HOUR_PACKAGES_BRIDGE_SCHEMAS = {
    'list_hour_packages': reads({'nationality': _country('Sólo los de ese país. Omitido, todos.')}),
    'get_hour_package': reads(package_id=_PACKAGE_ID),
    'delete_hour_package': writes(package_id=_PACKAGE_ID),
    'get_hour_package_settings': reads(),
    'update_hour_package_settings': writes({
        'default_view_mode': choice('Vista con la que abre la pantalla de paquetes.', *HourPackageSettings.ViewMode.values),
        'xs_price_cop': _size_price('XS'),
        's_price_cop': _size_price('S'),
        'm_price_cop': _size_price('M'),
        'usa_multiplier': money('Por cuánto se multiplican esos valores para Estados Unidos; por ejemplo, 1.8.', minimum=0.001),
        'foreign_multiplier': money('Por cuánto se multiplican para los demás países; por ejemplo, 1.4.', minimum=0.001),
        'alliance_xs_count': _alliance('XS'),
        'alliance_s_count': _alliance('S'),
        'alliance_m_count': _alliance('M'),
        'base_rate_col': _hourly_rate('COP', 'Colombia'),
        'base_rate_ext': _hourly_rate('USD', 'los demás países'),
        'base_rate_usa': _hourly_rate('USD', 'Estados Unidos'),
    }),
    'restore_default_hour_packages': writes({
        'nationality': asked(_country('País cuyos paquetes se borran todos y se reemplazan por los iniciales.')),
    }, ('nationality',)),
}
