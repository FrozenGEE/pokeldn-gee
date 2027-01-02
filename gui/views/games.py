import functools
import os
import shlex
import threading
import time

from pathlib import Path

import flet as ft

from gui.app import keys_problem
from pokeldn import console_trainer, panel, progress

from pokeldn.app import bank, command, created, egg_watch, failure, panels, events_gallery, gift_builder, online, raid_rewards, received, runner
from pokeldn.ldn import LINK_PREFIX, ldnd, ldnd_daemon

from pokeldn.swsh import raid as swsh_raid, raid_event as swsh_raid_event
from pokeldn.sv import raid_event as raid_events
from gui import board, theme as t
from pokeldn import plugins
from pokeldn.app.catalog import Field, Game, Tool, activities, activity_of
from pokeldn.app.introspect import flags_of
from pokeldn.app.paths import SESSION
from pokeldn.app.settings import VERSIONS as VERSIONS_OF
from pokeldn.app.sprite_forms import display_form
from gui.views.settings import TRAINER_GAMES
from gui.views.event_gifts import EventGiftPicker
from gui.views.event_raids import EventRaidPicker
from gui.views.raid_event import species_name as event_species
from gui.views.pokemon import NAME_LISTS, VERSIONS, LinkCodePicker, NamePicker, OfferQueue, PokemonPicker
from gui.views.raid_event import FOLDED, RaidEventPicker
from gui.views.encounter import EncounterPicker
from gui.views.item_queue import ItemQueue
from gui.views.egg_picker import EggPicker
from gui.views.save_box import SaveBoxPicker
from gui.views.raid_partners import RaidPartnersPicker
from gui.views.raid_seed import RaidSeedPicker
from gui.views.lair_seed import LairSeedPicker
from gui.views.rewards import RewardPicker
from gui.views.reward_boss import RewardBossFinder
from gui.views.gifts import GiftBuilder
from gui.views.board_screen import BoardScreen
from gui.views.library import LibraryCard
from gui.views.panels import StatusCards, card_control
from gui.views.sprites import MINI, Sprite, SpritePool
from gui.views.widgets import CodeBlock, DigitCode, Log, PathField, open_folder, summary_line
from gui.localization import SERVICE, summary as pokemon_summary, summary_parts, summary_text, translate
from pokeldn.app.i18n import help_text, t as tr

EMPTY = "-"   # a dropdown option cannot carry an empty key
WAIT_HINT = 60   # seconds of waiting for the console before the panel asks whether it is on the right screen
RETRY_DELAY, RETRIES = 15, 3   # Settings, Retry failed trades: the wait before each retry, and how many in a row
SHOWN_EGGS_KEPT = 12           # eggs the egg page's check tab keeps, newest first
# The Tera Raid host's event fields (pokeldn/app/catalog.py) and the context fields an event narrows.
RAID_EVENT, RAID_DEN, RAID_CATCH = "--raid-event", "--raid-event-group", "--raid-catch-normal"
SETTLE_S = 0.25   # a pause in typing that saves the settings and redraws the session panel
RAID_BOSS, GIGANTAMAX, EVENT_BOSS, REWARDS = "--raid-boss", "--raid-gigantamax", "--raid-version", "--raid-reward"
REWARD_DEN_KEYS = (RAID_BOSS, GIGANTAMAX)   # a Max Raid's den follows its boss
WANTED_REWARD = "#wanted-reward"            # the finder's last item, offered again when it reopens

# A raid page opens on this Pokemon until the player picks another: level 100 (a five-star Max Raid),
# no move but Splash, so the first raid a host tries cannot go wrong. It is the Max Raid Boss only:
# a Tera Raid's boss comes from the raid seed, which the game reads out of the crystal.
RAID_DEFAULT_POKEMON = ("--raid-boss",)
MAGIKARP = {"species": "129", "level": "100", "options": {"moves": [150]}}
RAID_CONTEXT = {"--raid-version": ("version", "violet"), "--raid-map": ("map_name", "paldea"),
                "--raid-progress": ("progress", "4star"), "--raid-content": ("content", "standard")}
ADVANCED_NOTE = tr('games.the_tested_defaults_work_for_most_players_change_these__1815f2', 'Overrides the Basic tab.')


def version_field(tool: Tool) -> Field | None:
    """The launcher's --version; the "Your game" row at the top is its only picker."""
    return next((f for f in tool.fields if f.key == "--version"), None)


def tool_role(tool: Tool) -> str:
    """Who looks for whom, said from the console's side; a plugin's tool names its plugin."""
    if owner := plugins.owner(tool.key):
        return tr('games.plugin_c37b59', 'Plugin: {value0}', value0=owner.name)
    variant = dict(tool.variant)
    if variant.get("link") == "online":
        return tr('games.your_console_joins_pokeldn_which_reaches_your_partner_0a41b2', 'Your console joins pokeldn, which reaches your partner')
    if variant.get("role") == "host":
        return tr('games.your_console_joins_pokeldn_269e96', 'Your console joins pokeldn')
    if variant.get("role") == "join":
        return tr('games.pokeldn_joins_your_console_7e1f2f', 'pokeldn joins your console')
    return ""


def game_of(view) -> str:
    """-> the shown game's key; a raid view without one is Scarlet/Violet's."""
    return getattr(getattr(view, "game", None), "key", "sv")


def forget_unremembered(tool_values: dict, catalog: list[Game]) -> None:
    """Empties each field that is not `remembered` in the stored tool values, at launch."""
    for tool in (tool for game in catalog for tool in game.tools):
        for field in tool.fields:
            if not field.remembered:
                tool_values.get(tool.key, {}).get("values", {}).pop(field.key, None)


def translated_card(card: dict) -> dict:
    """A built-in run's English `[panel]` card in the selected pack's words."""
    return {**card, "title": translate(card["title"]),
            "chips": [(translate(label), value) for label, value in card["chips"]],
            "lines": [[translate(part) for part in line] if isinstance(line, list) else translate(line)
                      for line in card["lines"]]}


@functools.lru_cache(maxsize=64)
def icon_src(path: str):
    """A plugin game's icon, read once: the list redraws on every tool click and the client decodes each new src."""
    return t.image_src(Path(path).read_bytes())


class GamesView:
    def __init__(self, app):
        self._settling: threading.Timer | None = None
        self.app = app
        self.sprite_pool = SpritePool(app)    # the cards' sprites, kept across render_body
        self.catalog = plugins.games()   # the catalog with the enabled plugins' tools
        self.generation = plugins.generation
        self.game: Game = self.catalog[0]
        self.tool: Tool = self.game.tools[0]
        self.last: dict[tuple[str, str], str] = {}   # (game, activity) -> the key of the tool last shown there
        self.chosen: dict[tuple[str, str], dict] = {}   # (game, activity) -> each axis's option last shown there
        self.tab = "basic"
        self.search = ""
        self.sprites: dict[str, Sprite] = {}   # a species field's key -> the sprite on its card
        self.visible = False
        # The Tera Raid host's Raid event card is unfolded while its event is in use (show_raid_event).
        self.raid_event_open = False
        # Its Raid NPC partners card only folds: the choice stays in force (show_raid_partners). The
        # width its cards last had lets a redraw start on the columns that fit.
        self.raid_partners_open = False
        self.raid_partners_width = 0
        self.raid_partners = None              # the card shown, whose level follows Our Pokemon
        self.locks = []                        # (field, switch, note) the chosen gift can lock (command.locked)
        # The override of a boss a save catches once starts unchecked at every launch.
        for stored in app.settings.tool_values.values():
            stored.get("values", {}).pop(RAID_CATCH, None)
            self.raid_event_open = self.raid_event_open or bool(stored.get("values", {}).get(RAID_EVENT))
        forget_unremembered(app.settings.tool_values, self.catalog)
        command.restore_code_defaults(app.settings.tool_values, self.catalog)
        gift_builder.migrate(app.settings.tool_values)
        self.tree = ft.ListView(spacing=2, padding=ft.Padding(8, 8, 8, 8), expand=True)
        self.summary = t.text("", 12, t.MUTED, text_align=ft.TextAlign.CENTER)
        # The choices card hugs its rows, centred as the tabs above it.
        self.variants = ft.Column(spacing=t.GAP, horizontal_alignment=ft.CrossAxisAlignment.CENTER)  # render_variants
        self.cards = ft.Column(spacing=t.GAP)
        self.run_panel = ft.Column(spacing=t.GAP, visible=False)    # show_run_cards
        # The cards start below the toolbar and scroll under its glass.
        self.summary_line = ft.Container(self.summary, alignment=ft.Alignment.CENTER, padding=ft.Padding(12, 0, 12, 4))
        self.body = ft.ListView([self.variants, self.summary_line, self.run_panel, self.cards],
                                spacing=t.GAP, padding=ft.Padding(0, 62, 0, 24), expand=True)
        self.tabs = ft.Container()
        self.session = SessionPanel(app, self)
        center = ft.Stack([
            t.fade(self.body, 48),
            ft.Container(t.notch(self.tabs,
                                 ft.Row([t.icon_button("refresh", self._start_over, tr('games.start_over_tooltip', 'Start over: forget what this tool remembers')),
                                         t.icon_button("book-open", self._open_doc, tr('games.read_the_docs_for_this_game_ca6165', 'Read the docs for this game'))],
                                        spacing=0, tight=True)),
                         top=0, left=0, right=0),
        ], expand=True, size_change_interval=50, on_size_change=self._fit)
        self.panes = t.Panes(
            (tr('games.pane_games', 'Games'), "gamepad", t.panel(ft.Column([t.panel_header(tr('games.games_d9dae7', 'Games')), t.fade(self.tree)], spacing=0, expand=True), width=t.SIDEBAR_WIDTH)),
            (tr('games.pane_options', 'Options'), "sliders-horizontal", center),
            (tr('games.pane_session', 'Session'), "play", self.session.control))
        self.control = self.panes.control
        self.select(self.game, self.tool, update=False)

    def enter(self, game: str = "", tool: str = "", **_) -> None:
        """`game` and `tool` are catalog keys: the bank opens the trade it queued a Pokemon for."""
        self.visible = True
        if self.generation != plugins.generation:     # a plugin was turned on, off, added or removed
            self.generation, self.catalog = plugins.generation, plugins.games()
            game_now = next((g for g in self.catalog if g.key == self.game.key), self.catalog[0])
            tool_now = next((x for x in game_now.tools if x.key == self.tool.key), game_now.tools[0])
            self.app.ui(lambda: self.select(game_now, tool_now))
        chosen = next(((g, x) for g in self.catalog for x in g.tools if g.key == game and x.key == tool), None)
        if chosen:   # once the view is back on the page: a list rebuilt off it shows empty
            self.app.ui(lambda: self.select(*chosen))
        self.session.refresh(update=False)
        self.app.check_if_unknown()

    def leave(self) -> None:
        self.visible = False

    # State

    def stored(self, tool: Tool | None = None) -> dict:
        return self.app.settings.tool_values.setdefault((tool or self.tool).key, {"values": {}, "extra": {}})

    @property
    def values(self) -> dict:
        return self.stored()["values"]

    @property
    def extra(self) -> dict:
        return self.stored()["extra"]

    def set_value(self, field: Field, value, rebuild: bool = False, typed: bool = False) -> None:
        self.values[field.key] = value
        if typed:
            # A key press stores the value; the save and the session panel's redraw wait for a pause in typing.
            ft.context.disable_auto_update()
            tool = self.tool
            self.settle(lambda: self.set_value(field, self.values.get(field.key, value)) if self.tool is tool
                        else self.app.settings.save())
            return
        self.app.settings.save()
        picker = getattr(self, "reward_picker", None)
        if picker is not None and picker.den_of is not None and field.key in REWARD_DEN_KEYS and not rebuild:
            try:
                picker.follow()
            except RuntimeError:   # the card was redrawn away
                pass
        if rebuild:
            self.render_body()
            self.cards.update()
        elif field.kind == "pokemon" and self.raid_partners:
            self.raid_partners.follow_host()
        elif field.events:
            self.follow_locks()
        self.session.refresh()

    def settle(self, fn, delay: float = SETTLE_S) -> None:
        """Runs fn on the page once no other settle() call came for `delay` seconds."""
        if self._settling is not None:
            self._settling.cancel()
        self._settling = threading.Timer(delay, lambda: self.app.ui(fn))
        self._settling.daemon = True
        self._settling.start()

    def switched(self, field: Field, on: bool) -> None:
        """A switch redraws the cards only when another field shows, hides or changes with it: a redraw reads
        a Mystery Gift card's gift list again. A Shiny switch turns the sprites in place."""
        drives = any(field.key in (f.unless, f.requires) or f.when[:1] == (field.key,) for f in self.tool.fields)
        self.set_value(field, on, rebuild=drives)
        if field.shiny and not drives:
            for f in self.tool.fields:
                if f.key in self.sprites:
                    species = str(command.value_of(f, self.values) or "")
                    self.sprites[f.key].show(int(species) if species.isdigit() else 0, self.shiny())

    def follow_locks(self) -> None:
        """The switches the chosen Mystery Gift Pokemon locks follow it without a redraw, which would read the
        gift list again: off and disabled, their note saying why, while it has its own trainer."""
        for field, control, note in self.locks:
            why = command.locked(field, self.tool, self.values)
            control.value = bool(command.value_of(field, self.values)) and not why
            control.disabled, control.opacity = bool(why), 0.45 if why else 1.0
            note.value = self.description(field)
            for shown in (control, note):
                try:
                    shown.update()
                except RuntimeError:    # the card was redrawn away
                    pass

    def redraw(self) -> None:
        """Saves the values and redraws the cards and the session on them."""
        self.app.settings.save()
        self.render_body()
        self.cards.update()
        self.session.refresh()

    def set_raid_context(self, context: dict) -> None:
        """The raid finder's choice brings its version, region, progress and crystal with it; an
        event raid's, its den's delivery group in place of the crystal."""
        self.values.update({
            "--raid-version": context["version"],
            "--raid-map": context["map_name"],
            "--raid-progress": context["progress"],
        })
        if "event" in context:
            self.values[RAID_DEN] = str(context["group"])
        else:
            self.values["--raid-content"] = context["content"]
        self.redraw()

    def set_raid_event(self, key: str) -> None:
        """The raid finder's event choice: host that event's raids, or go back to a standard raid."""
        if key:
            self.values[RAID_EVENT] = key
            self.values.pop(FOLDED, None)
            self.raid_event_open = True
        else:
            self.values.pop(RAID_EVENT, None)
            self.raid_event_open = False
        self.redraw()

    # Event raids

    def show_raid_event(self, unfolded: bool) -> None:
        """Unfolds or folds the Raid event card. Folding sets its event aside, and the raid, its finder
        and the command are a standard raid's; unfolding brings the event back."""
        self.raid_event_open = unfolded
        if unfolded and not self.values.get(RAID_EVENT) and self.values.get(FOLDED):
            self.values[RAID_EVENT] = self.values.pop(FOLDED)
        elif not unfolded and self.values.get(RAID_EVENT):
            self.values[FOLDED] = self.values.pop(RAID_EVENT)
        self.redraw()

    # Max Raid (Host), Sword/Shield: a boss found by its reward

    def reward_finder(self, field: Field) -> ft.Control | None:
        """The boss card's "Find by reward", on a Sword/Shield Max Raid host's boss or event boss."""
        if self.tool.key not in command.SWSH_RAID_HOSTS or field.key not in (RAID_BOSS, EVENT_BOSS):
            return None
        return t.pill_button(tr('games.find_by_reward', 'Find by reward'),
                             lambda _e: RewardBossFinder(self.app, self.pick_reward_boss, self.raid_event(),
                                                         self.values.get(WANTED_REWARD, "")).open(),
                             tooltip=tr('games.find_by_reward_tip', 'Find the bosses whose den gives an item'))

    def pick_reward_boss(self, species, form, gigantamax, rank, count, event_key, item) -> None:
        """Hosts the boss the finder picked, with `item` among the rewards its den accepts."""
        row = swsh_raid.hosted_row(species, form, gigantamax)
        rows = command.value_of(next(f for f in self.tool.fields if f.key == REWARDS), self.values)
        self.values[REWARDS] = raid_rewards.with_wanted(
            rows if isinstance(rows, list) else [], swsh_raid.reward_choices(row, rank),
            swsh_raid.den_rewards(row, rank), item, count)
        self.values[WANTED_REWARD] = str(item)
        if event_key:
            self.values[EVENT_BOSS] = event_key
            self.redraw()
            return
        self.values[RAID_BOSS] = {"species": species, "level": str(swsh_raid.rank_level(rank)),
                                  "options": {"form": form} if form else {}}
        self.values[GIGANTAMAX] = bool(gigantamax)
        self.redraw()
        if getattr(self, "boss_picker", None) is not None:
            self.boss_picker.build()

    # NPC partners

    def show_raid_partners(self, unfolded: bool) -> None:
        """Unfolds or folds the Raid NPC partners card; its choice goes to the raid either way."""
        self.raid_partners_open = unfolded
        self.redraw()

    def raid_event(self):
        """-> the event the Raid event card chose, or None: none chosen, folded, or not in the gallery."""
        key = self.values.get(RAID_EVENT)
        if not key:
            return None
        try:
            return events_gallery.load(key, game=game_of(self))
        except (OSError, ValueError):
            return None

    def raid_context(self) -> dict:
        """-> the raid the tool's fields describe; an event's carries the event, its group and den."""
        context = {name: str(self.values.get(key, default)) for key, (name, default) in RAID_CONTEXT.items()}
        event = self.raid_event()
        if event is None:
            return context
        context = raid_events.constrain(event, {**context, "group": self.values.get(RAID_DEN)})
        den = next(d for d in raid_events.dens(event, context["version"]) if d.group == context["group"])
        return {**context, "event": event, "den": den.label}

    def constrain_raid(self) -> None:
        """Keeps the stored version, region, progress and den ones the chosen event spawns."""
        if game_of(self) != "sv" or self.raid_event() is None:
            return
        context = self.raid_context()
        wanted = {"--raid-version": context["version"], "--raid-map": context["map_name"],
                  "--raid-progress": context["progress"], RAID_DEN: str(context["group"])}
        if any(self.values.get(key) != value for key, value in wanted.items()):
            self.values.update(wanted)
            self.app.settings.save()

    def raid_choices(self, field: Field) -> tuple | None:
        """-> the choices of a raid context field the chosen event allows, or None to keep them all."""
        if game_of(self) != "sv":
            return None
        event = self.raid_event()
        if event is None or field.key not in ("--raid-version", "--raid-map", "--raid-progress"):
            return None
        context = self.raid_context()
        allowed = {"--raid-version": raid_events.versions(event), "--raid-map": ["paldea"],
                   "--raid-progress": raid_events.progresses(event, context["version"], context["group"])}
        return tuple((key, label) for key, label in field.choices if key in allowed[field.key])

    def gallery_changed(self) -> None:
        """The event gallery was downloaded or updated: the card and the raid redraw on it."""
        events_gallery.forget()
        self.redraw()

    # Rendering

    def select(self, game: Game, tool: Tool, update: bool = True) -> None:
        if tool is not self.tool:
            self.tab, self.search = "basic", ""
        self.game, self.tool = game, tool
        self.sync_version()
        row = (game.key, activity_of(game, tool).key)
        self.last[row] = tool.key
        self.chosen.setdefault(row, {}).update(tool.variant)
        # A built-in tool's name and choices say it all; a plugin's tool needs its own words.
        self.summary.value = tool.summary if plugins.owner(tool.key) else ""
        self.summary_line.visible = bool(self.summary.value)
        self.tabs.content = t.segmented([("basic", tr('games.basic_0e35f6', 'Basic'), "sliders-horizontal"),
                                          ("all", tr('games.advanced_9f088d', 'Advanced'), "bulletlist")], self.tab, self._tab, track=False)
        self.render_tree()
        self.render_variants()
        self.render_body()
        self.session.show(tool)
        if update:
            self.control.update()

    def pick(self, game: Game, tool: Tool) -> None:
        """A tool chosen in the list; on a phone its options come forward."""
        self.panes.show(1, update=False)
        self.select(game, tool)

    def render_tree(self) -> None:
        rows = []
        for game in self.catalog:
            open_ = game is self.game
            rows.append(ft.Container(ft.Row([
                ft.Container(ft.Image(src=icon_src(game.icon) if game.icon else f"games/{game.key}.png", width=36, height=36,
                                      fit=ft.BoxFit.CONTAIN, filter_quality=ft.FilterQuality.NONE,
                                      semantics_label=game.name),
                             width=40, height=36, alignment=ft.Alignment.CENTER),
                t.text(game.name, 13, t.TEXT if open_ else t.SOFT, weight=ft.FontWeight.W_600, expand=True),
            ], spacing=10), padding=ft.Padding(8, 6, 8, 6), border_radius=12,
                on_click=lambda e, g=game: self.select(g, g.tools[0])))
            if open_:
                for activity in activities(game):
                    active = self.tool in activity.tools
                    soon = all(x.unavailable for x in activity.tools)
                    name = t.text(activity.name, 13, t.TEXT if active else (t.FAINT if soon else t.MUTED))
                    role = tool_role(activity.tools[0]) if len(activity.tools) == 1 else ""
                    shown = next((x for x in activity.tools if x.key == self.last.get((game.key, activity.key))),
                                 activity.tools[0])
                    rows.append(ft.Container(ft.Row([
                        ft.Container(t.pixel_icon(activity.icon, size=18,
                                                  color=t.BLUE if active else t.FAINT),
                                     width=24, alignment=ft.Alignment.CENTER),
                        ft.Column([name, t.text(role, 11, t.FAINT, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS)],
                                  spacing=0, expand=True) if role else
                        ft.Container(name, expand=True),
                        t.badge(tr('games.soon_cf0ee3', 'Soon'), t.FAINT) if soon else ft.Container(),
                    ], spacing=10), padding=ft.Padding(24, 7, 8, 7), border_radius=12,
                        bgcolor=t.SELECTED if active else None,
                        on_click=lambda e, g=game, x=shown: self.pick(g, x)))
                rows.append(ft.Container(height=6))
        self.tree.controls = rows

    def show_run_cards(self, update: bool = True) -> None:
        """A built-in run's `[panel]` cards, above its tool's options while it runs and that tool is
        shown (SessionPanel.show_card)."""
        session = self.session
        running = bool(self.app.process and self.app.process.running)
        cards = session.run_cards if running and self.tool is session.running_tool else {}
        self.run_panel.controls = [card_control(translated_card(c)) for c in cards.values()]
        self.run_panel.visible = bool(cards)
        if update:
            try:
                self.run_panel.update()
            except RuntimeError:    # not on the page: the next render_body draws it
                pass

    def relayout(self) -> None:
        """The window changed width: Hosts/Joins and the rest lay out by compact, so they are drawn again."""
        self.render_variants()
        try:
            self.variants.update()
        except RuntimeError:    # not on the page yet: the next render draws it
            pass

    def render_variants(self) -> None:
        """A row of buttons for each choice the shown tool's activity offers: who hosts, the connection."""
        activity = activity_of(self.game, self.tool)
        rows = [t.choice_row(axis.label, list(options), dict(self.tool.variant)[name],
                             lambda option, a=name: self.select(self.game, activity.pick(
                                 self.chosen[(self.game.key, activity.key)], a, option)))
                for name, axis, options in activity.axes(self.tool)]
        settings, field = self.app.settings, self.version_field()
        # The version the launcher runs as, or with two saves of one game, the one this run trades with.
        if field is not None:
            choices = [(key, name, "gamepad") for key, name in field.choices]
        elif settings.split(self.game.key):
            names = dict(TRAINER_GAMES)
            choices = [(key, names[key], "gamepad") for key, _ in VERSIONS_OF[self.game.key]]
        else:
            choices = []
        if choices:
            rows.append(t.choice_row(tr('games.your_game', 'Your game'), choices, self.selected_version(), self._played))
        # Side by side while they fit: a phone's shrunken capsules let two choices share a line (Hosts/Joins
        # and Device/Online), the game's versions take the next.
        gap, run = (10, 6) if t.compact else (24, 12)
        self.variants.controls = [t.card_box(ft.Row(rows, spacing=gap, run_spacing=run, wrap=True,
                                                   alignment=ft.MainAxisAlignment.CENTER))] if rows else []
        self.variants.visible = bool(rows)

    def _played(self, version: str) -> None:
        self.app.settings.played[self.game.key] = version
        self.app.settings.save()
        self.select(self.game, self.tool)

    def render_body(self) -> None:
        self.raid_partners = self.reward_picker = self.boss_picker = None
        self.sprite_pool.sweep()
        self.show_run_cards(update=False)
        if self.tool.unavailable:
            self.tabs.visible = False
            self.cards.controls = [t.card(tr('games.not_available_yet_787406', 'Not available yet'), None, self.tool.unavailable)]
            return
        self.tabs.visible = True
        self.cards.controls = self.basic_cards() if self.tab == "basic" else self.all_rows()

    def _tab(self, key: str) -> None:
        self.tab = key
        self.render_body()
        self.cards.update()

    def _fit(self, e) -> None:
        ft.context.disable_auto_update()     # it updates what it changes; see t.fade()
        side = max(0, (e.width - t.READABLE_WIDTH) // 2)
        if self.body.padding.left != side:
            self.body.padding = ft.Padding(side, 62, side, 24)
            t.update_own(self.body)

    def _start_over(self, e) -> None:
        """Asks, then forgets this tool's saved choices: its form, gift and offer come back as on a first launch."""
        tool = self.tool

        def done(e):
            self.app.page.pop_dialog()
            self.app.settings.tool_values.pop(tool.key, None)
            if self.tool is tool:
                self.tab, self.search = "basic", ""
                self.select(self.game, tool)
            self.app.settings.save()
            self.session.refresh()

        self.app.page.show_dialog(t.dialog(
            title=t.text(tr('games.start_over_title', 'Start over?'), 18),
            content=t.text(tr('games.start_over_body', 'Everything you set in {value0} goes back to how it was the first time. '
                              'Files you saved, your bank and your settings stay.', value0=f"{self.game.name}, {tool.name}"), 13, t.SOFT, width=360),
            actions=[t.button(tr('games.cancel_19766e', 'Cancel'), lambda e: self.app.page.pop_dialog(), filled=False),
                     t.button(tr('games.start_over_button', 'Start over'), done)]))

    def _open_doc(self, e) -> None:
        self.app.navigate("docs", doc=self.tool.doc or self.game.doc or "plugins.md")

    # Basic tab

    def basic_cards(self) -> list[ft.Control]:
        cards, groups = [], {}
        self.constrain_raid()
        version = self.version_field()
        for field in self.tool.fields:
            if field.hidden or field is version or not command.applies(field, self.tool, self.values):
                continue
            if field.group:
                if field.group not in groups:
                    groups[field.group] = []
                    cards.append(("group", field.group))
                groups[field.group].append(field)
            else:
                cards.append(("field", field))
        out = []
        self.sprites = {}
        self.locks = []
        for kind, item in cards:
            if kind == "field" and item.kind == "builder":
                out.extend(GiftBuilder(self, item).cards())
            elif kind == "field" and item.kind == "raidevent":
                out.append(RaidEventPicker(self, item).control)
            elif kind == "field" and item.kind == "encounter":
                out.append(t.card(item.label, EncounterPicker(self, item).control, self.description(item)))
            elif kind == "field" and item.kind == "raidpartners":
                self.raid_partners = RaidPartnersPicker(self, item)
                out.append(self.raid_partners.control)
            elif kind == "field" and item.kind == "switch" and item.your_ot:
                control, note = self.input(item), t.text(self.description(item), 12, t.MUTED)
                self.locks.append((item, control, note))
                out.append(t.card(item.label, None, note, trailing=control))
            elif kind == "field" and item.kind == "switch":
                out.append(t.card(item.label, None, item.help, trailing=self.input(item)))
            elif kind == "field" and item.kind == "pokemon" and item.queued and not (item.events or item.raids):
                # "Add a trade" sits under the card, outside it.
                queue = self.offer_queue(item)
                queue.card = t.card(item.label, queue.control, self.description(item))
                out.append(queue.card)
                out.append(queue.footer)
            elif kind == "field" and item.kind == "rewards":
                # The reward card's Clear sits in its header corner, beside the title.
                control = self.input(item)
                out.append(t.card(item.label, control, self.description(item), trailing=self.reward_picker.clear))
            elif kind == "field" and item.kind == "itemqueue":
                out.append(t.card(item.label, self.input(item), self.description(item)))
            elif kind == "field" and item.kind == "egg":
                self.egg_picker = EggPicker(
                    self.app, self.game.key,
                    lambda value, field=item: self.set_value(field, value),
                    getattr(self.app, "settings", None),
                )
                out.append(self.egg_picker.control)
            elif kind == "field" and item.kind == "savebox":
                self.save_box = SaveBoxPicker(
                    self.app, self.game.key,
                    self.values.get(item.key),
                    lambda value, field=item: self.set_value(field, value),
                    getattr(self.app, "settings", None), label=item.label, help_text=item.help,
                )
                out.append(self.save_box.control)
            elif kind == "field":
                out.append(t.card(item.label, self.input(item), self.description(item),
                                  trailing=self.species_sprite([item]) or self.reward_finder(item)))
            else:
                fields = groups[item]
                sprite = self.species_sprite(fields)
                # A raid seed's boss card takes the full row: in a grid cell its six IV tiles squeeze to one letter wide.
                wide = [f for f in fields if f.kind == "raidseed"]
                # The language field reads like a gift page's own rows: its title, the box, then its help.
                language = [f for f in fields if f.key == "--language"]
                rest = [f for f in fields if f not in wide and f not in language]
                rows = [t.titled_field(f.label, self.input(f, grouped=True),
                                       tr('gifts.language_help_4e7a02',
                                          'The card is made for a game of this language: a Japanese '
                                          'cartridge lists only a host whose language is Japanese.'))
                        for f in language]
                # Three fields a row on a desktop card, two on a phone's: the widest the text still fits.
                if rest:
                    rows.append(t.field_grid([t.labeled_control(f.label, self.input(f, grouped=True))
                                              for f in rest], 160, max_columns=3))
                rows += [t.labeled_control(f.label, self.input(f, grouped=True)) for f in wide]
                out.append(t.card(item, ft.Column(rows, spacing=10),
                                  " ".join(f.help for f in fields
                                           if f.help and f.key != "--language"), trailing=sprite))
        if not self.tool.fields:
            out.append(t.text(tr('games.nothing_to_fill_in_10f2c5', 'Nothing to fill in.'), 13, t.MUTED))
        owner = plugins.owner(self.tool.key)
        self.plugin_cards = StatusCards(owner) if owner is not None else None
        self.library_card = LibraryCard(self.app, owner) if owner is not None and owner.library else None
        if self.plugin_cards:
            out.insert(0, self.plugin_cards.control())
        if self.library_card:
            out.append(self.library_card.control())
        if self.tool.key.endswith("-item-host"):
            out.append(t.card(
                tr('catalog.dex_notes_title', 'Notes'),
                ft.Column([t.text(tr(key, default), 12, t.MUTED, selectable=True)
                           for key, default in self.dex_notes()], spacing=6)))
        return out

    def dex_notes(self) -> list[tuple[str, str]]:
        """The Notes card lines for the Pokedex exchange pages, per game."""
        g = self.game.key
        if g == "za":
            return [
                ("catalog.za_dex_notes_shiny",
                 "01. If the Pokemon has no legal Shiny, Alpha, gender, size or other setting with a legal source in this game, it is generated from a legal source and traded."),
                ("catalog.za_dex_notes_items",
                 "02. Only rare obtainable held items are included, such as Hyper Berries, Apricorn Balls, Master Balls, Gold and Silver Bottle Caps and Big Nugget."),
                ("catalog.za_dex_notes_min",
                 "03. \"Lowest\" uses the Pokemon's lowest legal level. For example, Chikorita is met at level 5, and Meganium's lowest legal level is 32."),
                ("catalog.za_dex_notes_forms",
                 "04. Mega and Primal forms are not exchanged as separate forms: the base form is traded and mega-evolves with its own Mega Stone."),
                ("catalog.za_dex_notes_legal",
                 "05. Every Pokemon on this page is legal, even when the settings allow trading non-legal Pokemon."),
                ("catalog.za_dex_notes_running",
                 "06. To change settings midway, stop the exchange first and start it again for the changes to take effect. Progress is not refreshed while exchanging."),
            ]
        if g == "pla":
            return [
                ("catalog.pla_dex_notes_release",
                 "01. Pokemon here do not hold items. In Legends: Arceus, releasing Pokemon from the pastures yields random resources such as Grit Dust, Grit Gravel, Grit Pebble and Grit Rock; Alpha Pokemon give more."),
                ("catalog.pla_dex_notes_min",
                 "02. Each species/form has its own lowest legal level (for example, Growlithe 26, Bidoof 2). \"Random\" picks a random legal level; \"Lowest\" picks the lowest legal level."),
                ("catalog.pla_dex_notes_shiny",
                 "03. If a chosen Shiny, Alpha, gender, size or other setting has no legal source in this game, it is generated from a legal source and traded."),
                ("catalog.pla_dex_notes_forms",
                 "04. Forms that cannot be legally obtained in this game are hidden from the exchange."),
                ("catalog.pla_dex_notes_legal",
                 "05. Every Pokemon on this page is legal, even when the settings allow trading non-legal Pokemon."),
                ("catalog.pla_dex_notes_running",
                 "06. To change settings midway, stop the exchange first and start it again for the changes to take effect. Progress is not refreshed while exchanging."),
            ]
        if g == "lgpe":
            return [
                ("catalog.lgpe_dex_notes_items",
                 "01. In Let's Go, traded Pokemon do not hold items."),
                ("catalog.lgpe_dex_notes_source",
                 "02. If a chosen Shiny, gender or form has no legal source in this game, it is generated from a legal source and traded."),
                ("catalog.lgpe_dex_notes_min",
                 "03. \"Lowest\" uses the Pokemon's lowest legal level."),
                ("catalog.lgpe_dex_notes_forms",
                 "04. Forms that cannot be legally obtained in this game are hidden from the exchange."),
                ("catalog.lgpe_dex_notes_legal",
                 "05. Every Pokemon on this page is legal, even when the settings allow trading non-legal Pokemon."),
                ("catalog.lgpe_dex_notes_running",
                 "06. To change settings midway, stop the exchange first and start it again for the changes to take effect. Progress is not refreshed while exchanging."),
            ]
        if g == "swsh":
            return [
                ("catalog.swsh_dex_notes_everstone",
                 "01. Pokemon that evolve by trading are sent holding an Everstone, so they stay unevolved."),
                ("catalog.swsh_dex_notes_items",
                 "02. Only rare obtainable held items are included, such as the three Max items, Apricorn Balls, Master Balls, Gold and Silver Bottle Caps, Big Nugget and Ability Patch."),
                ("catalog.swsh_dex_notes_source",
                 "03. If a chosen Shiny, gender or form has no legal source in this game, it is generated from a legal source and traded."),
                ("catalog.swsh_dex_notes_min",
                 "04. \"Lowest\" uses the Pokemon's lowest legal level."),
                ("catalog.swsh_dex_notes_forms",
                 "05. Forms that cannot be legally obtained in this game are hidden from the exchange."),
                ("catalog.swsh_dex_notes_legal",
                 "06. Every Pokemon on this page is legal, even when the settings allow trading non-legal Pokemon."),
                ("catalog.swsh_dex_notes_running",
                 "07. To change settings midway, stop the exchange first and start it again for the changes to take effect. Progress is not refreshed while exchanging."),
            ]
        if g == "bdsp":
            return [
                ("catalog.bdsp_dex_notes_everstone",
                 "01. Pokemon that evolve by trading are sent holding an Everstone, so they stay unevolved."),
                ("catalog.bdsp_dex_notes_items",
                 "02. Only rare obtainable held items are included, such as Apricorn Balls, Master Balls, Nugget, Ability Patch and Gold and Silver Bottle Caps."),
                ("catalog.bdsp_dex_notes_source",
                 "03. If a chosen Shiny, gender or form has no legal source in this game, it is generated from a legal source and traded."),
                ("catalog.bdsp_dex_notes_min",
                 "04. \"Lowest\" uses the Pokemon's lowest legal level."),
                ("catalog.bdsp_dex_notes_forms",
                 "05. Forms that cannot be legally obtained in this game are hidden from the exchange."),
                ("catalog.bdsp_dex_notes_legal",
                 "06. Every Pokemon on this page is legal, even when the settings allow trading non-legal Pokemon."),
                ("catalog.bdsp_dex_notes_running",
                 "07. To change settings midway, stop the exchange first and start it again for the changes to take effect. Progress is not refreshed while exchanging."),
            ]
        if g == "sv":
            return [
                ("catalog.sv_dex_notes_everstone",
                 "01. Pokemon that evolve by trading are sent holding an Everstone, so they stay unevolved."),
                ("catalog.sv_dex_notes_items",
                 "02. Only rare obtainable held items are included, such as Big Nugget, Apricorn Balls, Master Balls and Bottle Caps."),
                ("catalog.sv_dex_notes_source",
                 "03. If a chosen Shiny, gender, size, form or other setting has no legal source in this game, it is generated from a legal source and traded."),
                ("catalog.sv_dex_notes_min",
                 "04. \"Lowest\" uses the Pokemon's lowest legal level."),
                ("catalog.sv_dex_notes_forms",
                 "05. Pokemon and forms that cannot be legally obtained in Scarlet/Violet are hidden, such as the Poké Ball Pattern Vivillon, or some of Pikachu's cap forms. Various Vivillon patterns, Rotom forms and Flabébé colors can be traded normally."),
                ("catalog.sv_dex_notes_legal",
                 "06. Every Pokemon on this page is legal, even when the settings allow trading non-legal Pokemon."),
                ("catalog.sv_dex_notes_running",
                 "07. To change settings midway, stop the exchange first and start it again for the changes to take effect. Progress is not refreshed while exchanging."),
            ]
        return []

    def plugin_changed(self, plugin_id: str) -> None:
        """A run's `[panel]` line changed what plugin `plugin_id` shows; redraws it if it is on the page."""
        if not self.visible or self.tab != "basic":
            return
        for part in (getattr(self, "plugin_cards", None), getattr(self, "library_card", None)):
            if part is not None and part.plugin.id == plugin_id:
                part.refresh()

    def shiny(self) -> bool:
        return any(bool(command.value_of(f, self.values)) for f in self.tool.fields
                   if f.shiny and command.applies(f, self.tool, self.values))

    def species_sprite(self, fields: list[Field]) -> ft.Control | None:
        field = next((f for f in fields if f.kind == "species"), None)
        if field is None:
            return None
        value = str(command.value_of(field, self.values) or "")
        sprite = Sprite(self.app, int(value) if value.isdigit() else 0, self.shiny(), size=MINI)
        self.sprites[field.key] = sprite
        return sprite.control

    def description(self, field: Field) -> str:
        selected = command.value_of(field, self.values)
        detail = dict(field.choice_help).get(selected, "") if field.kind == "choice" else ""
        why = command.locked(field, self.tool, self.values) if field.your_ot else ""
        return " ".join(part for part in (field.help, detail, translate(why)) if part)

    def version_field(self) -> Field | None:
        return version_field(self.tool)

    def sync_version(self) -> None:
        """One game choice for every tool of a game: the row's pick becomes this tool's --version."""
        field = self.version_field()
        picked = self.app.settings.played.get(self.game.key)
        if field is not None and picked in dict(field.choices):
            self.values[field.key] = picked

    def selected_version(self) -> str:
        field = self.version_field()
        if field is not None:
            return str(command.value_of(field, self.values) or "")
        return self.app.settings.version(self.game.key) if self.app.settings.split(self.game.key) else ""

    def offer_queue(self, field: Field) -> OfferQueue:
        return OfferQueue(self.app, self.game.key, command.value_of(field, self.values), field.queue,
                          lambda v: self.set_value(field, v), version=self.selected_version())

    def input(self, field: Field, grouped: bool = False) -> ft.Control:
        value = command.value_of(field, self.values)
        if field.kind == "switch":
            why = command.locked(field, self.tool, self.values) if field.your_ot else ""
            control = t.switch(bool(value) and not why, lambda e: self.switched(field, e.control.value))
            control.disabled, control.opacity = bool(why), 0.45 if why else 1.0   # follow_locks
            return control
        if field.kind == "choice":
            choices = self.raid_choices(field) or field.choices
            control = t.dropdown([(k or EMPTY, translate(label)) for k, label in choices], value or EMPTY,
                                 on_select=lambda e: self.set_value(
                                     field, "" if e.control.value == EMPTY else e.control.value, rebuild=True))
            control.disabled = len(choices) == 1 and len(field.choices) > 1   # an event leaves one
            return control
        if field.kind == "raideventboss":
            event = self.raid_event()
            bosses = swsh_raid_event.hostable(event) if event is not None else []
            # Show the strongest ranks first, keeping the table's order within one rank.
            bosses = sorted(bosses, key=lambda row: -row[1])
            options = [(f"{v}:{stars}:{n}:{area}",
                        f"{'★' * stars} {event_species(b.name)} · Lv {b.level} · {translate(v.title())}" + (f" · {translate(area)}" if area != "Wild Area" else ""))
                       for v, stars, n, area, b in bosses]
            keys = [k for k, _ in options]
            chosen = value if value in keys else (keys[0] if keys else "")
            if chosen != value and chosen:
                self.values[field.key] = chosen
            options = [(key, translate(label)) for key, label in options]
            control = t.dropdown(options or [(EMPTY, tr('games.no_boss_of_this_event_is_in_a_regular_den', "No boss of this event is in a regular den, and a joining console refuses any other boss"))],
                                 chosen or EMPTY, on_select=lambda e: self.set_value(field, e.control.value, rebuild=True))
            control.disabled = not options
            return control
        if field.kind == "raidden":
            event, context = self.raid_event(), self.raid_context()
            dens = raid_events.dens(event, context["version"]) if event is not None else []
            control = t.dropdown([(str(d.group), translate(d.label)) for d in dens], str(context.get("group", "")),
                                 on_select=lambda e: self.set_value(field, e.control.value, rebuild=True))
            control.disabled = len(dens) == 1
            return control
        if field.kind in NAME_LISTS:
            def picked(v):
                self.set_value(field, v)
                if field.key in self.sprites:
                    self.sprites[field.key].show(int(v) if str(v).isdigit() else 0, self.shiny())
            return NamePicker(self.app, self.game.key, field.kind, value, picked,
                              optional=not field.default,
                              typeahead=field.kind in ("species", "item", "bag")).control
        if field.kind == "npctrade":
            from gui.views.npc_trades import NpcTradePicker
            return NpcTradePicker(self.app, self.game.key, value, lambda v: self.set_value(field, v),
                                  limit=field.queue).control
        if field.kind == "pokemon" and (field.events or field.raids):
            values = self.values

            def picked(chosen):
                if self.values is values:
                    self.set_value(field, chosen)
                else:
                    values[field.key] = chosen
                    self.app.settings.save()

            picker = EventRaidPicker if field.raids else EventGiftPicker
            return picker(self.app, self.game.key, value, picked,
                          limit=field.queue).control
        if field.kind == "pokemon" and field.queued:
            return self.offer_queue(field).control
        if field.kind == "pokemon":
            first = command.offers(value)
            # A raid's Pokemon never hatches, and ours starts at level 100; a Max Raid's Boss keeps its
            # level, which sets the den's stars.
            raid = self.tool.activity in ("tera-raid", "max-raid")
            # A raid page opens on the Pokemon it hands out until the player picks another: a
            # Magikarp whose only move is Splash, the cheapest raid there is.
            seeded = raid and not first and field.key in RAID_DEFAULT_POKEMON
            picker = PokemonPicker(self.app, self.game.key, dict(MAGIKARP) if seeded else (first[0] if first else {}),
                                 lambda v: self.set_value(field, v),
                                 version=self.selected_version(),
                                 raid=raid, level100=raid and field.key != "--raid-boss",
                                 seeded=seeded)
            return picker.control
        if field.kind == "rewards":
            den = (lambda: command.reward_den(self.tool, self.values)) if self.tool.key in command.SWSH_RAID_HOSTS else None
            self.reward_picker = RewardPicker(self.app, self.game.key, value, lambda v: self.set_value(field, v), den=den)
            return self.reward_picker.control
        if field.kind == "itemqueue":
            return ItemQueue(self.app, self.game.key, value, lambda v: self.set_value(field, v)).control
        if field.kind == "raidseed":
            return RaidSeedPicker(self.app, value, lambda v: self.set_value(field, v),
                                  context=self.raid_context, on_context_change=self.set_raid_context,
                                  on_event_change=self.set_raid_event).control
        if field.kind == "lairseed":
            return LairSeedPicker(self.app, value, lambda v: self.set_value(field, v)).control
        if field.kind == "linkcode":
            return LinkCodePicker(self.app, value, lambda v: self.set_value(field, v)).control
        if field.kind == "code":
            return DigitCode(value, lambda v: self.set_value(field, v), length=field.length).control
        if field.kind == "file":
            shown = value.get("save", "") if isinstance(value, dict) else (value or "")
            return PathField(self.app.picker, lambda: os.path.expanduser("~"), shown, "file", field.exts,
                             lambda v: self.set_value(field, v)).control
        def refused(value) -> str:
            return (command.limit_error(field, value) if field.limits
                    else command.code_error(field, value) if field.bounds else "")

        def changed(e):
            if field.limits or field.bounds:
                e.control.error = refused(e.control.value) or None
                e.control.update()
            self.set_value(field, e.control.value, typed=True)

        box = t.field(value=str(value), mono=field.kind == "number", error_max_lines=2,
                      digits=field.kind == "number",
                      width=180 if field.kind == "number" and not grouped else None,
                      error=refused(value) or None, on_change=changed,
                      expand=field.kind != "number" or grouped)
        return box if grouped or field.kind == "number" else ft.Row([box])

    # All tab

    def all_rows(self) -> list[ft.Control]:
        search = t.search_field(tr('games.search_the_options_596033', 'Search the options'), self._search, self.search)
        self.flag_list = ft.Column(spacing=0)
        self._fill_flags()
        return [t.card(tr('games.advanced_options_9443ff', 'Advanced options'), ft.Column([search, self.flag_list], spacing=10,
                                                     horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
                       ADVANCED_NOTE)]

    def _search(self, e) -> None:
        self.search = e.control.value
        self._fill_flags()
        self.flag_list.update()

    def _fill_flags(self) -> None:
        try:
            flags = flags_of(self.tool.script)
        except Exception as error:
            self.flag_list.controls = [t.text(tr('games.could_not_read_the_options_8d9eb8', 'Could not read the options: {value0}', value0=error), 12, t.RED)]
            return
        query = self.search.lower().strip()
        hidden = {f.option: f for f in self.tool.fields if f.hidden}
        if any(f.kind == "builder" for f in self.tool.fields):   # the Gift card sets these
            owned = gift_builder.owned_flags(self.tool)
            flags = [f for f in flags if f.option not in owned]
        if (version := version_field(self.tool)) is not None:     # the "Your game" row sets it
            owned = set(version.flag) if isinstance(version.flag, tuple) else {version.flag}
            flags = [f for f in flags if f.option not in owned]
        rows = []
        # The settings kept off the Basic tab come first.
        for flag in sorted(flags, key=lambda f: f.option not in hidden):
            field = hidden.get(flag.option)
            localized = help_text(self.tool.key, flag.option, flag.help)
            text = " ".join((flag.option, flag.help, localized, field.label, field.help) if field else (flag.option, flag.help, localized))
            if query and query not in text.lower():
                continue
            rows.append(self.flag_row(flag))
        empty = tr('games.no_option_matches_278e25', 'No option matches.') if flags else tr('games.this_tool_takes_no_options_beyond_its_basic_fields_260710', 'This tool takes no options beyond its Basic fields.')
        self.flag_list.controls = rows[:200] or [t.text(empty, 12, t.MUTED)]

    def flag_row(self, flag) -> ft.Control:
        # A field kept off the Basic tab is set here, on its own value, default included.
        bound = next((f for f in self.tool.fields if f.hidden and f.option == flag.option), None)
        value = command.value_of(bound, self.values) if bound else self.extra.get(flag.option)
        switch = flag.kind == "switch" or (bound is not None and bound.kind == "switch")

        def store(v, typed=False):
            if bound:
                self.set_value(bound, v if v not in (None, "") else bound.default, typed=typed)
                return
            if v in (None, "", False):
                self.extra.pop(flag.option, None)
            else:
                self.extra[flag.option] = v
            if typed:
                ft.context.disable_auto_update()
                self.settle(lambda: (self.app.settings.save(), self.session.refresh()))
                return
            self.app.settings.save()
            self.session.refresh()
            if flag.kind == "choice":
                self._fill_flags()
                self.flag_list.update()

        if switch:
            control = t.switch(bool(value), lambda e: store(e.control.value))
        elif bound is not None and bound.choices:
            control = ft.Container(t.dropdown([(key or EMPTY, translate(label)) for key, label in bound.choices],
                                              value or EMPTY,
                                              on_select=lambda e: store("" if e.control.value == EMPTY else e.control.value)),
                                   width=260)
        elif flag.kind == "choice":
            control = ft.Container(t.dropdown([(EMPTY, tr("games.default_choice", "default"))] + [(c, translate(c)) for c in flag.choices],
                                              value or EMPTY,
                                              on_select=lambda e: store("" if e.control.value == EMPTY else e.control.value)),
                                   width=260)
        else:
            default = "" if flag.default in (None, [], "") else str(flag.default)
            control = ft.Container(t.field(value=value or "", hint=default, mono=True,
                                           on_change=lambda e: store(e.control.value, typed=True)), width=260)
        detail = ""
        for field in self.tool.fields:
            if field.flag == flag.option and field.choice_help:
                detail = dict(field.choice_help).get(value or flag.default, "")
                break
        # A labelled field has its own words; the parser's are for the command line.
        lines = ([bound.help] if bound else [help_text(self.tool.key, flag.option, flag.help)])
        if detail:
            lines.append(detail)
        help_ = t.text("\n".join(l for l in lines if l), 12, t.MUTED, max_lines=4, overflow=ft.TextOverflow.ELLIPSIS)

        def toggle(e):
            help_.max_lines = None if help_.max_lines else 4
            help_.update()

        column = [ft.Row([t.text(bound.label, 13, weight=ft.FontWeight.W_600),
                          t.text(flag.option, 12, t.BLUE if value != bound.default else t.MUTED,
                                 font_family=t.MONO)], spacing=8, wrap=True) if bound else
                  t.text(flag.option, 13, t.BLUE if value else t.TEXT, font_family=t.MONO),
                  *([ft.Container(help_, on_click=toggle)] if help_.value else [])]
        # A switch stays at the row's end; a field goes under its description, which beside a 220 px
        # field had a third of a phone's width.
        if not switch:
            column.append(control)
        return ft.Container(ft.Row([
            ft.Column(column, spacing=6, expand=True),
            *([control] if switch else []),
        ], spacing=12, vertical_alignment=ft.CrossAxisAlignment.START),
            border=ft.Border(top=ft.BorderSide(1, t.DIVIDER)), padding=ft.Padding(0, 12, 0, 12))


def pokemon_row(app, species: int, shiny: bool, summary: str, tip: str = "", form: int = 0,
                sweet: int | None = None) -> ft.Control:
    """A small sprite, then pokeldn.pokemon.summary on two lines: species, level and shininess, then the rest."""
    head, rest = summary_parts(summary)
    lines = [summary_line(head, 13, weight=ft.FontWeight.W_600, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)]
    if rest:
        lines.append(t.text(summary_text(rest), 12, t.MUTED, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS))
    return ft.Container(ft.Row([Sprite(app, species, shiny, size=MINI, form=form, sweet=sweet).control,
                                ft.Column(lines, spacing=0, expand=True)],
                               spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                        tooltip=tip or None)


def amount_of(done: int, total: int, unit: str) -> str:
    """'1.20 of 5.20 GB' in the unit the total reads best in, or '3 of 12'."""
    if unit != "bytes":
        return tr('games.of_ca6c5e', '{value0} of {value1}', value0=done, value1=total)
    scale, name = next(((s, n) for s, n in ((1e9, "GB"), (1e6, "MB"), (1e3, "KB")) if total >= s), (1, "B"))
    return tr('games.of_75b2ec', '{value0:.2f} of {value1:.2f} {value2}',
              value0=done / scale, value1=total / scale, value2=name)


def per_second(rate: float, unit: str) -> str:
    if unit != "bytes":
        return tr('games.a_second_5442a7', '{value0:.1f} a second', value0=rate)
    scale, name = (1e6, "MB/s") if rate >= 1e6 else (1e3, "KB/s")
    return f"{rate / scale:.2f} {name}"


def time_left(seconds: float | None) -> str:
    if seconds is None:
        return ""
    minutes = round(seconds / 60)
    if minutes < 1:
        return tr('games.under_a_minute_left_782d1a', 'under a minute left')
    if minutes < 60:
        return tr('games.min_left_5a8279', '{value0} min left', value0=minutes)
    return tr('games.h_min_left_2f1238', '{value0} h {value1:02d} min left', value0=minutes // 60,
              value1=minutes % 60)


class SessionPanel:
    watch = None      # the run's failure.Watch, from _start; None before any run
    failure = None    # a failure.Failure once a run ended without doing its job
    elapsed = skip = retries = 0
    retry_at = None

    def __init__(self, app, games: GamesView):
        self.app, self.games = app, games
        self.tool: Tool | None = None
        self.stopping = False
        self.pulsing = False
        self.status_dot = ft.Container(width=10, height=10, border_radius=5, bgcolor=t.MUTED,
                                       animate_opacity=ft.Animation(800, ft.AnimationCurve.EASE_IN_OUT),
                                       on_animation_end=self._pulse)
        self.status_label = ft.Semantics(content=self.status_dot, label=tr('games.idle_ab0171', 'Idle'))
        self.status = ft.Container(self.status_label, width=24, height=24,
                                   alignment=ft.Alignment.CENTER, tooltip=tr('games.idle_ab0171', 'Idle'))
        self.board_line = ft.Container()   # the checklist before Start, or one line once all is set
        self.shown_checklist = None
        self.offering = ft.Container(visible=False)
        self.transfer = ft.Container(visible=False)   # a save transfer's or a `[progress]` line's bar
        self.rates: dict[str, progress.Rate] = {}     # each `[progress]` title's rate
        self.partner = ft.Container(visible=False)    # an online trade's partner
        self.partner_state = None                     # pokeldn.app.online.Partner
        self.run_cards: dict[str, dict] = {}          # a built-in run's `[panel]` cards by id
        self.offered = None                # what the offering card shows, to rebuild it only on a change
        self.traded = 0                    # the run's completed trades, from its `[done] trade N` lines
        self.last_trainer = None           # the console trainer the run last named (take_trainer)
        self.bank_trades = bank.TradeSession([])
        self.running_tool: Tool | None = None
        self.restart: tuple[Game, Tool] | None = None
        self.received = ft.Container(visible=False)
        self.notice = ft.Container(visible=False)    # the run's state, then why it failed (render_notice)
        self.watch = failure.Watch(False)
        self.failure = None
        self.elapsed = 0
        self.skip = 0              # offers a retried chain traded in its earlier runs; this run offers the rest
        self.retries = 0           # retries since the last run that completed a trade
        self.retry_at = None       # time.monotonic() of the scheduled retry, None when none waits
        self.board_screen = BoardScreen(app)
        self.run = None                    # (process, stamp, game) of the last run started
        self.seen: dict[str, tuple] = {}   # a received file -> (size, mtime, what PKHeX read, or None)
        self.steps = ft.Container()
        self.shown_steps = None     # the steps last drawn
        self.action = ft.Container()
        self.shown_action = None
        command_block = CodeBlock(app)
        self.command_text = command_block.text
        self.command_box = command_block.control
        self.command_box.visible = False
        self.log = Log(app.page, private=lambda: app.settings.names() if app.settings.private_logs else None,
                       on_first=lambda: self.show_output(True))
        # The output takes its room once there is some; until then the console steps have it.
        self.output_head = ft.Container(ft.Row([
            t.text(tr('games.output_b2439b', 'Output'), 12, t.MUTED, weight=ft.FontWeight.W_600, expand=True),
            t.icon_button("copy", self._copy_log, tr('games.copy_the_log_e01862', 'Copy the log'))]),
            padding=ft.Padding(18, 0, 12, 4), visible=False)
        self.output = ft.Container(self.log.control, padding=ft.Padding(12, 0, 12, 12), expand=2, visible=False)
        self.control = t.panel(ft.Column([
            t.panel_header(tr('games.session_6959b4', 'Session'), self.status,
                           t.icon_button("code", self._toggle_command, tr('games.show_the_command_324bde', 'Show the command')),
                           t.icon_button("folder", self._open_received, tr('games.open_the_received_folder_aae612', 'Open the Received folder'))),
            # The checklist and the steps scroll; Start stays in view below them.
            ft.Container(t.fade(ft.Column([self.notice, self.board_screen.control, self.board_line, self.partner, self.offering, self.transfer, self.received,
                                                     self.steps],
                                          spacing=24,
                                          scroll=ft.ScrollMode.AUTO)),
                         padding=ft.Padding(18, 8, 18, 0), expand=3),
            ft.Container(ft.Column([self.command_box, self.action], spacing=12), padding=ft.Padding(18, 14, 18, 16)),
            self.output_head,
            self.output,
        ], spacing=0, expand=True), width=t.SESSION_WIDTH)
        self.set_status(tr('games.ready_5fa7aa', 'Ready'), t.MUTED)
        self.board_screen.show(app.settings.board_screen)
        app.board_listeners.append(lambda: self.refresh() if games.visible else None)
        if hasattr(app, "egg_listeners"):
            app.egg_listeners.append(self._shown_eggs_changed)
        if hasattr(app, "ldnd_listeners"):
            app.ldnd_listeners.append(lambda: self.refresh() if games.visible and app.settings.radio == "ldnd" else None)

    def set_status(self, label: str, color: str) -> None:
        description = tr('games.idle_ab0171', 'Idle') if label == tr("games.ready_5fa7aa", "Ready") else label
        running = label.startswith(tr('games.running_f4ccae', 'Running'))
        self.status_dot.bgcolor = color
        self.status.tooltip = description
        self.status.visible = description != tr('games.idle_ab0171', 'Idle')
        self.status_label.label = description
        if running and not self.pulsing:
            self.status_dot.opacity = 0.35
        elif not running:
            self.status_dot.opacity = 1
        self.pulsing = running

    def show_output(self, on: bool) -> None:
        if self.output.visible == on:
            return
        self.output.visible = self.output_head.visible = on
        try:
            self.control.update()
        except RuntimeError:    # not on the page: the next refresh sends it
            pass

    def _pulse(self, e) -> None:
        if self.pulsing:
            self.status_dot.opacity = 1 if self.status_dot.opacity < 1 else 0.35
            self.status_dot.update()

    def show(self, tool: Tool) -> None:
        if tool is not self.tool and not (self.app.process and self.app.process.running):
            self.log.clear()
            self.output.visible = self.output_head.visible = False
            self.set_status(tr('games.ready_5fa7aa', 'Ready'), t.MUTED)
            self.seen, self.received.content, self.received.visible = {}, None, False
            self.transfer.content, self.transfer.visible = None, False
            self.partner.content, self.partner.visible, self.partner_state = None, False, None
            self.run_cards = {}
            self.traded = 0
            self.failure, self.watch = None, failure.Watch(False)
            self.notice.visible = False
            self.retry_at = None
        self.tool, self.shown_steps = tool, None
        self.refresh(update=False)

    def render_steps(self) -> None:
        """The console steps as the tool's fields stand: a task's own steps follow its choice."""
        steps = command.steps(self.tool, self.games.values)
        if steps != self.shown_steps:
            self.shown_steps = steps
            self.steps.content = t.section(tr('games.steps_heading', 'Steps'), t.step_list(steps))

    def checklist(self) -> list[tuple[str, str, str, str]]:
        """(state, what, how to fix it, the page that fixes it) for each thing Start needs.
        state is ok, wait, update or warn (Start still allowed), or block."""
        items = [
            ("ok", tr('games.switch_keys_added_0e91df', 'Switch keys added'), "", "") if not (keys := keys_problem(self.app.settings.keys)) else
            ("block", tr('games.add_your_switch_keys_c4f190', 'Add your Switch keys'), tr('games.choose_prod_keys_in_settings_259956', 'Choose prod.keys in Settings.'), "settings")
            if not os.path.isfile(os.path.expanduser(self.app.settings.keys)) else
            ("block", tr('games.fix_your_switch_keys', 'Your Switch keys are incomplete'), keys, "settings"),
        ]
        if not self.tool.radio:
            items = [("ok", tr('games.no_board_needed_lan', 'No board needed: this computer\'s network'), "", "")]
        elif self.app.settings.radio:
            radio = self.app.plugin_radio()
            if radio and radio.scheme == "ldnd":
                items.append(self.ldnd_check())
            else:
                items.append(("ok", tr('games.radio_78fa73', 'Radio: {value0}', value0=radio.label), "", "") if radio else
                             ("block", tr('games.radio_plugin_not_loaded_199762', 'Radio plugin not loaded'), tr('games.turn_its_plugin_on_or_pick_the_board_d49846', 'Turn its plugin on, or pick the board.'),
                              "plugins"))
        else:
            status = self.app.board_status()
            board_state = ("ok" if status.ready else "wait" if status.state == "checking" else
                           "block" if status.state in ("missing", "choose", "controller") else "warn")
            items.append(("update", tr('games.board_update_available', 'Board update available'),
                          tr('games.board_update_versions', '{value0} is ready to install.', value0=status.update), "board")
                         if status.update else
                         (board_state, status.title, "" if status.ready else status.detail, "board"))
        if missing := translate(command.missing_offer(self.tool, self.games.values)):
            items.append(("block", missing.rstrip("."), "", ""))
        items += [("block", translate(problem).rstrip("."), "", "") for problem in
                  command.problems(self.tool, self.games.values)]
        return items

    def ldnd_check(self) -> tuple[str, str, str, str]:
        """The USB Wi-Fi adapter's line: ready when ldnd.exe's pipe is open, or when Start can start it."""
        s = self.app.settings
        if ldnd.pipe_exists():
            return "ok", tr('games.ldnd_running', 'Radio: USB Wi-Fi adapter (ldnd.exe running)'), "", ""
        if self.app.ldnd.state() == "starting":
            return "wait", tr('games.ldnd_starting', 'ldnd.exe is opening the USB Wi-Fi adapter'), "", ""
        problems = ldnd_daemon.Setup.of(s).problems()
        if s.ldnd_start and not problems:
            return "ok", tr('games.ldnd_will_start', 'Radio: USB Wi-Fi adapter (Start opens ldnd.exe)'), "", ""
        board_in = bool(board.ports())
        how = (tr('games.ldnd_finish_setup', 'Finish its setup under Plugins, Radio.') if problems else
               tr('games.ldnd_start_it', 'Start ldnd.exe under Plugins, Radio.'))
        if board_in:
            how += " " + tr('games.ldnd_board_plugged', 'A board is plugged in: you can use it instead.')
        page = "use_board" if board_in else "plugins"
        return "block", tr('games.ldnd_not_running', 'The USB Wi-Fi adapter is not ready'), how, page

    def render_checklist(self, items) -> ft.Control | None:
        """What is left to do, each with the button that opens its page; None once Start has all it needs."""
        looks = {"wait": ("refresh", t.BLUE), "update": ("download", t.BLUE),
                 "warn": ("warning-diamond", t.AMBER), "block": ("warning-diamond", t.RED)}
        labels = {"settings": tr('games.settings_74a883', 'Settings'), "board": tr('games.board_4816cb', 'Board'), "plugins": tr('games.plugins_9514b7', 'Plugins'),
                  "use_board": tr('games.use_the_board', 'Use the board')}
        rows = []
        for state, what, how, page in items:
            if state == "ok":
                continue
            icon, color = looks[state]
            rows.append(ft.Row([
                t.pixel_icon(icon, color=color),
                ft.Column([t.text(what, 13, weight=ft.FontWeight.W_600)] +
                          ([t.text(how, 12, t.MUTED)] if how else []), spacing=1, tight=True, expand=True),
                *([t.secondary_button(labels[page], self._use_board if page == "use_board" else
                                      lambda e, k=page: self.app.navigate(k))] if page else []),
            ], spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER))
        return ft.Column(rows, spacing=10, tight=True) if rows else None

    def _use_board(self, e=None) -> None:
        self.app.settings.radio = ""
        self.app.settings.save()
        self.refresh()

    def refresh(self, update: bool = True) -> None:
        tool, s = self.tool, self.app.settings
        self.board_screen.show(s.board_screen)
        running = bool(self.app.process and self.app.process.running)
        session = running and self.run is not None and self.run[0] is self.app.process
        here = session and self.running_tool is tool
        items = None if here else self.checklist()
        if items != self.shown_checklist:
            self.shown_checklist = items
            self.board_line.content = None if items is None else self.render_checklist(items)
            self.board_line.visible = self.board_line.content is not None
        blocked = items is not None and any(state == "block" for state, *_ in items)
        if here:
            action = (tr('games.stop_cae7d5', 'Stop'), self._stop, "stop", t.RED)
            disabled = self.restart is not None
        elif session:
            action = (tr('games.stop_and_start_7d52f6', 'Stop {value0} and start', value0=self.running_tool.name),
                      self._start, "play", t.BLUE)
            disabled = self.restart is not None or blocked or bool(tool.unavailable)
        else:
            action = (tr('games.start_e4bb9f', 'Start'), self._start, "play", t.BLUE)
            disabled = self.restart is not None or self.app.busy or blocked or bool(tool.unavailable)
        if action != self.shown_action:
            self.shown_action = action
            self.action.content = ft.Row([t.button(*action, expand=True)])
        self.action.content.controls[0].disabled = disabled
        self.render_steps()
        self.render_offering()
        if self.command_box.visible:
            self.render_command()
        if update:
            self.control.update()

    def render_command(self) -> None:
        tool = self.tool
        try:
            self.command_text.value = shlex.join([tool.script, *command.build(
                tool, self.games.values, self.games.extra, self.app.settings, stamp="STAMP")])
        except OSError as error:
            self.command_text.value = f"{error}"

    def shortcut(self, stop: bool) -> None:
        """Cmd/Ctrl+Enter and Cmd/Ctrl+. (gui/main.py): press the panel's own button when it would take the click,
        Start (or Stop and start) for one and Stop for the other."""
        row = self.action.content
        button = row.controls[0] if isinstance(row, ft.Row) and row.controls else None
        if button is None or button.disabled or (button.on_click == self._stop) != stop:
            return
        button.on_click(None)

    def offered_entries(self, values: dict | None = None, tool: Tool | None = None) -> list[dict]:
        """The queued offers in the order the launcher trades them."""
        values = self.games.values if values is None else values
        tool = tool or self.tool
        return [entry for field in tool.fields
                if field.kind == "pokemon" and command.applies(field, tool, values)
                for entry in command.offers(command.value_of(field, values))[:field.queue]
                if entry.get("file")]

    def remaining(self, skip: int) -> dict | None:
        """The tool's values with the first `skip` queued offers left out, for a retry; None when none is left."""
        values = dict(self.games.values)
        for field in self.tool.fields:
            if field.kind == "pokemon" and skip and command.applies(field, self.tool, values):
                entries = command.offers(command.value_of(field, values))[:field.queue]
                if entries:
                    if skip >= len(entries):
                        return None
                    values[field.key] = entries[skip:]
        return values

    def render_offering(self) -> None:
        entries = self.offered_entries()
        games = getattr(self, "games", None)
        game = games.game.key if getattr(games, "game", None) is not None else ""
        version = games.selected_version() if hasattr(games, "selected_version") else ""
        shown = [(int(e.get("species") or 0), bool(e.get("shiny")), e.get("summary", ""),
                  display_form(game, int(e.get("species") or 0),
                               int(e.get("form_id", e.get("options", {}).get("form", 0))), version),
                  e.get("options", {}).get("sweet"))
                 for e in entries]
        traded = self.skip + self.traded
        if (shown, traded) == self.offered:
            return
        self.offered = (shown, traded)
        self.offering.visible = bool(shown)
        done = t.text(tr('games.traded_55a859', '{value0} traded', value0=traded), 12, t.GREEN) if traded else None
        if not shown:
            self.offering.content = None
        elif len(shown) == 1:
            species, shiny, summary, form, sweet = shown[0]
            row = pokemon_row(self.app, species, shiny, summary, form=form, sweet=sweet)
            self.offering.content = t.section(tr('games.offering_300e2b', 'Offering'), row,
                                              trailing=done)
        else:
            tiles = []
            for n, (species, shiny, summary, form, sweet) in enumerate(shown, start=1):
                sprite = Sprite(self.app, species, shiny, size=MINI, form=form, sweet=sweet)
                done_n = n <= traded
                sprite.frame.tooltip = tr('games.trade_f2b1e2', 'Trade {value0}{value1}: {value2}', value0=n, value1=tr('games.done_28c78e', ' (done)') if done_n else '', value2=summary_text(summary))
                tiles.append(ft.Stack([sprite.control, ft.Container(
                    t.pixel_icon("checkbox-on", color=t.GREEN), right=0, bottom=0, visible=done_n)]))
            progress = (tr('games.of_traded_639878', '{value0} of {value1} traded', value0=min(traded, len(shown)), value1=len(shown)) if traded
                        else tr('games.trades_in_order_398ee7', '{value0} trades, in order', value0=len(shown)))
            self.offering.content = t.section(tr('games.offering_300e2b', 'Offering'), ft.Row(tiles, spacing=6, run_spacing=6, wrap=True),
                                              trailing=t.text(progress, 12, t.GREEN if traded else t.MUTED))

    def show_transfer(self, what: str, done: int, total: int) -> None:
        unit = tr('games.kb_59281a', 'KB') if what == "backup" else tr('games.parts', 'parts')
        title = tr('games.backing_up_the_save_caed94', 'Backing up the save') if what == "backup" else tr('games.putting_the_save_on_the_console_1871fd', 'Putting the save on the console')
        self.show_bar(title, done, total, tr('games.of_keep_the_switch_near_the_board_2c1cac', '{value0} of {value1} {value2}. Keep the Switch near the board.', value0=done, value1=total, value2=unit))

    def show_progress(self, done: int, total: int, unit: str, title: str) -> None:
        """A run's `[progress]` line (pokeldn.progress): the bar, how much, the rate and the time left."""
        rate = self.rates.setdefault(title, progress.Rate())
        rate.add(done, time.monotonic())
        parts = [amount_of(done, total, unit)]
        if rate.per_second and done < total:
            parts.append(per_second(rate.per_second, unit))
            parts.append(time_left(rate.left(total)))
        self.show_bar(title, done, total, " · ".join(parts))

    def show_bar(self, title: str, done: int, total: int, detail: str) -> None:
        self.transfer.visible = True
        self.transfer.content = t.section(title, ft.Column([
            ft.ProgressBar(value=min(done / total, 1) if total else None, color=t.BLUE, bgcolor=t.BORDER,
                           bar_height=6, border_radius=3),
            t.text(detail, 12, t.MUTED)], spacing=6))
        self.transfer.update()

    def show_card(self, card: dict) -> None:
        """A built-in run's `[panel]` card, as the run updates it, kept while it runs
        (GamesView.show_run_cards)."""
        if card.get("clear"):
            self.run_cards.pop(card["id"], None)
        else:
            self.run_cards[card["id"]] = card
        self.games.show_run_cards()

    def take_shown_egg(self, game: str, data: bytes) -> None:
        """An egg the console showed on its trade screen (egg_watch): kept for the egg page's check
        tab, newest first, an egg shown again not repeated."""
        eggs = self.app.shown_eggs
        if any(egg["game"] == game and egg["data"] == data for egg in eggs):
            return
        eggs.insert(0, {"game": game, "data": data, "at": time.time()})
        del eggs[SHOWN_EGGS_KEPT:]
        for listener in list(self.app.egg_listeners):
            listener()

    def _shown_eggs_changed(self) -> None:
        """A new egg was shown in trade: the egg page's check tab, when it is the page on screen,
        draws it (games.py, GamesView.basic_cards)."""
        picker = getattr(self.games, "egg_picker", None)
        tools = self.games.tool
        if (picker is not None and self.games.visible and tools is not None
                and tools.key == f"{self.games.game.key}-egg"):
            picker.refresh_eggs()

    def show_partner(self, partner) -> None:
        """Who the online trade meets, what they offer and whether they confirmed."""
        self.partner_state = partner
        looks = {"looking": ("refresh", t.BLUE, tr('games.connecting_to_the_relays_0fd3c0', 'Connecting to the relays')),
                 "waiting": ("refresh", t.BLUE, tr('games.looking_for_a_partner_597a66', 'Looking for a partner')),
                 "paired": ("user", t.GREEN, tr('games.trading_with_c3ae73', 'Trading with {value0}', value0=partner.name)),
                 "lost": ("warning-diamond", t.RED, tr('games.left_11e34c', '{value0} left', value0=partner.name or tr('games.your_partner_95514f', 'Your partner')))}
        icon, color, title = looks[partner.state]
        if partner.state in ("looking", "waiting"):
            code = partner.code.removeprefix("code ")
            detail = (tr('games.anyone_trading_this_game_online_without_a_code_can_be_y_409f57', 'Anyone trading this game online without a code can be your partner.')
                      if partner.code == tr('games.no_code_c08cc4', 'no code') else tr('games.your_partner_enters_the_same_code_c721c6', 'Your partner enters the same code: {value0}.', value0=code))
        elif partner.state == "lost":
            detail = tr('games.back_out_of_the_trade_on_the_console_start_again_to_fin_0e7c9d', 'Back out of the trade on the console. Start again to find a partner.')
        elif partner.offer:
            detail = tr('games.they_confirmed_confirm_on_your_console_to_trade_ca2f53', 'They confirmed. Confirm on your console to trade.') if partner.confirmed else \
                tr('games.waiting_for_them_to_confirm_43192a', 'Waiting for them to confirm.')
        else:
            detail = tr('games.offer_a_pokemon_on_your_console_theirs_appears_here_onc_55e467', 'Offer a Pokemon on your console; theirs appears here once they choose.')
        rows = [ft.Row([t.pixel_icon(icon, color=color),
                        ft.Column([t.text(title, 13, weight=ft.FontWeight.W_600),
                                   t.text(detail, 12, t.MUTED)], spacing=1, expand=True)],
                       spacing=8, vertical_alignment=ft.CrossAxisAlignment.START)]
        if partner.offer and partner.state == "paired":
            species, shiny, summary = partner.offer
            rows.append(pokemon_row(self.app, species, shiny, summary))
            if partner.flag:
                rows.append(t.text(tr('games.pkhex_flags_it_a53261', 'PKHeX flags it: {value0}', value0=partner.flag), 12, t.AMBER))
        if partner.note:
            rows.append(t.text(partner.note, 12, t.AMBER))
        trailing = t.text(tr('games.traded_55a859', '{value0} traded', value0=partner.trades), 12, t.GREEN) if partner.trades else None
        self.partner.content = t.section(tr('games.partner_29035e', 'Partner'), ft.Column(rows, spacing=10), trailing=trailing)
        self.partner.visible = True
        self.partner.update()

    def scan_received(self, run: tuple) -> None:
        """Read each Pokemon file the run has saved so far; a file still growing is read again."""
        process, stamp, game = run
        changed = False
        for path in received.session_files(self.app.settings.received, stamp):
            try:
                size, mtime = os.path.getsize(path), os.path.getmtime(path)
            except OSError:
                continue
            if path in self.seen and self.seen[path][:2] == (size, mtime):
                continue
            try:
                info = SERVICE.check(game, path)
            except Exception:
                info = None
            if self.run is not run:
                return
            self.seen[path] = (size, mtime, info)
            changed = True
            if info is not None:
                try:
                    bank.deposit(game, path, info)
                except OSError as error:
                    self.app.ui(lambda m=f'[app] Not banked: {error}': self.log.add(m))
                self.learn_trainer(game, path)
        if changed:
            self.app.ui(lambda: self.render_received(process))

    def learn_trainer(self, game: str, path: str) -> None:
        """A Pokemon a Switch console traded names its save when that save caught it (pokeldn.console_trainer)."""
        if game not in console_trainer.GAME_VERSIONS:
            return
        try:
            found = console_trainer.own(game, SERVICE.owner(game, Path(path).read_bytes()))
        except Exception:     # a file still growing, or the service is missing
            return
        if found:
            self.take_trainer({"game": game, "source": "pokemon", **found})

    def take_trainer(self, found: dict) -> None:
        """A run named the console's trainer: Settings keeps it for Find mine, the log says so once."""
        key = (found["game"], found["ot"], found["tid"], found["sid"])
        if key == self.last_trainer:
            return
        self.last_trainer = key
        self.app.ui(lambda: self.app.settings.adopt(found))
        tid, sid = console_trainer.shown(found["game"], found["tid"], found["sid"])
        self.log.add(f"[app] {tr('games.trainer_found', 'Your trainer in {game}: trainer={name!r}, TID={tid}, SID={sid}. Settings, Your trainer now uses it.', game=console_trainer.title(found), name=found['ot'], tid=tid, sid=sid)}")

    def render_received(self, process) -> None:
        if self.run is None or self.run[0] is not process:
            return
        rows = []
        for path, (_, _, info) in list(self.seen.items()):
            name = os.path.basename(path)
            if info is None:
                rows.append(pokemon_row(self.app, 0, False, tr('games.not_read_by_pkhex_ba6380', 'Not read by PKHeX · {value0}', value0=name), path))
            else:
                rows.append(pokemon_row(self.app, int(info.get("species_id") or 0), bool(info.get("shiny")),
                                        pokemon_summary(info), path, form=info.get("form_id", 0)))
        self.received.visible = True
        self.received.content = t.section(tr('games.received_49f19b', 'Received'), ft.Column(rows, spacing=8),
                                       trailing=t.icon_button("folder", self._open_received,
                                                              tr('games.open_the_received_folder_aae612', 'Open the Received folder')))
        self.received.update()

    def _toggle_command(self, e) -> None:
        self.command_box.visible = not self.command_box.visible
        if self.command_box.visible:
            self.render_command()
        self.command_box.update()

    async def _copy_log(self, e) -> None:
        await self.app.copy(self.log.text())

    def _open_received(self, e) -> None:
        open_folder(os.path.expanduser(self.app.settings.received))

    def _start(self, e, retry: bool = False, *, target: tuple[Game, Tool] | None = None) -> None:
        if self.restart is not None:
            return
        game, tool = target or (self.games.game, self.tool)
        self.retry_at = None       # a manual Start, or the retry itself, ends the wait
        process = self.app.process
        if (process and process.running and self.run is not None and self.run[0] is process
                and self.running_tool is not tool):
            # one board, one session: the running one leaves the network first
            self.restart = (game, tool)
            self._stop(e)
            self.refresh()
            return
        if self.app.busy:
            # Never a silent no-op: a run still stopping (or a board read) would otherwise look like a
            # Start that does nothing.
            self.log.add(f'[app] {tr("games.still_stopping", "The last run is still stopping. Try Start again in a moment.")}')
            self.set_status(tr("games.still_stopping_short", "Still stopping"), t.MUTED)
            self.refresh()
            return
        if not retry:
            self.skip = self.retries = 0
        stored = self.games.stored(tool)
        run_values = self.remaining(self.skip) if retry else stored["values"]
        if run_values is None:
            return
        s = self.app.settings
        try:
            radio = self.app.plugin_radio() if s.radio and tool.radio else None
        except Exception:          # no radio on this platform: fall through to the board/lan wording
            radio = None
        port = (radio.scheme if radio else "" if s.radio else self.app.radio_port()) if tool.radio else "lan"
        keys = keys_problem(s.keys) if tool.radio else ""
        problems = [p for p in (
            "" if port else tr('games.the_radio_plugin_is_not_loaded_3f5a2c', 'The radio plugin is not loaded.') if s.radio else
            tr('games.no_board_found_plug_it_in_or_pick_one_on_the_board_page_39a182', 'No board found. Plug it in, or pick one on the Board page.'),
            "" if not keys else
            tr('games.choose_your_prod_keys_in_settings_eb3db2', 'Choose your prod.keys in Settings.')
            if not os.path.isfile(os.path.expanduser(s.keys)) else keys,
            command.missing_offer(tool, run_values), *command.problems(tool, run_values)) if p]
        self.log.clear()
        if problems:
            for p in problems:
                self.log.add(f'[app] {p}')
            self.set_status(tr('games.not_started_ba35f0', 'Not started'), t.RED)
            self.refresh()
            return
        try:
            values = command.prepare(tool, run_values, game.key, s.trainer(game.key),
                                     VERSIONS.get(str(run_values.get("--version", "")), ""))
        except (OSError, ValueError) as error:
            self.log.add(f'[app] {error}')
            self.set_status(tr('games.not_started_ba35f0', 'Not started'), t.RED)
            self.refresh()
            return
        stamp = time.strftime("%Y%m%d-%H%M%S")
        args = command.build(tool, values, stored["extra"], s, stamp)
        for folder in (SESSION / "captures", os.path.expanduser(s.received)):
            os.makedirs(folder, exist_ok=True)
        trace = f"captures/{tool.key}-{stamp}_esp32.trace" if s.board_trace else None
        self.log.add(f'[app] {tool.name} · {game.name} · radio {port}')
        for field in tool.fields:
            if field.random and values.get(field.key) is not run_values.get(field.key):
                self.log.add(f'[app] {tr("games.random_offer", "Random offer")}: '
                             f'{command.offers(values[field.key])[0]["summary"]}')
        self.seen, self.received.content, self.received.visible = {}, None, False
        self.transfer.content, self.transfer.visible, self.rates = None, False, {}
        self.partner.content, self.partner.visible, self.partner_state = None, False, None
        self.run_cards = {}
        self.traded = 0
        self.last_trainer = None
        self.bank_trades = bank.TradeSession(self.offered_entries(run_values, tool))
        self.watch = failure.Watch(tool.radio and tool.joins and not s.radio)
        self.failure, self.elapsed = None, 0
        self.render_notice(update=False)
        self.stopping = False
        self.app.process_label = tool.name
        self.running_tool = tool
        env = runner.base_env(s, port, trace)
        if not tool.radio:
            env.pop("POKELDN_RADIO", None)     # the run opens no board
        elif radio is not None and radio.scheme == "ldnd":
            try:
                extra, started = self.app.start_ldnd()
            except (OSError, ValueError) as error:
                self.log.add(f'[app] {tr("games.ldnd_did_not_start", "ldnd.exe did not start: {error}", error=error)}')
                self.set_status(tr('games.not_started_ba35f0', 'Not started'), t.RED)
                self.refresh()
                return
            env.update(extra)
            if started:
                self.log.add(f'[app] {started}')
            self.app.ldnd_run_line = self._line
        self.app.process = runner.Process(["--run", tool.script, *args], str(SESSION),
                                          env, self._line, self._exited,
                                          popups=self.app.popups, label=tool.name)
        self.run = (self.app.process, stamp, game.key)
        if self.tool is tool:
            self.games.panes.show(2)
        threading.Thread(target=self._tick, daemon=True).start()
        self.refresh()

    def _line(self, line: str) -> None:
        if self.watch is not None:
            self.watch.line(line)
        if line.startswith(LINK_PREFIX):
            self.app.ui(self.render_notice)
            return
        if self.board_screen.take(line):
            return
        egg = egg_watch.read(line)
        if egg is not None:
            game, data = egg
            self.app.ui(lambda: self.take_shown_egg(game, data))
            return
        if moved := progress.read(line):
            self.app.ui(lambda: self.show_progress(*moved))
            return
        if line.startswith(panel.PREFIX):
            owner = plugins.owner(self.running_tool.key) if self.running_tool else None
            shown = panel.read(line)
            if shown is None:
                self.log.add(f"[app] {tr('games.panel_unreadable', 'A [panel] line the app cannot read:')} {line[:160]}")
            if owner is not None and shown is not None and panels.apply(owner.id, shown):
                self.app.ui(lambda: self.games.plugin_changed(owner.id))
            elif owner is None and shown is not None and "id" in shown:
                self.app.ui(lambda: self.show_card(shown))
            return
        if found := console_trainer.read(line):
            self.take_trainer(found)
            return
        self.log.add(line)
        if saving := received.save_progress(line):
            self.app.ui(lambda: self.show_transfer(*saving))
        partner = online.update(self.partner_state, line)
        if partner is not self.partner_state:
            self.partner_state = partner
            self.app.ui(lambda p=partner: self.show_partner(p) if self.partner_state is p else None)
        n = received.trades_done(line)
        if n is not None and n > self.traded:
            bank_trades = self.bank_trades
            def mark():
                if self.bank_trades is not bank_trades:
                    return
                before = bank_trades.completed
                try:
                    bank_trades.advance(n)
                except OSError as error:
                    self.log.add(f'[app] Bank completion failed: {error}')
                for item in bank_trades.offers[before:bank_trades.completed]:
                    self.mark_traded(item)
                self.traded = bank_trades.completed
                self.render_offering()
                self.offering.update()
            self.app.ui(mark)

    def mark_traded(self, item: dict) -> None:
        """A completed trade puts the record it gave the console in the exchange history. A build still
        waiting in the queue is not one, so the history lists trades and nothing else."""
        path = item.get("file", "")
        if not path:
            return
        summary = str(item.get("summary") or "")
        run = getattr(self, "run", None)
        try:
            created.mark_traded(path, game=run[2] if run else "", summary=summary,
                                species=summary.split(" · ")[0] if summary else "",
                                species_id=int(item.get("species") or 0),
                                shiny=bool(item.get("shiny")), legal=item.get("legal") is not False)
        except (OSError, ValueError) as error:
            self.log.add(f'[app] The exchange history could not keep {os.path.basename(path)}: {error}')

    def render_notice(self, update: bool = True) -> None:
        """One line over the panel: the run's state while it runs (waiting for the console, connected, with a
        hint once the wait is long), then why it failed, with the button that fixes it."""
        def running():
            return bool(self.app.process and self.app.process.running and self.run and self.run[0] is self.app.process)
        watch, clock = self.watch or failure.Watch(False), f"{self.elapsed // 60}:{self.elapsed % 60:02d}"
        hint, button = "", None
        if self.failure is not None:
            icon, color = "warning-diamond", t.RED
            what = self.failure.text
            pages = {"board": (tr('games.board_4816cb', 'Board'), "cpu"), "settings": (tr('games.settings_74a883', 'Settings'), "gear"),
                     "plugins": (tr('games.plugins_9514b7', 'Plugins'), "plug")}
            if self.failure.action in pages:
                label, glyph = pages[self.failure.action]
                button = t.secondary_button(label, lambda e, k=self.failure.action: self.app.navigate(k), glyph)
            elif self.failure.action == "copy":
                button = t.secondary_button(tr('games.copy_the_log_e01862', 'Copy the log'), self._copy_log, "copy")
            if self.retry_at is not None:
                left = max(0, round(self.retry_at - time.monotonic()))
                hint = tr('games.retrying', 'Trying again in {value0} s, attempt {value1} of {value2}.',
                          value0=left, value1=self.retries, value2=RETRIES)
                button = t.secondary_button(tr('games.cancel_retry', 'Do not retry'), self._cancel_retry, "close")
        elif watch.linking and watch.present and running():
            icon, color = "checkbox-on", t.GREEN
            what = tr('games.console_connected', 'Console connected · {value0}', value0=clock)
        elif watch.linking and watch.waited and running():
            icon, color = "clock", t.AMBER if self.elapsed >= WAIT_HINT else t.BLUE
            what = (tr('games.console_left', 'The console left · {value0}', value0=clock) if watch.linked else
                    tr('games.waiting_for_the_console', 'Waiting for the console · {value0}', value0=clock))
            if self.elapsed >= WAIT_HINT and not watch.linked:
                hint = tr('games.waiting_hint', 'Is the console on the screen the console steps below name?')
        elif watch.saved:
            icon, color = "checkbox-on", t.GREEN
            what = tr('games.gift_saved', 'Gift saved to the board')
            hint = tr('games.gift_saved_hint', 'Unplug the board and power it from any USB charger: it hosts the gift without a computer.')
        else:
            self.notice.visible = False
            self._update_notice(update)
            return
        self.notice.content = ft.Column([ft.Row([
            ft.Container(t.pixel_icon(icon, color=color), padding=ft.Padding(0, 1, 0, 0)),
            ft.Column([t.text(what, 13, t.TEXT, weight=ft.FontWeight.W_600)] + ([t.text(hint, 12, t.MUTED)] if hint else []),
                      spacing=2, expand=True)], spacing=8, vertical_alignment=ft.CrossAxisAlignment.START),
            *([ft.Row([button], alignment=ft.MainAxisAlignment.END)] if button else [])], spacing=8)
        self.notice.visible = True
        self._update_notice(update)

    def _update_notice(self, update: bool) -> None:
        if update:
            try:
                self.notice.update()
            except RuntimeError:    # not on the page yet: the panel's next update draws it
                pass

    def _tick(self) -> None:
        run = self.run
        process = run[0]
        while process.running:
            elapsed = int(time.monotonic() - process.started)

            def show(e=elapsed):
                if self.app.process is not process or not process.running:
                    return
                self.elapsed = e
                self.set_status(tr('games.running_f261eb', 'Running {value0:02d}:{value1:02d}', value0=e // 60, value1=e % 60), t.BLUE)
                self.status.update()
                self.render_notice()
            self.app.ui(show)
            self.scan_received(run)
            time.sleep(1)
        self.scan_received(run)   # a launcher may write its last file as it closes

    def _schedule_retry(self) -> None:
        at = self.retry_at = time.monotonic() + RETRY_DELAY

        def wait():
            while self.retry_at == at and time.monotonic() < at:
                self.app.ui(lambda: self.render_notice() if self.retry_at == at else None)
                time.sleep(1)
            if self.retry_at == at:
                self.app.ui(lambda: self._start(None, retry=True) if self.retry_at == at else None)
        threading.Thread(target=wait, daemon=True).start()

    def _cancel_retry(self, e=None) -> None:
        self.retry_at = None
        self.render_notice()

    def _stop(self, e) -> None:
        self.stopping = True
        self.log.add('[app] Stopping: the entry point leaves the network and closes the board.')
        self.app.process.stop()

    def _exited(self, code: int) -> None:

        self.app.ldnd_run_line = None
        screen = getattr(self, "board_screen", None)
        if screen is not None and hasattr(screen, "ended"):
            screen.ended()
        def done():
            self.failure = self.watch.verdict(code, self.stopping) if self.watch else None
            if self.failure is not None or (code and not self.stopping):
                self.set_status(tr('games.failed_1df702', 'Failed ({value0})', value0=code), t.RED)
            elif self.stopping:
                self.set_status(tr('games.stopped_1a4f63', 'Stopped'), t.MUTED)
            else:
                self.set_status(tr('games.finished_7804f7', 'Finished'), t.GREEN)
            self.log.add(f'[app] Exited with code {code}.')
            if self.traded:
                self.retries = 0
            if (self.failure is not None and self.failure.retry and self.app.settings.retry_trades
                    and self.running_tool is self.tool and self.tool.activity == "trade"
                    and self.retries < RETRIES and self.restart is None
                    and self.remaining(self.skip + self.traded) is not None):
                self.skip += self.traded
                self.retries += 1
                self._schedule_retry()
            self.render_notice()
            self.refresh()      # Start comes back even if a card below cannot be drawn (a phone's GPU)
            try:
                self.run_cards = {}
                self.games.show_run_cards()
                bank.prune(self.app.settings)     # the traded ones leave the queue too
                if self.games.visible and self.games.tool is self.running_tool:
                    self.games.render_body()      # a backup has joined the save library
                    self.games.cards.update()
            except Exception as error:   # the session is over: say what could not be redrawn, keep Start
                self.log.add(f'[app] {error}')
            if self.restart is not None:
                target, self.restart = self.restart, None
                self._start(None, target=target)
                return
            self._recheck_board_soon()
        self.app.ui(done)

    def _recheck_board_soon(self) -> None:
        """Closing a session restarts the board: it leaves the serial list and returns a moment later,
        while the checklist read at exit already says No board plugged in and Start stays grey. It is
        read again until it is back -- a phone's USB can take several seconds to see it, and the two
        looks the panel used to make left Start grey for good -- or a new run starts."""
        def board_back() -> bool:
            settings = getattr(self.app, "settings", None)
            tool = getattr(self, "tool", None)
            if tool is None or not tool.radio or (settings is not None and settings.radio):
                return True      # this run needs no board
            status = getattr(self.app, "board_status", None)
            if not callable(status):
                return True      # a test's fake app
            try:
                return status().state not in ("missing", "choose", "controller")
            except Exception:    # noqa: BLE001  - a status read that fails is not worth a thread
                return True

        def redraw():
            ui = getattr(self.app, "ui", None)
            if callable(ui):
                ui(self.refresh)
            else:
                self.refresh()

        def check(tries: int) -> None:
            process = getattr(self.app, "process", None)
            if process is not None and getattr(process, "running", False):
                return           # a new run opened the port: its own refresh owns the panel
            probe = getattr(self.app, "check_if_unknown", None)   # a test's fake app has none
            if callable(probe):
                probe()
            redraw()
            if tries > 1 and not board_back():
                threading.Timer(2.0, check, args=(tries - 1,)).start()
        check(30)      # a minute of looks: the board answers as soon as it is back
