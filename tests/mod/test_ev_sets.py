"""pokeldn_mod.ev_sets: the published spreads the form's Auto offers.

The files are pkmn/smogon's (data.pkmn.cc): a combined generation file nests the sets under a format, a
single-format file (BDSP) does not. Nothing here touches the network: the download is replaced.
"""
import json
import time

import pytest

from pokeldn_mod import ev_sets


@pytest.fixture(autouse=True)
def cache(tmp_path, monkeypatch):
    monkeypatch.setattr(ev_sets, "CACHE", tmp_path / "smogon-sets")
    ev_sets.forget()
    yield tmp_path / "smogon-sets"
    ev_sets.forget()


def test_a_generation_file_prefers_the_standard_tier_over_a_side_format():
    raw = {"1v1": {"Gimmick": {"moves": ["Hyper Beam"], "nature": "Modest", "evs": {"spa": 252}}},
           "ou": {"Utility": {"moves": ["Moonblast"], "ability": "Pixilate", "item": "Leftovers",
                              "nature": "Calm", "evs": {"hp": 252, "def": 188, "spd": 68}}}}
    found = ev_sets._parse(raw)
    assert [spread["name"] for spread in found] == ["Utility"]
    assert found[0]["nature"] == ev_sets.NATURE_ID["Calm"]
    assert found[0]["evs"] == {"hp": 252, "def": 188, "spd": 68}


def test_a_single_format_file_lists_its_sets_directly():
    raw = {"Offense": {"moves": ["Close Combat"], "nature": ["Jolly", "Adamant"],
                       "item": ["Life Orb", "Choice Scarf"], "evs": {"atk": 252, "spe": 252, "hp": 4}}}
    found = ev_sets._parse(raw)
    assert found == [{"name": "Offense", "nature": ev_sets.NATURE_ID["Jolly"],
                      "evs": {"atk": 252, "spe": 252, "hp": 4},
                      "item": "Life Orb", "ability": ""}]


def test_a_set_name_is_shown_in_chinese_when_its_words_are_known():
    assert ev_sets.label("Choice Specs") == "讲究眼镜"
    assert ev_sets.label("Utility") == "辅助"
    assert ev_sets.label("Bulky Calm Mind") == "耐久冥想"
    assert ev_sets.label("Physically Defensive") == "物防型"
    # A name no phrase covers is left as published rather than guessed at.
    assert ev_sets.label("DAT LOUD") == "DAT LOUD"


def test_a_lower_tier_answers_when_the_high_ones_do_not_list_the_species():
    raw = {"1v1": {"Gimmick": {"moves": ["Splash"], "evs": {"hp": 4}}},
           "zu": {"Filler": {"moves": ["Tackle"], "evs": {"atk": 4}}}}
    found = ev_sets._parse(raw)
    assert [spread["name"] for spread in found] == ["Filler"]


def test_a_file_with_no_format_at_all_falls_back_to_the_first_non_empty_entry():
    raw = {"1v1": {"Gimmick": {"moves": ["Splash"], "evs": {"hp": 4}}}}
    assert [spread["name"] for spread in ev_sets._parse(raw)] == ["Gimmick"]


def test_a_missing_evs_block_and_junk_values_are_ignored():
    found = ev_sets._parse({"Old": {"moves": ["Tackle"], "nature": "Serious"},
                            "Odd": {"evs": {"hp": 0, "atk": "lots", "spe": 60}}})
    assert found[0]["evs"] == {}
    assert found[1]["evs"] == {"spe": 60}


def test_the_lookup_tries_the_form_before_the_base_species():
    data = {"Rotom": {"ou": {"Base": {"evs": {"hp": 252}}}},
            "Rotom-Wash": {"ou": {"Wash": {"evs": {"spa": 252}}}}}
    assert ev_sets._keys("Rotom", "Wash")[0] == "Rotom-Wash"
    assert ev_sets._keys("Nidoran♀", "") == ["Nidoran♀", "Nidoran-F"]
    ev_sets._loaded["gen8"] = data
    assert [spread["name"] for spread in ev_sets.suggestions("swsh", "Rotom", "Wash")] == ["Wash"]
    ev_sets.forget()
    ev_sets._loaded["gen8"] = data
    assert [spread["name"] for spread in ev_sets.suggestions("swsh", "Rotom", "")] == ["Base"]


def test_a_game_without_published_sets_has_none():
    assert not ev_sets.available("pla")
    assert ev_sets.suggestions("pla", "Pikachu") == []


def test_the_file_is_downloaded_once_then_read_from_the_cache(cache, monkeypatch):
    calls = []

    def download(name):
        calls.append(name)
        return {"Pikachu": {"ou": {"Fast": {"evs": {"spe": 252, "atk": 252, "hp": 4}}}}}

    monkeypatch.setattr(ev_sets, "_download", download)
    first = ev_sets.suggestions("sv", "Pikachu")
    assert first[0]["evs"] == {"spe": 252, "atk": 252, "hp": 4}
    assert calls == ["gen9"]
    assert (cache / "gen9.json").exists()
    ev_sets.forget()      # a new session reads the file instead of asking again
    assert ev_sets.suggestions("sv", "Pikachu") == first
    assert calls == ["gen9"]


def test_a_stale_file_still_answers_when_the_download_fails(cache, monkeypatch):
    cache.mkdir(parents=True)
    path = cache / "gen8.json"
    path.write_text(json.dumps({"Pikachu": {"ou": {"Fast": {"evs": {"spe": 252}}}}}), encoding="utf-8")
    old = time.time() - ev_sets.FRESH - 60
    import os
    os.utime(path, (old, old))

    def download(name):
        raise OSError("no route to host")

    monkeypatch.setattr(ev_sets, "_download", download)
    assert ev_sets.suggestions("swsh", "Pikachu")[0]["evs"] == {"spe": 252}


def test_a_fresh_file_is_not_downloaded(cache, monkeypatch):
    cache.mkdir(parents=True)
    (cache / "gen3.json").write_text(json.dumps({"Pikachu": {"ou": {"Old": {"evs": {"hp": 4}}}}}),
                                     encoding="utf-8")

    def download(name):
        raise AssertionError("a fresh file was downloaded again")

    monkeypatch.setattr(ev_sets, "_download", download)
    assert ev_sets.suggestions("frlg", "Pikachu")[0]["evs"] == {"hp": 4}


def test_no_file_and_no_network_is_empty(cache, monkeypatch):
    monkeypatch.setattr(ev_sets, "_download", lambda name: 1 / 0)
    assert ev_sets.sets("sv") is None
    assert ev_sets.suggestions("sv", "Pikachu") == []
