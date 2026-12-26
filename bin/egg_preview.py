"""Generate a legal Pokemon egg from the Egg picker configuration."""
from __future__ import annotations

import argparse
import base64
import json
import sys
import time
from pathlib import Path


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Generate a Pokemon egg.")
    parser.add_argument("--egg", required=True, help="Egg picker state as JSON.")
    parser.add_argument("--code", default="", help="Link code shown in the app.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        request = json.loads(args.egg)
    except json.JSONDecodeError as exc:
        print(f"[egg] invalid configuration: {exc}", file=sys.stderr)
        return 2
    game = request.get("game") or ""
    species = request.get("species")
    if not game or not isinstance(species, int) or species <= 0:
        print("[egg] choose a Pokemon first.", file=sys.stderr)
        return 2
    from pokeldn.pokemon import EXTENSIONS, Service

    service = Service()
    try:
        reply = service.make(
            game, species, request.get("trainer") or {}, 0,
            shiny=request.get("shiny"),
            options=request.get("options") or {},
            as_egg=True,
        )
    except Exception as exc:
        print(f"[egg] {exc}", file=sys.stderr)
        return 1
    data = reply.get("data") or ""
    if not data:
        print("[egg] backend returned no Pokemon data.", file=sys.stderr)
        return 1
    target = Path.home() / "pokeldn" / "Received"
    target.mkdir(parents=True, exist_ok=True)
    suffix = EXTENSIONS.get(game, "bin")
    name = reply.get("name_en") or reply.get("species") or str(species)
    path = target / f"egg-{name}-{time.strftime('%Y%m%d-%H%M%S')}.{suffix}"
    path.write_bytes(base64.b64decode(data))
    print(f"[egg] legal={reply.get('legal')} species={reply.get('species')} "
          f"form={reply.get('form')} level={reply.get('level')} shiny={reply.get('shiny')}")
    print(f"[egg] saved: {path}")
    return 0 if reply.get("legal", True) else 1


if __name__ == "__main__":
    raise SystemExit(main())
