"""Test setup: a real PostgreSQL database and a small local website to scrape.

The tests delete all rows, so they only run against TEST_DATABASE_URL and never
fall back to DATABASE_URL.
"""
import asyncio
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import asyncpg
import pytest

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")
if not TEST_DATABASE_URL:
    pytest.exit("Set TEST_DATABASE_URL to a disposable PostgreSQL database.", 1)

os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ["SCRAPE_API_KEY"] = "test-key"
os.environ["SCRAPE_PAGES"] = "5"
os.environ["ALLOW_PRIVATE_TARGETS"] = "true"

from fastapi.testclient import TestClient  # noqa: E402

from main import app  # noqa: E402


def run_sql(*statements: str) -> list:
    """Run statements on a separate connection and return the last result."""

    async def run():
        connection = await asyncpg.connect(os.environ["DATABASE_URL"])
        try:
            result = []
            for statement in statements:
                result = await connection.fetch(statement)
            return result
        finally:
            await connection.close()

    return asyncio.run(run())


def card(text: str, author: str | None = "Author") -> dict:
    return {"text": text, "author": author, "tags": ["a", "b"]}


# Each site is a list of pages; a page past the end returns 404.
SITES = {
    "ok": [[card("q1"), card("q2")], [card("q3"), card("q1")]],
    "empty-second": [[card("q1")], []],
    "partial": [[card("q1"), card("no author", None)]],
    "broken": [[card("no author", None)]],
}


class FakeSite(BaseHTTPRequestHandler):
    def do_GET(self):
        # Paths look like /<site>/page/<number>
        site, _, number = self.path.strip("/").split("/")
        if site == "error":
            return self._send(500, "boom")
        pages = SITES.get(site, [])
        if int(number) > len(pages):
            return self._send(404, "not found")
        # Cards are built by JavaScript, like the real target site.
        script = """<body><script>
        for (const c of %s) {
          const card = document.createElement('div'); card.className = 'quote';
          const add = (cls, value) => { const e = document.createElement('span');
            e.className = cls; e.textContent = value; card.appendChild(e); };
          add('text', c.text);
          if (c.author) add('author', c.author);
          c.tags.forEach(t => add('tag', t));
          document.body.appendChild(card);
        }
        </script></body>""" % json.dumps(pages[int(number) - 1])
        self._send(200, script)

    def _send(self, status: int, body: str):
        self.send_response(status)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(body.encode())

    def log_message(self, *args):
        pass


@pytest.fixture(scope="session")
def site():
    server = ThreadingHTTPServer(("127.0.0.1", 0), FakeSite)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


@pytest.fixture
def clean_db():
    run_sql("DROP TABLE IF EXISTS quotes, scrape_jobs")


@pytest.fixture
def client(clean_db):
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def scrape(client, site):
    """Start a scrape and return the finished job.

    TestClient runs background tasks before returning the response.
    """

    def run(name: str, **body):
        response = client.post(
            "/api/scrape/quotes",
            headers={"X-API-Key": "test-key"},
            json={"target_url": f"{site}/{name}", **body},
        )
        assert response.status_code == 202, response.text
        return client.get(response.json()["status_url"]).json()

    return run
