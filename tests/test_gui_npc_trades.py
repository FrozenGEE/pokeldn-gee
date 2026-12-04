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
        assert {str(language) for language in npc_trades.LANGS} <= set(names)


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


def test_the_five_games_keep_their_trade_counts():
    assert [len(npc_trades.trades(game)) for game in ("frlg", "swsh", "bdsp", "sv", "za")] == [19, 22, 4, 33, 10]
