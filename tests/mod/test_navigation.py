import pytest

from pokeldn_mod.navigation import show_plugins, visible

PAGES = (("games", "Games"), ("bank", "Bank"), ("docs", "Docs"))


def test_visible_keeps_the_order_and_drops_hidden_pages():
    assert visible(PAGES, []) == PAGES
    assert visible(PAGES, ["docs"]) == (PAGES[0], PAGES[1])


def test_pinned_pages_cannot_be_hidden():
    """Games picks what to trade, so an old settings file cannot hide it; Bank can still go."""
    assert visible(PAGES, ["games"]) == PAGES
    assert visible(PAGES, ["bank"]) == (PAGES[0], PAGES[2])


def test_hiding_every_hideable_page_keeps_the_first():
    loose = (("docs", "Docs"), ("controller", "Control"))
    assert visible(loose, ["docs", "controller"]) == (loose[0],)


def test_the_plugins_page_can_be_hidden():
    """The language packs it carries stay chosen; Settings still reaches the page to turn it back on."""
    assert show_plugins([]) and not show_plugins(["plugins"])


def test_the_card_does_not_offer_a_switch_for_a_pinned_page():
    ft = pytest.importorskip("flet")
    from types import SimpleNamespace

    from pokeldn_mod import navigation_ext

    settings = SimpleNamespace(hidden_pages=[], save=lambda: None)
    card = navigation_ext.NavigationCard(SimpleNamespace(app=SimpleNamespace(settings=settings)))
    assert len(card.switches) == 5          # Bank, GTS, Control, Docs, Plugins
    texts, buttons, stack = [], [], [card.control]
    while stack:
        control = stack.pop()
        if isinstance(control, ft.Text):
            texts.append(control.value)
        if isinstance(control, ft.TextButton):
            buttons.append(control.text)
        stack += [c for c in (getattr(control, "controls", None) or [getattr(control, "content", None)])
                  if isinstance(c, ft.Control)]
    assert "Bank" in texts
    assert not {"Games", "Board"} & set(texts)     # Plugins is offered now that it can be hidden
    assert not buttons          # no Show all: the switches are the whole card now
