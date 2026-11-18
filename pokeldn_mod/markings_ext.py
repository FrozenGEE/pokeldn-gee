"""The Settings card for the default summary markings (gui/views/pokemon.py, the Markings row).

A fresh build starts with the shapes picked here: unmarked, all blue, all red, or a custom pattern
set shape by shape. The build form's row still changes them for one Pokemon, and a file or an import
keeps its own.
"""
import flet as ft

from gui import theme as t
from pokeldn.app.i18n import t as tr

# The game's marking shapes, in PKHeX's order (the same glyphs the build form draws).
GLYPHS = ("●", "▲", "■", "♥", "★", "◆")
CUSTOM = 3   # MarkingsCard's own value: follow `settings.custom_markings`


def choices() -> list[tuple[str, str]]:
    return [("0", tr('mod.markings_none', 'Unmarked')),
            ("1", tr('mod.markings_blue', 'All blue')),
            ("2", tr('mod.markings_red', 'All red')),
            (str(CUSTOM), tr('mod.markings_custom', 'Custom'))]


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
        self.pattern = list(getattr(settings, "custom_markings", []) or [])
        self.pattern += [0] * (len(GLYPHS) - len(self.pattern))
        self.pattern = self.pattern[:len(GLYPHS)]
        self.buttons: list[ft.Container] = []
        shapes = ft.Row([self._button(index) for index in range(len(GLYPHS))], spacing=8)
        shapes.visible = current == str(CUSTOM)
        self.shapes = shapes
        self._paint()

        def picked(value):
            settings.default_markings = int(value)
            settings.save()
            self.shapes.visible = int(value) == CUSTOM
            self.shapes.update()
        self.title = tr('mod.markings_title', 'Default markings')
        self.description = tr(
            'mod.markings_detail',
            'What a new build\'s summary markings start with: unmarked, every shape blue or red, or a '
            'pattern of your own. The Markings row in the build form still changes them for one Pokemon; '
            'a file or an import keeps its own.')
        self.control = t.card(self.title, ft.Column([
            t.choice_field(choices(), current, picked),
            shapes,
        ], spacing=10, tight=True), self.description)

    def _button(self, index: int) -> ft.Container:
        glyph = t.text(GLYPHS[index], 20, t.FAINT)
        button = ft.Container(glyph, width=38, height=32, border_radius=8,
                              alignment=ft.Alignment.CENTER,
                              on_click=lambda e, i=index: self._tap(i))
        self.buttons.append(button)
        return button

    def _paint(self) -> None:
        """Colours the six shapes: faint unmarked, blue, red."""
        for index, button in enumerate(self.buttons):
            value = self.pattern[index]
            tint = t.FAINT if value == 0 else (t.RED if value == 2 else t.BLUE)
            button.content.color = tint
            button.bgcolor = (ft.Colors.with_opacity(0.06, "#FFFFFF") if value == 0
                              else ft.Colors.with_opacity(0.16, tint))

    def _tap(self, index: int) -> None:
        self.pattern[index] = (self.pattern[index] + 1) % 3
        settings = self.view.app.settings
        settings.custom_markings = list(self.pattern)
        settings.save()
        self._paint()
        self.shapes.update()
