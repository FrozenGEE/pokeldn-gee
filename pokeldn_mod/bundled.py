"""The language packs and plugin source this fork ships (docs/mod/README.md).

The Simplified and Traditional Chinese packs are data only. They are copied into the app's plugins
folder on launch, so a fresh install or an upgrade shows Chinese without a download. A newer copy the
player installed is kept. The first launch with a seeded pack turns Simplified Chinese on and selects
it unless another language was already chosen; `Settings.bundled_zh_seeded` remembers that, so
choosing English later is not undone. Traditional Chinese is installed but not selected: Settings ->
App language lists it.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import tomllib
from pathlib import Path

HERE = Path(__file__).with_name("bundled")
PACK = "community-zh-hans"
SOURCE = "https://raw.githubusercontent.com/ZsyzLahz/pokeldn-zh-hans/HEAD/pokeldn-source.json"
LISTING = HERE / "pokeldn-source.json"


def _version(text: str) -> tuple[int, ...]:
    return tuple(int(part) for part in re.findall(r"\d+", str(text))[:4])


def _meta(folder: Path) -> dict:
    try:
        data = tomllib.loads((folder / "plugin.toml").read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _digest(folder: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(folder.rglob("*")):
        if not path.is_file() or path.name == ".installed.json":
            continue
        try:
            data = path.read_bytes()
        except OSError:
            return ""
        digest.update(path.relative_to(folder).as_posix().encode("utf-8"))
        digest.update(b"\0")
        digest.update(data)
        digest.update(b"\0")
    return digest.hexdigest()


def _marker() -> dict:
    try:
        data = json.loads((_plugins_folder() / ".bundled.json").read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _plugins_folder() -> Path:
    from pokeldn import plugins
    return plugins.folder()


def _seed_plugins() -> bool:
    """Copies the bundled packs; -> True when the Simplified pack is present afterwards."""
    from pokeldn import plugins
    target_root = plugins.folder()
    target_root.mkdir(parents=True, exist_ok=True)
    if not HERE.is_dir():
        return (target_root / PACK / "plugin.toml").is_file()
    marker = _marker()
    changed = False
    for source in sorted(HERE.iterdir()):
        if not (source.is_dir() and (source / "plugin.toml").is_file()):
            continue
        target = target_root / source.name
        digest = _digest(source)
        new, old = _version(_meta(source).get("version", "")), _version(_meta(target).get("version", ""))
        refresh = (not target.exists() or new > old
                   or (new == old and digest and marker.get(source.name) != digest))
        if refresh:
            staging = target_root / f".bundled-{source.name}"
            shutil.rmtree(staging, ignore_errors=True)
            try:
                shutil.copytree(source, staging)
                if target.exists():
                    shutil.rmtree(target)
                staging.rename(target)
            except OSError:
                shutil.rmtree(staging, ignore_errors=True)
                continue
            if digest:
                marker[source.name] = digest
                changed = True
    if changed:
        try:
            (target_root / ".bundled.json").write_text(json.dumps(marker, indent=2), encoding="utf-8")
        except OSError:
            pass
    return (target_root / PACK / "plugin.toml").is_file()


def _seed_source() -> None:
    """Puts the Simplified/Traditional listing in the source cache, so Browse works offline."""
    from pokeldn.app import plugin_sources
    if not LISTING.is_file():
        return
    cache = plugin_sources._cache_file(SOURCE)
    if cache.is_file():
        return
    try:
        data = json.loads(LISTING.read_text(encoding="utf-8"))
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps({"fetched": 0, "listing": data}), encoding="utf-8")
    except (OSError, ValueError):
        pass


def ensure(settings) -> None:
    """Seeds the pack and source, and turns Simplified Chinese on once."""
    present = _seed_plugins()
    _seed_source()
    if settings.bundled_zh_seeded or not present:
        return
    settings.plugins = list(dict.fromkeys([*settings.plugins, PACK]))
    if not settings.app_language:
        settings.app_language = PACK
    settings.bundled_zh_seeded = True
    settings.save()
