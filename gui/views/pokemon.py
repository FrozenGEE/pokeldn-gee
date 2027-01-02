import copy

import os

import random

import re

import threading

from pathlib import Path

from collections.abc import Callable



import flet as ft



from pokeldn import pokemon as builder

from pokeldn.app.command import offers

from pokeldn.app.dex_items import LEGENDARY_SPECIES, size_classes, size_floor
from pokeldn.app.settings import GEN3
from pokeldn.app.sprite_forms import display_form

from pokeldn.lgpe.session import CODE_PICKER, code_picks

from gui import drop, theme as t

from gui.views.searchbox import SearchBox

from gui.views.sprites import EDGE, MINI, SIZE as SPRITE_SIZE, WORKERS, Icon, Sprite, SpritePool

from gui.views.widgets import (WAITING, DropZone, PixelActivity, after_frame, draw_in_steps, notice, one_per_frame, reloading, skeleton,

                               skeleton_chips, summary_line)

from gui.localization import SERVICE, encounter_name, error_message, game_tag, translate

from pokeldn.app.i18n import t as tr

from pokeldn_mod import ev_sets



VERSIONS = {"firered": "FR", "leafgreen": "LG", "emerald": "E", "ruby": "R", "sapphire": "S"}   # PKHeX's GameVersion names

EGGLESS_GAMES = ("lgpe", "pla", "za")   # games with no breeding: the Egg switch has nothing to offer

# The summary markings, in the order PKHeX reads them: circle, triangle, square, heart, star, diamond.

MARKING_GLYPHS = ("●", "▲", "■", "♥", "★", "◆")   # the game's own marking shapes, drawn as text

WIDE = 560   # a picker this wide fits Level, Shiny, Nickname and Build on one row beside the sprite

SPECIES_GRID_PAGE_SIZE = 30   # the species grid shows 30 Pokemon per page (6 x 5 cards)

ROW_GAP = SPRITE_SIZE + 2 * EDGE - 2 * t.CONTROL_HEIGHT   # the species and nickname boxes and the gap match the tile





def pokemon_header(sprite: ft.Control, rows: list[ft.Control], spacing=ROW_GAP) -> ft.Row:

    """A full-size preview beside the fields, below the first row's 20 px label."""

    tile = ft.Container(sprite, margin=ft.Margin(0, 20, 0, 0))

    return ft.Row([tile, ft.Column(rows, spacing=spacing, expand=True)], spacing=14,

                  vertical_alignment=ft.CrossAxisAlignment.START)





class PokemonPicker:

    """Pick a species and PKHeX builds a legal one for the game; or check a file someone brings."""



    def __init__(self, app, game: str, value: dict | None, on_change, version: str = "", on_team=None,

                 on_more=None, glow=None, trainer: dict | None = None, on_duplicate=None,

                 raid: bool = False, level100: bool = False, seeded: bool = False):

        """`on_team(sets)` places the sets after the first of a pasted team and says where they went;

        `on_more(paths)` places the files dropped with the first. `glow()` is what lights under a drag.

        `trainer` replaces the app's own as the Pokemon's original trainer. `raid`: a raid host's Pokemon,

        which is never an egg; `level100` starts it at level 100 (the Max level capsule is the change).

        `seeded` shows a Pokemon the page opened on (a raid's default Magikarp) as if it were picked."""

        self.app, self.game, self.on_change, self.version = app, game, on_change, version

        self.trainer = trainer

        self.on_team, self.on_more, self.on_duplicate = on_team, on_more, on_duplicate

        self.value = dict(value or {})

        # A raid's Pokemon is built for battle: no Egg, and level 100 unless the player types another.

        self.raid = bool(raid)

        if level100 and not self.value.get("level"):

            self.value["level"] = "100"

        # A search-first box: the thousand species are only listed, and sent, once something is typed.

        self.species = SearchBox(on_pick=self._pick,

                                 hint=tr('pokemon.loading_species_ef998d', 'Loading species...'), disabled=True)

        self.species.trailing_icon = PixelActivity(tr('pokemon.loading_species_90a6a5', 'Loading species'))

        self.species_grid_items: list[tuple[str, str]] = []

        self.species_grid_button = t.icon_button(

            "package", self._open_species_grid,

            tooltip=tr('pokemon.species_grid_choose', 'Choose from a grid'),

            disabled=True)

        self.level = t.field(value=str(self.value.get("level") or ""), hint=tr("pokemon.level_auto", "auto"), mono=True, width=90,

                             digits=True, limit=3,

                             on_change=self._level)
        self.sprite = Sprite(app)
        self.shiny = t.switch(bool(self.value.get("shiny")), self._shiny)

        # An egg-born build: the only believable way to have all-31 IVs. A game without eggs hides it.

        self.eggless = game in EGGLESS_GAMES or self.raid

        self.egg = t.switch(bool((self.value.get("options") or {}).get("egg")), self._egg)

        self.egg.disabled = self.eggless

        self.nickname = t.field(value=self.value.get("nickname", ""), hint=tr('pokemon.nickname_optional_7cbcb9', 'Nickname (optional)'), expand=True,

                                limit=10 if game in GEN3 else 12,

                                on_change=lambda e: (ft.context.disable_auto_update(), self._set("nickname", e.control.value)))

        self.build_button = t.button(tr('pokemon.build_bdd254', 'Build'), self._build, disabled=True)

        self.clear_button = t.secondary_button("", self._clear, "close", tooltip=tr('pokemon.clear', 'Clear'))

        self.export_button = t.secondary_button("", self._export, "download", tooltip=tr('pokemon.export', 'Export as a file'))

        self.duplicate_button = t.secondary_button("", lambda e: self.on_duplicate(dict(self.value)), "copy",

                                                   tooltip=tr('pokemon.duplicate', 'Duplicate as a new trade'))

        self.options = OfferOptions(self)

        self.show_sprite(update=False)     # with the sweet the options hold

        self.variants = ft.Row(spacing=10, visible=False)    # the form and, for Alcremie, the sweet

        self.variants_token = 0

        self.result = ft.Container()

        self.ribbons = RibbonPanel(self)

        self.options.extra.content = self.ribbons.control    # the last section of the options



        if seeded and self.value.get("species"):

            self.species.value = str(self.value["species"])

            self.clear_button.visible = True

            self.show_sprite(update=False)

            self._show_result()

        species_row = ft.Row([

            ft.Container(self.species.control, expand=True),

            self.species_grid_button,

        ], spacing=6, vertical_alignment=ft.CrossAxisAlignment.START)

        species = t.labeled_control(tr('pokemon.species_56205e', 'Species'), species_row, expand=True)

        self.egg_row = t.labeled_control(tr('pokemon.egg_born', 'Egg'), ft.Container(

            self.egg, width=64, height=t.CONTROL_HEIGHT, alignment=ft.Alignment.CENTER))

        self.egg_row.visible = not self.eggless

        # Max follows the label instead of sitting at the cell's far end: on a desktop the trailing pill

        # drifted off its label, and expanded beside a narrow field it squeezed the field out.

        self.max_pill = t.pill_button(tr('pokemon.max_pill', 'Max'), self._max_level)

        self.level_cell = level_cell = ft.Column([

            ft.Row([t.text(tr('pokemon.level_170930', 'Level'), 11, t.MUTED), self.max_pill],

                   spacing=6, vertical_alignment=ft.CrossAxisAlignment.CENTER),

            self.level], spacing=4, tight=True)

        self.shiny_cell = shiny_cell = t.labeled_control(tr('pokemon.shiny_039a0a', 'Shiny'), ft.Container(

            self.shiny, width=64, height=t.CONTROL_HEIGHT, alignment=ft.Alignment.CENTER))

        # A phone has to hold Level (with Max), Shiny and Egg on one line: a plain Row overflowed and cut

        # the Egg switch off at the card's edge, so the three share a responsive row, each with its width.

        for cell, xs, sm in ((level_cell, 5, 3), (shiny_cell, 3, 2), (self.egg_row, 4, 2)):

            cell.col = {"xs": xs, "sm": sm}

        # Species takes its own line: beside Level and Shiny a long name is cut in a narrow column.

        # Nickname and Build run the card's width: beside the sprite on a phone the hint broke in two.

        # Nickname and Build join Level and Shiny's row once the card is WIDE wide (_fit).

        self.build_cell = ft.Container(self.build_button, alignment=ft.Alignment.BOTTOM_LEFT)

        self.build_cell.col = {"xs": 4, "sm": 3}

        self.name_row = ft.Row([self.nickname, self.build_button], spacing=10, expand=True,

                               vertical_alignment=ft.CrossAxisAlignment.CENTER)

        self.name_row.col = {"xs": 12, "sm": 5}

        self.level_row = ft.ResponsiveRow([level_cell, shiny_cell, self.egg_row], spacing=10,

                                          run_spacing=6, vertical_alignment=ft.CrossAxisAlignment.END)

        self.name_slot = ft.Container(self.name_row)

        form = pokemon_header(self.sprite.control, [ft.Row([species]), self.level_row], spacing=10)

        self.body = ft.Container(ft.Column([

            form,

            self.variants,

            self.name_slot,

            self.result,

            self.options.control,

            ft.Row([t.secondary_button(tr('pokemon.or_use_a_pokemon_file_26272a', 'Or use a Pokemon file'), self._use_file, "file"),

                    t.secondary_button(tr('pokemon.import_paste_1632a4', 'Import paste'), self._paste, "bulletlist"),

                    self.export_button,

                    self.duplicate_button,

                    self.clear_button],

                   spacing=10, wrap=True, vertical_alignment=ft.CrossAxisAlignment.CENTER),

            *([DropZone(tr('pokemon.drop_here', 'Drop a Pokemon file or a Showdown paste'))] if drop.AVAILABLE else []),

        ], spacing=10), border_radius=12, clip_behavior=ft.ClipBehavior.NONE,

            size_change_interval=50, on_size_change=self._fit)

        self.control = drop.target(self.body, self._dropped, glow=glow or self.body)

        self._show_result()

        threading.Thread(target=self._load_species, daemon=True).start()



    def _set(self, key, value) -> None:

        self.value[key] = value



    def _fit(self, e) -> None:

        """Nickname and Build beside Level and Shiny on a wide card, on their own line on a narrow one."""

        ft.context.disable_auto_update()

        wide = self._wide = e.width >= WIDE

        if wide == (self.name_slot.content is None):

            return

        self.name_slot.content = None if wide else self.name_row

        self.name_slot.visible = not wide

        self._arrange(wide)

        self.body.update()



    def _arrange(self, wide: bool) -> None:

        """What sits beside Level: the name and its controls on a wide card, the name's own row on a narrow one."""

        self.egg_row.visible = not self.eggless

        self.name_row.controls = [self.nickname, self.build_button]

        self.level_row.controls = [self.level_cell, self.shiny_cell, self.egg_row,

                                   *([self.name_row] if wide else [])]

        for control in (self.level_row, self.name_slot):

            try:

                control.update()

            except Exception:

                pass



    def _encounter_levels(self) -> tuple[int, int] | None:

        """The level range of the picked encounter, read from the options that list them."""

        return self.options._encounter_levels()



    def _max_level(self, e) -> None:

        self.value["level"] = self.level.value = "100"

        t.mark_invalid(self.level, False)

        self.level.update()

        self.options._probe_egg()    # whether an egg build exists depends on the level shown



    def _level(self, e) -> None:

        raw = e.control.value.strip()

        self.value["level"] = raw

        t.mark_invalid(e.control, bool(raw) and not 1 <= int(raw) <= 100)

        e.control.update()

        self.options._probe_egg()



    def owner(self) -> dict:

        return self.trainer or self.app.settings.trainer(self.game)



    def _from_gift(self, options: dict, automatic: bool = False) -> dict | None:

        """A build from a community card file, or the automatic gift-card fallback.

        A card PKHeX knows is built by make() with the exchange form's choices. A card not in that
        database is read from the file the queue keeps. automatic=True still tries PKHeX's cards
        newest first for "any legal encounter", matching the requested shininess."""

        species = int(self.value.get("species") or 0)

        key = str(options.get("encounter") or "")

        card = 0

        if key.startswith("gift|"):

            parts = key.split("|")

            card = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 0

        elif not automatic:

            return None

        try:

            events = SERVICE.gift_events(self.game, self.owner())

        except Exception:      # no event database for this game: nothing to match

            return None

        shiny = bool(self.value.get("shiny"))

        wanted = [e for e in events if int(e.get("species_id") or 0) == species

                  and (not key.startswith("gift|") or int(e.get("card_id") or 0) == card)

                  and (e.get("shiny") == "always") == shiny and e.get("legal", True)]

        if not wanted:

            if key.startswith("gift|"):

                # A card of the community's EventsGallery archive is not in PKHeX's database: the

                # gift it made is kept as a file, and that file is the card (its level, ball, moves

                # and stats are the card's own), so it is read back instead of remade.

                path = str(self.value.get("file") or "")

                if path and Path(path).is_file():

                    reply = SERVICE.check_bytes(self.game, Path(path).read_bytes())

                    reply["file"] = SERVICE.keep(self.game, reply)

                    return reply

                raise ValueError(tr('pokemon.the_gift_card_is_not_in_pkhex_s_event_database',

                                    'This gift card is not in PKHeX\'s event database: pick another encounter.'))

            return None

        if not automatic:

            # PKHeX knows this card: let make() build it from the exchange form's level/choices.

            return None

        from gui.views.event_gifts import preset_markings

        settings = getattr(self.app, "settings", None)

        reply = None

        for event in wanted:

            reply = SERVICE.gift_event(self.game, event["key"], self.owner(),

                                       maxed=False,

                                       markings=preset_markings(settings),

                                       card_ribbons=True)

            if reply.get("refused"):

                if key.startswith("gift|"):

                    raise ValueError(translate(reply["refused"]))

                continue

            if reply["legal"]:

                return reply

        return None if automatic else reply



    def load_variants(self) -> None:

        """The form and sweet choices beside the species, from what PKHeX lists for it."""

        self.variants_token += 1

        token, species = self.variants_token, int(self.value.get("species") or 0)

        if not species:

            self.variants.visible = False

            return

        form = int(self.options.chosen.get("form") or 0)



        def work():
            dropped_ball = False

            try:

                found = SERVICE.options(self.game, species, self.owner(), VERSIONS.get(self.version, ""), form)

            except Exception:

                found = None



            def show():

                if token == self.variants_token:

                    self._draw_variants(found)

                    self.control.update()

            self.app.ui(show)

        threading.Thread(target=work, daemon=True).start()



    def _draw_variants(self, found: dict | None) -> None:

        chosen, controls = self.options.chosen, []

        forms = found["forms"] if found else []

        if len(forms) > 1:

            controls.append(t.labeled_control(tr('pokemon.form_2e0e96', 'Form'), t.dropdown(

                [(ANY, tr('pokemon.form_any', 'Any'))] + [(str(f["id"]), f["name"]) for f in forms],

                str(chosen["form"]) if chosen.get("form") is not None else ANY,

                on_select=self._form, enable_filter=True, editable=True, menu_height=320),

                expand=True))

        if found and found.get("sweets"):

            controls.append(t.labeled_control(tr('pokemon.sweet', 'Sweet'), t.dropdown(

                [(ANY, tr('pokemon.random_67bc48', 'Random'))] + list(enumerate_names(SWEETS[:found["sweets"]])),

                str(chosen["sweet"]) if chosen.get("sweet") is not None else ANY, on_select=self._sweet),

                expand=True))

        elif found is not None:

            chosen.pop("sweet", None)

        self.variants.controls = controls

        self.variants.visible = bool(controls)



    def _form(self, e) -> None:

        chosen = self.options.chosen

        if e.control.value == ANY:

            chosen.pop("form", None)

        else:

            chosen["form"] = int(e.control.value)

        chosen.pop("encounter", None)       # a form has its own encounters, abilities and types

        self._forget_result()

        self.show_sprite()

        self.options._label()

        self.options.species_changed()

        self.ribbons.refresh()

        self.options.head.update()



    def _sweet(self, e) -> None:

        if e.control.value == ANY:

            self.options.chosen.pop("sweet", None)

        else:

            self.options.chosen["sweet"] = int(e.control.value)

        self.show_sprite()

        self.options._label()

        self.options.head.update()



    def show_sprite(self, update=True) -> None:

        species = int(self.value.get("species") or 0)

        form = display_form(getattr(self, "game", ""), species, int(self.options.chosen.get("form") or 0),

                            getattr(self, "version", ""))

        self.sprite.show(species, bool(self.value.get("shiny")),

                         update=update, form=form,

                         sweet=self.options.chosen.get("sweet"))



    def _forget_result(self) -> None:

        """A changed species or form leaves the last built record behind: drop its card and file so the
        trade cannot send a Pokemon of the old form under the new selection."""

        had = bool(self.value.get("file"))

        for key in ("file", "summary", "legal", "encounter", "moves", "place", "report",
                    "home_tracker", "ribbon_names", "ribbons_left_off", "note", "size_note"):

            self.value.pop(key, None)

        if had:

            self._show_result()

            self.on_change(dict(self.value))

    def _pick(self, e) -> None:

        self.value["species"] = int(e.control.value)

        # A form or moveset chosen for the previous species rarely fits this one.

        for key in ("form", "moves", "encounter", "sweet"):

            self.options.chosen.pop(key, None)

        self._forget_result()

        self.options._default_friendship()

        self.clear_button.visible = True

        self.clear_button.update()

        self.show_sprite()

        self.options.species_changed()

        self.ribbons.refresh()

        self.load_variants()



    def _adopt(self, found: dict) -> None:

        """Keep the picks of the legal build and build again, so the card shows the record it makes."""

        self.options.chosen.pop("encounter", None)

        if found.get("encounter"):

            self.options.chosen["encounter"] = found["encounter"]

        if found.get("ball"):

            self.options.chosen["ball"] = found["ball"]

        self.value["options"] = self.options.chosen

        if found.get("level"):

            self.value["level"] = self.level.value = str(found["level"])

            self.level.update()

        self._unlock()

        self._build(None)



    def _clear(self, e) -> None:

        """Back to no Pokemon: the trade offers a random legal one."""

        self.value.clear()

        self.options.chosen.clear()

        self.options.defaults_applied = False

        self.value["options"] = self.options.chosen

        self.species.value = None

        self.level.value = self.nickname.value = ""

        self.shiny.value = self.egg.value = False

        self.variants.visible = False

        self.options._label()

        self.options.species_changed()

        self.show_sprite(update=False)

        self._show_result()

        self.on_change(dict(self.value))

        self.control.update()



    def lock_shiny(self, locked: bool) -> None:

        """A chosen encounter that is never shiny turns the switch off and holds it: the build could not

        be shiny whatever the request."""

        self.shiny.disabled = locked

        self.shiny.tooltip = (tr('pokemon.encounter_locks_shiny', 'This encounter is never shiny')

                              if locked else None)

        if locked:

            self.shiny.value = False

            self.value["shiny"] = False

            self.on_change(dict(self.value))

        try:

            self.shiny.update()

        except RuntimeError:

            pass


    def lock_egg(self, locked: bool) -> None:

        """A chosen non-egg encounter cannot be made into an egg, so the switch is disabled and cleared."""

        self.egg.disabled = self.eggless or locked

        self.egg.tooltip = (tr('pokemon.encounter_locks_egg', 'This encounter cannot be an egg')

                            if locked else None)

        if locked:

            self.egg.value = False

            (self.value.get("options") or {}).pop("egg", None)

            self.ribbons.egg_changed(False)

            offer_options = getattr(self, "options", None)

            if offer_options is not None:

                offer_options.egg_changed(False)

            self.on_change(dict(self.value))

        try:

            self.egg.update()

        except RuntimeError:

            pass



    def _shiny(self, e) -> None:

        self._set("shiny", e.control.value)

        self.show_sprite()



    def _egg(self, e) -> None:

        """Egg-born goes with the build's options: PKHeX keeps only the Egg encounters, a hatched record."""

        options = self.value.setdefault("options", {})

        if e.control.value:

            options["egg"] = True

        else:

            options.pop("egg", None)

        self.ribbons.egg_changed(bool(e.control.value))

        offer_options = getattr(self, "options", None)

        if offer_options is not None:

            offer_options.egg_changed(bool(e.control.value))

        self.on_change(dict(self.value))



    def _load_species(self) -> None:

        try:

            species = SERVICE.species(self.game)

            error = ""

        except Exception as exc:

            species, error = [], error_message(exc)



        def show():

            self.species.trailing_icon = t.pixel_icon("chevron-down", color=t.MUTED)

            if error:

                self.species.hint_text = tr('pokemon.unavailable_ca1844', 'Unavailable')

                self._message(error_message(error), t.RED)

            else:

                self.species.options = [ft.DropdownOption(key=str(s["id"]), text=s["name"]) for s in species]

                t.fit_search(self.species)

                self.species.value = str(self.value["species"]) if self.value.get("species") else None

                self.species.hint_text = tr('pokemon.search_a_species_1ea995', 'Search a species')

                self.species.disabled = self.build_button.disabled = False

                self.species_grid_items = sorted(

                    ((str(s["id"]), str(s["name"])) for s in species),

                    key=lambda row: int(row[0]))

                self.species_grid_button.disabled = False

                self.load_variants()

            self.control.update()

        self.app.ui(show)

    # ------------------------------------------------------------------ species grid dialog

    def _open_species_grid(self, _e=None) -> None:

        if not self.species_grid_items:

            return

        self._grid_query = ""

        self._grid_page = 0

        self._grid_search = t.field(

            hint=tr("egg.search_species", "搜索宝可梦"),

            on_change=self._grid_search_changed,

            expand=True,

        )

        self._grid_info = t.text("", 11, t.MUTED)

        self._grid = ft.GridView(

            expand=True,

            runs_count=3 if t.compact else 6,

            spacing=8,

            run_spacing=8,

            child_aspect_ratio=1.25,

            padding=ft.Padding(2, 2, 2, 6),

        )

        self._grid_page_label = t.text("1/1", 12, t.MUTED)

        self._grid_prev = ft.IconButton(

            icon=ft.Icons.CHEVRON_LEFT,

            icon_color=t.MUTED,

            tooltip="上一页",

            width=36,

            height=36,

            on_click=lambda e: self._grid_move_page(-1),

        )

        self._grid_next = ft.IconButton(

            icon=ft.Icons.CHEVRON_RIGHT,

            icon_color=t.MUTED,

            tooltip="下一页",

            width=36,

            height=36,

            on_click=lambda e: self._grid_move_page(1),

        )

        self._render_grid_page(update=False)

        content = ft.Container(

            ft.Column([

                ft.Row([self._grid_search], spacing=6),

                self._grid_info,

                ft.Row(

                    [self._grid_prev, self._grid_page_label, self._grid_next],

                    alignment=ft.MainAxisAlignment.CENTER,

                    spacing=10,

                ),

                ft.Container(self._grid, expand=True),

            ], spacing=8, tight=True, expand=True),

            width=620,

            height=420 if t.compact else 600,

        )

        self.app.page.show_dialog(t.dialog(

            title=t.text(tr("egg.choose_species", "选择一只宝可梦"), 18),

            content=content,

            actions=[t.button(tr('pokemon.close_dialog', 'Close'), lambda e: self.app.page.pop_dialog(), filled=False)],

        ))

    def _grid_filtered(self) -> list[tuple[str, str]]:

        query = (self._grid_query or "").strip().casefold()

        if not query:

            return self.species_grid_items

        return [

            item for item in self.species_grid_items

            if query in item[0] or query in item[1].casefold()

        ]

    def _grid_tile(self, item: tuple[str, str]) -> ft.Control:

        sid, name = item

        selected = int(self.value.get("species") or 0) == int(sid)

        return ft.Container(

            ft.Column([

                Sprite(self.app, int(sid), False, size=MINI).control,

                t.text(name, 11, t.SOFT, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS,

                       text_align=ft.TextAlign.CENTER),

            ], spacing=3, tight=True, horizontal_alignment=ft.CrossAxisAlignment.CENTER,

                alignment=ft.MainAxisAlignment.CENTER),

            padding=6,

            border_radius=12,

            alignment=ft.Alignment.CENTER,

            bgcolor=ft.Colors.with_opacity(0.16, t.BLUE) if selected else t.FIELD,

            border=ft.Border.all(1, t.BLUE if selected else t.BORDER),

            on_click=lambda e, s=sid: self._pick_from_grid(s),

            tooltip=name,

        )

    def _render_grid_page(self, update: bool = True) -> None:

        items = self._grid_filtered()

        pages = max(1, (len(items) + SPECIES_GRID_PAGE_SIZE - 1) // SPECIES_GRID_PAGE_SIZE)

        self._grid_page = max(0, min(self._grid_page, pages - 1))

        start = self._grid_page * SPECIES_GRID_PAGE_SIZE

        page_items = items[start:start + SPECIES_GRID_PAGE_SIZE]

        if page_items:

            self._grid.controls = [self._grid_tile(item) for item in page_items]

        else:

            self._grid.controls = [ft.Container(

                t.text(tr("pokemon.species_grid_none", "没有匹配的宝可梦"), 12, t.MUTED),

                padding=12,

                alignment=ft.Alignment.CENTER,

            )]

        self._grid_info.value = tr("pokemon.species_grid_count", "共 {n} 只宝可梦", n=len(items))

        self._grid_page_label.value = f"{self._grid_page + 1}/{pages}"

        self._grid_prev.disabled = self._grid_page <= 0

        self._grid_next.disabled = self._grid_page >= pages - 1

        if update:

            for control in (self._grid, self._grid_info, self._grid_page_label,

                            self._grid_prev, self._grid_next):

                try:

                    control.update()

                except RuntimeError:

                    pass

    def _grid_search_changed(self, e) -> None:

        self._grid_query = e.control.value or ""

        self._grid_page = 0

        self._render_grid_page()

    def _grid_move_page(self, delta: int) -> None:

        self._grid_page += delta

        self._render_grid_page()

    def _pick_from_grid(self, sid: str) -> None:

        self.app.page.pop_dialog()

        self.species.pick(sid)



    def _fixed_options(self, options: dict) -> dict:

        """The options of an illegal build: every summary marking red (marked where the game has no

        colour), which is what the POKELDN identity ships with."""

        marks = (self.options.found or {}).get("markings")

        if not marks:

            return options

        value = 2 if marks.get("mode") == "color" else 1

        return {**options, "markings": [value] * int(marks.get("count") or 6)}



    def build(self) -> None:
        """Builds what the form holds, as the Build button does."""
        self._build(None)

    def _build(self, e) -> None:

        if not self.value.get("species"):

            self._message(tr('pokemon.pick_a_species_first_48ebb5', 'Pick a species first.'), t.RED)

            self.control.update()

            return

        level = str(self.value.get("level") or "")

        if level and not (level.isdigit() and 1 <= int(level) <= 100):

            self._message(tr('pokemon.level_range', 'The level is 1 to 100, or empty for the lowest legal one.'), t.RED)

            self.control.update()

            return

        if problem := self.options.problem():

            self._message(problem, t.RED)

            self.control.update()

            return

        self.options._default_friendship()

        fixed_ot = self.options._fixed_ot()

        self.build_button.disabled = True

        self._message(tr('pokemon.finding_a_legal_encounter_952e05', 'Finding a legal encounter...'), t.MUTED, busy=True)

        self.control.update()

        try:

            level = int(self.value.get("level") or 0)

        except ValueError:

            level = 0



        def work():

            try:

                options = dict(self.value.get("options") or {})

                if fixed_ot and options.get("friendship") is not None:

                    # A fixed original trainer's friendship belongs to the encounter: what the field

                    # edits is the handler's friendship instead.

                    options["handling_friendship"] = options.pop("friendship")

                ribbons = options.pop("ribbons", None)    # the panel's picks, put back on every build

                encounter_key = str(options.get("encounter") or "")

                if "gift" in encounter_key.lower():

                    # A Mystery Gift card or a Z-A Gift Encounter is reproduced as the card is: PKHeX

                    # refuses to match it when the form still carries a ball, size or nature chosen

                    # for another encounter.

                    for fixed in ("ball", "size", "nature"):

                        options.pop(fixed, None)

                if (not SERVICE.allow_illegal and "Tera Raid" in encounter_key

                        and int(self.value.get("species") or 0) != 157):

                    options["size"] = 128      # a raid catch comes at the middle of the scale

                # Z-A's three starter gifts (Chikorita, Totodile, Tepig) are caught at 128; a wild one of

                # the same species keeps any scale, so the rule follows the gift encounter only.

                if (not SERVICE.allow_illegal and self.game == "za" and "gift" in encounter_key.lower()

                        and int(self.value.get("species") or 0) in (152, 158, 498)):

                    options["size"] = 128



                gift_info = self._from_gift(options)   # an encounter the player picked from a card

                info = gift_info

                refused = None
                dropped_ball = False
                size_dropped = False

                if info is None:

                    try:

                        info = SERVICE.make(self.game, self.value["species"], self.owner(), level,

                                            bool(self.value.get("shiny")), self.value.get("nickname", ""),

                                            VERSIONS.get(self.version, ""), options,

                                            wear_ribbons=False)   # only the panel's picks go on

                    except Exception as exc:      # no legal build: a card of the species may still have one
                        refused, info = exc, None
                        had_ball = options.get("ball") is not None
                        retry = dict(options)
                        retried = False
                        dropped_size = False
                        if had_ball:
                            # A ball left over from another encounter (for example a gift card)
                            # is not a choice for the new one. Retry with its default ball.
                            retry.pop("ball")
                            retried = True
                        if (options.get("friendship") is not None
                                and "Event OT Friendship does not match base friendship" in str(exc)):
                            # An automatic match can land on a fixed-OT gift (Shiny Koraidon).
                            # Its original-trainer friendship is fixed; the field is the handler's.
                            retry["handling_friendship"] = retry.pop("friendship")
                            retried = True
                        if options.get("size") is not None and "PID" in str(exc):
                            # A scripted encounter keeps its PID, encryption constant, IVs and sizes
                            # together (Crown Tundra's Galarian birds): writing any scale onto it makes
                            # PKHeX report an Encounter Type PID mismatch. Leave the scale to the encounter.
                            dropped_size = True
                            retry.pop("size", None)
                            retry.pop("weight", None)
                            retried = True
                        if retried:
                            try:
                                info = SERVICE.make(self.game, self.value["species"], self.owner(),
                                                    level, bool(self.value.get("shiny")),
                                                    self.value.get("nickname", ""),
                                                    VERSIONS.get(self.version, ""), retry,
                                                    wear_ribbons=False)
                                refused = None
                                options = retry
                                dropped_ball = had_ball and "ball" not in retry
                                size_dropped = dropped_size
                            except Exception as again:
                                refused, info = again, None

                if info is None or not info["legal"]:

                    # "Any legal encounter" with no legal source left: PKHeX's card data for the species

                    # is the source (Scarlet/Violet's shiny Koraidon, Z-A's shiny Xerneas), and only the

                    # card itself can reproduce it (its level, ball, nature, moves and stats are fixed).

                    if not str(options.get("encounter") or ""):

                        card = self._from_gift(options, automatic=True)

                        if card is not None and card["legal"]:

                            info, gift_info = card, card

                    if info is None:

                        raise refused or ValueError(tr('pokemon.no_legal_build', 'No legal build is possible.'))

                if gift_info is not None:

                    ribbons = None        # the card carries its own ribbons

                settings = getattr(self.app, "settings", None)

                if not info["legal"] and info is not gift_info:

                    # An illegal build never carries the player's own ID: it is remade as POKELDN with

                    # IDs of all fives and its summary markings all red (settings.fixed_trainer). No

                    # switch: an illegal record and the player's own ID must never be confused.

                    fixed = settings.fixed_trainer(self.game)

                    info = SERVICE.make(self.game, self.value["species"], fixed, level,

                                        bool(self.value.get("shiny")), self.value.get("nickname", ""),

                                        VERSIONS.get(self.version, ""), self._fixed_options(options),

                                        wear_ribbons=False)

                dropped = []

                if ribbons:

                    info, dropped = wear_ribbons(self.game, info, ribbons)

                    for ribbon in dropped:

                        self.options.chosen.get("ribbons", {}).pop(ribbon, None)

                    if not self.options.chosen.get("ribbons", True):

                        self.options.chosen.pop("ribbons")

                matched = None
                if not str(options.get("encounter") or ""):
                    matched = self.options._result_fixed_encounter(info)
                    if matched is not None:
                        self.options.chosen["encounter"] = matched["key"]
                        if matched.get("fixed_ball") is not None:
                            self.options.chosen["ball"] = int(matched["fixed_ball"])

                self.value.update(file=info["file"], summary=builder.summary(info), legal=info["legal"],

                                  encounter=info.get("canonical", info)["encounter"], moves=info.get("canonical", info)["moves"],

                                  place=info.get("encounter_place", ""), home_tracker=info.get("home_tracker", ""),

                                  report="" if info["legal"] else info["report"], gender=info.get("gender", 2),

                                  ribbon_names=worn_names(self.game, info["file"]),

                                  ribbons_left_off=[self.ribbons.name(r) for r in dropped])

                if size_dropped:
                    self.value["size_note"] = tr('pokemon.size_fixed_by_encounter',
                                                 'This encounter fixes its size: the size choice was left off '
                                                 'so the Pokemon stays legal.')
                    self.options.chosen.pop("size", None)
                else:
                    self.value.pop("size_note", None)

                self.value.pop("source", None)    # built for the player: nobody else's trainer to replace

                if dropped_ball and matched is None:
                    # The ball was from another encounter and made this build fail. Keep it
                    # cleared, or every later click repeats the rejected legality scan.
                    self.options.chosen.pop("ball", None)

                self.on_change(dict(self.value))

                def done():
                    if matched is not None:
                        self.options._show_result_encounter(matched)
                        self._show_result()
                    elif dropped_ball:
                        self._show_result()
                        box = self.options.choices.get("ball")
                        if box is not None:
                            box.value = ANY
                            box.update()
                    else:
                        self._show_result()

            except Exception as exc:

                message = error_message(exc)

                done = lambda: self._message(message, t.RED)   # noqa: E731

            self.app.ui(lambda: (done(), setattr(self.build_button, "disabled", False), self.control.update()))



        threading.Thread(target=work, daemon=True).start()



    async def _use_file(self, e) -> None:

        files = await self.app.picker.pick_files(

            allowed_extensions=[builder.EXTENSIONS[self.game], "bin", "hex", "ek3", *FOREIGN_EXTENSIONS],

            file_type=ft.FilePickerFileType.CUSTOM)

        if files and files[0].path:

            self.load(files[0].path)



    def _dropped(self, paths: list[str]) -> None:

        self.load(paths[0])

        if len(paths) > 1:

            if self.on_more:

                self.on_more(paths[1:])

            else:

                self.result.content = t.text(tr('pokemon.files_dropped_the_first_was_used_7bb796', '{value0} files dropped; the first was used.', value0=len(paths)), 12, t.AMBER)

                self.control.update()



    def load(self, path: str) -> None:

        """A Pokemon file, or a text file of Showdown sets (a team fills the trades after this one)."""

        if drop.suffix(path) == "txt":

            try:

                text = Path(path).read_text(encoding="utf-8", errors="replace")

            except OSError as exc:

                self._message(tr('pokemon.could_not_read_ff2a4f', 'Could not read {value0}: {value1}', value0=Path(path).name, value1=exc), t.RED)

                self.control.update()

                return

            self._paste(None, text)

            return

        try:

            info = SERVICE.import_file(self.game, path, None,

                                       receiver=self.owner() if builder.foreign(self.game, path) else None)

        except Exception as exc:

            self._message(tr('pokemon.not_a_pokemon_this_game_can_take_cbe79a', 'Not a Pokemon this game can take: {value0}', value0=exc), t.RED)

            self.control.update()

            return

        self.value["source"] = path

        self.value["note"] = ""

        if info.get("converted_from"):

            self.value["note"] = " ".join(filter(None, [tr('pokemon.converted_note', 'Converted from {value0} as HOME would move it.',

                                                           value0=info["converted_from"]), self.value["note"]]))

        if info.get("repaired"):

            self.value["note"] = " ".join(filter(None, [self.value["note"], *info["repaired"]]))

        self.value.update(file=info["file"], summary=builder.summary(info), legal=info["legal"],

                          encounter=info.get("canonical", info)["encounter"], moves=info.get("canonical", info)["moves"],

                          place=info.get("encounter_place", ""),

                          report="" if info["legal"] else info["report"], home_tracker=info.get("home_tracker", ""),

                          species=info["species_id"], shiny=info["shiny"], gender=info.get("gender", 2),

                          ribbon_names=worn_names(self.game, info["file"]), ribbons_left_off=[])

        if self.species.options:

            self.species.value = str(info["species_id"])

        self.shiny.value = info["shiny"]

        self.options.chosen["form"] = info.get("form_id", 0)

        self.options._label()

        self.show_sprite(update=False)

        self.options.species_changed()

        self.load_variants()

        self.on_change(dict(self.value))

        self._show_result()

        self.control.update()



    def _paste(self, e, text: str = "") -> None:

        """A Showdown or Smogon set fills the form; Build then makes it. In a queue a team fills the trades

        after this one; anywhere else a team gives its first set. A `text` given is read at once."""

        editor = t.field(value=text, multiline=True, min_lines=12, max_lines=18, mono=True, autofocus=True,

                         hint=tr('pokemon.garchomp_choice_scarf_ability_rough_skin_evs_252_atk_4__556d7f', 'Garchomp @ Choice Scarf\nAbility: Rough Skin\nEVs: 252 Atk / 4 SpD / 252 Spe\nJolly Nature\n- Earthquake\n- Outrage'))

        status = ft.Container()

        apply = t.button(tr('pokemon.apply_31e392', 'Apply'), None)



        def close(_=None):

            self.app.page.pop_dialog()



        def show(lines: list[str], color: str):

            status.content = ft.Column([t.text(line, 12, color, selectable=True) for line in lines], spacing=2)



        def submit(_):

            text = editor.value or ""

            if not text.strip():

                show([tr('pokemon.paste_a_set_first_f319b6', 'Paste a set first.')], t.RED)

                status.update()

                return

            apply.disabled = True

            status.content = ft.Row([PixelActivity(tr('pokemon.reading_the_set_87cd8c', 'Reading the set')), t.text(tr('pokemon.reading_the_set_43964b', 'Reading the set...'), 12, t.MUTED)],

                                    spacing=8)

            status.update()

            apply.update()



            def work():

                try:

                    sets, error = SERVICE.paste(self.game, text, self.owner(), VERSIONS.get(self.version, "")), ""

                except Exception as exc:

                    sets, error = [], error_message(exc)



                def done():

                    apply.disabled = False

                    used = sets if self.on_team else sets[:1]

                    problems = [error] if error else [

                        tr('pokemon._6a7768', '{value0}: {value1}', value0=found.get('species') or f'Set {n}', value1=problem) if len(used) > 1 else problem

                        for n, found in enumerate(used, start=1) for problem in found["errors"]]

                    if problems:

                        show(problems, t.RED)

                        status.update()

                        apply.update()

                        return

                    close()

                    notes = list(sets[0]["notes"])

                    if len(sets) > 1:

                        notes.insert(0, self.on_team(sets[1:]) if self.on_team else

                                     tr('pokemon.the_paste_holds_pokemon_the_first_was_imported_723947', 'The paste holds {value0} Pokemon; the first was imported.', value0=len(sets)))

                    self._apply_set(sets[0], notes)

                self.app.ui(done)

            threading.Thread(target=work, daemon=True).start()



        apply.on_click = submit

        self.app.page.show_dialog(t.dialog(

            title=t.text(tr('pokemon.import_a_showdown_set_a60d57', 'Import a Showdown set'), 17, weight=ft.FontWeight.W_600),

            content=ft.Container(ft.Column([

                t.text(tr('pokemon.paste_a_set_exported_from_pokemon_showdown_smogon_or_pk_49d726', 'Paste a Showdown or PKHeX set.'), 13, t.MUTED),

                editor, status], spacing=10, tight=True,

                horizontal_alignment=ft.CrossAxisAlignment.STRETCH), width=520),

            actions=[t.secondary_button(tr('pokemon.cancel_19766e', 'Cancel'), close), apply],

        ))

        if text.strip():

            submit(None)



    def _apply_set(self, found: dict, notes: list[str]) -> None:

        for key in ("file", "summary", "legal", "encounter", "place", "moves", "report", "home_tracker", "gender",

                    "ribbon_names", "ribbons_left_off", "size_note"):

            self.value.pop(key, None)

        self.value.update(species=found["species_id"], level=str(found["level"]), shiny=found["shiny"],

                          nickname=found["nickname"])

        self.options.chosen.clear()

        self.options.chosen.update(found["options"])

        self.clear_button.visible = True

        if self.species.options:

            self.species.value = str(found["species_id"])

        self.level.value = self.value["level"]

        self.shiny.value = found["shiny"]

        self.nickname.value = found["nickname"]

        self.show_sprite(update=False)

        self.options.reveal()

        self.load_variants()

        self.on_change(dict(self.value))

        name = f"{found['species']}-{found['form']}" if found["form"] else found["species"]

        lines = [t.text(tr('pokemon.imported_check_the_options_below_then_press_build_62320d', 'Imported {value0}. Check the options below, then press Build.', value0=name), 12, t.MUTED)]

        lines += [t.text(note, 12, t.AMBER) for note in notes]

        self.result.content = ft.Column(lines, spacing=2)

        self.control.update()



    async def _export(self, e) -> None:

        """Saves the built or loaded record as a file of its game's format (its kept copy's extension)."""

        source = self.value.get("file")

        if not source or not os.path.exists(source):

            return

        extension = os.path.splitext(source)[1][1:]

        name = os.path.basename(source).split("-")[0] + "." + extension

        with open(source, "rb") as kept:

            data = kept.read()

        # A browser or a phone's web view saves src_bytes itself and returns no path.

        path = await self.app.picker.save_file(dialog_title=tr('pokemon.export', 'Export as a file'), file_name=name,

                                               file_type=ft.FilePickerFileType.CUSTOM, allowed_extensions=[extension],

                                               src_bytes=data)

        if not path:

            return

        path += "" if path.lower().endswith(f".{extension}") else f".{extension}"

        try:

            with open(path, "wb") as out:

                out.write(data)

            self._message(tr('pokemon.exported_to', 'Exported to {value0}', value0=path), t.MUTED)

        except OSError as error:

            self._message(str(error), t.RED)

        self.result.update()



    def _message(self, text: str, color: str, busy: bool = False) -> None:

        message = t.text(text, 12, color, selectable=True, expand=True if busy else None)

        self.result.content = (ft.Row([PixelActivity(tr('pokemon.building_pokemon_4ac59b', 'Building Pokemon')), message], spacing=8)

                               if busy else message)



    def _show_result(self) -> None:

        self.clear_button.visible = bool(self.value.get("species") or self.value.get("file"))

        self.export_button.visible = bool(self.value.get("file"))

        self.duplicate_button.visible = bool(self.on_duplicate and self.value.get("species"))

        self.ribbons.refresh()

        if not self.value.get("file"):

            self.result.content = None

            return

        legal = self.value.get("legal", False)

        # Allow non-legal is only a verdict when PKHeX actually flagged this record. A legal build stays
        # green Legal with the switch on or off; HOME tracker warnings are shown separately below.

        if SERVICE.allow_illegal and not legal:

            verdict = t.badge(tr('pokemon.allow_illegal_badge_6f2a1c', 'Allow non-legal'),

                              t.AMBER, "warning-triangle")

            icon = t.pixel_icon("warning-triangle", color=t.AMBER)

            tone = t.AMBER

        else:

            verdict = t.badge(tr('pokemon.legal_4787ea', 'Legal') if legal else tr('pokemon.not_legal_c66729', 'Not legal'),

                              t.GREEN if legal else t.RED, "check" if legal else "warning-diamond")

            icon = t.pixel_icon("shield" if legal else "warning-diamond", color=t.GREEN if legal else t.RED)

            tone = t.GREEN if legal else t.RED

        summary = summary_line(self.value.get("summary", ""), 13, weight=ft.FontWeight.W_600,

                               gender=self.value.get("gender"), wrap=t.compact,

                               **({} if t.compact else {"expand": True}))

        # The summary gets the card's whole width and the verdict a line of its own, at every width: on

        # one row beside it a narrow card squeezed the words into a column a few characters wide.

        lines = [ft.Row([icon, ft.Container(summary, expand=True)], spacing=8,

                        vertical_alignment=ft.CrossAxisAlignment.START),

                 ft.Row([verdict], alignment=ft.MainAxisAlignment.END)]

        detail = " · ".join(x for x in (encounter_name(self.value.get("encounter", "")), translate(self.value.get("place", "")),

            tr("presentation.list_separator", ", ").join(translate(move) for move in self.value.get("moves", []))) if x)

        if detail:

            lines.append(t.text(detail, 12, t.MUTED))

        if names := self.value.get("ribbon_names"):

            lines.append(t.text(tr('pokemon.wears_ribbons', 'Ribbons: {value0}',

                                   value0=tr("presentation.list_separator", ", ").join(names)), 12, t.MUTED))

        if left := self.value.get("ribbons_left_off"):

            lines.append(t.text(tr('pokemon.ribbons_left_off', 'Left off, PKHeX refuses them on this Pokemon: {value0}',

                                   value0=tr("presentation.list_separator", ", ").join(left)), 12, t.AMBER))

        if warning := builder.HOME_TRACKER_WARNINGS.get(self.value.get("home_tracker", "")):

            lines.append(t.badge(translate(warning), t.AMBER, "warning-diamond"))

        if self.value.get("report"):

            lines.append(t.text(self.value["report"], 12, t.RED, selectable=True))

        if self.value.get("size_note"):

            lines.append(t.text(self.value["size_note"], 12, t.AMBER))

        if self.value.get("note") and self.value.get("source"):

            lines.append(t.text(self.value["note"], 12, t.AMBER))

        # A tinted panel in the verdict's colour sets the record apart from the controls around it (tone is
        # set above with the badge).

        self.result.content = ft.Container(ft.Column(lines, spacing=4), padding=ft.Padding(12, 10, 12, 10),

                                           border_radius=10, bgcolor=ft.Colors.with_opacity(0.07, tone),

                                           border=ft.Border.all(1, ft.Colors.with_opacity(0.28, tone)))


CLEAR_FROM = 3      # a shorter queue empties as fast with each trade's own button


def clear_button(app, question: str, clear) -> ft.Button:
    """"Clear all" for a queue of CLEAR_FROM or more, behind a confirmation."""
    def confirmed(e):
        app.page.pop_dialog()
        clear()

    return t.secondary_button(tr('pokemon.clear_all', 'Clear all'), lambda e: app.page.show_dialog(t.dialog(
        title=t.text(question, 18),
        actions=[t.button(tr('pokemon.cancel', 'Cancel'), lambda e: app.page.pop_dialog(), filled=False),
                 t.button(tr('pokemon.clear_all', 'Clear all'), confirmed, "trash")])), "trash")

class OfferQueue:

    """The Pokemon one session trades, in order: one picker per trade, up to `limit` (None = unlimited)."""



    def __init__(self, app, game: str, value, limit: int | None, on_change, version: str = ""):

        self.app, self.game, self.limit, self.on_change, self.version = app, game, limit, on_change, version

        self.slots: list[dict] = []

        self.rows = ft.Column(spacing=10)

        self.count = t.text("", 12, t.MUTED)

        self.add_icon = t.pixel_icon("plus", color=t.BLUE)

        self.add_box = t.surface(ft.Container(ft.Row([

            self.add_icon,

            ft.Container(ft.Column([t.text(tr('pokemon.add_a_trade_f8dda7', 'Add a trade'), 13, weight=ft.FontWeight.W_600), self.count], spacing=0, tight=True), expand=True),

        ], spacing=12, tight=True), padding=ft.Padding(16, 10, 22, 10)), on_click=self._add, ink=True)

        self.copy_box = t.surface(ft.Container(ft.Row([

            t.pixel_icon("copy", color=t.BLUE),

            ft.Container(ft.Column([

                t.text(tr('pokemon.add_and_use_last', 'Add and use the last setup'), 13, weight=ft.FontWeight.W_600),

                t.text(tr('pokemon.add_and_use_last_help', 'Copy the previous trade setup into a new trade'), 12, t.MUTED),

            ], spacing=0, tight=True), expand=True),

        ], spacing=12, tight=True), padding=ft.Padding(16, 10, 22, 10)), on_click=self._add_last, ink=True)

        self.control = self.rows

        self.card: ft.Container | None = None    # the caller's card around `control`; it lights for one trade

        # Placed by the caller under that card.
        self.clear_all = clear_button(app, tr('pokemon.clear_trades', 'Clear every trade in the queue?'), self._clear)

        copy_footer = ft.Container(drop.target(self.copy_box, self._append))

        copy_footer.col = {"xs": 12, "sm": 6}

        add_footer = ft.Container(drop.target(self.add_box, self._append))

        add_footer.col = {"xs": 12, "sm": 6}

        clear_footer = ft.Container(self.clear_all, alignment=ft.Alignment.CENTER)

        clear_footer.col = {"xs": 12}

        self.footer = ft.ResponsiveRow([copy_footer, add_footer, clear_footer], spacing=8, run_spacing=8)
        for entry in (offers(value)[:limit] or [{}]):

            self._slot(entry)

        self._render()



    def _slot(self, entry: dict, at: int | None = None) -> dict:

        entry = copy.deepcopy(entry)     # a duplicate shared its "options" dict: one form showed on both sprites

        slot = {"value": dict(entry), "title": t.text("", 13, weight=ft.FontWeight.W_600, expand=True)}

        slot["picker"] = PokemonPicker(self.app, self.game, entry, lambda v, s=slot: self._changed(s, v),

                                       version=self.version, on_team=lambda sets, s=slot: self._team(s, sets),

                                       on_more=lambda paths, s=slot: self._more(s, paths),

                                       on_duplicate=lambda v, s=slot: self._duplicate(s, v),

                                       glow=lambda s=slot: s["box"] if len(self.slots) > 1 else self.card)

        slot["remove"] = t.icon_button("close", lambda e, s=slot: self._remove(s), tr('pokemon.remove_this_trade_311a79', 'Remove this trade'))

        slot["header"] = ft.Row([slot["title"], slot["remove"]], spacing=8,

                                vertical_alignment=ft.CrossAxisAlignment.CENTER)

        slot["box"] = ft.Container(ft.Column([slot["header"], slot["picker"].control], spacing=8))

        self.slots.insert(len(self.slots) if at is None else at, slot)

        return slot



    def _render(self) -> None:

        several = len(self.slots) > 1

        for n, slot in enumerate(self.slots, start=1):

            slot["title"].value = tr('pokemon.trade_63a07c', 'Trade {value0}', value0=n)

            slot["header"].visible = several

            # A hairline between trades, as a grouped list; a box inside the card read as a card in a card.

            slot["box"].border = ft.Border(top=ft.BorderSide(1, t.DIVIDER)) if n > 1 else None

            slot["box"].padding = ft.Padding(0, 12 if n > 1 else 0, 0, 4) if several else None

        self.rows.controls = [slot["box"] for slot in self.slots]
        self.clear_all.visible = len(self.slots) >= CLEAR_FROM
        full = self.limit is not None and len(self.slots) >= self.limit

        for box in (self.copy_box, self.add_box):
            box.disabled = full
            box.opacity = 0.5 if full else 1.0

        if self.limit is None:

            self.count.value = (tr('pokemon.queued_in_order', '{value0} queued, traded in this order', value0=len(self.slots)) if several

                                else tr('pokemon.add_more_pokemon_in_one_session', 'Queue multiple Pokemon'))

        else:

            self.count.value = (tr('pokemon.of_traded_in_this_order_62513d', '{value0} of {value1}, traded in this order', value0=len(self.slots), value1=self.limit) if several

                                else tr('pokemon.up_to_pokemon_in_one_session_8ad4e5', 'Up to {value0} Pokemon in one session', value0=self.limit))

        if drop.AVAILABLE and not full:

            self.count.value += tr('pokemon.or_drop_files_here_0ae5f0', '; or drop files here')

        self.count.color = t.MUTED



    def _spread(self, at: int, items: list) -> list[tuple[dict, object]]:

        """Places `items` from trade `at` on: an untouched trade is filled, otherwise a new one is inserted,

        up to the session's limit. Redraws the queue."""

        placed = []

        for item in items:

            following = self.slots[at] if at < len(self.slots) else None

            if following is not None and not following["value"].get("species"):

                placed.append((following, item))

            elif self.limit is None or len(self.slots) < self.limit:

                placed.append((self._slot({}, at), item))

            else:

                break

            at += 1

        self._render()

        self._save()

        self.rows.update()

        self.footer.update()

        return placed



    def _more(self, first: dict, paths: list[str]) -> None:

        self._load(self._spread(self.slots.index(first) + 1, paths), len(paths))



    def _append(self, paths: list[str]) -> None:

        """Files dropped on "Add a trade" fill the untouched trades at the end, then new ones."""

        at = len(self.slots)

        while at > 0 and not self.slots[at - 1]["value"].get("species"):

            at -= 1

        self._load(self._spread(at, paths), len(paths))



    def _load(self, placed: list[tuple[dict, str]], dropped: int) -> None:

        for slot, path in placed:

            slot["picker"].load(path)

        if len(placed) < dropped:

            self.count.value = tr('pokemon.did_not_fit_one_session_trades_at_most_5e240f', '{value0} did not fit: one session trades at most {value1}.', value0=dropped - len(placed), value1=self.limit)

            self.count.color = t.AMBER

            self.count.update()



    def _team(self, first: dict, sets: list[dict]) -> str:

        """The rest of a pasted team goes into the trades after `first`."""

        placed = self._spread(self.slots.index(first) + 1, sets)

        for slot, found in placed:

            slot["picker"]._apply_set(found, list(found["notes"]))

        numbers = [self.slots.index(slot) + 1 for slot, _ in placed]

        message = (tr('pokemon.the_paste_holds_pokemon_the_others_went_to_8cb9c6', 'The paste holds {value0} Pokemon; the others went to {value1} {value2}.', value0=len(sets) + 1, value1=tr('pokemon.trade_276446', 'trade') if len(numbers) == 1 else tr('pokemon.trades_4e5f02', 'trades'), value2=', '.join(map(str, numbers))) if numbers else

                   tr('pokemon.the_paste_holds_pokemon_only_the_first_fit_8b4c2e', 'The paste holds {value0} Pokemon; only the first fit.', value0=len(sets) + 1))

        if len(placed) < len(sets):

            message += tr('pokemon.did_not_fit_one_session_trades_at_most_80d9e2', ' {value0} did not fit: one session trades at most {value1}.', value0=len(sets) - len(placed), value1=self.limit)

        return message



    def _save(self) -> None:

        self.on_change([dict(slot["value"]) for slot in self.slots])



    def _changed(self, slot: dict, value: dict) -> None:

        slot["value"] = value

        self._save()



    def _add(self, e) -> None:

        if self.limit is not None and len(self.slots) >= self.limit:

            return

        self._slot({})

        self._render()

        self._save()

        self.control.update()

        self.footer.update()



    def _add_last(self, e) -> None:

        if self.limit is not None and len(self.slots) >= self.limit:
            return

        source = next((slot for slot in reversed(self.slots) if slot["value"].get("species")), None)
        if source is None:
            self._add(e)
            return

        self._duplicate(self.slots[-1], copy.deepcopy(source["value"]))

    def _duplicate(self, slot: dict, value: dict) -> None:

        """A copy of `slot` right after it. A built one is built again with the same choices: the same file

        twice carries one PID, which BDSP refuses once its save holds it."""

        if self.limit is not None and len(self.slots) >= self.limit:

            self.count.value = tr('pokemon.queue_full', 'One session trades at most {value0}.', value0=self.limit)

            self.count.color = t.AMBER

            self.count.update()

            return

        rebuild = bool(value.get("file")) and not value.get("source")

        if rebuild:

            for key in ("file", "summary", "legal", "encounter", "place", "moves", "report", "home_tracker", "gender",

                    "ribbon_names", "ribbons_left_off", "size_note"):

                value.pop(key, None)

        copy = self._slot(value, self.slots.index(slot) + 1)

        self._render()

        self._save()

        self.control.update()

        self.footer.update()

        if rebuild:

            copy["picker"]._build(None)

    def _clear(self) -> None:

        self.slots.clear()

        self._add(None)


    def _remove(self, slot: dict) -> None:

        if len(self.slots) > 1:

            self.slots.remove(slot)

            self._render()

            self._save()

            self.control.update()

            self.footer.update()





STATS = (("hp", tr('pokemon.hp_9449a7', 'HP')), ("atk", tr('pokemon.atk_f231c4', 'Atk')), ("def", tr('pokemon.def_fcc0fc', 'Def')), ("spa", tr('pokemon.spa_099d09', 'SpA')), ("spd", tr('pokemon.spd_08fc8c', 'SpD')), ("spe", tr('pokemon.spe_80f7bc', 'Spe')))





EFFORT = {"evs": tr('pokemon.evs_3f8987', 'EVs'), "avs": tr('pokemon.avs_a495d3', 'AVs'), "gvs": tr('pokemon.effort_levels_9996e7', 'Effort levels')}

GENDERS = (("0", tr('pokemon.male_03f8c1', 'Male')), ("1", tr('pokemon.female_e8cca8', 'Female')))

ANY = "-"

BYTE_MAX = 255     # what an effort value's byte holds, past the games' 252: Allow non-legal sends it

# The two size marks are each other's opposite and follow the scale: Mini only at 0, Jumbo only at 255.

SIZE_RIBBONS = {"RibbonMarkMini": 0, "RibbonMarkJumbo": 255}

# The species whose build in each game only lands legal with Size left to PKHeX, which fixes it at the

# middle of the scale (128): an explicit Size is refused at both 0 and 255 while the plain build is legal.

# Read from PKHeX itself, trying every species at 0 / 255 against the plain build and keeping both refused.

LOCKED_SIZE = {

    "sv": frozenset({

        144, 145, 146, 150, 151, 243, 244, 245, 249, 250, 380, 381, 382, 383, 384, 386, 483, 484, 491, 638,

        639, 640, 643, 644, 646, 647, 648, 791, 792, 800, 891, 892, 893, 896, 897, 901, 1001, 1002, 1003, 1004,

        1007, 1008, 1009, 1010, 1014, 1015, 1016, 1017, 1020, 1021, 1022, 1023, 1024, 1025,

    }),

    "za": frozenset({

        150, 380, 381, 382, 383, 384, 485, 491, 638, 639, 640, 647, 648, 649, 716, 717, 718, 719, 720, 721,

        801, 802, 807, 808, 809,

    }),

    "swsh": frozenset({

        132, 150, 243, 244, 245, 249, 250, 381, 382, 383, 384, 480, 481, 482, 485, 487, 488, 638, 639, 640,

        641, 642, 643, 644, 645, 646, 647, 716, 717, 718, 785, 786, 787, 788, 793, 794, 795, 796, 797, 798,

        799, 800, 805, 806,

    }),

    "bdsp": frozenset({481, 488, 490}),

    "pla": frozenset({

        480, 481, 482, 483, 484, 485, 487, 488, 490, 491, 492, 493, 641, 642, 645, 905,

    }),

}





def size_is_locked(game: str, species: int, form: int) -> bool:

    """Whether the species is caught at the middle of the scale (128), the only legal value for it.

    Every legendary or mythical is (LEGENDARY_SPECIES); LOCKED_SIZE adds the few others PKHeX fixes
    in one game, and Z-A's Eternal Flower Floette is the one form that is: its other forms and the
    starters take any value. This is not lifted by Allow non-legal: the scale stays legal and locked."""

    return (species in LEGENDARY_SPECIES

            or species in LOCKED_SIZE.get(game, ())

            or (game == "za" and species == 670 and form == 5))



OPPOSITE_RIBBON = {"RibbonMarkMini": "RibbonMarkJumbo", "RibbonMarkJumbo": "RibbonMarkMini"}

# Alcremie's sweets, its form argument 0 to 6 (services/pkhex Wish.Sweets).

SWEETS = (tr('pokemon.sweet_strawberry', 'Strawberry'), tr('pokemon.sweet_berry', 'Berry'), tr('pokemon.sweet_love', 'Love'),

          tr('pokemon.sweet_star', 'Star'), tr('pokemon.sweet_clover', 'Clover'), tr('pokemon.sweet_flower', 'Flower'),

          tr('pokemon.sweet_ribbon', 'Ribbon'))

# PKHeX's GameVersion names, as an encounter lists them.

VERSION_NAMES = {"FR": "FireRed", "LG": "LeafGreen", "E": "Emerald", "R": "Ruby", "S": "Sapphire",

                 "GP": "Let's Go Pikachu", "GE": "Let's Go Eevee", "SW": "Sword", "SH": "Shield",

                 "BD": "Brilliant Diamond", "SP": "Shining Pearl", "PLA": "Legends Arceus", "SL": "Scarlet",

                 "VL": "Violet", "ZA": "Legends Z-A"}





def enumerate_names(names) -> list[tuple[str, str]]:

    return [(str(n), name) for n, name in enumerate(names)]





def encounter_label(found: dict, versions: bool) -> str:

    """One encounters() group as a line: where, what kind, its levels and what sets it apart."""

    # A game tag inside the kind ("(SW)", "(SL)") is left out: the version goes after the level, once,

    # as it always did. A card's own tag ("(WC9)") stays with the gift's words.

    kind_source = re.sub(r"\s*\(([A-Z0-9]{1,5})\)",

                         lambda m: "" if game_tag(m.group(1)) else m.group(0), found["kind"]).strip()

    kind = encounter_name(kind_source)

    low, high = found["level_min"], found["level_max"]

    parts = [translate(found["place"]), kind, tr('pokemon.encounter_level', 'Lv {value0}', value0=low if low == high else f"{low}-{high}")]

    if versions and found["version"] in VERSION_NAMES:

        parts.append(translate(VERSION_NAMES[found["version"]]))

    if found["species"]:

        parts.append(tr('pokemon.encounter_as', 'as {value0}', value0=found["species"]))

    if not found["shiny"]:

        parts.append(tr('pokemon.encounter_never_shiny', 'never shiny'))

    # PKHeX reproduces a card only from the card itself (its Fateful Encounter and fixed stats); the

    # builder cannot, so a gift that shows here is made on the Mystery Gift page and queued for trade.

    if found["kind"].startswith(("Event Gift", "Mystery Gift", "Gift Encounter", "PCJP Gift", "PCNY Gift")):

        parts.append(tr('pokemon.encounter_make_on_mystery_gift',

                        'made from the card as it is'))

    return " · ".join(p for p in parts if p)





class RibbonPanel:

    """The ribbons a Pokemon can wear, the last section of its More options (docs/gui.md, Ribbons). Before a build

    the list is read from a throwaway record and a tap only marks the ribbon for the build; on a built record a tap

    puts it on or takes it off and keeps the changed record as a new file."""



    def __init__(self, picker: 'PokemonPicker'):

        self.picker = picker

        self.open = False      # read only while More options is open

        self.loaded_for = None

        self.token = 0

        self.busy = False   # a tap waits for the last one's record

        self.queued: dict = {}   # ribbon values tapped while a record is being kept

        self.queue_lock = threading.Lock()

        self.shown: list[dict] = []

        self.marks: set[str] = set()   # the random-mark ids of the last list, for 蛋生's pick cleanup

        self.error = ""                # the last edit's refusal; the chips stay editable under it

        self.title = t.text(tr('pokemon.ribbons', 'Ribbons'), 11, t.MUTED)

        self.wear_all = t.pill_button(tr('pokemon.ribbons_wear_all_d3a1f0', 'All'), self._wear_all,

                                      tr('pokemon.ribbons_wear_all_tip_6b2c11', 'Wear every ribbon PKHeX allows on this Pokemon'))

        self.clear_all = t.pill_button(tr('pokemon.ribbons_clear_all_e4d7a2', 'Clear'), self._clear_all,

                                       tr('pokemon.ribbons_clear_all_tip_9f3b84', 'Take every ribbon off'))

        head = ft.Row([self.title, ft.Container(expand=True), self.wear_all, self.clear_all], spacing=6,

                      vertical_alignment=ft.CrossAxisAlignment.CENTER)

        self.body = ft.Row([], spacing=6, run_spacing=6, wrap=True)

        self.error_text = t.text("", 12, t.RED, selectable=True, visible=False)

        self.control = ft.Column([head, self.error_text, self.body], spacing=6, visible=False)



    def redraw(self) -> None:

        """The chips again after the picks changed outside the panel."""

        if self.shown:

            self._show(self.shown, "")



    def name(self, ribbon: str) -> str:

        return next((r["name"] for r in self.shown if r["id"] == ribbon), None) or ribbon_label(ribbon)



    def picks(self) -> dict:

        return self.picker.options.chosen.get("ribbons") or {}



    def refresh(self) -> None:

        """Follows the picker: hidden with no species, reloaded when the record or the species changed."""

        if getattr(self.picker, "raid", False) or getattr(self.picker, "game", "") == "za":    # no ribbons in Z-A

            self.control.visible = False

            return

        self.control.visible = bool(self.picker.value.get("file") or self.picker.value.get("species"))

        if self.key() != self.loaded_for:

            self.loaded_for = None

            if self.open and self.control.visible:

                self._load()



    def key(self) -> tuple:

        """What the list was read under: the record, or before a build the species and form; Allow non-legal widens it."""

        value = self.picker.value

        record = value.get("file") or ("preview", value.get("species"), self.picker.options.chosen.get("form"))

        return record, SERVICE.allow_illegal



    def show(self, open: bool) -> None:

        """More options opened or closed."""

        self.open = open

        self.refresh()



    def egg_changed(self, egg: bool) -> None:

        """蛋生 takes no random (先天) mark: one already worn or picked comes off, and the list drops the rest.

        The size marks stay: a hatch can earn them from its scale."""

        self.loaded_for = None

        if egg:

            self._forget_random_picks()

            self._drop_random_marks()

        else:

            self.refresh()

            if self.open and self.control.visible:

                self._load()



    def _forget_random_picks(self) -> None:

        """The picks a build re-applies: a random mark among them would come back on an egg build."""

        options = self.picker.options

        picks = options.chosen.get("ribbons")

        if not picks:

            return

        marks = getattr(self, "marks", set())

        kept = {name: value for name, value in picks.items() if name not in marks}

        if kept:

            options.chosen["ribbons"] = kept

        else:

            options.chosen.pop("ribbons", None)

        options.relabel()

        self.redraw()



    def _drop_random_marks(self) -> None:

        """A random mark the player tapped while 蛋生 was off is taken off once it goes on: a hatch

        rolls none."""

        path = self.picker.value.get("file")

        if not path:

            return

        picker, app = self.picker, self.picker.app

        self.busy = True



        def work():

            try:

                worn = [r["id"] for r in SERVICE.ribbons(picker.game, path)

                        if r.get("random_mark") and r["value"]]

                if worn:

                    info = SERVICE.check(picker.game, path, {"ribbons": {name: 0 for name in worn}})

                    picker.value.update(file=SERVICE.keep(picker.game, info), summary=builder.summary(info),

                                        legal=info["legal"], report="" if info["legal"] else info["report"])

                    picker.on_change(dict(picker.value))

            except Exception:     # the record went away: nothing to take off

                pass



            def done():

                self.busy = False

                picker._show_result()

                picker.control.update()

                if self.open and picker.value.get("file"):

                    self._load()

            app.ui(done)

        threading.Thread(target=work, daemon=True).start()



    def _load(self, quiet: bool = False, error: str = "") -> None:

        picker = self.picker

        path, species = picker.value.get("file"), int(picker.value.get("species") or 0)

        self.loaded_for = self.key()

        self.token += 1

        token = self.token

        if not quiet:

            self.body.controls = reloading(self.body.controls, skeleton_chips(label=tr('pokemon.reading_ribbons', 'Reading ribbons')))

        game, app = picker.game, picker.app

        # The picks go into the throwaway build too, so a ribbon a pick makes illegal (the other size

        # mark, a second random mark) reads legal 0 and drops out of the list.

        options = dict(picker.options.chosen)



        def work():

            try:

                if path:

                    found = SERVICE.ribbons(game, path)

                else:

                    found = preview_ribbons(game, species, picker.owner(), options, VERSIONS.get(picker.version, ""))

                fetch_error = ""

            except Exception as exc:

                found, fetch_error = [], error_message(exc)

            app.ui(lambda: token == self.token and self._show(found, error or fetch_error))

        threading.Thread(target=work, daemon=True).start()



    def _show(self, ribbons: list[dict], error: str) -> None:

        self.error = error

        self.shown = ribbons

        self.marks = {r["id"] for r in ribbons if r.get("random_mark")}

        built = bool(self.picker.value.get("file"))

        picks = self.picks()

        # What the Pokemon already wears comes first, so its own ribbons are never buried under the rest.

        ribbons = sorted(ribbons, key=lambda r: 0 if self._on(r, built, picks) else 1)

        self.shown = ribbons

        worn = sum(1 for r in ribbons if self._on(r, built, picks))

        self.title.value = tr('pokemon.ribbons', 'Ribbons') + (

            " · " + tr('pokemon.ribbons_worn', '{value0} worn', value0=worn) if worn else "")

        # Clear and All stay on screen through an error: taking ribbons off is how an illegal record is repaired.

        self.wear_all.visible = self.clear_all.visible = True

        self.error_text.value = error

        self.error_text.visible = bool(error)

        if ribbons:

            self.body.controls = [self._chip(r, built, picks) for r in self._offered(ribbons, built, picks)]

        elif error:

            self.body.controls = []

        else:

            self.body.controls = [t.text(tr('pokemon.no_legal_ribbons', 'PKHeX allows no ribbon on this Pokemon.'),

                                         12, t.MUTED)]

        try:

            self.control.update()

        except RuntimeError:    # the picker left the page

            pass



    def _offered(self, ribbons: list[dict], built: bool, picks: dict) -> list[dict]:

        """The one-of random marks (weather, time, personality) are one per record and none on an egg: an egg

        hides them (the size marks stay -- a hatch can earn one), and once one is on -- worn or among the

        picks -- the rest are gone, since PKHeX allows one."""

        egg = bool((self.picker.value.get("options") or {}).get("egg"))

        random = [r for r in ribbons if r.get("random_mark")]

        if not random:

            return ribbons

        if egg:

            return [r for r in ribbons if not r.get("random_mark")]

        if SERVICE.allow_illegal:

            # With non-legal builds enabled every innate mark can be picked at once; PKHeX's one-of check is

            # skipped for these builds by the panel, so keep the whole set reachable.

            return ribbons

        chosen = next((r for r in random if self._on(r, built, picks)), None)

        if chosen is None:

            return ribbons

        return [r for r in ribbons if not r.get("random_mark") or r is chosen]



    @staticmethod

    def _on(ribbon: dict, built: bool, picks: dict) -> bool:

        # Before a build the record is a stand-in: only the encounter's own ribbons and the player's picks count.

        return ribbon["value"] > 0 if built else bool(ribbon["fixed"] and ribbon["value"]) or ribbon["id"] in picks



    def _chip(self, ribbon: dict, built: bool, picks: dict) -> ft.Control:

        on = self._on(ribbon, built, picks)

        # Not worn is not illegal: a ribbon PKHeX refuses is no longer listed at all, so a red name

        # only made the rest look wrong.

        tip = ribbon["name"] + ("" if not ribbon["fixed"] else " · " + tr('pokemon.ribbon_fixed', 'its encounter gives it'))

        return ft.Container(ft.Row([

            Icon(self.picker.app, ribbon["icon"], ribbon["icon_set"], size=20).control,

            t.text(ribbon["name"], 12, t.TEXT if on else t.SOFT, weight=ft.FontWeight.W_500),

        ], spacing=6, tight=True, vertical_alignment=ft.CrossAxisAlignment.CENTER),

            padding=ft.Padding(6, 3, 10, 3), border_radius=999, tooltip=tip,

            bgcolor=ft.Colors.with_opacity(0.18, t.BLUE) if on else ft.Colors.with_opacity(0.06, "#FFFFFF"),

            border=ft.Border.all(1, t.BLUE if on else ft.Colors.TRANSPARENT),

            on_click=None if ribbon["fixed"] else lambda e: self._flip(ribbon))



    def _pick(self, ribbon: dict, value: int) -> None:

        chosen = self.picker.options.chosen

        picks = chosen.setdefault("ribbons", {})

        if value:

            picks[ribbon["id"]] = value

            other = OPPOSITE_RIBBON.get(ribbon["id"])

            if other:     # the two size marks are exclusive: one is 0, the other 255

                picks.pop(other, None)

        else:

            picks.pop(ribbon["id"], None)

        chosen["ribbons"] = picks      # empty is a decision too: build without any

        self.picker.options.relabel()



    def _flip(self, ribbon: dict) -> None:

        picker, path = self.picker, self.picker.value.get("file")

        on = self._on(ribbon, bool(path), self.picks())

        value = 0 if on else (ribbon["legal"] or ribbon["top"])

        if not path and not on and ribbon["id"] in SIZE_RIBBONS:

            # Picking a size mark writes its scale into the form: Mini 0, Jumbo 255, the other dropped.

            picker.options.set_size(SIZE_RIBBONS[ribbon["id"]])

        self._apply({ribbon["id"]: value})



    def _wear_all(self, _e=None) -> None:

        """Every ribbon PKHeX allows on this Pokemon, in one press. An egg keeps its size marks (its scale

        earns them) but gets no random (先天) mark."""

        egg = bool((self.picker.value.get("options") or {}).get("egg"))

        # Only ribbons the player earned: a record's fixed ones (an event's own) and the random (先天) marks

        # are not put on wholesale, or the record turns illegal with no way back.

        if SERVICE.allow_illegal and not egg:

            # Allow non-legal builds: include every innate (random) mark the list offers too.

            self._apply({r["id"]: (r["legal"] or r["top"]) for r in self.shown

                         if not r.get("fixed") and (r["legal"] or r.get("random_mark"))})

        else:

            self._apply({r["id"]: r["legal"] for r in self.shown

                         if r["legal"] and not r.get("fixed") and not r.get("random_mark")})



    def _clear_all(self, _e=None) -> None:

        """Every ribbon off, in one press, even a fixed one (an event's own): Clear empties every chip on

        screen, so an illegal record can be repaired from the panel. The decision stands for the next build

        too, even when the list had not been read and nothing was taken off."""

        built = bool(self.picker.value.get("file"))

        picked = self.picks()

        self._apply({r["id"]: 0 for r in self.shown if self._on(r, built, picked)})

        self.picker.options.chosen["ribbons"] = {}

        self.picker.options.relabel()

        self.picker.on_change(dict(self.picker.value))



    def _apply(self, values: dict) -> None:

        """Sets ribbons together: on the next build, or on the built record as one new file."""

        values = pair_contest_ribbons(values)

        if not values:

            return

        picker, path = self.picker, self.picker.value.get("file")

        if not path:

            chosen = picker.options.chosen

            picks = dict(chosen.get("ribbons") or {})

            for ribbon, value in values.items():

                if value:

                    picks[ribbon] = value

                    other = OPPOSITE_RIBBON.get(ribbon)

                    if other:

                        picks.pop(other, None)

                else:

                    picks.pop(ribbon, None)

            chosen["ribbons"] = picks      # empty is a decision too: build without any

            picker.options.relabel()

            picker.on_change(dict(picker.value))

            self._show(self.shown, "")

            self._load(quiet=True)     # keep the chips on screen while the legal list refreshes

            return

        # Show the new chip state at once. Keeping the record and refreshing the legal
        # ribbon list happen in the background; clicks during that wait are queued and
        # applied in order instead of being dropped.
        for ribbon in self.shown:
            if ribbon["id"] in values:
                ribbon["value"] = values[ribbon["id"]]
        self._show(self.shown, "")
        with self.queue_lock:
            self.queued.update(values)
        self._pump_ribbons()

    def _pump_ribbons(self) -> None:
        """Apply queued built-record ribbon changes one batch at a time."""
        with self.queue_lock:
            if self.busy or not self.queued:
                return
            batch = dict(self.queued)
            self.queued.clear()
        picker = self.picker
        path = picker.value.get("file")
        if not path:
            return
        self.busy = True

        def work():
            file = path
            info = None
            error = ""
            found = None
            pending = batch
            try:
                while True:
                    info = SERVICE.check(picker.game, file, {"ribbons": pending})
                    if not info["legal"] and not SERVICE.allow_illegal and any(pending.values()):
                        # Taking ribbons off is always allowed: an illegal record can be cleared until legal again.
                        raise builder.BuilderError(info.get("problems") or info["report"])
                    chosen = picker.options.chosen
                    picks = dict(chosen.get("ribbons") or {})
                    for ribbon, value in pending.items():
                        if value:
                            picks[ribbon] = value
                            other = OPPOSITE_RIBBON.get(ribbon)
                            if other:
                                picks.pop(other, None)
                        else:
                            picks.pop(ribbon, None)
                    if picks:
                        chosen["ribbons"] = picks
                    else:
                        chosen.pop("ribbons", None)
                    file = SERVICE.keep(picker.game, info)
                    picker.value.update(file=file, summary=builder.summary(info), legal=info["legal"],
                                        report="" if info["legal"] else info["report"],
                                        ribbon_names=[r["name"] for r in self.shown if r["value"]])
                    picker.options.relabel()
                    picker.on_change(dict(picker.value))
                    with self.queue_lock:
                        if self.queued:
                            pending = dict(self.queued)
                            self.queued.clear()
                            continue
                    break
                found = SERVICE.ribbons(picker.game, file)
                if info is not None:
                    picker.value.update(file=file, summary=builder.summary(info), legal=info["legal"],
                                        report="" if info["legal"] else info["report"],
                                        ribbon_names=[r["name"] for r in found if r["value"]])
                    picker.on_change(dict(picker.value))
            except Exception as exc:
                error = error_message(exc)
            finished_file = file

            def finished():
                self.busy = False
                with self.queue_lock:
                    more = bool(self.queued)
                if error:
                    with self.queue_lock:
                        self.queued.clear()
                    self.loaded_for = self.key()
                    picker._show_result()
                    # Keep the chips and the Clear / All buttons: the refusal is shown above them and the list
                    # is read again from the record that was kept, so a failed edit can still be undone by hand.
                    self._load(quiet=True, error=error)
                    picker.control.update()
                    return
                picker.value["file"] = finished_file
                self.loaded_for = self.key()   # the fresh list is shown below; do not fetch it twice
                picker._show_result()
                if not more:
                    self._show(found or [], "")
                picker.control.update()
                if more:
                    self._pump_ribbons()

            picker.app.ui(finished)

        threading.Thread(target=work, daemon=True).start()





def preview_ribbons(game: str, species: int, owner: dict, options: dict, version: str) -> list[dict]:

    """The ribbons a build of `species` with `options` can wear, read from a throwaway record."""

    info = SERVICE.make(game, species, owner, 0, False, "", version, options)

    try:

        return SERVICE.ribbons(game, info["file"])

    finally:

        Path(info["file"]).unlink(missing_ok=True)





def ribbon_label(ribbon: str) -> str:

    """A ribbon id as the player reads it, RibbonBestFriends as Best Friends."""

    name = re.sub(r"^Ribbon(CountG3)?", "", ribbon)

    return re.sub(r"(?<=[a-z])(?=[A-Z0-9])", " ", name) or ribbon





def worn_names(game: str, path: str) -> list[str]:

    """The ribbons the record at `path` wears, for its summary; none when the helper cannot list them."""

    try:

        return [r["name"] for r in SERVICE.ribbons(game, path) if r["value"]]

    except Exception:   # a summary line is not worth failing a build or a load over

        return []





def pair_contest_ribbons(picks: dict) -> dict:
    """PKHeX lets the Contest Star ribbon on only alongside all five Master Ribbons; adding the
    collection without the Toughness one is fine, but all five without Contest Star is refused."""

    masters = {"RibbonMasterCoolness", "RibbonMasterBeauty", "RibbonMasterCuteness",
               "RibbonMasterCleverness", "RibbonMasterToughness"}
    picks = dict(picks)
    if all(picks.get(ribbon) for ribbon in masters):
        picks.setdefault("RibbonContestStar", 1)
    else:
        picks.pop("RibbonContestStar", None)
    return picks


def wear_ribbons(game: str, info: dict, picks: dict) -> tuple[dict, list[str]]:

    """Puts `picks` ({id: count}) on a fresh build: all at once, or one at a time when PKHeX refuses the set.

    Returns the kept record and the ids left off."""

    picks = pair_contest_ribbons(picks)

    worn = SERVICE.check(game, info["file"], {"ribbons": picks})

    if worn["legal"] or SERVICE.allow_illegal:

        return {**info, **worn, "file": SERVICE.keep(game, worn)}, []

    kept, dropped = {}, []

    for ribbon, count in picks.items():

        if SERVICE.check(game, info["file"], {"ribbons": {**kept, ribbon: count}})["legal"]:

            kept[ribbon] = count

        else:

            dropped.append(ribbon)

    if kept:

        worn = SERVICE.check(game, info["file"], {"ribbons": kept})

        info = {**info, **worn, "file": SERVICE.keep(game, worn)}

    return info, dropped





FETCH_LOCK = threading.Lock()

LOADING_OPTIONS = tr('pokemon.loading_options_86dc28', 'Loading options')

# Each part OfferOptions._form returns, as skeleton rows of fields: encounter, the choices, the moves, a gap,

# IVs, effort and the footer.

FORM_SHAPE = ((1,), (3, 3), (2, 2), (), (6,), (6,), ())

FRLG_POKE_BALL = 4





class OfferOptions:

    """Nature, ability, gender, held item, ball, friendship, Alpha, IVs and effort for the built Pokemon, folded under the

    form.



    The choices offered are the ones PKHeX permits for the species (services/pkhex Options); the build is

    still checked for legality as a whole."""



    def __init__(self, picker: 'PokemonPicker'):

        self.picker = picker

        self.chosen: dict = picker.value.setdefault("options", {})

        self.defaults_applied = False   # friendship 255 for a fresh build, once

        self.choices: dict[str, ft.Dropdown] = {}   # the dropdowns on screen, by choice key

        self.icon_sets: dict[str, object] = {}     # their icon setters, for a value changed here

        self.fixed_ball = None

        self.six_ok: dict[tuple[int, int], bool] = {}   # (species, form) -> 6V possible (can_six)

        self.open = False

        self.loaded_for = None

        self.total = None    # the game's cap on all six effort values together, once the options are read

        self.moves_box: ft.Control | None = None

        self.effort_box: ft.Control | None = None

        self.found = None    # what the options were last drawn from

        self.lazy: list[ft.Dropdown] = []

        self.fields: dict[str, dict[str, ft.TextField]] = {}   # the number fields Max fills, by group then stat

        self.body = ft.Column([], spacing=10, visible=False)

        self.chevron = t.pixel_icon("chevron-right", color=t.FAINT)

        self.label = t.text("", 12, t.MUTED)

        self.clear = t.link_button(tr('pokemon.clear_83b12c', 'Clear'), self._clear)

        self.head = ft.Row([self.chevron, t.text(tr('pokemon.more_options_bc79cd', 'More options'), 13, t.TEXT, weight=ft.FontWeight.W_600),

                            ft.Container(self.label, expand=True), self.clear], spacing=8,

                           vertical_alignment=ft.CrossAxisAlignment.CENTER)

        header = ft.Container(self.head,

                              padding=ft.Padding(2, 4, 2, 4), border_radius=8, on_click=self._toggle)

        self.extra = ft.Container(visible=False, padding=ft.Padding(0, 4, 0, 0))   # the picker's ribbons

        # Open, the options end with room before the card's buttons: they are not part of the options.

        self.tail = ft.Container(height=10, visible=False)

        self.control = ft.Column([header, self.body, self.extra, self.tail], spacing=8)

        self._label()



    def relabel(self) -> None:

        self._label()

        try:

            self.head.update()

        except RuntimeError:    # not on the page yet

            pass



    def _label(self) -> None:

        # The form and sweet show beside the species.

        count = sum(1 for k, v in self.chosen.items()

                    if k not in ("form", "sweet") and (v if isinstance(v, dict) else v is not None))

        self.label.value = tr('pokemon.set_f4c8f3', '{value0} set', value0=count) if count else ""

        self.clear.visible = bool(count)



    def _toggle(self, e) -> None:

        self._show(not self.open)

        self.control.update()



    def _show(self, open: bool) -> None:

        self.open = open

        self.chevron.src = f"icons/chevron-{'down' if self.open else 'right'}.svg"

        self.body.visible = self.extra.visible = self.tail.visible = self.open

        self.picker.ribbons.show(self.open)

        if self.open:

            self._load()



    def reveal(self) -> None:

        """Opens the options on what an import chose."""

        self.loaded_for = None

        self._show(True)

        self._label()



    def species_changed(self) -> None:

        self.loaded_for = None

        self._probe_egg()   # the switch sits outside the fold and follows the species too

        if self.open:

            self._load()

            self.control.update()

        elif int(self.picker.value.get("species") or 0):

            # Read ahead while the panel is shut: the helper's checks take seconds on a slow computer.

            try:

                ask = self._ask(int(self.picker.value["species"]), int(self.chosen.get("form") or 0))

            except AttributeError:    # a picker still being built has no game or trainer yet

                return

            threading.Thread(target=lambda: self._fetch(*ask), daemon=True).start()



    def _ask(self, species: int, form: int) -> tuple:

        return self.picker.game, species, form, self.picker.owner(), VERSIONS.get(self.picker.version, "")



    def _level(self) -> int:

        raw = str(self.picker.value.get("level") or "").strip()

        return int(raw) if raw.isdigit() else 0



    def _probe_egg(self) -> None:

        """Ask the helper whether an egg-born build exists at this level: 蛋生 is hidden for a species that

        cannot hatch or one PKHeX refuses from an egg."""

        species = int(self.picker.value.get("species") or 0)

        app = getattr(self.picker, "app", None)

        if not species or app is None or getattr(self.picker, "egg", None) is None:

            return

        if getattr(self.picker, "eggless", False):

            return

        form, level = int(self.chosen.get("form") or 0), self._level()



        def work():

            try:

                possible = SERVICE.can_egg(self.picker.game, species, self.picker.owner(),

                                           VERSIONS.get(self.picker.version, ""), form, level)

            except Exception:     # an older helper without can_egg, or no service at all

                return



            def show():

                if int(self.picker.value.get("species") or 0) == species and self._level() == level:

                    self._set_egg(possible)

            app.ui(show)

        threading.Thread(target=work, daemon=True).start()



    def _set_egg(self, possible: bool) -> None:

        """蛋生 shown only when an egg-born build exists; hidden, the switch goes back off."""

        row = getattr(self.picker, "egg_row", None)

        if row is None:

            return

        row.visible = possible

        if not possible:

            self.chosen.pop("egg", None)

            self.picker.egg.value = False

            self.egg_changed(False)

        try:

            row.update()

        except RuntimeError:    # the picker left the page

            pass



    def _egg_ball_locked(self, egg: bool | None = None) -> bool:

        """A legal FireRed/LeafGreen egg is always built in a Poke Ball."""

        game = getattr(self.picker, "game", "")

        egg = bool(self.chosen.get("egg")) if egg is None else egg

        return (game == "frlg" and not getattr(self.picker, "raid", False) and egg

                and not getattr(SERVICE, "allow_illegal", False))



    def egg_changed(self, egg: bool) -> None:

        """Keep the ball locked to Poke Ball while a legal FRLG egg build is selected."""

        if getattr(self.picker, "game", "") != "frlg":

            return

        locked = self._egg_ball_locked(egg)

        if locked:

            self.chosen["ball"] = FRLG_POKE_BALL

        box = self.choices.get("ball")

        if box is not None:

            if locked:

                box.value = str(FRLG_POKE_BALL)

                icon = self.icon_sets.get("ball")

                if icon is not None:

                    icon(str(FRLG_POKE_BALL))

            box.disabled = locked or self.fixed_ball is not None

            try:

                box.update()

            except RuntimeError:

                pass

        self._label()

        try:

            self.head.update()

        except RuntimeError:

            pass



    @staticmethod

    def _fetch(game: str, species: int, form: int, owner: dict, version: str) -> dict:

        """What the form is drawn from; the service caches it, and the lock stops a read-ahead and a click asking

        the helper twice."""

        with FETCH_LOCK:

            found = dict(SERVICE.options(game, species, owner, version, form))

            found["encounters"] = SERVICE.encounters(game, species, owner, version, form)

            names = SERVICE.names(game, "moves")

            if learnable := found.get("learnable"):

                allowed = {int(move) for move in learnable}    # only what this species can learn here

                names = [name for name in names if int(name["id"]) in allowed]

            found["move_names"] = names

            return found



    def _load(self) -> None:

        species = int(self.picker.value.get("species") or 0)

        if not species:

            self.body.controls = [notice(tr('pokemon.pick_a_species_first_48ebb5', 'Pick a species first.'), t.MUTED)]

            return

        target = (species, int(self.chosen.get("form") or 0), SERVICE.allow_illegal)

        if self.loaded_for == target:

            return

        shown, self.loaded_for = self.loaded_for, target

        placeholder = skeleton(sum(FORM_SHAPE, ()), label=LOADING_OPTIONS)

        # Another species' form is not this one's: it gives way to the skeleton. The same species reloading

        # (Allow non-legal changed) keeps its form on screen.

        same = shown is not None and shown[:2] == target[:2]

        self.body.controls = reloading(self.body.controls, placeholder) if same else [placeholder]

        app = self.picker.app



        def work():

            try:

                found, error = self._fetch(*self._ask(species, target[1])), ""

            except Exception as exc:

                found, error = None, error_message(exc)



            def show():

                if self.loaded_for != target:

                    return

                self.found = found

                self._label()

                if error:

                    draw_in_steps(app, self.body, [notice(error, t.RED)], None)

                    self.control.update()

                    return

                # From its skeleton the form is drawn two parts a frame; over a shown form (a reload) at once.

                # Then the long lists fill one box a frame.

                waiting = bool(self.body.controls) and getattr(self.body.controls[0], "data", None) == WAITING

                form = self._form(found)

                boxes = [c for c in self.lazy if hasattr(c, "every")]     # this form's, set by _form

                fill = lambda: one_per_frame(app, [  # noqa: E731

                    lambda box=box: t.fill(box) if self.loaded_for == target else None for box in boxes])

                draw_in_steps(app, self.body, form, 2 if waiting else None, first=0, done=fill,

                              filler=lambda rest: [skeleton(sum(FORM_SHAPE[-rest:], ()), label=LOADING_OPTIONS)])

                self.control.update()

                self._probe_egg()   # 蛋生 only when an egg build of this species actually exists

            # A frame after the click: the skeleton reaches the window before the form is built.

            after_frame(app, show)

        threading.Thread(target=work, daemon=True).start()



    def _default_friendship(self) -> None:

        """Fresh builds start at friendship 255; a file or import keeps its own."""

        if self.picker.value.get("file") or self.picker.value.get("source"):

            return

        if self.chosen.get("friendship") in (None, ""):

            self.chosen["friendship"] = 255

    def _fixed_ot(self, encounters: list[dict] | None = None) -> bool:
        """Whether the build's original trainer is fixed (an event gift or trade, not the player)."""
        if encounters is None:
            species = int(self.picker.value.get("species") or 0)
            if not species:
                return False
            try:
                encounters = SERVICE.encounters(
                    self.picker.game, species, self.picker.owner(),
                    VERSIONS.get(getattr(self.picker, "version", ""), ""),
                    int(self.chosen.get("form") or 0))
            except Exception:
                return False
        if not encounters:
            return False
        chosen = self.chosen.get("encounter")
        if chosen:
            found = next((n for n in encounters if n.get("key") == chosen), None)
            return bool(found and found.get("fixed_ot"))
        return all(n.get("fixed_ot") for n in encounters)

    def _sync_friendship(self, encounters: list[dict] | None = None) -> None:
        fixed = self._fixed_ot(encounters)
        self.fixed_ot = fixed
        if (not self.picker.value.get("file") and not self.picker.value.get("source")
                and self.chosen.get("friendship") in (None, "")):
            self.chosen["friendship"] = 255
        cell = getattr(self, "friendship_cell", None)
        if cell is not None:
            cell.visible = True
            try:
                cell.update()
            except Exception:
                pass
        label = getattr(self, "friendship_label", None)
        if label is not None:
            label.value = (tr('pokemon.handler_friendship', 'Handler friendship') if fixed
                           else tr('pokemon.friendship', 'Friendship'))
            try:
                label.update()
            except Exception:
                pass
        box = (getattr(self, "fields", None) or {}).get("friendship", {}).get("friendship")
        if box is not None:
            value = self.chosen.get("friendship")
            box.value = "" if value in (None, "") else str(value)
            try:
                box.update()
            except Exception:
                pass


    def _result_fixed_encounter(self, info: dict) -> dict | None:
        """The encounter the helper actually picked, when it fixes the ball (e.g. a Cherish Ball gift)."""
        canonical = info.get("canonical", info)
        kind = str(canonical.get("encounter") or "")
        place = str(info.get("encounter_place") or canonical.get("encounter_place") or "")
        if not kind:
            return None
        for encounter in (self.found or {}).get("encounters") or []:
            if (encounter.get("kind") == kind and str(encounter.get("place") or "") == place
                    and encounter.get("fixed_ball") is not None):
                return encounter
        return None


    def _show_result_encounter(self, found: dict) -> None:
        """Select the encounter that built the result so its fixed choices (ball, gender, size) stay locked."""
        self.chosen["encounter"] = found["key"]
        if found.get("fixed_ball") is not None:
            self.chosen["ball"] = int(found["fixed_ball"])
        self._fit_encounter(found)
        self._sync_friendship((self.found or {}).get("encounters") or [])
        self.loaded_for = None
        self._load()


    def _form(self, found: dict) -> list[ft.Control]:

        self.fields = {}

        self.lazy = []     # the dropdowns show() fills after the form

        self.choices = {}  # the dropdowns on screen, by choice key

        self.icon_sets = {}

        self.fixed_ball = None

        # A fresh build starts at friendship 255 and, in Sword/Shield, Dynamax level 10; a file or an import

        # keeps its own.

        raid = getattr(self.picker, "raid", False)

        fixed_ot = self._fixed_ot(found.get("encounters") or [])
        self.fixed_ot = fixed_ot

        if not self.defaults_applied and not self.picker.value.get("file") and not self.picker.value.get("source"):

            self.defaults_applied = True

            # Every fresh build starts at the top of the friendship scale, raids included.

            # A fixed original trainer keeps its own friendship; the value applies to the handler.

            if self.chosen.get("friendship") in (None, ""):

                self.chosen["friendship"] = 255

            if found.get("dynamax"):

                self.chosen.setdefault("dynamax_level", 10)

            # Settings -> Default markings (pokeldn_mod/markings_ext.py): every shape blue or red, or the

            # player's own pattern (3).

            settings = getattr(getattr(self.picker, "app", None), "settings", None)

            default_marks = int(getattr(settings, "default_markings", 0) or 0)

            if default_marks and found.get("markings") and not raid:

                count = int(found["markings"].get("count") or 6)

                if default_marks == 3:

                    pattern = list(getattr(settings, "custom_markings", []) or [])

                    pattern += [0] * (count - len(pattern))

                    self.chosen.setdefault("markings", pattern[:count])

                else:

                    self.chosen.setdefault("markings", [default_marks] * count)

        if raid:              # nor one kept from a record this picker showed before

            for key in ("markings", "ribbons"):

                self.chosen.pop(key, None)

        # Friendship opens at the top of the scale for every build; a fixed-OT gift uses the

        # handler's friendship instead of the card's original trainer friendship.

        if self.chosen.get("friendship") in (None, ""):

            self.chosen["friendship"] = 255

        # Sword/Shield's Dynamax level fills in at 10 whenever the form has none — a built record kept

        # from an earlier build (a file) carries no Dynamax level either.

        if not raid and found.get("dynamax") and self.chosen.get("dynamax_level") in (None, ""):

            self.chosen["dynamax_level"] = 10

        try:

            from pokeldn.app.paths import LOGS

            LOGS.mkdir(parents=True, exist_ok=True)

            with open(LOGS / "options.log", "a", encoding="utf-8") as stream:

                stream.write("form " + str(self.picker.game) + " raid=" + str(raid) + " friendship=" + repr(self.chosen.get("friendship")) + "\n")

        except Exception:

            pass

        # A choice the new species cannot have is dropped rather than sent.

        for key, names in (("ability", found["abilities"]), ("ball", found["balls"]), ("held_item", found["held"])):

            if self.chosen.get(key) is not None and all(n["id"] != self.chosen[key] for n in names):

                self.chosen.pop(key)

        if len(found["abilities"]) == 1:

            # A species with only one ability still shows it, locked to that

            # ability, the same way an FRLG egg's only ball is shown locked.

            self.chosen["ability"] = int(found["abilities"][0]["id"])

        if not found["gendered"]:

            self.chosen.pop("gender", None)

        if not found.get("alpha"):     # None: the game has no Alphas; False: the species is never one

            self.chosen.pop("alpha", None)

        for key, offered in (("gigantamax", found.get("gigantamax")), ("dynamax_level", found.get("dynamax")),

                             ("tera", found.get("tera")), ("size", found.get("size")), ("weight", found.get("weight"))):

            if not offered:

                self.chosen.pop(key, None)

        if self.chosen.get("tera") is not None and all(n["id"] != self.chosen["tera"] for n in found["tera"]):

            self.chosen.pop("tera")

        if "form" in self.chosen and all(f["id"] != self.chosen["form"] for f in found["forms"]):

            self.chosen.pop("form")

            self.picker.show_sprite()

        encounters = found.get("encounters") or []

        if self.chosen.get("encounter") and all(n["key"] != self.chosen["encounter"] for n in encounters):

            self.chosen.pop("encounter")

        chosen_now = next((n for n in encounters if n["key"] == self.chosen.get("encounter")), None)

        self._fit_encounter(chosen_now)

        fixed_ball = chosen_now.get("fixed_ball") if chosen_now else None

        self.fixed_ball = fixed_ball

        if self._egg_ball_locked():

            self.chosen["ball"] = FRLG_POKE_BALL

        fixed_gender = chosen_now.get("gender") if chosen_now else None
        fixed_size = chosen_now.get("size") if chosen_now else None

        first = [t.labeled_control(tr('pokemon.nature_c71ce8', 'Nature'), self._choice("nature", found["natures"]), expand=True)]

        abilities = found["abilities"]
        if abilities:
            ability_choice = self._choice("ability", abilities)
            if len(abilities) == 1:
                ability_choice.disabled = True
            first.append(t.labeled_control(tr('pokemon.ability_9c40ae', 'Ability'), ability_choice, expand=True))

        if found["gendered"]:

            first.append(t.labeled_control(tr('pokemon.gender_a04630', 'Gender'), self._gender(disabled=fixed_gender in (0, 1)), expand=True))

        ball_choice = self._choice("ball", found["balls"], any_label=tr('pokemon.default', 'Default'))
        if fixed_ball is not None or self._egg_ball_locked():
            ball_choice.disabled = True
        game_key = getattr(self.picker, "game", "")
        frlg_pair = game_key in ("frlg", "za") and not raid
        pla_ball_pair = game_key == "pla" and not raid
        ball_cell = t.labeled_control(tr('pokemon.ball_ae5859', 'Ball'), ball_choice, expand=True)
        second = [] if (frlg_pair or pla_ball_pair) else [ball_cell]

        # Friendship keeps a row of its own: its label and the Min/Max pills do not fit a half-width cell on

        # a phone (the label read 友… and the field was a stub of its hint).

        friendship = self._number("friendship", 255, hint="0-255")

        friendship.expand = True

        friendship_cell = t.labeled_control(

            tr('pokemon.handler_friendship', 'Handler friendship') if fixed_ot
            else tr('pokemon.friendship', 'Friendship'),
            ft.Row([friendship]),

            trailing=ft.Row([self._min_pill("friendship"), self._max_pill("friendship")], spacing=4))

        self.friendship_cell = friendship_cell
        self.friendship_label = friendship_cell.controls[0].content.controls[0].content
        friendship_cell.visible = True

        if found.get("tera"):

            second.append(t.labeled_control(tr('pokemon.tera_type', 'Tera Type'), self._choice(

                "tera", found["tera"], any_label=tr('pokemon.tera_own', 'Its own')), expand=True))

        if found.get("gigantamax"):

            second.append(t.labeled_control(tr('pokemon.gigantamax', 'Gigantamax'), self._yes_no("gigantamax"), expand=True))

        if found.get("dynamax"):

            dynamax = self._number("dynamax_level", 10)

            dynamax.expand = True      # the box fills its cell like the others

            second.append(t.labeled_control(tr('pokemon.dynamax_level', 'Dynamax level (0-10)'), dynamax))

        # Alpha, Size, Weight and Friendship are laid out per game below: the Pokedex Trade look
        # (Z-A, Scarlet/Violet, BDSP, Sword/Shield, Let's Go, Legends: Arceus) puts the blue Random
        # pill on Size's label line and the size classes on their own full-width row; Legends: Arceus
        # hides Weight (its scalar is preset silently) and puts Friendship right after Ball.

        alpha_cell = None

        if found.get("alpha"):

            alpha_cell = t.labeled_control(tr('pokemon.alpha_b1a96d', 'Alpha'),

                                           self._alpha_za() if game_key == "za" else self._yes_no("alpha"), expand=True)

        elif found.get("alpha") is False:

            alpha_cell = t.labeled_control(tr('pokemon.alpha_b1a96d', 'Alpha'), t.field_line(t.text(

                tr('pokemon.never_an_alpha_in_this_game_883ade', 'Never an Alpha in this game'), 12, t.MUTED),

                ft.Alignment.CENTER_LEFT), expand=True)

        # A legendary or mythical (and any species PKHeX fixes at 128, LOCKED_SIZE) shows Size
        # switched to 128 and locked; even Allow non-legal cannot move it off the legal value.

        locked_size = self._locked_size()

        if locked_size and found.get("size"):

            self.chosen["size"] = locked_size   # the one scale PKHeX accepts: written out so the build stays legal

            self._size_marks(locked_size)

        self._za_size_tier = None

        self._render_za_size_tier = None

        self._za_size_locked = False

        self._size_random_pill = None

        size_cell = (self._scale_cell("size",
                                      tr('pokemon.dex_size', 'Size (0-255)') if game_key in ("za", "sv", "bdsp", "swsh", "lgpe", "pla")

                                         else tr('pokemon.size', 'Size'),

                                      locked=locked_size or int(fixed_size or 0))

                     if found.get("size") else None)

        # Legends: Arceus has a separate Weight scalar, but its box is hidden: _sync_pla_weight()
        # presets it silently from the chosen size class (docs/gui.md, The Pokedex trade's size).

        weight_cell = (self._scale_cell("weight", tr('pokemon.weight', 'Weight'))

                       if found.get("weight") and game_key != "pla" else None)

        if found["held"]:

            second.insert(0, t.labeled_control(tr('pokemon.held_item_6af4a4', 'Held item'), self._choice("held_item", found["held"], search=True, any_label=tr('pokemon.default', 'Default')),

                                               expand=True))

        effort = found["effort"]

        self.total = effort.get("total")

        limit = f"0-{effort['max']}" + (tr('pokemon.in_all_09ffde', ', {value0} in all', value0=effort['total']) if effort.get("total") else "")

        effort_tip = tr('pokemon.max_evs_tip', '252 in the two highest base stats, the rest in the third')             if effort.get("total") else ""

        # Three to a row at most, as the trade options ask: a fourth squeezes the dropdowns' text.

        if raid:

            grids = [t.field_grid(first + second, 150, max_columns=3)]

        else:

            first_row = [cell for cell in (alpha_cell, size_cell) if cell is not None]

            if frlg_pair:

                pair_row = [ball_cell, friendship_cell]

                second_row = [cell for cell in (weight_cell,) if cell is not None]

            else:

                pair_row = []

                second_row = [cell for cell in (weight_cell, friendship_cell) if cell is not None]

            grids = [t.field_grid(first + second, 150, max_columns=3)]

            za_layout = game_key == "za"

            sv_layout = game_key in ("sv", "bdsp", "swsh", "lgpe") and size_cell is not None

            pla_layout = game_key == "pla" and size_cell is not None

            za_tier = getattr(self, "_za_size_tier", None) if game_key in ("za", "sv", "bdsp", "swsh", "lgpe", "pla") else None

            if t.compact:      # a phone's width: keep the same order as on a desktop
                if pla_layout:
                    # A phone's width: Ball, Friendship, Alpha, Size (0-255) and its classes, one row each.
                    for cell in (ball_cell, friendship_cell, *first_row):
                        if cell is not None:
                            grids.append(t.field_grid([cell], 150, max_columns=1))
                    if za_tier is not None:
                        grids.append(t.field_grid([za_tier], 260, max_columns=1))
                elif sv_layout:
                                # A phone gives Friendship, Size (0-255) and its classes a row each (SV, BDSP,
                    # Sword/Shield, Let's Go).
                    for cell in (friendship_cell, size_cell):
                        if cell is not None:
                            grids.append(t.field_grid([cell], 150, max_columns=1))
                    if za_tier is not None:
                        grids.append(t.field_grid([za_tier], 260, max_columns=1))
                    for cell in (weight_cell,) if weight_cell is not None else ():
                        grids.append(t.field_grid([cell], 150, max_columns=1))
                else:
                    for cell in pair_row + first_row:
                        grids.append(t.field_grid([cell], 150, max_columns=1))
                        if za_tier is not None and cell is size_cell:
                            grids.append(t.field_grid([za_tier], 260, max_columns=1))
                    grids += [t.field_grid([cell], 150, max_columns=1) for cell in second_row]

            else:

                if pair_row:

                    grids.append(t.field_grid(pair_row, 260, max_columns=2))

                if pla_layout:
                    # Legends: Arceus: Ball and Friendship share one half-and-half row, then Alpha
                    # beside Size (0-255) with its blue Random pill, then the nine size classes.
                    row = [cell for cell in (ball_cell, friendship_cell) if cell is not None]
                    if row:
                        grids.append(t.field_grid(row, 150, max_columns=2))
                    if first_row:
                        grids.append(t.field_grid(first_row, 150, max_columns=2))
                    if za_tier is not None:
                        grids.append(t.field_grid([za_tier], 260, max_columns=1))
                elif sv_layout:
                    # The Pokedex Trade page's look without an Alpha (Scarlet/Violet, BDSP, Sword/Shield,
                    # Let's Go): Friendship and Size (0-255) share one row, over the size classes as one
                    # full-width row.
                    row = [cell for cell in (friendship_cell, size_cell) if cell is not None]
                    if row:
                        grids.append(t.field_grid(row, 150, max_columns=2))
                    if za_tier is not None:
                        grids.append(t.field_grid([za_tier], 260, max_columns=1))
                    if weight_cell is not None:
                        grids.append(t.field_grid([weight_cell], 150, max_columns=2))
                elif za_layout:
                    # The Pokedex Trade page's look: Alpha and Size (0-255) side by side, then the eight
                    # size classes as one full-width segmented row under them.
                    if first_row:
                        grids.append(t.field_grid(first_row, 150, max_columns=2))
                    if za_tier is not None:
                        grids.append(t.field_grid([za_tier], 260, max_columns=1))
                    if second_row:
                        grids.append(t.field_grid(second_row, 260, max_columns=2))
                elif first_row or second_row:

                    grids.append(t.field_grid(first_row + second_row, 260, max_columns=2))

        self.moves_box = self._moves(found["move_names"])

        self.effort_box = self._stats("effort", EFFORT[effort["kind"]], effort["max"], limit, effort.get("total"), effort_tip)

        self.friendship_cell = friendship_cell

        parts = [

            self._encounter(encounters),

            ft.Column(grids, spacing=10, tight=True),

            self.moves_box,

            ft.Container(height=2),

            self._stats("ivs", tr('pokemon.ivs_39e3d6', 'IVs'), 31, "0-31"),

            self.effort_box,

        ]

        if found.get("markings") and not raid:   # a raid's Pokemon shows no markings

            parts.append(self._markings(found["markings"]))

        return parts



    def _choice(self, key: str, names: list[dict], search: bool = False, any_label: str = "") -> ft.Control:

        current = self.chosen.get(key)



        def picked(e):

            if e.control.value == ANY:

                self.chosen.pop(key, None)

            else:

                self.chosen[key] = int(e.control.value)

            self._label()

            self.head.update()

        options = [(ANY, any_label or tr('pokemon.random_67bc48', 'Random'))] + [(str(n["id"]), n["name"]) for n in

                                       (sorted(names, key=lambda n: n["name"]) if search else names)]

        icon = None



        def selected(e):

            if icon:

                icon(e.control.value)

            picked(e)

        if search:

            # Held items run to the thousands: nothing is listed until a word is typed.

            dropdown = SearchBox(options=[ft.DropdownOption(key=key, text=label) for key, label in options],

                                 value=ANY if current is None else str(current), on_pick=selected,

                                 hint=tr('pokemon.search_49c266', 'Search'))

        else:

            dropdown = t.dropdown(options, ANY if current is None else str(current), on_select=selected,

                                  enable_filter=search, editable=search, menu_height=320)

        icon = icon_choices(getattr(self.picker, "app", None), dropdown, names)

        self.choices[key] = dropdown

        if icon is not None:

            self.icon_sets[key] = icon

        self.lazy.append(dropdown)

        return dropdown if isinstance(dropdown, ft.Control) else dropdown.control



    def _lock_shiny(self, locked: bool) -> None:

        lock = getattr(self.picker, "lock_shiny", None)

        if callable(lock):

            lock(locked)


    def _lock_egg(self, locked: bool) -> None:

        lock = getattr(self.picker, "lock_egg", None)

        if callable(lock):

            lock(locked)



    def _encounter_levels(self) -> tuple[int, int] | None:

        """The level range of the encounter the build comes from, when one is picked: a card keeps its own,

        so the Max capsule and a typed level cannot leave it (its PID and IVs go with that level)."""

        key = str(self.chosen.get("encounter") or "")

        for found in (self.found or {}).get("encounters") or []:

            if found["key"] == key:

                return int(found["level_min"]), int(found["level_max"])

        return None



    def _fit_level(self) -> None:

        """A picked encounter whose levels do not hold the shown level takes the nearest one it does."""

        levels = self._encounter_levels()

        picker = self.picker

        shown = str(picker.value.get("level") or "")

        if not levels or SERVICE.allow_illegal or not shown.isdigit():

            return

        low, high = levels

        level = min(max(int(shown), low), 100)

        if level != int(shown):

            picker.value["level"] = picker.level.value = str(level)

            picker.level.update()

            self._probe_egg()



    def _fit_encounter(self, found: dict | None) -> bool:

        """Changes ball, gender and size choices the picked encounter fixes."""
        if not found:
            return False
        changed = False
        ball = found.get("fixed_ball")
        if ball is not None and self.chosen.get("ball") != int(ball):
            self.chosen["ball"] = int(ball)
            changed = True
        gender = found.get("gender")
        if gender in (0, 1) and self.chosen.get("gender") != int(gender):
            self.chosen["gender"] = int(gender)
            changed = True
        size = found.get("size")
        if size not in (None, 0) and self.chosen.get("size") != int(size):
            self.chosen["size"] = int(size)
            changed = True
        return changed



    def _encounter(self, encounters: list[dict]) -> ft.Control:

        """Where the Pokemon comes from: any legal encounter, or one PKHeX lists for the species."""

        # An encounter that is never shiny would leave a shiny build illegal although the game has a shiny

        # source (Rayquaza in Scarlet/Violet: the Area Zero static is shiny-locked, its event raid is not).

        # Turning Shiny on, or coming back to the form with it on, goes back to any legal encounter.

        key = self.chosen.get("encounter")

        if self.picker.value.get("shiny") and key and any(

                n["key"] == key and not n["shiny"] for n in encounters):

            self.chosen.pop("encounter", None)



        def picked(e):

            if e.control.value == ANY:

                self.chosen.pop("encounter", None)

            else:

                self.chosen["encounter"] = e.control.value

            found = next((n for n in encounters if n["key"] == e.control.value), None)

            self._lock_shiny(not SERVICE.allow_illegal and bool(found) and not found["shiny"])

            self._lock_egg(bool(found) and not found.get("egg"))

            self._fit_level()

            changed = self._fit_encounter(found)

            self._sync_friendship(encounters)

            self._label()

            self.head.update()

            self.loaded_for = None

            self._load()

        chosen_now = next((n for n in encounters if n["key"] == self.chosen.get("encounter")), None)

        self._lock_shiny(not SERVICE.allow_illegal and chosen_now is not None and not chosen_now["shiny"])

        self._lock_egg(chosen_now is not None and not chosen_now.get("egg"))

        versions = len({n["version"] for n in encounters}) > 1

        options = [(ANY, tr('pokemon.encounter_any', 'Any legal encounter'))] + [

            (n["key"], encounter_label(n, versions)) for n in encounters]

        box = t.dropdown(options, self.chosen.get("encounter") or ANY, on_select=picked, enable_filter=True,

                         editable=True, menu_height=320)

        box.expand = True

        self.lazy.append(box)

        return t.labeled_control(tr('pokemon.encounter_count', 'Encounter ({value0} listed)', value0=len(encounters)),

                                 ft.Row([box]))



    def _max(self, group: str) -> None:

        """Fills a group at its top: IVs 31, friendship 255, effort at each stat's cap or, under a total, in the

        species' highest base stats."""

        found = self.found

        keys = [stat for stat, _ in STATS]

        if group == "ivs":

            return self._six()

        if group == "size" and self._encounter_levels() is not None:

            encounters = (self.found or {}).get("encounters") or []
            current = next((n for n in encounters if n["key"] == self.chosen.get("encounter")), None)
            if current and current.get("size") not in (None, 0):
                return

        if group == "friendship":

            self.chosen["friendship"] = 255

        elif group == "size":

            self.chosen["size"] = 255

            self._size_marks(255)
            self._sync_pla_weight()

        else:

            effort = found["effort"]

            left = effort.get("total") or effort["max"] * 6

            values = {}

            for at in sorted(range(6), key=lambda at: -found["base"][at]):

                values[keys[at]] = give = min(effort["max"], left)

                left -= give

            self.chosen["effort"] = {k: v for k, v in values.items() if v}

        self._fill_fields()



    def _six(self) -> None:

        """6V where a legal build has it: a legendary or mythical whose card fixes its IVs cannot be 6V,

        so its boxes stay as they are and the form says why."""

        species = int(self.picker.value.get("species") or 0)

        form = int(self.chosen.get("form") or 0)

        if not species:

            return

        known = self.six_ok.get((species, form))

        if known is False:

            return self._six_refused()

        before = dict(self.chosen.get("ivs") or {})

        self._six_apply()     # at once: the probe only takes them back when the encounter fixes them

        if known is True:

            return



        def probe():

            try:

                return SERVICE.can_six(self.picker.game, species, self.picker.owner(),

                                       VERSIONS.get(self.picker.version, ""), form)

            except Exception:     # an older helper without can_six, or no service at all

                return None



        def refused():

            self.six_ok[(species, form)] = False

            if before:

                self.chosen["ivs"] = before

            else:

                self.chosen.pop("ivs", None)

            self._fill_fields()

            self._six_refused()



        if getattr(self.picker, "app", None) is None:   # a form shown without an app (a test): plainly

            possible = probe()

            if possible is False:

                refused()

            elif possible is not None:

                self.six_ok[(species, form)] = True

            return



        def work():

            possible = probe()

            if possible is False:

                self._ui(refused)

            elif possible is not None:

                self.six_ok[(species, form)] = True

        threading.Thread(target=work, daemon=True).start()



    def _ui(self, function) -> None:

        """Runs on the app's UI loop, or at once where the form is shown without one (a test)."""

        app = getattr(self.picker, "app", None)

        if app is not None and hasattr(app, "ui"):

            app.ui(function)

        else:

            function()



    def _six_apply(self) -> None:

        self.chosen["ivs"] = dict.fromkeys([stat for stat, _ in STATS], 31)

        self._fill_fields()



    def _six_refused(self) -> None:

        message = getattr(self.picker, "_message", None)

        if message is not None:

            message(tr('pokemon.ivs_6v_impossible',

                       'This Pokemon cannot be 6V: its encounter fixes its IVs.'), t.AMBER)

        try:

            self.control.update()

        except RuntimeError:

            pass



    def _fill_fields(self) -> None:

        """Writes the number boxes from `chosen`: a preset fills them in place, which keeps the next tap close."""

        for group_name, boxes in self.fields.items():

            chosen = self.chosen.get(group_name)

            for stat, box in boxes.items():

                value = chosen.get(stat, "") if isinstance(chosen, dict) else ("" if chosen is None else chosen)

                box.value = str(value)

                if group_name in ("size", "weight"):

                    # An empty scale box means the encounter's own roll: say so, or Random looks like no tap.

                    box.hint_text = "0-255" if chosen is not None else tr('pokemon.random_pill', 'Random')

                t.mark_invalid(box, False)

        # Every way of setting Size (typing, Random, Min/Max, a class button, Alpha, a loaded
        # encounter) ends here, so the class row below always ticks the class the value falls in.
        render = getattr(self, "_render_za_size_tier", None)
        if render is not None:
            render()

        self._label()

        self.control.update()



    def _locked_size(self) -> int:
        """128 for a legendary, a mythical, or another species PKHeX only catches at mid-scale;
        otherwise 0. Every way of setting Size goes through this, so the locked value cannot move."""
        picker = getattr(self, "picker", None)
        value = getattr(picker, "value", None) or {}
        return (128 if size_is_locked(getattr(picker, "game", ""),
                                      int(value.get("species") or 0),
                                      int(self.chosen.get("form") or 0)) else 0)


    def _scale_cell(self, key: str, title: str, locked: int = 0) -> ft.Control:

        """Size or Weight: the box with Random (the encounter's own roll), Mid (128), Min and Max. A

        locked scale (a legendary's 128) shows the value and takes no edit. Z-A's, Scarlet/Violet's,

        BDSP's, Sword/Shield's, Let's Go's and Legends: Arceus' Size keep the blue Random pill on the

        label line, as Friendship's Lowest and Highest do, and draw the size classes as a segmented

        row of their own: a Random capsule inside that row squeezes the classes on one line."""

        box = self._number(key, 255, hint="0-255")

        box.expand = True      # the box fills its cell, as Friendship's does

        if key == "weight":
            self._sync_pla_weight()   # a size already chosen (or locked) presets PA8's weight scalar

        za_size = key == "size" and getattr(self.picker, "game", "") in ("za", "sv", "bdsp", "swsh", "lgpe", "pla")

        if za_size:

            self._za_size_locked = bool(locked)

            if self.chosen.get("alpha") is True:

                box.disabled = True        # an Alpha is the largest it can be: 255 stays put

            self._size_random_pill = t.pill_button(tr('pokemon.random_pill', 'Random'), self._random_size,
                                                   tr('pokemon.weight_random_tip', "The encounter's own roll"))

            self._size_random_pill.disabled = self.chosen.get("alpha") is True

            pills = ft.Row([self._size_random_pill], spacing=4)

            self._za_size_tier = self._za_size_tier_row(bool(locked))

        else:

            pills = ft.Row([t.pill_button(tr('pokemon.random_pill', 'Random'), lambda e, k=key: self._scale(k, random.randint(0, 255)),

                                          tr('pokemon.weight_random_tip', "The encounter's own roll")),

                            t.pill_button(tr('pokemon.mid_pill', 'Mid'), lambda e, k=key: self._scale(k, 128),

                                          tr('pokemon.weight_mid_tip', 'Half the scale, 128')),

                            self._min_pill(key), self._max_pill(key)], spacing=4, wrap=True, run_spacing=4)

        if locked:

            box.value, box.disabled = str(locked), True

            box.tooltip = tr('pokemon.size_fixed_tip',

                             'Fixed at {value0}: this Pokemon is always caught at the middle of the scale.',

                             value0=locked)

            if pills is not None:

                for pill in pills.controls:

                    pill.disabled = True     # a fixed scale takes no press, but the blue Random pill
                                             # still sits on the label line, as it does for an Alpha

        return t.labeled_control(title, ft.Row([box]), trailing=pills)


    def _random_size(self, _e=None) -> None:

        """The blue Random pill on Size's label line: it rolls a scale the way it did before the

        classes became a segmented row, and leaves the classes' row to the classes alone."""

        if self._locked_size() or self.chosen.get("alpha") is True:

            return

        self._scale("size", random.randint(0, 255))


    def _za_size_tier_row(self, locked: bool) -> ft.Control:

        """The Size classes as one segmented row, the way the Pokedex Trade page draws them: Z-A's

        five (XS ... XL) or Scarlet/Violet's nine (XXXS ... XXXL, shared by BDSP, Sword/Shield,

        Let's Go and Legends: Arceus), from PKHeX's official thresholds. Each class fills the middle

        of its band; Random is the blue pill on the Size label line, not a capsule in this row. The

        row takes no press while a legendary is fixed at 128 or an Alpha forces 255."""

        slot = ft.Container(expand=True)

        classes = size_classes(getattr(self.picker, "game", ""))

        middle = {tier: value for tier, _label, _low, _high, value in classes}

        def selected() -> str:

            value = self.chosen.get("size")

            try:

                value = int(value)

            except (TypeError, ValueError):

                return "random"

            for tier, _label, low, high, _value in classes:

                if low <= value <= high:

                    return tier

            return "random"

        def render() -> None:

            disabled = locked or self.chosen.get("alpha") is True

            slot.content = t.choice_field(

                [(tier, label) for tier, label, _low, _high, _value in classes],

                selected(), pick, disabled=disabled)

            try:

                slot.update()

            except RuntimeError:

                pass

        def pick(tier: str) -> None:

            self._scale("size", middle.get(tier, 128))

        render()

        self._render_za_size_tier = render

        return slot


    def _alpha_za(self) -> ft.Control:

        """Z-A's Alpha choice as the Pokedex Trade page draws it: Yes or No, one click each. Yes makes it

        the largest it can be (255) and locks the scale; a Pokemon not asked about stays unset, which

        reads as No and lets the encounter choose."""

        def picked(value) -> None:

            yes = value == "yes"

            self.chosen["alpha"] = yes

            if yes:

                # An Alpha is the largest it can be: PKHeX wants height 255 (Z-A's own record), so

                # writing it keeps the build legal.

                for field in ("size", "weight"):

                    if field == "weight" and not self.fields.get("weight"):

                        continue

                    if field == "size" and self._locked_size():

                        continue          # a legendary's scale stays at its one legal value

                    self.chosen[field] = 255

                    if box := (self.fields.get(field) or {}).get(field):

                        box.value = "255"

                        try:

                            box.update()

                        except RuntimeError:

                            pass

                self._size_marks(self.chosen.get("size", 255))

            box = (self.fields.get("size") or {}).get("size")

            if box is not None:

                box.disabled = yes or getattr(self, "_za_size_locked", False)

                try:

                    box.update()

                except RuntimeError:

                    pass

            pill = getattr(self, "_size_random_pill", None)

            if pill is not None:

                pill.disabled = yes or getattr(self, "_za_size_locked", False)

                t.redraw(pill)

            render = getattr(self, "_render_za_size_tier", None)

            if render is not None:

                render()

            self._label()

            self.head.update()

        return t.choice_field([("yes", tr('pokemon.dex_yes', 'Yes')), ("no", tr('pokemon.dex_no', 'No'))],

                              "yes" if self.chosen.get("alpha") is True else "no", picked)


    def _sync_pla_weight(self) -> None:
        """Legends: Arceus keeps height and weight as separate scalars: setting Size presets the
        lowest scale of that size class into Weight too, so the build meets the chosen class
        without maxing either (docs/gui.md, The Pokedex trade's size). The Weight box is hidden in
        the builder, so the preset applies to the build silently."""
        if getattr(self.picker, "game", "") != "pla":
            return
        box = (self.fields.get("weight") or {}).get("weight")
        size = self.chosen.get("size")
        if size is None:
            self.chosen.pop("weight", None)
            if box is not None:
                box.value = ""
                box.hint_text = tr('pokemon.random_pill', 'Random')
        else:
            floor = size_floor("pla", int(size))
            self.chosen["weight"] = floor
            if box is not None:
                box.value = str(floor)
                box.hint_text = "0-255"
        if box is not None:
            t.mark_invalid(box, False)
            try:
                box.update()
            except (RuntimeError, AttributeError):
                pass

    def _scale(self, key: str, value) -> None:

        if value is None:

            self.chosen.pop(key, None)

        else:

            locked = self._locked_size() if key == "size" else 0

            self.chosen[key] = locked or int(value)

        if key == "size":

            self._size_marks(self.chosen.get("size"))
            self._sync_pla_weight()

        self._fill_fields()



    def _weight(self, value) -> None:

        """Weight's pills: Random leaves the encounter's own roll (no value), Mid writes 128."""

        if value is None:

            self.chosen.pop("weight", None)

        else:

            self.chosen["weight"] = int(value)

        self._fill_fields()



    def _min(self, group: str) -> None:

        """Effort goes back to empty ('-', the encounter's own); friendship and size to 0."""

        if group in ("ivs", "effort"):

            self.chosen.pop(group, None)

        else:

            self.chosen[group] = 0

        if group == "size":

            self._size_marks(self.chosen.get("size"))
            self._sync_pla_weight()

        self._fill_fields()



    def _size_marks(self, size) -> None:

        """Mini only at scale 0 and Jumbo only at 255, never both: a picked mark for another size is

        dropped as the size changes (WearAll takes the scale the build actually has)."""

        picks = self.chosen.get("ribbons") or {}

        dropped = [mark for mark, at in SIZE_RIBBONS.items() if mark in picks and size != at]

        if not dropped:

            return

        for mark in dropped:

            picks.pop(mark, None)

        if not picks:

            self.chosen.pop("ribbons", None)

        self.picker.ribbons.redraw()



    def set_size(self, size: int) -> None:

        """Fills the size box from a picked size mark: Mini sets 0, Jumbo sets 255. A locked species
        keeps its one legal scale."""

        locked = self._locked_size() if (self.found or {}).get("size") else 0

        if locked:

            size = locked

        self.chosen["size"] = size

        self._fill_fields()

        self._size_marks(size)



    def _max_pill(self, group: str, tip: str = "") -> ft.Control:

        if group == "friendship":

            return t.pill_button(tr('pokemon.friendship_max', 'Highest'), lambda e: self._max(group), tip)

        # Effort gets Template rather than Max: a published spread when the species has one, else the local

        # rule. It never fills every stat at its top. IVs read 6V: all six at 31.

        if group == "effort":

            return t.pill_button(tr('pokemon.ev_template', 'Template'), lambda e: self._auto(group),

                                 tr('pokemon.ev_template_tip', 'The spreads competitive players publish'))

        if group == "ivs":

            return t.pill_button(tr('pokemon.ivs_6v', '6V'), lambda e: self._max(group),

                                 tr('pokemon.ivs_6v_tip', 'Every IV at 31'))

        return t.pill_button(tr('pokemon.max_pill', 'Max'), lambda e: self._max(group), tip)



    def _min_pill(self, group: str) -> ft.Control:

        if group == "friendship":

            return t.pill_button(tr('pokemon.friendship_min', 'Lowest'), lambda e: self._min(group))

        # Clear empties the boxes back to "-", the effort group's own wording.

        if group == "effort":

            return t.pill_button(tr('pokemon.ev_clear', 'Clear'), lambda e: self._min(group))

        return t.pill_button(tr('pokemon.min_pill', 'Min'), lambda e: self._min(group))



    def _auto(self, group: str) -> None:

        """Template on effort: ask for the spreads competitive players publish and let the player pick one.

        Without a file (Let's Go, PLA, Z-A) or without an entry, the local rule fills the boxes."""

        found = self.found or {}

        page = getattr(getattr(self.picker, "app", None), "page", None)

        if group != "effort" or page is None or not ev_sets.available(self.picker.game) or not found.get("name_en"):

            return self._max(group)

        name, form = found["name_en"], found.get("form_en", "")

        species = int(self.picker.value.get("species") or 0)

        state = {"closed": False}      # the player may close the waiting box before the file arrives



        def close(e):

            state["closed"] = True

            page.pop_dialog()

        dialog = t.dialog(

            semantics_label=tr('pokemon.ev_suggestions', 'Suggested spreads'),

            title=t.text(tr('pokemon.ev_suggestions', 'Suggested spreads'), 17, weight=ft.FontWeight.W_600),

            content=ft.Container(ft.Row([

                ft.ProgressRing(width=16, height=16, stroke_width=2, color=t.BLUE),

                t.text(tr('pokemon.ev_fetching', 'Fetching the spreads players use...'), 13, t.MUTED)], spacing=10),

                width=420),

            actions=[t.secondary_button(tr('pokemon.close_dialog', 'Close'), close)])

        dialog.on_dismiss = lambda e: state.update(closed=True)

        page.show_dialog(dialog)

        page.update()

        app = self.picker.app



        def work():

            try:

                spreads = ev_sets.suggestions(self.picker.game, name, form)

            except Exception:

                spreads = []



            def show():

                if state["closed"]:     # the player closed it, or moved on: leave the boxes alone

                    return

                page.pop_dialog()

                if spreads and int(self.picker.value.get("species") or 0) == species:

                    self._suggestions(spreads)

                else:

                    self._max(group)

                    page.show_dialog(ft.SnackBar(ft.Text(tr(

                        'pokemon.ev_no_sets', 'No published spreads for this Pokemon; used the local rule.')), duration=3500))

                page.update()

            app.ui(show)

        threading.Thread(target=work, daemon=True).start()



    def _suggestions(self, spreads: list[dict]) -> None:

        """The published sets as a pickable list; a click writes its nature and effort values into the form."""

        page = self.picker.app.page

        rows = [self._spread_row(spread) for spread in spreads[:8]]

        note = t.text(tr('pokemon.ev_sets_note', 'Click one to fill in its nature and EVs. These are the sets '

                                                "competitive players publish, not a promise for this game; PKHeX "

                                                'still checks the build.'), 12, t.FAINT)

        dialog = t.dialog(

            semantics_label=tr('pokemon.ev_suggestions', 'Suggested spreads'),

            title=t.text(tr('pokemon.ev_suggestions', 'Suggested spreads'), 17, weight=ft.FontWeight.W_600),

            content=ft.Container(ft.Column([*rows, note], spacing=8, scroll=ft.ScrollMode.AUTO,

                                           height=min(520, 110 + len(rows) * 84)), width=460),

            actions=[t.secondary_button(tr('pokemon.close_dialog', 'Close'), lambda e: page.pop_dialog())])

        page.show_dialog(dialog)

        page.update()



    def _spread_row(self, spread: dict) -> ft.Control:

        def pick(e):

            page = self.picker.app.page

            page.pop_dialog()

            self._apply_spread(spread)

            page.update()



        found = self.found or {}

        names = {n["id"]: n["name"] for n in found.get("natures", [])}

        items = {n["en"]: n["name"] for n in found.get("held", []) if n.get("en")}

        abilities = {n["en"]: n["name"] for n in found.get("abilities", []) if n.get("en")}

        effort = " / ".join(f"{value} {label}" for stat, label in STATS if (value := spread["evs"].get(stat)))

        line = " · ".join(part for part in (names.get(spread.get("nature"), ""), effort) if part)

        extra = " · ".join(part for part in (

            items.get(spread.get("item"), spread.get("item")),

            abilities.get(spread.get("ability"), spread.get("ability"))) if part)

        lines = [t.text(ev_sets.label(spread["name"]), 13, t.TEXT, weight=ft.FontWeight.W_600), t.text(line, 12, t.MUTED)]

        if extra:

            lines.append(t.text(extra, 11, t.FAINT))

        return ft.Container(ft.Column(lines, spacing=2, tight=True), padding=ft.Padding(12, 9, 12, 9),

                            border_radius=10, bgcolor=t.FIELD, on_click=pick)



    def _apply_spread(self, spread: dict) -> None:

        """The spread's nature and effort values, kept inside the game's caps; the item and moves are left alone."""

        found = self.found or {}

        effort = found.get("effort") or {"max": 252, "total": 510}

        cap = int(effort.get("max") or 252)

        values = {stat: min(int(value), cap) for stat, value in spread.get("evs", {}).items()

                  if stat in {key for key, _ in STATS} and int(value) > 0}

        total = effort.get("total")

        over = sum(values.values()) - total if total else 0

        while over > 0 and values:

            stat = max(values, key=lambda key: values[key])

            taken = min(over, values[stat])

            values[stat] -= taken

            over -= taken

            if not values[stat]:

                values.pop(stat)

        nature = spread.get("nature")

        if nature is not None and any(n["id"] == nature for n in found.get("natures", [])):

            self.chosen["nature"] = nature

            box = self.choices.get("nature")     # the dropdown is already on screen

            if box is not None:

                box.value = str(nature)

        self.chosen["effort"] = values

        self._fill_fields()



    def _zero_iv(self, stat: str) -> None:

        """0 Atk / 0 Spe: one IV to 0 and the other five kept, so the two combine and Max still overrides."""

        values = self.chosen.setdefault("ivs", {})

        values[stat] = 0

        box = self.fields.get("ivs", {}).get(stat)

        if box is not None:

            box.value = "0"

            t.mark_invalid(box, False)

        self._label()

        self.control.update()



    def _markings(self, info: dict) -> ft.Control:

        """The shapes on the summary: circle, triangle, square, heart, star and diamond. A tap goes

        unmarked -> blue -> pink -> unmarked; the older games only know marked or not, and take either

        colour as marked."""

        count = int(info.get("count") or 0)

        colour = info.get("mode") == "color"

        values = list(self.chosen.get("markings") or [])

        values += [0] * (count - len(values))

        values = values[:count]

        buttons: list[ft.Container] = []



        def paint() -> None:

            for index, button in enumerate(buttons):

                value = values[index]

                tint = t.FAINT if value == 0 else (t.RED if value == 2 else t.BLUE)

                button.content.color = tint

                button.bgcolor = (ft.Colors.with_opacity(0.06, "#FFFFFF") if value == 0

                                  else ft.Colors.with_opacity(0.16, tint))



        def tap(index: int) -> None:

            values[index] = (values[index] + 1) % (3 if colour else 2)

            if any(values):

                self.chosen["markings"] = list(values)

            else:

                self.chosen.pop("markings", None)

            paint()

            self._label()

            self.control.update()



        for index in range(count):

            # The game's own shapes as text: Material's triangle is a tiny arrow and its "diamond" is a

            # faceted gem, neither of which reads as the summary marking.

            glyph = t.text(MARKING_GLYPHS[index], 20, t.FAINT)

            button = ft.Container(glyph, width=38, height=32, border_radius=8,

                                  alignment=ft.Alignment.CENTER,

                                  on_click=lambda e, i=index: tap(i))

            buttons.append(button)

        def fill(value: int) -> None:

            for index in range(count):

                values[index] = value

            if any(values):

                self.chosen["markings"] = list(values)

            else:

                self.chosen.pop("markings", None)

            paint()

            self._label()

            self.control.update()



        def preset() -> None:

            """Settings' preset (Default markings): unmarked, all blue, all red, or its own shapes."""

            settings = getattr(getattr(self.picker, "app", None), "settings", None)

            choice = int(getattr(settings, "default_markings", 0) or 0)

            if choice == 3:

                pattern = list(getattr(settings, "custom_markings", []) or [])

                pattern += [0] * (count - len(pattern))

                values[:] = [int(v) for v in pattern[:count]]

            else:

                values[:] = [choice] * count

            if not colour:      # the older games mark a shape or leave it: a colour is just "marked"

                values[:] = [1 if v else 0 for v in values]

            if any(values):

                self.chosen["markings"] = list(values)

            else:

                self.chosen.pop("markings", None)

            paint()

            self._label()

            self.control.update()



        paint()

        # Every shape at once: blue or red where the game knows colours, marked where it does not.

        tools = [t.pill_button(tr('pokemon.markings_preset', 'Preset'), lambda e: preset(),

                               tr('pokemon.markings_preset_tip', "Settings' default markings"))]

        tools += ([t.pill_button(tr('pokemon.markings_blue', 'All blue'), lambda e: fill(1)),

                   t.pill_button(tr('pokemon.markings_red', 'All red'), lambda e: fill(2))] if colour else

                  [t.pill_button(tr('pokemon.markings_all', 'Mark all'), lambda e: fill(1))])

        tools.append(t.pill_button(tr('pokemon.clear_83b12c', 'Clear'), lambda e: fill(0)))

        head = tr('pokemon.markings', 'Markings') + ("" if colour else tr('pokemon.markings_plain',

                                                                         ' · marked or not in this game'))

        return ft.Column([ft.Row([t.text(head, 12, t.MUTED, expand=True), *tools], spacing=6,

                                 vertical_alignment=ft.CrossAxisAlignment.CENTER),

                          ft.Row(buttons, spacing=8)], spacing=6)



    def _gender(self, disabled: bool = False) -> ft.Control:

        def picked(value):

            if value == ANY:

                self.chosen.pop("gender", None)

            else:

                self.chosen["gender"] = int(value)

            self._label()

            self.head.update()

        current = self.chosen.get("gender")

        return t.choice_field([(ANY, tr('pokemon.random_67bc48', 'Random')), *GENDERS],

                              ANY if current is None else str(current), picked, disabled=disabled)



    def _yes_no(self, key: str) -> ft.Control:

        def picked(value):

            if value == ANY:

                self.chosen.pop(key, None)

            else:

                self.chosen[key] = value == "yes"

            if key == "alpha" and value == "yes":

                # An Alpha is the largest it can be: PKHeX wants height 255 (Legends Arceus's

                # HeightVerifier, and Z-A's own record), and Legends Arceus weighs it too. Choosing one

                # writes both, so the build does not come back illegal.

                for field in ("size", "weight"):

                    # Legends: Arceus hides the Weight box but still needs its scalar at 255 for an Alpha.

                    if field == "weight" and not (self.fields.get("weight")) and getattr(self.picker, "game", "") != "pla":

                        continue

                    self.chosen[field] = 255

                    if box := (self.fields.get(field) or {}).get(field):

                        box.value = "255"

                        try:

                            box.update()

                        except RuntimeError:

                            pass

                self._size_marks(255)

            self._label()

            self.head.update()

        current = self.chosen.get(key)

        return t.choice_field([(ANY, tr('pokemon.default', 'Default')), ("yes", tr('pokemon.yes_85a39a', 'Yes')),

                               ("no", tr('pokemon.no_1ea442', 'No'))],

                              ANY if current is None else "yes" if current else "no", picked)



    def _moves(self, names: list[dict]) -> ft.Control:

        moves = (list(self.chosen.get("moves", [])) + [0] * 4)[:4]

        options = [(ANY, tr('pokemon.any_2b5055', 'Any'))] + [(str(n["id"]), n["name"]) for n in names]



        def picked(e, slot):

            moves[slot] = 0 if e.control.value == ANY else int(e.control.value)

            if any(moves):

                self.chosen["moves"] = [m for m in moves if m]

            else:

                self.chosen.pop("moves", None)

            self._label()

            self.head.update()

        boxes = [t.dropdown(options, str(m) if m else ANY, on_select=lambda e, n=n: picked(e, n),

                            enable_filter=True, editable=True, menu_height=320)

                 for n, m in enumerate(moves)]

        for box in boxes:

            box.expand = True

        self.lazy += boxes

        return ft.Column([t.text(tr('pokemon.moves', 'Moves'), 12, t.MUTED),

                          ft.Row(boxes[:2], spacing=6), ft.Row(boxes[2:], spacing=6)], spacing=4)



    def _number(self, key: str, top: int, hint: str = "-") -> ft.TextField:

        def changed(e):

            raw = e.control.value.strip()

            if raw.isdigit() and int(raw) <= top:

                self.chosen[key] = int(raw)

            else:

                self.chosen.pop(key, None)

            t.mark_invalid(e.control, bool(raw) and key not in self.chosen)

            if key == "size":

                self._size_marks(self.chosen.get("size"))
                self._sync_pla_weight()

                render = getattr(self, "_render_za_size_tier", None)

                if render is not None:

                    render()

            self._label()

            self.control.update()

        current = self.chosen.get(key)

        box = t.field(value="" if current is None else str(current), hint=hint, mono=True, digits=True,

                      limit=len(str(top)), on_change=changed)

        self.fields[key] = {key: box}

        return box



    def _stats(self, group: str, title: str, top: int, limit: str, total: int | None = None,

               tip: str = "") -> ft.Control:

        values = self.chosen.setdefault(group, {})

        boxes = []



        def changed(e, stat):

            values = self.chosen.setdefault(group, {})    # Max puts a new dict here

            raw = e.control.value.strip()

            # Allow non-legal sends what the record can store: an EV of 255 past the game's 252/510

            # rules, which stays red and lets PKHeX mark the build.

            allowed = SERVICE.allow_illegal

            ceiling = BYTE_MAX if group == "effort" and allowed else top

            if raw.isdigit() and int(raw) <= ceiling:

                values[stat] = int(raw)

            else:

                values.pop(stat, None)

            over = bool(group == "effort" and allowed and stat in values and (

                values[stat] > top or (total and sum(values.values()) > total)))

            t.mark_invalid(e.control, (bool(raw) and stat not in values) or over)

            if not values:

                self.chosen.pop(group, None)

            else:

                self.chosen[group] = values

            self._label()

            self.control.update()



        self.fields[group] = {}

        for stat, name in STATS:

            # Narrow padding: six boxes share a phone's width and 252 must still fit.

            box = t.field(value=str(values.get(stat, "")), hint="-", mono=True, expand=True,

                          digits=True, limit=3, content_padding=ft.Padding(6, 8, 6, 8),

                          text_align=ft.TextAlign.CENTER,

                          on_change=lambda e, stat=stat: changed(e, stat))

            self.fields[group][stat] = box

            boxes.append(t.labeled_control(name, box, expand=True))

        if not values:

            self.chosen.pop(group, None)

        head_items: list[ft.Control] = [

            t.text(tr('pokemon._e11f55', '{value0} ({value1})', value0=title, value1=limit), 12, t.MUTED,

                   expand=True, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)]

        if group == "ivs":

            # 0 Atk and 0 Spe zero one stat each and combine; 6V sets every stat to 31, so tapping it after

            # them replaces them, as the label reads. Clear sits last, past 6V.

            head_items += [

                t.pill_button(tr('pokemon.ivs_0_atk', '0 Atk'), lambda e: self._zero_iv("atk"),

                              tr('pokemon.ivs_0_atk_tip', 'Attack IV 0.')),

                t.pill_button(tr('pokemon.ivs_0_spe', '0 Spe'), lambda e: self._zero_iv("spe"),

                              tr('pokemon.ivs_0_spe_tip', 'Speed IV 0.')),

                self._max_pill(group, tip),

                t.pill_button(tr('pokemon.ev_clear', 'Clear'), lambda e: self._min("ivs"),

                              tr('pokemon.ivs_clear_tip', "Empty: the encounter's own IVs."))]

        elif group == "effort":

            head_items.append(self._max_pill(group, tip))     # Template, then Clear

            head_items.append(self._min_pill(group))

        else:

            head_items.append(self._min_pill(group))

            head_items.append(self._max_pill(group, tip))

        # The title keeps a line of its own and the pills sit under it, right-aligned: on one row the

        # title shortened to "个体值…" beside them.

        head = ft.Column([ft.Row([head_items[0]]),

                          ft.Row(head_items[1:], spacing=8, wrap=True, run_spacing=6,

                                 alignment=ft.MainAxisAlignment.END)], spacing=6, tight=True,

                         horizontal_alignment=ft.CrossAxisAlignment.STRETCH)   # the rows fill the card,

        # so the pills' END lands at its right edge

        return ft.Column([head, ft.Row(boxes, spacing=6)], spacing=6)



    def _legalize(self, e) -> None:

        """Find a legal build for what the page shows: the encounter it picked at that encounter's own

        levels with each ball PKHeX lists, then every other encounter of the species. The first legal one

        is kept and built."""

        if not self.value.get("species"):

            self._message(tr('pokemon.pick_a_species_first_48ebb5', 'Pick a species first.'), t.RED)

            self.control.update()

            return

        self.build_button.disabled = self.legalize_button.disabled = True

        self._message(tr('pokemon.looking_for_a_legal_build_7a2e51', 'Looking for a legal build...'),

                      t.MUTED, busy=True)

        self.control.update()

        level = int(self.value.get("level") or 0)



        def work():

            try:

                found = self._first_legal(level)

            except Exception as error:      # the search itself failed: say so, the page stays as it was

                message = str(error)
                self.app.ui(lambda: (self._message(message, t.RED), self._unlock()))

                return

            if found is None:

                self.app.ui(lambda: (self._message(tr('pokemon.no_legal_build', 'No legal build is possible.'),

                                                   t.RED), self._unlock()))

                return

            self.app.ui(lambda: self._adopt(found))

        threading.Thread(target=work, daemon=True).start()



    def _unlock(self) -> None:

        """The page takes picks again after a search."""

        self.build_button.disabled = self.legalize_button.disabled = False

        self.control.update()



    def _first_legal(self, level: int) -> dict | None:

        """The picks of the first legal build PKHeX makes, or None: the ball is what usually refuses a page,

        a ball listed for the species but not legal for the encounter the page picked."""

        encounters = list((self.found or {}).get("encounters") or [])

        current = str((self.value.get("options") or {}).get("encounter") or "")

        encounters.sort(key=lambda found: 0 if found["key"] == current else 1)

        listed = [int(ball["id"]) for ball in ((getattr(self.options, "found", None) or {}).get("balls") or [])]

        picked = self.options.chosen.get("ball")

        if str(picked).isdigit() and int(picked) in listed:

            listed = [int(picked)] + [ball for ball in listed if ball != int(picked)]

        if not listed:

            listed = [0]

        tries = 0

        for encounter in encounters or [None]:

            key = encounter["key"] if encounter else current

            shown = level

            if encounter and not SERVICE.allow_illegal:

                low, high = int(encounter["level_min"]), int(encounter["level_max"])

                shown = min(max(shown or low, low), high)

            for ball in listed:

                if tries >= 60:       # a page that nothing fits must not spin: sixty builds is already slow

                    return None

                tries += 1

                options = dict(self.value.get("options") or {})

                options.pop("encounter", None)

                if key:

                    options["encounter"] = key

                if ball:

                    options["ball"] = ball

                try:

                    info = SERVICE.make(self.game, self.value["species"], self.owner(), shown,

                                        bool(self.value.get("shiny")), self.value.get("nickname", ""),

                                        VERSIONS.get(self.version, ""), options, wear_ribbons=False)

                except Exception:      # this pair does not build: the next one may

                    continue

                if info and info.get("legal"):

                    return {"encounter": key, "ball": ball, "level": shown}

        return None



    def _adopt(self, found: dict) -> None:

        """Keep the picks of the legal build and build again, so the card shows the record it makes."""

        self.options.chosen.pop("encounter", None)

        if found.get("encounter"):

            self.options.chosen["encounter"] = found["encounter"]

        if found.get("ball"):

            self.options.chosen["ball"] = found["ball"]

        self.value["options"] = self.options.chosen

        if found.get("level"):

            self.value["level"] = self.level.value = str(found["level"])

            self.level.update()

        self._unlock()

        self._build(None)



    def _clear(self, e) -> None:

        self.chosen.clear()

        self.picker.show_sprite()

        self.picker.load_variants()

        self.picker.ribbons.redraw()

        species, self.loaded_for = self.loaded_for, None

        if species:

            self._load()

        self._label()

        self.control.update()



    def problem(self) -> str:

        """Why the options cannot be sent as they stand, or an empty string. Under Allow non-legal a

        total past the game's cap is sent anyway, red, and PKHeX marks the build."""

        if not SERVICE.allow_illegal and self.total and sum(self.chosen.get("effort", {}).values()) > self.total:

            return tr('pokemon.evs_add_up_to_at_most_641daf', 'EVs add up to at most {value0}.', value0=self.total)

        return ""





FOREIGN_EXTENSIONS = ("pk1", "pk2", "pk4", "pk5", "pk6", "pk7", "pb7", "pk8", "pb8", "pa8", "pk9", "pa9", "ck3", "xk3",

                      "bk4", "rk4", "sk2")   # pokeldn.pokemon.FOREIGN, offered by the file picker

def icon_choices(app, dropdown: ft.Dropdown, names: list[dict], ribbon: bool = False) -> Callable[[str], None] | None:

    """Puts PokeAPI icons on a dropdown of names the helper gave an "icon": the chosen one beside the field, and one

    on every row. A row shows a cached icon at once; the cache downloads the rest in list order (prefetch), and the

    rows redraw after each batch. Returns what to call with the new value, None when no name has an icon."""

    icons = {str(n["id"]): n["icon"] for n in names if n.get("icon")}

    if not icons or app is None:

        return None

    rows = {}



    def fill() -> bool:

        """Gives a row its icon once cached; True when any row changed."""

        changed = False

        for option in t.all_options(dropdown):

            if option.key in icons and option.key not in rows:

                icon = Icon(app, icons[option.key], ribbon, fetch=False)

                if icon.control.content is not None:

                    rows[option.key] = option.leading_icon = icon.control

                    changed = True

        return changed



    def batch():

        def redraw():

            if fill():

                try:

                    dropdown.update()

                except RuntimeError:    # the dropdown left the page

                    pass

        app.ui(redraw)

    fill()

    chosen = Icon(app, icons.get(str(dropdown.value)), ribbon)

    # An empty leading slot still indents the text: the slot is there only for a value with an icon.

    dropdown.leading_icon = chosen.control if str(dropdown.value) in icons else None

    if len(rows) < len(icons):

        # Rows take icons already in memory; a worker reads the rest from disk, then the cache downloads

        # what is still missing. Each redraws the rows (batch).

        cache = chosen.cache

        options = t.all_options(dropdown)

        # A long list (a bag holds a thousand items) would warm a thousand files for a menu nobody opened

        # yet, and every reward row does it again; the chosen icon is the one the page shows.

        if len(options) > 200:

            wanted = [icons[str(dropdown.value)]] if str(dropdown.value) in icons else []

        else:

            wanted = [icons[o.key] for o in options if o.key in icons and o.key not in rows]

        WORKERS.submit(lambda: (cache.warm(wanted), batch(), cache.prefetch(wanted, batch)))



    def show(value) -> None:

        dropdown.leading_icon = chosen.control if str(value) in icons else None

        chosen.show(icons.get(str(value)), update=False)

        try:

            dropdown.update()

        except RuntimeError:

            pass

    return show





NAME_LISTS = {"species": "species", "move": "moves", "item": "items", "ball": "balls", "ribbon": "ribbons",

              "bag": "bag"}     # the items a Sword/Shield gift may carry

EMPTY = "-"





class NamePicker:

    """A searchable list of the species, moves, items or balls a game has, by name; the value is the id."""



    def __init__(self, app, game: str, kind: str, value: str, on_change, optional: bool = True,

                 names: list[dict] | Callable[[], list[dict]] | None = None, only=None, hint: str = "",

                 typeahead: bool = False, exclude=None):

        """`names` replaces the PKHeX list, directly or through a loader run off the UI thread, for a

        game whose ids differ from it; `only` keeps the ids it holds and `exclude` drops the ids it

        names, for items the game cannot give away. `typeahead`: the long item lists are listed only

        as they are searched, not as one menu."""

        self.app, self.game, self.kind, self.optional = app, game, NAME_LISTS[kind], optional

        self.names, self.only, self.exclude, self.hint = names, only, exclude, hint

        self.picked = None     # icon_choices' update, once the names carry icons



        def selected(e):

            if self.picked:

                self.picked(e.control.value)

            on_change("" if e.control.value == EMPTY else e.control.value)

        self.dropdown = (SearchBox(on_pick=selected, hint=tr('pokemon.loading_47d2a5', 'Loading...'), disabled=True)

                         if typeahead else

                         t.dropdown([], None, on_select=selected, enable_filter=True, editable=True, menu_height=320,

                                    hint_text=tr('pokemon.loading_47d2a5', 'Loading...'), disabled=True))

        self.value = value

        self.dropdown.trailing_icon = PixelActivity(tr('pokemon.loading_names_f355e4', 'Loading names'))

        self.control = self.dropdown if isinstance(self.dropdown, ft.Control) else self.dropdown.control

        # A rebuilt row (a reward removed, say) finds the names in memory: it fills at once and starts no

        # worker, so the field never falls back to "Loading..." for a list the page already has.

        known = self.names if isinstance(self.names, list) else None

        if known is None and not callable(self.names):

            known = SERVICE.remembered(self.game, self.kind)

        if known is None:

            threading.Thread(target=self._load, daemon=True).start()

        else:

            self._fill(self._restricted(known))



    def _restricted(self, names: list[dict]) -> list[dict]:

        """The names this picker may offer: `only` keeps the ids it holds, `exclude` drops the rest."""

        if self.only is not None:
            names = [n for n in names if int(n["id"]) in self.only]
        if self.exclude:
            names = [n for n in names if int(n["id"]) not in self.exclude]
        return names



    def _fill(self, names: list[dict] | None) -> None:

        """Puts the options on the dropdown; runs on the UI thread."""

        self.dropdown.trailing_icon = t.pixel_icon("chevron-down", color=t.MUTED)

        if names is None:

            self.dropdown.hint_text = tr('pokemon.unavailable_ca1844', 'Unavailable')

            return

        options = [ft.DropdownOption(key=str(n["id"]), text=n["name"]) for n in names]

        if self.optional:

            options.insert(0, ft.DropdownOption(key=EMPTY, text=tr('pokemon.not_set_4895f7', 'Not set')))

        self.dropdown.options = options

        t.fit_search(self.dropdown)

        keys = [o.key for o in options]
        if str(self.value) in keys:
            self.dropdown.value = str(self.value)
        else:
            self.dropdown.value = EMPTY if self.optional else (keys[0] if keys else None)

        self.picked = icon_choices(self.app, self.dropdown, names, ribbon=self.kind == "ribbons")

        self.dropdown.hint_text = self.hint or tr('pokemon.search_49c266', 'Search')

        self.dropdown.disabled = False



    def _load(self) -> None:

        try:

            names = self.names() if callable(self.names) else self.names

            if names is None:

                names = SERVICE.names(self.game, self.kind)

        except Exception:

            names = None

        if names is not None:

            names = self._restricted(names)



        def show():

            self._fill(names)

            try:

                self.dropdown.update()

            except RuntimeError:  # A dynamic editor may have removed this picker while names loaded.

                pass

        self.app.ui(show)





# The Let's Go link code picker, in its order (pokeldn.lgpe.session.CODE_PICKER): national dex numbers

# for the sprites and the names shown under them.

CODE_SPECIES = (25, 133, 1, 4, 7, 16, 10, 19, 39, 50)

CODE_NAMES = (tr('pokemon.pikachu_a7c280', 'Pikachu'), tr('pokemon.eevee_2df869', 'Eevee'), tr('pokemon.bulbasaur_41c74c', 'Bulbasaur'), tr('pokemon.charmander_f438cb', 'Charmander'), tr('pokemon.squirtle_f1ac88', 'Squirtle'),

              tr('pokemon.pidgey_a04203', 'Pidgey'), tr('pokemon.caterpie_12e8a7', 'Caterpie'), tr('pokemon.rattata_302ab8', 'Rattata'), tr('pokemon.jigglypuff_1bbcc9', 'Jigglypuff'), tr('pokemon.diglett_44bf8b', 'Diglett'))

CODE_TILE = MINI + 2 * EDGE





class LinkCodePicker:

    """Let's Go's link code: three slots, each filled from the ten Pokemon of the console's picker.

    The value is the three English names, comma-separated, as `--code` takes them."""



    def __init__(self, app, value: str, on_change):

        self.app, self.on_change = app, on_change

        self.picks = parse_code(value)

        self.sprites = SpritePool(app)

        self.open: int | None = None

        self.slots = ft.Row(spacing=10)

        self.grid = ft.Column(spacing=6, visible=False, tight=True)

        self.control = ft.Column([self.slots, self.grid], spacing=12, tight=True)

        self._render(update=False)



    def _tile(self, index: int | None, label: str, on_click, selected: bool = False, slot=None) -> ft.Control:

        # The name stays under the sprite: a sprite never downloaded shows only a placeholder.

        species = CODE_SPECIES[index] if index is not None else 0

        art = (self.sprites.get(slot, species, size=MINI) if index is not None else

               ft.Container(t.pixel_icon("plus", color=t.FAINT), width=CODE_TILE, height=CODE_TILE,

                            alignment=ft.Alignment.CENTER, border=ft.Border.all(EDGE, t.DIVIDER),

                            border_radius=10))

        return ft.Container(

            ft.Column([art, t.text(label, 11, t.TEXT if index is not None else t.FAINT,

                                   max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)],

                      spacing=4, tight=True, horizontal_alignment=ft.CrossAxisAlignment.CENTER),

            width=CODE_TILE + 28, padding=ft.Padding(4, 6, 4, 6), border_radius=10,

            bgcolor=t.SELECTED if selected else None, on_click=on_click, ink=True)



    def _render(self, update: bool = True) -> None:

        self.sprites.sweep()

        self.slots.controls = [

            self._tile(pick, CODE_NAMES[pick] if pick is not None else tr('pokemon.slot_5f798c', 'Slot {value0}', value0=n + 1),

                       lambda e, n=n: self._toggle(n), selected=self.open == n, slot=('slot', n))

            for n, pick in enumerate(self.picks)]

        self.grid.visible = self.open is not None

        # Two rows of five, as the console lays its picker out.

        tiles = [] if self.open is None else [

            self._tile(i, name, lambda e, i=i: self._choose(i), selected=self.picks[self.open] == i, slot=('pick', i))

            for i, name in enumerate(CODE_NAMES)]

        self.grid.controls = [ft.Row(tiles[r:r + 5], spacing=6) for r in range(0, len(tiles), 5)]

        if update:

            try:

                self.control.update()

            except RuntimeError:    # not on the page yet

                pass



    def _toggle(self, slot: int) -> None:

        self.open = None if self.open == slot else slot

        self._render()



    def _choose(self, index: int) -> None:

        self.picks[self.open] = index

        empty = [n for n, pick in enumerate(self.picks) if pick is None]

        self.open = empty[0] if empty else None

        self._render()

        self.on_change(code_value(self.picks))





def parse_code(value) -> list[int | None]:

    """The three slots of a saved `--code` value; a slot that does not read is empty."""

    parts = [p for p in str(value or "").split(",")][:3]

    picks: list[int | None] = []

    for part in parts + [""] * (3 - len(parts)):

        try:

            picks.append(code_picks([part, 0, 0])[0] if part.strip() else None)

        except ValueError:

            picks.append(None)

    return picks





def code_value(picks: list[int | None]) -> str:

    return ",".join(CODE_PICKER[p] if p is not None else "" for p in picks)
