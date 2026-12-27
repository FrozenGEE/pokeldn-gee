"""Pokedex Trade page preview for games whose full tool is not implemented yet."""
from __future__ import annotations

import argparse


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Pokedex Trade page preview (no trading).")
    parser.add_argument("--trade-offer", default="", help="Pokedex Trade options as JSON.")
    parser.add_argument("--code", default="", help="Link code or room password shown in the app.")
    parser.add_argument("--trainer-name", default="", help="The trainer's name.")
    parser.add_argument("--seconds", default="900", help="Kept for compatibility with the launcher.")
    parser.add_argument("--dex-item", default="0")
    parser.add_argument("--dex-ball", default="-1")
    parser.add_argument("--dex-alpha", default="")
    parser.add_argument("--dex-size", default="")
    parser.add_argument("--dex-six", action="store_true")
    parser.add_argument("--dex-level", default="")
    parser.add_argument("--dex-marks", default="")
    parser.add_argument("--dex-pokemon-gender", default="male")
    parser.add_argument("--dex-shiny", action="store_true")
    parser.add_argument("--dex-gender-diffs", action="store_true")
    parser.add_argument("--dex-multi-form", action="store_true")
    parser.add_argument("--dex-single", action="store_true")
    parser.add_argument("--dex-single-count", default="1")
    return parser


def main(argv: list[str] | None = None) -> int:
    build_parser().parse_args(argv)
    print("[dex-preview] This game's Pokedex Trade page is a UI preview only; trading is not implemented yet.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
