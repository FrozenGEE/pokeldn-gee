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
})
DEFAULT_DEX_HELD_ITEM = 2681   # Hyper Babiri Berry (异次元扁樱果)
RANDOM_DEX_HELD_ITEM = -1

# Dropdown order: Hyper Berries first, ordered by how useful their Sweet and
# Sour flavors are (Shiny/Alpha/Humungo/Teensy prefer Sweet; berry/item
# farming prefers Sour), then the Apricorn balls and Master Ball, then the
# Bottle Caps and Big Nugget last.
DEX_BALL_ITEM_IDS = (492, 493, 494, 495, 496, 497, 498, 1)
DEX_SPECIAL_ITEM_IDS = (795, 796, 581)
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
DEX_HELD_ITEM_ORDER = DEX_HYPER_BERRY_ORDER + DEX_BALL_ITEM_IDS + DEX_SPECIAL_ITEM_IDS

# Z-A species that can evolve by trade (including Slowpoke, Onix, Scyther, both
# Porygon stages, Feebas, Spritzee, Swirlix, Phantump and Pumpkaboo's four forms).
TRADE_EVOLUTION_SPECIES = frozenset({
    64,   # Kadabra
    67,   # Machoke
    79,   # Slowpoke
    93,   # Haunter
    95,   # Onix
    123,  # Scyther
    137,  # Porygon
    233,  # Porygon2
    349,  # Feebas
    682,  # Spritzee
    684,  # Swirlix
    708,  # Phantump
    710,  # Pumpkaboo (forms 0-3)
})
EVERSTONE_ITEM_ID = 229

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
})
