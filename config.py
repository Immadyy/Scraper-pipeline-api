import os
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from dotenv import load_dotenv

load_dotenv()



def _clean_database_url(url: str) -> str:
    """Drop channel_binding: hosts such as Neon add it, but asyncpg rejects it."""
    parts = urlsplit(url.strip())
    query = [(k, v) for k, v in parse_qsl(parts.query) if k != "channel_binding"]
    return urlunsplit(parts._replace(query=urlencode(query)))


DATABASE_URL = _clean_database_url(os.environ["DATABASE_URL"])
HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", "8000"))
SCRAPE_PAGES = int(os.getenv("SCRAPE_PAGES", "5"))
SCRAPE_API_KEY = os.getenv("SCRAPE_API_KEY")
# Only for local development and tests: lets the scraper visit private addresses.
ALLOW_PRIVATE_TARGETS = os.getenv("ALLOW_PRIVATE_TARGETS", "false").lower() == "true"
