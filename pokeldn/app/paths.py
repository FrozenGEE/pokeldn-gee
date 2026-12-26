import os
import sys
from pathlib import Path

# A PyInstaller bundle unpacks the repository's folders under sys._MEIPASS.
ROOT = getattr(sys, "_MEIPASS", str(Path(__file__).resolve().parents[2]))
for folder in (ROOT, os.path.join(ROOT, "vendor", "LDN")):
    if folder not in sys.path:
        sys.path.insert(0, folder)

# The bundle's libstdc++ on LD_LIBRARY_PATH aborts the Flet viewer in libepoxy on Fedora 44; keep the
# bundled viewer instead of a downloaded one. docs/gui.md, Build a desktop app.
if sys.platform.startswith("linux") and getattr(sys, "frozen", False):
    if "LD_LIBRARY_PATH_ORIG" in os.environ:
        os.environ["LD_LIBRARY_PATH"] = os.environ.pop("LD_LIBRARY_PATH_ORIG")
    else:
        os.environ.pop("LD_LIBRARY_PATH", None)
    for _client in Path(ROOT, "flet_desktop", "app").glob("flet-linux-*-light-*.tar.gz"):
        os.environ.setdefault("FLET_LINUX_DISTRO", _client.name.split("-")[2])
# Under Wayland the viewer finds no EGL config on some drivers and draws a black window; XWayland does.
if sys.platform.startswith("linux") and os.environ.get("WAYLAND_DISPLAY") and os.environ.get("DISPLAY"):
    os.environ.setdefault("GDK_BACKEND", "x11")


def _program_dir() -> Path:
    """The folder the app runs from: the packed folder beside pokeldn.exe, or the checkout from source."""
    if getattr(sys, "frozen", False):
        return Path(os.path.abspath(sys.executable)).parent
    return Path(ROOT)


def _user_data() -> Path:
    """The platform's own data folder, before the portable mode below moves everything."""
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA", Path.home())) / "pokeldn"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "pokeldn"
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "pokeldn"


def _user_documents() -> Path:
    return (Path.home() / "Documents" if (Path.home() / "Documents").is_dir() else Path.home()) / "pokeldn"


_ISOLATED = bool(os.environ.get("POKELDN_DATA"))
# The packed app is portable: one `data` folder beside pokeldn.exe holds the settings, the caches and
# the player's folders. POKELDN_DATA still wins over it, and a run from source keeps the platform folders.
_PORTABLE = bool(getattr(sys, "frozen", False)) and not _ISOLATED


def _data_dir() -> Path:
    if _ISOLATED:
        return Path(os.environ["POKELDN_DATA"]).expanduser().resolve()
    if _PORTABLE:
        return _program_dir() / "data"
    return _user_data()


DATA = _data_dir()                              # settings, session records, caches
SESSION = DATA / "session"                      # the working directory of every run
# Built Pokemon, and the exchange history the Bank lists: one folder per game inside the data
# folder (data/pokemon/history/sv/...; from source, the checkout's pokemon/history).
POKEMON = (DATA if _ISOLATED or _PORTABLE else _program_dir()) / "pokemon" / "history"
LOGS = DATA / "logs"
_DOCUMENTS = DATA if (_ISOLATED or _PORTABLE) else _user_documents()
RECEIVED = _DOCUMENTS / "Received"
# FireRed/LeafGreen saves (pokeldn.app.saves).
SAVES = _DOCUMENTS / "Saves"
# Pokemon kept between games (pokeldn.app.bank).
BANK = _DOCUMENTS / "Bank"
# Controller macros (pokeldn.app.macros).
MACROS = _DOCUMENTS / "Macros"
# GTS listings and offers with their keys and records (pokeldn.app.gts).
GTS = _DOCUMENTS / "GTS"
# Plugins' player-visible folders (pokeldn.plugins.library_folder).
LIBRARIES = DATA if _ISOLATED else _DOCUMENTS
# FireRed and LeafGreen mods (pokeldn.app.mods) and the gifts a player keeps (pokeldn.app.my_gifts).
MODS = _DOCUMENTS / "Mods"
GIFTS = _DOCUMENTS / "Gifts"


def _copy_missing(source: Path, target: Path) -> None:
    if source.is_dir() and not target.exists():
        import shutil
        shutil.copytree(source, target)


KEYS = DATA / "keys"          # the prod.keys the player chose, kept with the app's own files


def adopt_keys(path: str) -> str:
    """A chosen prod.keys is copied into the app's keys folder and that copy is the setting, so the keys
    travel with the app (a portable build keeps them in its data folder) instead of a Downloads path."""
    source = Path(path or "").expanduser()
    if not source.is_file():
        return path
    try:
        if source.resolve().parent == KEYS.resolve():
            return str(source)
        KEYS.mkdir(parents=True, exist_ok=True)
        target = KEYS / source.name
        if not (target.is_file() and target.stat().st_size == source.stat().st_size):
            import shutil
            shutil.copy2(source, target)
        return str(target)
    except OSError:
        return path


def _migrate_to_portable() -> None:
    """The first launch of a portable build copies what the player already had -- the settings, their
    plugins and sets, the Bank, saves, received files, GTS and macros -- from the platform folders
    into the program folder. Caches (sprites, galleries) are left to rebuild."""
    if not _PORTABLE:
        return
    marker = DATA / ".portable-data"
    if marker.exists():
        return
    try:
        DATA.mkdir(parents=True, exist_ok=True)
        data, documents = _user_data(), _user_documents()
        settings = data / "settings.json"
        if settings.is_file() and not (DATA / "settings.json").exists():
            import shutil
            shutil.copy2(settings, DATA / "settings.json")
        for folder in ("plugins", "plugin-panels", "smogon-sets", "backups"):
            _copy_missing(data / folder, DATA / folder)
        for folder in ("Bank", "Saves", "Received", "GTS", "Macros"):
            _copy_missing(documents / folder, DATA / folder)
        marker.write_text("This folder holds the portable build's settings, caches and player files.\n",
                          encoding="utf-8")
    except OSError:
        pass    # read-only or half-copied: the app still starts, the marker is written next launch


_migrate_to_portable()
