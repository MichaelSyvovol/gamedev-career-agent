from __future__ import annotations

import ipaddress
import re
from urllib.parse import urlsplit

_PRIVATE_SUFFIXES = (".localhost", ".local", ".internal")
_NUMERIC_LABEL = re.compile(r"0x[0-9a-f]+|[0-9]+")  # inet_aton-style IPv4 forms: 127.1, 0x7f.0.0.1, 0177.0.0.1


def public_https(url) -> bool:
    """Literal check only (no DNS): https, a dotted non-IP host, no userinfo, not a local-looking name."""
    if not isinstance(url, str):
        return False
    try:
        u = urlsplit(url.strip())
        host = (u.hostname or "").lower().rstrip(".")
        u.port  # noqa: B018 - raises ValueError on a bad port
    except ValueError:
        return False
    if u.scheme != "https" or "@" in u.netloc or not host or "." not in host:
        return False
    if all(_NUMERIC_LABEL.fullmatch(l) for l in host.split(".")):
        return False
    if host == "localhost" or host.endswith(_PRIVATE_SUFFIXES):
        return False
    try:
        ipaddress.ip_address(host)
        return False
    except ValueError:
        return True
