"""Writes the latest.json and SHA256SUMS a custom update source serves (Settings -> Updates).

The app reads a GitHub-shaped release: tag_name, html_url and assets whose names are the ones it
looks for (pokeldn-windows-x64.zip, SHA256SUMS, and the Android file). Place them on any static
host, e.g. an OpenList folder:

    python scripts/make_update_manifest.py --version 0.66.12 \\
        --base http://host:5244/d/cloudflare-R2/pokeldn \\
        --windows-base http://host:5244/d/bitiful/pokeldn \\
        --windows D:/pokeldn-windows-x64.zip \\
        --apk D:/pokeldn-android-arm64.apk --out build/update

`--apk` may be repeated; its asset is named after the file, and asset names carry the architecture
(GitHub-release style, matching `pokeldn-windows-x64.zip`): the Android app looks for
pokeldn-android-arm64.apk first, then the arch-less pokeldn-android.apk/.xapk/.zip older manifests
used. Then upload every file in --out beside the archives; the URLs in latest.json are `<base>/<name>`.
"""
import argparse
import hashlib
import json
from pathlib import Path

WINDOWS_NAME = "pokeldn-windows-x64.zip"
SUMS_NAME = "SHA256SUMS"


def digest(path: Path) -> str:
    sha = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            sha.update(block)
    return sha.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--version", required=True, help="the release, e.g. 0.66.12")
    parser.add_argument("--base", required=True, help="the manifest folder's public URL, no trailing slash")
    parser.add_argument("--windows-base", default="",
                        help="where the Windows archive is served (default: --base)")
    parser.add_argument("--windows", type=Path,
                        help="the Windows archive to serve; left out, an Android-only release")
    parser.add_argument("--apk", type=Path, action="append", default=[],
                        help="an Android file to serve (pokeldn-android-arm64.apk); repeatable")
    parser.add_argument("--out", type=Path, default=Path("build/update"), help="where the two files go")
    parser.add_argument("--notes", default="", help="a page with the release notes")
    args = parser.parse_args()
    if args.windows and not args.windows.is_file():
        raise SystemExit(f"No archive at {args.windows}")
    if not args.windows and not args.apk:
        raise SystemExit("Name a Windows archive, an Android file, or both.")
    for apk in args.apk:
        if not apk.is_file():
            raise SystemExit(f"No Android file at {apk}")
    base = args.base.rstrip("/")
    windows_base = (args.windows_base or base).rstrip("/")
    args.out.mkdir(parents=True, exist_ok=True)
    sums = ([f"{digest(args.windows)}  {WINDOWS_NAME}"] if args.windows else []) + [
        f"{digest(apk)}  {apk.name}" for apk in args.apk]
    (args.out / SUMS_NAME).write_text("\n".join(sums) + "\n", encoding="utf-8")
    assets = [
        *([{"name": WINDOWS_NAME, "browser_download_url": f"{windows_base}/{args.windows.name}"}]
          if args.windows else []),
        {"name": SUMS_NAME, "browser_download_url": f"{base}/{SUMS_NAME}"},
        *[{"name": apk.name, "browser_download_url": f"{base}/{apk.name}"} for apk in args.apk],
    ]
    manifest = {
        "tag_name": f"v{args.version.lstrip('v')}",
        "html_url": args.notes or base,
        "draft": False,
        "prerelease": False,
        "assets": assets,
    }
    (args.out / "latest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                                          encoding="utf-8")
    print(f"Wrote {args.out / 'latest.json'} and {args.out / SUMS_NAME}")
    print("Upload beside the archives:", *([args.windows.name] if args.windows else []),
          *[apk.name for apk in args.apk])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
