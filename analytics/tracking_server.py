# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = ["mlflow==3.18.0","psycopg[binary]>=3.2,<4"]
# ///
"""Local optional MLflow Tracking server. The backend is an independently provisioned PostgreSQL database."""

import os
from pathlib import Path

from mlflow.cli import cli

if __name__ == "__main__":
    dsn = os.environ["YONT_IO_MLFLOW_DATABASE_URL"]
    if not dsn.startswith("postgresql+psycopg://"):
        raise SystemExit("Set YONT_IO_MLFLOW_DATABASE_URL to the tracking PostgreSQL database.")
    root = Path(os.environ["YONT_IO_MLFLOW_ARTIFACTS"]).resolve()
    root.mkdir(parents=True, exist_ok=True)
    cli(
        args=[
            "server",
            "--host",
            "127.0.0.1",
            "--port",
            os.getenv("YONT_IO_MLFLOW_PORT", "55050"),
            "--backend-store-uri",
            dsn,
            "--artifacts-destination",
            str(root),
            "--workers",
            "1",
        ]
    )
