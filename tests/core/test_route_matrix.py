"""Authorization safety net: every route answers an anonymous caller with 401, 403 or 404, unless it is public
on purpose. The allowlist below is the complete list of public endpoints. A new public endpoint is added here
consciously; a new endpoint that forgot its authorization fails this test."""

import re

import pytest
from yont_io.admin_operations import MODULES, PATH_MODULE, SHARED, UNGATED, check_connection
from yont_io.main import app

ANONYMOUS_OK = {
    # health and discovery
    ("GET", "/health/live"),
    ("GET", "/health/ready"),
    ("GET", "/health/hydro-monitor"),
    ("GET", "/health/cfb-monitor"),
    ("GET", "/api/v1/openapi.json"),
    # sign-in surface
    ("GET", "/api/v1/session/providers"),
    ("POST", "/api/v1/session/email/start"),
    ("POST", "/api/v1/session/email/verify"),
    ("GET", "/api/v1/session/google"),
    ("GET", "/api/v1/session/google/callback"),
    ("POST", "/api/v1/session/login"),
    ("POST", "/api/v1/session/dev"),
    ("POST", "/api/v1/session/logout"),
    # The public demo form mails the team. Trial admission and all model operations require sign-in.
    ("POST", "/api/v1/santralpilot/demo-requests"),
    # artifact viewer: authorized by a short-lived ticket in the path
    ("GET", "/artifact-view/{ticket}"),
    # forge webhook: authorized by an HMAC signature header
    ("POST", "/api/v1/integrations/forgejo"),
    # the single page application and its static files
    ("GET", "/{path}"),
}
SKIPPED = {"HEAD", "OPTIONS"}
FAILING = {401, 403, 404}


def routes():
    """(method, path template, path convertors) of every route, including lazily included routers."""
    found = []
    for route in app.routes:
        contexts = route.effective_route_contexts() if hasattr(route, "effective_route_contexts") else [route]
        for context in contexts:
            path = getattr(context, "path_format", None) or getattr(context, "path", None)
            methods = getattr(context, "methods", None) or set()
            convertors = getattr(context, "param_convertors", None) or {}
            for method in sorted(methods - SKIPPED):
                found.append((method, path, convertors))
    return found


def fill(path, convertors):
    def value(match):
        name = match.group(1)
        kind = type(convertors.get(name)).__name__
        return "1" if kind == "IntegerConvertor" else "x" if kind == "PathConvertor" else (
            "00000000-0000-4000-8000-000000000000"
        )

    return re.sub(r"\{([a-z_]+)(?::[a-z]+)?\}", value, path)


def test_the_route_inventory_is_complete():
    found = routes()
    assert len(found) > 150, "route discovery broke: the matrix would silently check nothing"
    assert {"/api/v1/session/presence", "/api/v1/admin/users", "/health/ready"} <= {p for _, p, _ in found}
    assert not [r for r in ANONYMOUS_OK if (r[0], r[1]) not in {(m, p) for m, p, _ in found}], (
        "an allowlisted endpoint no longer exists: remove it from the allowlist"
    )


def test_anonymous_requests_are_refused_everywhere_except_the_public_allowlist(installation):
    leaks = []
    for method, path, convertors in routes():
        if (method, path) in ANONYMOUS_OK:
            continue
        response = installation.request(method, fill(path, convertors))
        if response.status_code not in FAILING:
            leaks.append(f"{method} {path} -> {response.status_code}")
    assert not leaks, "anonymous callers got through (or errored): " + "; ".join(leaks)


class Probe:
    """The one answer check_connection needs from the database: no module is switched off."""

    def execute(self, *args):
        return self

    def fetchone(self):
        return None


class Request:
    def __init__(self, path):
        self.url = type("Url", (), {"path": path})()
        self.headers = {}


@pytest.mark.parametrize("prefix", sorted({p.split("/")[3] for _, p, _ in routes() if p.startswith("/api/v1/")}))
def test_every_served_api_area_is_classified(prefix):
    # Fail-closed: an area outside MODULES, PATH_MODULE, SHARED and UNGATED is refused with 404.
    check_connection(Probe(), Request("/api/v1/" + prefix), "hes-a", {"operator"})


def test_an_unclassified_api_area_is_refused():
    from fastapi import HTTPException

    assert "brand-new-area" not in {*MODULES, *PATH_MODULE, *SHARED, *UNGATED, "ai"}
    with pytest.raises(HTTPException) as refused:
        check_connection(Probe(), Request("/api/v1/brand-new-area/list"), "hes-a", {"admin"})
    assert refused.value.status_code == 404
