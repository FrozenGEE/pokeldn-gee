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
    for game, pair in (("sv", (("scarlet", "SL"), ("violet", "VL"))),
                       ("swsh", (("sword", "SW"), ("shield", "SH"))),
                       ("bdsp", (("bd", "BD"), ("sp", "SP"))),
                       ("lgpe", (("pikachu", "GP"), ("eevee", "GE")))):
        assert dex_versions.versions(s, game) == pair
        s.played[game] = pair[1][0]
        assert dex_versions.versions(s, game) == (pair[1], pair[0])   # the other way around
    assert dex_versions.versions(s, "za") == (("", ""), ("", ""))
    assert dex_versions.versions(s, "pla") == (("", ""), ("", ""))


def test_a_second_id_is_derived_only_while_settings_has_no_violet_trainer():
    s = own(per_game_trainer=True)
    current = s.trainer("scarlet")
    derived = dex_versions.alt_trainer(s, "sv")
    assert dex_versions.DERIVED_SID_STEP == 1            # e.g. SID 5768 -> 5769
    assert derived["sid"] == (current["sid"] + 1) % 0x10000
    assert derived["tid"] == current["tid"]             # the TID stays the same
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
    native = lambda shiny, gift: {"version": "SV", "shiny": shiny, "gift": gift}
    route = lambda enc: dex_versions.shiny_route(Service(enc), "sv", 448, {})
    # Lucario and Pelipper: wild and egg encounters can be shiny, even if a card also exists.
    assert route([native(True, False), native(False, False)]) == "wild"
    assert route([native(True, False), native(True, True)]) == "wild"
    # Miraidon and Meloetta: the only legal shiny is an always-shiny Mystery Gift card.
    assert route([native(False, False), native(True, True)]) == "gift"
    # Terapagos, Pecharunt and Ogerpon: no released shiny way at all.
    assert route([native(False, False)]) == "none"
    # The old Mythicals: their cards are never shiny either.
    assert route([native(False, True), native(False, True)]) == "none"
    assert route([]) == "none"
    # A shiny from another game's version is not a shiny this exchange may offer.
    assert route([{"version": "GO", "shiny": True, "gift": False}]) == "none"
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


def test_only_native_versions_count_toward_a_shiny():
    service = Service([
        {"version": "GP", "shiny": True, "gift": False},
        {"version": "GO", "shiny": True, "gift": False},   # GO Park, a transfer from Pokemon GO
        {"version": "FRX", "shiny": True, "gift": True},  # not a version Let's Go plays
    ])
    native = dex_versions.native_encounters(service, "lgpe", 809, {}, 0)
    assert [item["version"] for item in native] == ["GP"]
    assert service.asked[-1] == ("lgpe", 809, {})
    assert dex_versions.native_encounters(Service(fail=True), "lgpe", 809, {}, 0) == []
    assert dex_versions.native_encounters(service, "unknown", 809, {}, 0) == []
    assert dex_versions.NATIVE_VERSIONS["sv"] == frozenset({"SL", "VL", "SV"})


def test_the_route_is_per_form_and_needs_a_native_shiny():
    service = Service([
        {"version": "SW", "shiny": True, "gift": False},
        {"version": "SWSH", "shiny": True, "gift": True},
    ])
    route = lambda form: dex_versions.shiny_route(service, "swsh", 25, {}, form)
    assert route(0) == "wild"
    assert service.asked[-1] == ("swsh", 25, {})
    # A form whose encounters cannot be shiny is a separate target, never a shiny offer.
    assert dex_versions.shiny_route(Service([{"version": "SW", "shiny": False, "gift": False}]),
                                    "swsh", 25, {}, 1) == "none"
    assert dex_versions.shiny_route(Service([{"version": "SW", "shiny": True, "gift": True}]),
                                    "swsh", 25, {}, 1) == "gift"
    assert dex_versions.shiny_route(Service(fail=True), "swsh", 25, {}, 1) == "none"


def test_a_shiny_build_must_come_from_its_routes_own_source():
    ok = dex_versions.shiny_encounter_ok
    assert ok("wild", {"encounter": "Wild Encounter (BD) Grass"})
    assert ok("wild", {"encounter": "Egg"})
    assert not ok("wild", {"encounter": "Event Gift (WC8)"})
    assert not ok("wild", {"encounter": "GO Encounter (GO) (Wild): 2018.11.16-X"})
    assert not ok("wild", {"encounter": "Gift Encounter"})
    assert not ok("wild", {"encounter": "Transfer Encounter"})
    assert ok("gift", {"encounter": "Event Gift (WA9)"})
    assert ok("gift", {"encounter": "Starter Encounter"})
    assert not ok("gift", {"encounter": "GO Encounter (GO) (Wild): 2018.11.16-X"})
    assert not ok("none", {"encounter": "Wild Encounter (PLA) Standard"})


def test_the_pokedex_exchange_shiny_census_representatives():
    """Pinned cases from docs/dex_shiny_routes.md: forms whose only shiny is a transfer, a card or
    none at all. A real helper is not started here; the census itself is in that document."""
    def cases(game, rows):
        return {form: dex_versions.shiny_route(
            Service([{"version": v, "shiny": sh, "gift": g} for v, sh, g in enc]),
            game, 25, {}, form) for form, enc in rows.items()}
    assert cases("lgpe", {
        0: [("GP", True, False), ("GO", True, False)],           # Bulbasaur: caught in the game
        8: [("GG", False, False), ("GO", True, False)],          # partner Pikachu: GO-only shiny
    }) == {0: "wild", 8: "none"}
    assert cases("za", {0: [("ZA", False, False)]}) == {0: "none"}
    assert cases("swsh", {1: [("SWSH", False, False)],
                          2: [("SWSH", False, False), ("SWSH", True, True)]}) == {
        1: "none", 2: "gift"}
    assert cases("bdsp", {1: [("BD", False, False)]}) == {1: "none"}
    assert cases("pla", {0: [("PLA", False, False)]}) == {0: "none"}
    assert cases("sv", {0: [("SV", False, False), ("SL", True, True)]}) == {0: "gift"}


def test_every_two_version_pokedex_host_receives_both_trainers_and_the_version_names():
    for game, key, played, other in (("sv", "sv-item-host", "SL", "VL"),
                                     ("swsh", "swsh-item-host", "SW", "SH"),
                                     ("bdsp", "bdsp-item-host", "BD", "SP"),
                                     ("lgpe", "lgpe-item-host", "GP", "GE")):
        tool = next(t for g in GAMES for t in g.tools if t.key == key)
        s = own(per_game_trainer=True)
        parsed = parser_of(tool.script).parse_args(build(tool, {}, {}, s))
        assert (parsed.dex_version, parsed.dex_alt_version) == (played, other)
        assert parsed.dex_tid == s.trainer(game)["tid"]
        assert parsed.dex_alt_tid == dex_versions.alt_trainer(s, game)["tid"]
        assert parsed.dex_alt_sid == dex_versions.alt_trainer(s, game)["sid"]
        assert parsed.dex_alt_ot == s.trainer(game)["ot"]
        assert parsed.dex_alt_gender == s.trainer(game)["gender"]
        assert parsed.dex_alt_language == s.trainer(game)["language"]


def test_the_derived_id_is_symmetric_and_a_real_other_id_wins_in_every_game():
    for game, other in (("sv", "violet"), ("swsh", "shield"), ("bdsp", "sp"), ("lgpe", "eevee")):
        s = own(per_game_trainer=True)
        played = s.version(game)
        assert dex_versions.alt_trainer(s, game)["sid"] == (s.trainer(played)["sid"] + 1) % 0x10000
        s.played[game] = other
        assert dex_versions.versions(s, game)[0][0] == other
        assert dex_versions.alt_trainer(s, game)["sid"] == (s.trainer(other)["sid"] + 1) % 0x10000
        real = own(per_game_trainer=True, game_trainers={other: {"tid": 999999, "sid": 1}})
        real.played[game] = played
        assert real.split(game) is True
        assert dex_versions.alt_trainer(real, game) == real.trainer(other)
