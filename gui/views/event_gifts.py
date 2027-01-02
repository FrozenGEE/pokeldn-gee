"""The Mystery Gift - Simulated card: every Pokemon gift the game gave, from PKHeX's event database

(pokeldn.pokemon.Service.gift_events), searched by anything a tile shows. Up to the field's queue limit are

picked in order, each made fresh and legal for the app's trainer, then offered by the trade host

(docs/gift_simulated.md)."""

from pokeldn.app.i18n import t as tr



import threading

from datetime import date



import flet as ft



from gui import theme as t

from gui.views.npc_trades import languages

from gui.views.searchbox import SearchBox

from gui.views.pokemon import CLEAR_FROM, clear_button

from gui.views.sprites import MINI, Sprite, SpritePool

from gui.views.widgets import PixelActivity, shiny_icon, skeleton_list

from gui.localization import SERVICE, error_message, refusal_text, summary_text, translate

from pokeldn import pokemon as builder

from pokeldn.app.command import offers



PAGE = 24   # tiles shown at once, and how many Show more adds: each tile loads a sprite

BOX = 440   # the height of the list's scroll box, for more tiles than FIT

FIT = 10    # tiles that show whole without one: Legends Z-A has 8 gifts

ANY = "-"   # the Held item box's "any": the copy keeps the item its card gives

RIBBONLESS = ("za", "lgpe")   # games whose records carry no ribbon at all

# The held items the card's Held item box offers (the fork): every ball, PP Max, every mint, the two Bottle

# Caps, the six effort berries, the Fresh-Start Mochi and the Big Nugget, the dearest item to sell. PKHeX's

# item ids are the same in every game that takes these gifts; a game without an item lists no line for it.

ITEM_IDS = (*range(1, 17), 492, 493, 494, 495, 496, 497, 498, 499, 576, 851, 1785,   # every ball

            53,                                                                      # PP Max

            *range(1231, 1252),                                                     # every mint

            795, 796,                                                                # Bottle Cap, Gold Bottle Cap

            *range(169, 175),                                                        # Pomeg .. Tamato Berry

            2479,                                                                    # Fresh-Start Mochi

            581)                                                                     # Big Nugget

LANGUAGES = {1: tr('event_gifts.japanese_be4ee9', 'Japanese'), 2: tr('event_gifts.english_ba118b', 'English'), 3: tr('event_gifts.french_745819', 'French'), 4: tr('event_gifts.italian_fe1d9c', 'Italian'), 5: tr('event_gifts.german_a659b6', 'German'), 7: tr('event_gifts.spanish_341105', 'Spanish'), 8: tr('event_gifts.korean_04656c', 'Korean'),

             9: tr("event_gifts.simplified_chinese", "Simplified Chinese"),

             10: tr("event_gifts.traditional_chinese", "Traditional Chinese"),

             11: tr("event_gifts.latin_american_spanish", "Latin American Spanish")}

UNMADE = tr('event_gifts.illegal_pkhex_makes_no_legal_copy_3e6796', 'Illegal: PKHeX makes no legal copy')





def day(iso: str) -> str:

    try:

        return date.fromisoformat(iso).strftime(tr('event_gifts.d_b_y_ede2cc', '%d %b %Y')).lstrip("0")

    except ValueError:

        return ""





def species(event: dict) -> str:

    return translate(f"{event['species']}-{event['form']}" if event.get("form") else event["species"])





def facts(event: dict) -> str:

    """The Pokemon: species, level, Tera type, shininess and held item."""

    parts = [species(event), tr('event_gifts.lv_05ae97', 'Lv {value0}', value0=event['level']),

             tr('event_gifts.tera_163a27', 'Tera {value0}', value0=translate(event['tera'])) if event.get("tera") else "",

             {"always": tr("presentation.shiny", "shiny"), "random": tr('event_gifts.may_be_shiny_5d8e28', 'may be shiny')}.get(event["shiny"], ""), translate(event.get("held_item", ""))]

    return " · ".join(p for p in parts if p)





def origin(event: dict) -> str:

    """Whose it is, the language the card fixes, and when it was given."""

    parts = [tr('event_gifts.ot_a74fcc', 'OT {value0}', value0=event['ot']) if event.get("ot") else tr('event_gifts.your_ot_b89e3b', 'Your OT'), LANGUAGES.get(event.get("language"), ""),

             day(event.get("date", ""))]

    return " · ".join(p for p in parts if p)





def problem(event: dict) -> str:

    """Why a gift's copy is illegal, or "" for a legal one: PKHeX makes none, or no save in the trainer's

    language received the card (pokeldn.pokemon.Service.gift_event)."""

    if event.get("legal", True):

        return ""

    return tr('event_gifts.illegal_058818', 'Illegal: {value0}', value0=refusal_text(event['refused'])) if event.get("refused") else UNMADE





def warning(event: dict) -> str:

    """What the HOME tracker setting gave a gift HOME gave (docs/gui.md, The HOME tracker setting), or ""."""

    return translate(builder.HOME_TRACKER_WARNINGS.get(event.get("home_tracker", ""), ""))





def preset_markings(settings) -> list[int]:

    """Settings' Default markings (mod/markings_ext.py: 0 unmarked, 1 all blue, 2 all red, 3 the custom

    pattern), as the six shapes a gift wears; [] while unmarked, as a built Pokemon starts."""

    mode = int(getattr(settings, "default_markings", 0) or 0) if settings is not None else 0

    if not mode:

        return []

    if mode != 3:

        return [mode] * 6

    pattern = [int(v) for v in (getattr(settings, "custom_markings", []) or [])][:6]

    return (pattern + [0] * 6)[:6]





def haystack(event: dict) -> str:

    return " ".join([event["title"], facts(event), origin(event), translate(event.get("ball", "")), *(translate(m) for m in event.get("moves", ())),

                     problem(event), warning(event)]).casefold()





def matches(event: dict, words: list[str]) -> bool:

    """A number is a whole card or trainer ID, leading zeros or a # allowed ("0502" is card 502, never 1502); any

    other number is a whole word a tile shows (a refusal names card 1502); any other word is text it shows."""

    ids, text = {event["card_id"], event.get("trainer_id")}, haystack(event)

    return all(int(n) in ids or n in text.split() if (n := w.lstrip("#")).isdecimal() else w in text for w in words)





def hover(event: dict) -> str:

    """The card and trainer IDs, which tell apart gifts sharing a title and OT, then the moves."""

    ids = tr("event_gifts.card_id", "Card {value0}", value0=f"{event['card_id']:04d}")

    if event.get("trainer_id") is not None:

        ids += " · " + tr("event_gifts.trainer_id", "ID {value0}", value0=f"{event['trainer_id']:06d}")

    return "\n".join(filter(None, [ids, ", ".join(event.get("moves", ()))]))





def _chips(choices, picked) -> ft.Row:

    """A row of pickable capsules, one per (key, label); the picked one is outlined."""

    row = ft.Row(spacing=6, wrap=True, run_spacing=6)



    def render(selected, options=None):

        row.controls = [ft.Container(

            t.text(label, 12, t.TEXT if key == selected else t.MUTED, weight=ft.FontWeight.W_600),

            padding=ft.Padding(12, 6, 12, 6), border_radius=15,

            border=ft.Border.all(1, t.BLUE if key == selected else t.BORDER),

            bgcolor=t.SELECTED if key == selected else None, on_click=lambda e, k=key: pick(k))

            for key, label in (options if options is not None else choices)]



    def pick(key):

        picked(key)

        render(key)



    render(getattr(picked, "selected", ""))

    row.render = render

    return row







def matches(event: dict, words: list[str]) -> bool:

    """A number is a whole card or trainer ID, leading zeros or a # allowed ("0502" is card 502, never 1502); any

    other number is a whole word a tile shows (a refusal names card 1502); any other word is text it shows."""

    ids, text = {event["card_id"], event.get("trainer_id")}, haystack(event)

    return all(int(n) in ids or n in text.split() if (n := w.lstrip("#")).isdecimal() else w in text for w in words)



class EventGiftPicker:

    """An ordered queue of built Pokemon entries, each with its event's key and title."""





    # The Event Raids card offers no switch: every raid copy is finished already.

    OFFERS_MAX = True

    # The Event Raids card takes its catch's own item: no Held item box.

    OFFERS_ITEM = True



    def __init__(self, app, game: str, value: dict | list[dict] | None, on_change, limit: int | None = 1):

        self.app, self.game, self.on_change = app, game, on_change

        self.sprites = SpritePool(app)

        self.limit = None if limit is None else max(1, int(limit))

        self.queued = self.limit is None or self.limit > 1

        self.values = [dict(v) for v in offers(value)[:self.limit] if v.get("file")]

        self.events: list[dict] | None = None

        self.shown = PAGE

        self.busy = False

        self.search = t.field(hint=tr('gifts.search_field', 'Search'), expand=True,

                              on_change=self._searched)

        self.maxed = self.OFFERS_MAX and bool(getattr(getattr(app, "settings", None), "gift_maxed", False))

        self.max_switch = t.switch(self.maxed, self._maxed)

        # The card's own ribbons are kept either way; this switch keeps them the only ones (no WearAll).

        settings = getattr(app, "settings", None)

        self.card_ribbons = bool(getattr(settings, "gift_card_ribbons", False)) if settings is not None else False

        self.ribbon_switch = t.switch(self.card_ribbons, self._ribbons_only)

        self.max_row = ft.Row([

            ft.Column([t.text(tr('event_gifts.max_title', 'Max out'), 13),

                       t.text(self._max_help(), 12, t.MUTED)], spacing=1, expand=True),

            self.max_switch,

        ], spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER, visible=self.OFFERS_MAX)

        self.ribbon_row = ft.Row([

            ft.Column([t.text(tr('event_gifts.ribbons_only_title', "Only the card's ribbons"), 13),

                       t.text(tr('event_gifts.ribbons_only_help',

                                 "Keeps the card's own ribbons and marks and adds none of the game's others, "

                                 'even with Max out on.'),

                              12, t.MUTED)], spacing=1, expand=True),

            self.ribbon_switch,

        ], spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER,

            visible=False)   # no card carries a ribbon of its own: the switch would mislead

        # The Held item box (the fork): every gift the card makes carries the item picked here, in place of

        # its card's own; the box lists nothing until a word is typed, and starts as "any".

        self.item = next((int(v["item"]) for v in self.values if v.get("item")), 0)

        self.item_name = next((v.get("item_name", "") for v in self.values if v.get("item")), "")

        self.item_box = SearchBox(options=[], value=ANY, on_pick=self._item_picked, disabled=True,

                                  hint=tr('event_gifts.search_an_item', 'Search an item'))

        self.item_clear = t.pill_button(tr('event_gifts.clear_item', 'Clear'), self._clear_item,

                                        tr('event_gifts.keep_the_cards_own_item', "Keep the card's own item"))

        self.item_clear.visible = bool(self.item)

        self.item_row = t.titled_field(

            tr('event_gifts.held_item', 'Held item'), self.item_box.control,

            tr('event_gifts.held_item_help',

               'Every gift the card makes carries this item instead of the one its card gives. '

               'Any keeps the card as it is.'),

            trailing=self.item_clear)

        self.item_row.visible = self.OFFERS_ITEM

        # The Game language box (the fork): the gifts are made as a save of this language holds them, so a

        # Chinese-only card reads legal in Chinese and a refusable one in another language.

        settings = getattr(self.app, "settings", None)

        own = settings.own(self.game) if settings is not None and hasattr(settings, "own") else {}

        self.languages = languages(self.game)

        self.language = int(own.get("language") or getattr(settings, "language", 2) or 2)

        self.language = self.language if self.language in self.languages else 2

        self.language_box = t.dropdown([(str(code), name) for code, name in self.languages.items()], str(self.language),

                                       lambda e: self._language(int(e.control.value)))

        self.language_row = t.titled_field(

            tr('event_gifts.language', 'Game language'), self.language_box,

            tr('event_gifts.language_help',

               'The gifts are made as a save of this language holds them: a card that came out in one '

               'language only stays legal there.'))

        self.group = ""          # the category chip picked; "" is every card

        self.group_row = _chips(self._group_choices(), self._group_picked)

        self.count = t.text("", 12, t.MUTED)

        self.tiles = t.Flow([], 220, 6)

        self.more = t.secondary_button(tr('event_gifts.show_more_f5c9bd', 'Show more'), self._more, "chevron-down", visible=False)

        self.status = ft.Container()

        self.result = ft.Container()

        self.scroller = ft.Column([self.tiles.control, ft.Row([self.more], alignment=ft.MainAxisAlignment.CENTER)],

                                  spacing=10)

        self.box = ft.Container(self.scroller)

        self.control = ft.Column([self.result, self.status, ft.Row([self.search]), self.group_row,

                                  self.language_row, self.max_row, self.ribbon_row, self.item_row,

                                  self.count, self.box], spacing=10)

        self.tiles.set([skeleton_list(4, label=tr('event_gifts.reading_the_events_1abdf0', 'Reading the events'))], single=True)

        self._show_result()

        threading.Thread(target=self._load, daemon=True).start()



    # The events



    def _group_choices(self) -> list[tuple[str, str]]:

        """The category chips above the cards: every card, or one kind of them."""

        labels = {

            "home": tr('event_gifts.group_home_missing', 'Pokemon HOME gift (no HOME tracker)'),

            "official": tr('event_gifts.group_official', 'Official distribution'),

            "shiny": tr('event_gifts.group_shiny', 'Shiny'),

            "spewpa": tr('event_gifts.group_spewpa', 'Spewpa patterns'),

            "mine": tr('event_gifts.group_mine', 'Your OT'),

        }

        keys = {"za": ("home", "official", "shiny", "spewpa", "mine"),   # half its list is patterns

                "bdsp": ("official", "shiny", "mine"),

                "pla": ("official", "shiny", "mine")}.get(

                    self.game, ("home", "official", "shiny", "mine"))

        return [("", tr('event_gifts.all_a52ace', 'All'))] + [(key, labels[key]) for key in keys]



    @staticmethod

    def _home_card(event: dict) -> bool:

        """A card Pokemon HOME gave: PKHeX keeps them from card id 9000 (pokeldn.swsh.events.HOME_CARDS)."""

        return int(event.get("card_id") or 0) >= 9000 or "HOME" in str(event.get("title", ""))



    def _in_group_key(self, event: dict, key: str) -> bool:

        if not key:

            return True

        if key == "official":

            return not self._home_card(event)

        if key == "home":

            return self._home_card(event) and event.get("home_tracker") == "empty"

        if key == "missing":

            return event.get("home_tracker") == "empty"

        if key == "shiny":

            return event.get("shiny") == "always"

        if key == "spewpa":

            return int(event.get("species_id") or 0) == 665

        if key == "mine":

            return not event.get("ot")

        return True



    def _in_group(self, event: dict) -> bool:

        return self._in_group_key(event, self.group)



    def _live_groups(self) -> list[tuple[str, str]]:

        """The chips worth showing: one whose cards exist in this game (an empty filter is no filter)."""

        events = self.events or []

        return [(key, label) for key, label in self._group_choices()

                if not key or any(self._in_group_key(event, key) for event in events)]



    def _group_picked(self, key: str) -> None:

        self.group = key

        self._render()

        self._refresh()



    def _language(self, code: int) -> None:

        """The save language the gifts are made for; the cards re-read, as one may become legal or not."""

        self.language = code if code in self.languages else 2

        settings = getattr(self.app, "settings", None)

        if settings is not None:

            if hasattr(settings, "set_own"):

                settings.set_own(self.game, "language", self.language)

            else:

                settings.language = self.language

        threading.Thread(target=self._load, daemon=True).start()



    def _ribbons_only(self, e) -> None:

        """The card's ribbons stay; the game's other ribbons and marks are not put on."""

        self.card_ribbons = bool(e.control.value)

        settings = getattr(self.app, "settings", None)

        if settings is not None and hasattr(settings, "gift_card_ribbons"):

            settings.gift_card_ribbons = self.card_ribbons

            settings.save()

        if self.values and not self.busy:

            self._remake()



    def _max_help(self) -> str:

        """What the Max out switch changes; the Event Raids card already finishes its catches."""

        if self.game in RIBBONLESS:

            return tr('event_gifts.max_help_no_ribbons',

                      'Level 100, every Technical Record, max friendship and the '

                      'move reminder\'s moves. A step PKHeX refuses is skipped.')

        return tr('event_gifts.max_help',

                  'Level 100, full PP with PP Ups, every Technical Record, max friendship, the move '

                  'reminder\'s moves and the game\'s ribbons. A step PKHeX refuses is skipped.')



    def _load(self) -> None:

        try:

            events, error = SERVICE.gift_events(self.game, self.app.settings.trainer(self.game)), ""

        except Exception as exc:

            events, error = [], error_message(exc) or type(exc).__name__

        items = self._items() if self.OFFERS_ITEM and not error else []



        def show():

            if error:

                self.tiles.set([t.text(tr('event_gifts.the_events_could_not_be_read_523a5c', 'The events could not be read: {value0}', value0=error), 12, t.RED, selectable=True)], single=True)

            else:

                self.events = events

                self._render()

            self._show_items(items)

            self._refresh()

        self.app.ui(show)



    def _items(self) -> list[dict]:

        """The held items ITEM_IDS names that this game has, as the service lists them (its language's

        names); a game whose item list the service cannot read asks for the holdable ones instead. Legends

        Arceus holds no item at all: none."""

        for kind in ("items", "held"):

            try:

                names = SERVICE.names(self.game, kind) or []

            except Exception:

                names = []

            wanted = [n for n in names if int(n["id"]) in ITEM_IDS]

            if wanted:

                return wanted

        return []



    def _show_items(self, items: list[dict]) -> None:

        if not self.OFFERS_ITEM:

            return

        if not items:

            self.item_box.hint_text = tr('event_gifts.no_held_items', 'This game holds no item')

            self.item_box.disabled = True

        else:

            self.item_box.options = [ft.DropdownOption(key=ANY, text=tr('event_gifts.any_item', "Keep the card's own item")),

                                     *[ft.DropdownOption(key=str(n["id"]), text=n["name"]) for n in items]]

            self.item_box.value = str(self.item) if self.item else ANY

            self.item_box.disabled = False

        self.item_clear.visible = bool(self.item)

        try:

            self.item_box.control.update()

            self.item_clear.update()

        except RuntimeError:    # the card was redrawn away

            pass



    def _item_picked(self, e) -> None:

        """The Held item box: a pick (or Any) is what the gifts made from now on carry, and the ones

        already queued are made again with it."""

        self._set_item(e.control.value)



    def _clear_item(self, _e) -> None:

        self.item_box.value = ANY

        self._set_item(ANY)



    def _set_item(self, key) -> None:

        self.item = 0 if key in (None, "", ANY) else int(key)

        self.item_name = self.item_box.label(key) if self.item else ""

        self.item_clear.visible = bool(self.item)

        try:

            self.item_clear.update()

        except RuntimeError:

            pass

        if self.values and not self.busy:

            self._remake()



    def _render(self) -> None:

        if self.events is None:

            return

        self.sprites.sweep()

        words = self.search.value.casefold().split()


        found = [e for e in self.events if self._in_group(e) and matches(e, words)]

        self.group_row.render(self.group, self._live_groups())

        shown = len(found) if len(found) < 30 else self.shown

        self.tiles.set([self._tile(e) for e in found[:shown]])

        if not found:

            self.tiles.set([t.text(tr('event_gifts.no_event_pokemon_matches_ab000b', 'No event Pokemon matches.'), 12, t.MUTED)], single=True)


        self.count.value = tr('event_gifts.of_event_pokemon_newest_first_fbcbea', '{value0} of {value1} event Pokemon, newest first', value0=len(found), value1=len(self.events))

        self.more.visible = len(found) > shown

        few = len(found) <= FIT

        self.box.height, self.scroller.scroll = (None, None) if few else (BOX, ft.ScrollMode.AUTO)



    def _tile(self, event: dict) -> ft.Control:

        """An illegal copy's tile has a red outline, chosen or not, and says why; one with a HOME tracker

        warning, an amber one."""

        chosen = sum(event["key"] == value.get("event") for value in self.values)

        full = self.limit is not None and len(self.values) >= self.limit

        disabled = self.busy or (self.queued and full)

        shiny = event["shiny"] == "always"

        why, warned = problem(event), warning(event)

        head = [t.text(translate(event["title"]), 13, weight=ft.FontWeight.W_600, max_lines=1,

                       overflow=ft.TextOverflow.ELLIPSIS, expand=True)]

        if shiny:

            head.append(shiny_icon())

        if chosen and self.queued:

            head.append(t.text(tr('event_gifts.queued_3dddf6', '{value0} queued', value0=chosen), 11, t.BLUE))

        lines = [ft.Row(head, spacing=6),

                 t.text(facts(event), 12, t.SOFT, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),

                 t.text(origin(event), 12, t.MUTED, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)]

        for note, color in ((why, t.RED), (warned, t.AMBER)):

            if note:

                lines.append(ft.Row([t.pixel_icon("warning-diamond", size=12, color=color),

                                     t.text(note, 12, color, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS,

                                            expand=True)], spacing=6))

        return ft.Container(ft.Row([

            self.sprites.get(('event', id(event)), event["species_id"], shiny, size=MINI, form=event.get("form_id", 0)),

            ft.Column(lines, spacing=0, expand=True),

        ], spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER),

            padding=ft.Padding(10, 8, 10, 8), border_radius=10, tooltip=hover(event),

            border=ft.Border.all(1, t.RED if why else t.AMBER if warned else t.BLUE if chosen else t.BORDER),

            bgcolor=t.SELECTED if chosen else None, disabled=disabled, opacity=0.5 if disabled else 1.0,

            on_click=lambda e, key=event["key"]: self._pick(key))



    async def _searched(self, _e) -> None:

        self.shown = PAGE

        self._render()

        self._refresh()

        await self.scroller.scroll_to(offset=0)     # the matches start at the top



    def _more(self, _e) -> None:

        self.shown += PAGE

        self._render()

        self._refresh()



    def _refresh(self) -> None:

        try:

            self.control.update()

        except RuntimeError:    # the card was redrawn away

            pass



    # The gifts picked



    def _maxed(self, e) -> None:

        """The Max out switch: the copies the card makes from now on are finished for battle, and the ones

        queued are made again that way (or, switched off, the card's own copies again)."""

        self.maxed = bool(e.control.value)

        settings = getattr(self.app, "settings", None)

        if settings is not None and hasattr(settings, "gift_maxed"):

            settings.gift_maxed = self.maxed

            settings.save()

        if self.values and not self.busy:

            self._remake()



    def _request(self, key: str, trainer: dict) -> dict:

        """The service's fresh copy of the gift `key`: finished for battle while the switch is on,

        carrying the Held item box's item, and wearing Settings' preset markings."""

        return SERVICE.gift_event(self.game, key, trainer, maxed=self.maxed, item=self.item,

                                  markings=preset_markings(getattr(self.app, "settings", None)),

                                  card_ribbons=not self.card_ribbons)



    def _made(self, info: dict, key: str) -> dict:

        """The queue's entry for a service reply."""

        if info["refused"]:

            raise ValueError(tr('event_gifts.your_trainer_from_settings_cannot_receive_this_gift_91fa4c', 'Your trainer from Settings cannot receive this gift: {value0}.', value0=refusal_text(info['refused'])))

        return {"file": info["file"], "event": key, "title": info["title"],

                "species": info["species_id"], "shiny": info["shiny"],

                "form_id": info.get("form_id", 0),

                "summary": builder.summary(info), "legal": info["legal"],

                "home_tracker": info.get("home_tracker", ""),

                "encounter": info.get("canonical", info)["encounter"], "moves": info.get("canonical", info)["moves"], "ot": info["ot"],

                "your_ot": info["your_ot"], "handled": info.get("handled", False), "maxed": self.maxed,

                "item": self.item, "item_name": self.item_name if self.item else ""}



    def _remaking_note(self) -> str:

        """The status line of a remake; the Event Raids card catches its bosses again instead."""

        return tr('event_gifts.remaking_queued', 'Making the queued gifts again...')



    def _remake(self) -> None:

        """Makes the queued gifts again under the switch's new setting."""

        self.busy = True

        trainer = self.app.settings.trainer(self.game)

        self.status.content = ft.Row([PixelActivity(tr('event_gifts.making_the_pokemon_3eb53d', 'Making the Pokemon')),

                                      t.text(self._remaking_note(), 12, t.MUTED)], spacing=8)

        self._render()

        self._refresh()



        def work():

            try:

                made, error = [self._made(self._request(value["event"], trainer), value["event"])

                               for value in self.values], ""

            except Exception as exc:

                made, error = [], error_message(exc) or type(exc).__name__



            def done():

                self.busy = False

                if error:

                    self.status.content = t.text(error, 12, t.RED, selectable=True)

                else:

                    self.status.content = None

                    self.values = made

                    self.on_change([dict(v) for v in self.values] if self.queued

                                   else (dict(self.values[0]) if self.values else {}))

                    self._show_result()

                self._render()

                self._refresh()

            self.app.ui(done)

        threading.Thread(target=work, daemon=True).start()



    def _pick(self, key: str) -> None:

        """Makes a fresh copy and adds it to the queue. A one-slot picker keeps the old single-value shape."""

        if self.busy:

            return
        if self.queued and self.limit is not None and len(self.values) >= self.limit:

            self.status.content = t.text(tr('event_gifts.the_queue_is_full_one_session_carries_at_most_gifts_2e4715', 'The queue is full: one session carries at most {value0} gifts.', value0=self.limit),

                                         12, t.AMBER)

            self._refresh()

            return

        self.busy = True

        trainer = self.app.settings.trainer(self.game)

        self.status.content = ft.Row([PixelActivity(tr('event_gifts.making_the_pokemon_3eb53d', 'Making the Pokemon')),

                                      t.text(tr('event_gifts.making_a_fresh_copy_ab1ca3', 'Making a fresh copy...'), 12, t.MUTED)], spacing=8)

        self._render()

        self._refresh()



        def work():

            try:

                value, error = self._made(self._request(key, trainer), key), ""

            except Exception as exc:

                value, error = None, error_message(exc) or type(exc).__name__



            def done():

                self.busy = False

                if value is None:

                    self.status.content = t.text(error, 12, t.RED, selectable=True)

                else:

                    self.status.content = None

                    if not self.queued:

                        self.values = [value]

                        self.on_change(dict(value))

                    else:

                        self.values.append(value)

                        self.on_change([dict(v) for v in self.values])

                    self._show_result()

                self._render()

                self._refresh()

            self.app.ui(done)

        threading.Thread(target=work, daemon=True).start()



    def _remove(self, index: int) -> None:

        """Removes one queued gift without rebuilding the others."""

        if not 0 <= index < len(self.values):

            return

        self.values.pop(index)

        self._dropped()

    def _clear(self) -> None:

        self.values.clear()

        self._dropped()

    def _dropped(self) -> None:

        if not self.busy:

            self.status.content = None

        self.on_change([dict(v) for v in self.values] if self.queued else

                       (dict(self.values[0]) if self.values else {}))

        self._render()

        self._show_result()

        self._refresh()



    def _result_card(self, value: dict, number: int | None = None) -> ft.Control:

        legal = value.get("legal", False)

        title = translate(value.get("title", ""))

        if number is not None:

            title = tr('event_gifts._04903a', '{value0}. {value1}', value0=number, value1=title)

        detail = " · ".join(p for p in (tr("presentation.list_separator", ", ").join(translate(move) for move in value.get("moves", ())),

                                         f"OT {value.get('ot', '')}", value.get("item_name", "")) if p)

        lines = [ft.Row([t.text(title, 13, weight=ft.FontWeight.W_600, expand=True),

                         t.badge(tr('event_gifts.legal_4787ea', 'Legal') if legal else tr('event_gifts.not_legal_c66729', 'Not legal'), t.GREEN if legal else t.RED,

                                 "check" if legal else "warning-diamond")], spacing=8),

                 t.text(summary_text(value.get("summary", "")), 12, t.SOFT),

                 t.text(detail, 12, t.MUTED)]

        if value.get("maxed"):

            lines.append(ft.Row([t.badge(tr('event_gifts.max_badge', 'Maxed out'), t.BLUE, "check")]))

        if warned := builder.HOME_TRACKER_WARNINGS.get(value.get("home_tracker", "")):

            lines.append(ft.Row([t.badge(translate(warned), t.AMBER, "warning-diamond")]))

        trailing = ([t.icon_button("close", lambda e, n=number - 1: self._remove(n), tr('event_gifts.remove_this_gift_17ade5', 'Remove this gift'))]

                    if number is not None else [])

        return ft.Container(ft.Row([

            Sprite(self.app, int(value.get("species") or 0), bool(value.get("shiny")), size=MINI,

                   form=value.get("form_id", 0)).control,

            ft.Column(lines, spacing=2, expand=True),

            *trailing,

        ], spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER),

            padding=ft.Padding(10, 8, 10, 8), border_radius=10, bgcolor=ft.Colors.with_opacity(0.04, "#FFFFFF"),

            border=None if legal else ft.Border.all(1, t.RED))



    def _show_result(self) -> None:

        if not self.values:

            if not self.queued:

                self.result.content = None

            elif self.limit is None:

                self.result.content = t.text(tr('event_gifts.choose_gifts_they_trade_in_this_order', 'Choose gifts; they trade in this order.'), 12, t.MUTED)

            else:

                self.result.content = t.text(tr('event_gifts.choose_up_to_gifts_they_trade_in_this_order_e405ff', 'Choose up to {value0} gifts; they trade in this order.', value0=self.limit), 12, t.MUTED)

            return

        if not self.queued:

            self.result.content = self._result_card(self.values[0])

            return

        if self.limit is None:

            note = (tr('event_gifts.one_gift_queued', '1 gift queued') if len(self.values) == 1

                    else tr('event_gifts.n_gifts_queued_traded_in_this_order', '{value0} gifts queued, traded in this order', value0=len(self.values)))

        else:

            full = len(self.values) >= self.limit

            note = (tr('event_gifts.of_gifts_queued_traded_in_this_order_35fe63', '{value0} of {value1} gifts queued, traded in this order', value0=len(self.values), value1=self.limit)

                    + (tr('event_gifts.queue_full_2a0ffa', ' · queue full') if full else ""))

        self.result.content = ft.Column([
            ft.Row([t.text(note, 12, t.MUTED, expand=True),
                    *([clear_button(self.app, tr('event_gifts.clear_gifts', 'Clear every gift in the queue?'), self._clear)]
                      if len(self.values) >= CLEAR_FROM else [])]),
            *[self._result_card(value, n) for n, value in enumerate(self.values, start=1)],

        ], spacing=6)
