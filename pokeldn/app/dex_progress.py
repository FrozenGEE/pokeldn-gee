"""Shared traded-record helpers for the Pokedex exchange (Z-A and Legends: Arceus).

A traded record is stored as ``species:form:gender`` (gender 2 means
genderless/unspecified).  Normal exchange counts a species, gender-diff
exchange counts each sex (Z-A and Legends: Arceus), and multi-form exchange counts each form
regardless of the sex that was traded first.
"""
from pokeldn.app.dex_items import (
    GENDER_DIFF_SPECIES, MULTI_FORM_SPECIES,
    PLA_DEX_ORDER, PLA_REGIONAL_BASE_FORMS, PLA_MULTI_FORM_SPECIES,
    PLA_EXCLUDED_FORMS,
)


def key_for(species, form, gender):
    if gender is None or gender == 2:
        return f"{int(species)}:{int(form or 0)}:2"
    return f"{int(species)}:{int(form or 0)}:{int(gender)}"


def game_form_map(service, game):
    """{species: [form, ...]} for every form the game names, from one cached call.

    ``names(game, "forms")`` lists every form once with an id that packs the
    species: ``(species << 8) | form``.  Fetching ``options`` per species would
    cost one PKHeX round trip each (hundreds on the national-dex games), so the
    bulk list feeds the candidates instead; ``legal_forms`` still prunes them.
    """
    mapping: dict[int, list[int]] = {}
    try:
        forms = service.names(game, "forms") or []
    except Exception:
        forms = []
    for item in forms:
        try:
            value = int(item.get("id") or 0)
        except (TypeError, ValueError):
            continue
        species = value >> 8
        form = value & 0xFF
        listed = mapping.setdefault(species, [])
        if form not in listed:
            listed.append(form)
    return mapping


def form_ids(service, game, species, trainer, cache, form_map=None):
    if species in cache:
        return cache[species]
    ids = []
    if form_map is not None:
        # The bulk candidate list: one names("forms") call total instead of one
        # options call per species.  Only the other dex games take this path.
        ids = list(form_map.get(int(species)) or [])
    else:
        try:
            options = service.options(game, species, trainer) or {}
        except Exception:
            options = {}
        for item in options.get("forms") or []:
            try:
                value = int(item.get("id") or 0)
            except (TypeError, ValueError):
                continue
            if game == "pla":
                # Boss-only Lord/Lady/Sunshine forms and the ability-mismatched
                # Therian/Altered/Sky forms have no legal PLA build.
                if (species, value) in PLA_EXCLUDED_FORMS:
                    continue
            elif game == "za":
                label = f"{item.get('name', '')} {item.get('name_en', '')}".lower()
                if any(word in label for word in (
                        "mega", "primal", "超级", "超級", "原始", "メガ", "ゲンシ", "메가", "원시")):
                    continue
            if value not in ids:
                ids.append(value)
    if game not in ("za", "pla") and len(ids) > 1:
        # The other games (Sword/Shield, Brilliant Diamond/Shining Pearl,
        # Scarlet/Violet, Let's Go) list every HOME form; keep only those PKHeX
        # can build legally there, so cross-game-only forms (Vivillon patterns,
        # Pikachu caps, ...) are hidden rather than offered as a target.
        try:
            legal = set(service.legal_forms(game, species, trainer))
            ids = [value for value in ids if value in legal]
        except Exception:
            pass
    if not ids:
        ids = [0]
    cache[species] = ids
    return ids


def gender_ratio(service, game, species, form, cache):
    key = (int(species), int(form or 0))
    if key not in cache:
        try:
            cache[key] = int(service.gender_ratio(game, species, form))
        except Exception:
            cache[key] = 255
    return cache[key]


def pla_dex_entries(service):
    """The 242 Hisui Pokedex entries, one per Dex number, with the regional
    form each entry actually shows: {dex, species, form, name}."""
    names = {int(item["id"]): item.get("name", "") for item in service.species("pla")}
    entries = []
    for dex, species in enumerate(PLA_DEX_ORDER, 1):
        entries.append({
            "dex": dex,
            "species": species,
            "form": PLA_REGIONAL_BASE_FORMS.get(species, 0),
            "name": names.get(species, ""),
        })
    return entries


# Species a save of the game can hold only because Pokemon HOME brought them over from another
# version: the Pokedex exchange builds only what the game itself yields (wild, static, raid, gift
# or an in-game event), so these are left out of its targets. Read from PKHeX 26.12.2: a species
# whose encounters list and legal build are both empty in the game, or whose plain build is illegal
# (Wyrdeer: the game lists only Stantler's encounters, and Stantler cannot evolve into it there). BDSP's
# Vespiquen, Wormadam and Froslass are kept (they evolve from native Combee, Burmy and Snorunt).
TRANSFER_ONLY = {
    "sv": frozenset({
        377, 378, 379, 385, 480, 481, 482, 485, 486, 487, 488, 490, 492, 493, 641, 642, 645,
        719, 720, 721, 789, 790, 801, 888, 889, 890, 894, 895, 898, 899, 905,
    }),
    "swsh": frozenset({719, 808}),
    "bdsp": frozenset({251, 386}),
}


def dex_entries(service, game):
    """One Pokedex entry per Dex number for `game`.

    Z-A and Legends: Arceus have their own fixed order.  The other games
    (Sword/Shield, Brilliant Diamond/Shining Pearl, Scarlet/Violet, Let's Go)
    use national order: every species PKHeX can build in that game, sorted by
    national species ID, with Dex number 1..N.
    """
    if game == "za":
        return service.dex("za")
    if game == "pla":
        return pla_dex_entries(service)
    entries = []
    skip = TRANSFER_ONLY.get(game, ())
    species = [item for item in service.species(game) if int(item["id"]) not in skip]
    for dex, item in enumerate(sorted(species, key=lambda s: int(s["id"])), 1):
        entries.append({
            "dex": dex,
            "species": int(item["id"]),
            "form": 0,
            "name": item.get("name", ""),
        })
    return entries


def target_units(entries, service, trainer, traded, game="za", gender_diff=False,
                 multi_form=False, gender_choice="male", form_cache=None,
                 ratio_cache=None, form_traded=None):
    """Return the exchange targets for the active filter mode.

    Each target is a dict with ``dex``, ``species``, ``form``, ``gender``,
    ``key`` and ``complete``.  ``traded`` is the shared traded-record list.
    """
    if game == "pla":
        multi_species = PLA_MULTI_FORM_SPECIES
    elif game == "za":
        multi_species = MULTI_FORM_SPECIES
    else:
        # Every species is a form candidate: form_ids prunes single-form
        # species to [0] and multi-form species to their legal forms only.
        multi_species = None
    traded_set = {str(value) for value in (traded or [])}
    form_cache = {} if form_cache is None else form_cache
    ratio_cache = {} if ratio_cache is None else ratio_cache
    form_map = game_form_map(service, game) if (
        game not in ("za", "pla") and multi_form) else None

    def species_done(species):
        prefix = f"{int(species)}:"
        return any(key.startswith(prefix) for key in traded_set)

    def form_done(species, form):
        prefix = f"{int(species)}:{int(form or 0)}:"
        return any(key.startswith(prefix) for key in traded_set)

    # Each Pokedex entry is followed immediately by its gender supplement (when
    # gender-diff is on and the species has different sexes, Z-A and Legends: Arceus) and then
    # by its multi-form supplements (when multi-form is on and the family has
    # forms).  This keeps a base entry next to its supplements in Dex order.
    units = []
    for entry in entries:
        species = int(entry["species"])
        form = int(entry.get("form") or 0)
        dex = int(entry["dex"])
        units.append({
            "dex": dex, "species": species, "form": form,
            "gender": None, "key": key_for(species, form, None),
            "complete": (form_done(species, form) if multi_form
                         else species_done(species)), "supplement": None,
        })

        if game in ("za", "pla") and gender_diff and species in GENDER_DIFF_SPECIES:
            ratio = gender_ratio(service, game, species, form, ratio_cache)
            if ratio == 255:
                possible = [None]
            elif ratio == 0:
                possible = [0]
            elif ratio == 254:
                possible = [1]
            else:
                possible = [0, 1]
            if len(possible) >= 2:
                if gender_choice == "female":
                    target_gender = 0
                elif gender_choice == "male":
                    target_gender = 1
                else:
                    target_gender = None
                units.append({
                    "dex": dex, "species": species, "form": form,
                    "gender": target_gender,
                    "key": f"{species}:{form}:gender-supplement",
                    "complete": all(key_for(species, form, g) in traded_set
                                    for g in possible),
                    "supplement": "gender",
                })

        if multi_form and (multi_species is None or species in multi_species):
            base_form = form
            forms = form_ids(service, game, species, trainer, form_cache, form_map)
            for extra_form in forms:
                if extra_form == base_form:
                    continue
                ratio = gender_ratio(service, game, species, extra_form, ratio_cache)
                if gender_choice not in ("male", "female"):
                    gender = None
                else:
                    wanted = 0 if gender_choice == "male" else 1
                    if ratio == 255:
                        gender = None
                    elif ratio == 0:
                        gender = 0
                    elif ratio == 254:
                        gender = 1
                    else:
                        gender = wanted
                complete = form_done(species, extra_form)
                if form_traded is not None:
                    complete = bool(form_traded(species, extra_form))
                units.append({
                    "dex": dex, "species": species,
                    "form": extra_form, "gender": gender,
                    "key": key_for(species, extra_form, gender),
                    "complete": complete, "supplement": "multi",
                })
    return units
