"""宝可梦蛋生成页：以各版本存档中的蛋数据为可选范围，生成可交换的蛋。"""

from __future__ import annotations

import base64
import threading
import time
from collections import defaultdict
from pathlib import Path

import flet as ft

from gui import theme as t
from gui.localization import SERVICE, error_message, translate
from gui.views.searchbox import SearchBox
from gui.views.pokemon import icon_choices
from gui.views.sprites import MINI, Sprite
from pokeldn.app.sprite_forms import display_form
from pokeldn.app.i18n import t as tr

SAVE_FILES = {"sv": "main-egg-SV", "swsh": "main-wgg-SWSH", "bdsp": "SaveData-egg-DP.bin"}
SAVE_ROOT = Path(__file__).resolve().parents[2] / "saves"
STAT_KEYS = ("hp", "atk", "def", "spa", "spd", "spe")
MARK_GLYPHS = ("●", "▲", "■", "♥", "★", "◆")
GAMES_LIST = ("frlg", "rse", "lgpe", "swsh", "bdsp", "pla", "sv", "za")
GRID_PAGE_SIZE = 30
# Master Ball and Cherish Ball must not appear as egg options: they cannot be inherited from parents.
EGG_BALL_BLACKLIST = frozenset({1, 16})


def _opt_label(item: dict) -> str:
    return translate(str(item.get("name") or item.get("id")))


class EggPicker:
    """Species + options + generate for an unhatched egg."""

    def __init__(self, app, game: str, onChange, settings=None) -> None:
        self.app = app
        self.game = game
        self.on_change = onChange
        self.settings = settings
        self.loading = True
        self.error = ""
        self.species: list[dict] = []
        self.species_names: dict[int, str] = {}
        self.forms: dict[int, set[int]] = defaultdict(set)
        self.genders: dict[tuple[int, int], set[int]] = defaultdict(set)
        self._options: dict[tuple[int, int], dict] = {}
        self._hatchable: set[int] = set()
        self._save_used = ""
        self._token = 0
        self.state = {
            "species": 0,
            "form": 0,
            "gender": "random",
            "shiny": "no",
            "ability": "random",
            "ivs": {k: 31 for k in STAT_KEYS},
            "nature": "random",
            "ball": "random",
            "size": "",
            "weight": "",
            "marks": [0] * 6,
        }
        self._sprite = Sprite(app, 0, size=MINI)
        self.tab = "make"                      # make (generate an egg) or check (an egg shown in trade)
        self._egg_cards: dict[bytes, dict] = {}   # shown egg record -> {"pending"} / {"info"} / {"error"}
        self._loaded: list[dict] = []
        self._result: ft.Control | None = None
        self._marks_buttons: list[ft.Container] = []
        self._show_ball_icon = None
        self._build_controls()
        self._show_root()
        self._load_async()

    # ------------------------------------------------------------------ data
    def _trainer(self, game: str) -> dict:
        if self.settings is not None:
            try:
                return self.settings.trainer(game)
            except Exception:
                pass
        return {"ot": "GEE", "tid": 0, "sid": 0, "language": 2, "gender": 0}

    def _load_records(self) -> None:
        save_file = SAVE_FILES.get(self.game)
        self._save_used = ""
        self._loaded = []
        if save_file:
            path = SAVE_ROOT / save_file
            if path.exists():
                try:
                    data = path.read_bytes()
                    trainers = {name: self._trainer(name) for name in GAMES_LIST}
                    old = SERVICE.allow_illegal
                    try:
                        SERVICE.allow_illegal = True
                        reply = SERVICE.import_records(data, path.name, trainers)
                    finally:
                        SERVICE.allow_illegal = old
                    for rec in reply.get("pokemon", []):
                        if rec.get("refusal") or not rec.get("species_id"):
                            continue
                        self._loaded.append(rec)
                    self._save_used = str(reply.get("save") or path.name)
                except Exception as exc:  # noqa: BLE001
                    self.error = error_message(exc)
        self._build_index()

    def _build_index(self) -> None:
        names: dict[int, str] = {}
        forms: dict[int, set[int]] = defaultdict(set)
        genders: dict[tuple[int, int], set[int]] = defaultdict(set)
        try:
            hatchable = {int(item["id"]) for item in SERVICE.hatchable(self.game)}
            if self._loaded:
                # A real save already only contains obtainable species; this keeps loading fast.
                self._hatchable = hatchable
            else:
                trainer = self._trainer(self.game)
                self._hatchable = {
                    sid for sid in hatchable if self._can_egg(sid, trainer)
                }
        except Exception:  # noqa: BLE001
            self._hatchable = set()
        if self._loaded:
            for rec in self._loaded:
                sid = int(rec["species_id"])
                if self._hatchable and sid not in self._hatchable:
                    continue
                form = int(rec.get("form_id") or 0)
                gender = int(rec.get("gender") or 0)
                gender = gender if gender in (0, 1, 2) else 2
                name = translate(rec.get("species") or names.get(sid, str(sid)))
                names[sid] = name
                forms[sid].add(form)
                genders[(sid, form)].add(gender)
            ordered = sorted(names.items(), key=lambda kv: kv[1])
        else:
            try:
                for item in SERVICE.hatchable(self.game):
                    sid = int(item["id"])
                    if sid not in self._hatchable:
                        continue
                    names[sid] = translate(str(item["name"]))
                    forms[sid].add(0)
                    for form in (0,):
                        genders[(sid, form)] = {0, 1}
            except Exception as exc:  # noqa: BLE001
                self.error = error_message(exc)
            ordered = sorted(names.items(), key=lambda kv: kv[1])
        self.species = [{"id": sid, "name": name} for sid, name in ordered]
        self.species_names = names
        self.forms = forms
        self.genders = genders

    def _options_for(self, sid: int, form: int) -> dict:
        key = (sid, form)
        if key in self._options:
            return self._options[key]
        trainer = self._trainer(self.game)
        opts = dict(SERVICE.options(self.game, sid, trainer, "", display_form(self.game, sid, form)))
        self._options[key] = opts
        return opts

    def _available_genders(self, sid: int, form: int) -> list[int]:
        if self._loaded:
            result = sorted(self.genders.get((sid, form), set()))
            if result:
                return result
            return sorted(set().union(*[self.genders.get((sid, f), set()) for f in self.forms.get(sid, {0})]))
        try:
            ratio = int(SERVICE.gender_ratio(self.game, sid, display_form(self.game, sid, form)))
        except Exception:
            return [0, 1]
        if ratio == 0:
            return [0]
        if ratio == 254:
            return [1]
        if ratio == 255:
            return [2]
        return [0, 1]

    # ------------------------------------------------------------------ async
    def _load_async(self) -> None:
        self._token += 1
        token = self._token
        self._show_loading()

        def work() -> None:
            try:
                self._load_records()
                err = self.error
            except Exception as exc:  # noqa: BLE001
                err = error_message(exc)
            def finish() -> None:
                if token != self._token:
                    return
                self.loading = False
                self.error = err
                self._after_load()
            self.app.ui(finish)

        threading.Thread(target=work, daemon=True).start()

    def _after_load(self) -> None:
        self.species_box.options = [ft.DropdownOption(key=str(s["id"]), text=s["name"]) for s in self.species]
        self.species_box.disabled = not bool(self.species)
        self._all_species_button.disabled = not bool(self.species)
        self.species_box.hint_text = tr("egg.search_species", "搜索宝可梦") if self.species else (self.error or tr("egg.empty", "没有可用的蛋数据"))
        # Do not keep or auto-select a species: every time the page opens, the species box starts empty.
        first = self.state["species"] if self.state["species"] in self.species_names else 0
        self.state["species"] = first
        self.species_box.value = str(first) if first else ""
        self.species_box.input.value = self.species_names.get(first, "")
        self._species_label.value = self._title_text()
        if first:
            self._reset_for_species()
        self._refresh_all()
        if not first and self.species:
            self._error_text.value = ""
            self._error_text.color = t.MUTED
        if not self.species:
            self._error_text.value = self.error or (
                tr("egg.no_eggs_lgpe", "Let's Go 皮卡丘/伊布版没有宝可梦蛋。")
                if self.game == "lgpe" else tr("egg.empty", "没有可用的蛋数据")
            )
            self._error_text.color = t.MUTED
        self._show_root()
        self._emit()

    def _can_egg(self, sid: int, trainer: dict) -> bool:
        try:
            return bool(SERVICE.can_egg(self.game, sid, trainer))
        except Exception:  # noqa: BLE001
            return False

    def _reset_for_species(self) -> None:
        sid = self.state["species"]
        form = self.state["form"]
        if form not in self.forms.get(sid, {0}):
            form = min(self.forms.get(sid, {0})) if self.forms.get(sid) else 0
        self.state["form"] = form
        options = self._available_genders(sid, form)
        if self.state["gender"] != "random":
            try:
                code = int(self.state["gender"])
            except ValueError:
                code = -1
            if code not in options:
                self.state["gender"] = "random"

    # ------------------------------------------------------------------ title
    def _title_text(self) -> str:
        sid = self.state["species"]
        if not sid:
            return tr("egg.choose_species", "选择一只宝可梦")
        name = self.species_names.get(sid, str(sid))
        if self._loaded:
            return f"No.{sid:03d} {name}"
        return f"#{sid:03d} {name}"

    # ------------------------------------------------------------------ controls
    def _build_controls(self) -> None:
        self._species_label = t.text(self._title_text(), 13, t.SOFT)
        self.species_box = SearchBox(
            options=[], value="",
            on_pick=self._picked_species,
            hint=tr("egg.search_species", "搜索宝可梦"),
            expand=True, disabled=True,
        )
        self._all_species_button = t.icon_button(
            "package", self._open_species_grid, tr("egg.choose_species", "选择一只宝可梦"),
        )
        self._sprite_holder = ft.Container(self._sprite.control, width=MINI, height=MINI,
                                           alignment=ft.Alignment.CENTER)
        self._form_dropdown = t.dropdown([("0", "—")], "0", self._form_changed)
        self._gender_mode: ft.Control = t.text("—", 12, t.MUTED)
        self._details = ft.Column([], spacing=10, tight=True)
        self._result_holder = ft.Column([], spacing=8, tight=True)
        self._error_text = ft.Text("", size=12, color=t.RED, selectable=True)
        self._root = ft.Column(spacing=10, tight=True)

    def _show_root(self) -> None:
        tabs = t.segmented(
            [("make", tr("egg.tab_make", "生成宝可梦蛋"), "egg"),
             ("check", tr("egg.tab_check", "检验宝可梦蛋"), "eye")],
            self.tab, self._tab_changed)
        body = self._make_root() if self.tab == "make" else self._check_root()
        self._root.controls = [ft.Row([tabs], alignment=ft.MainAxisAlignment.CENTER), *body]
        try:
            self.control.update()
        except RuntimeError:
            pass

    def _tab_changed(self, key: str) -> None:
        if key not in ("make", "check") or key == self.tab:
            return
        self.tab = key
        self._show_root()

    def _make_root(self) -> list[ft.Control]:
        children: list[ft.Control] = [
            t.card(
                tr("egg.source", "宝可梦蛋"),
                ft.Column([
                    ft.Row([self._species_label], spacing=8),
                    ft.Row([self._sprite_holder,
                            ft.Column([ft.Row([
                                ft.Container(self.species_box.control, expand=True),
                                self._all_species_button,
                            ], spacing=6, expand=True,
                                vertical_alignment=ft.CrossAxisAlignment.START)], expand=True)],
                           spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                ], spacing=8, tight=True),
            ),
            self._details,
        ]
        if self._error_text.value:
            children.append(self._error_text)
        if self._result_holder.controls:
            children.append(self._result_holder)
        return children

    # ------------------------------------------------------------------ egg check
    def _shown_eggs(self) -> list[dict]:
        """Eggs the console showed on its trade screen for this game, newest first (egg_watch)."""
        return [egg for egg in getattr(self.app, "shown_eggs", []) if egg.get("game") == self.game]

    def refresh_eggs(self) -> None:
        """A shown egg arrived: redraw the check tab, which starts reading a new egg."""
        if self.tab == "check":
            self._show_root()

    def _check_root(self) -> list[ft.Control]:
        eggs = self._shown_eggs()
        if not eggs:
            return [t.card(tr("egg.check_title", "检验宝可梦蛋"), t.text(
                tr("egg.check_hint", "交换时在游戏里选中一枚蛋、还没有确认交换，pokeldn 读到它后就会在这里显示"
                                     "蛋里是什么宝可梦，以及个体值、异色、性别等。"), 13, t.MUTED))]
        return [self._egg_card(egg) for egg in eggs]

    def _egg_card(self, egg: dict) -> ft.Control:
        data = egg["data"]
        state = self._egg_cards.get(data)
        if state is None:
            self._egg_cards[data] = {"pending": True}
            threading.Thread(target=self._decode_egg, args=(data,), daemon=True).start()
            state = self._egg_cards[data]     # read again: a quick answer may already be in
        if state.get("pending"):
            return ft.Container(
                t.text(tr("egg.check_reading", "正在读取蛋…"), 13, t.MUTED),
                padding=14, border_radius=10, bgcolor=t.PANEL, border=ft.Border.all(1, t.BORDER))
        if state.get("error"):
            return ft.Container(
                ft.Column([
                    ft.Text(tr("egg.check_unreadable", "读不出这枚蛋"), size=14, weight=ft.FontWeight.BOLD),
                    t.text(str(state["error"]), 12, t.RED, selectable=True),
                ], spacing=4, tight=True),
                padding=14, border_radius=10, bgcolor=t.PANEL, border=ft.Border.all(1, t.RED))
        info = state["info"]
        sid = int(info.get("species_id") or 0)
        form = int(info.get("form_id") or 0)
        shiny = bool(info.get("shiny"))
        name = translate(str(info.get("species") or sid))
        form_name = translate(str(info.get("form") or ""))
        if form_name and form_name.lower().startswith("form "):
            form_name = ""
        gender = info.get("gender")
        gender_symbol = {0: " ♂", 1: " ♀", 2: " " + tr("egg.genderless", "无性别")}.get(gender, "")
        inside = name + (f" · {form_name}" if form_name else "") + (f" · {tr('egg.shiny', '异色')} ✦" if shiny else "") + gender_symbol
        title = tr("egg.check_inside", "蛋里是 {value0}", value0=inside)
        legal = bool(info.get("legal"))
        status = tr("egg.legal", "合法") if legal else tr("egg.illegal", "非法")
        status_color = t.GREEN if legal else t.RED
        lines: list[ft.Control] = []
        gender_word = {0: tr("egg.male", "雄性"), 1: tr("egg.female", "雌性"), 2: tr("egg.genderless", "无性别")}.get(gender)
        pairs = [(tr("egg.shiny", "异色"), tr("pokemon.yes_85a39a", "Yes") if shiny else tr("pokemon.no_1ea442", "No"))]
        if gender_word:
            pairs.append((tr("egg.gender", "性别"), gender_word))
        for key, label in (("nature", tr("egg.nature", "性格")), ("ability", tr("egg.ability", "特性")),
                           ("ball", tr("egg.ball", "精灵球")), ("held_item", tr("egg.item", "携带物"))):
            value = translate(str(info.get(key) or ""))
            if value:
                pairs.append((label, value))
        details = [f"{label}: {value}" for label, value in pairs]
        if details:
            lines.append(t.text(" · ".join(details), 12, t.MUTED, selectable=True))
        ivs = (info.get("battle") or {}).get("ivs") or []
        if len(ivs) == 6:
            labels = (tr("pokemon.hp_9449a7", "HP"), tr("pokemon.atk_f231c4", "Atk"),
                      tr("pokemon.def_fcc0fc", "Def"), tr("pokemon.spa_099d09", "SpA"),
                      tr("pokemon.spd_08fc8c", "SpD"), tr("pokemon.spe_80f7bc", "Spe"))
            lines.append(t.text(f"{tr('egg.iv', '个体值')}: " + " · ".join(
                f"{label} {value}" for label, value in zip(labels, ivs)), 12, t.SOFT, selectable=True))
        moves = info.get("moves") or []
        if moves:
            lines.append(t.text(f"{tr('egg.moves', '招式')}: " + " · ".join(
                translate(str(move)) for move in moves), 12, t.SOFT, selectable=True))
        if not legal and info.get("problems"):
            lines.append(t.text(str(info["problems"]), 11, t.RED, selectable=True))
        when = time.strftime("%H:%M:%S", time.localtime(egg.get("at") or time.time()))
        lines.append(t.text(tr("egg.check_found", "交换中检测到 · {value0}", value0=when), 11, t.MUTED))
        sprite = Sprite(self.app, sid, shiny, size=MINI, form=display_form(self.game, sid, form))
        return ft.Container(
            ft.Column([
                ft.Row([
                    sprite.control,
                    ft.Container(ft.Text(title, size=14, weight=ft.FontWeight.BOLD, selectable=True), expand=True),
                    t.text(status, 12, status_color, weight=ft.FontWeight.BOLD),
                ], spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                *lines,
            ], spacing=6, tight=True),
            padding=14, border_radius=10, bgcolor=t.PANEL, border=ft.Border.all(1, status_color))

    def _decode_egg(self, data: bytes) -> None:
        """Reads a shown egg record with PKHeX for the check tab: what species, IVs, shine, gender."""
        try:
            state = {"info": SERVICE.check_bytes(self.game, data)}
        except Exception as exc:  # noqa: BLE001
            state = {"error": error_message(exc)}

        def apply() -> None:
            if data not in self._egg_cards:
                return
            self._egg_cards[data] = state
            if self.tab == "check":
                self._show_root()

        self.app.ui(apply)

    def _show_loading(self) -> None:
        self._error_text.value = tr("egg.loading", "正在加载...")
        self._error_text.color = t.MUTED
        self._show_root()

    # ------------------------------------------------------------------ events
    def _picked_species(self, e) -> None:
        try:
            sid = int(e.control.value)
        except (TypeError, ValueError):
            return
        self._choose_species(sid, update_box=False)

    def _choose_species(self, sid: int, update_box: bool = True) -> None:
        if sid not in self.species_names:
            return
        self.state["species"] = sid
        self.state["form"] = 0
        self.state["gender"] = "random"
        self.state["size"] = ""
        self.state["weight"] = ""
        self.state["marks"] = [0] * 6
        self._options = {k: v for k, v in self._options.items() if k[0] != sid}
        if update_box:
            self.species_box.value = str(sid)
            self.species_box.input.value = self.species_names.get(sid, str(sid))
        self._species_label.value = self._title_text()
        self._reset_for_species()
        self._refresh_all()
        self._emit()
        self._show_root()

    # ------------------------------------------------------------------ species grid dialog
    def _open_species_grid(self, _e=None) -> None:
        if not self.species:
            return
        self._grid_items = sorted(self.species, key=lambda s: int(s["id"]))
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
            actions=[t.button("关闭", lambda e: self.app.page.pop_dialog(), filled=False)],
        ))

    def _grid_filtered(self) -> list[dict]:
        query = (self._grid_query or "").strip().casefold()
        if not query:
            return self._grid_items
        return [
            item for item in self._grid_items
            if query in str(item["id"]) or query in str(item["name"]).casefold()
        ]

    def _grid_tile(self, item: dict) -> ft.Control:
        sid = int(item["id"])
        name = str(item["name"])
        selected = sid == self.state["species"]
        return ft.Container(
            ft.Column([
                Sprite(self.app, sid, False, size=MINI).control,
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
        pages = max(1, (len(items) + GRID_PAGE_SIZE - 1) // GRID_PAGE_SIZE)
        self._grid_page = max(0, min(self._grid_page, pages - 1))
        start = self._grid_page * GRID_PAGE_SIZE
        page_items = items[start:start + GRID_PAGE_SIZE]
        if page_items:
            self._grid.controls = [self._grid_tile(item) for item in page_items]
        else:
            self._grid.controls = [ft.Container(
                t.text("没有匹配的宝可梦", 12, t.MUTED),
                padding=12,
                alignment=ft.Alignment.CENTER,
            )]
        self._grid_info.value = f"共 {len(items)} 只宝可梦"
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

    def _pick_from_grid(self, sid: int) -> None:
        self.app.page.pop_dialog()
        self._choose_species(sid)

    def _form_changed(self, e) -> None:
        try:
            form = int(e.control.value)
        except (TypeError, ValueError):
            return
        self.state["form"] = form
        self._reset_for_species()
        self._refresh_all()
        self._emit()

    def _shiny_changed(self, e_or_key) -> None:
        value = str(e_or_key) if isinstance(e_or_key, str) else (
            "yes" if getattr(e_or_key.control, "value", False) else "no")
        self.state["shiny"] = value if value in ("random", "no", "yes") else "no"
        self._refresh_all()
        self._emit()

    def _state_setter(self, key: str):
        def handler(e_or_key) -> None:
            self.state[key] = str(e_or_key) if isinstance(e_or_key, str) else str(e_or_key.control.value)
            if key == "gender":
                self._refresh_all()
            if key == "ball" and self._show_ball_icon is not None:
                self._show_ball_icon(self.state[key])
            self._emit()
        return handler

    def _iv_entry_changed(self, e, stat: str) -> None:
        values = self.state.setdefault("ivs", {})
        raw = (e.control.value or "").strip()
        if raw.isdigit() and int(raw) <= 31:
            values[stat] = int(raw)
            t.mark_invalid(e.control, False)
        else:
            values.pop(stat, None)
            t.mark_invalid(e.control, bool(raw))
        self._emit()

    def _iv_preset(self, mode: str) -> None:
        if mode == "clear":
            self.state["ivs"] = {}
        elif mode == "6v":
            self.state["ivs"] = {k: 31 for k in STAT_KEYS}
        elif mode == "0atk":
            values = dict(self.state.get("ivs") or {})
            values["atk"] = 0
            self.state["ivs"] = values
        elif mode == "0spe":
            values = dict(self.state.get("ivs") or {})
            values["spe"] = 0
            self.state["ivs"] = values
        self._iv_sync()
        self._emit()

    def _iv_sync(self) -> None:
        values = self.state.get("ivs") or {}
        for key, box in getattr(self, "_iv_fields", {}).items():
            text = str(values[key]) if key in values else ""
            try:
                box.value = text
                t.mark_invalid(box, False)
                box.update()
            except Exception:
                pass

    def _iv_control(self) -> ft.Control:
        values = self.state.get("ivs") or {}
        self._iv_fields = {}
        boxes = []
        stats = (
            ("hp", tr("pokemon.hp_9449a7", "HP")),
            ("atk", tr("pokemon.atk_f231c4", "Atk")),
            ("def", tr("pokemon.def_fcc0fc", "Def")),
            ("spa", tr("pokemon.spa_099d09", "SpA")),
            ("spd", tr("pokemon.spd_08fc8c", "SpD")),
            ("spe", tr("pokemon.spe_80f7bc", "Spe")),
        )
        for key, name in stats:
            box = t.field(
                value=str(values.get(key, "")), hint="-", mono=True, expand=True,
                digits=True, limit=3, content_padding=ft.Padding(6, 8, 6, 8),
                text_align=ft.TextAlign.CENTER,
                on_change=lambda e, stat=key: self._iv_entry_changed(e, stat),
            )
            self._iv_fields[key] = box
            boxes.append(t.labeled_control(name, box, expand=True))
        head = ft.Column([
            ft.Row([
                t.text(f"{tr('egg.iv', '个体值')} (0-31)", 12, t.MUTED, expand=True,
                       max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
            ]),
            ft.Row([
                t.pill_button(tr("pokemon.ivs_0_atk", "0 Atk"), lambda _e: self._iv_preset("0atk")),
                t.pill_button(tr("pokemon.ivs_0_spe", "0 Spe"), lambda _e: self._iv_preset("0spe")),
                t.pill_button(tr("pokemon.ivs_6v", "6V"), lambda _e: self._iv_preset("6v")),
                t.pill_button(tr("pokemon.ev_clear", "Clear"), lambda _e: self._iv_preset("clear")),
            ], spacing=8, wrap=True, run_spacing=6, alignment=ft.MainAxisAlignment.END),
        ], spacing=6, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
        return ft.Column([head, ft.Row(boxes, spacing=6)], spacing=6)

    def _size_entry_changed(self, e, key: str) -> None:
        value = (e.control.value or "").strip()
        self.state[key] = value if value.isdigit() else ""
        self._emit()

    def _size_choice_changed(self, key: str, choice) -> None:
        choice = str(choice)
        value = {"random": "", "min": "0", "mid": "128", "max": "255"}.get(
            choice, choice if choice.isdigit() else "")
        self._size_preset(key, value)

    def _size_choice_control(self, key: str) -> ft.Container:
        raw = str(self.state.get(key) or "")
        preset = {"": "random", "0": "min", "128": "mid", "255": "max"}.get(raw, raw)
        choices = [
            ("random", tr("egg.random", "随机")),
            ("min", tr("egg.min", "最小")),
            ("mid", tr("egg.mid", "中等")),
            ("max", tr("egg.max", "最大")),
        ]
        if raw.isdigit() and raw not in ("0", "128", "255"):
            choices.append((raw, raw))
        return t.choice_field(choices, preset, lambda choice, k=key: self._size_choice_changed(k, choice))

    def _size_preset(self, key: str, preset: str) -> None:
        self.state[key] = preset
        self._refresh_all()
        self._emit()

    def _mark_preset(self, mode: str) -> None:
        if mode == "clear":
            self.state["marks"] = [0] * 6
        elif mode == "all":
            self.state["marks"] = [1] * 6
        elif mode == "all_red":
            self.state["marks"] = [2] * 6
        elif mode == "preset":
            settings = self.settings or getattr(self.app, "settings", None)
            choice = int(getattr(settings, "default_markings", 0) or 0)
            if choice == 3:
                pattern = list(getattr(settings, "custom_markings", []) or [])
                pattern += [0] * (6 - len(pattern))
                values = [int(v) for v in pattern[:6]]
            else:
                values = [choice] * 6
            if not getattr(self, "_mark_color", True):
                values = [1 if v else 0 for v in values]
            self.state["marks"] = values
        self._redraw_marks()
        self._emit()

    def _mark_click(self, index: int) -> None:
        marks = self.state["marks"]
        marks[index] = (int(marks[index]) + 1) % (3 if getattr(self, "_mark_color", True) else 2)
        self._mark_colors()
        self._emit()

    def _mark_colors(self) -> None:
        for i, button in enumerate(self._marks_buttons):
            on = int(self.state["marks"][i])
            tint = t.FAINT if on == 0 else (t.RED if on == 2 else t.BLUE)
            button.content.color = tint
            button.bgcolor = (ft.Colors.with_opacity(0.06, "#FFFFFF") if on == 0
                              else ft.Colors.with_opacity(0.16, tint))
            try:
                button.update()
            except RuntimeError:
                pass

    def _redraw_marks(self) -> None:
        self._mark_colors()

    # ------------------------------------------------------------------ view
    def _refresh_all(self) -> None:
        if not self.state["species"]:
            self._species_label.value = self._title_text()
            self._sprite.show(0, False)
            placeholder = (tr("egg.choose_species", "选择一只宝可梦") if self.species
                           else tr("egg.empty", "没有可用的蛋数据"))
            self._details.controls = [t.card(tr("egg.options", "选项"), t.text(placeholder, 13, t.MUTED))]
            self._sprite_holder.content = self._sprite.control
            self._show_root()
            return
        sid = self.state["species"]
        form = self.state["form"]
        display = display_form(self.game, sid, form)
        try:
            opts = self._options_for(sid, form)
        except Exception as exc:  # noqa: BLE001
            opts = {}
            self._error_text.value = error_message(exc)
            self._error_text.color = t.RED
        else:
            self._error_text.value = ""
        forms_available = sorted(self.forms.get(sid, {0}))
        form_options = []
        known = {int(f["id"]): f for f in opts.get("forms", [])}
        for fid in forms_available:
            item = known.get(fid)
            label = translate(str(item["name"])) if item else (tr("egg.base_form", "本体") if fid == 0 else str(fid))
            if fid == 0 and label.lower().startswith("form "):
                label = tr("egg.base_form", "本体")
            form_options.append(ft.DropdownOption(key=str(fid), text=label))
        self._form_dropdown.options = form_options
        self._form_dropdown.value = str(form)
        self._form_dropdown.disabled = len(forms_available) <= 1

        genders = self._available_genders(sid, form)
        self._sprite.show(sid, self.state["shiny"] == "yes", form=display)
        self._title_text_value = self._title_text()
        self._species_label.value = self._title_text_value

        # gender control
        if genders == [2]:
            self._gender_mode = ft.Column([
                t.text(tr("egg.gender", "性别"), 12, t.MUTED),
                t.choice_field(
                    [("random", tr("egg.genderless", "无性别"))],
                    "random", self._state_setter("gender"),
                ),
            ], spacing=4, tight=True)
        else:
            choices = [("random", tr("egg.random", "随机"))]
            if 0 in genders:
                choices.append(("0", tr("egg.male", "雄性")))
            if 1 in genders:
                choices.append(("1", tr("egg.female", "雌性")))
            self._gender_mode = ft.Column([
                t.text(tr("egg.gender", "性别"), 12, t.MUTED),
                t.choice_field(choices, self.state["gender"], self._state_setter("gender")),
            ], spacing=4, tight=True)

        # ball / nature dropdowns
        ball_items = [b for b in opts.get("balls", []) if int(b["id"]) not in EGG_BALL_BLACKLIST]
        balls = [("random", tr("egg.random", "随机"))] + [
            (str(b["id"]), translate(str(b["name"]))) for b in ball_items
        ]
        natures = [("random", tr("egg.random", "随机"))] + [
            (str(n["id"]), translate(str(n["name"]))) for n in opts.get("natures", [])
        ]
        ball_keys = {str(b["id"]) for b in ball_items}
        if self.state["ball"] != "random" and self.state["ball"] not in ball_keys:
            self.state["ball"] = "random"
        nature_keys = {str(n["id"]) for n in opts.get("natures", [])}
        if self.state["nature"] != "random" and self.state["nature"] not in nature_keys:
            self.state["nature"] = "random"
        abilities = [("random", tr("egg.random", "随机"))] + [
            (str(a["id"]), translate(str(a["name"]))) for a in opts.get("abilities", [])
        ]
        ability_keys = {str(a["id"]) for a in opts.get("abilities", [])}
        if self.state.get("ability", "random") != "random" and self.state["ability"] not in ability_keys:
            self.state["ability"] = "random"
        ability_col = None
        if opts.get("abilities"):
            ability_col = ft.Column([
                t.text(tr("pokemon.ability_9c40ae", "Ability"), 12, t.MUTED),
                t.dropdown(abilities, self.state.get("ability", "random"), self._state_setter("ability")),
            ], spacing=4, tight=True)
        if self.game != "frlg":
            ball_dropdown = t.dropdown(balls, self.state["ball"], self._state_setter("ball"))
            self._show_ball_icon = icon_choices(self.app, ball_dropdown, ball_items)
            ball_col = ft.Column([
                t.text(tr("egg.ball", "精灵球"), 12, t.MUTED),
                ball_dropdown,
            ], spacing=4, tight=True)
        else:
            self.state["ball"] = "random"
            self._show_ball_icon = None
            ball_col = None
        # form field
        if self.game == "frlg":
            self.state["form"] = 0
            form_col = None
        else:
            form_col = ft.Column([
                t.text(tr("egg.form", "形态"), 12, t.MUTED),
                self._form_dropdown,
            ], spacing=4, tight=True, expand=True)
        shiny_control = t.choice_field(
            [("random", tr("egg.random", "随机")),
             ("no", tr("pokemon.no_1ea442", "No")),
             ("yes", tr("pokemon.yes_85a39a", "Yes"))],
            self.state.get("shiny", "no"),
            self._shiny_changed,
        )
        # size/weight fields: entry on the left, preset buttons on the right.
        # Flex 1:2 keeps the entry aligned with one option column on desktop and
        # leaves enough room for all four presets on a phone.
        size_rows = []
        if opts.get("size"):
            size_entry = t.field(value=self.state["size"], hint="0-255",
                                 on_change=lambda e: self._size_entry_changed(e, "size"),
                                 expand=1)
            size_choice = self._size_choice_control("size")
            size_choice.expand = 2
            size_rows.append(ft.Column([
                t.text(tr("egg.size", "体型 (0-255)"), 12, t.MUTED),
                ft.Row([size_entry, size_choice], spacing=8,
                       vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ], spacing=4, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH))
        if opts.get("weight"):
            weight_entry = t.field(value=self.state["weight"], hint="0-255",
                                   on_change=lambda e: self._size_entry_changed(e, "weight"),
                                   expand=1)
            weight_choice = self._size_choice_control("weight")
            weight_choice.expand = 2
            size_rows.append(ft.Column([
                t.text(tr("egg.weight", "体重 (0-255)"), 12, t.MUTED),
                ft.Row([weight_entry, weight_choice], spacing=8,
                       vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ], spacing=4, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH))

        # marks
        marks_mode = opts.get("markings") or {}
        mark_enabled = bool(marks_mode.get("mode") or marks_mode.get("count"))
        mark_count = min(6, int(marks_mode.get("count") or 6))
        self._mark_color = marks_mode.get("mode") == "color"
        self._marks_buttons = []
        for i, glyph in enumerate(MARK_GLYPHS[:mark_count]):
            on = int(self.state["marks"][i])
            tint = t.FAINT if on == 0 else (t.RED if on == 2 else t.BLUE)
            self._marks_buttons.append(ft.Container(
                content=t.text(glyph, 20, tint),
                width=38, height=32, border_radius=8,
                bgcolor=(ft.Colors.with_opacity(0.06, "#FFFFFF") if on == 0
                         else ft.Colors.with_opacity(0.16, tint)),
                alignment=ft.Alignment.CENTER,
                on_click=(lambda _e, i=i: self._mark_click(i)) if mark_enabled else None,
            ))
        mark_head = ft.Row([
            t.text(tr("egg.marks", "标记"), 12, t.MUTED),
            ft.Row([
                t.pill_button(tr("egg.mark_preset", "预设"), lambda _e: self._mark_preset("preset")),
                *([
                    t.pill_button(tr("egg.mark_all", "全蓝"), lambda _e: self._mark_preset("all")),
                    t.pill_button(tr("egg.mark_all_red", "全红"), lambda _e: self._mark_preset("all_red")),
                ] if self._mark_color else []),
                t.pill_button(tr("egg.mark_clear", "清除"), lambda _e: self._mark_preset("clear")),
            ], spacing=4, tight=True),
        ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN, vertical_alignment=ft.CrossAxisAlignment.CENTER)
        marks_control = ft.Column([
            mark_head,
            ft.Row(self._marks_buttons, spacing=8, wrap=True),
            t.text("" if mark_enabled else tr("egg.marks_none", "该版本不支持标记"), 11, t.MUTED) if not mark_enabled else ft.Container(height=0),
        ], spacing=4, tight=True)

        fields = [
            ft.Column([t.text(tr("egg.shiny", "异色"), 12, t.MUTED), shiny_control], spacing=4, tight=True),
            ft.Column([t.text(tr("egg.nature", "性格"), 12, t.MUTED), t.dropdown(natures, self.state["nature"], self._state_setter("nature"))], spacing=4, tight=True),
            ball_col,
            form_col,
            ability_col,
            self._gender_mode,
        ]
        fields = [f for f in fields if f is not None]
        controls: list[ft.Control] = [t.grid(fields, columns=1 if t.compact else 3)]
        controls.extend(size_rows)
        controls.append(self._iv_control())
        controls.append(marks_control)
        controls.append(ft.Row([
            t.button(tr("egg.build", "生成"), self._build),
        ], alignment=ft.MainAxisAlignment.END))
        self._details.controls = [t.card(tr("egg.options", "选项"), ft.Column(controls, spacing=10, tight=True))]
        self._sprite_holder.content = self._sprite.control
        if self._result is not None:
            self._result_holder.controls = [self._result]
        self._show_root()

    # ------------------------------------------------------------------ generate
    def _request(self) -> dict:
        st = self.state
        sid = int(st["species"])
        if not sid:
            return {
                "game": self.game,
                "species": 0,
                "form": 0,
                "options": {},
                "trainer": dict(self._trainer(self.game)),
            }
        options: dict = {}
        if int(st["form"]) != 0 and self.game != "frlg":
            options["form"] = int(st["form"])
        try:
            opts = self._options_for(sid, int(st["form"]))
        except Exception:
            opts = {}
        if st["nature"] != "random":
            try:
                options["nature"] = int(st["nature"])
            except ValueError:
                pass
        if st["ball"] != "random" and self.game != "frlg":
            try:
                options["ball"] = int(st["ball"])
            except ValueError:
                pass
        if st.get("ability", "random") != "random":
            try:
                options["ability"] = int(st["ability"])
            except ValueError:
                pass
        ivs = {
            key: int(value)
            for key, value in (st.get("ivs") or {}).items()
            if key in STAT_KEYS and 0 <= int(value) <= 31
        }
        if ivs:
            options["ivs"] = ivs
            options["effort"] = {k: 0 for k in STAT_KEYS}
        if st["gender"] != "random":
            try:
                options["gender"] = int(st["gender"])
            except ValueError:
                pass
        if opts.get("size") and st["size"] != "":
            try:
                options["size"] = int(st["size"])
            except ValueError:
                pass
        if opts.get("weight") and st["weight"] != "":
            try:
                options["weight"] = int(st["weight"])
            except ValueError:
                pass
        marks = [int(x) for x in st["marks"]]
        if any(marks):
            options["markings"] = marks
        trainer = dict(self._trainer(self.game))
        request = {
            "game": self.game,
            "species": sid,
            "form": int(st["form"]),
            "options": options,
            "trainer": trainer,
        }
        if st.get("shiny") == "yes":
            request["shiny"] = True
        elif st.get("shiny") == "no":
            request["shiny"] = False
        return request

    def _emit(self) -> None:
        try:
            self.on_change(self._request())
        except Exception:
            pass

    def _build(self, _e=None) -> None:
        if not self.state["species"]:
            return
        if self._hatchable and int(self.state["species"]) not in self._hatchable:
            self._error_text.value = tr("egg.cannot_breed", "这只宝可梦不能生蛋。")
            self._error_text.color = t.RED
            self._safe_update()
            return
        self._error_text.value = tr("egg.generating", "正在生成并检查合法性...")
        self._error_text.color = t.MUTED
        self._show_root()

        def work() -> None:
            try:
                req = self._request()
                reply = SERVICE.make(
                    req["game"], req["species"], req["trainer"],
                    version="", shiny=req.get("shiny"),
                    options=req["options"], as_egg=True,
                )
                error = ""
            except Exception as exc:  # noqa: BLE001
                reply, error = None, error_message(exc)
            def done() -> None:
                if error or not reply:
                    self._error_text.value = error or tr("egg.failed", "生成失败")
                    self._error_text.color = t.RED
                    self._result = None
                    self._result_holder.controls = []
                    self._safe_update()
                    return
                self._error_text.value = ""
                self._result = self._result_card(reply)
                self._result_holder.controls = [self._result]
                self._safe_update()
            self.app.ui(done)

        threading.Thread(target=work, daemon=True).start()

    def _result_card(self, reply: dict) -> ft.Control:
        game = self.game
        sid = int(reply.get("species_id") or self.state["species"])
        form = int(reply.get("form_id") or 0)
        shiny = bool(reply.get("shiny"))
        name = translate(str(reply.get("species") or self.species_names.get(sid, sid)))
        form_name = translate(str(reply.get("form") or ""))
        title_parts = [name]
        if form_name and not form_name.lower().startswith("form "):
            title_parts.append(form_name)
        title = tr("egg.result_name", "蛋") + " · " + " · ".join(title_parts)
        if reply.get("shiny"):
            title += " ✦"
        gender = reply.get("gender")
        gender_symbol = {0: " ♂", 1: " ♀", 2: " " + tr("egg.genderless", "无性别")}.get(gender, "")
        title += gender_symbol
        nature = translate(str(reply.get("nature") or ""))
        if nature:
            title += f" · {nature}"
        ability = translate(str(reply.get("ability") or ""))
        if ability:
            title += f" · {ability}"
        ball = translate(str(reply.get("ball") or ""))
        if ball:
            title += f" · {ball}"
        legal = bool(reply.get("legal"))
        status = (tr("egg.legal", "合法") if legal else tr("egg.illegal", "非法"))
        status_color = t.GREEN if legal else t.RED
        lines = []
        notes = reply.get("notes") or []
        if notes:
            lines.append(t.text(" · ".join(translate(str(x)) for x in notes), 12, t.MUTED, selectable=True))
        if not legal and reply.get("problems"):
            lines.append(t.text(str(reply["problems"]), 11, t.RED, selectable=True))
        details = []
        for key, label in (("nature", tr("egg.nature", "性格")), ("ability", tr("egg.ability", "特性")), ("held_item", tr("egg.item", "携带物"))):
            value = translate(str(reply.get(key) or ""))
            if value:
                details.append((label, value))
        moves = reply.get("moves") or []
        if moves:
            lines.append(t.text(" · ".join(translate(str(m)) for m in moves), 12, t.SOFT, selectable=True))
        if details:
            lines.append(t.text(" · ".join(f"{k}: {v}" for k, v in details), 11, t.MUTED, selectable=True))
        return ft.Container(
            content=ft.Column([
                ft.Row([
                    ft.Text(title, size=14, weight=ft.FontWeight.BOLD, selectable=True),
                    ft.Container(expand=True),
                    t.text(status, 12, status_color, weight=ft.FontWeight.BOLD),
                ], vertical_alignment=ft.CrossAxisAlignment.CENTER),
                *lines,
            ], spacing=6, tight=True),
            padding=14, border_radius=10, bgcolor=t.PANEL,
            border=ft.Border.all(1, status_color),
        )

    def _safe_update(self) -> None:
        self._show_root()

    @property
    def control(self) -> ft.Control:
        return self._root
