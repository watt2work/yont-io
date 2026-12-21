import os
import sqlite3
import sys
import unittest
from contextlib import closing
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch
from urllib.request import urlopen

import psycopg

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from metrics import Metrics  # noqa: E402


class PendingMetricsTests(unittest.TestCase):
    def test_counts_each_delivery_store_and_exposes_missing_thermal_reading(self):
        with (
            TemporaryDirectory() as tmp,
            patch.dict(
                os.environ,
                {
                    "NORMAL_EDGE_RUNTIME": tmp,
                    "EDGE_SPOOL": tmp + "/spool.sqlite",
                    "EDGE_REPORT_DSN": "fixture",
                    "EDGE_REPORT_CA": "fixture-ca",
                },
            ),
        ):
            with closing(sqlite3.connect(os.environ["EDGE_SPOOL"])) as spool:
                spool.executescript("""
                    CREATE TABLE message(source,state);
                    CREATE TABLE snapshot(source,status);
                    CREATE TABLE scan_failure(source);
                    INSERT INTO message VALUES ('pg-report','pending'),('pg-report','replay'),
                        ('opcua-report','pending'),('opcua-report','pending');
                """)
            with ThreadingHTTPServer(("127.0.0.1", 0), Metrics) as http:

                def scrape():
                    thread = Thread(target=http.handle_request)
                    thread.start()
                    try:
                        with urlopen(f"http://127.0.0.1:{http.server_port}/metrics", timeout=3) as response:
                            return [
                                s.rsplit(" ", 1)[1]
                                for s in response.read().decode().splitlines()
                                if 'state="pending"' in s
                            ]
                    finally:
                        thread.join(4)

                with patch.object(psycopg, "connect") as connect:
                    self.assertEqual(scrape(), ["1", "2"])
                    connect.assert_not_called()
                    (Path(tmp) / "serve-temperature").touch()
                    read = connect.return_value.__enter__.return_value.execute
                    read.return_value.fetchone.return_value = (4,)
                    self.assertEqual(scrape(), ["5", "2"])
                    self.assertIn("WHERE NOT delivered", read.call_args.args[0])
                    connect.side_effect = psycopg.OperationalError("thermal source unavailable")
                    self.assertEqual(scrape(), ["NaN", "2"])
