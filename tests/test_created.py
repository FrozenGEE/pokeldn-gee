"""The exchange history: the records a completed trade marked, read from their sidecars."""
import json
from pathlib import Path

import pytest

from pokeldn.app import created


@pytest.fixture
def history(tmp_path, monkeypatch):
    root = tmp_path / "pokemon"
    (root / "sv").mkdir(parents=True)
    monkeypatch.setattr(created, "POKEMON", root)
    monkeypatch.setattr(created, "FAVORITES", root / ".favorites.json")
    return root


def record(folder: Path, name: str, content: bytes = b"record") -> Path:
    path = folder / name
    path.write_bytes(content)
    return path


def traded(folder: Path, name: str, summary: str = "", **meta) -> Path:
    path = record(folder, name)
    created.mark_traded(str(path), summary=summary, **meta)
    return path


def test_a_build_waiting_in_the_queue_is_not_history(history):
    """A record with no trade mark -- a build, a gift, an import -- stays out of the history."""
    record(history / "sv", "IronBundle-20260101-120000-abcd1234.pk9")
    record(history / "sv", "Gholdengo-20260102-130000-11112222.pk9").with_suffix(".json").write_text(
        json.dumps({"source": "gift"}))
    assert created.entries() == []


def test_only_a_completed_trade_is_listed(history):
    traded(history / "sv", "Gholdengo-20260102-130000-11112222.pk9", game="sv",
           summary="Gholdengo · level 75 · shiny", species="Gholdengo", species_id=1000, shiny=True)
    record(history / "sv", "Pikachu-20260103-140000-33334444.pk9")
    [entry] = created.entries()
    assert (entry.game, entry.species, entry.species_id, entry.shiny, entry.source) == (
        "sv", "Gholdengo", 1000, True, "trade")
    assert entry.summary == "Gholdengo · level 75 · shiny"


def test_the_history_is_newest_first_and_ignores_other_extensions(history):
    traded(history / "sv", "Pikachu-20260101-120000-aaaaaaaa.pk9", summary="Pikachu · level 5")
    traded(history / "sv", "Eevee-20260202-130000-bbbbbbbb.pk9", summary="Eevee · level 5")
    (history / "sv" / "notes.txt").write_text("not a record")
    assert [entry.species for entry in created.entries()] == ["Eevee", "Pikachu"]


def test_favorites_are_saved_and_read_back(history):
    created.save_favorites({"b", "a"})
    assert created.favorites() == {"a", "b"}
    assert json.loads((history / ".favorites.json").read_text()) == ["a", "b"]


def test_clear_deletes_records_and_their_favorites_but_stays_in_the_folder(history, tmp_path):
    inside = traded(history / "sv", "Pikachu-20260101-120000-aaaaaaaa.pk9", summary="Pikachu · level 5")
    outside = record(tmp_path, "elsewhere.pk9")
    created.save_favorites({inside.stem, "other"})
    assert created.clear([created.entries()[0], created.Entry(
        "elsewhere", str(outside), "sv", "Eevee", 133, False, "Eevee", True, 0.0, "")]) == 1
    assert not inside.exists() and not inside.with_suffix(".json").exists()
    assert outside.exists()
    assert created.favorites() == {"other"}
