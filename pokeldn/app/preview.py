"""Titles prepared ahead of their Switch release: shown everywhere, a source checkout and a packaged
release alike. `POKELDN_PREVIEW=0` hides them ([Unreleased titles](docs/gui.md#unreleased-titles))."""
import os


def enabled(environ=os.environ) -> bool:
    """POKELDN_PREVIEW=0 hides the unreleased titles; any other value, or none, shows them.

    The fork lifted the release gate: Ruby, Sapphire & Emerald are wanted in the packaged build, so a
    release shows them too now. The flag stays so a build can still hide them without a code change."""
    flag = environ.get("POKELDN_PREVIEW", "").strip().lower()
    return flag not in ("0", "false", "no", "off")
