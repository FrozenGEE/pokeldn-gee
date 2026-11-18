"""The Settings card that hides pages from the rail and the phone's tab bar (gui/main.py)."""
import flet as ft

from gui import theme as t
from pokeldn.app.i18n import t as tr
from pokeldn_mod.navigation import PINNED

# Settings is always shown; an empty result falls back to Games in gui/main.py. The pinned pages are
# not listed here: there is nothing to choose about a page that always shows.
PAGES = (
    ("games", tr('main.games_d9dae7', 'Games')),
    ("board", tr('main.board_4816cb', 'Board')),
    ("bank", tr('main.bank_676c47', 'Bank')),
    ("gts", tr('main.gts_c530c8', 'GTS')),
    ("controller", tr('main.control_32d7e8', 'Control')),
    ("docs", tr('main.docs_7af023', 'Docs')),
    ("plugins", tr('main.plugins_9514b7', 'Plugins')),
)


def controls(view) -> list:
    card = getattr(view, "mod_navigation_card", None)
    if card is None:
        card = view.mod_navigation_card = NavigationCard(view)
    return [(f"{card.title} {card.description}", card.control)]


class NavigationCard:
    def __init__(self, view) -> None:
        self.view = view
        self.title = tr('mod.navigation_title', 'Navigation bar')
        self.description = tr(
            'mod.navigation_detail',
            'Choose the pages that appear in the phone tab bar and the desktop rail. Games, Board, '
            'Plugins and Settings always stay. Restart pokeldn to apply.')
        hidden = set(view.app.settings.hidden_pages)
        rows, self.switches = [], []
        for key, label in PAGES:
            if key in PINNED:     # always shown, so no switch to offer
                continue
            toggle = t.switch(key not in hidden, lambda e, k=key: self._toggle(k, bool(e.control.value)))
            self.switches.append(toggle)
            rows.append(ft.Row([
                t.text(label, 13, t.TEXT, expand=True),
                toggle,
            ], vertical_alignment=ft.CrossAxisAlignment.CENTER))
        self.control = t.card(self.title, ft.Column([*rows], spacing=8), self.description)

    def _toggle(self, key: str, visible: bool) -> None:
        if key in PINNED:
            return
        settings = self.view.app.settings
        hidden = set(settings.hidden_pages)
        if visible:
            hidden.discard(key)
        else:
            hidden.add(key)
        settings.hidden_pages = sorted(hidden)
        settings.save()
