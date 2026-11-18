"""The exchange history: the records the program kept, read from their names and optional sidecars."""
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


def test_a_record_is_read_from_its_name_when_it_has_no_sidecar(history):
    record(history / "sv", "IronBundle-20260101-120000-abcd1234.pk9")
    [entry] = created.entries()
    assert (entry.game, entry.species, entry.species_id) == ("sv", "IronBundle", 0)
    assert entry.summary.startswith("IronBundle · ")
    assert entry.legal and not entry.shiny and entry.source == ""


def test_a_sidecar_reads_the_species_and_leaves_imports_out(history):
    built = record(history / "sv", "Gholdengo-20260102-130000-11112222.pk9")
    built.with_suffix(".json").write_text(json.dumps({
        "game": "sv", "species": "Gholdengo", "species_id": 1000, "shiny": True,
        "summary": "Gholdengo · level 75 · shiny", "legal": True, "source": "gift"}))
    record(history / "sv", "Pikachu-20260103-140000-33334444.pk9").with_suffix(".json").write_text(
        json.dumps({"source": "trade"}))
    [entry] = created.entries()
    assert (entry.species, entry.species_id, entry.shiny, entry.source) == ("Gholdengo", 1000, True, "gift")
    assert entry.summary == "Gholdengo · level 75 · shiny"


def test_the_history_is_newest_first_and_ignores_other_extensions(history):
    record(history / "sv", "Pikachu-20260101-120000-aaaaaaaa.pk9")
    record(history / "sv", "Eevee-20260202-130000-bbbbbbbb.pk9")
    (history / "sv" / "notes.txt").write_text("not a record")
    assert [entry.species for entry in created.entries()] == ["Eevee", "Pikachu"]


def test_favorites_are_saved_and_read_back(history):
    created.save_favorites({"b", "a"})
    assert created.favorites() == {"a", "b"}
    assert json.loads((history / ".favorites.json").read_text()) == ["a", "b"]


def test_clear_deletes_records_and_their_favorites_but_stays_in_the_folder(history, tmp_path):
    inside = record(history / "sv", "Pikachu-20260101-120000-aaaaaaaa.pk9")
    inside.with_suffix(".json").write_text("{}")
    outside = record(tmp_path, "elsewhere.pk9")
    created.save_favorites({inside.stem, "other"})
    assert created.clear([created.entries()[0], created.Entry(
        "elsewhere", str(outside), "sv", "Eevee", 133, False, "Eevee", True, 0.0, "")]) == 1
    assert not inside.exists() and not inside.with_suffix(".json").exists()
    assert outside.exists()
    assert created.favorites() == {"other"}
