"""Pokemon the program created: the records pokeldn.pokemon.Service.keep writes under DATA/pokemon.

A record's file name is "<Species>-YYYYmmdd-HHMMSS-xxxxxxxx.<ext>". The exchange history lists only
the records a completed trade marked (a sidecar with source "trade", written by mark_traded): a build
waiting in the queue, a gift or an import has none and stays out, so the history is a record of trades.
"""
from dataclasses import dataclass
import hashlib
import json
import os
import re
import shutil
import time
from pathlib import Path

from pokeldn.app import paths
from pokeldn.app.paths import POKEMON
from pokeldn.pokemon import EXTENSIONS

STAMP = re.compile(r"-(\d{8}-\d{6})-([0-9a-fA-F]{8})$")
# The only source the exchange history lists: the mark a completed trade writes.
TRADE = "trade"


@dataclass(frozen=True)
class Entry:
    id: str
    path: str
    game: str
    species: str
    species_id: int
    shiny: bool
    summary: str
    legal: bool
    created: float
    source: str


def _meta(path: Path) -> dict:
    try:
        data = json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _stamp(path: Path) -> tuple[str, str]:
    """(name, "YYYYmmdd-HHMMSS") from the record's file name, or ("", "") for another name."""
    match = STAMP.search(path.stem)
    return (path.stem[:match.start()], match.group(1)) if match else ("", "")


def _when(path: Path, stamp: str) -> float:
    if stamp:
        try:
            return time.mktime(time.strptime(stamp, "%Y%m%d-%H%M%S"))
        except ValueError:
            pass
    try:
        return path.stat().st_mtime
    except OSError:
        return 0.0


def _entry(path: Path, game: str) -> Entry | None:
    meta = _meta(path)
    source = str(meta.get("source") or "")
    if source != TRADE:
        return None
    name, stamp = _stamp(path)
    species = str(meta.get("species") or name.replace("-", " ") or name or path.stem)
    created = float(meta.get("created") or meta.get("traded") or _when(path, stamp))
    when = time.strftime("%d %b %Y, %H:%M", time.localtime(created))
    try:
        species_id = int(meta.get("species_id") or 0)
    except (TypeError, ValueError):
        species_id = 0
    return Entry(path.stem, str(path), str(meta.get("game") or game), species,
                 species_id, bool(meta.get("shiny")),
                 str(meta.get("summary") or f"{species} · {when}"),
                 meta.get("legal") is not False, created, source)


def mark_traded(path: str, *, game: str = "", summary: str = "", species: str = "", species_id: int = 0,
                shiny: bool = False, legal: bool = True) -> None:
    """A completed trade marks the record it gave the console: the sidecar the exchange history lists.
    A build still waiting in the queue carries none and never shows there."""
    target = Path(path)
    if not target.is_file():
        return
    meta = _meta(target)
    now = time.time()
    meta.update({"source": TRADE, "traded": now, "created": now, "game": game, "species": species,
                 "species_id": int(species_id), "shiny": bool(shiny), "summary": summary,
                 "legal": bool(legal)})
    try:
        target.with_suffix(".json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


ADOPTED = False


def _adopt_legacy() -> None:
    """Records written before the exchange history moved beside the program (DATA/pokemon/<game>) are
    copied into pokemon/history once, so a player's history is not lost by the move."""
    global ADOPTED
    if ADOPTED:
        return
    ADOPTED = True
    legacy = paths.DATA / "pokemon"
    if legacy == POKEMON or not legacy.is_dir():
        return
    try:
        has_records = POKEMON.is_dir() and any(
            item.is_file() and item.suffix[1:].lower() in EXTENSIONS.values()
            for folder in POKEMON.iterdir() if folder.is_dir() for item in folder.iterdir())
    except OSError:
        return
    if has_records:
        return
    try:
        POKEMON.mkdir(parents=True, exist_ok=True)
        for folder in legacy.iterdir():
            if not folder.is_dir() or folder.name == POKEMON.name or folder.resolve() == POKEMON:
                continue
            target = POKEMON / folder.name
            target.mkdir(exist_ok=True)
            for item in folder.iterdir():
                if item.is_file() and not (target / item.name).exists():
                    shutil.copy2(item, target / item.name)
        favorite = legacy / ".favorites.json"
        if favorite.is_file() and not (POKEMON / ".favorites.json").exists():
            shutil.copy2(favorite, POKEMON / ".favorites.json")
    except OSError:
        pass


def by_digest() -> dict[str, str]:
    """sha256 of every record the program wrote under POKEMON/<game> -> the `source` in its sidecar
    ("trade", "built", "gift", or ""). The bank uses this to tell a Pokemon the app made from one
    imported out of a save."""
    root = POKEMON
    found = {}
    if not root.is_dir():
        return found
    for folder in root.iterdir():
        if not folder.is_dir():
            continue
        for path in folder.iterdir():
            if not path.is_file() or path.suffix[1:].lower() not in EXTENSIONS.values():
                continue
            try:
                found[hashlib.sha256(path.read_bytes()).hexdigest()] = str(_meta(path).get("source") or "")
            except OSError:
                continue
    return found


def entries() -> list[Entry]:
    """Every completed trade, newest first."""
    _adopt_legacy()
    root = POKEMON
    if not root.is_dir():
        return []
    found = []
    for game, extension in EXTENSIONS.items():
        game_folder = root / game
        if not game_folder.is_dir():
            continue
        for path in game_folder.iterdir():
            if path.is_file() and path.suffix[1:].lower() == extension:
                if entry := _entry(path, game):
                    found.append(entry)
    return sorted(found, key=lambda e: (e.created, e.id), reverse=True)


FAVORITES = POKEMON / ".favorites.json"


def favorites() -> set[str]:
    """The records the player starred, by file name."""
    try:
        data = json.loads(FAVORITES.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return set()
    return {item for item in data if isinstance(item, str)} if isinstance(data, list) else set()


def save_favorites(ids: set[str]) -> None:
    try:
        POKEMON.mkdir(parents=True, exist_ok=True)
        from pokeldn.app import atomic
        atomic.write_text(FAVORITES, json.dumps(sorted(ids), ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass


def clear(items) -> int:
    """Deletes the given records and their sidecars; returns how many files went. A record still
    queued for a trade is deleted too, so the trade needs it added again."""
    removed = 0
    for entry in items:
        path = Path(entry.path)
        if path.parent.parent != POKEMON:
            continue
        try:
            path.unlink(missing_ok=True)
            path.with_suffix(".json").unlink(missing_ok=True)
            removed += 1
        except OSError:
            continue
    if removed:
        save_favorites(favorites() - {entry.id for entry in items})
    return removed
