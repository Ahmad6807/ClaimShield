"""Validation helpers for externally supplied URLs.

These checks defend against server-side request forgery (SSRF) when a user
supplied value is later used as the target of an outbound HTTP request.
"""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlparse

from app.utils.errors import UnprocessableError


_BLOCKED_HOSTS = {"localhost", "127.0.0.1", "::1", "0.0.0.0"}


def validate_external_url(value: str | None, *, field: str = "url") -> str | None:
    """Return ``value`` unchanged when it is a safe http(s) URL.

    Raises ``UnprocessableError`` otherwise. The check resolves the host so a
    hostname that points at a private/loopback address is rejected even when
    it is not an IP literal.
    """

    if not value:
        return None
    parsed = urlparse(value.strip())
    if parsed.scheme not in ("http", "https") or not parsed.netloc or not parsed.hostname:
        raise UnprocessableError(f"{field} must be an http(s) URL")
    host = parsed.hostname.lower()
    if host in _BLOCKED_HOSTS or host.endswith(".local") or host.endswith(".internal"):
        raise UnprocessableError(f"{field} must not point to a local host")
    # Reject userinfo tricks (user@host) that can hide the real target.
    if parsed.username or parsed.password:
        raise UnprocessableError(f"{field} must not contain credentials")
    try:
        address = ipaddress.ip_address(host)
        addresses = [address]
    except ValueError:
        try:
            infos = socket.getaddrinfo(host, None)
        except socket.gaierror as exc:
            raise UnprocessableError(f"{field} host could not be resolved") from exc
        addresses = []
        for info in infos:
            try:
                addresses.append(ipaddress.ip_address(info[4][0]))
            except ValueError:
                continue
    for address in addresses:
        if (
            address.is_private
            or address.is_loopback
            or address.is_link_local
            or address.is_reserved
            or address.is_multicast
            or address.is_unspecified
        ):
            raise UnprocessableError(f"{field} must not point to a private address")
    return value