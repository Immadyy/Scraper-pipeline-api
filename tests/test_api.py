import pytest

import main
from conftest import run_sql

KEY = {"X-API-Key": "test-key"}


def add_quotes(count: int):
    run_sql(
        "INSERT INTO quotes (quote, author, tags) "
        f"SELECT 'quote ' || n, 'a', '{{}}' FROM generate_series(1, {count}) n"
    )


@pytest.mark.parametrize("path", ["/", "/health"])
def test_get_and_head(client, path):
    assert client.get(path).status_code == 200
    assert client.head(path).status_code == 200


def test_docs_are_served(client):
    assert client.get("/docs").status_code == 200


def test_health_reports_database_failure(client, monkeypatch):
    async def broken(pool):
        raise OSError("down")

    monkeypatch.setattr(main, "database_is_ready", broken)
    assert client.get("/health").status_code == 503


def test_quotes_empty(client):
    body = client.get("/api/quotes").json()
    assert body["data"] == []
    assert body["total"] == 0
    assert body["has_more"] is False


def test_quotes_pagination(client):
    add_quotes(3)
    first = client.get("/api/quotes?limit=2").json()
    assert [q["quote"] for q in first["data"]] == ["quote 1", "quote 2"]
    assert (first["total"], first["has_more"], first["next_offset"]) == (3, True, 2)

    last = client.get("/api/quotes?limit=2&offset=2").json()
    assert len(last["data"]) == 1
    assert (last["has_more"], last["next_offset"]) == (False, None)


@pytest.mark.parametrize(
    "query", ["limit=0", "limit=101", "offset=-1", "offset=99999999999999999999"]
)
def test_quotes_rejects_bad_parameters(client, query):
    assert client.get(f"/api/quotes?{query}").status_code == 422


@pytest.mark.parametrize("headers", [{}, {"X-API-Key": "wrong"}, {"X-API-Key": b"\xe9"}])
def test_scrape_requires_valid_key(client, headers):
    response = client.post("/api/scrape/quotes", headers=headers, json={})
    assert response.status_code == 401


def test_scrape_disabled_without_configured_key(client, monkeypatch):
    monkeypatch.setattr(main, "SCRAPE_API_KEY", None)
    response = client.post("/api/scrape/quotes", headers=KEY, json={})
    assert response.status_code == 503


@pytest.mark.parametrize(
    "body", [{"pages": 0}, {"pages": 101}, {"target_url": "ftp://x"}, {"card_selector": ""}]
)
def test_scrape_rejects_bad_body(client, body):
    response = client.post("/api/scrape/quotes", headers=KEY, json=body)
    assert response.status_code == 422


def test_scrape_rejects_private_target(client, monkeypatch):
    monkeypatch.setattr(main, "ALLOW_PRIVATE_TARGETS", False)
    response = client.post(
        "/api/scrape/quotes", headers=KEY, json={"target_url": "http://127.0.0.1/"}
    )
    assert response.status_code == 400


def test_only_one_job_at_a_time(client):
    run_sql(
        "INSERT INTO scrape_jobs (status, target_url, pages_requested) "
        "VALUES ('running', 'http://example.com', 1)"
    )
    response = client.post("/api/scrape/quotes", headers=KEY, json={})
    assert response.status_code == 409


@pytest.mark.parametrize(
    "job_id, status", [("999", 404), ("0", 422), ("99999999999", 422), ("abc", 422)]
)
def test_unknown_or_invalid_job(client, job_id, status):
    assert client.get(f"/api/scrape/jobs/{job_id}").status_code == status
