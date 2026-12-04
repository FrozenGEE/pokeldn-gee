"""Every Pokemon and item icon PokeAPI's sprite repository has for this app, built in.

The app fetches a sprite or an item's icon the first time a page shows it and keeps it in its cache
under the app's data folder (pokeldn.app.sprites). This fork ships those files: `ensure()` unpacks the
bundle into that cache on the first launch, so every species, held item, ball and ribbon draws at
once, offline and without a download. A file the player's cache already holds is never replaced, and
Settings' Pokemon sprites switch still governs anything the bundle does not have.
"""
import zipfile
from pathlib import Path

from pokeldn.app.paths import DATA

BUNDLED = Path(__file__).resolve().parent / "bundled" / "icons.zip"
# The bundle is unpacked once; a later build with a newer archive uses another name.
MARKER = "bundled-icons-3"
STAMP = DATA / "sprites" / MARKER


def ensure() -> int:
    """-> the files written; 0 when the bundle was unpacked before or is missing."""
    if STAMP.is_file() or not BUNDLED.is_file():
        return 0
    written = 0
    try:
        with zipfile.ZipFile(BUNDLED) as archive:
            for name in archive.namelist():
                if not (name.startswith("sprites/") and name.endswith(".png")):
                    continue
                target = DATA / name
                if target.exists():     # the player's own cache wins
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                tmp = target.with_suffix(".tmp")
                tmp.write_bytes(archive.read(name))
                tmp.replace(target)
                written += 1
        STAMP.parent.mkdir(parents=True, exist_ok=True)
        STAMP.write_text("bundled", encoding="utf-8")
    except (OSError, ValueError, zipfile.BadZipFile):
        return written
    return written
