"""Writes the latest.json and SHA256SUMS a custom update source serves (Settings -> Updates).

The app reads a GitHub-shaped release: tag_name, html_url and assets whose names are the ones it
looks for (pokeldn-windows-x64.zip, SHA256SUMS, and the Android APK). Place them on any static
host, e.g. an OpenList folder:

    python scripts/make_update_manifest.py --version 0.66.12 \\
        --base http://host:5244/d/pokeldn \\
        --windows D:/pokeldn-0.66.12-windows.zip \\
        --apk D:/pokeldn-android-0.66.12.apk --out build/update

Then upload every file in --out beside the archives; the URLs in latest.json are `<base>/<name>`.
"""
import argparse
import hashlib
import json
from pathlib import Path

WINDOWS_NAME = "pokeldn-windows-x64.zip"
SUMS_NAME = "SHA256SUMS"
APK_NAME = "pokeldn-android.apk"


def digest(path: Path) -> str:
    sha = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            sha.update(block)
    return sha.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--version", required=True, help="the release, e.g. 0.66.12")
    parser.add_argument("--base", required=True, help="the folder's public URL, no trailing slash")
    parser.add_argument("--windows", required=True, type=Path, help="the Windows archive to serve")
    parser.add_argument("--apk", type=Path, help="the Android APK to serve")
    parser.add_argument("--out", type=Path, default=Path("build/update"), help="where the two files go")
    parser.add_argument("--notes", default="", help="a page with the release notes")
    args = parser.parse_args()
    if not args.windows.is_file():
        raise SystemExit(f"No archive at {args.windows}")
    if args.apk and not args.apk.is_file():
        raise SystemExit(f"No APK at {args.apk}")
    base = args.base.rstrip("/")
    args.out.mkdir(parents=True, exist_ok=True)
    sums = [f"{digest(args.windows)}  {WINDOWS_NAME}"]
    if args.apk:
        sums.append(f"{digest(args.apk)}  {APK_NAME}")
    (args.out / SUMS_NAME).write_text("\n".join(sums) + "\n", encoding="utf-8")
    assets = [
        {"name": WINDOWS_NAME, "browser_download_url": f"{base}/{args.windows.name}"},
        {"name": SUMS_NAME, "browser_download_url": f"{base}/{SUMS_NAME}"},
    ]
    if args.apk:
        assets.append({"name": APK_NAME, "browser_download_url": f"{base}/{args.apk.name}"})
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
    print("Upload beside the archives:", args.windows.name, *( [args.apk.name] if args.apk else [] ))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
