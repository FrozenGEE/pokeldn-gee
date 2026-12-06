"""The fork lifted the release gate: Ruby, Sapphire & Emerald show in a packaged release too, and only
`POKELDN_PREVIEW=0` hides them (scripts/pack_app.py still copies bin/, pokeldn/, docs/, config/ and
gui/assets/ only, never .git)."""
from pathlib import Path

from pokeldn.app import preview


def test_a_release_shows_them_and_the_flag_can_hide_them(tmp_path):
    checkout = tmp_path / "repo"
    (checkout / ".git").mkdir(parents=True)
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    assert preview.enabled({})
    assert preview.enabled({"POKELDN_PREVIEW": "1"})
    assert preview.enabled({"POKELDN_PREVIEW": ""})      # unset or blank: shown
    assert not preview.enabled({"POKELDN_PREVIEW": "0"})
    assert not preview.enabled({"POKELDN_PREVIEW": "no"})


def test_the_packer_never_copies_the_git_folder():
    source = (Path(__file__).resolve().parents[1] / "scripts" / "pack_app.py").read_text()
    code = chr(10).join(line.split("#", 1)[0] for line in source.splitlines())   # comments may name it
    assert ".git" not in code.replace(".github", "")
