"""Validate both secured native reader paths and their fail-closed trust boundaries."""

import json
import os
import shutil
import sqlite3
import subprocess
import tempfile
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parents[2]
BINARY = ROOT / "edge/target/debug/yont-io-edge"
PKI = Path(os.environ["EDGE_PKI"])
WINDOW = ["2026-11-26T10:00:00Z", "2026-11-26T10:02:00Z"]


def main():
    with tempfile.TemporaryDirectory(dir=ROOT / "ops/.local") as folder:
        run = Path(folder)
        spool = run / "reader.db"

        def scan(source, **environment):
            return subprocess.run(
                [BINARY, "scan", source, *WINDOW],
                capture_output=True,
                text=True,
                timeout=40,
                env={**os.environ, "EDGE_SPOOL": str(spool), **environment},
            )

        counts = {}
        for source in ("pg-report", "opcua-report"):
            attempt = scan(source)
            attempt.check_returncode()
            counts[source] = json.loads(attempt.stdout)["records"]
            assert counts[source] == 2

        def rejected(source, **environment):
            assert scan(source, **environment).returncode != 0

        # The reader trusts its supplied certificate authority and verifies the server name.
        rejected("pg-report", EDGE_REPORT_CA=str(PKI / "hes-a.maintenance.crt"))
        postgres = os.environ["EDGE_REPORT_DSN"]
        params = {"sslmode": "verify-full", "sslrootcert": str(PKI / "ca.crt")}
        with psycopg.connect(postgres, **params) as db:
            tls, protocol, cipher = db.execute(
                "SELECT ssl,version,cipher FROM pg_stat_ssl WHERE pid=pg_backend_pid()"
            ).fetchone()
            rights = db.execute("""SELECT current_setting('default_transaction_read_only'),
                has_table_privilege(current_user,'yont_io_power_report','select'),
                has_table_privilege(current_user,'yont_io_power_report','insert')""").fetchone()
            assert tls and rights == ("on", True, False)
        for options in (
            {"sslmode": "disable"},
            {**params, "host": "untrusted.invalid", "hostaddr": "127.0.0.1"},
        ):
            try:
                with psycopg.connect(postgres, **options):
                    raise AssertionError("insecure connection unexpectedly succeeded")
            except psycopg.OperationalError:
                pass

        reader = Path(os.environ["EDGE_OPCUA_PKI"])
        no_trust = run / "no-trusted-server"
        no_trust.mkdir()
        for name in ("client.der", "private.pem"):
            shutil.copyfile(reader / name, no_trust / name)
        rejected("opcua-report", EDGE_OPCUA_PKI=str(no_trust))
        assert list((no_trust / "rejected").glob("*.der"))

        other = run / "different-client"
        shutil.copytree(reader, other)
        subprocess.run(
            [
                "openssl",
                "x509",
                "-in",
                PKI / "hes-a.maintenance.crt",
                "-outform",
                "DER",
                "-out",
                other / "client.der",
            ],
            check=True,
        )
        shutil.copyfile(PKI / "hes-a.maintenance.key", other / "private.pem")
        rejected("opcua-report", EDGE_OPCUA_PKI=str(other))
        with sqlite3.connect(spool) as db:
            assert db.execute("SELECT count(*) FROM scan_failure").fetchone()[0] == 3
        scope = subprocess.check_output(
            [ROOT / "ops/.local/venv-fixture/bin/python", Path(__file__).with_name("scope.py")], text=True
        )
        print(
            json.dumps(
                {
                    "environment": "local synthetic reporting sources",
                    "native_read_counts": counts,
                    "postgres": {
                        "sslmode": "verify-full",
                        "version": protocol,
                        "cipher": cipher,
                        "read_only": True,
                        "wrong_ca_denied": True,
                        "wrong_hostname_denied": True,
                        "plaintext_denied": True,
                    },
                    "opcua": {
                        "policy": "Basic256Sha256",
                        "mode": "SignAndEncrypt",
                        "anonymous_user_with_pinned_application_cert": True,
                        "untrusted_server_denied": True,
                        "untrusted_client_denied": True,
                        **json.loads(scope),
                    },
                    "failed_scans_recorded": 3,
                },
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
