"""Export immutable model experiment metadata to the installation's optional MLflow Tracking server."""

import argparse
from urllib.parse import urlsplit

import httpx

from yont_io.config import settings

from .store import connect, digest


def flatten(mapping, prefix=""):
    for name, value in mapping.items():
        key = prefix + name
        if isinstance(value, dict):
            yield from flatten(value, key + ".")
        elif isinstance(value, (int, float)):
            yield key, value


def sync_model(db, client, model):
    mid = str(model["model_id"])
    db.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", ("tracking-" + mid,))
    prior = db.execute("SELECT * FROM condition_tracking WHERE model_id=%s", (mid,)).fetchone()
    if prior:
        return prior
    prefix = "/api/2.0/mlflow/"
    exp = "yont-io-" + model["site_id"] + "-" + model["equipment_id"]
    experiment = client.get(prefix + "experiments/get-by-name", params={"experiment_name": exp})
    if experiment.status_code == 404:
        created = client.post(prefix + "experiments/create", json={"name": exp})
        if created.is_success:
            eid = created.json()["experiment_id"]
        else:
            retry = client.get(prefix + "experiments/get-by-name", params={"experiment_name": exp})
            retry.raise_for_status()
            eid = retry.json()["experiment"]["experiment_id"]
    else:
        experiment.raise_for_status()
        eid = experiment.json()["experiment"]["experiment_id"]
    search = client.post(
        prefix + "runs/search",
        json={"experiment_ids": [eid], "filter": f"tags.yont_io_model_id = '{mid}'", "max_results": 2},
    )
    search.raise_for_status()
    runs = search.json().get("runs", [])
    if len(runs) > 1:
        raise ValueError("Duplicate MLflow identities require review")
    at = int(model["created_at"].timestamp() * 1000)
    if runs:
        run_id = runs[0]["info"]["run_id"]
    else:
        created = client.post(
            prefix + "runs/create",
            json={
                "experiment_id": eid,
                "start_time": at,
                "run_name": model["method"] + "-" + mid[:8],
                "tags": [{"key": "yont_io_model_id", "value": mid}],
            },
        )
        created.raise_for_status()
        run_id = created.json()["run"]["info"]["run_id"]
    parameters = {
        "method": model["method"],
        "feature_version": model["feature_version"],
        "sha256": model["sha256"],
        "data_manifest_sha256": digest(model["data_manifest"]),
        "source_epoch": model["data_manifest"]["epoch"],
    }
    metrics = [{"key": k, "value": v, "timestamp": at, "step": 0} for k, v in flatten(model["metrics"])]
    logged = client.post(
        prefix + "runs/log-batch",
        json={
            "run_id": run_id,
            "params": [{"key": k, "value": v} for k, v in parameters.items()],
            "metrics": metrics,
            "tags": [
                {"key": "yont_io_site", "value": model["site_id"]},
                {"key": "yont_io_equipment", "value": model["equipment_id"]},
            ],
        },
    )
    logged.raise_for_status()
    result = client.post(
        prefix + "runs/update", json={"run_id": run_id, "status": "FINISHED", "end_time": at}
    )
    result.raise_for_status()
    readback = client.get(prefix + "runs/get", params={"run_id": run_id})
    readback.raise_for_status()
    found = {p["key"]: p["value"] for p in readback.json()["run"]["data"]["params"]}
    if any(found.get(k) != v for k, v in parameters.items()):
        raise ValueError("Tracking parameter readback mismatch")
    return db.execute(
        "INSERT INTO condition_tracking(model_id,run_id,experiment_id) VALUES (%s,%s,%s) RETURNING *",
        (mid, run_id, eid),
    ).fetchone()


def synchronize(url, site, tracking_url):
    target = urlsplit(tracking_url)
    if target.scheme == "http" and target.hostname not in ("127.0.0.1", "localhost", "::1"):
        raise ValueError("Remote tracking requires HTTPS")
    if target.scheme not in ("http", "https") or target.username or target.password:
        raise ValueError("Specify an installation tracking origin")
    headers = (
        {"Authorization": "Bearer " + settings.mlflow_token}
        if settings.mlflow_token
        else {}
    )
    with (
        httpx.Client(base_url=tracking_url, headers=headers, trust_env=False, timeout=15) as client,
        connect(url) as db,
    ):
        ids = db.execute(
            """SELECT model_id FROM condition_models m WHERE site_id=%s AND NOT EXISTS
            (SELECT 1 FROM condition_tracking r WHERE r.model_id=m.model_id) ORDER BY created_at""",
            (site,),
        ).fetchall()
        db.commit()
        out = []
        for row in ids:
            with db.transaction():
                model = db.execute(
                    "SELECT * FROM condition_models WHERE model_id=%s AND site_id=%s", (row["model_id"], site)
                ).fetchone()
                out.append(sync_model(db, client, model))
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    print(
        f"{len(synchronize(settings.database_url, settings.site_id, settings.mlflow_url))} experiments recorded"
    )
