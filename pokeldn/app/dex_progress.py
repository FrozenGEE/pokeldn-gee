"""Shared traded-record helpers for the Z-A Pokedex exchange.

A traded record is stored as ``species:form:gender`` (gender 2 means
genderless/unspecified).  Normal exchange counts a species, gender-diff
exchange counts each sex, and multi-form exchange counts each form regardless
of the sex that was traded first.
"""
from pokeldn.app.dex_items import GENDER_DIFF_SPECIES, MULTI_FORM_SPECIES


def key_for(species, form, gender):
    if gender is None or gender == 2:
        return f"{int(species)}:{int(form or 0)}:2"
    return f"{int(species)}:{int(form or 0)}:{int(gender)}"


def form_ids(service, species, trainer, cache):
    if species in cache:
        return cache[species]
    try:
        options = service.options("za", species, trainer) or {}
    except Exception:
        options = {}
    ids = []
    for item in options.get("forms") or []:
        label = f"{item.get('name', '')} {item.get('name_en', '')}".lower()
        if "mega" in label or "primal" in label:
            continue
        try:
            value = int(item.get("id") or 0)
        except (TypeError, ValueError):
            continue
        if value not in ids:
            ids.append(value)
    if not ids:
        ids = [0]
    cache[species] = ids
    return ids


def gender_ratio(service, species, form, cache):
    key = (int(species), int(form or 0))
    if key not in cache:
        try:
            cache[key] = int(service.gender_ratio("za", species, form))
        except Exception:
            cache[key] = 255
    return cache[key]


def target_units(entries, service, trainer, traded, gender_diff=False,
                 multi_form=False, gender_choice="male", form_cache=None,
                 ratio_cache=None, form_traded=None):
    """Return the exchange targets for the active filter mode.

    Each target is a dict with ``dex``, ``species``, ``form``, ``gender``,
    ``key`` and ``complete``.  ``traded`` is the shared traded-record list.
    """
    traded_set = {str(value) for value in (traded or [])}
    form_cache = {} if form_cache is None else form_cache
    ratio_cache = {} if ratio_cache is None else ratio_cache

    def species_done(species):
        prefix = f"{int(species)}:"
        return any(key.startswith(prefix) for key in traded_set)

    def form_done(species, form):
        prefix = f"{int(species)}:{int(form or 0)}:"
        return any(key.startswith(prefix) for key in traded_set)

    # The 364 Pokedex entries always come first and in Dex order.  The two
    # options are supplements: they append the extra sex / extra form targets
    # after those 364 entries rather than filtering the base list.
    units = []
    for entry in entries:
        species = int(entry["species"])
        form = int(entry.get("form") or 0)
        units.append({
            "dex": int(entry["dex"]), "species": species, "form": form,
            "gender": None, "key": key_for(species, form, None),
            "complete": species_done(species), "supplement": None,
        })

    if gender_diff:
        for entry in entries:
            species = int(entry["species"])
            if species not in GENDER_DIFF_SPECIES:
                continue
            form = int(entry.get("form") or 0)
            ratio = gender_ratio(service, species, form, ratio_cache)
            if ratio == 255:
                possible = [None]
            elif ratio == 0:
                possible = [0]
            elif ratio == 254:
                possible = [1]
            else:
                possible = [0, 1]
            if len(possible) < 2:
                continue
            if gender_choice == "female":
                target_gender = 0
            elif gender_choice == "male":
                target_gender = 1
            else:
                target_gender = None
            units.append({
                "dex": int(entry["dex"]), "species": species, "form": form,
                "gender": target_gender,
                "key": f"{species}:{form}:gender-supplement",
                "complete": all(key_for(species, form, g) in traded_set
                                for g in possible),
                "supplement": "gender",
            })

    if multi_form:
        for entry in entries:
            species = int(entry["species"])
            if species not in MULTI_FORM_SPECIES:
                continue
            base_form = int(entry.get("form") or 0)
            forms = form_ids(service, species, trainer, form_cache)
            for form in forms:
                if form == base_form:
                    continue
                ratio = gender_ratio(service, species, form, ratio_cache)
                if gender_choice not in ("male", "female"):
                    gender = None
                else:
                    wanted = 0 if gender_choice == "male" else 1
                    if ratio == 255:
                        gender = None
                    elif ratio == 0:
                        if wanted != 0:
                            continue
                        gender = 0
                    elif ratio == 254:
                        if wanted != 1:
                            continue
                        gender = 1
                    else:
                        gender = wanted
                complete = form_done(species, form)
                if form_traded is not None:
                    complete = bool(form_traded(species, form))
                units.append({
                    "dex": int(entry["dex"]), "species": species,
                    "form": form, "gender": gender,
                    "key": key_for(species, form, gender),
                    "complete": complete, "supplement": "multi",
                })
    return units
