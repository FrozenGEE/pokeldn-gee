"""The Pokedex exchange's version-aware trainer and card-only shiny (the Scarlet/Violet pilot)."""
from pokeldn.app import dex_versions
from pokeldn.app.catalog import GAMES
from pokeldn.app.command import build
from pokeldn.app.introspect import parser_of
from pokeldn.app.settings import Settings


def own(**kwargs):
    return Settings(tid=12345, sid=6789, **kwargs)


class Service:
    def __init__(self, encounters=(), events=(), fail=False):
        self.encounters_list = list(encounters)
        self.events = list(events)
        self.fail = fail
        self.asked = []

    def encounters(self, game, species, trainer, *args, **kwargs):
        self.asked.append((game, species, trainer))
        if self.fail:
            raise RuntimeError("helper is gone")
        return self.encounters_list

    def gift_events(self, game, trainer, *args, **kwargs):
        return self.events


def test_versions_name_the_played_and_the_other_version():
    s = own()
    assert dex_versions.versions(s, "sv") == (("scarlet", "SL"), ("violet", "VL"))
    s.played["sv"] = "violet"
    assert dex_versions.versions(s, "sv") == (("violet", "VL"), ("scarlet", "SL"))
    assert dex_versions.versions(s, "za") == (("", ""), ("", ""))


def test_a_second_id_is_derived_only_while_settings_has_no_violet_trainer():
    s = own(per_game_trainer=True)
    current = s.trainer("scarlet")
    derived = dex_versions.alt_trainer(s, "sv")
    assert derived["sid"] == (current["sid"] + dex_versions.DERIVED_SID_STEP) % 0x10000
    assert derived["tid"] == current["tid"]             # the displayed trainer ID stays the same
    assert {k: v for k, v in derived.items() if k != "sid"} == {
        k: v for k, v in current.items() if k != "sid"}
    assert derived == dex_versions.alt_trainer(s, "sv")      # stable across runs
    assert s.split("sv") is False                          # Settings itself is untouched
    assert derived["sid"] != current["sid"]


def test_a_real_violet_id_from_settings_wins_over_the_derived_one():
    s = own(per_game_trainer=True, game_trainers={"violet": {"tid": 999999, "sid": 1}})
    assert s.split("sv") is True
    real = s.trainer("violet")
    assert dex_versions.alt_trainer(s, "sv") == real
    assert real["tid"] != own(per_game_trainer=True).trainer("scarlet")["tid"]


def test_only_a_version_exclusive_encounter_uses_the_other_trainer():
    played, alt = {"ot": "A", "tid": 1}, {"ot": "B", "tid": 2}
    pick = lambda enc: dex_versions.trainer_for(Service(enc), "sv", 1008, played, alt, "SL", "VL")
    assert pick([{"version": "VL"}]) is alt
    assert pick([{"version": "VL"}, {"version": "VL"}]) is alt
    assert pick([{"version": "SL"}, {"version": "VL"}]) is played
    assert pick([{"version": "SV"}]) is played
    assert pick([]) is played
    # A Mystery Gift reaches the other version's saves too: it is the shiny fallback, not a reason
    # to switch trainer (Miraidon's static encounter is VL, its always-shiny card is SL).
    assert pick([{"version": "VL"}, {"version": "SL", "gift": True}]) is alt
    assert pick([{"version": "SL"}, {"version": "VL", "gift": True}]) is played
    assert pick([{"version": "SL", "gift": True}, {"version": "VL", "gift": True}]) is played
    assert dex_versions.trainer_for(Service(fail=True), "sv", 1008, played, alt, "SL", "VL") is played
    assert dex_versions.trainer_for(Service([{"version": "VL"}]), "sv", 1008,
                                    played, alt, "", "") is played


def test_only_legal_always_shiny_cards_count():
    events = [
        {"species_id": 1008, "shiny": "always", "legal": True, "refused": ""},
        {"species_id": 1007, "shiny": "always", "legal": False, "refused": ""},
        {"species_id": 25, "shiny": "random", "legal": True, "refused": ""},
        {"species_id": 1001, "shiny": "always", "legal": True, "refused": "no save"},
    ]
    assert dex_versions.shiny_gift_species(Service(events=events), "sv", {}) == {1008}
    assert dex_versions.shiny_gift_species(Service(fail=True), "sv", {}) == set()


def test_a_shiny_comes_from_the_games_own_encounter_before_a_card_or_nowhere():
    route = lambda enc: dex_versions.shiny_route(Service(enc), "sv", 448, {})
    # Lucario and Pelipper: wild and egg encounters can be shiny, even if a card also exists.
    assert route([{"shiny": True, "gift": False}, {"shiny": False, "gift": False}]) == "wild"
    assert route([{"shiny": True, "gift": False}, {"shiny": True, "gift": True}]) == "wild"
    # Miraidon and Meloetta: the only legal shiny is an always-shiny Mystery Gift card.
    assert route([{"shiny": False, "gift": False}, {"shiny": True, "gift": True}]) == "gift"
    # Terapagos, Pecharunt and Ogerpon: no released shiny way at all.
    assert route([{"shiny": False, "gift": False}]) == "none"
    # The old Mythicals: their cards are never shiny either.
    assert route([{"shiny": False, "gift": True}, {"shiny": False, "gift": True}]) == "none"
    assert route([]) == "none"
    assert dex_versions.shiny_route(Service(fail=True), "sv", 25, {}) == "none"


def test_the_shiny_switch_falls_back_to_a_plain_legal_pokemon():
    rounds = dex_versions.shiny_rounds
    # Off: every route gives only a plain build.
    for route in ("wild", "gift", "none"):
        assert rounds(route, False) == ((False,),)
    # Terapagos: asking for a shiny where none is legal yields a plain Pokemon instead.
    assert rounds("none", True) == ((False,),)
    # Lucario: the game's own shiny and its plain build compete, no card is accepted.
    assert rounds("wild", True) == ((True, False),)
    # Miraidon: the always-shiny card is the only legal shiny, and a plain build follows it.
    assert rounds("gift", True) == ((True,), (False,))


def test_the_sv_pokedex_host_receives_both_trainers_and_the_version_names():
    tool = next(tool for game in GAMES for tool in game.tools if tool.key == "sv-item-host")
    s = own(per_game_trainer=True)
    args = build(tool, {}, {}, s)
    parsed = parser_of(tool.script).parse_args(args)
    assert (parsed.dex_version, parsed.dex_alt_version) == ("SL", "VL")
    assert parsed.dex_tid == s.trainer("scarlet")["tid"]
    assert parsed.dex_alt_tid == dex_versions.alt_trainer(s, "sv")["tid"]
    assert parsed.dex_alt_sid == dex_versions.alt_trainer(s, "sv")["sid"]
    assert parsed.dex_alt_ot == s.trainer("scarlet")["ot"]
