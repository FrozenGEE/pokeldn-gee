import flet as ft

from gui import theme as t
from gui.views.pokemon import NamePicker
from pokeldn.app import raid_rewards
from pokeldn.app.i18n import t as tr
from pokeldn.pokemon import SERVICE




# The fork's recommended bundle: the balls no shop sells, the five Herba Mystica, PP Max, both Bottle
# Caps, every mint and the six EV-lowering berries — 49 rows, so it comes as two presets (45 is the top).
RECOMMENDED_BALLS = (1, 851, 576, 5, 499, 492, 493, 494, 495, 496, 497, 498)   # Master, Beast, Dream,
# Safari, Sport and the seven Apricorn balls. Park and Cherish are left out: no raid catch may wear them.
RECOMMENDED_TREASURE = (581,)      # Weighted Nugget: the most a reward item sells for, one stack is enough.
RECOMMENDED_SHARDS = tuple(range(1862, 1880)) + (2549,)   # every Tera shard, the type change's price.
RECOMMENDED_MINTS = tuple(range(1231, 1252))
# Arceus' plates and the legendaries' own items: the Diamond/Pearl orbs (and their origin forms), the
# weather trio's orbs, Zekrom/Reshiram's stones, Zacian/Zamazenta's swords, Kyurem's splicers and the
# reins Calyrex takes.
LEGENDARY_ITEMS = (tuple(range(298, 314)) + (644,) + (135, 136, 112, 1777, 1778, 1779) + (1103, 1104)
                  + (2406, 2407, 2408))   # Ogerpon's three masks

# The 56 items a Scarlet/Violet battle can hand a Pokemon, in one order: the plain bundle's 40
# first, then Metronome, Shell Bell and the rest of the tricks.
BATTLE_ITEMS = ((214, 219, 220, 232, 234) + tuple(range(265, 274))
                + (275, 281, 287, 297, 326, 538, 540, 541, 542, 547, 639, 640, 650)
                + tuple(range(1118, 1124)) + tuple(range(1880, 1887))
                + (277, 253, 217, 213, 296, 544, 286, 648, 649, 545, 546, 846, 880, 295, 278, 279))
WEATHER_ITEMS = (282, 283, 284, 285, 879)   # Icy, Smooth, Heat, Damp Rock and the Terrain Extender

# A Sword/Shield den's own rows, the dearest first: the caps, the ability items, the candies and
# the treasure. A den's table is fixed (docs/swsh_raid.md, 0x01032570), so this only orders what it
# already holds: a full 15 rows then show the caps before the TRs.
DEN_VALUE = (796, 795, 1128, 1125, 1124, 50, 581, 580, 92, 91, 90, 89, 88, 87, 86, 106, 53, 51)
# Gold Bottle Cap, Bottle Cap, PP Max, Exp. Candy XL and L, a Rare Candy, the nuggets and the
# pearls, then TRs last. Max Mushrooms are no den's reward at all (0 of 162 items' tables hold
# one), so they cannot be offered here.
SEED_ITEMS = (881, 882, 883, 884)           # the four terrain seeds

TEMPLATES = {
    "sv": (
        ("recommend1", tr('rewards.recommended_1', 'Recommended (1 of 2)'),
         RECOMMENDED_BALLS + (1904, 1905, 1906, 1907, 1908) + (645,) + RECOMMENDED_SHARDS),
        ("recommend2", tr('rewards.recommended_2', 'Recommended (2 of 2)'),
         RECOMMENDED_MINTS + tuple(range(169, 175)) + (53, 795, 796, 1606, 581, 1128)),
        ("legendary", tr('rewards.legendary_bundle', 'Plates and legendary items'), LEGENDARY_ITEMS),
        ("training", tr('rewards.training_bundle_514868', 'Training bundle'),
         (1128, 50, 45, 46, 47, 49, 52, 48) + tuple(range(169, 175)) + (51, 53, 795, 796, 645, 1606)),
        ("mints", tr('rewards.mint_bundle_457074', 'Mint bundle'), tuple(range(1231, 1252))),
        # The 56 battle items in two presets: 45 fit one, so the last 11 ride with the weather rocks
        # and the terrain seeds rather than in bundles of their own.
        ("battle", tr('rewards.battle_item_bundle_6c7167', 'Battle item bundle (1 of 2)'), BATTLE_ITEMS[:45]),
        ("battle2", tr('rewards.battle_item_bundle_extras_2c8f41', 'Battle item bundle (2 of 2)'),
         BATTLE_ITEMS[45:] + WEATHER_ITEMS + SEED_ITEMS),
        # One item per type: the 18 that boost a move of their own type by 20%.
        ("type_boost", tr('rewards.type_boost_bundle_7d20c9', 'Type-boost item bundle'),
         (222, 233, 237, 238, 239, 240, 241, 242, 243, 244, 245, 246, 247, 248, 249, 250, 251, 2401)),
        # The utility items the fighting bundles leave out: the EV weights, Zoom Lens, Destiny Knot,
        # Sticky Barb and the two items only a Latias or a Pikachu makes use of.
        ("utility", tr('rewards.utility_item_bundle_c1a7d3', 'Utility item bundle'),
         (225, 236, 276, 280, 288, 289, 290, 291, 292, 293, 294)),
        # Every held berry but the EV-lowering ones, Oran and the six that cure one status.
        ("berries", tr('rewards.berry_bundle_985a0f', 'Berry bundle'),
         (154, 157, 158) + tuple(range(159, 164)) + tuple(range(184, 213)) + (686, 687, 688)),
        ("evolution", tr('rewards.evolution_item_bundle_60294c', 'Evolution item bundle'),
         tuple(range(80, 86)) + tuple(range(107, 111)) + (221, 233, 235, 252) + tuple(range(321, 328))
         + (537, 849) + tuple(range(1109, 1118))
         + (1253, 1254, 1582, 1592, 1861, 2137, 2344, 2402, 2403, 2404, 2482)),
        ("shards", tr('rewards.tera_shard_bundle_6365de', 'Tera shard bundle'), tuple(range(1862, 1880)) + (2549,)),
        ("herba", tr('rewards.herba_mystica_bundle_2f20ef', 'Herba Mystica bundle'), (1904, 1905, 1906, 1907, 1908)),
        ("treasure", tr('rewards.treasure_bundle_c68d29', 'Treasure bundle'),
         (86, 87, 88, 89, 90, 91, 92, 106, 580, 581, 582, 583)),
        ("balls", tr('rewards.ball_bundle_5f0879', 'Ball bundle'), (2, 3, 6, 7, 9, 10, 11, 12, 13, 15)),
    ),
}




def default_rows(game: str) -> list[dict]:
    """A fresh Tera Raid host's rewards: Recommended (1 of 2) at 100 each — the balls no shop sells,
    the Herba Mystica, PP Max, both caps, both ability items and the Weighted Nugget. Empty where the
    game has no such bundle (a Sword/Shield den keeps its own rewards)."""
    items = dict((key, items) for key, _, items in TEMPLATES.get(game, ())).get("recommend1")
    return [{"item_id": str(item), "quantity": "100"} for item in items or ()]


def quantity_error(value: str) -> str | None:
    return None if value.isascii() and value.isdigit() and 1 <= int(value) <= 999 else tr('rewards.1_to_999_08214e', '1 to 999')


class RewardPicker:
    """A raid's reward rows in order, each an item from the game's bag list and a quantity. The value
    is [{"item_id", "quantity"}]; an empty list keeps the raid's own rewards. `den`, for a Sword/Shield
    den, returns the den's (item, count or None) pairs or None: only those items are offered, each at
    the count the den fixes (docs/swsh_raid.md, The boss record)."""

    def __init__(self, app, game: str, value, on_change, den=None):
        self.app, self.game, self.on_change, self.den_of = app, game, on_change, den
        self.den = self._den()
        self._set_templates()
        self.max_rows = raid_rewards.rows(game)
        self.value = [dict(row) for row in value] if isinstance(value, (list, tuple)) else []
        self.template = self._template_of()
        self.template_quantity = self._template_quantity()
        self.rows = ft.Column(spacing=8)
        # Every item this den may give, one tap apiece: the quickest way to a full list of rows.
        self.chips = ft.Row(spacing=6, run_spacing=6, wrap=True)
        self.chips_help = t.text(tr('rewards.den_items_help_5c8f21', 'Tap an item this den may give to add its row, and tap it again to take it off.'), 12, t.MUTED)
        self.chips_box = ft.Column([self.chips_help, self.chips], spacing=6, tight=True, visible=False)
        self._item_names = None
        self.templates = t.dropdown(self._template_options(), self.template, on_select=self._choose_template)
        self.quantity = t.field(value=self.template_quantity, mono=True, width=110,
                                keyboard_type=ft.KeyboardType.NUMBER,
                                tooltip=tr('rewards.quantity_for_every_item_from_1_to_999_dc645d', 'Quantity for every item, from 1 to 999'),
                                on_change=self._set_template_quantity)
        self.template_quantity_control = t.labeled_control(tr('rewards.quantity_each_e0ea04', 'Quantity each'), self.quantity)
        self.template_controls = ft.Row([
            t.labeled_control(tr('rewards.template_0575f2', 'Template'), self.templates, expand=True),
            self.template_quantity_control,
        ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.START)
        self.problem = t.text("", 12, t.RED)
        self.add = t.secondary_button(tr('rewards.add_reward_974066', 'Add reward'), self._add, "plus")
        self.clear = t.secondary_button(tr('rewards.clear_rewards', 'Clear'), self._clear, "close",
                                        tooltip=tr('rewards.clear_rewards_tip',
                                                   'Take every reward row off: the raid keeps its own rewards'))
        # Clear is handed to the card's header as its trailing control (gui/views/games.py); Add stays
        # under the rows.
        self.control = ft.Column([self.template_controls, self.problem, self.chips_box, self.rows,
                                  ft.Row([self.add])], spacing=10, tight=True)
        self._render(update=False)

    def _den(self):
        return None if self.den_of is None else (lambda den: None if den is None else dict(den))(self.den_of())

    def _set_templates(self) -> None:
        if self.den_of is None:
            self.templates_of = TEMPLATES.get(self.game, TEMPLATES["sv"])
        else:
            self.templates_of = ((("den", tr('rewards.every_reward_of_this_den_3f0b1a', 'Every reward of this den'),
                                   tuple(sorted(self.den, key=self._den_order))[:raid_rewards.rows(self.game)]),)
                                  if self.den else ())
        self.template_items = {key: items for key, _, items in self.templates_of}

    def _fixed(self, item) -> int | None:
        """-> the count the den gives `item` at, or None where the count is free."""
        if not self.den or not str(item).isdigit():
            return None
        return self.den.get(int(item))

    def _den_order(self, item) -> tuple:
        """The den's own rows in the order a full list wants them: its fixed-count rows first, then
        the dearest items (DEN_VALUE), then the rest by id."""
        try:
            rank = DEN_VALUE.index(int(item))
        except (TypeError, ValueError):
            rank = len(DEN_VALUE)
        return (self._fixed(item) is None, rank, int(item))

    def _free(self) -> list[dict]:
        return [row for row in self.value if self._fixed(row.get("item_id", "")) is None]

    def _template_of(self) -> str:
        items = tuple(str(row.get("item_id", "")) for row in self.value)
        if not items:
            return "seed"
        if any(self._fixed(row.get("item_id", "")) not in (None, int(row["quantity"]) if str(
                row.get("quantity", "")).isdigit() else -1) for row in self.value):
            return "custom"
        quantities = {str(row.get("quantity", "")) for row in self._free()}
        if len(quantities) > 1 or any(quantity_error(q) for q in quantities):
            return "custom"
        return next((key for key, expected in self.template_items.items()
                     if items == tuple(map(str, expected))), "custom")

    def _template_quantity(self) -> str:
        quantities = {str(row.get("quantity", "")) for row in self._free()}
        if len(quantities) == 1:
            quantity = quantities.pop()
            if quantity_error(quantity) is None:
                return quantity
        return "100"

    def _set(self, index: int, key: str, value: str) -> None:
        self.value[index][key] = value
        self.template = "custom"
        fixed = self._fixed(value) if key == "item_id" else None
        if fixed is not None:
            self.value[index]["quantity"] = str(fixed)
            self._render(update=False)
        self._show_template()
        self.control.update()
        self.on_change([dict(row) for row in self.value])

    def follow(self) -> None:
        """The boss changed: offer the new den's rewards; a den template follows it."""
        self.den = self._den()
        self._set_templates()
        for row in self.value:
            if (fixed := self._fixed(row.get("item_id", ""))) is not None:
                row["quantity"] = str(fixed)
        self.templates.options = [ft.DropdownOption(key=k, text=label) for k, label in self._template_options()]
        if self.template in self.template_items:
            self._apply_template()
        elif self.template not in ("seed", "custom"):
            self.template = "custom"
        if self.template != "seed":
            self.on_change([dict(row) for row in self.value])
        self._render()

    def _template_options(self) -> list[tuple[str, str]]:
        return ([("seed", tr('rewards.raid_s_own_rewards_31b68b', "Raid's own rewards")),
                 ("custom", tr('rewards.custom_rewards_2d9083', 'Custom rewards'))]
                + [(key, label) for key, label, _ in self.templates_of])

    def _choose_template(self, event) -> None:
        self.template = event.control.value
        if self.template == "seed":
            self.value = []
            self.on_change([])
        elif self.template != "custom":
            self._apply_template()
        self._render()

    def _set_template_quantity(self, event) -> None:
        """The quantity for every row at once: a template's items too, or a custom list's own (the
        "Quantity each" box stays visible for both)."""
        text = event.control.value
        self.template_quantity = text
        if self.template in self.template_items:
            self._apply_template()
        elif self.value:      # an invalid text is written too, so the launch check sees it
            for row in self.value:
                if self._fixed(row.get("item_id", "")) is None:
                    row["quantity"] = text
            self.on_change([dict(row) for row in self.value])
        for field in self.quantities:
            if not field.disabled:
                field.value = text
                t.mark_invalid(field, bool(quantity_error(text)))
        self._show_template()
        self.control.update()

    def _apply_template(self) -> None:
        self.value = [{"item_id": str(item), "quantity": str(fixed) if (fixed := self._fixed(item)) is not None
                       else self.template_quantity} for item in self.template_items[self.template]]
        self.on_change([dict(row) for row in self.value])

    def _quantity(self, event, index: int) -> None:
        text = event.control.value
        t.mark_invalid(event.control, bool(quantity_error(text)))
        self._set(index, "quantity", text)

    def _clear(self, _event=None) -> None:
        """Every reward row off in one press: the raid keeps its own rewards, an empty list."""
        if not self.value:
            return
        self.value = []
        self.template = "custom"
        self.on_change([])
        self._render()

    def _add(self, _event) -> None:
        if len(self.value) < self.max_rows and (self.den_of is None or self.den):
            self.value.append({"item_id": "", "quantity": "1"})
            self.template = "custom"
            self.on_change([dict(row) for row in self.value])
            self._render()

    def _remove(self, index: int) -> None:
        self.value.pop(index)
        self.template = self._template_of()
        self.template_quantity = self._template_quantity()
        self.on_change([dict(row) for row in self.value])
        self._render()

    def _names(self) -> dict[int, str]:
        """-> the bag's item names, read once, for the den's chips."""
        if self._item_names is None:
            try:
                self._item_names = {int(name['id']): name['name'] for name in SERVICE.names(self.game, 'items')}
            except Exception:
                self._item_names = {}
        return self._item_names

    def _render_chips(self, update: bool = True) -> None:
        if self.den_of is None or not self.den:
            self.chips.controls = []
            self.chips_box.visible = False
        else:
            names = self._names()
            held = {str(row.get('item_id', '')) for row in self.value}
            # The den's own bonus rows first: those counts are fixed and the game expects them.
            order = sorted(self.den, key=self._den_order)
            controls = []
            for item in order:
                key = str(item)
                chosen = key in held
                fixed = self._fixed(item)
                label = names.get(int(item), key)
                if fixed is not None:
                    label += ' x%d' % fixed
                controls.append(ft.Container(
                    t.text(label, 12, t.TEXT if chosen else t.MUTED, weight=ft.FontWeight.W_600),
                    padding=ft.Padding(12, 6, 12, 6), border_radius=15,
                    border=ft.Border.all(1, t.BLUE if chosen else t.BORDER),
                    bgcolor=t.SELECTED if chosen else None,
                    tooltip=tr('rewards.the_den_fixes_this_row_8e4d21', 'This den fixes this row\'s item and count.')
                    if fixed is not None else None,
                    on_click=lambda _event, name=key: self._toggle(name)))
            self.chips.controls = controls
            self.chips_box.visible = True
        if update:
            self.chips_box.update()

    def _fixed_row(self, item) -> bool:
        """A den's bonus row: its item and its count are the den's, so the row can neither be
        removed nor re-counted; the guest checks both (docs/swsh_raid.md, 0x01032570)."""
        return self._fixed(item) is not None

    def _toggle(self, item: str) -> None:
        """One tap adds the row the den gives this item at, another takes it off again."""
        ids = [str(row.get('item_id', '')) for row in self.value]
        if item in ids and self._fixed_row(item):
            return          # the den's own row stays, whatever the page taps
        if item in ids:
            self.value.pop(ids.index(item))
        elif len(self.value) >= self.max_rows:
            return
        else:
            fixed = self._fixed(item)
            self.value.append({'item_id': item,
                               'quantity': str(fixed) if fixed is not None else self.template_quantity})
        self.template = self._template_of()
        self.on_change([dict(row) for row in self.value])
        self._render()

    def _render(self, update: bool = True) -> None:
        rows = []
        self.quantities = []
        for index, row in enumerate(self.value):
            item = NamePicker(self.app, self.game, "bag", str(row.get("item_id", "")),
                              lambda value, n=index: self._set(n, "item_id", value),
                              optional=False, only=None if self.den_of is None else set(self.den or ()),
                              typeahead=True).control
            fixed = self._fixed(row.get("item_id", ""))
            quantity = t.field(value=str(row.get("quantity", "1")), mono=True, width=72,
                               keyboard_type=ft.KeyboardType.NUMBER,
                               tooltip=tr('rewards.quantity_from_1_to_999_1e5f8e', 'Quantity from 1 to 999'),
                               on_change=lambda event, n=index: self._quantity(event, n))
            t.mark_invalid(quantity, bool(quantity_error(quantity.value)))
            if fixed is not None:
                quantity.disabled = True
                quantity.tooltip = tr('rewards.this_den_gives_this_item_at_this_count_8d2c41', 'This den gives this item at this count.')
            self.quantities.append(quantity)
            rows.append(ft.Row([
                t.field_line(ft.Container(t.text(str(index + 1), 11, t.BLUE, weight=ft.FontWeight.W_700), width=24, height=24,
                                          alignment=ft.Alignment.CENTER, border_radius=12,
                                          bgcolor=ft.Colors.with_opacity(0.12, t.BLUE))),
                t.labeled_control(tr('rewards.item_652bcc', 'Item'), item, expand=True),
                t.labeled_control(tr('rewards.quantity_822bab', 'Quantity'), quantity),
                t.field_line(ft.Container(t.pixel_icon("lock", color=t.FAINT),
                                               tooltip=tr('rewards.the_den_fixes_this_row_8e4d21', 'This den fixes this row\'s item and count.'))
                             if fixed is not None else
                             t.icon_button("close", lambda _e, n=index: self._remove(n), tr('rewards.remove_reward_242188', 'Remove reward'))),
            ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.END))
        if not rows:
            note = (tr('rewards.choose_a_boss_a_den_holds_to_choose_its_rewards_5be1d7', 'Choose a boss a den holds to choose its rewards.')
                    if self.den_of is not None and not self.den
                    else tr('rewards.the_raid_s_own_rewards_shown_with_the_raid_above_c9a3cd', "The raid's own rewards, shown with the raid above.")
                    if self.den_of is None
                    else tr('rewards.the_den_s_own_rewards_7a91c0', "The den's own rewards."))
            rows.append(ft.Row([t.pixel_icon("gift", color=t.FAINT), t.text(note, 12, t.MUTED)], spacing=8))
        self.rows.controls = rows
        self._render_chips(update=False)
        self._show_template()
        self.add.disabled = len(self.value) >= self.max_rows or (self.den_of is not None and not self.den)
        if update:
            self.control.update()

    def _show_template(self) -> None:
        self.templates.value = self.template
        self.quantity.value = self.template_quantity
        t.mark_invalid(self.quantity, bool(quantity_error(self.template_quantity)))
        # A custom list wants the bulk quantity too: that box is how every row is set at once.
        self.template_quantity_control.visible = self.template in self.template_items or bool(self.value)
        self.problem.value = self._problem()
        self.problem.visible = bool(self.problem.value)

    def _problem(self) -> str:
        if self.den_of is not None and self.value:
            if not self.den:
                return tr('rewards.choose_a_boss_a_den_holds_to_choose_its_rewards_5be1d7', 'Choose a boss a den holds to choose its rewards.')
            items = [str(row.get("item_id", "")) for row in self.value]
            if any(i and (not i.isdigit() or int(i) not in self.den) for i in items):
                return tr('rewards.some_rewards_are_not_this_den_s_choose_them_again_2c6e0f', "Some rewards are not this den's: choose them again.")
        if any(quantity_error(str(row.get("quantity", ""))) for row in self.value):
            return tr('rewards.quantities_must_be_from_1_to_999_18998d', 'Quantities must be from 1 to 999.')
        return ""
