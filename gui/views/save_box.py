"""保存文件中宝可梦的盒子式预览。"""

from __future__ import annotations

import os
import re
import threading
from pathlib import Path

import flet as ft

from gui import theme as t
from gui.localization import SERVICE, error_message, translate
from gui.views.sprites import MINI, Sprite
from gui.views.widgets import PathField

TRAINER_GAMES = ("frlg", "rse", "lgpe", "bdsp", "swsh", "pla", "sv", "za")
MAX_SAVE_BYTES = 64 * 1024 * 1024
BOX_COLS = 6
BOX_ROWS = 5
BOX_SLOTS = BOX_COLS * BOX_ROWS
TILE_HEIGHT = 72
GRID_HEIGHT = BOX_ROWS * TILE_HEIGHT + (BOX_ROWS - 1) * 6 + 16
WHERE_PATTERN = re.compile(r"^(.*?),\s*slot\s*(\d+)\s*$", re.IGNORECASE)
BOX_PATTERN = re.compile(r"^box\s*(\d+)$", re.IGNORECASE)
MARK_GLYPHS = ("●", "▲", "■", "♥", "★", "◆")
GENDER_NAMES = {0: "雄性", 1: "雌性", 2: "无性别"}


class SaveBoxPicker:
    """存档文件路径、允许非法开关以及按游戏盒子分页的宝可梦预览。"""

    def __init__(self, app, game: str, value, on_change, settings=None,
                 label: str = "存档文件", help_text: str = "") -> None:
        self.app = app
        self.game = game
        self.on_change = on_change
        self.settings = settings
        self.label = label
        self.help_text = help_text
        self._state = self._normalize(value)
        self._token = 0
        self._load_lock = threading.Lock()
        self._timer: threading.Timer | None = None
        self._loading = False
        self._error = ""
        self._save_name = ""
        self._records: list[dict] = []
        self._pages: list[dict] = []
        self._page = 0
        self._slot_records: list[dict | None] = []
        self._tiles: list[ft.Container] = []
        self._selected: dict | None = None
        self._selected_slot = -1
        self._build_controls()
        if self._state["save"]:
            self._schedule_load(0.05)

    # ---------------------------------------------------------------- state
    @staticmethod
    def _normalize(value) -> dict:
        if isinstance(value, dict):
            save = str(value.get("save") or "").strip()
            allow = bool(value.get("allow_illegal"))
        elif isinstance(value, str):
            save, allow = value.strip(), False
        else:
            save, allow = "", False
        return {"save": save, "allow_illegal": allow}

    def _trainer(self, game: str) -> dict:
        if self.settings is not None:
            try:
                trainer = self.settings.trainer(game)
                if trainer:
                    return dict(trainer)
            except Exception:
                pass
        return {"ot": "GEE", "tid": 0, "sid": 0, "language": 2, "gender": 0}

    def _emit(self) -> None:
        try:
            self.on_change(dict(self._state))
        except Exception:
            pass

    # ---------------------------------------------------------------- layout
    def _build_controls(self) -> None:
        self._path = PathField(self.app.picker, lambda: os.path.expanduser("~"),
                               self._state["save"], "file", (), self._path_changed)
        self._file_card = t.card(self.label, self._path.control, self.help_text)
        self._allow_switch = t.switch(self._state["allow_illegal"], self._allow_changed)
        self._switch_card = t.card(
            "允许非法", None,
            "关闭时只传送合法的宝可梦；开启后非法的宝可梦也会按存档原样传送。",
            trailing=self._allow_switch,
        )
        self._left_glyph = t.text("◀", 18, t.FAINT, text_align=ft.TextAlign.CENTER)
        self._right_glyph = t.text("▶", 18, t.FAINT, text_align=ft.TextAlign.CENTER)
        self._left_btn = ft.Container(
            self._left_glyph, width=40, height=40, alignment=ft.Alignment.CENTER,
            border_radius=10, bgcolor=t.BG, on_click=self._prev_page,
        )
        self._right_btn = ft.Container(
            self._right_glyph, width=40, height=40, alignment=ft.Alignment.CENTER,
            border_radius=10, bgcolor=t.BG, on_click=self._next_page,
        )
        self._box_dropdown = t.dropdown([], None, self._box_changed, width=220)
        self._box_dropdown.expand = False
        self._box_dropdown.disabled = True
        header = ft.Row([
            self._left_btn,
            ft.Container(self._box_dropdown, expand=True, alignment=ft.Alignment.CENTER),
            self._right_btn,
        ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER)
        self._grid_box = ft.Container(
            height=GRID_HEIGHT, bgcolor=t.BG, border_radius=12,
            border=ft.Border.all(1, t.BORDER), padding=8,
            alignment=ft.Alignment.CENTER,
        )
        self._details_btn = t.button("查看详情", self._show_details, disabled=True)
        self._legal_text = t.text("", 12, t.MUTED)
        self._selection_text = t.text("", 12, t.TEXT, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)
        self._source_text = t.text("", 11, t.MUTED)
        footer = ft.Row([
            self._details_btn,
            self._legal_text,
            self._selection_text,
            ft.Container(expand=True),
            self._source_text,
        ], spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER)
        self._box_inner = ft.Column(
            [header, self._grid_box, footer], spacing=10, tight=True,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        )
        self._box_card = t.card("宝可梦盒子", self._box_inner)
        self._root = ft.Column(
            [self._file_card, self._switch_card, self._box_card],
            spacing=t.GAP, tight=True,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        )
        self._show_status("选择存档后在这里列出宝可梦", t.MUTED)
        self._update_controls()

    @property
    def control(self) -> ft.Control:
        return self._root

    # ---------------------------------------------------------------- events
    def _path_changed(self, path: str) -> None:
        self._state["save"] = (path or "").strip()
        self._emit()
        self._schedule_load()

    def _allow_changed(self, e) -> None:
        self._state["allow_illegal"] = bool(e.control.value)
        self._emit()

    def _prev_page(self, _e=None) -> None:
        if self._page > 0:
            self._page -= 1
            self._selected = None
            self._selected_slot = -1
            self._render_pages()
            self._update_controls()

    def _next_page(self, _e=None) -> None:
        if self._page < len(self._pages) - 1:
            self._page += 1
            self._selected = None
            self._selected_slot = -1
            self._render_pages()
            self._update_controls()

    def _box_changed(self, e) -> None:
        try:
            page = int(e.control.value)
        except (TypeError, ValueError):
            return
        if 0 <= page < len(self._pages):
            self._page = page
            self._selected = None
            self._selected_slot = -1
            self._render_pages()
            self._update_controls()

    def _tile_click(self, slot: int) -> None:
        if not (0 <= slot < len(self._slot_records)) or not self._slot_records[slot]:
            return
        self._selected = self._slot_records[slot]
        self._selected_slot = slot
        self._style_tiles()
        self._sync_footer()
        self._update_controls()

    # ---------------------------------------------------------------- loading
    def _schedule_load(self, delay: float = 0.35) -> None:
        self._token += 1
        token = self._token
        if self._timer is not None:
            try:
                self._timer.cancel()
            except Exception:
                pass
            self._timer = None
        path = self._state["save"]
        if not path:
            self._loading = False
            self._error = ""
            self._records = []
            self._pages = []
            self._page = 0
            self._selected = None
            self._selected_slot = -1
            self._slot_records = []
            self._render_pages()
            self._show_status("选择存档后在这里列出宝可梦", t.MUTED)
            self._update_controls()
            return
        self._loading = True
        self._error = ""
        self._pages = []
        self._records = []
        self._page = 0
        self._selected = None
        self._selected_slot = -1
        self._slot_records = []
        self._render_pages()
        self._show_status("正在读取存档...", t.MUTED)
        self._update_controls()
        self._timer = threading.Timer(delay, self._load, args=(token, path))
        self._timer.daemon = True
        self._timer.start()

    def _load(self, token: int, path: str) -> None:
        records: list[dict] = []
        save_name = ""
        error = ""
        try:
            source = Path(os.path.expanduser(path))
            if not source.is_file():
                raise FileNotFoundError(path)
            if source.stat().st_size > MAX_SAVE_BYTES:
                raise ValueError("存档文件过大（最大 64 MB）")
            data = source.read_bytes()
            trainers = {name: self._trainer(name) for name in TRAINER_GAMES}
            with self._load_lock:
                old = getattr(SERVICE, "allow_illegal", False)
                try:
                    SERVICE.allow_illegal = True
                    reply = SERVICE.import_records(data, source.name, trainers)
                finally:
                    SERVICE.allow_illegal = old
            records = list(reply.get("pokemon") or [])
            save_name = str(reply.get("save") or source.name)
        except Exception as exc:
            error = error_message(exc)

        def finish() -> None:
            if token != self._token:
                return
            self._loading = False
            self._error = error
            self._records = records
            self._save_name = save_name
            self._page = 0
            self._selected = None
            self._selected_slot = -1
            self._build_pages()
            self._render_pages()
            self._update_controls()

        self.app.ui(finish)

    def _build_pages(self) -> None:
        party: dict[int, dict] = {}
        boxes: dict[int, dict[int, dict]] = {}
        others: dict[str, dict[int, dict]] = {}
        unknown: dict[int, dict] = {}
        sequence = 0
        for record in self._records:
            where = str(record.get("where") or "")
            match = WHERE_PATTERN.match(where)
            if match:
                page_name = match.group(1).strip()
                slot = int(match.group(2)) - 1
            else:
                page_name, slot = "", sequence
            if page_name.lower() == "party":
                party.setdefault(slot, record)
            elif box := BOX_PATTERN.match(page_name):
                number = int(box.group(1))
                boxes.setdefault(number, {}).setdefault(slot, record)
            elif page_name:
                others.setdefault(page_name, {}).setdefault(slot % BOX_SLOTS, record)
            else:
                unknown.setdefault(sequence % BOX_SLOTS, record)
            sequence += 1

        self._pages = []
        if party:
            self._pages.append({"label": "同行", "slots": [party.get(i) for i in range(BOX_SLOTS)]})
        if boxes:
            for number in range(1, max(boxes) + 1):
                slots = boxes.get(number, {})
                self._pages.append({"label": f"盒子 {number}",
                                    "slots": [slots.get(i) for i in range(BOX_SLOTS)]})
        for name, slots in others.items():
            self._pages.append({"label": name,
                                "slots": [slots.get(i) for i in range(BOX_SLOTS)]})
        if unknown:
            self._pages.append({"label": "其他",
                                "slots": [unknown.get(i) for i in range(BOX_SLOTS)]})
        if not self._pages and self._records:
            self._pages.append({"label": "其他",
                                "slots": self._records[:BOX_SLOTS]})

    # ---------------------------------------------------------------- rendering
    def _render_pages(self) -> None:
        if self._pages:
            self._box_dropdown.options = [
                ft.DropdownOption(key=str(i), text=page["label"])
                for i, page in enumerate(self._pages)
            ]
            self._box_dropdown.value = str(self._page)
            self._box_dropdown.disabled = False
        else:
            self._box_dropdown.options = []
            self._box_dropdown.value = None
            self._box_dropdown.disabled = True
        self._sync_arrows()
        self._sync_source()

        if not self._pages:
            if self._loading:
                self._show_status("正在读取存档...", t.MUTED)
            elif self._error:
                self._show_status(self._error, t.RED)
            elif not self._state["save"]:
                self._show_status("选择存档后在这里列出宝可梦", t.MUTED)
            else:
                self._show_status("这个存档里没有宝可梦。", t.MUTED)
            self._slot_records = []
            self._tiles = []
            self._selected = None
            self._selected_slot = -1
            self._sync_footer()
            return
        self._slot_records = list(self._pages[self._page]["slots"])
        self._render_grid()
        self._sync_footer()

    def _show_status(self, message: str, color: str) -> None:
        self._grid_box.content = ft.Text(
            message, size=13, color=color, text_align=ft.TextAlign.CENTER,
            style=ft.TextStyle(font_family_fallback=t.FALLBACK_FONTS),
        )

    def _sync_arrows(self) -> None:
        prev_ok = bool(self._pages) and self._page > 0
        next_ok = bool(self._pages) and self._page < len(self._pages) - 1
        self._left_glyph.color = t.MUTED if prev_ok else t.FAINT
        self._right_glyph.color = t.MUTED if next_ok else t.FAINT
        self._left_btn.bgcolor = t.FIELD if prev_ok else t.BG
        self._right_btn.bgcolor = t.FIELD if next_ok else t.BG

    def _sync_source(self) -> None:
        if self._save_name:
            self._source_text.value = f"存档：{self._save_name} · {len(self._records)} 只"
        else:
            self._source_text.value = ""

    def _sync_footer(self) -> None:
        has_selection = self._selected is not None
        self._details_btn.disabled = not has_selection
        if has_selection:
            legal = bool(self._selected.get("legal")) and not self._selected.get("refusal")
            self._legal_text.value = "合法" if legal else "非法"
            self._legal_text.color = t.GREEN if legal else t.RED
            name = translate(str(self._selected.get("species") or "")) or "未知宝可梦"
            gender = GENDER_NAMES.get(self._selected.get("gender"), "未知")
            parts = [name, gender]
            if self._selected.get("shiny"):
                parts.append("⭐")
            self._selection_text.value = " · ".join(parts)
        else:
            self._legal_text.value = ""
            self._legal_text.color = t.MUTED
            self._selection_text.value = ""

    def _render_grid(self) -> None:
        rows: list[ft.Control] = []
        self._tiles = []
        for row in range(BOX_ROWS):
            cells: list[ft.Control] = []
            for col in range(BOX_COLS):
                slot = row * BOX_COLS + col
                record = self._slot_records[slot] if slot < len(self._slot_records) else None
                tile = self._make_tile(slot, record)
                self._tiles.append(tile)
                cells.append(tile)
            rows.append(ft.Row(cells, spacing=6, vertical_alignment=ft.CrossAxisAlignment.START))
        self._grid_box.content = ft.Column(
            rows, spacing=6, tight=True, horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        )

    def _make_tile(self, slot: int, record: dict | None) -> ft.Container:
        if record is None:
            return ft.Container(
                expand=True, height=TILE_HEIGHT, border_radius=8,
                bgcolor=t.CARD, border=ft.Border.all(1, t.DIVIDER),
            )
        species_id = int(record.get("species_id") or 0)
        form_id = int(record.get("form_id") or 0)
        shiny = bool(record.get("shiny"))
        name = translate(str(record.get("species") or "")) or "?"
        if record.get("refusal"):
            name = "无法读取"
        sprite: ft.Control
        if species_id:
            sprite = Sprite(self.app, species_id, shiny, size=MINI, form=form_id).control
        else:
            sprite = ft.Container(
                t.text("?", 20, t.FAINT, text_align=ft.TextAlign.CENTER),
                width=MINI, height=MINI, alignment=ft.Alignment.CENTER,
            )
        title = f"#{species_id} {name} · Lv.{record.get('level', '?')}"
        if species_id:
            title += f" · {'异色' if shiny else '普通'}"
        return ft.Container(
            expand=True, height=TILE_HEIGHT, border_radius=8, padding=2,
            alignment=ft.Alignment.CENTER, on_click=lambda _e, s=slot: self._tile_click(s),
            tooltip=title,
            content=ft.Column([
                sprite,
                t.text(name, 10, t.SOFT, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS,
                       text_align=ft.TextAlign.CENTER),
            ], spacing=0, tight=True, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
            **self._tile_style(slot),
        )

    def _tile_style(self, slot: int) -> dict:
        record = self._slot_records[slot] if slot < len(self._slot_records) else None
        if record is None:
            return {"bgcolor": t.CARD, "border": ft.Border.all(1, t.DIVIDER)}
        if slot == self._selected_slot:
            return {"bgcolor": t.HOVER, "border": ft.Border.all(2, t.BLUE)}
        return {"bgcolor": t.FIELD, "border": ft.Border.all(1, t.BORDER)}

    def _style_tiles(self) -> None:
        for index, tile in enumerate(self._tiles):
            style = self._tile_style(index)
            tile.bgcolor = style["bgcolor"]
            tile.border = style["border"]

    def _update_controls(self) -> None:
        for control in (
            self._grid_box, self._box_dropdown, self._details_btn, self._legal_text,
            self._selection_text, self._source_text, self._left_glyph, self._right_glyph,
            self._left_btn, self._right_btn,
        ):
            try:
                control.update()
            except Exception:
                pass

    # ---------------------------------------------------------------- details
    @staticmethod
    def _where_text(record: dict) -> str:
        where = str(record.get("where") or "")
        match = WHERE_PATTERN.match(where)
        if not match:
            return where
        page_name, slot = match.group(1).strip(), int(match.group(2))
        if page_name.lower() == "party":
            return f"同行，第 {slot} 位"
        box = BOX_PATTERN.match(page_name)
        if box:
            return f"盒子 {int(box.group(1))}，第 {slot} 格"
        return f"{page_name}，第 {slot} 格"

    def _show_details(self, _e=None) -> None:
        record = self._selected
        if record is None:
            return
        try:
            self.app.page.show_dialog(self._details_dialog(record))
        except Exception as exc:
            try:
                self.app.page.show_dialog(ft.SnackBar(ft.Text(error_message(exc)), duration=5000))
            except Exception:
                pass

    def _details_dialog(self, record: dict) -> ft.AlertDialog:
        species_id = int(record.get("species_id") or 0)
        form_id = int(record.get("form_id") or 0)
        shiny = bool(record.get("shiny"))
        name = translate(str(record.get("species") or "")) or "未知宝可梦"
        form_name = translate(str(record.get("form") or ""))
        title_parts = [name]
        if form_name and not form_name.lower().startswith("form "):
            title_parts.append(form_name)
        title = " · ".join(title_parts) + f" · Lv.{record.get('level', '?')}"
        if shiny:
            title += " ✦"
        if species_id:
            sprite = Sprite(self.app, species_id, shiny, size=MINI, form=form_id).control
        else:
            sprite = ft.Container(
                t.text("?", 20, t.FAINT, text_align=ft.TextAlign.CENTER),
                width=MINI, height=MINI, alignment=ft.Alignment.CENTER,
            )

        facts: list[ft.Control] = []

        def add(label: str, value: str | None, color: str = t.SOFT) -> None:
            if value in (None, ""):
                return
            facts.append(ft.Row([
                t.text(label, 12, t.MUTED, width=80),
                t.text(str(value), 12, color, selectable=True, expand=True),
            ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.START))

        gender = GENDER_NAMES.get(record.get("gender"), "未知")
        if shiny:
            gender += " · 异色"
        add("性别", gender)
        add("性格", translate(str(record.get("nature") or "")))
        add("特性", translate(str(record.get("ability") or "")))
        add("精灵球", translate(str(record.get("ball") or "")))
        add("等级", str(record.get("level", "")))
        add("携带物", translate(str(record.get("held_item") or "")))
        add("位置", self._where_text(record))
        marks = record.get("markings") or []
        mark_text = " ".join(MARK_GLYPHS[i] for i, value in enumerate(marks[:6]) if value)
        add("标记", mark_text)
        moves = record.get("moves") or []
        if moves:
            add("招式", " · ".join(translate(str(move)) for move in moves))
        pid = record.get("pid")
        if pid is not None:
            add("PID", f"0x{int(pid):08X}")
        encounter_constant = record.get("encryption_constant")
        if encounter_constant is not None:
            add("加密常数", f"0x{int(encounter_constant):08X}")
        notes = record.get("notes") or []
        if notes:
            add("备注", " · ".join(translate(str(note)) for note in notes))
        add("遭遇", translate(str(record.get("encounter") or "")))
        add("初训家", str(record.get("ot") or ""))
        legal = bool(record.get("legal")) and not record.get("refusal")
        add("合法性", "合法" if legal else "非法", t.GREEN if legal else t.RED)
        if not legal:
            for value in (record.get("report"), record.get("problems"), record.get("refusal")):
                if value:
                    facts.append(t.text(str(value), 11, t.RED, selectable=True))

        height = min(470, 150 + len(facts) * 26)
        content = ft.Column([
            ft.Row([sprite, t.text(title, 15, t.TEXT, weight=ft.FontWeight.W_600, selectable=True, expand=True)],
                   spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ft.Column(facts, spacing=6, tight=True, scroll=ft.ScrollMode.AUTO, height=height),
        ], spacing=12, tight=True, width=520)
        return t.dialog(
            title=t.text("宝可梦详情", 18, weight=ft.FontWeight.W_600),
            content=content,
            actions=[t.button("关闭", lambda _e: self.app.page.pop_dialog())],
        )
