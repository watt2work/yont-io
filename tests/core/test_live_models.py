import json
import os
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg import sql
from psycopg.conninfo import make_conninfo
from yont_io.config import settings
from yont_io.main import app


def test_semantic_evidence_acl_dimension_and_local_inference(monkeypatch):
    api = os.getenv("YONT_IO_TEST_LLAMA_URL")
    main = os.getenv("YONT_IO_DATABASE_URL")
    journal = os.getenv("YONT_IO_JOURNAL_URL")
    if not all([api, main, journal]):
        pytest.skip("Dedicated llama.cpp router and pgvector database required")
    dbname = "yont_io_model_test_" + uuid4().hex
    allocated = []
    try:
        for dsn in [main, journal]:
            with psycopg.connect(dsn, autocommit=True) as db:
                db.execute(sql.SQL("CREATE DATABASE {} TEMPLATE template0").format(sql.Identifier(dbname)))
            allocated.append(dsn)
        m, j = [make_conninfo(v, dbname=dbname) for v in allocated]
        with psycopg.connect(m) as db:
            db.execute("CREATE EXTENSION vector")
            db.execute("CREATE EXTENSION timescaledb")
        cfg = {
            "mode": "pilot",
            "database_url": m,
            "journal_url": j,
            "enterprise": "Sentetik HES",
            "instance_id": "yont-io-model-test",
            "session_secret": "k" * 34,
            "site_id": "hes-a",
            "seed": True,
            "pilot_password": "o" * 32,
            "engineer_password": "e" * 32,
            "public_origin": "http://127.0.0.1:8000",
            "artifact_origin": "http://localhost:8000",
        }
        for k, v in cfg.items():
            monkeypatch.setattr(settings, k, v)
        for task in ["CODE", "GENERATE", "EMBED"]:
            monkeypatch.setitem(settings.llama_urls, task.lower(), api)
        with TestClient(app, base_url=settings.public_origin) as c:

            def login(name):
                password = settings.engineer_password if name == "engineer" else settings.pilot_password
                assert (
                    c.post("/api/v1/session/login", json={"username": name, "password": password}).status_code
                    == 200
                )

            login("engineer")
            scope = {"site_id": "hes-a", "equipment_id": "generator-1"}
            docs = []
            for title, body, roles in [
                (
                    "Yatak kontrolü",
                    "GEN-1 yatağı ısınırsa yetkili bakım sorumlusu yağlama kaydını inceler. Kaynak BAK-27.",
                    [],
                ),
                ("FDE incelemesi", "Kısıtlı güncelleme kodu SIR-KOD-8502. Yatak kontrolü.", ["fde"]),
            ]:
                ok = c.post(
                    "/api/v1/ai/documents",
                    json={**scope, "title": title, "body": body, "allowed_roles": roles},
                )
                assert ok.status_code == 201, ok.text
                docs.append(ok.json()["id"])
            generation = 1
            records = {}
            for dim in (1024, 768, 1024):
                login("engineer")
                if records:
                    switch = c.post(
                        "/api/v1/ai/profiles/switch",
                        json={"site_id": "hes-a", "generation": generation, "dimension": dim},
                    )
                    assert switch.status_code == 200, switch.text
                    generation = switch.json()["generation"]
                login("operator")
                q = {**scope, "query": "Jeneratör yatağı ısındığında hangi kayıt incelenir?"}
                result = c.post("/api/v1/ai/search", json=q)
                assert result.status_code == 200, result.text
                data = result.json()
                assert data["dimension"] == dim and [r["id"] for r in data["results"]] == [docs[0]]
                records[str(dim)] = round(data["results"][0]["score"], 5)
            answer = c.post("/api/v1/ai/ask", json={**q, "task": "generate", "language": "tr"})
            assert answer.status_code == 200, answer.text
            content = answer.json()
            assert content["draft"] and "SIR-KOD-8502" not in content["draft"]
            assert docs[0] in [s["id"] for s in content["sources"]] and docs[1] not in str(content)
            assert c.post("/api/v1/ai/search", json={**q, "site_id": "hes-b"}).status_code == 403
            with psycopg.connect(m) as db:
                db.execute("SET LOCAL ROLE pg_read_all_data")
                for k, v in [
                    ("site_id", "hes-a"),
                    ("roles", "operator"),
                    ("all_equipment", "false"),
                    ("equipment", "generator-1"),
                ]:
                    db.execute("SELECT set_config(%s,%s,true)", ("yont_io." + k, v))
                assert db.execute("SELECT id::text FROM sw_doc").fetchall() == [(docs[0],)]
                for dim in (1024, 768):
                    assert db.execute(f"SELECT doc_id::text FROM sw_vector_{dim}").fetchall() == [(docs[0],)]
            if dest := os.getenv("YONT_IO_MODEL_REPORT"):
                Path(dest).write_text(
                    json.dumps(
                        {
                            "profile_scores": records,
                            "switch_history": [1024, 768, 1024],
                            "visible_documents": 1,
                            "restricted_documents": 1,
                            "rls_checked_dimensions": [1024, 768],
                            "model_revision": content["model_revision"],
                            "authorized_citations": len(content["sources"]),
                            "answer": content["draft"],
                        },
                        ensure_ascii=False,
                        indent=2,
                    )
                    + "\n"
                )
    finally:
        for dsn in reversed(allocated):
            with psycopg.connect(dsn, autocommit=True) as db:
                db.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(dbname)))
