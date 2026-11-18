"""The Settings card for a GitHub accelerator (pokeldn_mod/github_mirror.py)."""
import threading

import flet as ft

from gui import theme as t
from pokeldn.app.i18n import t as tr
from pokeldn_mod import github_mirror


def controls(view) -> list:
    card = getattr(view, "mod_github_card", None)
    if card is None:
        card = view.mod_github_card = GitHubCard(view)
    return [(f"{card.title} {card.description}", card.control)]


class GitHubCard:
    def __init__(self, view) -> None:
        self.view = view
        self.busy = False
        settings = view.app.settings
        choices = [("", tr('mod.github_direct', 'Direct (default)'))] + \
                  [(prefix, name) for prefix, name in github_mirror.MIRRORS if prefix]
        self.mirror = t.dropdown(
            choices,
            settings.github_mirror if any(settings.github_mirror == prefix for prefix, _ in github_mirror.MIRRORS) else "",
            on_select=self._selected)
        self.dot = ft.Container(width=10, height=10, border_radius=5, bgcolor=t.FAINT)
        self.text = t.text(tr('mod.github_not_tested', 'Not tested'), 12, t.MUTED)
        self.state = ft.Row([self.dot, self.text], spacing=6, vertical_alignment=ft.CrossAxisAlignment.CENTER)
        self.title = tr('mod.github_title', 'GitHub accelerator')
        self.description = tr(
            'mod.github_detail',
            'Some networks cannot reach GitHub directly. The dot shows the test result: green for low '
            'latency, amber for high, red when unreachable. GitHub downloads, update checks and plugin '
            'sources use the picked mirror. A mirror is a third-party service: it sees the address and '
            'can alter what it returns. Use Direct when you can.')
        self.control = t.card(
            self.title,
            ft.Column([
                ft.Row([t.text(tr('mod.github_source', 'Accelerator'), 11, t.MUTED, expand=True), self.state]),
                ft.Row([self.mirror], spacing=0),
            ], spacing=8),
            self.description)

    def _selected(self, e) -> None:
        prefix = e.control.value or ""
        settings = self.view.app.settings
        settings.github_mirror = prefix
        settings.save()
        github_mirror.select(prefix)
        if self.busy:
            return
        self.busy = True
        self._shown("testing", 0)
        threading.Thread(target=self._probe, args=(prefix,), daemon=True).start()

    def _probe(self, prefix: str) -> None:
        status, milliseconds = github_mirror.probe(prefix)
        self.view.app.ui(lambda: self._shown(status, milliseconds))

    def _shown(self, status: str, milliseconds: int) -> None:
        if status == "testing":
            color, message = t.MUTED, tr('mod.github_testing', 'Testing...')
        elif status == "ok":
            color, message = t.GREEN, tr('mod.github_latency', '{value0} ms', value0=milliseconds)
        elif status == "slow":
            color, message = t.AMBER, tr('mod.github_latency', '{value0} ms', value0=milliseconds)
        else:
            color, message = t.RED, tr('mod.github_unreachable', 'Unreachable')
        self.dot.bgcolor = color
        self.dot.shadow = ft.BoxShadow(blur_radius=8, spread_radius=2,
                                       color=ft.Colors.with_opacity(0.5, color)) if status != "testing" else None
        self.text.value, self.text.color = message, color
        if status != "testing":
            self.busy = False
        if getattr(self.view, "shown", False):
            self.state.update()
