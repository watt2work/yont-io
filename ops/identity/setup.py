"""Create a private Keycloak test realm and independent yont.io identity installation."""

import json
import os
import secrets
import shlex
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import psycopg
from psycopg import sql

base = Path("ops/.local/identity")
base.mkdir(mode=0o700, parents=True, exist_ok=True)
target = base / "auth.env"
if target.exists():
    raise SystemExit("Identity profile already configured.")
issuer = os.environ.get("YONT_IO_IDENTITY_ISSUER", "https://localhost:59443/realms/yont_io")
app = os.environ.get("YONT_IO_IDENTITY_ORIGIN", "https://localhost:59444")
secret, password = secrets.token_hex(32), secrets.token_hex(18)
realm = {
    "realm": "yont_io",
    "enabled": True,
    "sslRequired": "all",
    "registrationAllowed": False,
    "roles": {"realm": [{"name": "fde"}]},
    "clients": [
        {
            "clientId": "yont-io-portal",
            "enabled": True,
            "protocol": "openid-connect",
            "secret": secret,
            "publicClient": False,
            "standardFlowEnabled": True,
            "directAccessGrantsEnabled": False,
            "redirectUris": [app + "/api/v1/session/callback"],
            "webOrigins": [app],
            "attributes": {"pkce.code.challenge.method": "S256"},
            "protocolMappers": [
                {
                    "name": "yont-io-roles",
                    "protocol": "openid-connect",
                    "protocolMapper": "oidc-usermodel-realm-role-mapper",
                    "config": {
                        "claim.name": "yont_io_roles",
                        "jsonType.label": "String",
                        "multivalued": "true",
                        "id.token.claim": "true",
                        "access.token.claim": "true",
                    },
                },
                {
                    "name": "yont-io-sites",
                    "protocol": "openid-connect",
                    "protocolMapper": "oidc-usermodel-attribute-mapper",
                    "config": {
                        "user.attribute": "sites",
                        "claim.name": "yont_io_sites",
                        "jsonType.label": "String",
                        "multivalued": "true",
                        "id.token.claim": "true",
                        "access.token.claim": "true",
                    },
                },
            ],
        }
    ],
    "users": [
        {
            "username": "pilot-fde",
            "enabled": True,
            "emailVerified": True,
            "email": "fde@example.invalid",
            "firstName": "Pilot",
            "lastName": "Engineer",
            "attributes": {"sites": ["hes-a"]},
            "realmRoles": ["fde"],
            "credentials": [{"type": "password", "value": password, "temporary": False}],
        }
    ],
}
realmfile = base / "realm.json"
realmfile.write_text(json.dumps(realm))
# The enclosing 0700 directory restricts host access. Keycloak's non-root uid reads the file mount.
realmfile.chmod(0o444)
env = {
    "YONT_IO_MODE": "oidc",
    "YONT_IO_INSTANCE_ID": "oidc-drill",
    "YONT_IO_ENTERPRISE": "yont.io OIDC drill",
    "YONT_IO_SEED": "0",
    "YONT_IO_SITE_ID": "hes-a",
    "YONT_IO_PUBLIC_ORIGIN": app,
    "YONT_IO_OIDC_ISSUER": issuer,
    "YONT_IO_OIDC_CLIENT_ID": "yont-io-portal",
    "YONT_IO_OIDC_CLIENT_SECRET": secret,
    "YONT_IO_SESSION_SECRET": secrets.token_hex(32),
    "SSL_CERT_FILE": str(Path(os.environ["EDGE_PKI"]).resolve() / "ca.crt"),
    "OIDC_DRILL_USER": "pilot-fde",
    "OIDC_DRILL_PASSWORD": password,
}
suffix = secrets.token_hex(5)
for k in ["YONT_IO_DATABASE_URL", "YONT_IO_JOURNAL_URL"]:
    dsn = os.environ[k]
    name = "oidc_" + suffix
    with psycopg.connect(dsn, autocommit=True) as db:
        db.execute(sql.SQL("CREATE DATABASE {} TEMPLATE template0").format(sql.Identifier(name)))
    u = urlsplit(dsn)
    env[k] = urlunsplit((u.scheme, u.netloc, "/" + name, "", ""))
with os.fdopen(os.open(target, os.O_WRONLY | os.O_EXCL | os.O_CREAT, 0o600), "w") as f:
    for k, v in env.items():
        f.write(f"export {k}={shlex.quote(v)}\n")
