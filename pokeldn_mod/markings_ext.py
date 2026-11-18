"""The Settings card for the default summary markings (gui/views/pokemon.py, the Markings row).

A fresh build starts with the shapes picked here; the build form's row still changes them for one
Pokemon, and a file or an import keeps its own.
"""
import flet as ft

from gui import theme as t
from pokeldn.app.i18n import t as tr


def choices() -> list[tuple[str, str]]:
    return [("0", tr('mod.markings_none', 'Unmarked')),
            ("1", tr('mod.markings_blue', 'All blue')),
            ("2", tr('mod.markings_red', 'All red'))]


def controls(view) -> list:
    card = getattr(view, "mod_markings_card", None)
    if card is None:
        card = view.mod_markings_card = MarkingsCard(view)
    return [(f"{card.title} {card.description}", card.control)]


class MarkingsCard:
    def __init__(self, view) -> None:
        self.view = view
        settings = view.app.settings
        current = str(int(getattr(settings, "default_markings", 0) or 0))

        def picked(value):
            settings.default_markings = int(value)
            settings.save()

        self.title = tr('mod.markings_title', 'Default markings')
        self.description = tr(
            'mod.markings_detail',
            'What a new build\'s summary markings start with: unmarked, or every shape blue or red. '
            'The Markings row in the build form still changes them for one Pokemon; a file or an import '
            'keeps its own.')
        self.control = t.card(self.title, t.choice_field(choices(), current, picked), self.description)
