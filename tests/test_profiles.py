"""Player profile table and the helpers that read it."""
import json
from pathlib import Path

import pytest

from va import players
from va.db import Player

GOLDEN = Path(__file__).parent / "golden" / "profiles.json"
REQUIRED = {"label", "direct_video", "direct_audio", "direct_containers",
            "max_width", "maxh", "darr_norm"}


def test_profiles_match_golden_snapshot():
    """The profile table must not change by accident. If you change a
    profile on purpose, regenerate tests/golden/profiles.json."""
    assert players.PROFILES == json.loads(GOLDEN.read_text())


def test_every_profile_has_required_keys():
    for kind, prof in players.PROFILES.items():
        assert REQUIRED <= set(prof), kind


def test_profile_of_falls_back_to_generic_for_unknown_kind():
    p = Player(name="x", kind="no-such-kind", profile_json="{}", config_json="{}")
    assert players.profile_of(p) is players.PROFILES["generic"]


def test_profile_of_prefers_cached_profile_json():
    p = Player(name="x", kind="techo5", config_json="{}",
               profile_json=json.dumps({"label": "cached"}))
    assert players.profile_of(p)["label"] == "cached"


def test_darr_norm_user_override_wins():
    p = Player(name="x", kind="techo5", profile_json="{}",
               config_json=json.dumps({"darr_norm": {"vh": 480}}))
    norm = players.darr_norm_of(p)
    assert norm["vh"] == 480
    assert norm["ab"] == players.PROFILES["techo5"]["darr_norm"]["ab"]


def test_clean_darr_norm_accepts_valid_and_rejects_bad():
    assert players.clean_darr_norm({"vh": "540", "vb": "2200K", "ac": 2}) == {
        "vh": 540, "vb": "2200k", "ac": 2}
    for bad in ({"vh": 5000}, {"vh": "abc"}, {"vb": "fast"}, {"ac": 3}):
        with pytest.raises(ValueError):
            players.clean_darr_norm(bad)
