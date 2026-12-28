---
title: Upstream baseline and the fork's diff
nav_order: 91
---
# Upstream baseline and the fork's diff

What this branch changes against the official release, file by file, and the recipe for the next release.
Behaviour is described in [README](README.md); this page is the map to compare against when upstream moves.

## The baseline

| what | value |
|---|---|
| upstream baseline | `v0.69.1` (a2dcca8d), merged 2026-11-28; before that `v0.66.12` (merged 2026-11-22), `v0.66.11` (`bcd3a3f6`), `v0.66.7` (`18aa4503`, merged as `65bdce1a`) and `v0.66.3` (`c6d735c4`) |
| started from | `v0.66.3`; the fork's own work was committed first (`4211d774`), then `git merge v0.66.7`; `gee-0.66.7` then merged `v0.66.11` on 2026-11-22, `gee-0.66.12` merged `v0.66.12`, and `gee-0.69.1` merged `v0.69.1` with `-X ours` on 2026-11-28 |
| our branch | `gee-0.69.1` (was `gee-0.66.12`, `gee-0.66.11`, `gee-0.66.7`, `gee-0.66.3`) |
| how it was fetched | `git fetch mirror --tags` through the accelerator (`https://gh-proxy.com/https://github.com/Decryptu/pokeldn`), 2026-11-28; `git fetch upstream --tags` works too when the user's proxy is on |
| previous fork | `D:\vs-code\FrozenGEE-pokeldn-0.60.2` (branch `gee`, based on v0.65.3) — kept as the reference for every feature below |
| service | PKHeX.Core **26.11.23**, packed from kwsch/PKHeX master into `services/pkhex/local-packages` (`NuGet.config` feeds it): master's Z-A Mystery Gift database is newer than NuGet's 26.10.18; `dotnet build -c Release` in `services/pkhex` (the app uses `bin/Release/net10.0/win-x64/pokeldn-pkhex.exe`; `dist/` wins if present) |
| tests | `python -m pytest tests -q`; `POKELDN_DATA` isolates settings/plugins/bank/saves for a run |

## How the 0.66.7 merge was resolved

Upstream's three UI commits (`4b03a783` ribbon picks surviving a rebuild, `f3432168` footer sentence gone,
`e9029be6` Clear on the options row and Level's Max) auto-merged except three hunks in
`gui/views/pokemon.py`, resolved keeping the fork:

- the level row keeps our **蛋生** cell **and** gains upstream's **Max** pill;
- `_show` draws `self._offered(ribbons, built, picks)`, so the random marks keep our one-of/egg rules on
  top of upstream's pre-build preview and picks;
- `_offered` reads "chosen" through upstream's `_on(ribbon, built, picks)` (worn or picked);
- `egg_changed` now also calls `_forget_random_picks()`, which strips random-mark ids from
  `options["ribbons"]`, or upstream's re-apply would put a mark back on an egg build.

## How the 0.66.11 merge was resolved

`v0.66.8` to `v0.66.11` brought the Dynamax Adventure seed search by type, the Size **Max** pill, the
update that keeps the player's files beside the app, the Max Raid host's ServerVersion slots, the
S32/C3/C6 firmware on both USB sockets (radio 1.12.0) and the Wayland fallback. Two files conflicted:

- `gui/views/pokemon.py` — upstream's Size `Max` pill against our row's own **最小/最大** pills: ours
  kept, and upstream's `_max_number` helper dropped with the hunk that used it;
- `tests/test_gui_views.py` — the gift picker's thread stub: upstream's per-module patch kept, with
  `**_` so a `name=` keyword is tolerated.

`pokeldn/app/update.py` rewrote the update in place and auto-merged with our `github_mirror.apply(url)`
line still in `_open`; `strings.en.toml` merged both sides and was regenerated; `lair_seed.py` and the
new `lair.type_score` search came in whole. The fork's raid form now also hides friendship, markings
and ribbons for a raid build, and the seed card gained its random-seed button.

## How the 0.69.1 merge was resolved

`git merge -X ours v0.69.1` after committing the fork's work (`bb94e377`): conflicts keep our side,
and the merged tree was checked for hunks the automatic resolution left inconsistent. Three had to
be re-applied by hand:

- `pokeldn/receiver_gift.py` → **`pokeldn/for_receiver.py`** (upstream's rename and rewrite). The fork's
  `--gift-max` / `--gift-item` flags were re-applied onto upstream's file: the two arguments in
  `add_arguments`, `setup` passing `maxed`/`item`, and `maker(..., maxed, item)` passing them to
  `gift_event`. Upstream's new `add_owns_argument`/`owns`/`OWN` stay.
- `pokeldn/app/settings.py`: upstream's new `receiver_owns: bool = False` (Settings, Give traded
  Pokemon to the receiver's trainer) was dropped beside our `per_game_trainer = True`; re-added.
- `pokeldn/app/command.py`: `RECEIVER_OWNS = "--receiver-owns"` and the `owns` block in `_args` were
  dropped beside our `--gift-max`/`--gift-item` block; re-added.

Upstream's 0.67–0.69 features (one original trainer for a trade queue, Settings-only ownership,
GBA/Emerald/GameCube gift presets, compressed firmware writes, trimmed desktop bundles) are in. The
version is `0.69.1` (`pokeldn/__init__.py`), the Android display `0.69.1-zh`.

## Pulling the next official release

1. `git fetch mirror --tags` (or the current accelerator mirror) and note the new tag, e.g. `v0.67.0`.
2. `git worktree add -b gee-<ver> ..\FrozenGEE-pokeldn-<ver> v<ver>`; bring the fork's files over from
   the previous fork tree (this repository), never by copying the whole tree blindly.
3. For each upstream file we touch, prefer `git diff v<old> v<new> -- <file> | git apply` on our tree when
   the hunk is outside our changes; hand-merge only the files listed below. `git merge-file` with CRLF
   normalised helps for `gui/views/pokemon.py` and `pokeldn/app/settings.py`.
4. `pokeldn_mod/` is **not tracked by upstream's `.gitignore`** (`/*/` ignores every top-level folder), so
   copy it by hand and `git add -f pokeldn_mod` before committing.
5. Copy `tests/mod/` from the previous fork, rerun `scripts/extract_strings.py`, then the full suite, then
   launch the app, then build the APK (see [android build](../../docs/android.md)).

## Files we change, and what to check when upstream touches them

| file | fork change | when merging upstream, check |
|---|---|---|
| `pokeldn_mod/**` | the whole fork package: WebDAV, GitHub accelerator, navigation, bundled Chinese packs, raid galleries, `ev_sets` | new folder — copy over; `git add -f` |
| `gui/main.py` | `bundled.ensure()`, `raid_gallery.ensure()`, `icons_bundle.ensure()` (in a background thread), `github_mirror.select()` before the first window; `mod_navigation.visible(PAGES, app.settings.hidden_pages)` in the rail, shortcuts and the first `navigate` | upstream reworks the rail/page switching often — re-apply the three seams around their new code |
| `gui/views/settings.py` | `from pokeldn_mod.settings_ext import controls` in `render()`; `*_fork_controls(self)` before the Bug reports card | the card list and `render()` change often; keep the splice |
| `gui/views/games.py` | `EventRaidPicker` for a `raids` field; `field.events or field.raids`; `settings.adopt(found)` after a trade | the picker choice and the `adopt` call are the two hunks |
| `gui/views/event_gifts.py` | the **一键拉满** switch, `_request`/`_made`/`_remake`, the result card's **已拉满** badge, `OFFERS_MAX` | the picker's own class; keep the switch before `count` and the `SERVICE.gift_event(..., maxed=)` call |
| `gui/views/event_raids.py` | `OFFERS_MAX = False` on the raid picker | one class attribute |
| `pokeldn/pokemon.py` | `gift_event(..., maxed=)` sends `"max"`; `raid_events`, `raid_event`, `can_egg` | service wrapper only |
| `pokeldn/for_receiver.py` | `--gift-max`/`--gift-item` on every gift host, `maker(..., maxed=, item=)` | the trade-time remake must finish the copy too |
| `pokeldn/app/command.py` | `GIFT_MAX` after the cards when a chosen gift says `maxed` | one hunk in `_args` |
| `gui/views/searchbox.py` | the search-first choice box (species, held items, reward items) | new file, copy over |
| `gui/views/pokemon.py` | the build form (below) — our biggest divergence, ~300 lines; a raid build (`raid=True`, both extreme and Tera) hides friendship, markings and ribbons and strips them from the options; `NamePicker` gains `typeahead` | merge hunk by hunk: `0攻/0速`, egg switch, friendship default, effort **Clear**/**Template**, `RibbonPanel._offered/egg_changed/_forget_random_picks`; upstream's ribbon picks, Level **Max**, header **Clear** and the Size **Max** pill live in the same file (Size keeps our 最小/最大) |
| `gui/views/raid_seed.py` | the seed card's random-seed button (`_roll`) and a search-first Species box when no event narrows it | upstream rewrites this card often; keep `_roll`, `found_species` and the `found_species.dropdown.value` filter reads |
| `pokeldn/app/settings.py` | `webdav_url`, `webdav_user`, `bundled_zh_seeded`, `github_mirror`, `hidden_pages`, `default_markings`, `custom_markings`, `gift_maxed`; `retry_trades=True`, `per_game_trainer=True`; `adopt(message)` | keep the fields and the two defaults; `adopt` compares the previous OT/TID/SID |
| `pokeldn/app/update.py` | `github_mirror.apply(url)` in `_open` | one line, re-apply wherever `_open` moved |
| `pokeldn/app/plugin_sources.py` | `ZH_SOURCE`/`ZH_NAME` built in; `followed()` returns `[BUILT_IN, ZH_SOURCE, ...]`; `_write`/`remove` skip both | the source list logic |
| `pokeldn/app/catalog.py` | `Field.raids`, the `event-raid` activity, `with_raid(SV, ...)` and its simulated raid | keep the SV activity and the ordering test |
| `pokeldn/pokemon.py` | `Service.raid_events`, `raid_event`, `can_egg` (and the `can_egg` request) | service wrapper only |
| `pokeldn/app/created.py` | favourites and the created-Pokemon history | new file, copy over |
| `gui/views/bank.py` | **收藏** and **交换历史** views, the star on bank tiles | bank is heavily rewritten by upstream; port the views onto their new listing code |
| `gui/views/event_raids.py` | the **活动坑宝可梦** card | new file |
| `services/pkhex/Program.cs` | `WearAll` (all legal ribbons/marks, none on a legendary or mythical), `LegendarySpecies`, `RibbonList`'s `random_mark` flag, `Options`' `name_en`/`form_en`, `can_egg`, `Wish.Egg` + the Egg encounter filter, `sv_raid_events`/`sv_raid_event`, `Finish` (the one-click max, `gift_event`'s `"max"` and the raid copy), PP-Ups cleanup on emptied slots | the file is upstream's biggest; take their diff first, then re-apply our hunks: dispatch table, `Make`, `Options`, `RibbonList`, `Wish`, `Finish` |
| `pokeldn/app/data/strings.en.toml` | regenerated with `scripts/extract_strings.py` (our `tr()` keys) | regenerate, never hand-edit |
| `tests/mod/**` | tests for every `pokeldn_mod` feature (WebDAV round trip, accelerator, navigation, packs, raids, `ev_sets`) | copy from the previous fork and fix counts (cards 3, `followed()` includes `ZH_SOURCE`) |
| `tests/test_created.py`, `tests/test_gui_*`, `tests/test_plugins.py`, `tests/test_pokemon_service.py` | expectations that follow our behaviour | the four known edits: `event-raid` activity order, `per_game_trainer=False` in the trainer test, `followed() == [BUILT_IN, ZH_SOURCE]`, marks allowed in the ribbon legal test |

## The fork features, and where each one lives

| feature | entry points |
|---|---|
| 简繁语言包内置、默认简体中文 | `pokeldn_mod/bundled.py`, `pokeldn_mod/bundled/community-zh-hans|hant/`, `gui/main.py` |
| WebDAV 云备份（本地↔云端，密码只在本次会话） | `pokeldn_mod/webdav.py`, `pokeldn_mod/settings_ext.py`, `pokeldn/app/settings.py`, `docs/mod/webdav.md` |
| GitHub 加速源 | `pokeldn_mod/github_mirror.py`, `github_ext.py`, `pokeldn/app/update.py`, `settings.github_mirror` |
| 设置里的 ID 自动改成手里的训练家 | `pokeldn/app/settings.py` `adopt()`, `gui/views/games.py` |
| 部分设置默认开启（每个游戏不同训练家、重试失败交换） | `pokeldn/app/settings.py` |
| 可选隐藏底栏/侧边栏（银行/GTS/控制/文档） | `pokeldn_mod/navigation.py`, `navigation_ext.py`, `settings.hidden_pages`, `gui/main.py` |
| 收藏与交换历史 | `pokeldn/app/created.py`, `gui/views/bank.py` |
| 缎带只显示当前游戏本身拥有的（`GameRibbons`）；默认戴全部合法的；随机之证默认不选、蛋生时不显示、只能选一个；点选的缎带在重新生成后保留（0.66.7） | `services/pkhex/Program.cs` `GameRibbons`/`WearAll`/`RibbonList`, `gui/views/pokemon.py` `RibbonPanel` (`_offered`, `_forget_random_picks`), `PokemonPicker._build` 的 `ribbons` 重戴 |
| 朱紫活动坑宝可梦 | `pokeldn/app/catalog.py`, `pokeldn/pokemon.py`, `services/pkhex` `sv_raid_*`, `gui/views/event_raids.py`, `gui/views/games.py`, `pokeldn_mod/raid_gallery.py`, `docs/event_raids.md` |
| 个体值 **0攻 / 0速 / 6V** 一键（Max 改叫 6V） | `gui/views/pokemon.py` `_zero_iv`, `_max_pill`, `_stats` |
| **蛋生** 开关（没有蛋的游戏/物种不显示） | `gui/views/pokemon.py` `_egg`, `_probe_egg`, `_set_egg`; `services/pkhex` `can_egg`, `Wish.Egg` |
| 友好度 / 尺寸的 **最小 / 最大** 按钮（0 / 255） | `gui/views/pokemon.py` `_min_pill`, `_max_pill`, `_min`, `_max` |
| 友好度默认 255、剑&盾极巨化等级默认 10 | `gui/views/pokemon.py` `OfferOptions._form`（`defaults_applied`） |
| 努力值 **清除** + **模板**（Smogon 配点） | `gui/views/pokemon.py` `_min/_min_pill/_auto/_suggestions/_apply_spread`; `pokeldn_mod/ev_sets.py`; `services/pkhex` `Options` 的 `name_en`/`form_en` |
| 标记（Markings）行、全蓝/全红/清除、设置里的默认标记（含自定义） | `gui/views/pokemon.py` `_markings`; `pokeldn_mod/markings_ext.py`; `services/pkhex` `Wish.Markings`; `settings.default_markings`/`custom_markings` |
| 搜索优先下拉（种类/携带道具/活动坑奖励）：点击不展开、输入才出现，全角折叠匹配（pp → ＰＰ提升剂）；个体值 `清除` 回到 `-` | `gui/views/searchbox.py`, `gui/views/pokemon.py`, `gui/views/rewards.py` |
| 神兽/幻兽不再自动戴全部缎带 | `services/pkhex` `WearAll`/`LegendarySpecies` |
| **6V 只在合法时生效**：无法 6V 的神兽/幻兽（固定个体）按钮不改数值并提示 | `services/pkhex` `can_six`, `pokeldn/pokemon.py` `can_six`, `gui/views/pokemon.py` `_six` |
| **团体战宝可梦不带**友好度、标记、缎带、蛋生（极巨团体战与太晶团体战相同，等级默认 100） | `gui/views/pokemon.py` `PokemonPicker(raid=True)`, `OfferOptions._form`, `RibbonPanel.refresh`, `gui/views/games.py` |
| **小不点之证/巨大之证随体型互斥**：0 只戴小不点、255 只戴巨大、其他体型都不戴；点证书会把体型写成 0/255，改体型会去掉不匹配的证书 | `services/pkhex` `WearAll`/`ScaleOf`, `gui/views/pokemon.py` `SIZE_RIBBONS`, `OfferOptions._size_marks`/`set_size`, `RibbonPanel._pick`/`_flip` |
| 非法宝可梦的**固定身份**：恒启用（无开关）；非法构建改用 POKELDN、全 5 ID（GBA 55555/55555，其他显示 055555）、英文、标记全红；努力值可到 255（红框提示，PKHeX 判非法） | `pokeldn/app/settings.py` `fixed_illegal`/`fixed_trainer`, `gui/views/pokemon.py` `_build` 的重试/`_fixed_options`/`_stats`/`problem`, `services/pkhex` `Wish.From` |
| 缎带面板**不显示 PKHeX 不接受的缎带**（允许非合法也只放宽本身非法的记录）；选中一个后，与它互斥/不合法的会隐藏；头部 **全部/清除** 始终保留：全部戴上 PKHeX 允许的缎带，清除摘下全部已戴的（含遭遇自带的固定缎带）；报错时列表与按钮不消失，原因单独显示在上方，摘缎带永远允许保存 | `services/pkhex` `RibbonList`, `gui/views/pokemon.py` `RibbonPanel._apply/_wear_all/_clear_all`, `_load` 的预览带 picks |
| 团体战种子卡的 **随机种子**按钮：只接受能生成真实宝可梦的种子，否则重抽并提示 | `gui/views/raid_seed.py` `_roll` |
| 太晶团体战 NPC 伙伴的**快捷组合**胶囊：一键切到六星进度并选好一对伙伴 | `gui/views/raid_partners.py` `QUICK_PAIRS`/`_quick_pills`/`_quick` |
| 剑盾 **极巨大冒险种子按属性排名**（上游 0.66.8，整段合入）；太晶团体战「查找团体战」的 **种类** 框在没有活动时改为搜索优先 | `gui/views/lair_seed.py` 的 `type_pick`/`rank`/`_find_type`, `pokeldn/swsh/lair.py`; `gui/views/raid_seed.py` 的 `found_species` |
| 神秘礼物 **一键拉满**（满级、PP、TR、友好度、回忆招式、缎带，PKHeX 拒绝的项跳过；交易时为接收存档重新制作的副本同样拉满） | `gui/views/event_gifts.py`; `services/pkhex` `Finish`; `pokeldn/pokemon.py` `gift_event(maxed=)`; `pokeldn/for_receiver.py` `--gift-max`; `pokeldn/app/command.py`; `settings.gift_maxed` |
| 神秘礼物 **携带道具** 框：默认任意、输入才列出（全部精灵球、PP 极限药剂、全部薄荷、金/银色王冠、六种清努力树果、新鲜开始糯米糍、巨大金珠），之后生成的礼物都带上它；已加入队列的会重做，交易时给接收存档重制的副本也带（`--gift-item`） | `gui/views/event_gifts.py` `ITEM_IDS`/`_items`/`_set_item`; `services/pkhex` `GiftEvent` 的 `item`; `pokeldn/pokemon.py` `gift_event(item=)`; `pokeldn/for_receiver.py` `--gift-item`; `pokeldn/app/command.py` `GIFT_ITEM` |
| 构建表单的 **特性** 只列该宝可梦/形态**合法拥有**的特性（即使开了允许非合法，也不列全部特性） | `services/pkhex` `Options` 的 `abilities`（逐项试建证明合法） |
| 安卓端 **会话停止**可靠性：中断可能落在收尾里导致会话永远显示运行中、启动按钮失效；运行器改为从线程侧补报退出，停止中的再次启动会给出提示 | `pokeldn/app/runner.py` `InProcess._ended`/`_settle`; `gui/views/games.py` `_exited`/`_start` |
| **宝可梦/道具/球/缎带图标内置**（普通+异色、各形态；首次启动后台解包到缓存，玩家已有文件不覆盖） | `pokeldn_mod/icons_bundle.py`, `pokeldn_mod/bundled/icons.zip`, `gui/main.py` |

## Known traps

- **`theme.fill()` changed in 0.66** (it now fills a lazy dropdown, returns `None`). The fork's cards use a
  local `_full()` in `pokeldn_mod/settings_ext.py`; a bad call renders a grey Flet error box.
- `DynamicDependency`'s third argument is an **assembly name** (`"PKHeX.Core"`), or trim/AOT warns IL2035.
- The mobile build is NativeAOT/trimmed: reflection needs the dependencies declared (`RaidTable`).
- The bundled packs are `pokeldn-zh-hans` **1.0.8** plus a `# --- fork additions` section (keys
  1.0.8 does not translate or this fork adds). After updating the pack, re-check every `tr()` key
  against it; a missing key falls back to the inline English (build form labels such as 尺寸 and 招式
  showed English before 1.0.7).
- `pokeldn_mod/` and the fork's docs are invisible to `git status` without `-f` because of `/*/`.
