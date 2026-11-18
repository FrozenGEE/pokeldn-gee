"""A network proxy from Settings (HTTP, HTTPS or SOCKS5) for every download the app makes.

urllib handles an HTTP or HTTPS proxy by itself (`ProxyHandler`, which issues CONNECT for an https
target). SOCKS5 has no such handler, so a small `http.client` connection opens the tunnel first and TLS
wraps the tunnelled socket as usual. No authentication is offered: a local proxy (Clash, v2rayN) has
none, and a password would have to sit in settings.json in plain text.

`install(text)` runs once at launch and again when the card's field changes; the download paths build
their openers with `opener()`, so a proxy set later still applies to them.
"""
from __future__ import annotations

import functools
import http.client
import socket
import ssl
import struct
import urllib.parse
import urllib.request

# Default ports; socks5h resolves the target at the proxy, as socks5 does here.
DEFAULT_PORTS = {"http": 80, "https": 443, "socks5": 1080, "socks5h": 1080}
_address: tuple[str, str, int] | None = None


def parse(text: str) -> tuple[str, str, int] | None:
    """(scheme, host, port) of `text`; None when empty. ValueError when it is not a proxy address."""
    value = (text or "").strip()
    if not value:
        return None
    if "://" not in value:
        value = "http://" + value
    parts = urllib.parse.urlsplit(value)
    scheme = (parts.scheme or "http").lower()
    if scheme not in DEFAULT_PORTS:
        raise ValueError(f"unknown proxy scheme {scheme!r}")
    if "@" in parts.netloc:
        raise ValueError("a proxy with a password is not supported")
    host = parts.hostname
    try:
        port = parts.port or DEFAULT_PORTS[scheme]
    except ValueError as exc:
        raise ValueError("the proxy port is not a number") from exc
    if not host:
        raise ValueError("the proxy address has no host")
    return scheme, host, port


def install(text: str) -> None:
    """Use `text` as the proxy from now on (empty is a direct connection); ValueError when it is bad."""
    global _address
    _address = parse(text)
    urllib.request.install_opener(opener())


def current() -> tuple[str, str, int] | None:
    return _address


def socks() -> bool:
    return _address is not None and _address[0] in ("socks5", "socks5h")


def handlers(context: ssl.SSLContext | None = None) -> list:
    """urllib handlers for the installed proxy: a ProxyHandler, or the SOCKS5 connection handler."""
    if _address is None:
        return []
    scheme, host, port = _address
    if scheme in ("socks5", "socks5h"):
        return [_SocksHandler(_address, context)]
    url = f"{scheme}://{host}:{port}"
    return [urllib.request.ProxyHandler({"http": url, "https": url})]


def opener(*extra, context: ssl.SSLContext | None = None) -> urllib.request.OpenerDirector:
    """An opener with the proxy handlers and `extra` (a redirect handler, say) added."""
    found = handlers(context)
    if context is not None and not socks():
        found.append(urllib.request.HTTPSHandler(context=context))
    return urllib.request.build_opener(*found, *extra)


# --- SOCKS5 --------------------------------------------------------------------------------------------

def _recv(sock: socket.socket, count: int) -> bytes:
    data = bytearray()
    while len(data) < count:
        chunk = sock.recv(count - len(data))
        if not chunk:
            raise OSError("the proxy closed the connection")
        data += chunk
    return bytes(data)


def _target(host: str, port: int) -> bytes:
    """The SOCKS5 address of `host`: an IPv4, an IPv6 or a domain name the proxy resolves."""
    try:
        return b"\x01" + socket.inet_aton(host) + struct.pack(">H", port)
    except OSError:
        pass
    try:
        return b"\x04" + socket.inet_pton(socket.AF_INET6, host) + struct.pack(">H", port)
    except OSError:
        pass
    name = host.encode("idna")
    return b"\x03" + bytes([len(name)]) + name + struct.pack(">H", port)


def connect(address: tuple[str, str, int], host: str, port: int, timeout=None) -> socket.socket:
    """A socket tunnelled to host:port through the SOCKS5 proxy at `address`."""
    _, proxy_host, proxy_port = address
    sock = socket.create_connection((proxy_host, proxy_port), timeout)
    try:
        sock.sendall(b"\x05\x01\x00")     # version 5, one method: no authentication
        version, method = _recv(sock, 2)
        if version != 5 or method != 0:
            raise OSError("the SOCKS5 proxy refused an unauthenticated connection")
        sock.sendall(b"\x05\x01\x00" + _target(host, port))
        version, status, _, kind = _recv(sock, 4)
        if version != 5 or status != 0:
            raise OSError(f"the SOCKS5 proxy refused the connection ({status})")
        if kind == 1:
            _recv(sock, 4)
        elif kind == 4:
            _recv(sock, 16)
        elif kind == 3:
            _recv(sock, _recv(sock, 1)[0])
        else:
            raise OSError("the SOCKS5 proxy answered with an unknown address")
        _recv(sock, 2)                   # the port it bound
        return sock
    except OSError:
        sock.close()
        raise


class _SocksHTTPConnection(http.client.HTTPConnection):
    def __init__(self, *args, address, **kwargs):
        self._proxy = address
        super().__init__(*args, **kwargs)

    def connect(self):
        self.sock = connect(self._proxy, self.host, self.port, self.timeout)


class _SocksHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, *args, address, **kwargs):
        self._proxy = address
        super().__init__(*args, **kwargs)

    def connect(self):
        raw = connect(self._proxy, self.host, self.port, self.timeout)
        context = self._context or ssl.create_default_context()
        self.sock = context.wrap_socket(raw, server_hostname=self.host)


class _SocksHandler(urllib.request.AbstractHTTPHandler):
    """Every request goes through the SOCKS5 proxy; TLS wraps the tunnelled socket."""

    def __init__(self, address, context: ssl.SSLContext | None = None):
        super().__init__()
        self._address = address
        self._context = context

    def http_open(self, req):
        return self.do_open(functools.partial(_SocksHTTPConnection, address=self._address), req)

    def https_open(self, req):
        return self.do_open(functools.partial(_SocksHTTPSConnection, address=self._address,
                                              context=self._context), req)
