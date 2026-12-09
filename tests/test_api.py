from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

import app.main as main_module


def test_healthz(client: TestClient) -> None:
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_version(client: TestClient) -> None:
    assert "version" in client.get("/version").json()


def test_create_link_and_follow(client: TestClient) -> None:
    created = client.post("/api/links", json={"target_url": "https://example.com/page"})
    assert created.status_code == 201
    body = created.json()
    assert len(body["code"]) == 7
    assert body["visits"] == 0

    redirect = client.get(f"/{body['code']}", follow_redirects=False)
    assert redirect.status_code == 307
    assert redirect.headers["location"] == "https://example.com/page"

    stats = client.get(f"/api/links/{body['code']}")
    assert stats.json()["visits"] == 1


def test_unknown_code_returns_404(client: TestClient) -> None:
    assert client.get("/api/links/missing", follow_redirects=False).status_code == 404
    assert client.get("/missing", follow_redirects=False).status_code == 404


def test_invalid_url_is_rejected(client: TestClient) -> None:
    assert client.post("/api/links", json={"target_url": "not-a-url"}).status_code == 422


def test_too_long_url_is_rejected(client: TestClient) -> None:
    # Valid for HttpUrl (max 2083) but longer than the target_url column (2048).
    url = "https://example.com/" + "a" * 2050
    assert client.post("/api/links", json={"target_url": url}).status_code == 422


def test_head_redirects_without_counting_a_visit(client: TestClient) -> None:
    code = client.post("/api/links", json={"target_url": "https://example.com/"}).json()["code"]

    head = client.head(f"/{code}", follow_redirects=False)
    assert head.status_code == 307
    assert head.headers["location"] == "https://example.com/"
    assert client.get(f"/api/links/{code}").json()["visits"] == 0

    assert client.head("/missing", follow_redirects=False).status_code == 404


def test_visits_accumulate(client: TestClient) -> None:
    code = client.post("/api/links", json={"target_url": "https://example.com/"}).json()["code"]
    for _ in range(5):
        client.get(f"/{code}", follow_redirects=False)
    assert client.get(f"/api/links/{code}").json()["visits"] == 5


def _fake_codes(monkeypatch: pytest.MonkeyPatch, codes: list[str]) -> None:
    sequence: Iterator[str] = iter(codes)
    monkeypatch.setattr(main_module, "generate_code", lambda _length: next(sequence))


def test_code_collision_retries_with_a_new_code(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _fake_codes(monkeypatch, ["AAAAAAA", "AAAAAAA", "BBBBBBB"])
    first = client.post("/api/links", json={"target_url": "https://example.com/1"})
    second = client.post("/api/links", json={"target_url": "https://example.com/2"})
    assert first.json()["code"] == "AAAAAAA"
    assert second.status_code == 201
    assert second.json()["code"] == "BBBBBBB"


def test_gives_up_after_repeated_collisions(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _fake_codes(monkeypatch, ["AAAAAAA"] * 10)
    assert client.post("/api/links", json={"target_url": "https://example.com/"}).status_code == 201
    response = client.post("/api/links", json={"target_url": "https://example.com/"})
    assert response.status_code == 503


def test_codes_shadowed_by_routes_are_skipped(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert {"healthz", "version", "metrics", "docs", "api"} <= main_module._reserved_codes()
    _fake_codes(monkeypatch, ["healthz", "metrics", "Xy12345"])
    response = client.post("/api/links", json={"target_url": "https://example.com/"})
    assert response.json()["code"] == "Xy12345"


def test_metrics_endpoint_exposes_prometheus_data(client: TestClient) -> None:
    client.get("/healthz")  # generate at least one measured request
    response = client.get("/metrics")
    assert response.status_code == 200
    body = response.text
    assert "http_requests_total" in body
    assert "http_request_duration_seconds" in body
