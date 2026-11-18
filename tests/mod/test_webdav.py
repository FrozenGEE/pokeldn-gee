"""pokeldn_mod.webdav: the transport, and a cloud round trip through pokeldn.app.backup's own archive.

The archive must stay the official one: no console keys, no plugin code, and no WebDAV password in
settings.json.
"""
import base64
import http.server
import json
import threading
import zipfile

import pytest

from pokeldn_mod import webdav
from pokeldn.app import backup, paths
from pokeldn.app import settings as settings_module


def test_a_download_follows_the_servers_redirect_and_drops_the_account_across_hosts():
    """Nutstore and Nextcloud behind a CDN answer a GET with a signed link to the file."""
    import urllib.request

    request = urllib.request.Request("https://dav.example/pokeldn-backup.zip",
                                     headers={"Authorization": "Basic abc", "User-Agent": "pokeldn-webdav"})
    fresh = webdav._Redirect().redirect_request(request, None, 302, "Found", {},
                                                "https://cdn.example/pokeldn-backup.zip?sig=1")
    assert fresh.full_url.startswith("https://cdn.example/pokeldn-backup.zip")
    assert "Authorization" not in fresh.headers


def test_a_redirect_keeps_the_account_on_the_same_host():
    import urllib.request

    request = urllib.request.Request("https://dav.example/pokeldn-backup.zip",
                                     headers={"Authorization": "Basic abc"})
    fresh = webdav._Redirect().redirect_request(request, None, 302, "Found", {},
                                                "https://dav.example/files/pokeldn-backup.zip")
    assert fresh.headers.get("Authorization") == "Basic abc"


@pytest.mark.parametrize("method, url", [
    ("PUT", "https://cdn.example/x"),        # urllib would turn the upload into a GET
    ("PROPFIND", "https://cdn.example/x"),
    ("GET", "http://cdn.example/x"),         # never downgrade to plain HTTP
])
def test_another_redirect_is_refused(method, url):
    import urllib.request

    request = urllib.request.Request("https://dav.example/x", data=b"x" if method == "PUT" else None,
                                     method=method, headers={"Authorization": "Basic abc"})
    with pytest.raises(webdav.WebDAVError):
        webdav._Redirect().redirect_request(request, None, 302, "Found", {}, url)


class Handler(http.server.BaseHTTPRequestHandler):
    files: dict = {}
    user = "ash"
    password = "pikachu"

    def log_message(self, *args):
        pass

    def _authorised(self) -> bool:
        expected = "Basic " + base64.b64encode(f"{self.user}:{self.password}".encode()).decode()
        if self.headers.get("Authorization") != expected:
            self.send_response(401)
            self.send_header("WWW-Authenticate", 'Basic realm="dav"')
            self.send_header("Content-Length", "0")
            self.end_headers()
            return False
        return True

    def _body(self) -> bytes:
        return self.rfile.read(int(self.headers.get("Content-Length") or 0))

    def do_PROPFIND(self):
        self._body()   # read the request before a 401: a reset while the body is in flight hides the status
        if not self._authorised():
            return
        if self.path == "/redirect/":
            self.send_response(302)
            self.send_header("Location", "/dav/")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if self.path != "/dav/":
            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        body = b'<?xml version="1.0"?><d:multistatus xmlns:d="DAV:"/>'
        self.send_response(207)
        self.send_header("Content-Type", "application/xml")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_PUT(self):
        data = self._body()   # same: the whole PUT is read even when the account is refused
        if not self._authorised():
            return
        self.files[self.path] = data
        self.send_response(201)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):
        if not self._authorised():
            return
        data = self.files.get(self.path)
        if data is None:
            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


@pytest.fixture
def dav():
    Handler.files = {}
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}/dav/"
    finally:
        server.shutdown()
        server.server_close()


@pytest.fixture
def home(tmp_path, monkeypatch):
    folders = {}
    for name in ("POKEMON", "RECEIVED", "BANK", "SAVES", "GTS", "MACROS"):
        folders[name] = tmp_path / "home" / name.lower()
        folders[name].mkdir(parents=True)
        monkeypatch.setattr(paths, name, folders[name])
    data = tmp_path / "data"
    data.mkdir()
    monkeypatch.setattr(paths, "DATA", data)
    monkeypatch.setattr(settings_module, "PATH", data / "settings.json")
    monkeypatch.setattr(settings_module, "STAGED", data / "settings.restore.json")
    (data / "settings.json").write_text(json.dumps({"ot": "ASH"}))
    return tmp_path, folders, data


def test_normalize():
    assert webdav.normalize(" https://example.com/dav ") == "https://example.com/dav/"
    assert webdav.normalize("http://127.0.0.1:1234/dav/") == "http://127.0.0.1:1234/dav/"
    for address in ("", "ftp://example.com/dav/", "http://example.com/dav/",
                    "https://ash:pikachu@example.com/dav/", "https://example.com/dav/pokeldn-backup.zip"):
        with pytest.raises(webdav.WebDAVError):
            webdav.normalize(address)


def test_probe_upload_and_download(dav, tmp_path):
    assert webdav.probe(dav, "ash", "pikachu") == dav
    with pytest.raises(webdav.WebDAVError) as error:
        webdav.probe(dav, "ash", "wrong")
    assert error.value.status == 401
    with pytest.raises(webdav.WebDAVError) as error:
        webdav.probe(dav + "missing/", "ash", "pikachu")
    assert error.value.status == 404
    with pytest.raises(webdav.WebDAVError) as error:
        webdav.probe(dav.rsplit("/dav/", 1)[0] + "/redirect/", "ash", "pikachu")
    assert error.value.status == 302

    source = tmp_path / "backup.zip"
    source.write_bytes(b"PK\x03\x04" + b"x" * (3 << 20))   # a body larger than one read block
    assert webdav.upload(source, dav, "ash", "pikachu") == dav + webdav.NAME
    dest = tmp_path / "downloaded.zip"
    webdav.download(dav, dest, "ash", "pikachu")
    assert dest.read_bytes() == source.read_bytes()
    with pytest.raises(webdav.WebDAVError) as error:
        webdav.download(dav, tmp_path / "none.zip", "ash", "pikachu", name="missing.zip")
    assert error.value.status == 404


def test_a_cloud_round_trip_uses_the_official_archive(home, dav, tmp_path):
    _, folders, data = home
    (folders["BANK"] / "frlg").mkdir()
    (folders["BANK"] / "frlg" / "Mew.pk3").write_bytes(b"\x01" * 80)
    (folders["SAVES"] / "prod.keys").write_text("header_key = 00")
    (data / "plugins" / "evil").mkdir(parents=True)
    (data / "plugins" / "evil" / "plugin.py").write_text("print('x')")

    made = tmp_path / "made.zip"
    summary = backup.create(made)
    with zipfile.ZipFile(made) as archive:
        names = set(archive.namelist())
    assert "bank/frlg/Mew.pk3" in names
    assert not any(name.endswith(".keys") for name in names)
    assert not any(name.startswith("plugins/") for name in names)

    webdav.upload(made, dav, "ash", "pikachu")
    (folders["BANK"] / "frlg" / "Mew.pk3").unlink()

    downloaded = tmp_path / "downloaded.zip"
    webdav.download(dav, downloaded, "ash", "pikachu")
    restored = backup.restore(downloaded, safety=tmp_path / "before.zip")
    assert restored.files == summary.files
    assert (folders["BANK"] / "frlg" / "Mew.pk3").read_bytes() == b"\x01" * 80


def test_the_password_is_not_a_setting(tmp_path, monkeypatch):
    monkeypatch.setattr(settings_module, "PATH", tmp_path / "settings.json")
    settings = settings_module.Settings(webdav_url="https://example.com/dav/", webdav_user="ash")
    settings.save()
    data = json.loads((tmp_path / "settings.json").read_text())
    assert data["webdav_url"] == "https://example.com/dav/"
    assert data["webdav_user"] == "ash"
    assert "webdav_password" not in data


def test_leaving_the_fields_writes_the_config_to_settings_json(tmp_path, monkeypatch):
    """The card saves the address and account on blur, so a restart keeps them; the password stays out."""
    pytest.importorskip("flet")
    from types import SimpleNamespace

    from pokeldn_mod import settings_ext

    monkeypatch.setattr(settings_module, "PATH", tmp_path / "settings.json")
    settings = settings_module.Settings()
    card = settings_ext.WebDAVCard(SimpleNamespace(app=SimpleNamespace(settings=settings), shown=False))
    card.url.value, card.user.value, card.password.value = " https://dav.example/pokeldn/ ", "ash", "pikachu"
    card._save_config(None)
    data = json.loads((tmp_path / "settings.json").read_text(encoding="utf-8"))
    assert data["webdav_url"] == "https://dav.example/pokeldn/"
    assert data["webdav_user"] == "ash"
    assert "webdav_password" not in data


def test_the_cloud_buttons_read_local_to_cloud_cloud_to_local_then_save_and_test():
    pytest.importorskip("flet")
    from types import SimpleNamespace

    from pokeldn_mod import settings_ext

    view = SimpleNamespace(app=SimpleNamespace(settings=settings_module.Settings()), shown=False)
    card = settings_ext.WebDAVCard(view)
    assert [button.content for button in card.buttons] == ["Local to cloud", "Cloud to local", "Save and test"]


def test_the_settings_hook_adds_the_fork_cards():
    pytest.importorskip("flet")
    from types import SimpleNamespace

    from pokeldn_mod import settings_ext

    view = SimpleNamespace(app=SimpleNamespace(settings=settings_module.Settings()), shown=False)
    view.column = __import__("flet").Column()
    settings_ext.install(view)
    settings_ext.install(view)
    assert len(view.column.controls) == 4          # WebDAV, GitHub accelerator, Default markings, Navigation
    assert len(settings_ext.controls(view)) == 4


def test_the_card_is_found_by_settings_search(tmp_path, monkeypatch):
    """Settings 0.63+ keeps (search text, control) pairs; the fork's card must join that list."""
    ft = pytest.importorskip("flet")
    from types import SimpleNamespace

    from gui.views.settings import SettingsView

    monkeypatch.setattr(settings_module, "PATH", tmp_path / "settings.json")
    monkeypatch.setattr(ft.BaseControl, "update", lambda self: None)
    app = SimpleNamespace(settings=settings_module.Settings(), update=None, update_state="",
                          update_listeners=[], picker=None, page=None, ui=lambda fn: fn())
    view = SettingsView(app)

    def texts():
        found, stack = [], list(view.column.controls)
        while stack:
            control = stack.pop(0)
            if isinstance(control, ft.Text) and control.value:
                found.append(control.value)
            stack += [c for c in (getattr(control, "controls", None) or [getattr(control, "content", None)])
                      if isinstance(c, ft.Control)]
        return found

    view._search(SimpleNamespace(control=SimpleNamespace(value="webdav")))
    assert "WebDAV cloud backup" in texts()
