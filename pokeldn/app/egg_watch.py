"""Eggs the console shows on its trade screen: the Pokemon the player picked in the box is sent whole
before the trade is confirmed (docs/architecture.md, Pokemon the console shows), an egg included.
The launchers tell the app about an egg with one `[egg-shown] {"game": ..., "data": ...}` line on
stdout (save_shown, FRLG's shown_party); the egg page's check tab reads it and shows what is inside.

The test whether a record is an egg is pure Python on purpose: it runs inside the trade's own event
loop and must not wait for a PKHeX process.
"""
from __future__ import annotations

import base64
import json

PREFIX = "[egg-shown] "


def is_egg(game: str, data: bytes) -> bool:
    """Whether the record is an unhatched egg of `game`, read without PKHeX: the egg bit of a PK8,
    PB8 or PK9 (IV word bit 30 / the Gen 9 flags), the IV32 bit of a Gen 3 record."""
    try:
        if game in ("swsh", "bdsp"):
            from pokeldn import gen8
            return bool(gen8.read(gen8.load(data))["is_egg"])
        if game == "sv":
            from pokeldn import gen9
            return bool(gen9.read(gen9.load(data))["is_egg"])
        if game == "frlg":
            from pokeldn.frlg.save import mon
            info = mon.decode_mon(data)
            if not (info and info.get("checksum_ok")):
                # A decrypted .pk3 (the app's form; decode_mon reads the wire .ek3 layout).
                info = mon.decode_mon(mon.to_encrypted(data))
            return bool(info and info.get("checksum_ok") and info.get("isEgg"))
    except Exception:   # noqa: BLE001  - not a record this game reads: not an egg
        pass
    return False


def announce(game: str, data: bytes) -> bool:
    """Prints the `[egg-shown]` line the app reads when `data` is an egg; -> whether it was one."""
    if not is_egg(game, data):
        return False
    data = bytes(data)
    payload = {"game": game, "data": base64.b64encode(data).decode("ascii")}
    print(PREFIX + json.dumps(payload, separators=(",", ":")), flush=True)
    return True


def read(line: str) -> tuple[str, bytes] | None:
    """-> (game, record) of an `[egg-shown]` line; None for any other line or one the app cannot read."""
    if not line.startswith(PREFIX):
        return None
    try:
        payload = json.loads(line[len(PREFIX):])
        game, data = str(payload["game"]), base64.b64decode(payload["data"])
    except Exception:   # noqa: BLE001
        return None
    return (game, data) if game and data else None
