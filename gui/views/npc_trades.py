"""NPC交换: the in-game trades a game offers, and the Pokemon its NPCs hand over for nothing, as a
queue a trade host hands over (PKHeX's trade and gift encounters). Laid out like the Mystery Gift
card: the queue, a search, version chips and one card each; a click makes the Pokemon with the
NPC's own record and queues it."""
import json
import threading
from pathlib import Path

import flet as ft

from pokeldn.app.i18n import t as tr

from gui import theme as t
from gui.localization import SERVICE, error_message, translate
from gui.views.searchbox import SearchBox
from gui.views.sprites import MINI, Sprite
from pokeldn import pokemon as builder
from pokeldn.app import command

DATA = Path(__file__).resolve().parents[2] / "pokeldn" / "app" / "data" / "npc_trades.json"
# PKHeX's language IDs a save can have, as the pack names them: the trade's own trainer and nickname follow it.
LANGS = {1: tr('event_gifts.japanese_be4ee9', 'Japanese'), 2: tr('event_gifts.english_ba118b', 'English'),
         3: tr('event_gifts.french_745819', 'French'), 4: tr('event_gifts.italian_fe1d9c', 'Italian'),
         5: tr('event_gifts.german_a659b6', 'German'), 7: tr('event_gifts.spanish_341105', 'Spanish'),
         8: tr('event_gifts.korean_04656c', 'Korean'), 9: tr("event_gifts.simplified_chinese", "Simplified Chinese"),
         10: tr("event_gifts.traditional_chinese", "Traditional Chinese")}
# FireRed and LeafGreen cartridges only came in Japanese and the five European languages.
LANGS_FRLG = {code: LANGS[code] for code in (1, 2, 3, 4, 5, 7)}


def languages(game: str) -> dict[int, str]:
    """The language IDs a save of `game` can have."""
    return LANGS_FRLG if game == "frlg" else LANGS
# The version codes PKHeX writes on a trade encounter, as the pack names them ("FR/LG" is a pair).
VERSIONS = {
    "FR": lambda: tr('settings.game_firered', 'FireRed'),
    "LG": lambda: tr('settings.game_leafgreen', 'LeafGreen'),
    "E": lambda: tr('catalog.emerald', 'Emerald'),
    "R": lambda: tr('settings.game_ruby', 'Ruby'),
    "S": lambda: tr('settings.game_sapphire', 'Sapphire'),
    "RS": lambda: tr('npc_trades.ver_rs', 'Ruby/Sapphire'),
    "RSE": lambda: tr('npc_trades.ver_rse', 'Ruby/Sapphire/Emerald'),
    "SW": lambda: tr('settings.game_sword', 'Sword'),
    "SH": lambda: tr('settings.game_shield', 'Shield'),
    "BD": lambda: tr('settings.game_bd', 'Brilliant Diamond'),
    "SP": lambda: tr('settings.game_sp', 'Shining Pearl'),
    "PLA": lambda: tr('settings.game_pla', 'Legends Arceus'),
    "SL": lambda: tr('settings.game_scarlet', 'Scarlet'),
    "VL": lambda: tr('settings.game_violet', 'Violet'),
    "ZA": lambda: tr('settings.game_za', 'Legends Z-A'),
    "FRLG": lambda: tr('npc_trades.ver_frlg', 'FireRed/LeafGreen'),
    "SWSH": lambda: tr('npc_trades.ver_swsh', 'Sword/Shield'),
    "BDSP": lambda: tr('npc_trades.ver_bdsp', 'Brilliant Diamond/Shining Pearl'),
    "SV": lambda: tr('npc_trades.ver_sv', 'Scarlet/Violet'),
}


# The chips' order: a pair before its games, FireRed/LeafGreen then Ruby/Sapphire; the rest alphabetical.
VERSION_ORDER = ("FR/LG", "FRLG", "RS", "RSE", "FR", "LG", "R", "S", "E", "SW", "SH", "SWSH", "BD", "SP", "BDSP",
                 "PLA", "SL", "VL", "SV", "ZA")


def version_rank(code: str) -> tuple:
    code = str(code or "")
    return (VERSION_ORDER.index(code), "") if code in VERSION_ORDER else (len(VERSION_ORDER), code)


def version_name(code: str) -> str:
    """A version code as the pack names it; a pair keeps its slash."""
    code = str(code or "")
    return "/".join(VERSIONS[part]() if part in VERSIONS else translate(part) for part in code.split("/"))
PAGE = 9       # the cards shown before Show more


def trades(game: str) -> list[dict]:
    """The game's NPC trade encounters, {species, level, version, key}."""
    try:
        rows = json.loads(DATA.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    # A trade entry lists the species it hands over and the ones it evolves into; keep the first only.
    kept = []
    for row in rows.get(game, []):
        parts = str(row.get("key") or "").split("|")
        if len(parts) > 2 and parts[2].isdigit() and int(parts[2]) != int(row.get("species") or 0):
            continue
        kept.append(dict(row))
    return kept


def _chips(choices, picked) -> ft.Row:
    """The Mystery Gift card's capsules: a rounded box a share, outlined blue when picked."""
    row = ft.Row(spacing=6, wrap=True, run_spacing=6)
    state = {"choices": list(choices)}

    def render(selected, options=None):
        if options is not None:
            state["choices"] = list(options)
        row.controls = [ft.Container(
            t.text(label, 12, t.TEXT if key == selected else t.MUTED, weight=ft.FontWeight.W_600),
            padding=ft.Padding(12, 6, 12, 6), border_radius=15,
            border=ft.Border.all(1, t.BLUE if key == selected else t.BORDER),
            bgcolor=t.SELECTED if key == selected else None,
            on_click=lambda e, k=key: pick(k))
            for key, label in state["choices"]]

    def pick(key):
        picked(key)
        render(key)

    row.render = render
    render("")
    return row


class NpcTradePicker:
    """The trade host's offer queue, filled from the game's in-game trades."""

    def __init__(self, app, game: str, value: dict | list[dict] | None, on_change, limit: int = 6):
        self.app, self.game, self.on_change = app, game, on_change
        self.limit = None if limit is None else max(1, int(limit))
        self.queued = self.limit is None or self.limit > 1
        self.values = [dict(v) for v in command.offers(value)[:self.limit] if v.get("file")]
        self.rows = trades(game)
        self.names: dict[int, str] = {}
        # Form names keyed (species << 8) | form: a trade of a form is named for it (Floette's Eternal Flower).
        self.forms: dict[int, str] = {}
        self.shown = PAGE
        self.version = ""       # the version chip; "" is all of them
        self.busy = False
        self.search = t.field(hint=tr('gifts.search_field', 'Search'), expand=True, on_change=self._searched)
        settings = getattr(app, "settings", None)
        self.maxed = bool(getattr(settings, "gift_maxed", False)) if settings is not None else False
        self.max_switch = t.switch(self.maxed, self._maxed)
        self.max_row = ft.Row([
            ft.Column([t.text(tr('npc_trades.max_title', 'Max out'), 13),
                       t.text(self._max_help(), 12, t.MUTED)],
                      spacing=1, expand=True),
            self.max_switch,
        ], spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER)
        # The Held item box: every trade handed over carries this item instead of none.
        self.item = 0
        self.item_name = ""
        self.item_box = SearchBox(options=[], value="", on_pick=self._item_picked,
                                  hint=tr('npc_trades.search_an_item', 'Search an item'))
        self.item_clear = t.pill_button(tr('npc_trades.clear_item', 'Clear'), self._clear_item,
                                        tr('npc_trades.keep_no_item', 'Hand it over with no item'))
        self.item_clear.visible = False
        self.item_row = t.titled_field(
            tr('npc_trades.held_item', 'Held item'), self.item_box.control,
            tr('npc_trades.held_item_help',
               'Every trade handed over carries this item. Any leaves it with the NPC record’s own.'),
            trailing=self.item_clear)
        trainer = (getattr(settings, "trainer", lambda g: {}) (game) or {}) if settings is not None else {}
        self.languages = languages(game)
        self.language = int(trainer.get("language") or 2) if int(trainer.get("language") or 2) in self.languages else 2
        self.language_box = t.dropdown([(str(code), name) for code, name in self.languages.items()], str(self.language),
                                       lambda e: self._language(int(e.control.value)))
        self.language_row = t.titled_field(
            tr('npc_trades.language', 'Game language'), self.language_box,
            tr('npc_trades.language_help',
               'The record is made as a game of this language caught it: the NPC’s name and the '
               'fixed nickname come in that language.'))
        self.chips = _chips([], self._chip)
        self.count = t.text("", 12, t.MUTED)
        self.status = ft.Container()
        self.tiles = t.Flow([], 220, 6)
        self.more = t.secondary_button(tr('npc_trades.show_more', 'Show more'), self._more, "chevron-down",
                                       visible=False)
        self.queue = ft.Column(spacing=6)
        self.control = ft.Column([
            self.status,
            self.queue,
            ft.Row([self.search]),
            self.chips,
            self.language_row,
            self.max_row,
            self.item_row,
            self.count,
            self.tiles.control,
            ft.Row([self.more], alignment=ft.MainAxisAlignment.CENTER),
        ], spacing=10)
        self._load_names()
        self._load_items()
        self.render_chips()
        self.render()

    # The queue and the cards

    def _species_name(self, species: int, form: int = 0) -> str:
        name = translate(self.names.get(species, str(species)))
        form_name = self.forms.get((species << 8) | form) if form else None
        if not form_name:
            return name
        return tr('npc_trades.form_name', '{value0} ({value1})', value0=name, value1=translate(form_name))

    def _load_names(self) -> None:
        try:
            self.names = {n["id"]: n["name"] for n in SERVICE.names(self.game, "species")}
        except Exception:      # a name is not worth the card
            self.names = {}
        try:
            self.forms = {n["id"]: n["name"] for n in SERVICE.names(self.game, "forms")}
        except Exception:      # a card without its form's name still names the Pokemon
            self.forms = {}

    def _max_help(self) -> str:
        """What Max out changes; a game without ribbons is told so without them."""
        if self.game in ("za", "lgpe"):
            return tr('npc_trades.max_help_no_ribbons',
                      'Level 100, every Technical Record, max friendship and the '
                      "move reminder's moves.")
        return tr('npc_trades.max_help',
                  'Level 100, full PP with PP Ups, every Technical Record, max friendship, the '
                  "move reminder's moves and the game's ribbons.")

    def _language(self, code: int) -> None:
        self.language = code if code in self.languages else 2
        self.render()
        try:
            self.control.update()
        except RuntimeError:
            pass

    def _maxed(self, e) -> None:
        self.maxed = bool(e.control.value)
        settings = getattr(self.app, "settings", None)
        if settings is not None and hasattr(settings, "gift_maxed"):
            settings.gift_maxed = self.maxed
            settings.save()
        if self.values and not self.busy:
            self._remake()

    def _load_items(self) -> None:
        """The game's held items for the box, named as PKHeX names them."""
        try:
            items = SERVICE.names(self.game, "held")
        except Exception:
            items = []
        self.item_box.options = [ft.DropdownOption(key="", text=tr('npc_trades.any_item', 'Any'))] + [
            ft.DropdownOption(key=str(n["id"]), text=translate(n["name"])) for n in items]
        self.item_box.value = ""

    def _item_picked(self, e) -> None:
        key = getattr(getattr(e, "control", None), "value", "")
        self.item = 0 if key in (None, "") else int(key)
        self.item_name = self.item_box.label(key) if self.item else ""
        self.item_clear.visible = bool(self.item)
        try:
            self.control.update()
        except RuntimeError:
            pass

    def _clear_item(self, _e=None) -> None:
        self.item, self.item_name = 0, ""
        self.item_box.value = ""
        self.item_clear.visible = False
        try:
            self.control.update()
        except RuntimeError:
            pass

    def render_chips(self) -> None:
        versions = sorted({str(row.get("version") or "") for row in self.rows}, key=version_rank)
        choices = [("", tr('npc_trades.all', 'All'))] + [(v, version_name(v)) for v in versions if v]
        self.chip_choices = choices
        self.chips.render(self.version, choices)
        self.chips.visible = len(choices) > 2

    def _chip(self, version: str) -> None:
        self.version = version
        self.shown = PAGE
        self.render()
        try:
            self.control.update()
        except RuntimeError:
            pass

    def _searched(self, e) -> None:
        self.shown = PAGE
        self.render()
        self.control.update()

    def _more(self, _e=None) -> None:
        self.shown += PAGE
        self.render()
        self.control.update()

    def _matches(self, row: dict) -> bool:
        if self.version and str(row.get("version") or "") != self.version:
            return False
        words = self.search.value.casefold().split()
        hay = " ".join([self._species_name(int(row.get("species") or 0), int(row.get("form") or 0)),
                        str(row.get("level", "")), version_name(str(row.get("version") or ""))]).casefold()
        return all(word in hay for word in words)

    def render(self) -> None:
        shown = [row for row in self.rows if self._matches(row)]
        limit = len(shown) if len(shown) < 30 else self.shown
        self.tiles.set([self._card(row) for row in shown[:limit]])
        self.count.value = tr('npc_trades.count', '{value0} of {value1}', value0=len(shown),
                              value1=len(self.rows))
        self.more.visible = len(shown) > limit
        self.render_queue()

    def _line(self, row: dict) -> str:
        """Level, version and, for one an NPC hands over without a trade, that it is a gift."""
        line = tr('npc_trades.line', 'Lv {value0} · {value1}', value0=row.get("level", 0),
                  value1=version_name(str(row.get("version") or "")))
        return f"{line} · {tr('npc_trades.gift', 'gift')}" if row.get("kind") == "gift" else line

    def _row_name(self, row: dict, key: str) -> str:
        """The trade's trainer (or nickname) as the chosen language's game names it."""
        names = row.get("names") or {}
        return (names.get(str(self.language)) or {}).get(key) or (row.get(key, "") if key == "ot" else "")

    def _card(self, row: dict) -> ft.Control:
        species = int(row.get("species") or 0)
        form = int(row.get("form") or 0)
        disabled = self.busy or (self.limit is not None and len(self.values) >= self.limit)
        return ft.Container(ft.Row([
            Sprite(self.app, species, False, size=MINI, form=form).control,
            ft.Column([t.text(self._species_name(species, form), 13, weight=ft.FontWeight.W_600, max_lines=1,
                              overflow=ft.TextOverflow.ELLIPSIS),
                       t.text(self._line(row), 12, t.MUTED, max_lines=1,
                              overflow=ft.TextOverflow.ELLIPSIS),
                       t.text(tr('npc_trades.trainer_line', 'OT {value0}', value0=self._row_name(row, "ot")),
                              11, t.FAINT, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS,
                              visible=bool(self._row_name(row, "ot")))],
                      spacing=0, expand=True),
        ], spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            padding=ft.Padding(10, 8, 10, 8), border_radius=10, border=ft.Border.all(1, t.BORDER),
            disabled=disabled, opacity=0.5 if disabled else 1.0,
            on_click=lambda e, r=row: self._pick(r))

    def render_queue(self) -> None:
        if not self.values:
            if not self.queued:
                self.queue.controls = []
            elif self.limit is None:
                self.queue.controls = [t.text(tr('npc_trades.choose_any', 'Choose trades; the host hands them over in this order.'), 12, t.MUTED)]
            else:
                self.queue.controls = [t.text(
                    tr('npc_trades.choose', 'Choose up to {value0} trades; the host hands them over in this order.',
                       value0=self.limit), 12, t.MUTED)]
            return
        rows = []
        for number, value in enumerate(self.values, start=1):
            rows.append(self._queued(value, number))
        if self.limit is None:
            note = tr('npc_trades.queued_unlimited', '{value0} queued, handed over in this order', value0=len(self.values))
        else:
            note = tr('npc_trades.queued_count', '{value0} of {value1} trades queued, in this order',
                      value0=len(self.values), value1=self.limit)
        rows.append(t.text(note, 12, t.MUTED))
        self.queue.controls = rows

    def _queued(self, value: dict, number: int) -> ft.Control:
        species = int(value.get("species") or 0)
        legal = bool(value.get("legal", True))
        return ft.Container(ft.Row([
            t.text(f"{number}.", 13, t.BLUE, weight=ft.FontWeight.W_700, width=24),
            Sprite(self.app, species, bool(value.get("shiny")), size=MINI,
                   form=int(value.get("form") or 0)).control,
            ft.Column([t.text(value.get("summary", self._species_name(species)), 13, weight=ft.FontWeight.W_600,
                              max_lines=2, overflow=ft.TextOverflow.ELLIPSIS),
                       t.badge(tr('npc_trades.legal', 'Legal') if legal else tr('npc_trades.not_legal', 'Not legal'),
                               t.GREEN if legal else t.RED, "check" if legal else "warning-diamond")],
                      spacing=2, expand=True),
            t.icon_button("close", lambda e, v=value: self._remove(v), tr('npc_trades.remove', 'Remove')),
        ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            padding=ft.Padding(10, 8, 10, 8), border_radius=10, border=ft.Border.all(1, t.BORDER),
            bgcolor=t.SELECTED)

    # Building

    def _summary(self, reply: dict) -> str:
        """The queue line in the pack's words: species, level, nature, ability, ball and item."""
        parts = [self._species_name(int(reply.get("species_id") or 0), int(reply.get("form_id") or 0))]
        if reply.get("shiny"):
            parts.append(tr('presentation.shiny', 'shiny'))
        parts.append(tr('npc_trades.summary_level', 'level {value0}', value0=reply.get("level", "")))
        parts += [translate(reply[key]) for key in ("nature", "ability", "ball") if reply.get(key)]
        if reply.get("ot"):
            parts.append(tr('npc_trades.ot', 'OT {value0}', value0=reply["ot"]))
        if reply.get("is_nicknamed") and reply.get("nickname"):
            parts.append(f"“{reply['nickname']}”")
        if reply.get("held_item"):
            parts.append(f"{tr('npc_trades.holding', 'holding')} {translate(reply['held_item'])}")
        return " · ".join(parts)

    def _recipe(self, row: dict) -> dict:
        """What is needed to make the same trade again with another Max out setting."""
        return {"key": row.get("key", ""), "species": int(row.get("species") or 0),
                "level": int(row.get("level") or 0), "language": int(self.language),
                "item": int(self.item)}

    def _build(self, recipe: dict, maxed: bool) -> dict:
        trainer = dict(self.app.settings.trainer(self.game), language=int(recipe.get("language") or 2))
        reply = SERVICE.make(self.game, int(recipe.get("species") or 0), trainer,
                             level=int(recipe.get("level") or 0),
                             options={"encounter": recipe.get("key", "")}, wear_ribbons=False)
        if reply.get("refused"):
            raise ValueError(translate(reply["refused"]))
        edit = {}
        if maxed:
            edit["finish"] = True          # the card's Max out: level 100, PP, records, ribbons
        if recipe.get("item"):
            edit["held_item"] = int(recipe["item"])
        if edit:
            edited = SERVICE.check(self.game, reply["file"], edit)
            if edited["legal"]:
                edited["file"] = SERVICE.keep(self.game, edited)
                reply = edited
        return {"file": reply["file"], "summary": self._summary(reply),
                "species": reply["species_id"], "form": reply.get("form_id", 0), "shiny": reply["shiny"],
                "legal": reply["legal"], "options": {}, "recipe": dict(recipe)}

    def _remake(self) -> None:
        """Makes the queued trades again under the switch's new setting."""
        if not self.values or self.busy:
            return
        self.busy = True
        maxed = self.maxed
        self.status.content = t.text(tr('npc_trades.remaking_queued', 'Making the queued trades again...'),
                                     12, t.MUTED)
        self.render()
        try:
            self.control.update()
        except RuntimeError:
            pass
        values = self.values

        def work():
            made, errors = [], []
            for value in values:
                recipe = value.get("recipe")
                if not recipe:
                    made.append(dict(value))
                    continue
                try:
                    made.append(self._build(recipe, maxed))
                except Exception as exc:      # noqa: BLE001  - keep the old copy and say why
                    made.append(dict(value))
                    errors.append(error_message(exc) or type(exc).__name__)

            def show():
                self.busy = False
                self.values = made
                self.status.content = (t.text("; ".join(errors), 12, t.RED, selectable=True)
                                       if errors else None)
                self.on_change([dict(v) for v in self.values])
                self.render()
                try:
                    self.control.update()
                except RuntimeError:
                    pass
            self.app.ui(show)
        threading.Thread(target=work, daemon=True).start()

    def _pick(self, row: dict) -> None:
        if self.busy or (self.limit is not None and len(self.values) >= self.limit):
            return
        species = int(row.get("species") or 0)
        recipe = self._recipe(row)
        maxed = self.maxed
        self.busy = True
        self.status.content = t.text(tr('npc_trades.making', 'Making {value0}...', value0=self._species_name(species)),
                                     12, t.MUTED)
        try:
            self.control.update()
        except RuntimeError:
            pass

        def work():
            error = ""
            try:
                entry = self._build(recipe, maxed)
            except Exception as exc:      # noqa: BLE001  - the card says why
                entry, error = None, error_message(exc) or str(exc)

            def show():
                self.busy = False
                self.status.content = t.text(error, 12, t.RED) if error else None
                if entry is not None:
                    self.values.append(entry)
                    self.on_change([dict(v) for v in self.values])
                    self.render()
                try:
                    self.control.update()
                except RuntimeError:
                    pass
            self.app.ui(show)
        threading.Thread(target=work, daemon=True).start()

    def _remove(self, value: dict) -> None:
        self.values = [v for v in self.values if v is not value]
        self.on_change([dict(v) for v in self.values])
        self.render()
        try:
            self.control.update()
        except RuntimeError:
            pass

    def refresh(self) -> None:
        pass
