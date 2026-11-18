"""The bundled Simplified Chinese pack: seeded, enabled once, and never overriding a later choice."""
import json
from pathlib import Path

import pytest

from pokeldn import plugins
from pokeldn.app import plugin_sources
from pokeldn.app import settings as settings_module
from pokeldn_mod import bundled


def make_bundle(tmp_path, version="1.0.6"):
    bundle = tmp_path / "bundled"
    pack = bundle / "community-zh-hans"
    pack.mkdir(parents=True)
    (pack / "plugin.toml").write_text(
        f'id = "community-zh-hans"\nversion = "{version}"\napi = "1.9"\n'
        f'locale = "zh-Hans"\nstrings = "strings.toml"\n', encoding="utf-8")
    (pack / "strings.toml").write_text('"hello" = "你好"\n', encoding="utf-8")
    listing = bundle / "pokeldn-source.json"
    listing.write_text(json.dumps({"schema": 1, "name": "中文语言包", "plugins": []}), encoding="utf-8")
    return bundle, listing


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setattr(plugins, "folder", lambda: tmp_path / "plugins")
    monkeypatch.setattr(settings_module, "PATH", tmp_path / "settings.json")
    bundle, listing = make_bundle(tmp_path)
    monkeypatch.setattr(bundled, "HERE", bundle)
    monkeypatch.setattr(bundled, "LISTING", listing)
    return tmp_path


def test_the_pack_is_seeded_and_selected_once(home):
    settings = settings_module.Settings()
    bundled.ensure(settings)
    target = home / "plugins" / "community-zh-hans"
    assert (target / "plugin.toml").is_file()
    assert (home / "plugins" / ".bundled.json").is_file()
    assert settings.bundled_zh_seeded
    assert settings.app_language == "community-zh-hans"
    assert "community-zh-hans" in settings.plugins
    assert plugin_sources._cache_file(bundled.SOURCE).is_file()


def test_a_later_choice_of_english_is_kept(home):
    settings = settings_module.Settings()
    bundled.ensure(settings)
    settings.app_language = ""
    settings.save()
    bundled.ensure(settings)
    assert settings.app_language == ""


def test_a_newer_installed_pack_is_kept(home):
    settings = settings_module.Settings()
    bundled.ensure(settings)
    target = home / "plugins" / "community-zh-hans" / "plugin.toml"
    target.write_text('id = "community-zh-hans"\nversion = "9.0.0"\napi = "1.9"\n'
                      'locale = "zh-Hans"\nstrings = "strings.toml"\n', encoding="utf-8")
    bundled.ensure(settings)
    assert 'version = "9.0.0"' in target.read_text(encoding="utf-8")


def test_a_missing_bundle_changes_nothing(home, monkeypatch):
    monkeypatch.setattr(bundled, "HERE", home / "empty")
    settings = settings_module.Settings()
    bundled.ensure(settings)
    assert not settings.bundled_zh_seeded
    assert settings.app_language == ""


@pytest.mark.parametrize("folder", ["community-zh-hans", "community-zh-hant"])
def test_the_shipped_pack_parses(folder):
    """A duplicate or malformed key would make the app fall back to English at startup."""
    import tomllib
    pack = Path(bundled.__file__).with_name("bundled") / folder
    for name in ("plugin.toml", "strings.toml", "messages.toml", "templates.toml", "help.toml"):
        with open(pack / name, "rb") as handle:
            tomllib.load(handle)
    meta = tomllib.loads((pack / "plugin.toml").read_text(encoding="utf-8"))
    assert meta["id"] == folder and meta["locale"] in ("zh-Hans", "zh-Hant")
