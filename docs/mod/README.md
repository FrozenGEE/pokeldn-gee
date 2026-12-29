---
title: This fork's additions
nav_order: 90
---
# This fork's additions

Features that cannot be plugins live here, in `pokeldn_mod/`, with a small seam in the official file
that shows them. The official packages keep their own behaviour when a seam is removed.

[upstream.md](upstream.md) records the official baseline (`v0.66.3`), every file this fork changes and the
recipe for comparing against the next release.

## Seams

| official file | this fork adds | what it is |
|---|---|---|
| `gui/views/settings.py` | `from pokeldn_mod.settings_ext import controls` in `render()`, and `*_fork_controls(self)` after the local backup card | three Settings cards, each a `(search text, control)` pair |
| `gui/main.py` | `bundled.ensure()`, `github_mirror.select()` before the first window; `mod_navigation.visible()` in the rail, shortcuts and the first page | the bundled pack, the accelerator, the hidden pages |
| `pokeldn/app/settings.py` | `webdav_url`, `webdav_user`, `bundled_zh_seeded`, `github_mirror`, `hidden_pages` | empty defaults |
| `pokeldn/app/update.py` | `github_mirror.apply(url)` in `_open` | updates, plugins and sprites use the picked mirror |
| `pokeldn/app/plugin_sources.py` | `ZH_SOURCE` in `followed()` | the Chinese pack's source is built in and cannot be removed |
| `gui/views/pokemon.py` | `from pokeldn_mod import ev_sets`, and `_auto` behind the effort line's **Template** pill | the published spreads Template offers |
| `services/pkhex/Program.cs` | `name_en` and `form_en` in `options`; `sv_raid_events` and `sv_raid_event` | the English spellings the sets are keyed by, and PKHeX's event raid tables |
| `gui/main.py` | `raid_gallery.ensure()` after `bundled.ensure()` | the bundled raid event galleries |
| `pokeldn/app/catalog.py` | `with_raid(SV, ...)` and the `raids` field flag | the Event Raids tool |
| `gui/views/games.py` | `EventRaidPicker` for a `raids` field | the Event Raids card |
| `gui/views/event_gifts.py` | the **一键拉满** switch and `_remake` | Mystery Gift - Simulated copies finished for battle |
| `pokeldn/receiver_gift.py`, `pokeldn/app/command.py` | `--gift-max` and `GIFT_MAX` | the copy remade during a trade is finished too |
| `scripts/pack_app.py` | `pokeldn_mod/` in `runtime_files()` | the module and its bundled pack in a built app |

## What is here

| module | feature |
|---|---|
| `pokeldn_mod/settings_ext.py` | Settings, **WebDAV cloud backup** card |
| `pokeldn_mod/webdav.py` | PROPFIND / PUT / GET transport for one `pokeldn-backup.zip` |
| `pokeldn_mod/github_ext.py` | Settings, **GitHub accelerator** card |
| `pokeldn_mod/github_mirror.py` | the mirror list, URL rewrite and latency probe |
| `pokeldn_mod/proxy_ext.py` | Settings, **Network proxy** card |
| `pokeldn_mod/proxy.py` | the proxy address, its urllib handlers and the SOCKS5 tunnel |
| `pokeldn_mod/navigation_ext.py` | Settings, **Navigation bar** card |
| `pokeldn_mod/navigation.py` | which pages the rail and tab bar show |
| `pokeldn_mod/ev_sets.py` | the competitive spreads behind the build form's **Template** |
| `pokeldn_mod/raid_gallery.py` | the bundled EventsGallery copies, unpacked on the first launch |
| `pokeldn_mod/icons_bundle.py` | every Pokemon, item, ball and ribbon icon, unpacked into the sprite cache on the first launch |
| `pokeldn_mod/bundled/icons.zip` | the icons themselves: 1,541 normal and 1,540 shiny sprites, 2,258 item icons, 69 ribbons (19.7 MB) |
| `gui/views/event_raids.py` | the **Event Raids** card (Scarlet/Violet) |
| `pokeldn_mod/bundled.py` | seeds the bundled pack and its source, selects it once |
| `pokeldn_mod/bundled/community-zh-hans/` | the Simplified Chinese pack (MIT, `ZsyzLahz/pokeldn-zh-hans` 1.0.8, plus this fork's own keys appended) |
| `pokeldn_mod/bundled/community-zh-hant/` | the Traditional Chinese pack (MIT, `ZsyzLahz/pokeldn-zh-hans` 1.0.8 繁體 edition; **Settings -> App language -> 繁體中文**) |
| `pokeldn_mod/bundled/pokeldn-source.json` | the pack's source listing, cached for offline Browse |

## Rules

- The archive is always `pokeldn.app.backup.create`'s. The cloud holds exactly what the local
  **Back up** makes; console keys and plugin code are never in it (issue #55).
- Restoring uses `pokeldn.app.backup.restore`, so the safety copy and the next-launch settings
  staging are the official ones.
- The WebDAV address and account **are** settings, saved when a field loses focus and by every
  button. A restore replaces them with the backup's, because `settings.json` is restored too.
- The WebDAV password is never written in plaintext: it is AES-256-GCM encrypted under a random salt
  and nonce with a master key in the data folder (`webdav_secret.py`), and `settings.json` holds only
  the `v1:salt:nonce:cipher` string (`webdav_secret`). Wrong user or machine decrypts to nothing.
- The transport uses HTTPS; plain HTTP is accepted only for `127.0.0.1`, `localhost` and `::1`.
- The Chinese packs are data only and are copied into the plugins folder on launch. A newer copy
  the player installed is kept. The first launch turns Simplified Chinese on and selects it;
  choosing English later is not undone (`bundled_zh_seeded`). Traditional Chinese is installed,
  listed under **App language**, and left unselected.
- Upstream 1.0.8 does not translate everything 0.66.x–0.69.1 and this fork use (the `mod.*`,
  `event_raids.*` and favourites/created keys, plus new app strings such as `pokemon.moves`,
  `pokemon.size`, `settings.receiver_owns` and the `boards.flash_*`/`games.ldnrs_*` keys of 0.69.1).
  Those run through `scripts`-style merging: the upstream file is kept verbatim and a
  `# --- fork additions` / `# --- 0.69.1` section appends the missing keys, taken from 1.0.6.1,
  0.69.1's English template or translated here. The tool help of `--receiver-owns` and the gift
  flags (`--gift-event`/`--gift-max`/`--gift-item`) is added per tool too.
  Re-run that merge after every pack update, and check `tr()` keys against the pack (no fallbacks):
  `python scripts/check_language_pack.py pokeldn_mod/bundled/community-zh-hans` reports 0 missing
  strings.
- A GitHub mirror is a third-party service: it sees the address and can alter what it returns.
  Direct is the default, and the card says so.
- The network proxy is one address, `http://`, `https://`, `socks5://` or `socks5h://host:port`
  (a bare `host:port` reads as HTTP), saved as `network_proxy` when the field is left; empty is a
  direct connection. It carries every download the app makes — update checks, GitHub downloads,
  plugin sources, sprites and icons (`pokeldn.app.update._open`), the accelerator probe and the
  WebDAV backup — because each of those openers adds `proxy.opener()`'s handlers, and
  `proxy.install()` also sets urllib's global opener. HTTP and HTTPS go through `ProxyHandler`;
  SOCKS5 has no such handler, so `proxy.py` opens the tunnel itself (no authentication) and TLS
  wraps the tunnelled socket. A bad address is refused with red text and changes nothing; a
  password in the address is refused outright rather than written to `settings.json`.
- The ribbon list offers only the ribbons the **game itself gives** (`GameRibbons` in
  `services/pkhex/Program.cs`): a transferred record can legally carry another game's ribbons — a
  Sword/Shield Pokémon with 帕底亚冠军奖章, a Scarlet/Violet one with 伽勒尔冠军奖章 — and those are
  neither shown nor worn. FireRed/LeafGreen get the Gen 3 contest and champion ribbons, Sword/Shield
  the five Galar ribbons, BDSP the Sinnoh and Super Contest ribbons, Legends Arceus the Hisui ribbon,
  Scarlet/Violet the Paldea ribbons and wild marks, Let's Go and Z-A none. **Sword/Shield's wild marks
  are left out on purpose**: PKHeX accepts them on a SwSh record, but they reach that game through
  HOME, and pokeldn trades straight to the console.
- The **Mystery Gift card's Held item box** gives every gift it makes a held item in place of the one its
  card gives: every ball, PP Max, every mint, Bottle Cap and Gold Bottle Cap, the six effort berries,
  Fresh-Start Mochi and Big Nugget. It lists nothing until a word is typed, starts as Any (the card's
  own item), and a queued gift is made again with the item picked. A card remade for the receiving
  console carries it too (`--gift-item`). The **ability list** holds only what the species and form can
  legally have, with Allow non-legal on or off.
- The ribbon list shows only what PKHeX accepts on the record: a ribbon it refuses is not listed, even
  under **Allow non-legal** (that setting only widens a record that is itself illegal). Picking one
  re-reads the list with the picks in the throwaway build, so a mark or ribbon a pick excludes
  disappears. The header's **全部 / All** pill wears every legal ribbon and **清除 / Clear** takes
  every removable one off, on the next build or on the built record in one step.
- **Stopping a session on Android** raises the interrupt in the run's own thread (the phone starts no
  second Python). That interrupt can land in the run's cleanup, leaving the session reported as running
  with no Start ever coming back; the runner now reports the exit from the thread it can read, and a
  Start pressed while the last run is still stopping says so instead of doing nothing.
- **The built-in update channel** is the fork owner's OpenList folder:
  `http://8.138.185.87:5244/d/qiniuyun/pokeldn/latest.json` (`POKELDN_UPDATE_URL` overrides it; the
  七牛云 mount, whose storage allows `.apk` downloads), a
  GitHub-shaped manifest written by `scripts/make_update_manifest.py` beside `SHA256SUMS` and the
  archives. Its host may be plain HTTP; only hosts the source named are let through. OpenList
  answers a `/d/` link that carries no sign with 401, so the check -- and every download the
  manifest names -- falls back to that OpenList's `/api/fs/get`, which hands a guest it lets read
  the file's own signed address. **Check now** is the fork's direct download: a newer version is
  fetched at once instead of in a dialog -- a computer installs it in place and restarts (checking
  `SHA256SUMS`), a phone opens the browser on the Android file the manifest names and installs it by
  hand, since Android cannot swap its own APK. Release files name their OS and architecture,
  GitHub-release style: the app looks for `pokeldn-android-arm64.apk` (the phone build is arm64-v8a
  only), then the older arch-less `pokeldn-android.apk`, then the same bytes as `.xapk` (the clouds'
  `.apk`/`.ipa` download block leaves `.xapk` alone; the player renames it back), then
  `pokeldn-android.zip`. Each platform takes its own asset from the same manifest.
- **Release channels and upload names**: a file uploaded to the 123 cloud drive (123网盘) names its
  platform, architecture, version and fork suffix: `pokeldn-<platform>-<arch>-<version>-gee.<ext>`,
  e.g. `pokeldn-windows-x64-0.83.0-gee.zip` or `pokeldn-android-arm64-0.83.0-gee.xapk`. A build that
  is not final adds the three characters `测试版` to the name
  (`pokeldn-windows-x64-0.83.0-gee-测试版.zip`). OpenList is the **formal release channel**: the
  `latest.json`, `SHA256SUMS` and GitHub-release-style asset names above carry no `测试版` marker,
  and anything uploaded there counts as a published release. The 123 cloud drive keeps **only the
  newest build**: once a new version is uploaded, delete the older dated packages (and any fixed-name
  leftovers) from its release folder. OpenList keeps its fixed asset names as originally set up --
  they are overwritten in place on each release, never renamed or versioned.
- **Allow non-legal** is on by default, and an illegal build never keeps the player's own ID: it is
  remade as POKELDN with IDs of all fives (55555/55555 on GBA, 055555 elsewhere) in English, its
  summary markings all red, and an effort value may run to the record's 255 past the 252/510
  rules -- red in the form, and PKHeX marks the build (Settings' *Illegal builds use POKELDN*).
- The **size marks** follow the scale and exclude each other: a build at size 0 wears only
  **小不点之证**, at 255 only **巨大之证**, and at any other size neither (`WearAll` and the form's
  `_size_marks`). Tapping one in the ribbon panel writes 0 or 255 into the size box and drops the
  other; changing the size drops a mark that no longer matches, so a build never carries the illegal
  one.
- The **Markings** (标记) row under the effort values writes the summary shapes: four shapes
  (circle, triangle, square, heart) marked or not in FireRed/LeafGreen and Ruby/Sapphire/Emerald,
  and six (adding star and diamond) from Sword/Shield on, where a tap cycles unmarked → blue → pink.
  `options` says which (`mode`, `count`), `make` takes `markings`, and `Describe` reads them back.
  The row's **预设 / 全蓝 / 全红 / 清除** pills set every shape at once (older games offer 全部标记
  instead): **预设** applies Settings' preset as it stands, and Settings' **Default markings** card
  (`pokeldn_mod/markings_ext.py`, `settings.default_markings` 0/1/2/3 with `custom_markings`) is also
  what a fresh build starts with; a file or an import keeps its own.
- **Max out** (一键拉满) on Mystery Gift - Simulated finishes each queued copy for battle: level 100,
  the three PP Ups and full PP, every Technical Record the species may hold, friendship 255 (the
  card's own trainer friendship is fixed, so a received Pokemon gets its handler's), the move
  reminder's four level-up moves, and every ribbon and mark the game gives (`Finish` in
  `services/pkhex/Program.cs`). Each step runs on a copy and is kept only while PKHeX accepts it, so
  a card that pins a value keeps it — a gift's relearn moves are its card's, and a game without PP
  Ups (Legends Arceus) simply has none to set. The switch is remembered (`settings.gift_maxed`), and
  flipping it remakes what is queued. A gift the trade remakes for the console's save is finished the
  same way (`--gift-max`). The Event Raids card always finishes its copies; its **Max out** switch
  adds level 100 on top (the catch otherwise keeps the raid's level, `sv_raid_event`'s `maxed`), and
  its **Show more** lists every match at once.
- **蛋生 takes no random mark** (先天证章): with Egg on, the ribbon panel hides the one-of random
  marks (weather, time, personality: `random_mark`) and All leaves them off, and switching Egg on
  strips a random mark already picked or worn. The size marks stay — a hatch earns Jumbo or Mini from
  its scale — and so do the earned marks and ribbons. `WearAll` adds no random mark to any build, egg
  or not.
- **Template** (模板) on the effort line opens the spreads pkmn/smogon publishes (data.pkmn.cc,
  reached through the proxy above), one file per generation: Scarlet/Violet `gen9`, Sword/Shield
  `gen8`, BDSP `gen8bdspou`, FireRed/LeafGreen and Ruby/Sapphire/Emerald `gen3`. The file is cached
  under the app's data folder and refreshed when it is a month old; an offline refresh keeps the old
  file. Let's Go, Legends Arceus and Z-A have no competitive sets and keep the local rule, as does a
  species the files do not list. A click writes the set's nature and effort values into the form —
  never its item or moves, which the game at hand may not have — and PKHeX still checks the build.
  The lookup uses the English species and form names the helper returns (`name_en`, `form_en`), and
  the item and ability are shown in the record's own language (`en` on the option lists). Set names
  are translated word by word where known, left as published otherwise.
- The build form's **species and held item** boxes, a raid's **reward items**, the Tera raid finder's
  **Species** filter (when no event narrows it), event gifts' species/items and a tool field's
  species/item are search-first (`gui/views/searchbox.py`): a tap lists nothing, typing puts the
  matches under the field, and clearing the text closes them. That keeps a game's thousand species and
  items off the phone until they are asked for (a full menu was what made those forms lag). Matching
  folds character width, so `pp` finds PKHeX's full-width `ＰＰ提升剂` and `ＰＰ极限提升剂`. Those
  call sites pass `typeahead=True` to `NamePicker`; every other picker keeps its normal menu.
- A **raid build** (极巨团体战 and 太晶团体战, `PokemonPicker(raid=True)`) is made for the battle
  alone: no Egg, no friendship, no markings and no ribbons — the form hides them, the ribbons panel
  never loads, and values kept from a record shown before are stripped before the build. Our Pokemon
  starts at level 100 (a Max Raid's Boss keeps its own level).
- The Tera raid **NPC partners** card offers the pairs raiders team up (Arcanine+Staraptor,
  Arcanine+Gardevoir, Staraptor+Gardevoir, Tauros+Arcanine, Arcanine+Bellibolt, Arboliva+Bellibolt,
  Arboliva+Arcanine) as pills: a press moves the partners' progress to six stars and seats both.
- The raid seed card's **shuffle** button rolls a random seed and keeps it only when the context turns
  it into a raid with a Pokemon the tables name (`raid_seed.RaidSeedPicker._roll`), so the card under
  it always shows a boss; a context that cannot spawn one (an event with no den at this progress)
  says why instead.
- **6V is only set where a legal build has it** (`can_six` in `services/pkhex/Program.cs`): the
  build form's 6V pill probes that species and form first, and a legendary or mythical whose card
  fixes its IVs (Jirachi, Celebi, Victini, Genesect, Magearna under Scarlet/Violet, for one) keeps
  its boxes and the form says why instead of making an impossible build.
- **Legendary and mythical Pokemon get no automatic ribbons** (`LegendarySpecies` in
  `services/pkhex/Program.cs`): `WearAll` leaves a record of one as it is instead of wearing every
  ribbon PKHeX would accept. An event card's own ribbons stay; the ribbons panel still takes a pick.
- **Sprites and icons are built in** (`icons_bundle.py`, `bundled/icons.zip`): the files PokeAPI's
  sprite repository serves — every species (normal and shiny, forms included), held item, ball,
  generation IX and III ribbon — are unpacked into the app's own sprite cache on the first launch,
  in a background thread, so a list draws at once and offline. A file the player's cache already
  holds is never replaced, and Settings' **Pokemon sprites** switch still governs anything the
  archive lacks. The cache layout is `pokeldn.app.sprites`' own (`sprites/normal/<id>.png`,
  `sprites/shiny/<id>.png`, `sprites/items/normal/<slug>.png`, `sprites/ribbons/normal/<slug>.png`,
  `sprites/ribbons-g3/normal/<slug>.png`), so no code had to change to read them. To refresh it,
  gather the icons the PKHeX service names (`options`' `held`/`balls` and `names`' `icon` fields,
  `sprite_forms.FORM_SPRITES` for the ids) from
  `https://raw.githubusercontent.com/PokeAPI/sprites/master/sprites/` and replace the archive; a
  newer archive needs a new `MARKER` name in `icons_bundle.py` so the unpack runs again.
- The two raid event galleries (Scarlet/Violet and Sword/Shield) are **built in**: `raid_gallery.py`
  unpacks a 5 MB archive cut to the files the app's readers take into the app's data folder on the
  first launch. A gallery the player downloaded is never touched; **Download** in the card still
  replaces it with a newer one. The archive's commits are recorded in `raid_gallery.COMMITS`.
- **Event Raids** (活动坑宝可梦) under Scarlet/Violet trades Pokemon caught in the game's event Tera Raids:
  PKHeX's `EncounterDist9` and `EncounterMight9` tables, listed by `sv_raid_events` and built by
  `sv_raid_event`. A copy is a legal catch for the trainer from Settings (Poke Ball, the raid's level,
  moves, Tera type and mark), queued like a Mystery Gift and traded by the same host. The list needs
  no download; the gallery above is only for hosting an event raid (docs/event_raids.md).
- The bank's **Edit** dialog searches instead of listing: its four move cells and the held item are
  `SearchBox`es, it edits the six effort values, and every save sends `pp_ups` (all PP Ups, full PP).
  It also takes the games' post-hatch changes — `ability` (Capsule/Patch, Gen 5 on), `nature` (the
  minted one) and `original_nature` (the record's own; refused with a HOME tracker, and when no mint
  was set the minted value follows it), `dynamax_level` (Candy, beside the ability for a `swsh`
  record), `tera` (Shard, beside the ability for an `sv` record; only the override, not the original
  type) and `hyper_training` (Bottle Cap chips, a 31 IV per stat, never lower) — so `check` gained
  those edits too. The minted nature list leaves out the four natures no mint makes unless the record
  holds one. A chosen `prod.keys` is copied into the data folder's `keys/` (`paths.adopt_keys`) and
  the setting follows the copy. The Favorite star is a `secondary_button` in the
  Edit/Duplicate/Export/Remove row (its label turns to Unfavorite), drawn by the fork's own
  `gui/assets/icons/star-filled.svg` (tracked, or `pack_app.runtime_files` leaves it out of the
  bundle). Exchange-history records with a Chinese file name get their species id from the record
  file (`SERVICE.check_bytes`), since the helper's species list is English.
- The WebDAV card's actions read **Local to cloud**, **Cloud to local**, **Save and test**: the
  address and account save themselves when a field loses focus, so the last button is the check.
- Games, Board and Plugins are pinned: an old settings file that hid one still shows it
  (`navigation.PINNED`), and the card offers no switch for them. Settings is always shown. The
  Navigation bar card is only the switches of the hideable pages — Bank, GTS, Control and Docs —
  plus a description naming the pinned ones; there is no Show all button. A change applies on the
  next launch.
- Any new string has an inline English default, so upstream's `strings.en.toml` is not edited. The
  bundled Chinese pack translates the `mod.*` keys.

## Tests

```sh
python -m pytest tests/mod/ -q
```

The tests run a local WebDAV server, do a full `backup.create` → PUT → GET → `backup.restore` round
trip, check that a backup carries neither `*.keys` nor `plugins/` and that `settings.json` has no
password field, and cover the bundled pack, the accelerator and the navigation filter.
