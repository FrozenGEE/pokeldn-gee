"""Language-pack text for game data and module messages, applied where a control shows it
[pokeldn.app.i18n, docs/plugins.md, Additional resources]. Records, summaries, settings, peer
messages and player input stay in English."""
import re
import time

from pokeldn import pokemon
from pokeldn.app import i18n
from pokeldn.app.i18n import t as tr

SENTENCE = re.compile(r"(?<=[.!?])\s+")
# PKHeX lists whose names stand alone in module data: raid partners, GTS listings, event Pokemon. A
# species is applied last so it wins a spelling another list shares.
NAME_LISTS = ("balls", "types", "natures", "abilities", "moves", "national")
# A name Scarlet/Violet's lists lack -- a Gen 3 move, a held item (no item list is in NAME_LISTS:
# its words turn up in ordinary text) -- is looked up in each game's own list once.
FALLBACK_GAMES = ("frlg", "swsh", "bdsp", "lgpe", "pla", "za", "rse", "sv")
NAME_KINDS = ("moves", "items", "abilities", "natures", "types", "balls", "national")
_game_names: dict[str, dict[str, str]] = {}
_game_list_names: dict[tuple[str, str, str], dict[str, str]] = {}
_missing_names: set[tuple[str, str]] = set()


def _list_names(language: str, game: str, kind: str) -> dict[str, str]:
    """One game's English -> display names, for the names it spells differently."""
    key = (language, game, kind)
    if key not in _game_list_names:
        try:
            shown = {n["id"]: n["name"] for n in SERVICE.names(game, kind)}
            english = {n["id"]: n["name"] for n in pokemon.SERVICE.names(game, kind)}
            _game_list_names[key] = {english[i]: shown[i] for i in english if i in shown and english[i] != shown[i]}
        except (pokemon.BuilderError, KeyError):
            _game_list_names[key] = {}
    return _game_list_names[key]


class _Names(dict):
    """English -> the pack's name, Scarlet/Violet's lists first, then every other game's."""

    def get(self, key, default=None):
        found = super().get(key)
        language = i18n.locale()
        if found is not None or not language or language == "en" or (language, key) in _missing_names:
            return found if found is not None else default
        if len(key) > 40 or len(key.split()) > 4:      # a sentence, not a name: no list holds it
            return default
        for kind in NAME_KINDS:
            for game in FALLBACK_GAMES:
                if (found := _list_names(language, game, kind).get(key)) is not None:
                    return found
        _missing_names.add((language, key))
        return default


def date_time(seconds: float) -> str:
    return time.strftime(tr("presentation.date_time_format", "%d %b %Y, %H:%M"), time.localtime(seconds))


def translate(value: str) -> str:
    """A module's English text: the whole message, else each sentence, else the game terms in it."""
    if not value or i18n.locale() == "en":
        return value
    if (whole := i18n.message(value)) != value:
        return whole
    sentences = SENTENCE.split(value)
    if len(sentences) > 1 and any(i18n.message(s) != s for s in sentences):
        return " ".join(translate(s) for s in sentences)
    return i18n.terms(value)


# A language PKHeX names in a refusal, as the pack names it (Settings' own list).
_LANGUAGES = {
    "English": lambda: tr('settings.language_english', 'English'),
    "Japanese": lambda: tr('settings.language_japanese', 'Japanese'),
    "French": lambda: tr('settings.language_french', 'French'),
    "German": lambda: tr('settings.language_german', 'German'),
    "Italian": lambda: tr('settings.language_italian', 'Italian'),
    "Spanish": lambda: tr('settings.language_spanish', 'Spanish'),
    "Korean": lambda: tr('settings.language_korean', 'Korean'),
    "Simplified Chinese": lambda: tr('settings.language_simplified_chinese', 'Simplified Chinese'),
    "Traditional Chinese": lambda: tr('settings.language_traditional_chinese', 'Traditional Chinese'),
}
# PKHeX refused a card because its language is fixed: "card 1501 gave it in Simplified Chinese
# alone, never to a save in English."
_CARD_LANGUAGE = re.compile(r"^card (\d+) gave it in (.+?) alone, never to a save in (.+?)\.?$")
_INVALID_PREFIX = re.compile(r"(?m)^(?:Invalid:|非法[:：])\s*")
_REASON_PATTERNS = (
    (re.compile(r"^Event OT Friendship does not match base friendship\.$"),
     "pokemon.reason_ot_friendship", "Event OT Friendship does not match base friendship."),
    (re.compile(r"^Can't have ball for encounter type\.$"),
     "pokemon.reason_ball_encounter", "Can't have ball for encounter type."),
    (re.compile(r"^Unable to match to a Mystery Gift in the database\.$"),
     "pokemon.reason_unmatched_gift", "Unable to match to a Mystery Gift in the database."),
    (re.compile(r"^Fateful Encounter should not be checked\.?$"),
     "pokemon.reason_fateful", "Fateful Encounter should not be checked."),
    (re.compile(r"^Held item is unreleased\.$"),
     "pokemon.reason_unreleased_item", "Held item is unreleased."),
    (re.compile(r"^Invalid Ribbons: (.+)$"),
     "pokemon.reason_invalid_ribbon", "Invalid Ribbons: {value0}"),
)
_UNMET_PATTERNS = (
    (re.compile(r"^a (.+) nature$"), "pokemon.unmet_nature", "a {value0} nature"),
    (re.compile(r"^the ability (.+)$"), "pokemon.unmet_ability", "the ability {value0}"),
    (re.compile(r"^a female$"), "pokemon.unmet_female", "a female"),
    (re.compile(r"^a male$"), "pokemon.unmet_male", "a male"),
    (re.compile(r"^(HP|Attack|Defense|Special Attack|Special Defense|Speed) IV (\d+)$"),
     "pokemon.unmet_iv", "{value0} IV {value1}"),
    (re.compile(r"^a (.+)$"), "pokemon.unmet_ball", "a {value0}"),
    (re.compile(r"^this form$"), "pokemon.unmet_form", "this form"),
    (re.compile(r"^handling friendship (\d+)$"), "pokemon.unmet_handling_friendship",
     "handling friendship {value0}"),
    (re.compile(r"^friendship (\d+)$"), "pokemon.unmet_friendship", "friendship {value0}"),
)


def _language(name: str) -> str:
    """A language's name in the display language; one the pack lacks stays as PKHeX wrote it."""
    found = _LANGUAGES.get(name)
    return found() if found else name


def refusal_text(value: str) -> str:
    """PKHeX's reason a gift or a move was refused, in the display language where its shape is known."""
    if not value or i18n.locale() == "en":
        return value
    if match := _CARD_LANGUAGE.match(value.strip()):
        card, gave, save = match.groups()
        return tr('event_gifts.card_gave_in_one_language', 'card {value0} came out in {value1} only, never for '
                  'a save in {value2}', value0=card, value1=_language(gave), value2=_language(save))
    return translate(value)


def _report_text(value: str) -> str:
    """PKHeX report lines, with the refusal marker and known English reasons translated."""
    lines = []
    for line in _INVALID_PREFIX.sub("", value.strip()).splitlines():
        line = line.strip()
        if not line:
            continue
        for pattern, key, default in _REASON_PATTERNS:
            match = pattern.match(line)
            if match:
                line = tr(key, default, **{f"value{i}": part for i, part in enumerate(match.groups())})
                break
        lines.append(line)
    return "\n".join(lines)


def _unmet_text(value: str) -> str:
    reason = value.strip().rstrip(".")
    for pattern, key, default in _UNMET_PATTERNS:
        match = pattern.match(reason)
        if match:
            return tr(key, default, **{f"value{i}": part for i, part in enumerate(match.groups())})
    return reason



def game_names() -> dict[str, str]:
    """English game names to PKHeX's in the display language, for a value that is one name whole; a
    pack's terms come first, and a language PKHeX lacks keeps English."""
    language = i18n.locale()
    if language not in _game_names:
        names = {}
        try:
            for kind in NAME_LISTS:
                shown = {n["id"]: n["name"] for n in SERVICE.names("sv", kind)}
                names.update({n["name"]: shown[n["id"]] for n in pokemon.SERVICE.names("sv", kind) if n["id"] in shown})
        except pokemon.BuilderError:
            return {}
        _game_names[language] = _Names(names)
    return _game_names[language]


def error_message(error: Exception | str) -> str:
    """An OSError names a path and keeps its text; any other error is a module message."""
    if isinstance(error, OSError):
        return str(error)
    text = str(error)
    if i18n.locale() != "en":
        stripped = text.strip()
        if match := re.fullmatch(r"No legal (.+?) with these choices\.\s*(.*)", stripped, re.S):
            name, problem = match.groups()
            return tr("pokemon.no_legal_choices", "No legal {value0} with these choices. {value1}",
                      value0=name, value1=_report_text(problem))
        if match := re.fullmatch(r"No legal (.+?) in this game has (.+?)\.?", stripped, re.S):
            name, reason = match.groups()
            return tr("pokemon.no_legal_has", "No legal {value0} in this game has {value1}.",
                      value0=name, value1=_unmet_text(reason))
        for pattern, key, default in (
            (r"This form of (?P<name>.+?) is not in that game\.?",
             "pokemon.transfer_form_not_in_game", "This form of {value0} is not in that game."),
            (r"(?P<name>.+?) is not in that game\.?",
             "pokemon.transfer_not_in_game", "{value0} is not in that game."),
            (r"PKHeX has no transfer route \((?P<route>.*)\)\.?",
             "pokemon.no_transfer_route", "PKHeX has no transfer route ({value0})."),
            (r"This file is too big to be a Pokemon or a game save\.?",
             "bank.file_too_big", "This file is too big to be a Pokemon or a game save."),
            (r"This file is too big to be one Pokemon\.?",
             "pokemon.file_too_big", "This file is too big to be one Pokemon."),
            (r"This is not a Pokemon record of the selected game\.?",
             "pokemon.not_a_record", "This is not a Pokemon record of the selected game."),
            (r"(?P<tool>.+?) already has (?P<count>\d+) Pokemon queued\.?",
             "bank.queue_full_reason", "{value0} already has {value1} Pokemon queued."),
            (r"(?P<name>.+?) cannot be lower than level (?P<level>\d+) in this game\.?",
             "pokemon.cannot_be_lower", "{value0} cannot be lower than level {value1} in this game."),
            (r"(?P<name>.+?) cannot be shiny in this game\.?",
             "pokemon.cannot_be_shiny", "{value0} cannot be shiny in this game."),
            (r"This encounter cannot give (?P<name>.+?) with these moves\.?",
             "pokemon.encounter_no_moves", "This encounter cannot give {value0} with these moves."),
            (r"(?P<name>.+?) cannot be an Alpha in this game\.?",
             "pokemon.cannot_be_alpha", "{value0} cannot be an Alpha in this game."),
            (r"(?P<name>.+?) is always an Alpha in this game\.?",
             "pokemon.always_alpha", "{value0} is always an Alpha in this game."),
            (r"No legal (?P<name>.+?) in this game can know these moves together\.?",
             "pokemon.no_legal_moves", "No legal {value0} in this game can know these moves together."),
            (r"PKHeX has no legal (?P<name>.+?) for this game\.?",
             "pokemon.pkhex_no_legal", "PKHeX has no legal {value0} for this game."),
        ):
            if match := re.fullmatch(pattern, stripped, re.S):
                values = {f"value{i}": part for i, part in enumerate(match.groups())}
                return tr(key, default, **values)
    return i18n.message(text)


# PKHeX writes an encounter as "<kind> (<game>) [<slot>] <method> [ - <weather>]": the parts the pack
# can name are shown in it, and a part it cannot (a card's own tag, an unusual method) stays as written.
_ENCOUNTER_KINDS = {
    "Wild Encounter": lambda: tr('pokemon.encounter_wild', 'Wild encounter'),
    "Static Encounter": lambda: tr('pokemon.encounter_static', 'Static encounter'),
    "Starter Encounter": lambda: tr('pokemon.encounter_starter', 'Starter encounter'),
    "Fixed Behavior Static Encounter": lambda: tr('pokemon.encounter_fixed_static', 'Fixed behaviour static encounter'),
    "Max Lair Encounter": lambda: tr('pokemon.encounter_max_lair', 'Max Lair'),
    "Distribution Tera Raid Encounter": lambda: tr('pokemon.encounter_dist_tera', 'Distribution Tera Raid encounter'),
    "7-Star Tera Raid Encounter": lambda: tr('pokemon.encounter_seven_star', '7-star Tera Raid encounter'),
    "Tera Raid Encounter": lambda: tr('pokemon.encounter_tera', 'Tera Raid encounter'),
    "Stock Raid Den Encounter": lambda: tr('pokemon.encounter_stock_den', 'Stock Raid Den encounter'),
    "Distribution Raid Den Encounter": lambda: tr('pokemon.encounter_dist_den', 'Distribution Raid Den encounter'),
    "Watchtower Crystal Den Encounter": lambda: tr('pokemon.encounter_watchtower_den', 'Watchtower crystal den encounter'),
    "Distribution Outbreak Encounter": lambda: tr('pokemon.encounter_dist_outbreak', 'Distribution outbreak encounter'),
    "Mystery Gift": lambda: tr('pokemon.encounter_mystery_gift', 'Mystery gift'),
    "Event Gift": lambda: tr('pokemon.encounter_event_gift', 'Event gift'),
    "Gift Encounter": lambda: tr('pokemon.encounter_gift', 'Gift encounter'),
    "PCJP Gift": lambda: tr('pokemon.encounter_pcjp_gift', 'PCJP gift'),
    "PCNY Gift": lambda: tr('pokemon.encounter_pcny_gift', 'PCNY gift'),
    "In-game Trade": lambda: tr('pokemon.encounter_in_game_trade', 'In-game trade'),
    "Trade Encounter": lambda: tr('pokemon.encounter_trade_encounter', 'Trade encounter'),
    "GO Encounter": lambda: tr('pokemon.encounter_go', 'GO encounter'),
    # PKHeX's long name for a record that matched no encounter at all (an illegal build it forged).
    "Invalid": lambda: tr('pokemon.encounter_invalid', 'No matching encounter'),
    "Trade": lambda: tr('pokemon.encounter_trade', 'Trade'),
}
_ENCOUNTER_GAMES = {
    "FR": lambda: tr('settings.game_firered', 'FireRed'),
    "LG": lambda: tr('settings.game_leafgreen', 'LeafGreen'),
    "R": lambda: tr('pokemon.encounter_ruby', 'Ruby'),
    "S": lambda: tr('pokemon.encounter_sapphire', 'Sapphire'),
    "E": lambda: tr('catalog.emerald', 'Emerald'),
    "GP": lambda: tr('settings.game_pikachu', "Let's Go Pikachu"),
    "GE": lambda: tr('settings.game_eevee', "Let's Go Eevee"),
    "SW": lambda: tr('settings.game_sword', 'Sword'),
    "SH": lambda: tr('settings.game_shield', 'Shield'),
    "BD": lambda: tr('settings.game_bd', 'Brilliant Diamond'),
    "SP": lambda: tr('settings.game_sp', 'Shining Pearl'),
    "PLA": lambda: tr('settings.game_pla', 'Legends Arceus'),
    "SL": lambda: tr('settings.game_scarlet', 'Scarlet'),
    "VL": lambda: tr('settings.game_violet', 'Violet'),
    "SV": lambda: tr('catalog.scarlet_violet_504657', 'Scarlet & Violet'),
    "ZA": lambda: tr('settings.game_za', 'Legends Z-A'),
}
_ENCOUNTER_METHODS = {
    "Grass": lambda: tr('pokemon.encounter_grass', 'Grass'),
    "Old Rod": lambda: tr('pokemon.encounter_old_rod', 'Old Rod'),
    "Good Rod": lambda: tr('pokemon.encounter_good_rod', 'Good Rod'),
    "Super Rod": lambda: tr('pokemon.encounter_super_rod', 'Super Rod'),
    "Surf": lambda: tr('pokemon.encounter_surf', 'Surf'),
    "Rock Smash": lambda: tr('pokemon.encounter_rock_smash', 'Rock Smash'),
    "Honey Tree": lambda: tr('pokemon.encounter_honey_tree', 'Honey Tree'),
    "HoneyTree": lambda: tr('pokemon.encounter_honey_tree', 'Honey Tree'),
    "Standard": lambda: tr('pokemon.encounter_standard', 'Standard'),
    "Hyperspace": lambda: tr('pokemon.encounter_hyperspace', 'Hyperspace'),
    "Fishing": lambda: tr('pokemon.encounter_fishing', 'Fishing'),
    "ShakingTrees": lambda: tr('pokemon.encounter_shaking_trees', 'Shaking trees'),
    "AllBallimere": lambda: tr('pokemon.encounter_all_ballimere', 'Ballimere Lake'),
    "AllIoA": lambda: tr('pokemon.encounter_all_ioa', 'Isle of Armor'),
    "AllCT": lambda: tr('pokemon.encounter_all_ct', 'Crown Tundra'),
    "All": lambda: tr('pokemon.encounter_all', 'All'),
    "Base": lambda: tr('pokemon.encounter_base', 'Base'),
    "Distortion": lambda: tr('pokemon.encounter_distortion', 'Space-time distortion'),
    "Landmark": lambda: tr('pokemon.encounter_landmark', 'Landmark'),
    "MassOutbreakRegular": lambda: tr('pokemon.encounter_mass_outbreak', 'Mass outbreak'),
    "MassOutbreakMassive": lambda: tr('pokemon.encounter_mass_outbreak_massive', 'Massive mass outbreak'),
}
_ENCOUNTER_GO = {
    "Raid": lambda: tr('pokemon.encounter_go_raid', 'Raid'),
    "Wild": lambda: tr('pokemon.encounter_go_wild', 'Wild'),
    "MaxBattle": lambda: tr('pokemon.encounter_go_max_battle', 'Max Battle'),
    "SpecialResearch": lambda: tr('pokemon.encounter_go_special_research', 'Special Research'),
    "TimedResearch": lambda: tr('pokemon.encounter_go_timed_research', 'Timed Research'),
    "CollectionChallenge": lambda: tr('pokemon.encounter_go_collection', 'Collection Challenge'),
    "GBLEvent": lambda: tr('pokemon.encounter_go_gbl', 'GBL event'),
    "PremierBallBug": lambda: tr('pokemon.encounter_go_premier_bug', 'Premier Ball quirk'),
}
_ENCOUNTER_WEATHER = {
    "Normal": lambda: tr('pokemon.encounter_weather_normal', 'Clear'),
    "Overcast": lambda: tr('pokemon.encounter_weather_overcast', 'Overcast'),
    "Raining": lambda: tr('pokemon.encounter_weather_raining', 'Raining'),
    "Thunderstorm": lambda: tr('pokemon.encounter_weather_thunderstorm', 'Thunderstorm'),
    "IntenseSun": lambda: tr('pokemon.encounter_weather_intense_sun', 'Intense sun'),
    "Snowing": lambda: tr('pokemon.encounter_weather_snowing', 'Snowing'),
    "Snowstorm": lambda: tr('pokemon.encounter_weather_snowstorm', 'Snowstorm'),
    "Sandstorm": lambda: tr('pokemon.encounter_weather_sandstorm', 'Sandstorm'),
    "HeavyFog": lambda: tr('pokemon.encounter_weather_heavy_fog', 'Heavy fog'),
}


def game_tag(tag: str) -> bool:
    """Whether a parenthesised word inside a PKHeX encounter name is a game ("FR", "SW", "SV")."""
    return tag in _ENCOUNTER_GAMES


def encounter_name(value: str) -> str:
    """A PKHeX encounter's name as the app shows it: "Wild Encounter (FR) Grass" reads
    "野生遭遇（火红 · 草丛）". A part the pack has no word for stays as PKHeX wrote it."""
    if not value or i18n.locale() == "en":
        return value
    kind = next((k for k in sorted(_ENCOUNTER_KINDS, key=len, reverse=True)
                 if value == k or value.startswith(k + " ")), None)
    if kind is None:
        return translate(value)
    rest = value[len(kind):].strip()
    extras = []
    table = _ENCOUNTER_GO if kind == "GO Encounter" else _ENCOUNTER_GAMES
    if match := re.match(r"^\(([^)]{1,24})\)\s*(.*)$", rest):
        tag, rest = match.group(1), match.group(2)
        extras.append(table[tag]() if tag in table else tag)
    weather = ""
    if " - " in rest:
        rest, weather = rest.rsplit(" - ", 1)

    def words(text: str) -> str:
        """A line's tail: one word, or a comma list (a whole SW/SH season's weather, a den's slots)."""
        parts = [part.strip() for part in text.split(",")]
        return "、".join(next((words_map[part]() for words_map in (_ENCOUNTER_WEATHER, _ENCOUNTER_METHODS)
                               if part in words_map), part) for part in parts)

    if match := re.search(r"\[([^\]]+)\]", rest):
        slot = match.group(1)
        rest = (rest[:match.start()] + rest[match.end():]).strip()
        extras.append(tr('pokemon.encounter_symbol', 'Symbol') if slot.startswith("Symbol")
                      else tr('pokemon.encounter_hidden', 'Hidden') if slot.startswith("Hidden")
                      else words(slot))

    rest = rest.lstrip("- ").strip()
    if rest:
        extras.append(words(rest))
    if weather:
        extras.append(words(weather))
    label = _ENCOUNTER_KINDS[kind]()
    return (tr('pokemon.encounter_parts', '{value0} ({value1})', value0=label, value1=" · ".join(extras))
            if extras else label)


def summary_text(value: str) -> str:
    """pokeldn.pokemon.summary as shown; a quoted nickname stays as the player typed it."""
    parts = []
    for part in value.split(" · "):
        if part[:1] == "'" and part[-1:] == "'":
            parts.append(part)
        else:
            parts.append(_capital(translate(part)))
    return " · ".join(parts)


def _capital(part: str) -> str:
    return part[:1].upper() + part[1:]


def summary_parts(value: str) -> tuple[str, str]:
    """A summary's species, level, shininess and Alpha, then the rest, untranslated."""
    parts = value.split(" · ")
    head = 2
    while len(parts) > head and parts[head] in ("shiny", "alpha"):
        head += 1
    return " · ".join(parts[:head]), " · ".join(parts[head:])


def summary_lines(value: str) -> tuple[str, str]:
    """summary_parts as shown."""
    head, rest = summary_parts(value)
    return summary_text(head), summary_text(rest)


def summary(info: dict) -> str:
    """A display reply's summary in its own names; pokemon.summary alone reads the English ones."""
    return summary_text(pokemon.summary({key: value for key, value in info.items() if key != "canonical"}))


def gift_description(game, state, name):
    from pokeldn.app.gift_builder import module
    when, lines = module(game).describe(state, name)
    return translate(when), [translate(line) for line in lines]


def app_log(line: str) -> str:
    """Only the app's own [app] lines are shown translated; the log keeps what was written."""
    return "[app] " + i18n.message(line[6:]) if line.startswith("[app] ") else line


def flet_locale():
    """The pack's locale for Flet's own dialogs and pickers: language, script and region subtags."""
    import flet as ft
    language, *parts = i18n.locale().split("-")
    script = next((p.title() for p in parts if len(p) == 4), None)
    region = next((p.upper() for p in parts if len(p) == 2 or p.isdigit()), None)
    current = ft.Locale(language.lower(), region, script)
    return ft.LocaleConfiguration(supported_locales=[ft.Locale("en"), current], current_locale=current)


class DisplayService(pokemon.Service):
    """pokemon.SERVICE's PKHeX process asked for names in the selected pack's language; a record or
    file it keeps reads the English names under the reply's "canonical" (services/pkhex Describe)."""

    def __init__(self):
        super().__init__()
        self._caches: dict[str, dict] = {}

    # Settings writes the switches to pokemon.SERVICE; the GUI reads them here, so a build's
    # illegal values are treated alike on both sides (pokeldn.pokemon.Service._ask carries them).
    @property
    def allow_illegal(self) -> bool:
        return pokemon.SERVICE.allow_illegal

    @allow_illegal.setter
    def allow_illegal(self, value: bool) -> None:
        pokemon.SERVICE.allow_illegal = value

    @property
    def bank_illegal(self) -> bool:
        return pokemon.SERVICE.bank_illegal

    @bank_illegal.setter
    def bank_illegal(self, value: bool) -> None:
        pokemon.SERVICE.bank_illegal = value

    @property
    def species_cache(self) -> dict:
        return self._caches.setdefault(i18n.locale(), {})

    @species_cache.setter
    def species_cache(self, value) -> None:
        self._caches = {}

    def _ask(self, request):
        language = i18n.locale()
        try:
            reply = pokemon.SERVICE._ask(request if language == "en" else {**request, "display_language": language})
        except pokemon.BuilderError as exc:
            raise pokemon.BuilderError(error_message(exc)) from exc
        if language == "en":
            return reply
        for found in reply.get("sets", ()):
            for key in ("errors", "notes"):
                found[key] = [error_message(line) for line in found.get(key, ())]
        if "encounter" in reply:
            reply["encounter"] = translate(reply["encounter"])
        if reply.get("note"):
            reply["note"] = error_message(reply["note"])
        if "problems" in reply:
            reply["problems"] = "\n".join(error_message(line) for line in reply["problems"].splitlines())
        for route in reply.get("games", {}).values():
            route["reason"] = error_message(route.get("reason", ""))
        return reply

    def close(self):
        pass


SERVICE = DisplayService()
i18n.names = game_names
