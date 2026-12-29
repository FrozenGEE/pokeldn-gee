"""Version-aware trainers for the Pokedex exchange of every two-version game.

A version-exclusive encounter (Miraidon in Violet, Koraidon in Scarlet) is built under that
version's trainer ID when Settings holds one of its own. When the player owns only one cartridge,
the other version's ID is derived from the one they do have: a small, stable change used only by
the Pokedex exchange, never written to Settings and never shown to another tool. As soon as a
trade teaches the app that version's real ID, Settings' own wins (docs/gui.md, A trainer per game).
"""
from pokeldn.app import settings as app_settings

# PKHeX's GameVersion names the encounters() reply uses (services/pkhex/Program.cs), one per version
# key in Settings.VERSIONS that has a Pokedex exchange. A single-version game (Z-A, Legends: Arceus)
# has no other trainer to derive; those keys are absent.
PKHEX_VERSION = {"scarlet": "SL", "violet": "VL",
                 "sword": "SW", "shield": "SH",
                 "bd": "BD", "sp": "SP",
                 "pikachu": "GP", "eevee": "GE"}
# The derived ID nudges the 16-bit SID by one, is stable across runs, and keeps the TID, name,
# gender and language: the other cartridge looks like a different person while showing the same
# displayed trainer ID (e.g. a played version's SID 5768 gives the other version's 5769).
DERIVED_SID_STEP = 1
# Versions the game itself plays, including the shared label PKHeX uses for a two-version game.
# Anything else in encounters() is a transfer: Let's Go's GO Park carries GO as its origin, and a
# record whose only shiny comes from there (Melmetal) was not caught or hatched in this game.
NATIVE_VERSIONS = {
    "za": frozenset({"ZA"}),
    "swsh": frozenset({"SW", "SH", "SWSH"}),
    "bdsp": frozenset({"BD", "SP", "BDSP"}),
    "lgpe": frozenset({"GP", "GE", "GG"}),
    "pla": frozenset({"PLA"}),
    "sv": frozenset({"SL", "VL", "SV"}),
}


def native_encounters(service, game: str, species: int, trainer: dict, form: int = 0) -> list[dict]:
    """Encounters of this species and form whose version the game itself plays. A GO Park record,
    an old-generation transfer or an unreadable helper contributes no shiny to the exchange."""
    try:
        encounters = service.encounters(game, species, trainer, form=int(form or 0)) or []
    except Exception:                       # a dead helper must not stop the exchange
        return []
    native = NATIVE_VERSIONS.get(game)
    if not native:
        return []
    return [item for item in encounters if str(item.get("version") or "") in native]


def versions(settings, game: str) -> tuple[tuple[str, str], tuple[str, str]]:
    """((played version key, its PKHeX name), (the other version key, its name)); empty strings for a
    game with no two versions or no named PKHeX version."""
    keys = [key for key, _ in app_settings.VERSIONS.get(game, ())]
    if len(keys) != 2:
        return ("", ""), ("", "")
    current = settings.version(game)
    other = next((key for key in keys if key != current), "")
    return (current, PKHEX_VERSION.get(current, "")), (other, PKHEX_VERSION.get(other, ""))


def alt_trainer(settings, game: str) -> dict:
    """The other version's trainer for the Pokedex exchange: Settings' own when the two versions
    hold different trainers, else one derived from the played version's."""
    current, (other_key, _) = versions(settings, game)
    own = settings.trainer(current[0] or game)
    if not other_key:
        return own
    if settings.split(game):
        return settings.trainer(other_key)
    derived = dict(own)
    derived["sid"] = (int(own["sid"]) + DERIVED_SID_STEP) % 0x10000
    return derived


def trainer_for(service, game: str, species: int, trainer: dict, alt: dict,
                played_version: str, alt_version: str) -> dict:
    """The trainer that builds `species`: the other version's when every catchable encounter belongs
    to that version alone. Mystery Gift cards reach both versions' saves and are the shiny fallback,
    so they do not count; a shared encounter (PKHeX's SV) or an unreadable list keeps the played one."""
    if not alt_version or not played_version:
        return trainer
    # A Mystery Gift reaches the other version's saves too, so it is not a reason to switch trainer.
    found = {str(item.get("version") or "")
             for item in native_encounters(service, game, species, trainer) if not item.get("gift")}
    return alt if found and found <= {alt_version} else trainer


def shiny_route(service, game: str, species: int, trainer: dict, form: int = 0) -> str:
    """How the Pokedex exchange may offer a shiny `species` of `form`, in this game alone.

    ``wild``: one of the game's own encounters (wild, egg, static or raid) can be shiny. Those come
    before Mystery Gifts in PKHeX's encounter order, so a shiny built here is one the player could
    have caught or hatched; no card or transfer is used. ``gift``: no such encounter can be shiny,
    but an always-shiny Mystery Gift card from this generation can, so that card is the only legal
    way. ``none``: no native legal shiny encounter at all, card included (Terapagos, Pecharunt,
    Ogerpon, the old Mythicals, Vivillon's transferred patterns, Pikachu's caps, ...). A species or
    form with data but no released shiny never gets one, whatever the Prefer shiny switch says.
    """
    encounters = native_encounters(service, game, species, trainer, form)
    if any(item.get("shiny") and not item.get("gift") for item in encounters):
        return "wild"
    if any(item.get("shiny") and item.get("gift") for item in encounters):
        return "gift"
    return "none"


def shiny_encounter_ok(route: str, info: dict) -> bool:
    """Whether a shiny build really came from the route's native source.

    PKHeX's Make can fall through to a Mystery Gift or, in Let's Go, to a GO Park record whose
    LongName carries a date. Refuse those: a wild-route shiny must be caught or hatched in the game,
    and a gift-route shiny must be the generation's own card.
    """
    encounter = str(info.get("encounter") or "")
    if route == "gift":
        return (encounter.startswith("Event Gift") or encounter in
                ("Gift Encounter", "Starter Encounter"))
    if route == "wild":
        return not (encounter.startswith("Event Gift") or encounter.startswith("GO Encounter")
                    or encounter.startswith("Gift Encounter") or "Transfer" in encounter)
    return False


def shiny_rounds(route: str, want_shiny: bool) -> tuple[tuple[bool, ...], ...]:
    """The Shiny switch's candidate rounds for a species of `shiny_route`.

    ``wild``: try the game's own shiny and plain build side by side, so a plain one is the fallback.
    ``gift``: the always-shiny card is the only legal shiny, so try it first, then the plain build.
    ``none``: no legal shiny exists, so the switch asks for a shiny and gets a legal plain Pokemon
    instead. With the switch off, every route offers only the plain build.
    """
    if not want_shiny:
        return ((False,),)
    if route == "wild":
        return ((True, False),)
    if route == "gift":
        return ((True,), (False,))
    return ((False,),)


def shiny_gift_species(service, game: str, trainer: dict) -> set[int]:
    """Species with a legal Mystery Gift whose card is always shiny. PKHeX's encounter search reaches
    those cards itself, so trying shiny=True first is enough to offer the event Pokemon."""
    try:
        events = service.gift_events(game, trainer) or []
    except Exception:
        return set()
    return {int(item["species_id"]) for item in events
            if item.get("shiny") == "always" and item.get("legal") and not item.get("refused")
            and item.get("species_id")}
