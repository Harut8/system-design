"""Fetch a user-supplied URL without handing the caller your network position.

Resolve once, check every address, connect to the checked address, never follow redirects,
cap time and size. Use together with an egress proxy, not instead of one (security/01).
Standard library only.
"""

import http.client
import ipaddress
import socket
import ssl
import time
from urllib.parse import urlsplit

NAT64 = ipaddress.ip_network("64:ff9b::/96")


class Blocked(ValueError):
    pass


def is_public(address: str) -> bool:
    ip = ipaddress.ip_address(address)
    if ip.version == 6:
        # These IPv6 forms carry an IPv4 destination; judge that one.
        embedded = ip.ipv4_mapped or ip.sixtofour or (ip.teredo[1] if ip.teredo else None)
        if embedded is None and ip in NAT64:
            embedded = ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
        if embedded is not None:
            ip = embedded
    return ip.is_global and not ip.is_multicast


def resolve_public(host: str, port: int) -> str:
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError) as e:
        raise Blocked("cannot resolve host") from e
    addresses = [info[4][0] for info in infos]
    # One private answer among public ones is an attack or a misconfiguration: refuse all.
    if not addresses or not all(is_public(a) for a in addresses):
        raise Blocked("destination not allowed")
    return addresses[0]


class PinnedHTTPSConnection(http.client.HTTPSConnection):
    """Connects to a fixed IP while still verifying the certificate for the hostname."""

    def __init__(self, host: str, ip: str, port: int, timeout: float):
        self._ctx = ssl.create_default_context()
        super().__init__(host, port, timeout=timeout, context=self._ctx)
        self._ip = ip

    def connect(self) -> None:
        raw = socket.create_connection((self._ip, self.port), self.timeout)
        self.sock = self._ctx.wrap_socket(raw, server_hostname=self.host)


def fetch(url: str, *, timeout: float = 3.0, deadline: float = 10.0, max_bytes: int = 1_000_000) -> tuple[int, bytes]:
    try:
        parts = urlsplit(url)
        port = parts.port or 443
    except ValueError as e:
        raise Blocked("malformed URL") from e
    if parts.scheme != "https" or not parts.hostname or port != 443:
        raise Blocked("only https on port 443")
    if parts.username is not None or parts.password is not None:
        raise Blocked("credentials in URL")

    ip = resolve_public(parts.hostname, port)
    conn = PinnedHTTPSConnection(parts.hostname, ip, port, timeout)
    stop_at = time.monotonic() + deadline
    try:
        path = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
        conn.request("GET", path, headers={"User-Agent": "link-preview/1"})
        resp = conn.getresponse()
        if 300 <= resp.status < 400:
            raise Blocked("redirects not followed")
        body = bytearray()
        # read1 returns after one socket read, so a slow drip cannot outrun the deadline check.
        while chunk := resp.read1(65536):
            body += chunk
            if len(body) > max_bytes:
                raise Blocked("response too large")
            if time.monotonic() > stop_at:
                raise Blocked("deadline exceeded")
        return resp.status, bytes(body)
    finally:
        conn.close()
