from copy import deepcopy
from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from yont_io import admin, usage
from yont_io.auth import Principal, get_principal


def sample(site, n):
    return {
        "site_id": site,
        "daily_active": n,
        "weekly_active": n,
        "items": [{"module": "trend", "actions": n, "users": n}],
    }


def test_only_usage_tab_reads_cache_after_authorization(monkeypatch):
    app = FastAPI()
    app.include_router(admin.router)
    app.dependency_overrides[get_principal] = lambda: Principal(
        "tester", "Test", frozenset({"fde"}), frozenset({"hes-a"})
    )
    db, cache = Mock(return_value=sample("hes-a", 2)), Mock(return_value=sample("hes-a", 1))
    monkeypatch.setattr(admin, "read_usage", db)
    monkeypatch.setattr(admin, "site_usage", cache)
    with TestClient(app) as client:
        assert client.get("/admin/usage?site_id=hes-a").json() == sample("hes-a", 2)
        cache.assert_not_called()
        assert client.get("/admin/usage?site_id=hes-b&view=usage").status_code == 403
        cache.assert_not_called()
        assert client.get("/admin/usage?site_id=hes-a&view=usage").json() == sample("hes-a", 1)
    db.assert_called_once_with("hes-a")
    cache.assert_called_once_with("hes-a")


def test_default_reads_postgres_without_cache(monkeypatch):
    monkeypatch.setattr(usage.settings, "usage_redis_url", "")
    monkeypatch.setattr(usage, "redis_client", Mock(side_effect=AssertionError))
    database = Mock(return_value=sample("hes-b", 3))
    monkeypatch.setattr(usage, "read_usage", database)
    assert usage.site_usage("hes-b") == sample("hes-b", 3)
    database.assert_called_once_with("hes-b")


def test_namespace_corrupt_data_and_failover(monkeypatch):
    redis = pytest.importorskip("redis")
    client = Mock()
    store = {}
    monkeypatch.setattr(usage.settings, "usage_redis_url", "redis://localhost")
    monkeypatch.setattr(usage.settings, "instance_id", "installation-one")
    monkeypatch.setattr(usage, "redis_client", lambda _: client)
    client.get.side_effect = store.get

    def save(key, value, *, ex):
        assert ex == 30
        store[key] = value

    client.set.side_effect = save
    source = {"hes-a": sample("hes-a", 1), "hes-b": sample("hes-b", 4)}
    database = Mock(side_effect=lambda site: deepcopy(source[site]))
    monkeypatch.setattr(usage, "read_usage", database)
    for site in source:
        assert usage.site_usage(site) == source[site]
        assert usage.site_usage(site) == source[site]
    assert database.call_count == 2
    key_a, key_b = store
    store[key_b] = store[key_a]
    assert usage.site_usage("hes-b") == source["hes-b"]
    store[key_b] = b"broken JSON"
    assert usage.site_usage("hes-b") == source["hes-b"]
    monkeypatch.setattr(usage.settings, "instance_id", "installation-two")
    source["hes-b"] = sample("hes-b", 7)
    assert usage.site_usage("hes-b") == source["hes-b"]
    assert len(store) == 3
    client.get.side_effect = redis.ConnectionError("stopped")
    source["hes-b"] = sample("hes-b", 8)
    assert usage.site_usage("hes-b") == source["hes-b"]
    client.get.side_effect = lambda _: None
    client.set.side_effect = redis.TimeoutError("timeout while saving")
    database.reset_mock()
    assert usage.site_usage("hes-b") == source["hes-b"]
    database.assert_called_once_with("hes-b")
