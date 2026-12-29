#!/usr/bin/env python3
"""Host a BDSP Union Room: a console looks for a room before it opens one, and joins ours.

    POKELDN_RADIO=esp32:auto ./.venv/bin/python -u bin/bdsp_host.py \\
        --keys "$HOME/Documents/Switch/23.0.0 keys/prod.keys" --capture scratchpad/bhNN.jsonl

    (them) with the host up: any Pokemon Center -> 2F -> the LEFT attendant -> plain "Oui"

docs/bdsp_session.md, Hosting. Never pass --verbose to a live run; use --capture.
"""
import argparse
import json
import os
import random
import sys
import time

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

import pathlib

from pokeldn.host_support import open_output, write_file
from pokeldn import pokemon as pokemon_service
from pokeldn.ldn import hold_after_trade_over, left_after_trade, time_is_up
from pokeldn.online import session as online
from pokeldn import for_receiver, trade_back
from pokeldn.app import screen
from pokeldn.app import dex_progress
from pokeldn.app import atomic
from pokeldn.app import dex_versions
from pokeldn.bdsp import pokemon, room
from pokeldn.bdsp.host import (APP_VERSION, MAX_PARTICIPANTS, SCENE_UNION_ROOM,
                               SCENE_UNION_ROOM_PASSWORD, Advertisement,
                               HostSession, TradePartner)
from pokeldn.bdsp.session import COMM_ID, PASSPHRASE
from pokeldn.host_support import resolve_keys, needs_root
from pokeldn import launcher
from pokeldn.ldn.transport import HostTransport, find_ap_phy

SHOWN = {"seat", "left", "session_ack", "connection_request", "request_not_ours",
         "connection_acked", "join_request", "join_acked", "mesh_rx", "rx_bad", "their_emote",
         "approach", "approach_result", "talked_to", "their_trainer", "their_poke",
         "their_check_ok", "their_ready_ok", "their_security_state", "trade_complete",
         "their_return_select",
         "leave_request", "disconnection_request", "close", "migration_response"}
# A retail host closes 0.5 s after the console's answer; unanswered, this stops waiting
# (docs/bdsp_session.md, Leaving).
CLOSE_LIMIT = 5.0
# The player has control about 29 s after the sealed trade; never close inside the save and animation
# (docs/bdsp_trade.md, The completed trade).
TRADE_SETTLE = 30.0


def build_parser():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seconds", type=float, default=600.0, help="how long to host")
    launcher.add_hold_after_trade_argument(ap, host=True)
    launcher.add_radio_arguments(ap, capture="every datagram and event, one JSON line each")
    ap.add_argument("--channel", type=int, default=6)
    ap.add_argument("--ldn-protocol", type=int, default=1, choices=(1, 3),
                    help="the LDN protocol the advertisement is encrypted for")
    ap.add_argument("--scene-id", type=lambda s: int(s, 0), default=None,
                    help="default the Union Room's, or the password room's with --password")
    ap.add_argument("--password", default="",
                    help="host the room the player enters with this password, e.g. 00000000")
    ap.add_argument("--app-version", type=int, default=APP_VERSION)
    ap.add_argument("--name", default="POKELDN", help="the player name our side carries")
    ap.add_argument("--language", type=int, default=3, help="3 is French")
    ap.add_argument("--variable-id", type=lambda s: int(s, 0), default=None,
                    help="our Pia variable id; random by default")
    ap.add_argument("--network-id", type=lambda s: int(s, 0), default=None)
    ap.add_argument("--session-param", type=lambda s: int(s, 0), default=None)
    ap.add_argument("--at", default="-10.57,0,6.29,243",
                    help="where our character stands: x,y,z,rot_y (a retail host's own spot)")
    ap.add_argument("--avatar", type=int, default=8)
    ap.add_argument("--state", type=int, default=room.STATE_NONE,
                    help="the OnlineState we report when asked; 4 raises the trade bubble")
    ap.add_argument("--recruiting", type=int, default=0)
    ap.add_argument("--fresh-pid", action="store_true",
                    help="offer it under a new PID and encryption constant, shiny state kept, so a "
                         "save that took it before takes it again")
    ap.add_argument("--offer", metavar="PB8", action="append", default=[],
                    help="the Pokemon we trade: a complete, legal, encrypted 328-byte PB8 whose PID "
                         "the console's save does not already hold; repeatable, one per trade in "
                         "order, the last offered again after the list")
    ap.add_argument("--complete-trade", action="store_true",
                    help="answer the ready-ok, after which the console writes its save")
    ap.add_argument("--trainer", default="POKELDN:41234:23117", metavar="NAME:TID:SID",
                    help="our trade trainer record")
    launcher.add_save_shown_argument(ap)
    ap.add_argument("--save-theirs", default=None, metavar="PREFIX",
                    help="write the Pokemon the console traded in trade N to PREFIX_N.pb8, once "
                         "the trade completes")
    ap.add_argument("--approach-delay", type=float, default=0.0,
                    help="seconds after the player's trade emote before our character approaches (no walk)")
    launcher.add_linux_arguments(ap, host=True)
    online.add_arguments(ap)
    for_receiver.add_arguments(ap, "--offer")
    trade_back.add_arguments(ap)
    ap.add_argument("--trade-dex", action="store_true",
                    help="trade the Brilliant Diamond/Shining Pearl Pokedex in dex order from "
                         "--dex-progress, building each offer as it trades (docs/bdsp_trade.md)")
    ap.add_argument("--dex-item", type=int, default=0,
                    help="held item for every offer; 0 = random (docs/bdsp_trade.md)")
    ap.add_argument("--dex-ball", type=int, default=-1,
                    help="ball for every offer; -1 = random, 0 = the offer's own (docs/bdsp_trade.md)")
    ap.add_argument("--dex-alpha", choices=("random", "yes", "no"), default="random",
                    help="Alpha status for the offers; Legends: Arceus only")
    ap.add_argument("--dex-size", type=int, default=None,
                    help="size for every offer; None = the offer's own (docs/bdsp_trade.md)")
    ap.add_argument("--dex-six", action="store_true",
                    help="six perfect IVs on every offer (docs/bdsp_trade.md)")
    ap.add_argument("--dex-level", type=int, default=0,
                    help="level for every offer; 0 = lowest legal, -1 = the offer's own (docs/bdsp_trade.md)")
    ap.add_argument("--dex-marks", default="random",
                    help="markings for every offer: none, blue, red or 6 comma values (docs/bdsp_trade.md)")
    ap.add_argument("--dex-pokemon-gender", choices=("male", "female", "random"), default="male",
                    help="gender for every offer (docs/bdsp_trade.md)")
    ap.add_argument("--dex-shiny", action="store_true",
                    help="make every offer shiny (docs/bdsp_trade.md)")
    ap.add_argument("--dex-start", type=int, default=1,
                    help="first dex number when no --dex-progress file is recorded yet")
    ap.add_argument("--dex-progress", default=None,
                    help="JSON file recording the exchange progress (docs/bdsp_trade.md)")
    ap.add_argument("--dex-gender-diffs", action="store_true",
                    help="also trade the counterpart gender of Pokemon whose sprites differ")
    ap.add_argument("--dex-multi-form", action="store_true",
                    help="also trade every other obtainable form of each Pokemon")
    ap.add_argument("--dex-single", action="store_true",
                    help="trade only the Pokemon at --dex-start, for a test")
    ap.add_argument("--dex-single-count", type=int, default=0,
                    help="with --dex-single: stop offering after this many trades (0 = repeat forever)")
    ap.add_argument("--dex-ot", default="")
    ap.add_argument("--dex-tid", type=int, default=0)
    ap.add_argument("--dex-sid", type=int, default=0)
    ap.add_argument("--dex-language", type=int, default=2)
    ap.add_argument("--dex-gender", type=int, default=0)
    # The Pokedex exchange's other version: a version-exclusive encounter is built under its ID.
    ap.add_argument("--dex-version", default="", help="PKHeX's name of the played version (BD or SP)")
    ap.add_argument("--dex-alt-version", default="", help="PKHeX's name of the other version")
    ap.add_argument("--dex-alt-ot", default="")
    ap.add_argument("--dex-alt-tid", type=int, default=0)
    ap.add_argument("--dex-alt-sid", type=int, default=0)
    ap.add_argument("--dex-alt-language", type=int, default=2)
    ap.add_argument("--dex-alt-gender", type=int, default=0)
    return ap


_KEEP_GENDER = object()


def build_dex_offers(args):
    """Build BDSP Pokedex-exchange offers in dex order.

    -> (offers, write_progress): `offers` is a list of prepared PB8 files,
       `write_progress(done_trades)` records the exchange progress.
    """
    pokemon_service.SERVICE.allow_illegal = False
    entries = dex_progress.dex_entries(pokemon_service.SERVICE, "bdsp")
    requested_start = max(1, int(args.dex_start or 1))
    progress = args.dex_progress
    saved = {}
    if progress and os.path.exists(progress):
        try:
            with open(progress, encoding="utf-8") as fh:
                saved = json.load(fh)
            if isinstance(saved, dict) and (not saved.get("done") or args.dex_single):
                nxt = int(saved.get("next") or 0)
                if nxt > 0:
                    requested_start = nxt
        except (OSError, ValueError, TypeError):
            pass
    if not isinstance(saved, dict):
        saved = {}
    traded_list = [str(value) for value in (saved.get("traded") or [])]
    traded = set(traded_list)
    ot = args.dex_ot
    if not ot:
        parts = str(args.trainer).rsplit(":", 2)
        ot = parts[0] if len(parts) == 3 else str(args.trainer)
    trainer = {"ot": ot, "tid": args.dex_tid,
               "sid": args.dex_sid, "language": args.dex_language, "gender": args.dex_gender}
    alt_trainer = {"ot": args.dex_alt_ot or trainer["ot"], "tid": args.dex_alt_tid,
                   "sid": args.dex_alt_sid, "language": args.dex_alt_language,
                   "gender": args.dex_alt_gender}
    six_ivs = {"hp": 31, "atk": 31, "def": 31, "spa": 31, "spd": 31, "spe": 31}
    marks = {"none": [0] * 6, "blue": [1] * 6, "red": [2] * 6}.get(args.dex_marks)
    if marks is None and isinstance(args.dex_marks, str):
        try:
            values = [int(v.strip()) for v in args.dex_marks.split(",")]
        except ValueError:
            values = []
        if len(values) == 6 and all(v in (0, 1, 2) for v in values):
            marks = values
    gender = {"male": 0, "female": 1}.get(args.dex_pokemon_gender)
    user_size = int(args.dex_size) if args.dex_size is not None else None

    def carrier_options(form, item, gender_value=_KEEP_GENDER):
        opts = {"form": form, "held_item": item}
        if args.dex_ball in (-1, 0):
            opts["random_ball"] = True
        else:
            opts["ball"] = int(args.dex_ball)
        wanted = gender if gender_value is _KEEP_GENDER else gender_value
        if wanted is not None:
            opts["gender"] = wanted
        if args.dex_six:
            opts["ivs"] = dict(six_ivs)
        if marks is not None:
            opts["markings"] = list(marks)
        if user_size is not None:
            opts["size"] = user_size
        return opts

    def gender_ratio(species, form):
        try:
            return int(pokemon_service.SERVICE.gender_ratio("bdsp", species, form))
        except Exception:
            return 255

    def key_for(species, form, gender_value):
        if gender_value is None or gender_value == 2:
            return f"{species}:{int(form or 0)}:2"
        return f"{species}:{int(form or 0)}:{int(gender_value)}"

    def build_dex_carrier(species, form, gender_value=_KEEP_GENDER):
        item = int(args.dex_item or 0)
        min_level_mode = args.dex_level == -1
        levels = [] if min_level_mode else [int(args.dex_level or 0)]
        if levels and levels[0]:
            levels.append(0)
        # A version-exclusive species is built under the other version's ID (Settings' own when it
        # has one, else a stable one derived from the played version's SID for this exchange alone).
        carrier_trainer = dex_versions.trainer_for(
            pokemon_service.SERVICE, "bdsp", species, trainer, alt_trainer,
            args.dex_version, args.dex_alt_version)
        # A shiny is offered only where this game itself gives one (docs/dex_shiny_routes.md):
        # its own catchable/hatchable encounter first, this generation's card only when there is
        # none, and a plain legal Pokemon wherever no shiny has a released native way.
        route = dex_versions.shiny_route(pokemon_service.SERVICE, "bdsp", species, trainer, form)
        rounds = dex_versions.shiny_rounds(route, args.dex_shiny)

        def make_offer(info):
            if not info.get("legal"):
                raise pokemon_service.BuilderError(str(info.get("error") or "not legal"))
            path = pokemon_service.prepare_file("bdsp", info["file"], fresh=True)
            with open(path, "rb") as fh:
                verdict = pokemon_service.SERVICE.check_bytes("bdsp", fh.read())
            if not verdict.get("legal"):
                raise pokemon_service.BuilderError(
                    str(verdict.get("problems") or verdict.get("report") or "not legal"))
            return path

        def try_make(lv, opts, sh):
            try:
                info = pokemon_service.SERVICE.make("bdsp", species, carrier_trainer, lv, sh, "",
                                                    "", opts, wear_ribbons=False)
                if not info.get("legal"):
                    return None
                if sh and not dex_versions.shiny_encounter_ok(route, info):
                    return None
                return info
            except Exception:
                return None

        def lowest_info(opts, sh):
            top = try_make(100, opts, sh)
            if top is None:
                return None
            low, high = 1, 100
            while low < high:
                mid = (low + high) // 2
                got = try_make(mid, opts, sh)
                if got is not None:
                    top = got
                    high = mid
                else:
                    low = mid + 1
            return top

        base_opts = carrier_options(form, item, gender_value=gender_value)
        opts_steps = [dict(base_opts)]
        current = dict(base_opts)
        for key in ("ball", "gender", "ivs", "markings", "size"):  # size last: locked legends take only PKHeX's own
            if key not in current:
                continue
            current = dict(current)
            current.pop(key, None)
            opts_steps.append(dict(current))

        def candidates():
            for shiny_choices in rounds:
                if min_level_mode:
                    for opts in opts_steps:
                        for sh in shiny_choices:
                            info = lowest_info(opts, sh)
                            if info is not None:
                                yield info
                    continue
                for opts in opts_steps:
                    for lv in levels:
                        for sh in shiny_choices:
                            info = try_make(lv, opts, sh)
                            if info is not None:
                                yield info

        for info in candidates():
            try:
                path = make_offer(info)
                actual_form = int(info.get("form_id", form) or 0)
                actual_gender = info.get("gender")
                actual_gender = 2 if actual_gender is None else int(actual_gender)
                return path, actual_form, actual_gender
            except Exception:
                try:
                    os.unlink(info.get("file") or "")
                except OSError:
                    pass
                continue
        return None

    dex_offers = []
    dex_entries = []

    def add_task(entry, form, gender_value=_KEEP_GENDER, supplement=None, ordinal=None,
                 force=False):
        species = int(entry["species"])
        if not force and gender_value is not _KEEP_GENDER and gender_value is not None:
            if key_for(species, form, gender_value) in traded:
                return
        result = build_dex_carrier(species, form, gender_value)
        if result is None:
            print(f"[bh] dex unit {ordinal} skipped: species={species} form={form} "
                  f"gender={gender_value!r} supplement={supplement}", flush=True)
            return
        path, actual_form, actual_gender = result
        key = key_for(species, actual_form, actual_gender)
        if not force and key in traded:
            return
        dex_offers.append(path)
        dex_entries.append({
            "dex": int(entry["dex"]), "species": species,
            "form": actual_form, "gender": actual_gender, "key": key,
            "supplement": supplement, "ordinal": int(ordinal or 0),
        })
        return actual_gender

    def form_traded(species, form):
        prefix = f"{species}:{int(form or 0)}:"
        return any(key.startswith(prefix) for key in traded)

    units = dex_progress.target_units(
        entries, pokemon_service.SERVICE, trainer, traded_list, "bdsp",
        gender_diff=args.dex_gender_diffs, multi_form=args.dex_multi_form,
        gender_choice=args.dex_pokemon_gender)
    unit_total = len(units)
    start = max(1, min(unit_total, requested_start))
    indexed_units = list(enumerate(units, 1))
    entry_forms = {int(e["dex"]): int(e.get("form") or 0) for e in entries}

    def base_form_for(unit):
        return entry_forms.get(int(unit["dex"]), 0)

    if args.dex_single:
        selected = [indexed_units[start - 1]] if indexed_units else []
    else:
        incomplete = [(index, unit) for index, unit in indexed_units if not unit.get("complete")]
        catchup = [(index, unit) for index, unit in incomplete
                   if unit.get("supplement") and form_traded(int(unit["species"]), base_form_for(unit))]
        resume = [(index, unit) for index, unit in incomplete if index >= start]
        if not resume:
            resume = incomplete
        seen = set()
        selected = []
        for index, unit in catchup + resume:
            if index not in seen:
                seen.add(index)
                selected.append((index, unit))

    base_actual = {}
    for index, unit in selected:
        entry = {"dex": unit["dex"], "species": unit["species"], "form": unit.get("form", 0)}
        species = int(unit["species"])
        form = int(unit.get("form") or 0)
        supplement = unit.get("supplement")
        if supplement is None:
            actual_gender = add_task(entry, form, ordinal=index, force=args.dex_single)
            if actual_gender is not None:
                base_actual[(species, form)] = actual_gender
        elif args.dex_single:
            add_task(entry, form, unit.get("gender"), supplement=supplement, ordinal=index, force=True)
        elif supplement == "gender":
            ratio = gender_ratio(species, form)
            if ratio == 255:
                possible = [None]
            elif ratio == 0:
                possible = [0]
            elif ratio == 254:
                possible = [1]
            else:
                possible = [0, 1]
            traded_genders = [g for g in possible if key_for(species, form, g) in traded]
            missing = [g for g in possible if g not in traded_genders]
            actual_base = base_actual.get((species, form))
            target_gender = None
            if actual_base is not None:
                others = [g for g in missing if g != actual_base]
                if others:
                    target_gender = others[0]
            if target_gender is None and missing:
                target_gender = missing[0]
            if target_gender is None and len(possible) == 1:
                target_gender = possible[0]
            add_task(entry, form, target_gender, supplement="gender", ordinal=index)
        else:
            add_task(entry, form, unit.get("gender"), supplement=supplement, ordinal=index)

    offers = list(dex_offers)
    if args.dex_single and args.dex_single_count > 0:
        offers = dex_offers * args.dex_single_count

    def write_progress(done_trades):
        if not progress or done_trades <= 0:
            return
        if getattr(args, "dex_single", False):
            completed = 1
            newly = [dex_entries[0]["key"]]
            all_traded = list(dict.fromkeys(traded_list + newly))
            done = False
            nxt = int(dex_entries[0].get("ordinal") or dex_entries[0]["dex"])
        else:
            completed = min(int(done_trades), len(dex_entries))
            newly = [entry["key"] for entry in dex_entries[:completed]]
            all_traded = list(dict.fromkeys(traded_list + newly))
            done = completed >= len(dex_entries)
            nxt = (int(dex_entries[completed].get("ordinal") or dex_entries[completed]["dex"])
                   if not done else 1)
        data = {"next": nxt, "done": done, "item": int(args.dex_item or 0),
                "total": unit_total, "traded": all_traded}
        atomic.write_text(progress, json.dumps(data, ensure_ascii=False))
        last_dex = int(dex_entries[completed - 1]["dex"]) if completed else start - 1
        print(f"[bh] dex progress {last_dex}/{unit_total}" + (" complete" if done else ""), flush=True)

    return offers, write_progress


def main(argv=None):
    ap = build_parser()
    args = ap.parse_args(argv)
    trade_back.check(ap, args, "--offer", "--trade-dex", "--online", "--for-receiver")
    if args.online and args.offer:
        print("[bh] --online offers the partner's Pokemon; --offer is ignored")
        args.offer = []
    args.offer = [pokemon_service.prepare_file("bdsp", path, fresh=args.fresh_pid) for path in args.offer]
    dex_write_progress = None
    if args.trade_dex:
        dex_offer_paths, dex_write_progress = build_dex_offers(args)
        args.offer = dex_offer_paths
        if not args.offer:
            print("[bh] no Pokedex offers were built")
            return 1
    if needs_root():
        print("[bh] needs the ESP32 board (POKELDN_RADIO) or root"); return 1
    phy = find_ap_phy(log=print) if args.phy == "auto" else args.phy
    if phy is None:
        print("[bh] no AP-capable phy"); return 1
    keys_path = resolve_keys(args.keys)
    if not os.path.exists(keys_path):
        print(f"[bh] prod.keys not found at {keys_path!r}"); return 2

    adv = Advertisement(args.network_id if args.network_id is not None else random.getrandbits(32),
                        args.session_param if args.session_param is not None
                        else random.getrandbits(32), args.app_version, args.password)
    if args.scene_id is None:
        args.scene_id = SCENE_UNION_ROOM_PASSWORD if args.password else SCENE_UNION_ROOM
    keys = adv.keys
    variable_id = args.variable_id if args.variable_id is not None else random.getrandbits(32) | 1
    x, y, z, rot = (float(v) for v in args.at.split(","))
    join = room.build_join(x, y, z, rot_y=int(rot), avatar_id=args.avatar)

    cap = open_output(args.capture, "w") if args.capture else None
    t0 = time.monotonic()

    def record(**kw):
        if cap:
            cap.write(json.dumps(kw, default=str) + "\n")
            cap.flush()
        if kw.get("rec") in SHOWN:
            print(f"[bh] t={kw.get('t', 0):7.2f} {kw['rec']} "
                  + " ".join(f"{k}={v}" for k, v in kw.items() if k not in ("rec", "t", "data")))
        elif kw.get("rec") == "game_message":
            print(f"[bh] t={kw['t']:7.2f} game {kw['via']:10s} {kw['name']} {kw.get('fields') or ''}")

    offers = [pokemon.build_from(pathlib.Path(path).read_bytes()) for path in args.offer]
    for n, offer in enumerate(offers, start=1):
        o = pokemon.read(offer)
        print(f"[bh] trade {n} offers species {o['species']} {o['nickname']!r} OT {o['ot_name']!r} "
              f"pid {o['pid']:08x}")
    if args.complete_trade:
        print("[bh] *** --complete-trade: the console WRITES ITS SAVE and the Pokemon the player "
              "picks LEAVES THEIR BOX ***")
    tname, tid, sid = args.trainer.rsplit(":", 2)
    prefix = args.save_theirs or (args.capture.rsplit(".", 1)[0] + "_theirs" if args.capture
                                  else None)

    def save_theirs(n, raw):
        if prefix:
            write_file(f'{prefix}_{n}.pb8', raw)

    remote = online.partner("bdsp", args, code=args.password or "", name=tname)
    # A gift made for the receiving player stands in for an online partner (pokeldn.for_receiver).
    receiving = None if remote is not None else for_receiver.setup("bdsp", args, offers, pokemon.build_from,
                                                                    fresh=args.fresh_pid)
    if args.trade_back:
        remote = trade_back.TradeBack("bdsp", offers)
    elif receiving is not None:
        remote = for_receiver.ReceiverGift("bdsp", *receiving, notify=for_receiver.pop_up())
    partner = TradePartner(offers or bytes(0), tname, int(tid), int(sid), complete=args.complete_trade,
                           approach_delay=args.approach_delay, state=args.state,
                           recruiting=args.recruiting, save_theirs=save_theirs,
                           shown=lambda raw: pokemon_service.save_shown("bdsp", args.save_shown, raw),
                           record=record,
                           remote=remote)
    if offers and (args.trade_back or receiving is not None):
        # Before any console joins: a stand-in partner's pick is drawn only once the console asks.
        screen.offer("bdsp", offers[0])
    trading = bool(offers) or remote is not None
    on_game = partner.game if trading else None

    host = HostTransport(app_data=adv.application_data, password=PASSPHRASE, nickname=args.name,
                         keys_path=keys_path, local_comm_id=COMM_ID, scene_id=args.scene_id,
                         app_version=args.app_version, max_participants=MAX_PARTICIPANTS,
                         phyname=phy, ifname=args.ifname, ap_ifname=args.ap_ifname,
                         mon_ifname=args.mon_ifname, channel=args.channel,
                         skip_encryption=True, accept_decrypted_ccmp=True,
                         protocol=args.ldn_protocol)
    print(f"[bh] network id {adv.network_id:#010x} session param {adv.session_param:#010x} "
          f"variable id {variable_id:#010x}")
    print(f"[bh] {keys}")
    if not host.start():
        print("[bh] the AP did not come up"); return 3
    record(rec="target", t=0.0, ssid=host.ssid.hex(), our_ip=host.our_ip,
           our_mac=host.our_mac.hex(), application_data=adv.application_data.hex(),
           session_key=keys.session_key.hex(), variable_id=variable_id,
           ldn_protocol=args.ldn_protocol)
    print(f"[bh] *** HOSTING the Union Room: ssid={host.ssid.hex()} channel {args.channel} "
          f"us={host.our_ip} ***")

    session = HostSession(keys, adv, host.our_ip, host.our_mac, variable_id, name=args.name,
                          language=args.language, join=join, on_game=on_game,
                          on_tick=partner.tick if trading else None, record=record,
                          nonce_start=random.getrandbits(48))
    state = {"last_status": 0.0, "joins_seen": 0, "closing": None, "trades": 0, "traded_at": None}

    def queue_done():
        """No queued offer is left for this seat; an online partner's queue is theirs."""
        if isinstance(remote, trade_back.TradeBack):
            return remote.rounds.finished
        if remote is not None and not isinstance(remote, for_receiver.ReceiverGift):
            return False
        return partner.trades >= len(offers)

    def pump(now):
        out = []
        present = list(host.participants)
        if session.joiner is not None and not any(p[1] == session.joiner.ip for p in present):
            print(f"[bh] t={now:7.2f} the console left its seat")
            session.leave(now)
        if left_after_trade(present):
            print(f"[bh] t={now:7.2f} the console left after the trade; closing")
            return False
        # An association can follow a deauthentication inside one pass with no leave reported:
        # every join event starts the handshake over.
        if host.join_events > state["joins_seen"] and present:
            state["joins_seen"] = host.join_events
            _, ip, mac, _ = present[-1]
            print(f"[bh] t={now:7.2f} *** CONSOLE ASSOCIATED *** ip={ip} mac={bytes(mac).hex()}")
            out += session.seat(ip, mac, now)
        for payload, src_ip in host.recv():
            out += session.receive(payload, src_ip, now)
        out += session.tick(now)
        for pkt, ip in out:
            host.send(pkt, ip)
        if partner.trades != state["trades"]:
            state["trades"], state["traded_at"] = partner.trades, now
            if dex_write_progress is not None:
                dex_write_progress(partner.trades)
        if now - state["last_status"] >= 10:
            state["last_status"] = now
            print(f"[bh] t={now:7.2f} {session.counters}")
        time.sleep(0.005)
        return True

    def close(why, now):
        print(f"[bh] t={now:7.2f} {why}; closing the room")
        state["closing"] = now
        for pkt, ip in session.close(now):
            host.send(pkt, ip)

    def closed(now):
        return session.closed or session.joiner is None or now - state["closing"] > CLOSE_LIMIT

    try:
        try:
            while True:
                now = time.monotonic() - t0
                if state["closing"] is not None:
                    if closed(now):
                        break
                elif time_is_up(now, args.seconds):
                    close(f"{args.seconds:.0f}s are up", now)
                elif (state["traded_at"] is not None and now - state["traded_at"] >= TRADE_SETTLE
                      and hold_after_trade_over(args.hold_after_trade, queue_done())):
                    close(f"{args.hold_after_trade:.0f}s after trade {partner.trades}", now)
                if not pump(now):
                    break
        except KeyboardInterrupt:
            print("[bh] interrupted; a second Ctrl-C stops at once")
            now = time.monotonic() - t0
            if state["closing"] is None:
                close("interrupted", now)
            while not closed(time.monotonic() - t0) and pump(time.monotonic() - t0):
                pass
    except KeyboardInterrupt:
        print("[bh] interrupted again")
    finally:
        host.stop()
        if remote:
            remote.close()
        record(rec="end", t=time.monotonic() - t0, counters=session.counters)
        if cap:
            cap.close()
    print(f"[bh] done: {session.counters}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
