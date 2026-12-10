# Quote Scraper API

[![CI](https://github.com/Immadyy/Scraper-pipeline-api/actions/workflows/ci.yml/badge.svg)](https://github.com/Immadyy/Scraper-pipeline-api/actions/workflows/ci.yml)

A FastAPI service that scrapes JavaScript-rendered pages with Playwright and stores the results in PostgreSQL.

**Live demo:** https://scraper-pipeline-api.onrender.com/docs (free hosting, so the first request after a quiet spell takes about a minute)

## Features

- Background scrape jobs with progress tracking, resumed after a restart
- Real browser rendering, with configurable CSS selectors and pagination
- Duplicate-free storage and a paginated read API
- API key on the write endpoint, and private network addresses blocked as targets
- Automated tests against a real database and browser, run by GitHub Actions

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/health` | App and database status |
| GET | `/api/quotes` | Stored quotes, paginated |
| POST | `/api/scrape/quotes` | Start a scrape (needs `X-API-Key`) |
| GET | `/api/scrape/jobs/{job_id}` | Job status and progress |

## Design decisions

- **One job at a time**, enforced with a PostgreSQL advisory lock, so concurrent requests cannot start two browsers on a 512 MB server.
- **Progress saved after every page**, so a restart continues where it stopped.
- **Uniqueness in the database**, so repeating a page never creates duplicate rows.

Known limits: the private address check does not defend against DNS rebinding, and jobs run inside the web process rather than a separate worker queue.

## Local setup

Create the environment file from the template:

```bash
cp .env.example .env
```

Edit `.env` and replace `your_password` with your local PostgreSQL password.
Set `SCRAPE_API_KEY` to a long random value; clients must send it in the
`X-API-Key` header when starting a scrape.

Create and activate the virtual environment:

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
playwright install chromium
```

Start the API:

```bash
python main.py
```

Trigger a scrape:

```bash
curl -X POST http://127.0.0.1:8000/api/scrape/quotes \
	-H "X-API-Key: replace-with-a-long-random-key" \
	-H "Content-Type: application/json" \
	-d '{"pages": 5}'
```

The endpoint returns `202` immediately with a `job_id`. The scraper continues in
the background. Poll the returned status URL:

```bash
curl http://127.0.0.1:8000/api/scrape/jobs/1
```

Jobs move through `pending`, `running`, `completed`, or `failed`. A completed
job reports `pages_completed`, `items_inserted`, and `stopped_reason`.
`stopped_reason` is `requested_page_limit` when all requested pages were
processed, `empty_page` when pagination reached a page with no matching cards,
or `page_not_found` when a later page returned HTTP 404. These are normal
partial-completion outcomes, not errors. A missing first page or another HTTP
error marks the job as `failed` with an actionable `error_message`.

Jobs are resumable. The API stores the requested URL, selectors, and progress
in PostgreSQL. If the service restarts while a job is running, startup finds
that unfinished job and continues at the next page. A page may be visited
again if the process stopped just before its progress was saved, but the
unique quote constraint and `ON CONFLICT DO NOTHING` prevent duplicate rows.

The request can override the demo target and selectors:

```json
{
	"target_url": "https://quotes.toscrape.com/js/",
	"pages": 5,
	"card_selector": ".quote",
	"quote_selector": ".text",
	"author_selector": ".author",
	"tags_selector": ".tag"
}
```

Only one scrape job is allowed at a time in this demo, preventing accidental
duplicate work and resource contention.

Health check:

```bash
curl http://127.0.0.1:8000/health
```

Read stored quotes:

```bash
curl "http://127.0.0.1:8000/api/quotes?limit=50&offset=0"
```

The response is paginated and includes `total`, `has_more`, and `next_offset`.
Use `next_offset` for the next request until `has_more` is `false`. The API
limits each response to 100 quotes, so a client never has to download an
unbounded response.

## Tests

The tests need a disposable PostgreSQL database. **They delete its tables.**

```bash
docker run -d --name test-db -e POSTGRES_PASSWORD=postgres -p 5433:5432 postgres:16
pip install -r requirements-dev.txt
playwright install chromium
TEST_DATABASE_URL=postgresql://postgres:postgres@127.0.0.1:5433/postgres pytest --cov=.
```

## Docker

Build and run the image with a local `.env` file:

```bash
docker build -t quote-scraper .
docker run --env-file .env -p 8000:8000 quote-scraper
```

## Deploy (free, database does not expire)

Use a free [Neon](https://neon.com) Postgres database and a Render web service
(runtime: Docker, instance type: Free). Do not use Render's free Postgres: it is
deleted after about 30 days.

In Render, set these environment variables:

- `DATABASE_URL`: the Neon connection string with connection pooling turned off.
- `SCRAPE_API_KEY`: a long random secret. Share it only with authorized clients.

Render provides `PORT` automatically. A free Render service sleeps after 15
minutes without traffic, so the first request afterwards takes about a minute.

Do not commit `.env`. Only `.env.example` belongs in the repository.

## Project layout

- `main.py`: FastAPI application, lifecycle, and API route
- `config.py`: environment configuration
- `database.py`: PostgreSQL pool, schema, quotes, and scrape jobs
- `models.py`: Pydantic validation and scrape request models
- `scraper.py`: configurable Playwright scraping and database inserts
- `urlsafety.py`: blocks private network targets
- `tests/`: API, scraper and helper tests
