"""Per-installation settings. Importing the module does not start services."""

import json
import os
import re
from dataclasses import dataclass, field
from importlib.util import find_spec
from pathlib import Path
from urllib.parse import urlsplit

LOOPBACK = frozenset({"localhost", "127.0.0.1", "::1"})


def env(name, default=""):
    """A setting; an unset or empty variable (compose passes `${VAR:-}`) means the default."""
    return os.environ.get("YONT_IO_" + name) or default


def env_int(name, default, minimum=0):
    """An integer setting; a malformed or too small value fails with the variable name, not a bare ValueError."""
    raw = env(name, str(default)).strip()
    try:
        value = int(raw)
    except ValueError:
        raise ValueError(f"YONT_IO_{name} must be an integer.") from None
    if value < minimum:
        raise ValueError(f"YONT_IO_{name} must be at least {minimum}.")
    return value


def env_list(name, default=""):
    return [item.strip() for item in env(name, default).split(",") if item.strip()]


def env_map(name):
    """A JSON object of strings (`YONT_IO_PLATFORM_SITES`, `YONT_IO_PLATFORM_PEERS`); empty means no entries."""
    raw = env(name).strip()
    if not raw:
        return {}
    try:
        value = json.loads(raw)
    except ValueError:
        raise ValueError(f"YONT_IO_{name} must be a JSON object.") from None
    if not isinstance(value, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in value.items()):
        raise ValueError(f"YONT_IO_{name} must be a JSON object of strings.")
    return value


HAS_REPLAY = find_spec("yont_io.demo_seed") is not None


@dataclass
class Settings:
    database_url: str = field(default_factory=lambda: env("DATABASE_URL"), repr=False)
    sp_mac_verifier: str = field(default_factory=lambda: env("SP_MAC_VERIFIER"))
    sp_gpu_verifier: str = field(default_factory=lambda: env("SP_GPU_VERIFIER"))
    demo_recipient: str = field(default_factory=lambda: env("DEMO_RECIPIENT"))
    journal_url: str = field(default_factory=lambda: env("JOURNAL_URL"), repr=False)
    usage_redis_url: str = field(default_factory=lambda: env("USAGE_REDIS_URL"), repr=False)
    mode: str = field(default_factory=lambda: env("MODE", "oidc"))
    enterprise: str = field(default_factory=lambda: env("ENTERPRISE", "yont.io"))
    site_id: str = field(default_factory=lambda: env("SITE_ID", "local"))
    instance_id: str = field(default_factory=lambda: env("INSTANCE_ID"))
    platform_sites: dict[str, str] = field(default_factory=lambda: env_map("PLATFORM_SITES"))
    platform_peers: dict[str, str] = field(default_factory=lambda: env_map("PLATFORM_PEERS"))
    legacy_site_target: str = field(default_factory=lambda: env("LEGACY_SITE_TARGET"))
    identity_url: str = field(default_factory=lambda: env("PLATFORM_IDENTITY_URL"), repr=False)
    platform_instance: str = field(default_factory=lambda: env("PLATFORM_INSTANCE"))
    session_secret: str = field(default_factory=lambda: env("SESSION_SECRET"), repr=False)
    proxy_token: str = field(default_factory=lambda: env("PROXY_TOKEN"), repr=False)
    pilot_password: str = field(default_factory=lambda: env("PILOT_PASSWORD"), repr=False)
    engineer_password: str = field(default_factory=lambda: env("ENGINEER_PASSWORD"), repr=False)
    oidc_issuer: str = field(default_factory=lambda: env("OIDC_ISSUER").rstrip("/"))
    oidc_client_id: str = field(default_factory=lambda: env("OIDC_CLIENT_ID"))
    oidc_secret: str = field(default_factory=lambda: env("OIDC_CLIENT_SECRET"), repr=False)
    public_origin: str = field(
        default_factory=lambda: env("PUBLIC_ORIGIN", "http://127.0.0.1:8000").rstrip("/")
    )
    # Explicit opt-in: the one HTTPS origin a pilot may be served from (a hosted synthetic demo).
    pilot_public_origin: str = field(default_factory=lambda: env("PILOT_PUBLIC_ORIGIN").rstrip("/"))
    # Additional HTTPS origins that serve this same deployment (no redirect). Listing an origin here is its
    # explicit opt-in: it is accepted for Origin checks and, when the primary origin is an opted-in HTTPS
    # pilot, for pilot login. Comma separated; blanks and repeats of the primary origin are ignored.
    extra_public_origins: list[str] = field(
        default_factory=lambda: [o.strip().rstrip("/") for o in env("EXTRA_PUBLIC_ORIGINS").split(",") if o.strip()]
    )
    artifact_origin: str = field(default_factory=lambda: env("ARTIFACT_ORIGIN").rstrip("/"))
    package_file: str = field(default_factory=lambda: env("PACKAGE_FILE"))
    # Local development only: lets POST /session/dev open a passwordless session. validate() locks it to http loopback.
    dev_login: bool = field(default_factory=lambda: env("DEV_LOGIN") == "1")
    site_only: bool = field(default_factory=lambda: env("SITE_ONLY") == "1" or not HAS_REPLAY)
    fleet_demo: bool = field(default_factory=lambda: env("FLEET_DEMO") == "1")
    fleet_progress_file: str = field(default_factory=lambda: env("FLEET_PROGRESS_FILE"))
    seed: bool = field(default_factory=lambda: env("SEED") == "1")
    # Queue an answer to every delivered record for the MQTT relay (ops/relay.py), which deletes it once the broker
    # has confirmed it. "0" only where no relay runs: nobody would ever empty the queue.
    receipt_outbox: bool = field(default_factory=lambda: env("RECEIPT_OUTBOX", "1") != "0")
    # Queue every changed five minute window for the condition worker (yont_io.domain.condition_worker rule).
    # "0" only where that worker does not run.
    condition_queue: bool = field(default_factory=lambda: env("CONDITION_QUEUE", "1") != "0")
    web_dist: Path = field(
        default_factory=lambda: Path(env("WEB_DIST", str(Path(__file__).resolve().parents[2] / "web/dist")))
    )
    model_root: Path = field(default_factory=lambda: Path(env("MODEL_ROOT", ".local/models")))
    signing_key_path: str = field(default_factory=lambda: env("SIGNING_KEY_FILE"))
    signing_public_key_path: str = field(default_factory=lambda: env("SIGNING_PUBLIC_KEY_FILE"))
    # Sign-in methods ("email", "google"). Empty keeps the password pilot login as the only method.
    auth_methods: list[str] = field(
        default_factory=lambda: [m.strip().lower() for m in env("AUTH_METHODS").split(",") if m.strip()]
    )
    mail_transport: str = field(default_factory=lambda: env("MAIL_TRANSPORT", "gmail_api"))
    gmail_sender: str = field(default_factory=lambda: env("GMAIL_SENDER"))
    google_mail_credentials_b64: str = field(default_factory=lambda: env("GOOGLE_MAIL_CREDENTIALS_B64"), repr=False)
    smtp_host: str = field(default_factory=lambda: env("SMTP_HOST"))
    smtp_port: int = field(default_factory=lambda: env_int("SMTP_PORT", 587, 1))
    smtp_user: str = field(default_factory=lambda: env("SMTP_USERNAME"))
    smtp_password: str = field(default_factory=lambda: env("SMTP_PASSWORD"), repr=False)
    smtp_starttls: bool = field(default_factory=lambda: env("SMTP_TLS", "1") == "1")
    google_client_id: str = field(default_factory=lambda: env("GOOGLE_CLIENT_ID"))
    google_client_secret: str = field(default_factory=lambda: env("GOOGLE_CLIENT_SECRET"), repr=False)
    admin_email_domains: list[str] = field(
        default_factory=lambda: [d.strip().lower() for d in env("ADMIN_EMAIL_DOMAINS").split(",") if d.strip()]
    )
    # Set to 1 only behind Cloudflare: client IPs are then read from CF-Connecting-IP.
    trust_cf_ip: bool = field(default_factory=lambda: env("TRUST_CF_CONNECTING_IP") == "1")
    ai_daily_quota: int = field(default_factory=lambda: env_int("AI_DAILY_QUOTA", 100))
    write_hourly_limit: int = field(default_factory=lambda: env_int("WRITE_HOURLY_LIMIT", 120))
    # A session unused for this long ends (heartbeats keep it alive); the 8 hour absolute life stays. 0 disables.
    session_idle_seconds: int = field(default_factory=lambda: env_int("SESSION_IDLE_SECONDS", 7200))
    log_level: str = field(default_factory=lambda: env("LOG_LEVEL", "INFO"))
    db_pool_max: int = field(default_factory=lambda: env_int("DB_POOL_MAX", 40, 2))
    db_pool_timeout: int = field(default_factory=lambda: env_int("DB_POOL_TIMEOUT", 15, 1))
    # The `file` mail transport (end-to-end tests): every login mail appends "<address> <code>" to this file.
    mail_code_file: str = field(default_factory=lambda: env("E2E_MAIL_CODE_FILE"))
    smtp_ca_file: str = field(default_factory=lambda: env("SMTP_CA_FILE"))
    mail_from: str = field(default_factory=lambda: env("MAIL_FROM", "events@yont-io.test"))
    mail_domains: list[str] = field(
        default_factory=lambda: [d.lower() for d in env_list("MAIL_DOMAINS", "yont-io.test")]
    )
    pricing_file: str = field(default_factory=lambda: env("PRICING_FILE"))
    release_public_key_file: str = field(default_factory=lambda: env("RELEASE_PUBLIC_KEY_FILE"))
    forge_repositories: list[str] = field(default_factory=lambda: env_list("FORGE_REPOSITORY"))
    forge_webhook_secret: str = field(default_factory=lambda: env("FORGE_WEBHOOK_SECRET"), repr=False)
    mlflow_url: str = field(default_factory=lambda: env("MLFLOW_URL"))
    mlflow_token: str = field(default_factory=lambda: env("MLFLOW_TOKEN"), repr=False)
    subscriber_url: str = field(default_factory=lambda: env("SUBSCRIBER_URL"))
    revision: str = field(default_factory=lambda: env("REVISION", "unknown"))
    clamav_database: str = field(default_factory=lambda: env("CLAMAV_DATABASE"))
    clamav_lock: str = field(default_factory=lambda: env("CLAMAV_LOCK"))
    monitor_url: str = field(default_factory=lambda: env("MONITOR_URL").rstrip("/"))
    condition_binary: str = field(default_factory=lambda: env("CONDITION_BINARY"))
    # Immutable copies of conditioning waveforms: the primary and the second location.
    wave_roots: list[str] = field(default_factory=lambda: [r for r in (env("WAVE_ROOT"), env("WAVE_COPY_ROOT")) if r])
    # Local model servers per task (`YONT_IO_LLAMA_<TASK>_URL`), keyed by the lower case task name.
    llama_urls: dict[str, str] = field(
        default_factory=lambda: {
            name.removeprefix("YONT_IO_LLAMA_").removesuffix("_URL").lower(): value.rstrip("/")
            for name, value in os.environ.items()
            if name.startswith("YONT_IO_LLAMA_") and name.endswith("_URL")
        }
    )

    @property
    def smtp_tls_required(self):
        """STARTTLS everywhere except an isolated pilot that explicitly turns it off (YONT_IO_SMTP_TLS=0)."""
        return self.smtp_starttls or self.mode != "pilot"

    @property
    def mail_configured(self):
        if not self.gmail_sender:
            return False
        if self.mail_transport == "gmail_api":
            return bool(self.google_mail_credentials_b64)
        if self.mail_transport == "file":
            return bool(self.mail_code_file)
        return self.mail_transport == "smtp" and bool(self.smtp_host)

    @property
    def enabled_methods(self):
        """Configured sign-in methods that are usable: email needs a sender, google needs a client."""
        usable = {"email": self.mail_configured, "google": bool(self.google_client_id and self.google_client_secret)}
        return [m for m in self.auth_methods if usable.get(m)]

    @property
    def cookie_name(self):
        return "yont_io_" + self.instance_id

    @property
    def secure_cookies(self):
        return self.mode == "oidc" or self.public_origin.startswith("https://")

    @property
    def allowed_origins(self):
        """The primary origin first, then the extra origins (deduplicated, order kept)."""
        return list(dict.fromkeys([self.public_origin, *self.extra_public_origins]))

    def origin_for_host(self, hostname):
        """The allowed origin that serves `hostname`, else the primary origin."""
        for origin in self.allowed_origins:
            if urlsplit(origin).hostname == hostname:
                return origin
        return self.public_origin

    @property
    def pilot_hosts(self):
        """Hostnames that may open a pilot session: loopback, plus the opted-in HTTPS origin and its extras."""
        hosts = {"localhost", "127.0.0.1", "::1", "testserver"}
        if self.public_origin.startswith("https://") and self.public_origin == self.pilot_public_origin:
            hosts.update(urlsplit(origin).hostname for origin in self.allowed_origins)
        return hosts

    @property
    def synthetic(self):
        return self.seed or self.fleet_demo

    def validate(self):
        if self.site_only and self.synthetic:
            raise ValueError("A site installation cannot start a synthetic fleet or seed.")
        if self.seed and self.package_file:
            raise ValueError("A site package cannot be combined with the replay seed.")
        if self.usage_redis_url and (urlsplit(self.usage_redis_url).scheme not in {"redis", "rediss", "unix"}
                                     or find_spec("redis") is None):
            raise ValueError("YONT_IO_USAGE_REDIS_URL requires a Redis URL and the usage-cache extra.")
        if not all((self.database_url, self.platform_sites or self.journal_url, self.instance_id, len(self.session_secret) >= 32)):
            raise ValueError(
                "Configure independent database URLs, YONT_IO_INSTANCE_ID and YONT_IO_SESSION_SECRET."
            )
        if self.database_url == self.journal_url:
            raise ValueError("The independent journal requires a separate PostgreSQL service.")
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,60}", self.instance_id):
            raise ValueError("Invalid YONT_IO_INSTANCE_ID.")
        if not isinstance(self.platform_sites, dict) or any(
            not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,59}", key) or not isinstance(name, str) or not name.strip()
            for key, name in self.platform_sites.items()
        ):
            raise ValueError("Configure registered site IDs and display names.")
        if self.identity_url and (self.platform_sites or not re.fullmatch(r"[a-zA-Z0-9_-]{1,60}", self.platform_instance)):
            raise ValueError("A site service requires its platform instance ID and identity reader.")
        if set(self.platform_peers) != set(self.platform_sites) or any(
            urlsplit(url).scheme not in {"http", "https"} or not urlsplit(url).hostname
            for url in self.platform_peers.values()
        ):
            raise ValueError("Each registered site requires a private API endpoint.")
        if any(
            not o.startswith("https://") or urlsplit(o).path or urlsplit(o).query or not urlsplit(o).hostname
            for o in self.extra_public_origins
        ):
            raise ValueError("YONT_IO_EXTRA_PUBLIC_ORIGINS takes comma separated plain https origins.")
        if self.mail_transport not in {"gmail_api", "smtp", "file"}:
            raise ValueError("YONT_IO_MAIL_TRANSPORT takes gmail_api, smtp or file.")
        if self.mail_transport == "file" and (
            urlsplit(self.public_origin).hostname not in LOOPBACK
            or self.public_origin.startswith("https://")
            or self.extra_public_origins
            or self.pilot_public_origin
        ):
            raise ValueError("The file mail transport is only for an http loopback origin.")
        if not set(self.auth_methods) <= {"email", "google"}:
            raise ValueError("YONT_IO_AUTH_METHODS takes email and/or google.")
        if self.mode == "oidc" and self.auth_methods:
            # Email and Google sign-in need no Keycloak client, only the secure origin.
            if not self.public_origin.startswith("https://"):
                raise ValueError("Configure an HTTPS public origin.")
        elif self.mode == "oidc":
            if not self.public_origin.startswith("https://") or not self.identity_url and not (
                self.oidc_issuer.startswith("https://")
                and self.public_origin.startswith("https://")
                and self.oidc_client_id
                and self.oidc_secret
            ):
                raise ValueError("Configure HTTPS public origin and a confidential OIDC client.")
        elif self.mode == "pilot":
            if urlsplit(self.public_origin).hostname not in {"localhost", "127.0.0.1", "::1"} and not (
                self.public_origin.startswith("https://") and self.public_origin == self.pilot_public_origin
            ):
                raise ValueError(
                    "The password pilot profile is restricted to a loopback origin "
                    "or the one HTTPS origin named by YONT_IO_PILOT_PUBLIC_ORIGIN."
                )
            if not self.auth_methods and not self.identity_url and min(
                len(self.engineer_password), len(self.pilot_password)
            ) < 16:
                raise ValueError("Provide generated pilot credentials.")
        else:
            raise ValueError("Unknown authentication profile.")
        if self.dev_login and (
            self.mode != "pilot"
            or self.public_origin.startswith("https://")
            or urlsplit(self.public_origin).hostname not in LOOPBACK
            or self.extra_public_origins
            or self.pilot_public_origin
            or self.identity_url
            or self.platform_sites
        ):
            raise ValueError("YONT_IO_DEV_LOGIN is only for a local pilot on an http loopback origin.")
        if self.fleet_demo and (self.mode != "pilot" or self.seed):
            raise ValueError("The live fleet demo requires an isolated pilot without the replay seed.")
        if self.artifact_origin and (
            urlsplit(self.artifact_origin).hostname in {urlsplit(o).hostname for o in self.allowed_origins}
            or (self.mode == "oidc" and not self.artifact_origin.startswith("https://"))
        ):
            raise ValueError("Artifacts require a separate origin.")


settings = Settings()
