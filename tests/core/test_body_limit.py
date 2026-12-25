"""Requests above their size limit end before the application reads them."""

import pytest
from starlette.testclient import TestClient
from yont_io.observability import BodyLimit


@pytest.mark.parametrize("path, limit", [("/api/v1/session/email/start", 256 * 1024), ("/api/v1/trend/items", BodyLimit.DEFAULT)])
def test_body_above_the_limit_is_refused_unread(path, limit):
    seen = []

    async def app(scope, receive, send):
        size, more = 0, True
        while more:
            message = await receive()
            size, more = size + len(message.get("body", b"")), message.get("more_body", False)
        seen.append(size)
        await send({"type": "http.response.start", "status": 204, "headers": []})
        await send({"type": "http.response.body"})

    client = TestClient(BodyLimit(app))
    assert client.post(path, content=b"x" * limit).status_code == 204
    assert client.post(path, content=b"x" * (limit + 1)).status_code == 413
    with pytest.raises(ValueError):
        client.post(path, content=(b"x" * 65536 for _ in range(limit // 65536 + 1)))
    assert seen == [limit]
