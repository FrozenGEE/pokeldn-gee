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


def test_the_five_games_keep_their_trade_counts():
    assert [len(npc_trades.trades(game)) for game in ("frlg", "swsh", "bdsp", "sv", "za")] == [19, 22, 4, 33, 10]
