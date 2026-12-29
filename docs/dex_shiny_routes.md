---
title: Pokedex exchange shiny routes
---

# Pokedex exchange shiny routes

Every Pokedex exchange host decides whether it may offer a shiny **in that game**, per species and
form, before it builds anything (`pokeldn/app/dex_versions.py`, `bin/*_host.py`). The page's switch
is labelled **Prefer shiny** (优先异色 / 優先異色): it asks for a shiny where one is legally released
and otherwise offers a plain legal Pokemon. It never forces an illegal shiny.

## The rule

`shiny_route()` reads PKHeX's `encounters()` for the exact `species:form` being exchanged, keeping
only encounters whose `version` is one the game itself plays (`NATIVE_VERSIONS`), then classifies:

| Route | Condition | What Prefer shiny offers |
| --- | --- | --- |
| `wild` | a native wild, egg, static, raid or outbreak encounter can be shiny | that encounter's own shiny (caught/hatched in the game); a plain build is the fallback |
| `gift` | no native encounter can be shiny, but this generation's Mystery Gift card can | the always-shiny card; a plain build is the fallback |
| `none` | no native legal shiny at all, card included | never tries a shiny: a plain legal Pokemon |

`shiny_encounter_ok()` then refuses a shiny build that fell through to another source: a `wild`
route rejects `Event Gift`, `Gift Encounter`, `GO Encounter` and transfer encounters, while a `gift`
route accepts only this generation's card. Every offer is checked once more with `check_bytes`, and
the hosts turn off `allow_illegal` themselves, so Settings' "allow non-legal" cannot reach them.

**Not native**: Let's Go's GO Park records carry `version=GO` (a transfer from Pokemon GO) and are
excluded, so Melmetal's GO-only shiny is not offered. Z-A's fallback that `move`s a copy from SV or
SWSH when no Z-A encounter can build the species (Scatterbug, Zygarde, Milotic, ...) is never
built shiny. Milotic's `encounters()` does list two native Feebas encounters, Standard and
Hyperspace, but no `make` can land on either. A form whose only shiny comes from an older game
(SV's Vivillon patterns, Pikachu caps, Arceus' plates, Wormadam's cloaks, ...) has no native
shiny encounter and lands in `none`. Plain (non-shiny) builds are unrestricted because their
legality does not depend on where a shiny was released.

## The HOME gift caveat

A `gift` route is a real distribution of that generation and counts as obtainable in that game, so
Z-A's HOME Gift (9034) for Volcanion (721:0) stays in the list, as do the equivalent cards of the
other games. Some of those cards are PKHeX's **HOME Simulated** gifts (card ids 9000 and up,
`home_tracker=empty`): the console creates the Pokemon instead of HOME, so the record carries no
HOME tracker (the "后码"). PKHeX reports `Invalid: Pokémon HOME Transfer Tracker is missing.` on
such a build, yet `legal=True`, because the helper judges it with a tracked copy (`MendGift`,
`ValidWithTracker`) and Pokemon HOME currently accepts it. It is therefore **not fully legal** in
the strict sense. Each host's second `check_bytes` passes on `legal`, so Prefer shiny does hand these
cards over; a `made` tracker cannot repair them either, since HOME 3.1.0+ refuses a tracker it did
not issue (error 10015, [The HOME tracker setting](gui.md#the-home-tracker-setting)).

| Game | `gift` cards without a HOME tracker |
| --- | --- |
| Z-A | 9034 Volcanion (721:0) |
| Sword/Shield | 9029 Keldeo (647), 9011 Zeraora (807:0) |
| Brilliant Diamond/Shining Pearl | 9026 Manaphy (490:0) |
| Legends: Arceus | 9027 Enamorus (905:0) |
| Scarlet/Violet | 9024 Meloetta (648:0) |

Let's Go's 9028 Meltan is a HOME gift too, but that game is the exception: its records keep no
tracker and it is received as `GO Encounter (GO)`, so it is not in the table -- and
`shiny_encounter_ok` refuses that GO record for a `gift` route, so Prefer shiny falls back to a
plain Meltan there. The other `gift` cards -- Z-A's Shiny Xerneas/Yveltal (1613/1614),
Scarlet/Violet's Shiny Koraidon/Miraidon (1540)
and the four treasures of ruin (1542-1548), Sword/Shield's Shiny Zacian/Zamazenta/Eternatus
(1639/1640/1643), the Galarian birds and Celebi -- are ordinary Mystery Gifts and miss no tracker.
The remaining HOME Simulated cards are shiny `never` or `random`, so they are not an always-shiny
`gift` route.

**Can HOME fix the missing tracker?** Depositing one of these copies from its native game does assign
it a real tracker: HOME issues a value on a first deposit from the game of origin, so withdrawing the
same Pokemon back into the game clears PKHeX's `TransferTrackerMissing` and makes the record fully
legal by the local check. That is exactly the tracked copy the helper's `ValidWithTracker` already
judges, HOME's own changes included (`HomeSeen`: height from scale on Scarlet/Violet, height, weight
and the Alpha mark on Z-A). It does not repair the origin story, though: an official HOME gift is
generated inside HOME with its tracker, so one that only receives a tracker on upload is recorded as
such on HOME's server and can be reviewed retroactively. A `made` tracker is no substitute -- HOME
3.1.0+ rejects a value it never issued (10015), and borrowing another Pokemon's tracker trips the
clone check. This is a step the player takes outside the exchange; the tool only hands over the
tracker-less copy.

## Census (PKHeX 26.12.2, the game's own multi-form targets)

| Game | Targets | `wild` | `gift` | `none` |
| --- | --- | --- | --- | --- |
| Z-A | 495 | 406 | 3 | 86 |
| Sword/Shield | 736 | 696 | 10 | 30 |
| Brilliant Diamond/Shining Pearl | 525 | 517 | 1 | 7 |
| Let's Go | 173 | 168 | 1 | 4 |
| Legends: Arceus | 306 | 266 | 1 | 39 |
| Scarlet/Violet | 843 | 784 | 7 | 52 |

The list below is `species:form`, followed by PKHeX's English species name. A form listed under
`none` is exactly a target that can only be a plain Pokemon in this exchange, even with Prefer shiny
on. `gift` targets are the only ones that may use a card.

## Z-A

`gift` (3): 716:0 Xerneas, 717:0 Yveltal, 721:0 Volcanion. These are this generation's own WA9
cards: Shiny Xerneas (1613) and Shiny Yveltal (1614), two recent distributions, and the HOME Gift
(9034) for the Mythical Volcanion. Every other native shiny comes from Z-A's own encounters,
including `Wild Encounter Hyperspace` in Hyperspace Lumiose: those are `version=ZA`, so most
ordinary species get a shiny caught in the game rather than a card or a transfer.

`none` (86): 664/665/666 forms 0-3, 5, 7-19 (Scatterbug, Spewpa, Vivillon), 670:5 Floette,
658:1 Greninja, 718:0-4 Zygarde, 719:0 Diancie, 150:0 Mewtwo, 999:1 Gimmighoul, 485:0 Heatran,
647:0-1 Keldeo, 648:0-1 Meloetta, 649:0-4 Genesect, 720:0-1 Hoopa, 802:0 Marshadow, 808:0
Meltan, 809:0 Melmetal, 491:0 Darkrai, 382:0 Kyogre, 383:0 Groudon, 384:0 Rayquaza,
801:0-1 Magearna, 807:0 Zeraora.

Vivillon, Scatterbug and Spewpa: only forms 4 (Hyperspace Lumiose) and 6 (the ordinary wild
areas) have a native shiny encounter and are `wild`. Form 8 is the Lumiose Museum's single
`Gift Encounter` (the Ocean pattern) and form 19 the Poke Ball pattern's WA9 card; the other
16 patterns come from the non-shiny `Spewpa Gift` cards. All 18 are `none`. 718:0-4 Zygarde has
only non-shiny static encounters, and every Legendary or Mythical whose only shiny would be an
older-game transfer is `none` as well: `shiny_rounds("none", True)` never tries a shiny build, so
Prefer shiny hands over a plain legal Pokemon rather than one transferred in.

## Sword/Shield

`gift` (10): 144:1 Articuno, 145:1 Zapdos, 146:1 Moltres, 251:0 Celebi, 647:0-1 Keldeo, 807:0
Zeraora, 888:0 Zacian, 889:0 Zamazenta, 890:0 Eternatus.

`none` (30): 25:1-7, 25:9 Pikachu (cap forms), 151:0 Mew, 385:0 Jirachi, 494:0 Victini, 649:0
Genesect, 721:0 Volcanion, 772:0 Type: Null, 773:0 Silvally, 789:0 Cosmog, 790:0 Cosmoem,
801:1 Magearna, 802:0 Marshadow, 803:0 Poipole, 804:0 Naganadel, 809:0 Melmetal, 891:0 Kubfu,
892:0-1 Urshifu, 893:0-1 Zarude, 896:0 Glastrier, 897:0 Spectrier, 898:0 Calyrex.

## Brilliant Diamond/Shining Pearl

`gift` (1): 490:0 Manaphy.

`none` (7): 151:0 Mew, 385:0 Jirachi, 413:0-2 Wormadam, 416:0 Vespiquen, 478:0 Froslass.

## Let's Go, Pikachu/Eevee

`gift` (1): 808:0 Meltan.

`none` (4): 25:8 Pikachu, 133:1 Eevee (partner forms), 151:0 Mew, 809:0 Melmetal. GO Park's shiny
Melmetal is deliberately excluded here.

## Legends: Arceus

`gift` (1): 905:0 Enamorus.

`none` (39): 37:1 Vulpix, 38:1 Ninetales (Hisuian), 480:0 Uxie, 481:0 Mesprit, 482:0 Azelf,
483:0-1 Dialga, 484:0-1 Palkia, 485:0 Heatran, 486:0 Regigigas, 487:1 Giratina, 488:0 Cresselia,
489:0 Phione, 490:0 Manaphy, 491:0 Darkrai, 492:0 Shaymin, 493:0-18 Arceus (all plates),
641:0 Tornadus, 642:0 Thundurus, 645:0 Landorus.

## Scarlet/Violet

`gift` (7): 648:0 Meloetta, 1001:0 Wo-Chien, 1002:0 Chien-Pao, 1003:0 Ting-Lu, 1004:0 Chi-Yu,
1007:0 Koraidon, 1008:0 Miraidon (the always-shiny Mystery Gift cards).

`none` (52): 144:0 Articuno, 145:0 Zapdos, 146:0 Moltres, 150:0 Mewtwo, 151:0 Mew, 243:0 Raikou,
244:0 Entei, 245:0 Suicune, 249:0 Lugia, 250:0 Ho-Oh, 380:0 Latias, 381:0 Latios, 382:0 Kyogre,
383:0 Groudon, 386:0-3 Deoxys, 483:0 Dialga, 484:0 Palkia, 491:0 Darkrai, 638:0 Cobalion,
639:0 Terrakion, 640:0 Virizion, 643:0 Reshiram, 644:0 Zekrom, 646:0 Kyurem, 647:0 Keldeo,
791:0 Solgaleo, 792:0 Lunala, 800:0-2 Necrozma, 891:0 Kubfu, 892:0-1 Urshifu, 893:0 Zarude,
896:0 Glastrier, 897:0 Spectrier, 901:1 Ursaluna (Bloodmoon), 1009:0 Walking Wake, 1010:0 Iron
Leaves, 1014:0 Okidogi, 1015:0 Munkidori, 1016:0 Fezandipiti, 1017:0 Ogerpon, 1020:0 Gouging
Fire, 1021:0 Raging Bolt, 1022:0 Iron Boulder, 1023:0 Iron Crown, 1024:0 Terapagos, 1025:0
Pecharunt.

## Keeping the list honest

The census comes from `service.encounters(game, species, trainer, form=...)`, not a hand-typed
whitelist, so a future PKHeX data update changes the verdict with it. `tests/test_dex_versions.py`
pins the rule and a few representative species per game; `scripts/check_language_pack.py` covers
the switch's label.
