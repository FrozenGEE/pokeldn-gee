"""The Event Raids card: the Pokemon Scarlet and Violet's event Tera Raids let a player catch --
the 7-star "mightiest" series and the distribution raids such as the shiny Rayquaza -- from PKHeX's
own raid tables (pokeldn.pokemon.Service.raid_events). A click adds a fresh legal copy, caught by the
app's trainer, to the queue the trade host offers (docs/event_raids.md)."""
from pokeldn.app.i18n import t as tr

import threading
import random

import flet as ft

from gui import theme as t
from gui.views.pokemon import icon_choices
from gui.views.event_gifts import BOX, FIT, PAGE, EventGiftPicker
from gui.views.sprites import MINI, Sprite
from gui.views.widgets import PixelActivity
from gui.localization import SERVICE, error_message, summary_text, translate
from pokeldn import pokemon as builder


# Balls a Scarlet/Violet raid catch accepts (the other balls in the shared list are other games').
RAID_BALL_IDS = frozenset((*range(1, 16), *range(17, 27)))


def facts(event: dict) -> str:
    """The Pokemon: species, level, stars, Tera type and shininess."""
    shiny = ("always" if event.get("shiny") == "always" else
             "random" if event.get("shiny") == "random" else "")
    parts = [translate(event["species"]), tr('event_gifts.lv_05ae97', 'Lv {value0}', value0=event['level']),
             tr('event_raids.stars', '{value0}★', value0=event.get("stars", 0)),
             tr('event_raids.mightiest', 'Mightiest') if event.get("kind") == "might" else "",
             tr('event_gifts.tera_163a27', 'Tera {value0}', value0=translate(event['tera'])) if event.get("tera") else "",
             {"always": tr("presentation.shiny", "shiny"),
              "random": tr('event_gifts.may_be_shiny_5d8e28', 'may be shiny')}.get(shiny, "")]
    return " · ".join(p for p in parts if p)


def origin(event: dict) -> str:
    """Whose it is, and the ball a caught raid boss goes in."""
    return " · ".join(p for p in (tr('event_gifts.your_ot_b89e3b', 'Your OT'),
                                  translate(event.get("ball", ""))) if p)


def haystack(event: dict) -> str:
    return " ".join([event["title"], facts(event), origin(event), *(translate(m) for m in event.get("moves", ())),
                     str(event.get("stars", "")), str(event.get("kind", ""))]).casefold()


class EventRaidPicker(EventGiftPicker):
    """The gift card's queue and tiles, over PKHeX's event raid tables instead of its Mystery Gifts."""

    # The raid copy is the event's own; the switch finishes it for battle.
    OFFERS_MAX = True
    OFFERS_ITEM = False   # a caught raid boss keeps the item the game gives it


    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.ribbon_row.visible = False    # a raid catch's ribbons are its own; the card switch is gifts' 
        self.ball: int | str = "random"
        ball_names = [ball for ball in sorted(SERVICE.names(self.game, "balls"), key=lambda ball: ball["id"])
                      if ball["id"] in RAID_BALL_IDS]
        self._ball_ids = [int(ball["id"]) for ball in ball_names]
        balls = [("random", tr('egg.random', '随机'))] + [
            (str(ball["id"]), translate(ball["name"]))
            for ball in ball_names]
        self.ball_box = t.dropdown(balls, "random", lambda e: self._ball_picked(e.control.value))
        self._show_ball_icon = icon_choices(getattr(self, "app", None), self.ball_box, ball_names)
        language_col = ft.Column([
            self.language_row.controls[0],
            self.language_box,
        ], spacing=4, tight=True, expand=True)
        ball_title = ft.Row([
            ft.Container(t.text(tr('event_raids.ball_label', 'Ball'), 13), expand=True),
        ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER)
        ball_col = ft.Column([
            ball_title,
            self.ball_box,
        ], spacing=4, tight=True, expand=True)
        help_control = self.language_row.controls[2] if len(self.language_row.controls) > 2 else None
        combined = ft.Column([
            ft.Row([language_col, ball_col], spacing=10,
                   vertical_alignment=ft.CrossAxisAlignment.START),
            *([help_control] if help_control is not None else []),
        ], spacing=4, tight=True)
        self.language_row = combined
        self.control.controls[4] = combined


    def _ball_picked(self, value: str) -> None:
        self.ball = "random" if value in ("random", "any") else int(value)
        if self._show_ball_icon is not None:
            self._show_ball_icon(value)

    def _load(self) -> None:
        try:
            events, error = SERVICE.raid_events(self.game, self.app.settings.trainer(self.game)), ""
        except Exception as exc:
            events, error = [], error_message(exc) or type(exc).__name__

        def show():
            if error:
                self.tiles.set([t.text(tr('event_raids.could_not_read', 'The raid events could not be read: {value0}',
                                          value0=error), 12, t.RED, selectable=True)], single=True)
            else:
                self.events = events
                self._render()
            self._refresh()
        self.app.ui(show)

    def _more(self, _e) -> None:
        """Show more shows every match at once: the raid table is short enough to list whole."""
        self.shown = 10 ** 9
        self._render()
        self._refresh()

    def _group_choices(self) -> list[tuple[str, str]]:
        """The 7-star "mightiest" series apart from the distribution raids, or both."""
        return [("", tr('event_raids.all', 'All')),
                ("might", tr('event_raids.group_might', 'Mightiest series')),
                ("dist", tr('event_raids.group_dist', 'Event raids'))]

    def _in_group(self, event: dict) -> bool:
        return not self.group or event.get("kind") == self.group

    def _render(self) -> None:
        if self.events is None:
            return
        words = self.search.value.casefold().split()
        matches = [e for e in self.events if self._in_group(e) and all(w in haystack(e) for w in words)]
        self.tiles.set([self._tile(e) for e in matches[:self.shown]])
        if not matches:
            self.tiles.set([t.text(tr('event_raids.no_match', 'No raid Pokemon matches.'), 12, t.MUTED)], single=True)
        self.count.value = tr('event_raids.count', '{value0} of {value1} raid Pokemon',
                              value0=len(matches), value1=len(self.events))
        self.more.visible = len(matches) > self.shown
        few = len(matches) <= FIT
        self.box.height, self.scroller.scroll = (None, None) if few else (BOX, ft.ScrollMode.AUTO)

    def _tile(self, event: dict) -> ft.Control:
        chosen = sum(event["key"] == value.get("event") for value in self.values)
        disabled = self.busy or (self.limit is not None and len(self.values) >= self.limit)
        shiny = event.get("shiny") == "always"
        head = [t.text(translate(event["title"]), 13, weight=ft.FontWeight.W_600, max_lines=1,
                       overflow=ft.TextOverflow.ELLIPSIS, expand=True)]
        if shiny:
            head.append(t.pixel_icon("sparkles", size=12, color=t.AMBER, tooltip=tr('event_gifts.shiny_039a0a', 'Shiny')))
        if chosen and self.queued:
            head.append(t.text(tr('event_gifts.queued_3dddf6', '{value0} queued', value0=chosen), 11, t.BLUE))
        lines = [ft.Row(head, spacing=6),
                 t.text(facts(event), 12, t.SOFT, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                 t.text(origin(event), 12, t.MUTED, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)]
        return ft.Container(ft.Row([
            Sprite(self.app, event["species_id"], shiny, size=MINI, form=event.get("form_id", 0)).control,
            ft.Column(lines, spacing=0, expand=True),
        ], spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            padding=ft.Padding(10, 8, 10, 8), border_radius=10, tooltip=", ".join(event.get("moves", ())) or None,
            border=ft.Border.all(1, t.BLUE if chosen else t.BORDER),
            bgcolor=t.SELECTED if chosen else None, disabled=disabled, opacity=0.5 if disabled else 1.0,
            on_click=lambda e, key=event["key"]: self._pick(key))

    def _show_result(self) -> None:
        if not self.values:
            if not self.queued:
                self.result.content = None
            elif self.limit is None:
                self.result.content = t.text(tr('event_raids.choose_any',
                                                 'Choose raid Pokemon; they trade in this order.'), 12, t.MUTED)
            else:
                self.result.content = t.text(tr('event_raids.choose',
                                                 'Choose up to {value0} raid Pokemon; they trade in this order.',
                                                 value0=self.limit), 12, t.MUTED)
            return
        if not self.queued:
            self.result.content = self._result_card(self.values[0])
            return
        if self.limit is None:
            note = tr('event_raids.queued_any', '{value0} raid Pokemon queued, traded in this order', value0=len(self.values))
        else:
            full = len(self.values) >= self.limit
            note = (tr('event_raids.queued', '{value0} of {value1} raid Pokemon queued, traded in this order',
                       value0=len(self.values), value1=self.limit)
                    + (tr('event_raids.queue_full_short', ' \u00b7 queue full') if full else ""))
        self.result.content = ft.Column([
            t.text(note, 12, t.MUTED),
            *[self._result_card(value, n) for n, value in enumerate(self.values, start=1)],
        ], spacing=6)

    def _request(self, key: str, trainer: dict) -> dict:
        """The service's fresh caught copy of `key`: finished for battle while the Max out switch is on."""
        ball = self.ball
        if not isinstance(ball, int):
            ball = random.choice(self._ball_ids) if self._ball_ids else None
        return SERVICE.raid_event(self.game, key, trainer, maxed=self.maxed, ball=ball)

    def _made(self, info: dict, key: str) -> dict:
        """The queue's entry for a service reply, in the shape the gift card's queue uses."""
        return {"file": info["file"], "event": key, "title": info["title"],
                "species": info["species_id"], "shiny": info["shiny"],
                "form_id": info.get("form_id", 0),
                "summary": builder.summary(info), "legal": info["legal"],
                "home_tracker": info.get("home_tracker", ""),
                "encounter": info.get("canonical", info)["encounter"],
                "moves": info.get("canonical", info)["moves"], "ot": info["ot"],
                "your_ot": info.get("your_ot", True), "maxed": self.maxed}

    def _max_help(self) -> str:
        """A raid catch is the event's own until Max out finishes it for battle."""
        if getattr(self, "game", "") in ("za", "lgpe"):
            return tr('event_raids.max_help_no_ribbons',
                      'When on, finishes the caught Pokemon for battle: level 100, full PP, every Technical '
                      'Record, friendship 255 and the move reminder\'s moves. When off, exchanges the '
                      'original distribution as it is.')
        return tr('event_raids.max_help',
                  'When on, finishes the caught Pokemon for battle: level 100, full PP, every Technical '
                  'Record, friendship 255, the move reminder\'s moves and the game\'s ribbons. When off, '
                  'exchanges the original distribution as it is.')

    def _remaking_note(self) -> str:
        """The gift card says gifts; this card catches raid bosses again."""
        return tr('event_raids.remaking_queued', 'Catching the queued copies again...')

    def _pick(self, key: str) -> None:
        """Makes a fresh caught copy and adds it to the queue, as the gift card does."""
        if self.busy:
            return
        if self.limit is not None and len(self.values) >= self.limit:
            self.status.content = t.text(tr('event_raids.queue_full',
                                            'The queue is full: one session carries at most {value0} Pokemon.',
                                            value0=self.limit), 12, t.AMBER)
            self._refresh()
            return
        self.busy = True
        trainer = self.app.settings.trainer(self.game)
        self.status.content = ft.Row([PixelActivity(tr('event_gifts.making_the_pokemon_3eb53d', 'Making the Pokemon')),
                                      t.text(tr('event_raids.making_a_copy', 'Catching a fresh copy...'), 12, t.MUTED)],
                                     spacing=8)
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
