import json
import os
import random
from pathlib import Path

import flet as ft

from gui import theme as t
from gui.localization import SERVICE, translate
from gui.views.pokemon import MARKING_GLYPHS, NamePicker, icon_choices
from pokeldn.app.dex_items import (
    DEFAULT_DEX_HELD_ITEM,
    DEX_HELD_ITEM_IDS,
    DEX_HELD_ITEM_ORDER,
    DEX_ZA_BALL_IDS,
    RANDOM_DEX_HELD_ITEM,
)
from pokeldn.app.dex_progress import target_units
from pokeldn.app.i18n import t as tr
from pokeldn.app.paths import DATA

DEX_PROGRESS = DATA / "za-dex-progress.json"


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
                "level": "max" if str(value.get("level") or "") in ("max", "100") else "random",
                "marks": _marks_state(value.get("marks")),
                "gender": str(value.get("gender") or "male"),
                "shiny": bool(value.get("shiny")),
                "ball": int(value.get("ball") or 0) if int(value.get("ball") or 0) > 0 else -1,
                "gender_diff": bool(value.get("gender_diff")),
                "multi_form": bool(value.get("multi_form")),
            }
        elif isinstance(value, list):  # old item-trade queue
            state = {
                "item": int((value[0] or {}).get("item") or 0) if value else 0, "next": 1,
                "alpha": "no", "size": "", "six": False, "level": "random",
                "size_mode": "random",
                "marks": "random", "gender": "male", "shiny": False, "ball": -1,
                "gender_diff": False, "multi_form": False,
            }
        else:
            state = {
                "item": 0, "next": 1, "alpha": "no", "size": "", "six": False,
                "size_mode": "random",
                "level": "random", "marks": "random", "gender": "male", "shiny": False,
                "ball": -1, "gender_diff": False, "multi_form": False,
            }
        if state["alpha"] not in ("yes", "no"):
            state["alpha"] = "no"
        if state["alpha"] == "yes":
            state["size"] = "255"
            state["size_mode"] = "max"
        elif state.get("size_mode") not in ("random", "min", "mid", "max"):
            state["size_mode"] = {"0": "min", "128": "mid", "255": "max"}.get(
                str(state.get("size") or ""), "random")
        if state["size_mode"] == "random" and not str(state.get("size") or "").strip():
            state["size"] = str(random.randint(0, 255))
        if state["gender"] not in ("male", "female", "random"):
            state["gender"] = "male"
        if state["item"] != RANDOM_DEX_HELD_ITEM and state["item"] not in DEX_HELD_ITEM_IDS:
            state["item"] = DEFAULT_DEX_HELD_ITEM
        self.state = state
        self.value = state
        self.entries = []
        try:
            self.entries = SERVICE.dex(game) or []
            self.total = len(self.entries) or 364
        except Exception:
            self.entries = []
            self.total = 364
        self._units_cache = {}
        self._form_cache = {}
        self._ratio_cache = {}
        try:
            self.names = SERVICE.names(game, "held") or []
        except Exception:
            self.names = []
        try:
            self.ball_names = [
                n for n in (SERVICE.names(game, "balls") or [])
                if int(n.get("id") or 0) in DEX_ZA_BALL_IDS
            ]
        except Exception:
            self.ball_names = []
        by_id = {int(n.get("id") or 0): n for n in self.names
                 if int(n.get("id") or 0) in DEX_HELD_ITEM_IDS}
        allowed_names = [by_id[i] for i in DEX_HELD_ITEM_ORDER if i in by_id]
        known = {int(n.get("id") or 0) for n in allowed_names}
        allowed_names += [n for n in self.names
                          if int(n.get("id") or 0) in DEX_HELD_ITEM_IDS
                          and int(n.get("id") or 0) not in known]
        random_name = tr("pokemon.dex_random", "Random")
        self.item_names = [{"id": RANDOM_DEX_HELD_ITEM, "name": random_name}] + allowed_names
        self.picker = NamePicker(app, game, "item", str(state["item"]), self._picked, optional=False,
                                 names=self.item_names, typeahead=False)
        self.target_text = t.text("", 13)
        self.number_field = t.field(hint=tr("pokemon.dex_change_hint", "Enter a number"),
                                    value="1", digits=True, limit=3, width=120,
                                    disabled=True)
        self.number_field.on_change = self._typed
        self.number_field.on_submit = self._apply
        self.apply_button = t.button(tr("pokemon.dex_change_apply", "Apply"),
                                     self._apply, filled=False)
        self.apply_button.disabled = True
        self.locked = True
        self.lock_field = _Toggle(True, self._lock_changed)
        self.lock_control = ft.Row([
            t.text(tr("pokemon.dex_lock_edit", "锁定修改"), 12, t.MUTED),
            self.lock_field,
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
            digits=True, limit=3, on_change=self._number_option("size"))
        self.size_field.expand = True
        if state["alpha"] == "yes":
            self.size_field.disabled = True
        self.six_field = t.choice_field(
            [("random", tr("pokemon.dex_random", "Random")), ("yes", "6V")],
            "yes" if state["six"] else "random", self._six_changed)
        self.level_field = t.choice_field(
            [("random", tr("pokemon.dex_random", "Random")),
             ("max", tr("pokemon.dex_max_level", "Max level"))],
            state["level"], self._option("level"))
        self.mark_buttons = []
        mark_tools = [
            t.pill_button(tr("pokemon.markings_preset", "预设"), lambda e: self._marks_preset(),
                          tr("pokemon.markings_preset_tip", "Settings' default markings")),
            t.pill_button(tr("pokemon.markings_blue", "全蓝"), lambda e: self._marks_choice("blue")),
            t.pill_button(tr("pokemon.markings_red", "全红"), lambda e: self._marks_choice("red")),
            t.pill_button(tr("pokemon.clear_83b12c", "清除"), lambda e: self._marks_choice("none")),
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
            ("random", tr("pokemon.random_pill", "Random")),
            ("min", tr("pokemon.min_pill", "Min")),
            ("mid", tr("pokemon.mid_pill", "Mid")),
            ("max", tr("pokemon.max_pill", "Max")),
        ]
        self.size_choice_slot = ft.Container(expand=True)
        self._render_size_choice()
        if t.compact:
            size_row = ft.Column([
                ft.Row([self.size_field], spacing=0),
                self.size_choice_slot,
            ], spacing=6)
        else:
            size_row = ft.Row([self.size_field, self.size_choice_slot], spacing=10,
                              vertical_alignment=ft.CrossAxisAlignment.CENTER)
        self.size_control = ft.Column([
            t.text(tr("pokemon.dex_size", "Size (0-255)"), 12, t.MUTED),
            size_row,
        ], spacing=4)
        self.gender_field = t.choice_field(
            [("random", tr("pokemon.dex_random", "Random")),
             ("male", tr("pokemon.dex_male", "Male")),
             ("female", tr("pokemon.dex_female", "Female"))],
            state["gender"], self._option("gender"))
        if state["gender_diff"]:
            self.gender_field.disabled = True
        self.shiny_field = t.choice_field(
            [("no", tr("pokemon.dex_no", "No")),
             ("yes", tr("pokemon.dex_yes", "Yes"))],
            "yes" if state["shiny"] else "no", self._shiny_changed)
        self.gender_diff_field = _Toggle(state["gender_diff"], self._gender_diff_changed)
        self.multi_form_field = _Toggle(state["multi_form"], self._multi_form_changed)
        ball_options = [("random", tr("pokemon.dex_random", "Random"))] + [
            (str(n["id"]), n["name"]) for n in self.ball_names
        ]
        self.ball_field = t.dropdown(
            ball_options, str(state["ball"]) if state["ball"] > 0 else "random",
            on_select=self._ball_changed, menu_height=320)
        self._ball_icons = icon_choices(getattr(self, "app", None), self.ball_field,
                                        self.ball_names)
        cells = [
            t.labeled_control(tr("pokemon.dex_gender", "Gender"), self.gender_field, expand=True),
            t.labeled_control(tr("pokemon.ball_ae5859", "Ball"), self.ball_field, expand=True),
            t.labeled_control(tr("pokemon.dex_level_toggle", "Level"), self.level_field, expand=True),
            t.labeled_control(tr("pokemon.dex_alpha", "Alpha"), self.alpha_field, expand=True),
            t.labeled_control(tr("pokemon.dex_six", "6V"), self.six_field, expand=True),
            t.labeled_control(tr("pokemon.dex_shiny", "Shiny"), self.shiny_field, expand=True),
        ]
        self.options = ft.Column([
            t.field_grid(cells, 150, max_columns=3),
            self.size_control,
            self.marks_control,
        ], spacing=10)
        self.gender_diff_label = t.text("", 12, t.MUTED)
        self.gender_diff_control = ft.Row([
            self.gender_diff_label,
            self.gender_diff_field,
        ], spacing=6, tight=True, vertical_alignment=ft.CrossAxisAlignment.CENTER)
        self.multi_form_label = t.text("", 12, t.MUTED)
        self.multi_form_control = ft.Row([
            self.multi_form_label,
            self.multi_form_field,
        ], spacing=6, tight=True, vertical_alignment=ft.CrossAxisAlignment.CENTER)
        self.switch_controls = ft.Row([
            self.gender_diff_control,
            self.multi_form_control,
        ], spacing=16, run_spacing=6, wrap=True,
           vertical_alignment=ft.CrossAxisAlignment.CENTER)
        self.control = ft.Column([
            self.picker.control,
            self.target_text,
            ft.Row([self.number_field, self.apply_button, self.lock_control],
                   spacing=10, run_spacing=6, wrap=True,
                   vertical_alignment=ft.CrossAxisAlignment.CENTER),
            self.switch_controls,
            self.note,
            self.options,
        ], spacing=8)
        self._paint_marks()
        self._render()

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

    def _size_mode_changed(self, key: str) -> None:
        if self.state.get("alpha") == "yes":
            return
        if key == "random":
            value = str(random.randint(0, 255))
        else:
            value = {"min": "0", "mid": "128", "max": "255"}.get(key, "")
        self.state["size_mode"] = key
        self.state["size"] = value
        self.size_field.value = value
        self.size_field.update()
        self.on_change(self.state)

    def _alpha_changed(self, value) -> None:
        previous = self.state.get("alpha")
        if value == "yes":
            if previous != "yes":
                self._size_before_alpha = (str(self.state.get("size_mode") or "random"),
                                           str(self.state.get("size") or ""))
            self.state["size_mode"] = "max"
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
        self._render_size_choice()
        self.size_field.update()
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

    def _shiny_changed(self, value: str) -> None:
        self.state["shiny"] = value == "yes"
        self.on_change(self.state)

    def _gender_diff_changed(self, ev) -> None:
        self.state["gender_diff"] = bool(self.gender_diff_field.value)
        self.gender_field.disabled = self.state["gender_diff"]
        self.gender_field.update()
        self.on_change(self.state)
        self._refresh_lock_state()
        self._render()

    def _multi_form_changed(self, ev) -> None:
        self.state["multi_form"] = bool(self.multi_form_field.value)
        self.on_change(self.state)
        self._refresh_lock_state()
        self._render()

    def _ball_changed(self, ev) -> None:
        try:
            picked = int(ev.control.value or 0)
            self.state["ball"] = picked if picked > 0 else -1
        except (TypeError, ValueError):
            self.state["ball"] = -1
        if self._ball_icons:
            self._ball_icons(str(self.state["ball"]) if self.state["ball"] > 0 else "")
        self.on_change(self.state)

    def _units_for(self, data, gender_diff, multi_form, gender_choice):
        traded_key = tuple(str(value) for value in (data.get("traded") or []))
        key = (bool(gender_diff), bool(multi_form), str(gender_choice), traded_key)
        if key not in self._units_cache:
            try:
                trainer = self.app.settings.trainer(self.game)
            except Exception:
                trainer = {"ot": "POKELDN", "tid": 0, "sid": 0,
                           "language": 2, "gender": 0}
            self._units_cache[key] = target_units(
                self.entries, SERVICE, trainer, traded_key,
                gender_diff=bool(gender_diff), multi_form=bool(multi_form),
                gender_choice=str(gender_choice),
                form_cache=self._form_cache, ratio_cache=self._ratio_cache)
        return self._units_cache[key]

    def _progress(self):
        try:
            data = json.loads(Path(DEX_PROGRESS).read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                data = {}
        except Exception:
            data = {}
        flags = (bool(self.state.get("gender_diff")),
                 bool(self.state.get("multi_form")),
                 str(self.state.get("gender") or "male"))
        units = self._units_for(data, flags[0], flags[1], flags[2])
        total = len(units) or self.total
        completed = sum(1 for unit in units if unit.get("complete"))
        done = bool(units) and completed >= total
        next_unit = None
        if not done and units:
            try:
                cursor = int(data.get("next") or self.state.get("next") or 1)
            except (TypeError, ValueError):
                cursor = 1
            cursor = max(1, min(total, cursor))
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

    def _target_text(self, unit, completed: int, total: int, done: bool) -> str:
        if done:
            return tr("pokemon.dex_complete", "Pokedex exchange complete ({total}/{total})",
                      total=total)
        if unit is None:
            return ""
        n = int(unit["dex"])
        text = tr("pokemon.dex_change_target", "Next: No.{n:03d} {name}",
                  n=n, name=self._dex_name(n))
        if unit.get("supplement"):
            if unit.get("supplement") == "gender":
                detail = tr("pokemon.dex_gender_diffs", "Gender difference supplement")
            else:
                detail = tr("pokemon.dex_multi_form", "Multi-form supplement")
            text = f"{text} · {detail} · form {unit.get('form', 0)}"
            if unit.get("gender") == 0:
                text += f" · {tr('pokemon.dex_female', 'Female')}"
            elif unit.get("gender") == 1:
                text += f" · {tr('pokemon.dex_male', 'Male')}"
        return f"{text} ({completed}/{total})"

    def _render(self) -> None:
        data, _units, unit, completed, total, done = self._progress()
        next_ordinal = next((index for index, item in enumerate(_units, 1) if item is unit), None)
        self.target_text.value = self._target_text(unit, completed, total, done)
        gender_units = [item for item in self._units_for(data, True, False, "male")
                        if item.get("supplement") == "gender"]
        gender_done = sum(1 for item in gender_units if item.get("complete"))
        multi_units = [
            item for item in self._units_for(
                data, False, True, str(self.state.get("gender") or "male"))
            if item.get("supplement") == "multi"
        ]
        multi_done = sum(1 for item in multi_units if item.get("complete"))
        self.gender_diff_label.value = (
            f"{tr('pokemon.dex_gender_diffs', '启用雌雄差异补充')}"
            f" ({gender_done}/{len(gender_units) or 0})")
        self.multi_form_label.value = (
            f"{tr('pokemon.dex_multi_form', '启用多形态补充')}"
            f" ({multi_done}/{len(multi_units) or 0})")
        if unit is not None:
            self.number_field.value = str(next_ordinal or unit["dex"])
        elif done:
            self.number_field.value = str(total)
        try:
            self.control.update()
        except Exception:
            pass

    def _typed(self, ev) -> None:
        if self.locked:
            return
        try:
            n = int(self.number_field.value or 0)
        except (TypeError, ValueError):
            n = 0
        _data, _units, _unit, completed, total, _done = self._progress()
        if 1 <= n <= total:
            unit = _units[n - 1] if n <= len(_units) else None
            self.target_text.value = self._target_text(unit, completed, total, False)
            self.note.value = ""
        else:
            self.target_text.value = tr("pokemon.dex_change_invalid",
                                        "Enter a number from 1 to {total}.", total=total)
        self.target_text.update()
        self.note.update()

    def _picked(self, item) -> None:
        self.note.value = ""
        try:
            item = int(item or 0)
        except (TypeError, ValueError):
            item = DEFAULT_DEX_HELD_ITEM
        if item != RANDOM_DEX_HELD_ITEM and item not in DEX_HELD_ITEM_IDS:
            item = DEFAULT_DEX_HELD_ITEM
        self.state["item"] = item
        self.on_change(self.state)
        self._render()

    def _write_progress(self, nxt: int) -> None:
        try:
            data = json.loads(Path(DEX_PROGRESS).read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                data = {}
        except Exception:
            data = {}
        data = dict(data)
        data.update({"next": int(nxt), "done": False,
                     "item": int(self.state.get("item") or 0), "total": self.total})
        tmp = str(DEX_PROGRESS) + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False)
        os.replace(tmp, DEX_PROGRESS)

    def _apply(self, ev=None) -> None:
        if self.locked:
            return
        try:
            n = int(self.number_field.value or 0)
        except (TypeError, ValueError):
            n = 0
        _data, _units, _unit, _completed, total, _done = self._progress()
        if not 1 <= n <= total:
            self.note.value = tr("pokemon.dex_change_invalid",
                                 "Enter a number from 1 to {total}.", total=total)
            self.note.update()
            return
        try:
            self._write_progress(n)
        except Exception as exc:
            self.note.value = str(exc)
            self.note.update()
            return
        self.state["next"] = n
        self.note.value = ""
        self.on_change(self.state)
        self._set_locked(True)
        self._render()

    def _set_locked(self, locked: bool) -> None:
        self.locked = bool(locked)
        self.number_field.disabled = self.locked
        self.apply_button.disabled = self.locked
        self.lock_field.value = self.locked
        try:
            self.number_field.update()
            self.apply_button.update()
            self.lock_field.update()
        except Exception:
            pass

    def _lock_changed(self, ev) -> None:
        self._set_locked(bool(self.lock_field.value))
        if self.locked:
            self._render()
        else:
            try:
                self.number_field.focus()
            except Exception:
                pass

    def _refresh_lock_state(self) -> None:
        self.lock_field.set_disabled(False)
        self.lock_control.opacity = 1.0
        try:
            self.lock_control.update()
        except Exception:
            pass
