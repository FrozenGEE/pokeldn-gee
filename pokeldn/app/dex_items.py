"""Held items the Z-A Pokedex exchange can hand out.

The random pool is the Hyper (extra-dimensional) Berries, Big Nugget, Gold and
Silver Bottle Caps, the seven Apricorn Balls, and the Master Ball.  Shop balls,
Cherish Ball and the Strange Ball are deliberately left out.
"""

# Hyper (extra-dimensional) Berries: item ids 2651 through 2683.
HYPER_BERRY_IDS = frozenset(range(2651, 2684))
DEX_HELD_ITEM_IDS = HYPER_BERRY_IDS | frozenset({
    581,          # Big Nugget (巨大金珠)
    795,          # Bottle Cap (银色王冠)
    796,          # Gold Bottle Cap (金色王冠)
    492,          # Fast Ball
    493,          # Level Ball
    494,          # Lure Ball
    495,          # Heavy Ball
    496,          # Love Ball
    497,          # Friend Ball
    498,          # Moon Ball
    1,            # Master Ball
    1579,         # Max Honey (极巨蜂蜜, SwSh only)
    1580,         # Max Mushrooms (极巨蘑菇, SwSh only)
    1604,         # Dynite Ore (极巨矿石, SwSh only)
    1606,         # Ability Patch (特性膏药)
})
DEFAULT_DEX_HELD_ITEM = 2681   # Hyper Babiri Berry (异次元扁樱果)
RANDOM_DEX_HELD_ITEM = -1

# Official size classes for the games that label a scale, from PKHeX 26.12.2:
# PokeSizeDetailed (Scarlet/Violet 1.2+) and PokeSize (Z-A's five classes). The games
# with none of their own (BDSP, Sword/Shield, Let's Go) hand their height scalar to
# Scarlet/Violet as Scale through HOME, so the build shows them these nine too.
# Each entry: key, label, lowest scale, highest scale, the middle of the band as
# a concrete scale to write (M is 128).
SV_SIZE_CLASSES = (
    ("xxxs", "XXXS", 0, 0, 0),
    ("xxs", "XXS", 1, 24, 12),
    ("xs", "XS", 25, 59, 42),
    ("s", "S", 60, 99, 80),
    ("m", "M", 100, 155, 128),
    ("l", "L", 156, 195, 176),
    ("xl", "XL", 196, 230, 213),
    ("xxl", "XXL", 231, 254, 243),
    ("xxxl", "XXXL", 255, 255, 255),
)
ZA_SIZE_CLASSES = (
    ("xs", "XS", 0, 15, 8),
    ("s", "S", 16, 47, 32),
    ("m", "M", 48, 207, 128),
    ("l", "L", 208, 239, 224),
    ("xl", "XL", 240, 255, 248),
)


def size_classes(game: str):
    """The size classes a game labels its scale with: Z-A has five, Scarlet/Violet nine. BDSP,
    Sword/Shield and Let's Go show no class themselves; their height scalar becomes the Scale
    Scarlet/Violet sees through HOME, so they use those nine."""
    return ZA_SIZE_CLASSES if game == "za" else SV_SIZE_CLASSES


def size_class_of(game: str, value: int):
    """The size class key a scale falls in, or None outside 0-255."""
    for key, _label, low, high, _middle in size_classes(game):
        if low <= value <= high:
            return key
    return None


def size_floor(game: str, value: int) -> int:
    """The lowest scale of the size class `value` falls in: the smallest number that still meets
    the chosen class (XXXL 255 -> 255, XXL 231-254 -> 231, M 100-155 -> 100). Legends: Arceus
    keeps height and weight as separate scalars, so picking a size presets this lower bound into
    both (docs/gui.md, The Pokedex trade's size)."""
    for _key, _label, low, high, _middle in size_classes(game):
        if low <= value <= high:
            return low
    return max(0, min(255, int(value)))

# Dropdown order: Hyper Berries first, ordered by how useful their Sweet and
# Sour flavors are (Shiny/Alpha/Humungo/Teensy prefer Sweet; berry/item
# farming prefers Sour), then the Apricorn balls and Master Ball, then the
# Bottle Caps and Big Nugget last.
DEX_BALL_ITEM_IDS = (492, 493, 494, 495, 496, 497, 498, 1)
DEX_SPECIAL_ITEM_IDS = (795, 796, 581)
# Max-series items and the Ability Patch: only listed by games whose held-item
# table contains them (the picker intersects with the game's own held list).
DEX_EXTRA_ITEM_IDS = (1579, 1580, 1604, 1606)
# Some games lack Big Nugget (581) among holdable items; the most valuable
# money item they can still hold fills that slot.  BDSP cannot hold the
# Big Nugget or the Relic items, and Nugget (92) is its top holdable sale.
DEX_GAME_HELD_EXTRAS = {"bdsp": (92,)}
# Balls that exist in Z-A: the 25 ordinary balls, excluding Cherish Ball (16)
# and the Legends: Arceus / older-generation balls (27+).
DEX_ZA_BALL_IDS = tuple(range(1, 16)) + tuple(range(17, 27))
# Sweet/Sour maxima from the Serebii Ansha's Donuts table, highest first
# (ties broken by Sweet + Sour).  The remaining berries, whose useful flavors
# are Spicy/Bitter/Fresh, stay at the end.
DEX_HYPER_BERRY_ORDER = (
    2676,  # Hyper Tanga (Sweet 95)
    2678,  # Hyper Kasib (Sour 95)
    2679,  # Hyper Haban (Sweet 85)
    2683,  # Hyper Roseli (Sour 85)
    2680,  # Hyper Colbur (Sour 65)
    2681,  # Hyper Babiri (Sour 65)
    2666,  # Hyper Occa (Sweet 60)
    2668,  # Hyper Wacan (Sour 60)
    2671,  # Hyper Chople (Sweet 55, Sour 15)
    2673,  # Hyper Shuca (Sour 55)
    2653,  # Hyper Pecha (Sweet 40)
    2655,  # Hyper Aspear (Sour 40)
    2662,  # Hyper Qualot (Sweet 35, Sour 30)
    2663,  # Hyper Hondew (Sour 35)
    2660,  # Hyper Pomeg (Sweet 30)
    2667,  # Hyper Passho (Sweet 25)
    2670,  # Hyper Yache (Sweet 25)
    2664,  # Hyper Grepa (Sour 25)
    2672,  # Hyper Kebia (Sour 25)
    2658,  # Hyper Lum (Sweet 20)
    2656,  # Hyper Oran (Sour 15)
    2657,  # Hyper Persim (Sour 15)
    2659,  # Hyper Sitrus (Sweet 15)
    2669,  # Hyper Rindo (Sweet 15)
    2675,  # Hyper Payapa (Sour 10)
    2674,  # Hyper Coba (Sweet 10)
    2661,  # Hyper Kelpsy (Sweet 5)
    2665,  # Hyper Tamato (Sweet 5)
    2677,  # Hyper Charti (Sour 5)
    2651,  # Hyper Cheri
    2652,  # Hyper Chesto
    2654,  # Hyper Rawst
    2682,  # Hyper Chilan
)
DEX_HELD_ITEM_ORDER = (DEX_HYPER_BERRY_ORDER + DEX_BALL_ITEM_IDS
                       + DEX_SPECIAL_ITEM_IDS + DEX_EXTRA_ITEM_IDS)

# Species that evolve by trading (with or without a held item).  When the
# Pokedex exchange hands one out, it must hold an Everstone so it stays
# unevolved on the receiving console.  National dex ids.
TRADE_EVOLUTION_SPECIES = frozenset({
    61,    # Poliwhirl (King's Rock)
    64,    # Kadabra
    67,    # Machoke
    75,    # Graveler
    79,    # Slowpoke (King's Rock)
    93,    # Haunter
    95,    # Onix (Metal Coat)
    112,   # Rhydon (Protector)
    117,   # Seadra (Dragon Scale)
    123,   # Scyther (Metal Coat)
    125,   # Electabuzz (Electirizer)
    126,   # Magmar (Magmarizer)
    137,   # Porygon (Upgrade)
    233,   # Porygon2 (Dubious Disc)
    349,   # Feebas (Prism Scale)
    356,   # Dusclops (Reaper Cloth)
    366,   # Clamperl (Deep Sea Tooth / Deep Sea Scale)
    525,   # Boldore
    533,   # Gurdurr
    588,   # Karrablast (trade for Shelmet)
    616,   # Shelmet (trade for Karrablast)
    682,   # Spritzee (Sachet)
    684,   # Swirlix (Whipped Dream)
    708,   # Phantump
    710,   # Pumpkaboo
})

# Everstone item id per game.  Games not listed (LGPE, Legends: Arceus,
# Legends: Z-A) have no Everstone and cannot prevent trade evolutions.
EVERSTONE_ITEM_ID = {
    "frlg": 195,
    "rse": 195,
    "swsh": 229,
    "bdsp": 229,
    "sv": 229,
}


def force_everstone(game: str, species: int, item: int) -> int:
    """Return the held item for `species`, forcing an Everstone when the
    species evolves by trading and `game` has one (otherwise leave `item`)."""
    if game in EVERSTONE_ITEM_ID and species in TRADE_EVOLUTION_SPECIES:
        return EVERSTONE_ITEM_ID[game]
    return item


# Z-A species whose male and female look different (PokeAPI
# has_gender_differences), restricted to the Z-A Pokedex.
GENDER_DIFF_SPECIES = frozenset({
    3, 25, 26, 41, 42, 64, 65, 123, 129, 130, 133, 154, 208, 212, 214,
    229, 255, 256, 257, 307, 308, 315, 316, 317, 322, 323, 350, 396, 397,
    398, 407, 443, 444, 445, 449, 450, 459, 460, 668, 678, 876,
})

# Species for the "only exchange different forms" filter.  Z-A has many
# cosmetic / legendary / Mega forms in PKHeX's tables, but the exchange only
# treats these families as multi-form targets:
#   Rotom, Pumpkaboo/Gourgeist, Flabebe/Floette/Florges, Furfrou,
#   and the Hisuian forms present in the Z-A Pokedex.
MULTI_FORM_SPECIES = frozenset({
    479,                    # Rotom
    710, 711,               # Pumpkaboo, Gourgeist
    669, 670, 671,          # Flabebe, Floette, Florges
    676,                    # Furfrou
    211, 705, 706, 713,     # Hisuian Qwilfish, Sliggoo, Goodra, Avalugg
    664, 665, 666,          # Scatterbug, Spewpa, Vivillon (pattern forms)
})


# ---- Legends: Arceus (PLA/LA) ----

# The Hisui Pokedex order (242 species), as national species ids.  PKHeX's
# PersonalInfo8LA has no DexIndex, so the order is hardcoded here (PokeAPI
# pokedex/hisui).
PLA_DEX_ORDER = (
    722, 723, 724, 155, 156, 157, 501, 502, 503, 399, 400, 396, 397, 398,
    403, 404, 405, 265, 266, 267, 268, 269, 77, 78, 133, 134, 135, 136,
    196, 197, 470, 471, 700, 41, 42, 169, 425, 426, 401, 402, 418, 419,
    412, 413, 414, 74, 75, 76, 234, 899, 446, 143, 46, 47, 172, 25, 26,
    63, 64, 65, 390, 391, 392, 427, 428, 420, 421, 54, 55, 415, 416, 123,
    900, 212, 214, 439, 122, 190, 424, 129, 130, 422, 423, 211, 904, 440,
    113, 242, 406, 315, 407, 455, 548, 549, 114, 465, 339, 340, 453, 454,
    280, 281, 282, 475, 193, 469, 449, 450, 417, 434, 435, 216, 217, 901,
    704, 705, 706, 95, 208, 111, 112, 464, 438, 185, 108, 463, 175, 176,
    468, 387, 388, 389, 137, 233, 474, 92, 93, 94, 442, 198, 430, 201,
    363, 364, 365, 223, 224, 451, 452, 58, 59, 431, 432, 66, 67, 68, 441,
    355, 356, 477, 393, 394, 395, 458, 226, 550, 902, 37, 38, 72, 73, 456,
    457, 240, 126, 467, 81, 82, 462, 436, 437, 239, 125, 466, 207, 472,
    443, 444, 445, 299, 476, 100, 101, 479, 433, 358, 200, 429, 173, 35,
    36, 215, 903, 461, 361, 362, 478, 408, 409, 410, 411, 220, 221, 473,
    712, 713, 459, 460, 570, 571, 627, 628, 447, 448, 480, 481, 482, 485,
    486, 488, 641, 642, 645, 905, 483, 484, 487, 493, 489, 490, 492, 491,
)

# Species whose Hisui Pokedex entry is a regional form, not form 0.  The first
# present form PKHeX reports is form 0 (a HOME-transferred Kanto/Johto form),
# but the dex itself shows the regional one.
PLA_REGIONAL_BASE_FORMS = {
    37: 1,    # Alolan Vulpix
    38: 1,    # Alolan Ninetales
    58: 1,    # Hisuian Growlithe
    59: 1,    # Hisuian Arcanine
    100: 1,   # Hisuian Voltorb
    101: 1,   # Hisuian Electrode
    157: 1,   # Hisuian Typhlosion
    211: 1,   # Hisuian Qwilfish
    215: 1,   # Hisuian Sneasel
    487: 1,   # Origin Forme Giratina (Altered Forme is not obtainable in PLA)
    503: 1,   # Hisuian Samurott
    549: 1,   # Hisuian Lilligant
    550: 2,   # White-Striped Basculin
    570: 1,   # Hisuian Zorua
    571: 1,   # Hisuian Zoroark
    628: 1,   # Hisuian Braviary
    705: 1,   # Hisuian Sliggoo
    706: 1,   # Hisuian Goodra
    713: 1,   # Hisuian Avalugg
    724: 1,   # Hisuian Decidueye
}

# PLA multi-form families: forms that PKHeX can build legally in PLA and that
# the exchange treats as separate targets (gender in PLA is a form, so the
# Basculegion male/female pair lives here rather than in a gender switch).
PLA_MULTI_FORM_SPECIES = frozenset({
    412, 413, 414,          # Burmy, Wormadam, Mothim (three cloaks)
    422, 423,               # Shellos, Gastrodon (West/East)
    201,                    # Unown (28 letter/! forms)
    902,                    # Basculegion (male/female)
    37, 38,                 # Vulpix, Ninetales (Kanto/Alola)
    479,                    # Rotom (six appliances)
    215,                    # Sneasel (Johto/Hisui)
    483, 484,               # Dialga, Palkia (Altered/Origin)
    493,                    # Arceus (18 types + Normal)
})

# Forms PKHeX lists but that have no legal PLA build (boss-only "Lord/Lady/
# Sunshine" forms, and Origin/Therian/Sky/Altered ability mismatches).
PLA_EXCLUDED_FORMS = frozenset({
    (421, 1),   # Cherrim Sunshine
    (900, 1),   # Kleavor Lord
    (549, 2),   # Lilligant Lady
    (59, 2),    # Arcanine Lord
    (101, 2),   # Electrode Lord
    (713, 2),   # Avalugg Lord
    (641, 1),   # Tornadus Therian
    (642, 1),   # Thundurus Therian
    (645, 1),   # Landorus Therian
    (905, 1),   # Enamorus Therian
    (487, 0),   # Giratina Altered
    (492, 1),   # Shaymin Sky
})

# Legendaries and Mythicals have no Alpha encounter in PLA.
PLA_ALPHA_LOCKED = frozenset({
    480, 481, 482, 485, 486, 488,      # lake trio, Heatran, Regigigas, Cresselia
    641, 642, 645, 905,                # Forces of Nature
    483, 484, 487, 493,                # Dialga, Palkia, Giratina, Arceus
    489, 490, 492, 491,                # Phione, Manaphy, Shaymin, Darkrai
})

# Legendary and mythical species (National Dex), Ultra Beasts included. The same set as the PKHeX
# service's GameRibbons.Legendaries. One of these is always caught at the middle of the scale (128),
# so its Size is locked to that one legal value (gui/views/pokemon.py, size_is_locked).
LEGENDARY_SPECIES = frozenset({
    144, 145, 146, 150, 151,
    243, 244, 245, 249, 250, 251,
    377, 378, 379, 380, 381, 382, 383, 384, 385, 386,
    480, 481, 482, 483, 484, 485, 486, 487, 488, 489, 490, 491, 492, 493, 494,
    638, 639, 640, 641, 642, 643, 644, 645, 646, 647, 648, 649,
    716, 717, 718, 719, 720, 721,
    772, 773, 785, 786, 787, 788, 789, 790, 791, 792,
    793, 794, 795, 796, 797, 798, 799, 800, 801, 802, 807, 808, 809,
    888, 889, 890, 891, 892, 893, 894, 895, 896, 897, 898,
    1001, 1002, 1003, 1004, 1007, 1008, 1014, 1015, 1016, 1017, 1024, 1025,
})

# The nine Legends: Arceus balls (PLA has no other balls, and no held items).
PLA_BALL_IDS = tuple(range(28, 37))
