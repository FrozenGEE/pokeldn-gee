import json
import os
import random
import threading

import flet as ft

from gui import theme as t
from gui.localization import SERVICE, translate
from gui.views.pokemon import MARKING_GLYPHS, NamePicker, icon_choices
from gui.views.sprites import MINI, Sprite
from pokeldn.app.dex_items import (
    DEFAULT_DEX_HELD_ITEM,
    DEX_GAME_HELD_EXTRAS,
    DEX_HELD_ITEM_IDS,
    DEX_HELD_ITEM_ORDER,
    DEX_ZA_BALL_IDS,
    GENDER_DIFF_SPECIES,
    PLA_BALL_IDS,
    RANDOM_DEX_HELD_ITEM,
    size_class_of,
    size_classes,
)
from pokeldn.app.dex_progress import dex_entries, pla_dex_entries, target_units
from pokeldn.app import atomic
from pokeldn.app.i18n import t as tr
from pokeldn.app.paths import DATA

DEX_PROGRESS = DATA / "za-dex-progress.json"
DEX_GRID_PAGE_SIZE = 30

# PKHeX 的形态名在未加载中文语言包时是英文；这里给全图鉴涉及的形态一个中文兜底。
_FORM_NAMES_ZH = {
    "Heat": "加热", "Wash": "清洗", "Frost": "结冰", "Fan": "旋转", "Mow": "切割",
    "Small": "小颗种", "Medium": "中颗种", "Large": "大颗种", "Jumbo": "巨颗种",
    "Yellow": "黄色", "Orange": "橙色", "Blue": "蓝色", "White": "白色", "Eternal": "永恒",
    "Heart": "心形造型", "Star": "星形造型", "Diamond": "菱形造型",
    "Debutante": "淑女造型", "Matron": "贵妇造型", "Dandy": "绅士造型",
    "La Reine": "女王造型", "Kabuki": "歌舞伎造型", "Pharaoh": "国王造型",
    "Hisui": "洗翠的样子",
}


class _Toggle(ft.Container):
    """A compact switch whose on/off states keep the same visual size."""

    def __init__(self, value: bool, on_change, disabled: bool = False):
        self._value = bool(value)
        self._on_change = on_change
        self._disabled = bool(disabled)
        super().__init__(
            width=44, height=24, border_radius=12,
            padding=ft.Padding(3, 3, 3, 3),
            alignment=ft.Alignment(1, 0) if self._value else ft.Alignment(-1, 0),
            bgcolor=t.BLUE if self._value else "#3A3A3C",
            opacity=0.45 if self._disabled else 1.0,
            on_click=self._clicked,
            content=ft.Container(width=18, height=18, border_radius=9, bgcolor="#FFFFFF"),
        )

    @property
    def value(self) -> bool:
        return self._value

    @value.setter
    def value(self, value: bool) -> None:
        self._value = bool(value)
        self.alignment = ft.Alignment(1, 0) if self._value else ft.Alignment(-1, 0)
        self.bgcolor = t.BLUE if self._value else "#3A3A3C"

    def _clicked(self, ev) -> None:
        if self._disabled:
            return
        self.value = not self._value
        try:
            self.update()
        except Exception:
            pass
        self._on_change(ev)

    def set_disabled(self, disabled: bool) -> None:
        self._disabled = bool(disabled)
        self.opacity = 0.45 if self._disabled else 1.0
        try:
            self.update()
        except Exception:
            pass


def _marks_state(raw):
    if isinstance(raw, (list, tuple)):
        values = []
        for item in list(raw)[:6]:
            try:
                value = int(item)
            except (TypeError, ValueError):
                value = 0
            values.append(value if value in (0, 1, 2) else 0)
        return values + [0] * (6 - len(values))
    raw = str(raw or "random")
    return raw if raw in ("random", "none", "blue", "red") else "random"


class ItemQueue:
    """Full Z-A Pokedex exchange: one carried item, progress remembered per Dex number."""

    def __init__(self, app, game: str, value, on_change):
        self.app, self.game, self.on_change = app, game, on_change
        self.is_pla = game == "pla"
        self.held_ids = DEX_HELD_ITEM_IDS | set(DEX_GAME_HELD_EXTRAS.get(game, ()))
        self.is_preview = game not in ("za", "pla", "sv", "swsh", "bdsp", "lgpe")
        self._has_alpha = self.game in ("za", "pla")
        self.progress_path = DATA / f"{game}-dex-progress.json"
        if isinstance(value, dict):
            def number_text(key):
                raw = value.get(key)
                return "" if raw in (None, "") else str(raw)
            state = {
                "item": int(value.get("item") or 0),
                "next": int(value.get("next") or 1),
                "alpha": str(value.get("alpha") or "no"),
                "size": number_text("size"),
                "size_mode": str(value.get("size_mode") or ""),
                "six": bool(value.get("six")),
                "level": ("max" if str(value.get("level") or "") in ("max", "100")
                          else ("min" if str(value.get("level") or "") == "min" else "random")),
                "marks": _marks_state(value.get("marks")),
                "gender": str(value.get("gender") or "male"),
                "shiny": bool(value.get("shiny")),
                "ball": int(value.get("ball") or 0) if int(value.get("ball") or 0) > 0 else -1,
                "single": bool(value.get("single")),
                "single_count": str(value.get("single_count") or "1").strip() or "1",
                "gender_diff": bool(value.get("gender_diff")),
            }
        elif isinstance(value, list):  # old item-trade queue
            state = {
                "item": int((value[0] or {}).get("item") or 0) if value else 0, "next": 1,
                "alpha": "no", "size": "", "six": False, "level": "random",
                "size_mode": "random",
                "marks": "random", "gender": "male", "shiny": False, "ball": -1,
                "single": False,
                "single_count": "1",
                "gender_diff": False,
            }
        else:
            state = {
                "item": 0, "next": 1, "alpha": "no", "size": "", "six": False,
                "size_mode": "random",
                "level": "random", "marks": "random", "gender": "male", "shiny": False,
                "ball": -1,
                "single": False,
                "single_count": "1",
                "gender_diff": False,
            }
        if state["alpha"] not in ("yes", "no") or not self._has_alpha:
            state["alpha"] = "no"
        self.size_classes = size_classes(game)
        self.size_values = {key: value for key, _label, _low, _high, value in self.size_classes}
        size_keys = ("random",) + tuple(self.size_values)
        if state["alpha"] == "yes":
            state["size"] = "255"
            state["size_mode"] = size_class_of(game, 255)
        elif state.get("size_mode") in ("min", "mid", "max"):
            state["size_mode"] = {"min": self.size_classes[0][0], "mid": "m",
                                  "max": self.size_classes[-1][0]}[state["size_mode"]]
        elif state.get("size_mode") not in size_keys:
            size_text = str(state.get("size") or "").strip()
            state["size_mode"] = (size_class_of(game, int(size_text))
                                  if size_text.isdigit() and int(size_text) <= 255 else "random") or "random"
        if state["size_mode"] == "random" and not str(state.get("size") or "").strip():
            state["size"] = str(random.randint(0, 255))
        # Whatever produced the scale (a roll, a saved value, Alpha's 255), the class row always
        # ticks the class that scale actually falls in.
        state["size_mode"] = self._size_tier(str(state.get("size") or ""))
        if state["gender"] not in ("male", "female", "random"):
            state["gender"] = "male"
        if self.is_pla:
            state["item"] = 0
        elif state["item"] != RANDOM_DEX_HELD_ITEM and state["item"] not in self.held_ids:
            state["item"] = DEFAULT_DEX_HELD_ITEM
        count_text = str(state.get("single_count") or "").strip()
        if not count_text.isdigit():
            count_text = "1"
        state["single_count"] = str(max(1, min(999, int(count_text))))
        self.state = state
        self.value = state
        self.entries = []
        try:
            if self.is_pla:
                self.entries = pla_dex_entries(SERVICE)
            elif self.game == "za":
                self.entries = SERVICE.dex("za") or []
            else:
                self.entries = dex_entries(SERVICE, self.game)
            self.total = len(self.entries) or (242 if self.is_pla else 364)
        except Exception:
            self.entries = []
            self.total = 242 if self.is_pla else 364
        self._units_cache = {}
        self._form_cache = {}
        self._ratio_cache = {}
        try:
            self.names = [] if self.is_pla else (SERVICE.names(game, "held") or [])
        except Exception:
            self.names = []
        ball_ids = PLA_BALL_IDS if self.is_pla else DEX_ZA_BALL_IDS
        try:
            self.ball_names = [
                n for n in (SERVICE.names(game, "balls") or [])
                if int(n.get("id") or 0) in ball_ids
            ]
        except Exception:
            self.ball_names = []
        try:
            self.form_names = {
                int(n.get("id") or 0): str(n.get("name") or "").strip()
                for n in (SERVICE.names(game, "forms") or [])
            }
        except Exception:
            self.form_names = {}
        if self.is_pla:
            self.item_names = []
            self.picker = None
        else:
            extra_ids = DEX_GAME_HELD_EXTRAS.get(game, ())
            all_ids = DEX_HELD_ITEM_IDS | set(extra_ids)
            by_id = {int(n.get("id") or 0): n for n in self.names
                     if int(n.get("id") or 0) in all_ids}
            order = DEX_HELD_ITEM_ORDER
            if extra_ids:
                # The game's money item stands where Big Nugget (581) would.
                order = (DEX_HELD_ITEM_ORDER[:DEX_HELD_ITEM_ORDER.index(581)]
                         + tuple(extra_ids) + DEX_HELD_ITEM_ORDER[DEX_HELD_ITEM_ORDER.index(581):])
            allowed_names = [by_id[i] for i in order if i in by_id]
            known = {int(n.get("id") or 0) for n in allowed_names}
            allowed_names += [n for n in self.names
                              if int(n.get("id") or 0) in all_ids
                              and int(n.get("id") or 0) not in known]
            random_name = tr("pokemon.dex_random", "Random")
            self.item_names = [{"id": RANDOM_DEX_HELD_ITEM, "name": random_name}] + allowed_names
            self.picker = NamePicker(app, game, "item", str(state["item"]), self._picked,
                                     optional=False, names=self.item_names, typeahead=False)
        self.target_text = t.text("", 12 if t.compact else 13, no_wrap=True, max_lines=1)
        self.counts_text = t.text("", 11, t.MUTED, no_wrap=True, max_lines=1)
        self.target_box = ft.Column([self.target_text, self.counts_text],
                                    spacing=0, tight=True)
        self.dex_field = t.field(hint=tr("pokemon.dex_change_hint", "图鉴号 (1-364)"),
                                 value="1", digits=True, limit=3, width=120,
                                 disabled=False)
        self.dex_field.hint_text = tr("pokemon.dex_change_hint_range", "图鉴号 (1-{n})",
                                      n=self.total)
        self.dex_field.on_change = self._typed
        self.dex_field.on_submit = self._apply
        self.dex_minus = t.button("◀", lambda e: self._step_dex(-1), expand=True)
        self.dex_plus = t.button("▶", lambda e: self._step_dex(1), expand=True)
        self.variant_field = t.field(hint=tr("pokemon.dex_variant_hint", "多形态"),
                                     value="", digits=True, limit=2, width=120,
                                     disabled=True)
        self.variant_field.on_change = self._typed
        self.variant_field.on_submit = self._apply
        self.variant_minus = t.button("◀", lambda e: self._step_variant(-1), expand=True)
        self.variant_plus = t.button("▶", lambda e: self._step_variant(1), expand=True)
        self.variant_grid_button = t.icon_button(
            "package", self._open_species_grid,
            tooltip=tr("pokemon.species_grid_choose", "Choose from a grid"))
        self.single_field = _Toggle(bool(state.get("single")), self._single_changed)
        self.single_control = ft.Row([
            t.text(tr("pokemon.dex_single", "单体循环交换"), 11, t.MUTED),
            self.single_field,
        ], spacing=6, tight=True, vertical_alignment=ft.CrossAxisAlignment.CENTER)
        self.single_count_field = t.field(
            hint=tr("pokemon.dex_single_count", "次数"),
            value=state["single_count"], digits=True, limit=3, width=64,
            on_change=self._single_count_changed)
        self.single_count_label = t.text(tr("pokemon.dex_single_count", "次数"), 11, t.MUTED)
        self.single_loop_control = ft.Row([
            self.single_control, self.single_count_label, self.single_count_field,
        ], spacing=6, tight=True, vertical_alignment=ft.CrossAxisAlignment.CENTER)
        self.gender_diff_field = _Toggle(
            bool(state.get("gender_diff")), self._gender_diff_changed)
        self.gender_diff_control = ft.Row([
            t.text(tr("pokemon.dex_gender_diff", "雌雄差异"), 11, t.MUTED),
            self.gender_diff_field,
        ], spacing=6, tight=True, vertical_alignment=ft.CrossAxisAlignment.CENTER)
        self.shiny_field = _Toggle(bool(state.get("shiny")), self._shiny_changed)
        self.shiny_control = ft.Row([
            t.text(tr("pokemon.dex_shiny", "Prefer shiny"), 11, t.MUTED),
            self.shiny_field,
        ], spacing=6, tight=True, vertical_alignment=ft.CrossAxisAlignment.CENTER)
        self.note = t.text("", 12, t.RED)
        self.alpha_field = t.choice_field(
            [("yes", tr("pokemon.dex_yes", "Yes")),
             ("no", tr("pokemon.dex_no", "No"))],
            state["alpha"], self._alpha_changed)
        self._size_before_alpha = (str(state.get("size_mode") or "random"),
                                   str(state.get("size") or ""))
        self.size_field = t.field(
            value=state["size"], hint=tr("pokemon.dex_random", "Random"),
            digits=True, limit=3, on_change=self._size_field_changed)
        self.size_field.expand = True
        if state["alpha"] == "yes":
            self.size_field.disabled = True
        self.six_field = t.choice_field(
            [("random", tr("pokemon.dex_random", "Random")), ("yes", "6V")],
            "yes" if state["six"] else "random", self._six_changed)
        self.level_field = t.choice_field(
            [("random", tr("pokemon.dex_random", "Random")),
             ("min", tr("pokemon.dex_min_level", "Min level")),
             ("max", tr("pokemon.dex_max_level", "Max level"))],
            state["level"], self._option("level"))
        self.mark_buttons = []
        mark_tools = [
            t.pill_button(tr("pokemon.markings_preset", "Preset"), lambda e: self._marks_preset(),
                          tr("pokemon.markings_preset_tip", "Settings' default markings")),
            t.pill_button(tr("pokemon.markings_blue", "All blue"), lambda e: self._marks_choice("blue")),
            t.pill_button(tr("pokemon.markings_red", "All red"), lambda e: self._marks_choice("red")),
            t.pill_button(tr("pokemon.clear_83b12c", "Clear"), lambda e: self._marks_choice("none")),
        ]
        for index, glyph in enumerate(MARKING_GLYPHS):
            self.mark_buttons.append(ft.Container(
                t.text(glyph, 20, t.FAINT), width=38, height=34, border_radius=8,
                alignment=ft.Alignment.CENTER,
                on_click=lambda e, i=index: self._mark_tap(i)))
        self.marks_control = ft.Column([
            ft.Row([t.text(tr("pokemon.dex_marks", "Markings"), 12, t.MUTED, expand=True),
                    *mark_tools], spacing=6, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ft.Row(self.mark_buttons, spacing=8),
        ], spacing=6)
        self.size_options = [
            (key, label) for key, label, _low, _high, _value in self.size_classes
        ]
        self.size_random = t.pill_button(
            tr("pokemon.random_pill", "Random"), self._size_random,
            tr("pokemon.weight_random_tip", "The encounter's own roll"))
        self.size_random.disabled = state["alpha"] == "yes"
        self.size_choice_slot = ft.Container(expand=True)
        self._render_size_choice()
        self.size_control = self.size_choice_slot
        # 与其他字段一样撑满网格单元；不要固定宽度，否则三段按钮比旁边控件窄一截。
        self.gender_choice_slot = ft.Container()
        self._render_gender_choice()
        ball_options = [("random", tr("pokemon.dex_random", "Random"))] + [
            (str(n["id"]), n["name"]) for n in self.ball_names
        ]
        self.ball_field = t.dropdown(
            ball_options, str(state["ball"]) if state["ball"] > 0 else "random",
            on_select=self._ball_changed, menu_height=320)
        self._ball_icons = icon_choices(getattr(self, "app", None), self.ball_field,
                                        self.ball_names)
        cells = [
            t.labeled_control(tr("pokemon.dex_gender", "Gender"), self.gender_choice_slot, expand=True),
            t.labeled_control(tr("pokemon.ball_ae5859", "Ball"), self.ball_field, expand=True),
            t.labeled_control(tr("pokemon.dex_level_toggle", "Level"), self.level_field, expand=True),
            *([t.labeled_control(tr("pokemon.dex_alpha", "Alpha"), self.alpha_field, expand=True)]
              if self._has_alpha else []),
            t.labeled_control(tr("pokemon.dex_six", "6V"), self.six_field, expand=True),
            t.labeled_control(tr("pokemon.dex_size", "Size (0-255)"), self.size_field,
                              trailing=self.size_random, expand=True),
        ]
        self.options = ft.Column([
            t.field_grid(cells, 150, max_columns=3),
            self.size_control,
            self.marks_control,
        ], spacing=10)
        top_row = ft.Row([self.gender_diff_control, self.shiny_control,
                          self.single_loop_control],
                         spacing=6, wrap=True,
                         vertical_alignment=ft.CrossAxisAlignment.CENTER)
        top_row.controls = [c for c in top_row.controls if c is not None]
        self.control = ft.Column([
            *([] if self.picker is None else [self.picker.control]),
            self.target_box,
            ft.Row([
                ft.Column([
                    self.dex_field,
                    ft.Row([self.dex_minus, self.dex_plus], spacing=6, width=120),
                ], spacing=6),
                ft.Column([
                    ft.Row([
                        self.variant_field,
                        self.variant_grid_button,
                    ], spacing=6, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                    ft.Row([self.variant_minus, self.variant_plus], spacing=6, width=120),
                ], spacing=6),
            ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.START),
            top_row,
            self.note,
            self.options,
        ], spacing=8)
        self._paint_marks()
        threading.Thread(target=self._initial_render, daemon=True).start()

    def _initial_render(self) -> None:
        """The first render lists every unit, which costs hundreds of PKHeX
        round trips on the national-dex games; keep it off the interface thread
        so the page opens instead of freezing."""
        try:
            self._render()
        except Exception:
            pass

    def _option(self, key):
        def changed(value) -> None:
            self.state[key] = value
            self.on_change(self.state)
            self._render()
        return changed

    def _number_option(self, key):
        def changed(ev) -> None:
            self.state[key] = (ev.control.value or "").strip()
            self.on_change(self.state)
        return changed

    def _render_size_choice(self) -> None:
        disabled = self.state.get("alpha") == "yes"
        self.size_choice_slot.content = t.choice_field(
            self.size_options, self.state.get("size_mode", "random"),
            self._size_mode_changed, disabled=disabled)
        try:
            self.size_choice_slot.update()
        except Exception:
            pass

    def _size_random(self, _e=None) -> None:
        """The blue Random pill on Size's label line rolls a scale and ticks the class it lands in.
        The capsule stays out of the classes' row so the classes are not squeezed onto one line."""
        if self.state.get("alpha") == "yes":
            return
        value = str(random.randint(0, 255))
        self.state["size"] = value
        self.state["size_mode"] = self._size_tier(value)
        self.size_field.value = value
        self.size_field.update()
        self.on_change(self.state)
        self._render_size_choice()

    def _size_mode_changed(self, key: str) -> None:
        if self.state.get("alpha") == "yes":
            return
        if key == "random":
            return self._size_random()
        value = str(self.size_values.get(key, ""))
        self.state["size_mode"] = key
        self.state["size"] = value
        self.size_field.value = value
        self.size_field.update()
        self.on_change(self.state)
        self._render_size_choice()

    def _size_tier(self, value: str) -> str:
        """The size class a scale value falls in for this game, or random when it is not a value at all."""
        if not value.isdigit() or int(value) > 255:
            return "random"
        return size_class_of(self.game, int(value)) or "random"

    def _size_field_changed(self, e) -> None:
        """Typing a scale ticks the matching size class, as pressing Random does for its roll."""
        if self.state.get("alpha") == "yes":
            return
        raw = (e.control.value or "").strip()
        value = str(int(raw)) if raw.isdigit() and int(raw) <= 255 else ""
        self.state["size"] = value
        self.state["size_mode"] = self._size_tier(value)
        self._render_size_choice()
        self.on_change(self.state)

    def _alpha_changed(self, value) -> None:
        previous = self.state.get("alpha")
        if value == "yes":
            if previous != "yes":
                self._size_before_alpha = (str(self.state.get("size_mode") or "random"),
                                           str(self.state.get("size") or ""))
            self.state["size_mode"] = size_class_of(self.game, 255)
            self.state["size"] = "255"
            self.size_field.value = "255"
            self.size_field.disabled = True
        else:
            if previous == "yes":
                mode, size = self._size_before_alpha
                self.state["size_mode"] = mode
                self.state["size"] = size
                self.size_field.value = size
            self.size_field.disabled = False
        self.state["alpha"] = value
        self.size_random.disabled = value == "yes"
        self._render_size_choice()
        self.size_field.update()
        t.redraw(self.size_random)
        self.on_change(self.state)

    def _six_changed(self, value) -> None:
        self.state["six"] = value == "yes"
        self.on_change(self.state)

    def _mark_values(self):
        marks = self.state.get("marks")
        if isinstance(marks, list):
            return list(marks[:6]) + [0] * (6 - len(marks[:6]))
        if marks == "blue":
            return [1] * 6
        if marks == "red":
            return [2] * 6
        return [0] * 6

    def _paint_marks(self) -> None:
        values = self._mark_values()
        for index, button in enumerate(self.mark_buttons):
            value = values[index]
            tint = t.FAINT if value == 0 else (t.RED if value == 2 else t.BLUE)
            button.content.color = tint
            button.bgcolor = (ft.Colors.with_opacity(0.06, "#FFFFFF") if value == 0
                              else ft.Colors.with_opacity(0.16, tint))
        try:
            self.marks_control.update()
        except Exception:
            pass

    def _mark_tap(self, index: int) -> None:
        values = self._mark_values()
        values[index] = (values[index] + 1) % 3
        self.state["marks"] = values
        self._paint_marks()
        self.on_change(self.state)

    def _marks_choice(self, key: str) -> None:
        self.state["marks"] = key
        self._paint_marks()
        self.on_change(self.state)

    def _marks_preset(self) -> None:
        settings = getattr(self.app, "settings", None)
        choice = int(getattr(settings, "default_markings", 0) or 0)
        if choice == 3:
            pattern = list(getattr(settings, "custom_markings", []) or [])
            pattern += [0] * (6 - len(pattern))
            values = [int(v) for v in pattern[:6]]
        else:
            values = [choice] * 6
        self.state["marks"] = values
        self._paint_marks()
        self.on_change(self.state)

    def _shiny_changed(self, ev) -> None:
        self.state["shiny"] = bool(self.shiny_field.value)
        self.on_change(self.state)

    def _ball_changed(self, ev) -> None:
        try:
            picked = int(ev.control.value or 0)
            self.state["ball"] = picked if picked > 0 else -1
        except (TypeError, ValueError):
            self.state["ball"] = -1
        if self._ball_icons:
            self._ball_icons(str(self.state["ball"]) if self.state["ball"] > 0 else "")
        self.on_change(self.state)

    def _gender_ratio_for(self, species, form) -> int:
        try:
            return int(SERVICE.gender_ratio(self.game, int(species or 0),
                                            int(form or 0)))
        except Exception:
            return 255

    def _render_gender_choice(self, unit=None) -> None:
        gender = str(self.state.get("gender") or "male")
        disabled = False
        if unit is not None:
            ratio = self._gender_ratio_for(unit.get("species"), unit.get("form"))
            if ratio == 0:
                gender, disabled = "male", True
            elif ratio == 254:
                gender, disabled = "female", True
            elif ratio == 255:
                gender, disabled = "random", True
        self.gender_choice_slot.content = t.choice_field(
            [("random", tr("pokemon.dex_random", "Random")),
             ("male", tr("pokemon.dex_male", "Male")),
             ("female", tr("pokemon.dex_female", "Female"))],
            gender, self._gender_choice_changed,
            disabled=disabled)
        self.gender_choice_slot.opacity = 0.45 if disabled else 1.0
        try:
            self.gender_choice_slot.update()
        except Exception:
            pass

    def _gender_choice_changed(self, value) -> None:
        self.state["gender"] = value
        self.on_change(self.state)
        self._render()

    def _units_for(self, data, gender_choice):
        traded_key = tuple(str(value) for value in (data.get("traded") or []))
        gender_diff = bool(self.state.get("gender_diff"))
        key = (self.game, str(gender_choice), traded_key, gender_diff)
        if key not in self._units_cache:
            try:
                trainer = self.app.settings.trainer(self.game)
            except Exception:
                trainer = {"ot": "POKELDN", "tid": 0, "sid": 0,
                           "language": 2, "gender": 0}
            self._units_cache[key] = self._annotate(target_units(
                self.entries, SERVICE, trainer, traded_key,
                game=self.game, gender_diff=gender_diff, multi_form=True,
                gender_choice=str(gender_choice),
                form_cache=self._form_cache, ratio_cache=self._ratio_cache))
        return self._units_cache[key]

    def _annotate(self, units):
        by_dex = {}
        for unit in units:
            by_dex.setdefault(int(unit["dex"]), []).append(unit)
        out = []
        for unit in units:
            dex = int(unit["dex"])
            same = by_dex[dex]
            ordered = sorted(
                same,
                key=lambda u: (0 if not u.get("supplement") else
                               (1 if u.get("supplement") == "gender" else 2)))
            if not unit.get("supplement"):
                variant = 0
            elif unit.get("supplement") == "multi":
                variant = 1 + sum(1 for u in ordered[:ordered.index(unit)]
                                  if u.get("supplement") == "multi")
            else:
                variant = 0
            out.append({**unit, "variant": variant, "kind": unit.get("supplement")})
        return out

    def _variant_units(self, units, dex):
        return [u for u in units
                if int(u["dex"]) == int(dex) and int(u.get("variant", 0)) > 0]

    def _find_unit(self, units, dex, variant):
        for index, unit in enumerate(units, 1):
            if int(unit["dex"]) == int(dex) and int(unit.get("variant", 0)) == int(variant):
                return index, unit
        return None, None

    def _refresh_variant(self, units, dex):
        count = len(self._variant_units(units, dex))
        has = count > 0
        self.variant_field.disabled = not has
        self.variant_minus.disabled = not has
        self.variant_plus.disabled = not has
        if has:
            pattern = (f"^[1-{count}]?$" if count <= 9
                       else r"^(?:[1-9][0-9]?)?$")
            self.variant_field.input_filter = ft.InputFilter(pattern)
        else:
            self.variant_field.input_filter = ft.InputFilter("^$")
        if (not has or self._variant_number(self.variant_field.value) > count) and self.variant_field.value:
            self.variant_field.value = ""
        try:
            self.variant_field.update()
            self.variant_minus.update()
            self.variant_plus.update()
        except Exception:
            pass
        return has

    def _progress(self):
        if self.is_preview:
            data = {}
        else:
            try:
                data = json.loads(self.progress_path.read_text(encoding="utf-8"))
                if not isinstance(data, dict):
                    data = {}
            except Exception:
                data = {}
        gender = str(self.state.get("gender") or "male")
        single = bool(self.state.get("single"))
        units = self._units_for(data, gender)
        total = len(units) or self.total
        completed = sum(1 for unit in units if unit.get("complete"))
        done = bool(units) and completed >= total and not single
        next_unit = None
        if units and not done:
            try:
                cursor = int(data.get("next") or self.state.get("next") or 1)
            except (TypeError, ValueError):
                cursor = 1
            cursor = max(1, min(total, cursor))
            if single:
                next_unit = units[cursor - 1]
            else:
                candidates = [u for index, u in enumerate(units, 1)
                              if index >= cursor and not u.get("complete")]
                if not candidates:
                    candidates = [u for u in units if not u.get("complete")]
                next_unit = candidates[0] if candidates else units[0]
        return data, units, next_unit, completed, total, done

    def _dex_name(self, n: int) -> str:
        if 1 <= n <= len(self.entries):
            name = str((self.entries[n - 1] or {}).get("name") or "").strip()
            if name:
                return translate(name)
        return tr("pokemon.dex_unknown", "Pokemon #{n}", n=n)

    def _form_name(self, species, form) -> str:
        key = (int(species or 0) << 8) | int(form or 0)
        name = str(self.form_names.get(key) or "").strip()
        return _FORM_NAMES_ZH.get(name, name)

    def _form_text(self, species, form) -> str:
        form = int(form or 0)
        name = self._form_name(species, form)
        return f"{form}.{name}" if name else str(form)

    def _short_form_name(self, species, form) -> str:
        name = self._form_name(species, form)
        if name.endswith("的样子"):
            name = name[:-3]
        return name

    def _variant_text(self, unit) -> str:
        variant = int(unit.get("variant", 0))
        return str(variant) if variant > 0 else ""

    @staticmethod
    def _variant_number(text) -> int:
        digits = ""
        for ch in str(text or "").strip():
            if ch.isdigit():
                digits += ch
            else:
                break
        return int(digits) if digits else 0

    def _gender_code(self, unit) -> int:
        if int(unit.get("species") or 0) not in GENDER_DIFF_SPECIES:
            return 0
        return {"male": 1, "female": 2}.get(str(self.state.get("gender") or "male"), 0)

    def _gender_label(self, unit) -> str:
        species = int(unit.get("species") or 0)
        form = int(unit.get("form") or 0)
        ratio = self._gender_ratio_for(species, form)
        if ratio == 255:
            return tr("pokemon.dex_genderless", "无性别")
        if ratio == 0:
            return tr("pokemon.dex_male", "Male")
        if ratio == 254:
            return tr("pokemon.dex_female", "Female")
        gender = unit.get("gender")
        if gender == 0:
            return tr("pokemon.dex_male", "Male")
        if gender == 1:
            return tr("pokemon.dex_female", "Female")
        choice = str(self.state.get("gender") or "male")
        if choice == "male":
            return tr("pokemon.dex_male", "Male")
        if choice == "female":
            return tr("pokemon.dex_female", "Female")
        return tr("pokemon.dex_random", "Random")

    def _counts(self, units) -> dict:
        counts = {"base": [0, 0], "gender": [0, 0], "multi": [0, 0]}
        for unit in units:
            kind = str(unit.get("supplement") or "base")
            if kind not in counts:
                kind = "base"
            counts[kind][1] += 1
            if unit.get("complete"):
                counts[kind][0] += 1
        return {k: (v[0], v[1]) for k, v in counts.items()}

    def _target_lines(self, unit, completed: int, total: int, done: bool, counts=None):
        counts = counts or {}
        b = counts.get("base", (0, 0))
        g = counts.get("gender", (0, 0))
        m = counts.get("multi", (0, 0))
        counters = tr("pokemon.dex_counters", "本体 {b}/{B} · 雌雄差异 {g}/{G} · 多形态 {m}/{M}",
                      b=b[0], B=b[1], g=g[0], G=g[1], m=m[0], M=m[1])
        if done:
            return (tr("pokemon.dex_complete", "Pokedex exchange complete ({total}/{total})",
                       total=total), counters)
        if unit is None:
            return ("", counters)
        n = int(unit["dex"])
        name = self._dex_name(n)
        form = int(unit.get("form") or 0)
        if form:
            short = self._short_form_name(unit.get("species"), form)
            if short:
                name += f"·{short}"
        gender_label = self._gender_label(unit)
        if gender_label:
            name += f"·{gender_label}"
        text = tr("pokemon.dex_change_target", "Next: No.{n:03d} {name}",
                  n=n, name=name)
        return (text, counters)

    def _target_text(self, unit, completed: int, total: int, done: bool, counts=None) -> str:
        return self._target_lines(unit, completed, total, done, counts)[0]

    def _render(self) -> None:
        data, units, unit, completed, total, done = self._progress()
        counts = self._counts(units)
        self.target_text.value, self.counts_text.value = self._target_lines(
            unit, completed, total, done, counts)
        self._render_gender_choice(unit)
        if unit is not None:
            dex = int(unit["dex"])
            variant = int(unit.get("variant", 0))
            self.dex_field.value = str(dex)
            self.variant_field.value = self._variant_text(unit) if variant else ""
            self._refresh_variant(units, dex)
        elif done:
            self.dex_field.value = ""
            self.variant_field.value = ""
            self._refresh_variant(units, 0)
        try:
            self.app.ui(self.control.update)
        except Exception:
            pass

    def _typed(self, ev) -> None:
        _data, units, _unit, completed, total, _done = self._progress()
        counts = self._counts(units)
        try:
            dex = int(self.dex_field.value or 0)
        except (TypeError, ValueError):
            dex = 0
        has = self._refresh_variant(units, dex)
        variant = self._variant_number(self.variant_field.value) if has else 0
        if not 1 <= dex <= len(self.entries):
            self.target_text.value = tr(
                "pokemon.dex_change_invalid_dex", "请输入 1 到 {n} 的图鉴号。",
                n=len(self.entries))
            self.counts_text.value = self._target_lines(
                None, completed, total, False, counts)[1]
            self._render_gender_choice(None)
        else:
            _ordinal, unit = self._find_unit(units, dex, variant)
            self._render_gender_choice(unit)
            if unit is None:
                self.target_text.value = tr(
                    "pokemon.dex_change_invalid_variant", "请输入 1 到 {n} 的形态序号，留空表示本体。",
                    n=len(self._variant_units(units, dex)))
                self.counts_text.value = self._target_lines(
                    None, completed, total, False, counts)[1]
            else:
                self.target_text.value, self.counts_text.value = self._target_lines(
                    unit, completed, total, False, counts)
        self.note.value = ""
        try:
            self.target_text.update()
        except Exception:
            pass
        try:
            self.counts_text.update()
        except Exception:
            pass
        try:
            self.note.update()
        except Exception:
            pass

    def _picked(self, item) -> None:
        self.note.value = ""
        try:
            item = int(item or 0)
        except (TypeError, ValueError):
            item = DEFAULT_DEX_HELD_ITEM
        if item != RANDOM_DEX_HELD_ITEM and item not in self.held_ids:
            item = DEFAULT_DEX_HELD_ITEM
        self.state["item"] = item
        self.on_change(self.state)
        self._render()

    def _write_progress(self, nxt: int) -> None:
        if self.is_preview:
            return
        with atomic.lock(self.progress_path):
            try:
                data = json.loads(self.progress_path.read_text(encoding="utf-8"))
                if not isinstance(data, dict):
                    data = {}
            except Exception:
                data = {}
            data = dict(data)
            data.update({"next": int(nxt), "done": False,
                         "item": int(self.state.get("item") or 0), "total": self.total})
            atomic.write_text(self.progress_path, json.dumps(data, ensure_ascii=False), encoding="utf-8")

    def _apply(self, ev=None) -> None:
        _data, units, _unit, _completed, _total, _done = self._progress()
        try:
            dex = int(self.dex_field.value or 0)
        except (TypeError, ValueError):
            dex = 0
        if not 1 <= dex <= len(self.entries):
            self.note.value = tr(
                "pokemon.dex_change_invalid_dex", "请输入 1 到 {n} 的图鉴号。",
                n=len(self.entries))
            self.note.update()
            return
        variants = self._variant_units(units, dex)
        variant = self._variant_number(self.variant_field.value) if variants else 0
        ordinal, unit = self._find_unit(units, dex, variant)
        if ordinal is None:
            self.note.value = tr(
                "pokemon.dex_change_invalid_variant", "请输入 1 到 {n} 的形态序号，留空表示本体。", n=len(variants))
            self.note.update()
            return
        try:
            self._write_progress(ordinal)
        except Exception as exc:
            self.note.value = str(exc)
            self.note.update()
            return
        self.state["next"] = ordinal
        self.note.value = ""
        self.on_change(self.state)
        self._render()

    def _step_dex(self, delta) -> None:
        try:
            dex = int(self.dex_field.value or 0)
        except (TypeError, ValueError):
            dex = 0
        dex = max(1, min(len(self.entries), dex + delta))
        self.dex_field.value = str(dex)
        self.variant_field.value = ""
        self._apply(None)

    def _step_variant(self, delta) -> None:
        _data, units, _unit, _c, _t, _d = self._progress()
        try:
            dex = int(self.dex_field.value or 0)
        except (TypeError, ValueError):
            dex = 0
        variants = self._variant_units(units, dex)
        if not variants:
            return
        variant = self._variant_number(self.variant_field.value)
        variant = (variant + (1 if delta > 0 else -1)) % (len(variants) + 1)
        self.variant_field.value = "" if variant == 0 else str(variant)
        self._apply(None)

    # ---------------------------------------------------------------- species grid dialog

    def _grid_units(self):
        _data, units, next_unit, _completed, _total, _done = self._progress()
        items = []
        for unit in units:
            if str(unit.get("supplement") or "") == "gender":
                continue
            dex = int(unit.get("dex") or 0)
            variant = int(unit.get("variant") or 0)
            species = int(unit.get("species") or 0)
            form = int(unit.get("form") or 0)
            name = self._dex_name(dex)
            if form:
                short = self._short_form_name(species, form)
                if short:
                    name = f"{name}·{short}"
            items.append({
                "key": f"{dex}:{variant}",
                "dex": dex,
                "variant": variant,
                "species": species,
                "form": form,
                "name": name,
            })
        selected = None
        if next_unit is not None and str(next_unit.get("supplement") or "") != "gender":
            key = f"{int(next_unit.get('dex') or 0)}:{int(next_unit.get('variant') or 0)}"
            if any(item["key"] == key for item in items):
                selected = key
        return items, selected

    def _open_species_grid(self, _e=None) -> None:
        self._grid_items, self._grid_selected = self._grid_units()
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
            actions=[
                t.secondary_button(tr("pokemon.close_dialog", "Close"),
                                   lambda e: self.app.page.pop_dialog()),
                t.button(tr("pokemon.dex_grid_apply", "Apply"), self._grid_confirm),
            ],
        ))

    def _grid_filtered(self):
        query = (self._grid_query or "").strip().casefold()
        if not query:
            return self._grid_items
        out = []
        for item in self._grid_items:
            hay = f"{item['dex']} {item['name']} {item['variant']}".casefold()
            if query in hay:
                out.append(item)
        return out

    def _grid_tile(self, item):
        selected = self._grid_selected == item["key"]
        return ft.Container(
            ft.Column([
                Sprite(self.app, int(item["species"]), False, size=MINI,
                       form=int(item["form"])).control,
                t.text(item["name"], 11, t.SOFT, max_lines=1,
                       overflow=ft.TextOverflow.ELLIPSIS, text_align=ft.TextAlign.CENTER),
            ], spacing=3, tight=True, horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                alignment=ft.MainAxisAlignment.CENTER),
            padding=6,
            border_radius=12,
            alignment=ft.Alignment.CENTER,
            bgcolor=ft.Colors.with_opacity(0.16, t.BLUE) if selected else t.FIELD,
            border=ft.Border.all(1, t.BLUE if selected else t.BORDER),
            on_click=lambda e, key=item["key"]: self._grid_select(key),
            tooltip=f"No.{item['dex']:03d} {item['name']}",
        )

    def _render_grid_page(self, update: bool = True) -> None:
        items = self._grid_filtered()
        pages = max(1, (len(items) + DEX_GRID_PAGE_SIZE - 1) // DEX_GRID_PAGE_SIZE)
        self._grid_page = max(0, min(self._grid_page, pages - 1))
        start = self._grid_page * DEX_GRID_PAGE_SIZE
        page_items = items[start:start + DEX_GRID_PAGE_SIZE]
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

    def _grid_select(self, key: str) -> None:
        self._grid_selected = key
        self._render_grid_page()

    def _grid_confirm(self, _e=None) -> None:
        if not self._grid_selected:
            return
        dex_text, _, variant_text = self._grid_selected.partition(":")
        self.app.page.pop_dialog()
        self.dex_field.value = dex_text
        self.variant_field.value = variant_text if int(variant_text or 0) > 0 else ""
        self._apply(None)

    def _single_changed(self, ev) -> None:
        enabled = bool(self.single_field.value)
        self.state["single"] = enabled
        if enabled:
            try:
                _data, units, _unit, _c, _t, _d = self._progress()
                try:
                    dex = int(self.dex_field.value or 0)
                except (TypeError, ValueError):
                    dex = 0
                variants = self._variant_units(units, dex)
                variant = self._variant_number(self.variant_field.value) if variants else 0
                ordinal, _u = self._find_unit(units, dex, variant)
                if ordinal is not None:
                    self._write_progress(ordinal)
                    self.state["next"] = ordinal
            except Exception:
                pass
        self.on_change(self.state)
        self._render()

    def _single_count_changed(self, ev) -> None:
        raw = (ev.control.value or "").strip()
        self.state["single_count"] = raw
        self.on_change(self.state)

    def _unit_identity(self, unit):
        return (int(unit.get("dex") or 0), int(unit.get("form") or 0),
                str(unit.get("supplement") or ""),
                int(unit.get("variant", 0)))

    def _remember_next(self, nxt: int) -> None:
        self.state["next"] = int(nxt)
        if self.is_preview:
            return
        with atomic.lock(self.progress_path):
            try:
                data = json.loads(self.progress_path.read_text(encoding="utf-8"))
                if not isinstance(data, dict):
                    data = {}
            except Exception:
                data = {}
            data = dict(data)
            data["next"] = int(nxt)
            atomic.write_text(self.progress_path,
                              json.dumps(data, ensure_ascii=False),
                              encoding="utf-8")

    def _gender_diff_changed(self, ev) -> None:
        data, old_units, old_unit, _completed, _total, _done = self._progress()
        # The player may have typed a Dex number without confirming it yet. Keep
        # the target on screen across the switch instead of jumping to the
        # stored progress cursor.
        try:
            shown_dex = int(self.dex_field.value or 0)
        except (TypeError, ValueError):
            shown_dex = 0
        if shown_dex:
            shown_variant = self._variant_number(self.variant_field.value)
            shown_unit = next((unit for unit in old_units
                               if int(unit.get("dex") or 0) == shown_dex
                               and int(unit.get("variant", 0)) == shown_variant), None)
            if shown_unit is not None:
                old_unit = shown_unit
        old_identity = self._unit_identity(old_unit) if old_unit is not None else None
        self.state["gender_diff"] = bool(self.gender_diff_field.value)
        gender = str(self.state.get("gender") or "male")
        new_units = self._units_for(data, gender)
        if old_identity is not None:
            dex, form, kind, variant = old_identity
            new_ordinal = next((index for index, unit in enumerate(new_units, 1)
                                if self._unit_identity(unit) == old_identity), None)
            if new_ordinal is None:
                # Toggling gender differences off removes those supplement targets.
                # Stay on the same species instead of jumping elsewhere in the list.
                new_ordinal = next((index for index, unit in enumerate(new_units, 1)
                                    if int(unit.get("dex") or 0) == dex
                                    and int(unit.get("variant", 0)) == 0
                                    and not unit.get("supplement")), None)
            if new_ordinal is not None:
                self._remember_next(new_ordinal)
        self.on_change(self.state)
        self._render()
