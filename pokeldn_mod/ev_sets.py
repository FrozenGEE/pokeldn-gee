"""Suggested EV spreads from Smogon's published sets (pkmn/smogon, data.pkmn.cc).

The local Auto rule can only guess at a role: a neutral nature fills the species' highest base stat, which is
why a Sylveon came out HP/SpD. This module reads the spreads competitive players actually use, one file per
generation, cached under the app's data folder and refreshed monthly. It only ever returns numbers: the form
applies the nature and the effort values, and PKHeX still checks the build.

`game` is the app's game key, `name_en`/`form_en` are the English species and form names the sets are keyed
by (services/pkhex Options returns both). Games without a competitive scene (Let's Go, PLA, Z-A) have no
entry in FORMATS and the form keeps its local rule.
"""

import json
import re
import time
import urllib.request
from pathlib import Path

from pokeldn.app.paths import DATA
from pokeldn_mod import proxy

BASE = "https://data.pkmn.cc/sets/"
CACHE = DATA / "smogon-sets"
FRESH = 30 * 24 * 3600       # the monthly stats regenerate about once a month; a month-old file is still usable

# The app's game -> the published file. gen9/gen8/gen3 are the combined files (species -> format -> set), so a
# species outside OU still has a spread; BDSP's is the single format it had.
FORMATS = {"sv": "gen9", "swsh": "gen8", "bdsp": "gen8bdspou", "frlg": "gen3", "rse": "gen3"}
# Which format's sets to read first when the combined file lists the species in several.
PREFERRED = ("ou", "ubers", "uu", "ru", "nu", "pu", "zu", "lc", "doublesou", "vgc", "monotype")

# PKHeX's Nature order, 0-24; the sets spell the nature out in English.
NATURES = ("Hardy", "Lonely", "Brave", "Adamant", "Naughty", "Bold", "Docile", "Relaxed", "Impish", "Lax",
           "Timid", "Hasty", "Serious", "Jolly", "Naive", "Modest", "Mild", "Quiet", "Bashful", "Rash",
           "Calm", "Gentle", "Sassy", "Careful", "Quirky")
NATURE_ID = {name: index for index, name in enumerate(NATURES)}
STATS = ("hp", "atk", "def", "spa", "spd", "spe")

_loaded: dict[str, dict | None] = {}


def available(game: str) -> bool:
    """Does this game have published sets at all?"""
    return game in FORMATS


def suggestions(game: str, name_en: str, form_en: str = "") -> list[dict]:
    """The published sets for one species, most standard format first; empty when there is no file or no entry."""
    data = sets(game)
    if not data or not name_en:
        return []
    raw = next((data[key] for key in _keys(name_en, form_en) if key in data), None)
    return _parse(raw) if raw else []


def sets(game: str) -> dict | None:
    """The generation's file, from the cache when it is fresh or the network is down."""
    name = FORMATS.get(game)
    if not name:
        return None
    if name in _loaded:
        return _loaded[name]
    path = CACHE / f"{name}.json"
    cached, fresh = None, False
    if path.exists():
        try:
            cached, fresh = json.loads(path.read_text(encoding="utf-8")), time.time() - path.stat().st_mtime < FRESH
        except (OSError, ValueError):
            cached, fresh = None, False
    if fresh:
        _loaded[name] = cached
        return cached
    try:
        data = _download(name)
    except Exception:
        # Offline, a blocked mirror or a bad day at data.pkmn.cc: an old file still beats the local guess.
        _loaded[name] = cached
        return cached
    _loaded[name] = data
    _store(path, data)
    return data


def forget() -> None:
    """Drops the session's copies, so the next Auto reads the files again (tests and a manual refresh)."""
    _loaded.clear()


def _download(name: str) -> dict:
    request = urllib.request.Request(BASE + f"{name}.json", headers={"User-Agent": "pokeldn"})
    with proxy.opener().open(request, timeout=25) as reply:
        return json.loads(reply.read().decode("utf-8"))


def _store(path: Path, data: dict) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(path.name + ".tmp")
        temporary.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        temporary.replace(path)
    except OSError:
        pass   # a read-only data folder only costs the next session a download


def _keys(name: str, form: str) -> list[str]:
    """The spellings a species can have in the file. The sets use Showdown's names, which mostly match PKHeX's
    English list; Nidoran and the accents are the exceptions worth trying."""
    plain = name.replace("♀", "-F").replace("♂", "-M").replace("é", "e")
    keys = []
    if form:
        keys += [f"{name}-{form}", f"{plain}-{form}", f"{name} {form}"]
    keys += [name, plain, name.replace("é", "e")]
    return list(dict.fromkeys(keys))


def _parse(raw) -> list[dict]:
    """The species' sets. A combined file nests them under a format name; a single-format file does not."""
    if not isinstance(raw, dict) or not raw:
        return []
    nested = all(isinstance(value, dict) and not _is_set(value) for value in raw.values())
    entries = None
    if nested:
        for format_name in PREFERRED:
            if isinstance(raw.get(format_name), dict) and raw[format_name]:
                entries = raw[format_name]
                break
        else:
            entries = next((value for value in raw.values() if isinstance(value, dict) and value), None)
    else:
        entries = raw
    found = []
    for set_name, entry in (entries or {}).items():
        if not _is_set(entry):
            continue
        found.append(_one(set_name, entry))
    return found


def _is_set(entry) -> bool:
    return isinstance(entry, dict) and any(key in entry for key in ("evs", "moves", "nature", "item"))


def _one(set_name: str, entry: dict) -> dict:
    nature = entry.get("nature")
    if isinstance(nature, list):
        nature = nature[0] if nature else None
    item = entry.get("item")
    if isinstance(item, list):
        item = item[0] if item else None
    evs = {stat: int(value) for stat, value in (entry.get("evs") or {}).items()
           if stat in STATS and isinstance(value, (int, float)) and value > 0}
    return {"name": str(set_name), "nature": NATURE_ID.get(nature) if isinstance(nature, str) else None,
            "evs": evs, "item": item if isinstance(item, str) else "",
            "ability": entry.get("ability") if isinstance(entry.get("ability"), str) else ""}


# The sets' names are English in the files. This is a label, not a string of the app's: a name it does not
# know stays as published rather than turning into something invented.
PHRASES = (
    ("All-Out Attacker", "全攻型"), ("All-out Attacker", "全攻型"), ("All-out-Attacker", "全攻型"),
    ("Choice Scarf", "讲究围巾"), ("Choice Band", "讲究头带"), ("Choice Specs", "讲究眼镜"),
    ("Choice Item", "讲究道具"), ("Assault Vest", "突击背心"), ("Heavy-Duty Boots", "厚底靴"),
    ("Life Orb", "生命宝珠"), ("Focus Sash", "气势披带"), ("Air Balloon", "气球"), ("Berry Juice", "树果汁"),
    ("Booster Energy", "驱劲能量"), ("Eviolite", "进化奇石"),
    ("Swords Dance", "剑舞"), ("Nasty Plot", "诡计"), ("Calm Mind", "冥想"), ("Dragon Dance", "龙舞"),
    ("Bulk Up", "健美"), ("Quiver Dance", "蝶舞"), ("Shell Smash", "破壳"), ("Belly Drum", "腹鼓"),
    ("Iron Defense", "铁壁"), ("Trick Room", "戏法空间"), ("Stealth Rock", "隐形岩"),
    ("Rapid Spin", "高速旋转"), ("Dual Screens", "双墙"), ("Meteor Beam", "流星光束"),
    ("SubSeed", "替身寄生"), ("RestTalk", "睡觉梦话"), ("Double Dance", "双强化"),
    ("Cosmic Power", "宇宙力量"), ("Stored Power", "辅助力量"),
    ("Suicide Lead", "自爆首发"), ("Offensive Stealth Rock", "攻击型隐形岩"),
    ("Defensive Stealth Rock", "防御型隐形岩"), ("Defensive Spikes", "防御型撒菱"),
    ("Defensive Spinner", "防御型扫钉"), ("Cleric Support", "队医支援"), ("Cleric", "队医"),
    ("Pursuit Trapper", "追击捕获手"), ("Trapper", "捕获手"),
    ("Setup Sweeper", "强化清场"), ("Rain Sweeper", "雨天清场"), ("Sun Sweeper", "晴天清场"),
    ("Sand Sweeper", "沙暴清场"), ("Hail Sweeper", "雪天清场"), ("Snow Sweeper", "雪天清场"),
    ("Terrain Sweeper", "场地清场"), ("Unburden Sweeper", "轻装清场"),
    ("Rain Setter", "雨天手"), ("Sun Setter", "晴天手"), ("Sand Setter", "沙暴手"),
    ("Hail Setter", "雪天手"), ("Snow Setter", "雪天手"), ("Terrain Setter", "场地手"),
    ("Weather Setter", "天气手"),
    ("Offensive Pivot", "攻击中转"), ("Defensive Pivot", "防御中转"), ("Bulky Pivot", "耐久中转"),
    ("Bulky Attacker", "耐久攻击手"), ("Bulky Setup", "耐久强化"), ("Bulky Sweeper", "耐久清场"),
    ("Physically Defensive", "物防型"), ("Specially Defensive", "特防型"),
    ("Physical Wall", "物盾"), ("Special Wall", "特盾"), ("Mixed Attacker", "双刀"),
    ("Physical Attacker", "物攻手"), ("Special Attacker", "特攻手"),
    ("Offensive Utility", "攻击辅助"), ("Defensive Utility", "防御辅助"),
    ("Wallbreaker", "破盾手"), ("Sweeper", "清场手"), ("Attacker", "攻击手"),
    ("Bulky", "耐久"), ("Defensive", "防御型"), ("Offensive", "攻击型"),
    ("Utility", "辅助"), ("Support", "辅助"), ("Pivot", "中转"), ("Lead", "首发"),
    ("Setup", "强化"), ("Screens", "墙"), ("Choice", "讲究"), ("Physical", "物攻"),
    ("Special", "特攻"), ("Mixed", "双刀"), ("Rain", "雨天"), ("Sun", "晴天"),
    ("Sand", "沙暴"), ("Snow", "雪天"), ("Hail", "雪天"), ("Terrain", "场地"),
    ("Wall", "盾"), ("Agility", "高速移动"), ("Coil", "盘蜷"), ("Curse", "诅咒"),
    ("Phazer", "强制换人"), ("Spinner", "扫钉"), ("Defog", "清雾"), ("Spikes", "撒菱"),
    ("Substitute", "替身"),
)


def label(name: str) -> str:
    """A published set's name in Chinese where the words are known; unknown names stay as they are."""
    text = name
    for english, chinese in PHRASES:
        text = text.replace(english, chinese)
    return _JOIN.sub("", text)      # "Bulky Calm Mind" keeps the space its two English words had


_JOIN = re.compile(r"(?<=[一-鿿])\s+(?=[一-鿿])")
