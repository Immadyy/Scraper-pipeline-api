"""Guard against server-side request forgery through user-supplied URLs."""
import asyncio
import ipaddress
import socket
from urllib.parse import urlsplit


async def is_public_url(url: str) -> bool:
    """Return True only if every address the host resolves to is public."""
    host = urlsplit(url).hostname
    if not host:
        return False
    try:
        results = await asyncio.get_running_loop().getaddrinfo(
            host, None, type=socket.SOCK_STREAM
        )
    except (socket.gaierror, UnicodeError):
        return False
    return all(
        ipaddress.ip_address(result[4][0].split("%")[0]).is_global
        for result in results
    )
