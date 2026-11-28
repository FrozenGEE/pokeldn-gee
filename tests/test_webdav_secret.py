"""The WebDAV password is saved as AES-256-GCM ciphertext, never as plaintext."""
from types import SimpleNamespace

import pytest

from pokeldn_mod import webdav_secret


def test_the_password_round_trips_and_the_stored_form_holds_no_plaintext(tmp_path, monkeypatch):
    monkeypatch.setattr(webdav_secret, "KEY_FILE", tmp_path / "webdav.key")
    blob = webdav_secret.encrypt("s3cret-pw")
    assert blob.startswith("v1:") and "s3cret-pw" not in blob
    assert webdav_secret.decrypt(blob) == "s3cret-pw"
    again = webdav_secret.encrypt("s3cret-pw")
    assert again != blob                # a fresh salt and nonce every save
    assert webdav_secret.decrypt(again) == "s3cret-pw"
    assert webdav_secret.decrypt(blob[:-2] + "AA") == ""   # damaged or another key: empty
    assert webdav_secret.decrypt("") == "" and webdav_secret.encrypt("") == ""


def test_the_webdav_card_shows_the_saved_password_as_dots_and_saves_it_encrypted(tmp_path, monkeypatch):
    pytest.importorskip("flet")
    from pokeldn.app.settings import Settings
    from pokeldn_mod import settings_ext
    monkeypatch.setattr(webdav_secret, "KEY_FILE", tmp_path / "webdav.key")
    settings = Settings()
    settings.webdav_secret = webdav_secret.encrypt("old-pw")
    saved = []
    settings.save = lambda: saved.append(settings.webdav_secret)
    view = SimpleNamespace(app=SimpleNamespace(settings=settings), shown=False)
    card = settings_ext.WebDAVCard(view)
    assert card.password.value == "old-pw" and card.password.password is True
    assert not card.password.can_reveal_password and not card.password.hint_text
    card.password.value = "new-pw"
    card._save_secret()
    assert "new-pw" not in settings.webdav_secret
    assert webdav_secret.decrypt(settings.webdav_secret) == "new-pw"
    assert saved and saved[-1] == settings.webdav_secret


def test_the_address_box_shows_the_example_as_text_without_saving_it(tmp_path, monkeypatch):
    """The example address is real, editable text in the box; leaving it untouched keeps the setting
    empty, while a typed address is saved."""
    pytest.importorskip("flet")
    from pokeldn.app.settings import Settings
    from pokeldn_mod import settings_ext
    monkeypatch.setattr(webdav_secret, "KEY_FILE", tmp_path / "webdav.key")
    settings = Settings()
    settings.save = lambda: None
    view = SimpleNamespace(app=SimpleNamespace(settings=settings), shown=False)
    card = settings_ext.WebDAVCard(view)
    assert card.url.value == settings_ext.DEFAULT_ADDRESS
    card._save_config()
    assert settings.webdav_url == ""
    card.url.value = "https://nas.example.com/remote.php/dav/files/ash/pokeldn/"
    card._save_config()
    assert settings.webdav_url == card.url.value
