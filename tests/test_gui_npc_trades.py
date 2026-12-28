"""The NPC Pokemon list: PKHeX's in-game trades, and the Pokemon an NPC hands over for nothing."""
import pytest

pytest.importorskip("flet")

from gui.views import npc_trades


def test_every_row_names_the_species_its_encounter_hands_over():
    for game in ("frlg", "swsh", "bdsp", "sv", "za"):
        rows = npc_trades.trades(game)
        assert rows, game
        for row in rows:
            assert row["key"].split("|")[2] == str(row["species"]), (game, row["key"])


def test_za_lists_the_five_gifts_beside_its_trades():
    rows = npc_trades.trades("za")
    gifts = [row for row in rows if row.get("kind") == "gift"]
    assert [gift["species"] for gift in gifts] == [999, 448, 670, 801, 618]
    assert all(gift["key"].startswith("EncounterGift9a|") for gift in gifts)
    assert all(gift["ot"] for gift in gifts)


def test_a_gift_keeps_the_npcs_own_name_in_every_language():
    gifts = [row for row in npc_trades.trades("za") if row.get("kind") == "gift"]
    for gift in gifts:
        names = gift["names"]
        assert names["2"]["ot"] == gift["ot"]
        # The trade name table has no Korean row (8): the view falls back to the card's own name.
        assert {str(language) for language in npc_trades.LANGS} - {"8"} <= set(names)


def test_the_eternal_flower_floette_keeps_its_form():
    floette = [row for row in npc_trades.trades("za") if row["species"] == 670][0]
    assert floette["form"] == 5        # AZ's Eternal Flower, not the red one


def test_a_form_is_drawn_from_its_own_sprite():
    """A card of a form shows the form's sprite, which the bundled icons have to carry."""
    import zipfile
    from pokeldn.app.sprite_forms import sprite_key

    assert sprite_key(670, 5) == "670-eternalflower"
    with zipfile.ZipFile(npc_trades.__file__.rsplit("gui", 1)[0] + "pokeldn_mod/bundled/icons.zip") as archive:
        assert "sprites/normal/670-eternalflower.png" in archive.namelist()


def test_a_form_names_the_pokemon_with_the_form():
    """A trade of a form reads "Floette (Eternal)" rather than "Floette", in the pack's own parentheses."""
    from types import SimpleNamespace

    picker = SimpleNamespace(names={670: "Floette"}, forms={(670 << 8) | 5: "Eternal"})
    assert npc_trades.NpcTradePicker._species_name(picker, 670, 5) == "Floette (Eternal)"
    assert npc_trades.NpcTradePicker._species_name(picker, 670) == "Floette"


def test_a_forms_display_name_does_not_replace_its_number():
    """A reply names the form in words for display; the summary must read the numeric form_id."""
    picker = npc_trades.NpcTradePicker.__new__(npc_trades.NpcTradePicker)
    picker.names = {670: "Floette"}
    picker.forms = {(670 << 8) | 5: "Eternal"}
    reply = {"species_id": 670, "form": "Eternal", "form_id": 5, "level": 72, "shiny": False}
    assert picker._summary(reply) == "Floette (Eternal) · level 72"


def test_the_five_games_keep_their_trade_counts():
    assert [len(npc_trades.trades(game)) for game in ("frlg", "swsh", "bdsp", "sv", "za")] == [19, 22, 4, 33, 10]


def test_max_out_rebuilds_queued_trades_when_switched(monkeypatch):
    """Closing Max out turns the trades already queued back into their own copies; opening it finishes them."""
    import flet as ft
    from types import SimpleNamespace

    monkeypatch.setattr(ft.BaseControl, "update", lambda self: None)
    work = []
    fake_threading = SimpleNamespace(
        Thread=lambda target, daemon=None, args=None, **_: SimpleNamespace(start=lambda: work.append(target)))
    monkeypatch.setattr(npc_trades, "threading", fake_threading)
    calls = []

    def make(game, species, trainer, level=0, options=None, wear_ribbons=True):
        calls.append((species, level, (options or {}).get("encounter"), wear_ribbons))
        return {"file": f"{len(calls)}.pk", "species_id": species, "form": 0, "form_id": 0,
                "shiny": False, "level": level, "legal": True, "ot": "OT",
                "nature": "Hardy", "ability": "Ability", "ball": "Poke"}

    def check(game, file, edit):
        finished = bool(edit.get("finish"))
        return {"file": file + (".max" if finished else ""), "species_id": 1, "form": 0, "form_id": 0,
                "shiny": False, "level": 100 if finished else 5, "legal": True, "ot": "OT",
                "nature": "Hardy", "ability": "Ability", "ball": "Poke"}

    service = SimpleNamespace(make=make, check=check, keep=lambda game, reply: reply["file"],
                              names=lambda game, kind: [])
    monkeypatch.setattr(npc_trades, "SERVICE", service)
    saved = []
    trainer = {"ot": "GEE", "tid": 1, "sid": 2, "language": 2}
    app = SimpleNamespace(settings=SimpleNamespace(sprites=False, gift_maxed=False, save=lambda: None,
                                                   trainer=lambda game: trainer),
                          page=None, ui=lambda fn: fn())
    picker = npc_trades.NpcTradePicker(app, "za", None, saved.append, limit=None)
    row = picker.rows[0]
    picker._pick(row)
    work.pop()()
    assert picker.values[0]["file"] == "1.pk"
    assert picker.values[0]["recipe"]["species"] == row["species"]

    switch = SimpleNamespace(value=True)
    picker._maxed(SimpleNamespace(control=switch))
    work.pop()()
    assert picker.values[0]["file"] == "2.pk.max"

    switch.value = False
    picker._maxed(SimpleNamespace(control=switch))
    work.pop()()
    assert picker.values[0]["file"] == "3.pk"
