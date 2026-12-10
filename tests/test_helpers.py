import asyncio

import pytest
from pydantic import ValidationError

from config import _clean_database_url
from models import QuoteItem
from urlsafety import is_public_url


def test_channel_binding_is_removed():
    url = "postgresql://u:p@host/db?sslmode=require&channel_binding=require"
    assert _clean_database_url(url) == "postgresql://u:p@host/db?sslmode=require"


@pytest.mark.parametrize(
    "url, public",
    [
        ("http://8.8.8.8/", True),
        ("http://127.0.0.1/", False),
        ("http://10.0.0.5/", False),
        ("http://169.254.169.254/latest/meta-data/", False),
        ("http://[::1]/", False),
        ("http://localhost/", False),
        ("http://no-such-host.invalid/", False),
    ],
)
def test_is_public_url(url, public):
    assert asyncio.run(is_public_url(url)) is public


@pytest.mark.parametrize("quote, by", [("", "a"), ("q", "")])
def test_empty_quote_or_author_is_invalid(quote, by):
    with pytest.raises(ValidationError):
        QuoteItem(quote=quote, by=by, tags=[])
