"""A search-first choice box: the field shows the current value, and a tap does nothing.

Typing puts the matching rows under the field, so a game's thousand items or every species are never
sent to the phone at once (a long menu was what made the build form lag), and the list closes again
when the text is cleared. Matching folds full-width letters: PKHeX's Chinese item names spell PP with
the full-width ＰＰ, so "pp" finds ＰＰ提升剂.
"""
import unicodedata
from types import SimpleNamespace

import flet as ft

from gui import theme as t
from pokeldn.app.i18n import t as tr

MATCHES = 40      # rows a search sends
ROW_HEIGHT = 34
LIST_HEIGHT = 240  # the panel scrolls past this


def _fold(value: str) -> str:
    """Case- and width-insensitive text: 'ＰＰ提升剂' and 'pp提升剂' read the same."""
    return unicodedata.normalize("NFKC", value or "").casefold()


class SearchBox:
    """Stands where a searchable Dropdown did: `.value`, `.options` (ft.DropdownOption), `.disabled`,
    `.hint_text`, `.leading_icon`, `.editable`/`.enable_filter` and `.update()` behave, and a pick calls
    `on_pick` with an event whose `.control.value` is the chosen key. The rows take no space until a
    search finds something."""

    def __init__(self, options=None, value=None, on_pick=None, hint: str = "", width=None, expand=True,
                 disabled: bool = False, limit: int = MATCHES):
        self.on_pick, self.limit = on_pick, limit
        self._options: list[ft.DropdownOption] = list(options or ())
        self._value = "" if value in (None, "") else str(value)
        self._leading = None
        self.input = t.field(hint=hint, on_change=self._typed, on_submit=self._submitted,
                             width=width, expand=expand, disabled=disabled, on_focus=self._focused,
                             on_blur=self._blurred)
        self.input.value = self.label(self._value)
        self.icon_slot = ft.Container(width=24, height=24, visible=False, alignment=ft.Alignment.CENTER)
        self.rows = ft.Column([], spacing=0, tight=True)
        self.list = ft.Container(ft.Column([self.rows], scroll=ft.ScrollMode.AUTO), height=0)
        self.panel = ft.Container(self.list, visible=False, bgcolor=t.FIELD, border_radius=8,
                                  padding=ft.Padding(2, 2, 2, 2), border=ft.Border.all(1, t.BORDER))
        self.control = ft.Column([
            ft.Row([self.icon_slot, self.input], spacing=6, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            self.panel], spacing=4, tight=True)
        # Dropdown-shaped attributes other code sets on a searchable box.
        self.editable = self.enable_filter = True
        self.trailing_icon = None

    # The Dropdown surface

    @property
    def options(self) -> list[ft.DropdownOption]:
        return self._options

    @options.setter
    def options(self, options) -> None:
        self._options = list(options or ())
        self.input.value = self.label(self._value)

    @property
    def value(self) -> str | None:
        return self._value or None

    @value.setter
    def value(self, value) -> None:
        self._value = "" if value in (None, "") else str(value)
        self.input.value = self.label(self._value)

    @property
    def hint_text(self):
        return self.input.hint_text

    @hint_text.setter
    def hint_text(self, value) -> None:
        self.input.hint_text = value

    @property
    def disabled(self) -> bool:
        return bool(self.input.disabled)

    @disabled.setter
    def disabled(self, value) -> None:
        self.input.disabled = bool(value)

    @property
    def leading_icon(self):
        return self._leading

    @leading_icon.setter
    def leading_icon(self, control) -> None:
        self._leading = control
        self.icon_slot.content = control
        self.icon_slot.visible = control is not None

    def update(self) -> None:
        if self.panel.visible:
            self._draw(self.input.value)
        try:
            self.control.update()
        except RuntimeError:   # not on the page yet
            pass

    def label(self, key) -> str:
        return next((self._text(o) for o in self._options if str(getattr(o, "key", None)) == str(key)), "")

    # Searching

    @staticmethod
    def _text(option) -> str:
        return str(getattr(option, "text", None) or getattr(option, "key", "") or "")

    def _matches(self, query) -> list[ft.DropdownOption]:
        words = _fold(query).strip()
        return [o for o in self._options if words and words in _fold(self._text(o))][:self.limit]

    def _draw(self, query: str) -> None:
        words = (query or "").strip()
        matches = self._matches(words)
        self.rows.controls = ([self._row(option) for option in matches] if matches else
                              [ft.Container(t.text(tr('search.no_match', 'No match'), 12, t.MUTED),
                                            padding=ft.Padding(8, 6, 8, 6))] if words else [])
        self.list.height = min(LIST_HEIGHT, max(1, len(self.rows.controls)) * ROW_HEIGHT + 8)
        self.panel.visible = bool(words)

    def _focused(self, _e) -> None:
        """A tap empties the field, so the first key starts a new search instead of appending to the
        value's label (an Android IME appends the composing text rather than replacing a selection)."""
        if self.input.value:
            self.input.value = ""
            self.panel.visible = False
            try:
                self.input.update()
            except RuntimeError:
                pass

    def _blurred(self, _e) -> None:
        """Leaving an empty field puts the chosen value's label back; a typed search is left as it is, so
        a tap on a row is not undone by the field losing focus first."""
        if not (self.input.value or "").strip():
            self.input.value = self.label(self._value)
            self.panel.visible = False
            try:
                self.input.update()
            except RuntimeError:
                pass

    def _typed(self, e) -> None:
        """Only the list is redrawn: updating the whole box would send the field back mid-composition and
        an IME repeats the letters it had already typed."""
        self._draw(e.control.value or "")
        try:
            self.panel.update()
        except RuntimeError:
            pass

    def _submitted(self, _e) -> None:
        matches = self._matches(self.input.value)
        if matches:
            self.pick(matches[0].key)

    def _row(self, option) -> ft.Control:
        lead = [option.leading_icon] if getattr(option, "leading_icon", None) is not None else []
        return ft.Container(ft.Row([*lead, t.text(self._text(option), 13)], spacing=8,
                                   vertical_alignment=ft.CrossAxisAlignment.CENTER),
                            height=ROW_HEIGHT, padding=ft.Padding(8, 0, 8, 0), border_radius=6,
                            alignment=ft.Alignment.CENTER_LEFT,
                            on_click=lambda _e, o=option: self.pick(o.key))

    def pick(self, key) -> None:
        """Chooses `key` as a row was tapped: the field shows its label and `on_pick` hears it."""
        self.value = key
        self.panel.visible = False
        try:
            self.control.update()
        except RuntimeError:
            pass
        if self.on_pick:
            self.on_pick(SimpleNamespace(control=self))
