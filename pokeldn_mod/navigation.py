"""Which pages the rail and the phone's tab bar show (gui/main.py, Settings' Navigation bar card)."""
from __future__ import annotations

# Pages the app is unusable without: Games picks what to trade and Board connects it. They are always
# shown and are left out of the Navigation bar card; an old settings file that hid one still shows it.
# Plugins can be hidden: the language packs it carries stay chosen, and Settings still reaches them.
PINNED = ("games", "board")


def visible(pages: tuple, hidden) -> tuple:
    """`pages` without the hidden keys; hiding every page keeps the first (Games)."""
    hidden = set(hidden or ()) - set(PINNED)
    return tuple(page for page in pages if page[0] not in hidden) or (pages[0],)


def show_plugins(hidden) -> bool:
    """Whether the Plugins page shows: hidden from Settings' Navigation bar card like any other."""
    return "plugins" not in set(hidden or ())
