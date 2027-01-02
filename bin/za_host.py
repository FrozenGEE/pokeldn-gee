#!/usr/bin/env python3
"""Host a Legends Z-A local Link Trade, so a searching console joins it and trades.

    POKELDN_RADIO=esp32:auto ./.venv/bin/python -u bin/za_host.py --keys KEYS \\
        --trade-offer OFFER.bin --capture scratchpad/zhNN.jsonl

    (them) Link Trade -> local communication -> search, code 00000000

`--ip-host --our-ip 127.0.0.2` hosts an emulated console over ldn_mitm. docs/za.md.
"""
import argparse
import base64
import json
import os
import random
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pokeldn.host_support import open_output
from pokeldn import pokemon as pokemon_service
from pokeldn import config, za
from pokeldn.za import host as za_host
from pokeldn.online import session as online
from pokeldn import for_receiver, trade_back
from pokeldn.app.dex_items import (
    DEFAULT_DEX_HELD_ITEM,
    DEX_HELD_ITEM_IDS,
    DEX_ZA_BALL_IDS,
    GENDER_DIFF_SPECIES,
    RANDOM_DEX_HELD_ITEM,
)
from pokeldn.app.dex_progress import target_units
from pokeldn.ldn.ldn_mitm_host import IpHostTransport
from pokeldn.ldn import time_is_up
from pokeldn.ldn.transport import HostTransport, find_ap_phy
from pokeldn.host_support import resolve_keys, needs_root
from pokeldn import launcher
from pokeldn.app import screen
from pokeldn.app import atomic
from pokeldn.app import dex_versions


# The departure's longest path (docs/za.md, A host leaving), plus a second.
CLOSE_LIMIT = (za_host.MIGRATION_WAIT + za_host.STATUS_WAIT + za_host.HANDOVER_SPAN + 1.0)


def build_parser():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seconds", type=float, default=600.0)
    launcher.add_radio_arguments(ap)
    ap.add_argument("--channel", type=int, default=6,
                    help="a searching console put both of its measured sessions on channel 6")
    ap.add_argument("--code", default="", help="the link code the player types")
    ap.add_argument("--player-name", default=" ",
                    help="the LDN node name; a searching console advertises one space")
    ap.add_argument("--trainer-name", default="POKELDN",
                    help="the player name our identity carries, the one the trade screen shows")
    ap.add_argument("--game-dir", default=za.reference.DIR,
                    help="where identity10.bin, identity11b.bin and selection.bin live; by "
                         "default the ones pokeldn.za.reference ships")
    ap.add_argument("--trade-offer", action="append", default=[],
                    help="the 354-byte offer message: the preview, then our pick. Repeatable, one "
                         "per trade in the seat; the last serves every later trade")
    ap.add_argument("--fresh-pid", action="store_true",
                    help="send the offer under a new PID and encryption constant, shiny state kept, "
                         "so a save that took this record before takes it again")
    ap.add_argument("--trade-cycle", action="store_true",
                    help="after the queued offers run out, go back to the first one; with --fresh-pid each repeat takes a new PID")
    ap.add_argument("--trade-dex", action="store_true",
                    help="trade the Z-A Pokedex in Dex order from --dex-progress, one legal carrier per Dex number")
    ap.add_argument("--dex-item", type=int, default=DEFAULT_DEX_HELD_ITEM,
                    help="held item id for every Z-A Pokedex carrier (-1: random from the "
                         "Pokedex exchange pool; 0 none; default Hyper Babiri Berry)")
    ap.add_argument("--dex-ball", type=int, default=-1,
                    help="ball id for every Z-A Pokedex carrier (-1/0: random legal ball; default random)")
    ap.add_argument("--dex-alpha", choices=("random", "yes", "no"), default="random",
                    help="Alpha preference for every carrier (random by default)")
    ap.add_argument("--dex-size", type=int, default=None,
                    help="size/scale 0-255 for every carrier (random when omitted)")
    ap.add_argument("--dex-six", action="store_true",
                    help="give every carrier all six IVs at 31")
    ap.add_argument("--dex-level", type=int, default=0,
                    help="level 1-100 for every carrier (0: random legal level, -1: lowest legal level)")
    ap.add_argument("--dex-marks", default="random",
                    help="markings preset (random/none/blue/red) or six values 0/1/2, e.g. 0,1,2,0,0,0")
    ap.add_argument("--dex-pokemon-gender", choices=("male", "female", "random"), default="male",
                    help="gender for carriers that can be either sex (default male)")
    ap.add_argument("--dex-shiny", action="store_true",
                    help="request shiny carriers where legal (off by default)")
    ap.add_argument("--dex-start", type=int, default=1,
                    help="first Dex number when no --dex-progress file is recorded yet")
    ap.add_argument("--dex-progress", default=None,
                    help="JSON file recording the next Dex number after every completed trade")
    ap.add_argument("--dex-gender-diffs", action="store_true",
                    help="trade only Pokemon whose male and female look different")
    ap.add_argument("--dex-multi-form", action="store_true",
                    help="trade all obtainable forms of multi-form Pokemon")
    ap.add_argument("--dex-single", action="store_true",
                    help="trade only the currently configured Pokedex unit; progress counts it once")
    ap.add_argument("--dex-single-count", type=int, default=0,
                    help="with --dex-single: stop offering after this many trades (0 = repeat forever)")
    ap.add_argument("--dex-ot", default="")
    ap.add_argument("--dex-tid", type=int, default=0)
    ap.add_argument("--dex-sid", type=int, default=0)
    ap.add_argument("--dex-language", type=int, default=2)
    ap.add_argument("--dex-gender", type=int, default=0)
    ap.add_argument("--save", default=None,
                    help="read a Pokemon save and trade every Pokemon in it, in save order "
                         "(party first, then boxes); illegal Pokemon are skipped unless "
                         "--save-allow-illegal is given")
    ap.add_argument("--save-allow-illegal", action="store_true",
                    help="with --save: trade illegal Pokemon from the save too, as they are")
    ap.add_argument("--offer-at", type=float, default=None,
                    help="make our pick this many seconds after the preview, without waiting for "
                         "the console's; the default answers the console's pick")
    ap.add_argument("--offer-out", default=None,
                    help="write the Pokemon the console picks here; trade N > 1 writes FILE-N. "
                         "A preview, the console's cursor on its box, is not written")
    launcher.add_save_shown_argument(ap)
    launcher.add_ip_host_arguments(ap)
    ap.add_argument("--comm-id", default=None,
                    help="hex; the default is the title's. An emulated Z-A advertises and scans "
                         "for ffffffffffffffff over ldn_mitm")
    ap.add_argument("--hold-after-trade", type=float, default=None,
                    help="optional seconds to keep the seat once the console is back on its box after a "
                         "trade, then hand the console the session and close; by default the host "
                         "waits for the console to leave")
    online.add_arguments(ap)
    for_receiver.add_arguments(ap, "--trade-offer")
    trade_back.add_arguments(ap)
    return ap


def load_payloads(args):
    identity = za.reference.named(za.reference.load("identity10", args.game_dir), args.trainer_name)
    # The 1403 checksum of the identity, sent after it on protocol 11.
    tail = za.reference.sync_message(identity)
    selection = za.reference.load("selection", args.game_dir)
    offers = []
    for n, path in enumerate(args.trade_offer, start=1):
        with open(path, "rb") as fh:
            offer = fh.read()
        if len(offer) != za.pokemon.OFFER_SIZE:
            raise SystemExit(f"--trade-offer is {len(offer)} bytes, an offer is "
                             f"{za.pokemon.OFFER_SIZE}")
        if args.fresh_pid:
            offer = za.pokemon.fresh_offer(offer)
        try:
            _hdr, plain, _tr = za.pokemon.parse_offer(offer)
        except ValueError as e:
            # a record whose checksum fails is a Bad Egg to the game; sent as it is
            print(f"[za-host] trade {n} offers a record that does not decrypt ({e}): a Bad Egg")
        else:
            print(f"[za-host] trade {n} offers {za.pokemon.read(plain)}, "
                  f"pid {plain[0x1C:0x20][::-1].hex()} ec {plain[:4][::-1].hex()}")
        offers.append(offer)
    return identity, tail, selection, offers


def load_save_offers(args):
    """Read a Pokemon save and build one Z-A offer per Pokemon in it, in save order
    (party first, then boxes). Only legal records are used unless --save-allow-illegal.
    Records are not rebuilt: the Z-A party record goes straight into the offer message."""
    path = os.path.expanduser(args.save)
    try:
        if os.path.getsize(path) > 64 * 1024 * 1024:
            raise SystemExit(f"[za-host] save is too large: {path}")
        with open(path, "rb") as fh:
            data = fh.read()
    except OSError as exc:
        raise SystemExit(f"[za-host] cannot read the save {path}: {exc}")
    # Let PKHeX report illegal records instead of refusing them, so the switch below can
    # choose whether to send them. The records themselves are left as they were read.
    registered = pokemon_service.SERVICE.allow_illegal
    pokemon_service.SERVICE.allow_illegal = True
    try:
        trainers = {key: {"ot": args.trainer_name, "tid": 0, "sid": 0,
                          "language": 2, "gender": 0}
                    for key in ("frlg", "rse", "lgpe", "bdsp", "swsh", "pla", "sv", "za")}
        try:
            reply = pokemon_service.SERVICE.import_records(data, os.path.basename(path), trainers)
        except pokemon_service.BuilderError as exc:
            raise SystemExit(f"[za-host] PKHeX could not read this save: {exc}")
    finally:
        pokemon_service.SERVICE.allow_illegal = registered
    offers = []
    total = legal_total = illegal_total = skipped = 0
    for record in reply.get("pokemon", []):
        total += 1
        where = record.get("where") or ""
        species = record.get("species") or "?"
        refused = record.get("refusal")
        if refused or not record.get("data"):
            skipped += 1
            print(f"[za-host] save: skip {where} {species}: {refused or 'no record data'}", flush=True)
            continue
        if record.get("game") != "za" or record.get("source") != "PA9":
            skipped += 1
            print(f"[za-host] save: skip {where} {species}: not a Z-A Pokemon "
                  f"({record.get('game')}/{record.get('source')})", flush=True)
            continue
        legal = bool(record.get("legal"))
        if legal:
            legal_total += 1
        else:
            illegal_total += 1
        if not legal and not args.save_allow_illegal:
            skipped += 1
            print(f"[za-host] save: skip illegal {where} {species}: "
                  f"{record.get('problems') or 'illegal'}", flush=True)
            continue
        raw = base64.b64decode(record["data"])
        if len(raw) != za.pokemon.SIZE_PARTY:
            skipped += 1
            print(f"[za-host] save: skip {where} {species}: record is {len(raw)} bytes, "
                  f"expected {za.pokemon.SIZE_PARTY}", flush=True)
            continue
        try:
            offer = pokemon_service.offer_bytes("za", raw)
        except ValueError as exc:
            skipped += 1
            print(f"[za-host] save: skip {where} {species}: {exc}", flush=True)
            continue
        offers.append(offer)
        print(f"[za-host] save: #{len(offers)} {where} {species} legal={legal}", flush=True)
    print(f"[za-host] save: {total} Pokemon: {legal_total} legal, {illegal_total} illegal, "
          f"{skipped} skipped, {len(offers)} to trade", flush=True)
    return offers


def gift_offer(offer):
    """-> a gift made for the receiving player during the trade (pokeldn.for_receiver), after the checks
    load_payloads gives each --trade-offer; ValueError for one that fails them. A record that does not decrypt
    is a Bad Egg to the game: a --trade-offer goes so, a gift does not."""
    if len(offer) != za.pokemon.OFFER_SIZE:
        raise ValueError(f"an offer is {za.pokemon.OFFER_SIZE} bytes, not {len(offer)}")
    za.pokemon.parse_offer(offer)
    return offer


def describe_offer(body):
    try:
        _hdr, plain, _tr = za.pokemon.parse_offer(body)
        return str(za.pokemon.read(plain))
    except ValueError as exc:
        return f"{len(body)} bytes that do not read as a record: {exc}"


def main(argv=None):
    ap = build_parser()
    args = ap.parse_args(argv)
    if args.dex_size is not None and not 0 <= args.dex_size <= 255:
        ap.error("--dex-size goes from 0 to 255")
    if not -1 <= args.dex_level <= 100:
        ap.error("--dex-level goes from -1 to 100 (-1 lowest legal, 0 random, 1-100 fixed)")
    if not 0 <= args.dex_single_count <= 999:
        ap.error("--dex-single-count goes from 0 to 999")
    if (args.dex_item not in (0, RANDOM_DEX_HELD_ITEM)
            and args.dex_item not in DEX_HELD_ITEM_IDS):
        ap.error("--dex-item is not in the Pokedex exchange held-item pool")
    if args.dex_ball not in (-1, 0) and args.dex_ball not in DEX_ZA_BALL_IDS:
        ap.error("--dex-ball is not a ball available in Z-A")
    if args.trade_dex:
        if args.online or args.trade_back:
            ap.error("--trade-dex cannot be used with --online or --trade-back")
        args.trade_offer = []
        args.fresh_pid = False
    if args.save:
        if args.trade_dex:
            ap.error("--save cannot be used with --trade-dex")
        if args.online or args.trade_back:
            ap.error("--save cannot be used with --online or --trade-back")
        if args.trade_offer:
            ap.error("--save cannot be used with --trade-offer")
        args.trade_offer = []
        args.fresh_pid = False
    trade_back.check(ap, args, "--trade-offer", "--online", "--for-receiver")
    if args.online and args.trade_offer:
        print("[za-host] --online offers the partner's Pokemon; --trade-offer is ignored")
        args.trade_offer = []
    renew_offer = args.fresh_pid
    args.trade_offer = [pokemon_service.prepare_file("za", path, fresh=args.fresh_pid)
                        for path in args.trade_offer]
    args.fresh_pid = False
    try:
        sys.stdout.reconfigure(line_buffering=True)
    except (AttributeError, ValueError):
        pass
    if not args.ip_host and needs_root():
        ap.error("hosting over the radio needs root or POKELDN_RADIO; or pass --ip-host")
    identity, tail, selection, offers = load_payloads(args)
    dex_progress = None
    if args.trade_dex:
        dex_progress = args.dex_progress
        # This page always trades legal Pokemon, even when the settings allow
        # illegal trades on the normal host page.
        pokemon_service.SERVICE.allow_illegal = False
        entries = pokemon_service.SERVICE.dex("za")
        total = len(entries)
        requested_start = max(1, int(args.dex_start or 1))
        saved = {}
        if dex_progress and os.path.exists(dex_progress):
            try:
                with open(dex_progress, encoding="utf-8") as fh:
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
        trainer = {"ot": args.dex_ot or args.trainer_name, "tid": args.dex_tid,
                   "sid": args.dex_sid, "language": args.dex_language, "gender": args.dex_gender}
        six_ivs = {"hp": 31, "atk": 31, "def": 31, "spa": 31, "spd": 31, "spe": 31}
        marks = {"none": [0] * 6, "blue": [1] * 6, "red": [2] * 6}.get(args.dex_marks)
        if marks is None and isinstance(args.dex_marks, str):
            try:
                values = [int(value.strip()) for value in args.dex_marks.split(",")]
            except ValueError:
                values = []
            if len(values) == 6 and all(value in (0, 1, 2) for value in values):
                marks = values
        gender = {"male": 0, "female": 1}.get(args.dex_pokemon_gender)
        filtered = bool(args.dex_gender_diffs or args.dex_multi_form)

        alpha_pref = {"yes": True, "no": False}.get(args.dex_alpha)
        user_size = int(args.dex_size) if args.dex_size is not None else None
        _keep_gender = object()

        def carrier_options(form, item, alpha=None, gender_value=_keep_gender):
            opts = {"form": form, "held_item": item}
            if args.dex_ball in (-1, 0):
                opts["random_ball"] = True
            else:
                opts["ball"] = int(args.dex_ball)
            if alpha is not None:
                opts["alpha"] = alpha
            wanted_gender = gender if gender_value is _keep_gender else gender_value
            if wanted_gender is not None:
                opts["gender"] = wanted_gender
            if alpha is True:
                # An Alpha is always the largest possible height.
                opts["size"] = 255
            elif user_size is not None:
                opts["size"] = user_size
            if args.dex_six:
                opts["ivs"] = dict(six_ivs)
            if marks is not None:
                opts["markings"] = list(marks)
            return opts

        form_cache = {}

        def form_ids(species):
            if species in form_cache:
                return form_cache[species]
            try:
                options = pokemon_service.SERVICE.options("za", species, trainer) or {}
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
            form_cache[species] = ids
            return ids

        def gender_ratio(species, form):
            try:
                return int(pokemon_service.SERVICE.gender_ratio("za", species, form))
            except Exception:
                return 255

        def key_for(species, form, gender_value):
            if gender_value is None or gender_value == 2:
                return f"{species}:{int(form or 0)}:2"
            return f"{species}:{int(form or 0)}:{int(gender_value)}"

        def build_dex_carrier(species, form, gender_value=_keep_gender):
            item = (random.choice(tuple(DEX_HELD_ITEM_IDS))
                    if args.dex_item == RANDOM_DEX_HELD_ITEM else int(args.dex_item or 0))
            min_level_mode = args.dex_level == -1
            levels = [] if min_level_mode else [int(args.dex_level or 0)]
            if levels and levels[0]:
                levels.append(0)
            # A shiny is offered only where this game itself gives one (docs/dex_shiny_routes.md):
            # its own catchable/hatchable encounter first, this generation's card only when there is
            # none, and a plain legal Pokemon wherever no shiny has a released native way.
            route = dex_versions.shiny_route(pokemon_service.SERVICE, "za", species, trainer, form)
            rounds = dex_versions.shiny_rounds(route, args.dex_shiny)

            def make_offer(info):
                legal = bool(info.get("legal"))
                if not legal and not pokemon_service.SERVICE.allow_illegal:
                    raise pokemon_service.BuilderError(str(info.get("error") or "not legal"))
                fields = {}
                if not legal:
                    # Keep an allowed non-legal build, and make it obvious in the
                    # markings: all six markings red.
                    fields["markings"] = [2] * 6
                if fields:
                    with open(info["file"], "rb") as fh:
                        raw = fh.read()
                    forced = pokemon_service.SERVICE.check_bytes(
                        "za", raw, fields=fields, repair=False)
                    return pokemon_service.offer_bytes("za", base64.b64decode(forced["data"]))
                path = pokemon_service.prepare_file("za", info["file"], fresh=True)
                with open(path, "rb") as offer_file:
                    raw = offer_file.read()
                verdict = pokemon_service.SERVICE.check_bytes("za", raw)
                if not verdict.get("legal"):
                    raise pokemon_service.BuilderError(
                        str(verdict.get("problems") or verdict.get("report") or "not legal"))
                return raw

            # A shiny-locked species falls back to non-shiny with the same choices
            # first. Only then drop a preference that cannot be met.
            stages = []
            if alpha_pref is True:
                stages.append(carrier_options(form, item, alpha=True, gender_value=gender_value))
                # Species that can never be Alpha (legendaries, Mythicals, ...)
                # keep their normal form and the user's size instead.
                stages.append(carrier_options(form, item, alpha=False, gender_value=gender_value))
            elif alpha_pref is False:
                stages.append(carrier_options(form, item, alpha=False, gender_value=gender_value))
            else:
                stages.append(carrier_options(form, item, gender_value=gender_value))
            opts_steps = []
            for base_opts in stages:
                current = dict(base_opts)
                opts_steps.append(dict(current))
                for key in ("ball", "gender", "ivs", "markings", "size"):
                    if key not in current or (current.get("alpha") is True and key == "size"):
                        continue
                    current = dict(current)
                    current.pop(key, None)
                    opts_steps.append(dict(current))
            def attempts():
                for shiny_choices in rounds:
                    if args.dex_level == -1:
                        for lv in levels:
                            for opts in opts_steps:
                                for sh in shiny_choices:
                                    yield opts, lv, sh
                    else:
                        for opts in opts_steps:
                            for lv in levels:
                                for sh in shiny_choices:
                                    yield opts, lv, sh

            def discard_probe(info):
                path = info.get("file") if isinstance(info, dict) else None
                if path:
                    try:
                        os.unlink(path)
                    except OSError:
                        pass

            def try_make(lv, opts, sh):
                try:
                    info = pokemon_service.SERVICE.make("za", species, trainer, lv, sh, "",
                                                        "", opts, wear_ribbons=False)
                    if not info.get("legal") and not pokemon_service.SERVICE.allow_illegal:
                        return None
                    if sh and not dex_versions.shiny_encounter_ok(route, info):
                        return None
                    return info
                except Exception:
                    return None

            def lowest_info(opts, sh):
                # Find the lowest legal CURRENT level, allowing a lower-level
                # pre-evolution encounter to evolve into this species/form.
                top = try_make(100, opts, sh)
                if top is None:
                    return None
                low, high = 1, 100
                while low < high:
                    mid = (low + high) // 2
                    got = try_make(mid, opts, sh)
                    if got is not None:
                        discard_probe(top)
                        top = got
                        high = mid
                    else:
                        low = mid + 1
                return top

            def candidates():
                if min_level_mode:
                    for shiny_choices in rounds:
                        for opts in opts_steps:
                            for sh in shiny_choices:
                                info = lowest_info(opts, sh)
                                if info is not None:
                                    yield info
                    return
                for opts, lv, sh in attempts():
                    info = try_make(lv, opts, sh)
                    if info is not None:
                        yield info

            for info in candidates():
                try:
                    raw = make_offer(info)
                    actual_form = int(info.get("form_id", form) or 0)
                    actual_gender = info.get("gender")
                    actual_gender = 2 if actual_gender is None else int(actual_gender)
                    return raw, actual_form, actual_gender
                except Exception:
                    discard_probe(info)
                    continue
            # A few species have no direct Z-A encounter in PKHeX: send a legal copy
            # transferred from another game instead (e.g. Scatterbug, Zygarde, Milotic).
            # Such a transfer is never offered shiny: the shiny was not obtained in this game.
            def transfer_from(source, level):
                try:
                    built = pokemon_service.SERVICE.make(source, species, trainer, level,
                                                          False, "", "",
                                                          {"held_item": 0},
                                                          wear_ribbons=False)
                    if not built.get("legal"):
                        discard_probe(built)
                        return None
                    moved = pokemon_service.SERVICE.move(source, "za",
                                                          base64.b64decode(built["data"]),
                                                          0, trainer)
                    moved_data = base64.b64decode(moved["data"])
                    if item:
                        forced = pokemon_service.SERVICE.check_bytes(
                            "za", moved_data, fields={"held_item": item}, repair=False)
                        if forced.get("legal"):
                            moved_data = base64.b64decode(forced["data"])
                    raw = pokemon_service.prepare_offer("za", moved_data, fresh=True)
                    actual_form = int(moved.get("form_id", form) or 0)
                    actual_gender = moved.get("gender", built.get("gender"))
                    actual_gender = 2 if actual_gender is None else int(actual_gender)
                    return raw, actual_form, actual_gender
                except Exception:
                    return None

            for source in ("sv", "swsh"):
                if min_level_mode:
                    top = transfer_from(source, 100)
                    if top is None:
                        continue
                    low, high = 1, 100
                    best = top
                    while low < high:
                        mid = (low + high) // 2
                        got = transfer_from(source, mid)
                        if got is not None:
                            best = got
                            high = mid
                        else:
                            low = mid + 1
                    return best
                for lv in levels:
                    result = transfer_from(source, lv)
                    if result is not None:
                        return result
            return None

        dex_offers = []
        dex_entries = []

        def add_task(entry, form, gender_value=_keep_gender, supplement=None, ordinal=None,
                     force=False):
            species = int(entry["species"])
            if not force:
                if gender_value is not _keep_gender and gender_value is not None:
                    if key_for(species, form, gender_value) in traded:
                        return
            result = build_dex_carrier(species, form, gender_value)
            if result is None:
                print(f"[za-host] dex unit {ordinal} skipped: species={species} form={form} gender={gender_value!r} supplement={supplement}", flush=True)
                return
            raw, actual_form, actual_gender = result
            key = key_for(species, actual_form, actual_gender)
            if not force and key in traded:
                return
            dex_offers.append(raw)
            dex_entries.append({
                "dex": int(entry["dex"]), "species": species,
                "form": actual_form, "gender": actual_gender, "key": key,
                "supplement": supplement, "ordinal": int(ordinal or 0),
            })
            return actual_gender

        def form_traded(species, form):
            prefix = f"{species}:{int(form or 0)}:"
            return any(key.startswith(prefix) for key in traded)

        units = target_units(
            entries, pokemon_service.SERVICE, trainer, traded_list,
            gender_diff=args.dex_gender_diffs, multi_form=args.dex_multi_form,
            gender_choice=args.dex_pokemon_gender)
        unit_total = len(units)
        total = unit_total
        start = max(1, min(unit_total, requested_start))
        # The 364 Dex entries are always the base list.  The two former filter
        # switches are now supplements appended after those entries.
        indexed_units = list(enumerate(units, 1))
        entry_forms = {int(e["dex"]): int(e.get("form") or 0) for e in entries}

        def base_form_for(unit):
            return entry_forms.get(int(unit["dex"]), 0)

        if args.dex_single:
            selected = [indexed_units[start - 1]] if indexed_units else []
        else:
            incomplete = [(index, unit) for index, unit in indexed_units
                          if not unit.get("complete")]
            # 补漏A：已换过本体的种类，其缺失的雌雄差异/多形态补充按图鉴号优先补。
            catchup = [(index, unit) for index, unit in incomplete
                       if unit.get("supplement")
                       and form_traded(int(unit["species"]), base_form_for(unit))]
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
            entry = {"dex": unit["dex"], "species": unit["species"],
                     "form": unit.get("form", 0)}
            species = int(unit["species"])
            form = int(unit.get("form") or 0)
            supplement = unit.get("supplement")
            if supplement is None:
                actual_gender = add_task(entry, form, ordinal=index,
                                         force=args.dex_single)
                if actual_gender is not None:
                    base_actual[(species, form)] = actual_gender
            elif args.dex_single:
                add_task(entry, form, unit.get("gender"), supplement=supplement,
                         ordinal=index, force=True)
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
                traded_genders = [g for g in possible
                                  if key_for(species, form, g) in traded]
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
        offers = dex_offers
        if args.dex_single and args.dex_single_count > 0:
            offers = dex_offers * args.dex_single_count
        if not offers:
            print("[za-host] trade-dex: no matching Pokemon left", flush=True)
            if dex_progress and not filtered:
                data = {"next": 1, "done": True, "item": int(args.dex_item or 0),
                        "total": total, "traded": traded_list}
                atomic.write_text(dex_progress, json.dumps(data, ensure_ascii=False))
            return 0
        if args.dex_single and args.dex_single_count > 0:
            print(f"[za-host] trade-dex: single Pokemon at unit {start}, x{args.dex_single_count}", flush=True)
        else:
            print(f"[za-host] trade-dex: {len(offers)} Pokemon from unit {start} to {unit_total}", flush=True)

        def write_dex_progress(done_trades):
            if not dex_progress or done_trades <= 0:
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
                all_completed = completed >= len(dex_entries)
                done = all_completed
                nxt = (int(dex_entries[completed].get("ordinal") or dex_entries[completed]["dex"])
                       if not done else 1)
            data = {"next": nxt, "done": done, "item": int(args.dex_item or 0),
                    "total": total, "traded": all_traded}
            atomic.write_text(dex_progress, json.dumps(data, ensure_ascii=False))
            last_dex = int(dex_entries[completed - 1]["dex"]) if completed else start - 1
            print(f"[za-host] dex progress {last_dex}/{total}"
                  + (" complete" if done else ""), flush=True)
    else:
        def write_dex_progress(done_trades):
            return None
    if args.save:
        offers = load_save_offers(args)
        if not offers:
            print("[za-host] this save has no eligible Z-A Pokemon to trade", flush=True)
            return 1
    # A gift made for the receiving player stands in for an online partner, one per console
    # (pokeldn.for_receiver).
    receiving = None if args.online else for_receiver.setup("za", args, offers, gift_offer, fresh=renew_offer)
    if offers and not args.online:
        # Before any console joins: HostSession draws it again when one takes a seat.
        screen.offer("za", offers[0])
    phy = None
    if not args.ip_host:
        phy = find_ap_phy(log=print) if args.phy == "auto" else args.phy
        if phy is None:
            print("[za-host] no AP-capable phy")
            return 1
    app_data = za.build_advertise_data(args.code)
    factory = IpHostTransport if args.ip_host else HostTransport
    machine = config.load_project_host_file_config()
    transport = factory(
        app_data=app_data, password=za.PASSPHRASE, nickname=args.player_name,
        keys_path=resolve_keys(args.keys), local_comm_id=int(args.comm_id, 16) if args.comm_id else za.COMM_ID, scene_id=za.SCENE_ID,
        app_version=za.APP_VERSION, max_participants=za.MAX_PARTICIPANTS, phyname=phy,
        channel=args.channel, protocol=za.LDN_PROTOCOL,
        **({"our_ip": args.our_ip} if args.ip_host and args.our_ip else {}),
        **({} if args.ip_host else dict(skip_encryption=machine.skip_encryption,
                                        accept_decrypted_ccmp=machine.accept_decrypted_ccmp)))
    cap = open_output(args.capture, "w") if args.capture else None

    def record(**row):
        if cap:
            cap.write(json.dumps(row) + "\n")
            cap.flush()

    try:
        transport.start()
    except RuntimeError as exc:
        print(f"[za-host] the network did not come up: {exc}")
        return 2
    print(f"[za-host] hosting code {args.code}: ssid={transport.ssid.hex()} us={transport.our_ip}"
          f" channel={args.channel}")
    record(rec="host", ssid=transport.ssid.hex(), our_ip=transport.our_ip,
           our_mac=bytes(transport.our_mac).hex(), app_data=app_data.hex(), t=time.time())

    partner = online.partner("za", args, code=args.code, name=args.trainer_name)
    sessions = {}
    state = {"done_at": None, "back_at": None, "trades": 0, "closing": None}
    started = time.time()

    def pump():
        seated = {p[1] for p in list(transport.participants)}
        for ip in seated - set(sessions):
            if state["closing"] is not None:
                continue
            print(f"[za-host] a console is seated at {ip}")
            record(rec="seat", ip=ip, t=time.time())
            sessions[ip] = za_host.HostSession(
                ssid=transport.ssid, our_ip=transport.our_ip, our_mac=transport.our_mac,
                guest_ip=ip, code=args.code, identity=identity, identity_tail=tail,
                selection=selection, offer=offers, offer_at=args.offer_at,
                log=print, record=record,
                renew_offer=(lambda raw: pokemon_service.offer_bytes("za",
                    pokemon_service.prepare("za", raw, fresh=True))) if renew_offer else None,
                cycle_offer=((args.trade_cycle or (args.trade_dex and args.dex_single))
                             and not (args.trade_dex and args.dex_single
                                      and args.dex_single_count > 0)),
                on_trade=write_dex_progress if args.trade_dex else None,
                partner=(trade_back.TradeBack("za", offers) if args.trade_back
                         else partner if receiving is None else for_receiver.ReceiverGift(
                             "za", *receiving, notify=for_receiver.pop_up(f"gift-{ip}"))))
        for ip in set(sessions) - seated:
            s = sessions.pop(ip)
            print(f"[za-host] the console at {ip} left; {s.console_offers} offer(s), "
                  f"{s.steps} step(s)")
            record(rec="left", ip=ip, t=time.time())
        transport.wait_readable(0.01)
        for payload, src_ip in transport.recv():
            s = sessions.get(src_ip)
            if s is not None:
                before, done = s.console_offer, s.trades
                s.receive(payload, src_ip)
                if s.console_offer is not None and s.console_offer is not before:
                    print(f"[za-host] the console offers {describe_offer(s.console_offer)}")
                    pokemon_service.save_shown("za", args.save_shown, s.console_offer)
                    if state["done_at"] is not None and state["back_at"] is None:
                        state["back_at"] = time.time()
                if args.offer_out and s.trades > done and s.console_pick is not None:
                    # Written once the trade completes; a pick can still be withdrawn.
                    pokemon_service.save_received(
                        "za", pokemon_service.trade_path(args.offer_out, s.trades), s.console_pick)
        for s in list(sessions.values()):
            for data, ip in s.tick():
                transport.send(data, ip)
            if s.trades != state["trades"]:
                state["trades"], state["done_at"], state["back_at"] = s.trades, time.time(), None

    def close(why):
        """A seated console is handed the session before the network goes (docs/za.md, A host
        leaving); closing on it unannounced draws "Error Number: 6"."""
        print(f"[za-host] {why}; closing")
        state["closing"] = time.time()
        for s in sessions.values():
            s.leave()

    def closed():
        return (not sessions or all(s.departed for s in sessions.values())
                or time.time() - state["closing"] > CLOSE_LIMIT)

    try:
        try:
            while True:
                pump()
                if state["closing"] is not None:
                    if closed():
                        break
                elif state["done_at"] is not None and not sessions:
                    print("[za-host] the console left after the trade; closing")
                    break
                elif time_is_up(time.time() - started, args.seconds):
                    close(f"{args.seconds:.0f}s are up")
                # Leaving during the trade animation draws Error 6: count from the console's
                # first preview after the trade, its cursor back on the box (docs/za.md, Hosting).
                elif (state["back_at"] is not None and args.hold_after_trade is not None
                        and time.time() - state["back_at"] > args.hold_after_trade):
                    close("the trade is complete")
        except KeyboardInterrupt:
            print("\n[za-host] interrupted")
            if state["closing"] is None and sessions:
                close("a second Ctrl-C closes at once")
                while not closed():
                    pump()
    except KeyboardInterrupt:
        print("\n[za-host] interrupted again")
    finally:
        transport.stop()
        if partner:
            partner.close()
        if cap:
            cap.close()
    for ip, s in sessions.items():
        print(f"[za-host] {ip}: {s.console_offers} console offer(s), {s.steps} step(s), "
              f"trade_complete={s.trade_complete}, trades={s.trades}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
