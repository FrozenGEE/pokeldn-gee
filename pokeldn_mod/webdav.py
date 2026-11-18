"""A WebDAV folder that holds one pokeldn-backup.zip (docs/mod/webdav.md).

Only the transport lives here. The archive is pokeldn.app.backup's, so it holds exactly what the
local Back up writes: the player's settings, Pokemon, bank, saves, GTS listings and macros, and never
the console keys or plugin code. The account and password are passed in for one call; this module
never writes the password anywhere.
"""
from __future__ import annotations

import base64
import ssl
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

NAME = "pokeldn-backup.zip"
MAX_BYTES = 8 << 30
LOCAL = ("127.0.0.1", "localhost", "::1")
PROPFIND = (b'<?xml version="1.0" encoding="utf-8"?>'
            b'<d:propfind xmlns:d="DAV:"><d:prop><d:resourcetype/></d:prop></d:propfind>')


class WebDAVError(Exception):
    """A sentence for the player; `status` is the server's answer, 0 when it did not answer."""

    def __init__(self, message: str, status: int = 0) -> None:
        super().__init__(message)
        self.status = status


class _Redirect(urllib.request.HTTPRedirectHandler):
    """A download may follow the server's redirect: some services (Nutstore, Nextcloud behind a CDN)
    hand a GET to a signed CDN address. Anything else may not, since urllib would turn a PUT into a GET,
    and the account is dropped when the host changes."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if req.get_method() not in ("GET", "HEAD"):
            raise WebDAVError(f"The server redirected to {newurl}; use that address instead.", code)
        target = urllib.parse.urlsplit(newurl)
        if target.scheme != "https" or target.username or target.password:
            raise WebDAVError(f"The server redirected to {newurl}; use that address instead.", code)
        fresh = super().redirect_request(req, fp, code, msg, headers, newurl)
        if fresh is not None and target.hostname != urllib.parse.urlsplit(req.full_url).hostname:
            fresh.remove_header("Authorization")
        return fresh


# The name stays for callers that imported it; downloads follow redirects now.
_NoRedirect = _Redirect


def _opener() -> urllib.request.OpenerDirector:
    from pokeldn_mod import proxy
    return proxy.opener(_Redirect)     # the Settings proxy, when one is set


_MESSAGES = {
    401: "The server refused the account or the password.",
    403: "The server refused this account access to the folder.",
    404: "The folder, or the backup file in it, was not found.",
    405: "The server does not allow this action in that folder.",
    409: "The folder's parent does not exist.",
    507: "The server has no room for the backup.",
}


def _http_error(status: int) -> WebDAVError:
    return WebDAVError(_MESSAGES.get(status, f"The server answered HTTP {status}."), status)


def _headers(user: str, password: str, extra: dict | None = None) -> dict:
    headers = {"User-Agent": "pokeldn-webdav"}
    if user or password:
        token = base64.b64encode(f"{user}:{password}".encode("utf-8")).decode("ascii")
        headers["Authorization"] = f"Basic {token}"
    if extra:
        headers.update(extra)
    return headers


def _open(method: str, url: str, user: str, password: str, data=None,
          headers: dict | None = None, timeout: float = 30.0):
    request = urllib.request.Request(url, data=data, method=method,
                                     headers=_headers(user, password, headers))
    try:
        return _opener().open(request, timeout=timeout)
    except WebDAVError:
        raise
    except urllib.error.HTTPError as error:
        status = error.code
        try:
            error.read(1 << 16)
        except OSError:
            pass
        finally:
            error.close()
        raise _http_error(status) from error
    except urllib.error.URLError as error:
        reason = getattr(error, "reason", error)
        if isinstance(reason, ssl.SSLError):
            raise WebDAVError("The server's certificate could not be verified.") from error
        raise WebDAVError(f"The server did not answer: {reason}") from error
    except (TimeoutError, OSError) as error:
        raise WebDAVError(f"The server did not answer: {error}") from error


def normalize(address: str) -> str:
    """The folder's HTTPS address, ending in a slash; an http address only on this computer."""
    text = (address or "").strip()
    if not text:
        raise WebDAVError("Enter the WebDAV folder's address.")
    parts = urllib.parse.urlsplit(text)
    if parts.scheme not in ("http", "https"):
        raise WebDAVError("The address must begin with https://.")
    if not parts.hostname:
        raise WebDAVError("The address has no server name.")
    if parts.username or parts.password:
        raise WebDAVError("Put the account in the account field, not in the address.")
    if parts.scheme == "http" and parts.hostname not in LOCAL:
        raise WebDAVError("Use https:// for a server on another computer: "
                          "an http address sends the password in clear text.")
    path = parts.path or "/"
    if path.lower().endswith(".zip"):
        raise WebDAVError("Enter the folder's address, not the backup file's.")
    if not path.endswith("/"):
        path += "/"
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, path, "", ""))


def probe(address: str, user: str = "", password: str = "", timeout: float = 15.0) -> str:
    """The normalized folder address; WebDAVError when it is missing or refuses the account."""
    url = normalize(address)
    if password and not user:
        raise WebDAVError("Enter the account that goes with the password.")
    try:
        with _open("PROPFIND", url, user, password, data=PROPFIND,
                   headers={"Depth": "0", "Content-Type": "application/xml; charset=utf-8"},
                   timeout=timeout) as reply:
            reply.read(1 << 20)
    except WebDAVError as error:
        if error.status == 404:
            raise WebDAVError("The folder does not exist. Create it on the server first.", 404) from error
        raise
    return url


def upload(archive: str | Path, address: str, user: str = "", password: str = "",
           name: str = NAME, timeout: float = 300.0) -> str:
    """PUTs `archive` into the folder as `name`, replacing the file there; -> its address."""
    url = normalize(address)
    path = Path(archive)
    size = path.stat().st_size
    if size > MAX_BYTES:
        raise WebDAVError("The backup is larger than this app uploads.")
    target = urllib.parse.urljoin(url, name)
    with path.open("rb") as body:
        with _open("PUT", target, user, password, data=body,
                   headers={"Content-Type": "application/zip", "Content-Length": str(size)},
                   timeout=timeout) as reply:
            reply.read(1 << 16)
    return target


def download(address: str, dest: str | Path, user: str = "", password: str = "",
             name: str = NAME, timeout: float = 300.0) -> Path:
    """GETs `name` from the folder into `dest`; a partial file is removed on any failure."""
    url = normalize(address)
    target = urllib.parse.urljoin(url, name)
    dest = Path(dest)
    temporary = dest.with_name(f".{dest.name}.part")
    try:
        with _open("GET", target, user, password, timeout=timeout) as reply, temporary.open("wb") as out:
            total = int(reply.headers.get("Content-Length") or 0)
            if total > MAX_BYTES:
                raise WebDAVError("The backup on the server is larger than this app accepts.")
            done = 0
            while True:
                chunk = reply.read(1 << 20)
                if not chunk:
                    break
                done += len(chunk)
                if done > MAX_BYTES:
                    raise WebDAVError("The backup on the server is larger than this app accepts.")
                out.write(chunk)
        temporary.replace(dest)
    except WebDAVError as error:
        temporary.unlink(missing_ok=True)
        if error.status == 404:
            raise WebDAVError(f"There is no {name} in that folder.", 404) from error
        raise
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise
    return dest
