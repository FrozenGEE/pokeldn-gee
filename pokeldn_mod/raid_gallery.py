"""The bundled copies of Project Pokemon's two raid event galleries.

The app's Raid event cards (Scarlet/Violet's Tera Raids and Sword/Shield's Wild Area events) read a
copy of the EventsGallery that the player would otherwise download from GitHub. This fork brings it in
the app: `ensure()` unpacks the two games' events into the app's data folder on the first launch, so
both cards work offline. A gallery the player already downloaded is kept, and **Download** in the card
still replaces it with a newer one.

The archive is master as of the commits below, cut to the files the app's readers take
(`events_gallery.GAMES[game].wanted`): about 5 MB instead of the whole gallery.
"""

import json
from pathlib import Path

from pokeldn.app import events_gallery

BUNDLED = Path(__file__).resolve().parent / "bundled" / "raid-events" / "gallery.zip"
# The newest commit that changed each game's folder when the archive was cut.
COMMITS = {
    "sv": ("bc61f78a239e34734f6db7d95a6cc674874e4c72", "2026-09-06T21:05:05Z"),
    "swsh": ("0595d451082f531a08389d4c473f3dc08263a604", "2022-11-01T19:45:10Z"),
}


def ensure() -> list[str]:
    """-> the games whose gallery was unpacked. A copy the player has is never touched; a broken archive
    only costs the download the card offers, not the launch."""
    done = []
    for game, (commit, date) in COMMITS.items():
        folder = events_gallery.location(game)
        if events_gallery.state(folder, game).present:
            continue
        try:
            events_gallery.extract(BUNDLED, folder, game)
            (folder / events_gallery.MANIFEST).write_text(
                json.dumps({"commit": commit, "date": date}), encoding="utf-8")
        except (OSError, ValueError, KeyError):
            continue
        done.append(game)
    if done:
        events_gallery.forget()
    return done
