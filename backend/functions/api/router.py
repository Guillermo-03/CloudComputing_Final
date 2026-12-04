"""Route table for the api Lambda, keyed by API Gateway routeKey ("METHOD /path/{param}").

If the integration uses a catch-all route ($default), the method and path are matched
against the same table instead.
"""

from __future__ import annotations

import re
from collections.abc import Callable

from . import routes

Handler = Callable[..., dict]

ROUTES: dict[str, Handler] = {
    "GET /items": routes.list_items,
    "POST /items": routes.create_item,
    "GET /items/{id}": routes.get_item,
    "PATCH /items/{id}": routes.update_item,
    "DELETE /items/{id}": routes.delete_item,
    "POST /uploads": routes.create_upload,
    "GET /outfits": routes.list_outfits,
    "PATCH /outfits/{id}": routes.update_outfit,
    "POST /events": routes.create_event,
}


def _pattern(route_key: str) -> tuple[str, re.Pattern[str]]:
    method, path = route_key.split(" ", 1)
    regex = re.sub(r"\\\{(\w+)\\\}", r"(?P<\1>[^/]+)", re.escape(path))
    return method, re.compile("^" + regex + "/?$")


_PATTERNS = [(key, *_pattern(key)) for key in ROUTES]


def match(route_key: str, method: str, path: str) -> tuple[Handler | None, dict[str, str]]:
    """Return (handler, path_params). Looks up ROUTES at call time so tests can patch it."""
    if route_key in ROUTES:
        return ROUTES[route_key], {}
    if route_key not in ("", "$default"):
        return None, {}
    for key, m, regex in _PATTERNS:
        found = regex.match(path)
        if m == method and found:
            return ROUTES[key], found.groupdict()
    return None, {}
