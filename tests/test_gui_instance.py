"""One GUI window at a time, and an on-top switch the player controls (gui/instance.py, Settings).

A second `python gui/main.py` used to stack another full-size window on the desktop; the app never
sets always_on_top itself, so the fix is to keep one process and let the player opt in to topmost.
"""
import os
from types import SimpleNamespace


def test_a_second_gui_cannot_take_the_same_lock():
    from gui import instance

    name = f"pokeldn-test-{os.getpid()}"
    assert instance.acquire(name)
    assert not instance.acquire(name)


def test_the_on_top_switch_is_off_by_default():
    from pokeldn.app.settings import Settings

    assert Settings().window_on_top is False


def test_the_on_top_switch_changes_the_live_window_and_is_saved(tmp_path, monkeypatch):
    import flet as ft
    from gui.views.settings import SettingsView
    from pokeldn.app import settings as settings_module

    monkeypatch.setattr(settings_module, "PATH", tmp_path / "settings.json")
    monkeypatch.setattr(ft.BaseControl, "update", lambda self: None)
    page = SimpleNamespace(window=SimpleNamespace(always_on_top=False), update=lambda: None)
    app = SimpleNamespace(settings=settings_module.Settings(), update=None, update_state="",
                          update_listeners=[], picker=None, page=page, ui=lambda fn: fn())
    view = SettingsView(app)

    def walk(control):
        yield control
        for child in (getattr(control, "controls", None) or [getattr(control, "content", None)]):
            if isinstance(child, ft.Control):
                yield from walk(child)

    switches = [c for c in walk(view.column) if isinstance(c, ft.Switch)
                and c.on_change == view._window_on_top]
    assert len(switches) == 1 and switches[0].value is False

    switches[0].on_change(SimpleNamespace(control=SimpleNamespace(value=True)))
    assert page.window.always_on_top is True
    assert settings_module.load().window_on_top is True

    switches[0].on_change(SimpleNamespace(control=SimpleNamespace(value=False)))
    assert page.window.always_on_top is False
    assert settings_module.load().window_on_top is False
