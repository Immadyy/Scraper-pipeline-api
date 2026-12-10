import time

import pytest
from fastapi.testclient import TestClient

from conftest import run_sql
from main import app


def test_scrapes_all_pages_and_skips_duplicates(client, scrape):
    job = scrape("ok")
    assert job["status"] == "completed"
    assert job["stopped_reason"] == "page_not_found"
    assert (job["pages_completed"], job["items_inserted"]) == (2, 3)

    quotes = client.get("/api/quotes").json()["data"]
    assert [q["quote"] for q in quotes] == ["q1", "q2", "q3"]
    assert quotes[0]["by"] == "Author"
    assert quotes[0]["tags"] == ["a", "b"]


def test_stops_at_requested_page_limit(scrape):
    job = scrape("ok", pages=1)
    assert (job["pages_completed"], job["stopped_reason"]) == (1, "requested_page_limit")


def test_stops_at_empty_page(scrape):
    job = scrape("empty-second")
    assert (job["status"], job["stopped_reason"]) == ("completed", "empty_page")


def test_skips_incomplete_cards(scrape):
    job = scrape("partial", pages=1)
    assert (job["status"], job["items_inserted"]) == ("completed", 1)


@pytest.mark.parametrize(
    "name, body, message",
    [
        ("missing", {}, "HTTP 404"),
        ("error", {}, "HTTP 500"),
        ("ok", {"card_selector": ".nope"}, "No cards found"),
        ("broken", {}, "none had a quote and author"),
    ],
)
def test_failures_are_recorded(scrape, name, body, message):
    job = scrape(name, **body)
    assert job["status"] == "failed"
    assert message in job["error_message"]


def test_interrupted_job_resumes_on_startup(clean_db, site):
    with TestClient(app):
        pass  # creates the tables
    run_sql(
        "INSERT INTO scrape_jobs (status, target_url, pages_requested, pages_completed) "
        f"VALUES ('running', '{site}/ok', 2, 1)"
    )
    with TestClient(app) as client:
        for _ in range(100):
            job = client.get("/api/scrape/jobs/1").json()
            if job["status"] == "completed":
                break
            time.sleep(0.2)
        assert (job["status"], job["pages_completed"]) == ("completed", 2)
