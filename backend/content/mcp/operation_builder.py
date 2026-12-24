"""Build a named MCP adapter over an existing Panel endpoint."""
from content.mcp.panel_bridge import panel_operation


def _op(
    name,
    description,
    route,
    method='GET',
    path=(),
    risk='read',
    confirm=False,
    assets=None,
    payload_schema=None,
    query_schema=None,
    envelope_aliases=True,
    durable=False,
    path_schemas=None,
):
    return panel_operation(
        name,
        description,
        route,
        method=method,
        path_params=path,
        risk=risk,
        requires_confirmation=confirm,
        confirmation_message=description,
        asset_fields=assets,
        payload_schema=payload_schema,
        query_schema=query_schema,
        envelope_aliases=envelope_aliases,
        durable=durable,
        path_schemas=path_schemas,
    )
