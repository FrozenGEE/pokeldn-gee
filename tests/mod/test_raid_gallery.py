"""pokeldn_mod.raid_gallery: the bundled EventsGallery copies, unpacked once."""
import json

from pokeldn.app import events_gallery
from pokeldn_mod import raid_gallery


def folders(tmp_path):
    return lambda game="sv": tmp_path / ("EventsGallery" if game == "sv" else "EventsGallery SwSh")


def test_the_bundled_galleries_are_unpacked_on_the_first_launch(tmp_path, monkeypatch):
    monkeypatch.setattr(events_gallery, "location", folders(tmp_path))
    assert raid_gallery.ensure() == ["sv", "swsh"]
    for game in ("sv", "swsh"):
        root = events_gallery.location(game)
        assert events_gallery.state(root, game).present
        assert len(events_gallery.index(root, game)) > 100
    assert raid_gallery.ensure() == []      # a second launch leaves them alone


def test_a_gallery_the_player_downloaded_is_kept(tmp_path, monkeypatch):
    monkeypatch.setattr(events_gallery, "location", folders(tmp_path))
    root = events_gallery.location("sv")
    root.mkdir(parents=True)
    (root / events_gallery.MANIFEST).write_text(json.dumps({"commit": "mine", "date": "2026-11-14"}),
                                                encoding="utf-8")
    assert raid_gallery.ensure() == ["swsh"]      # the other game still gets its copy
    assert json.loads((root / events_gallery.MANIFEST).read_text(encoding="utf-8"))["commit"] == "mine"
    assert raid_gallery.ensure() == []
