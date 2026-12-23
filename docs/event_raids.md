---
title: Event Raids
nav_order: 55
---
# Event Raids

Scarlet and Violet's **Event Raids** card, after **Mystery Gift - Simulated** in the game's list,
trades Pokemon caught in the game's event Tera Raids: the 7-star **mightiest** series and the
distribution raids, the shiny Rayquaza among them.

## The list

The card reads PKHeX's own raid tables (`sv_raid_events`, the service's `EncounterDist9` and
`EncounterMight9` data, which is the game's distribution and mightiest tables). It needs no download
and no save: the game's event gallery in `pokeldn_mod/raid_gallery.py` is for hosting a raid, not
for this list.

A tile shows the species, its level and stars, its Tera type and whether it is always shiny. Search
covers the species, type, move and star count.

## A caught copy

A click makes a fresh copy with `sv_raid_event`: PKHeX's own raid RNG turns the encounter into a
legal catch — your trainer from Settings, a Poke Ball, the event's level, moves, Tera type, IVs,
nature and mark — and keeps it like a built Pokemon. Up to six queue; the trade host offers them in
order, exactly as **Mystery Gift - Simulated** does. PKHeX checks the copy before it is kept.

The copy is the event's own catch. The card's **Max out** switch finishes it for battle with the
service's `Finish`: level 100, full PP with the three PP Ups, every Technical Record the species may
hold, friendship 255, the move reminder's moves and every ribbon and mark the game gives, each step
kept only while PKHeX accepts it ([Max out](gift_simulated.md#max-out)); with the switch off, the
event's own level, moves, PP, friendship and ribbons stay. The card's result says **Maxed out**.
**Show more** lists every matching raid at once rather than one page.

The copy is a Pokemon a save would have caught: nothing is written into its save. The catch-once
records (the mightiest series) still only give one copy per save in the game; this card does not
look at the save's caught list.
