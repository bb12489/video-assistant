"""Characterization tests for the direct-play decision.

These pin down what players.can_direct_play and its helpers do today, so the
provider refactor (and anything after it) can be checked against them.
"""
import pytest

from va import landmines, players
from va.db import Player


def player(kind: str, **kw) -> Player:
    return Player(name=kind, kind=kind, profile_json="{}", config_json="{}", **kw)


def media(container="mp4", vcodec="h264", acodec="aac", width=1280, bit_depth=8):
    return {
        "videoCodec": vcodec,
        "audioCodec": acodec,
        "width": width,
        "parts": [{"container": container,
                   "video_streams": [{"bitDepth": bit_depth}]}],
    }


@pytest.mark.parametrize("raw,expected", [
    ("matroska,webm", "mkv"), ("mkv", "mkv"), ("MKV", "mkv"),
    ("webm", "webm"), ("mov", "mov"), ("m4v", "m4v"),
    ("mp4", "mp4"), ("mov,mp4,m4a,3gp,3g2,mj2", "mp4"),
    ("mpegts", "ts"), ("ts", "ts"), ("tsv", "ts"),
    ("avi", "avi"), ("wmv", "wmv"),
    ("", ""), (None, ""), ("hls", ""), ("applehttp", ""),
])
def test_norm_container(raw, expected):
    assert players.norm_container(raw) == expected


def test_container_ok_unknown_never_direct():
    p = player("techo5")
    assert players.container_ok(p, "mkv")
    assert not players.container_ok(p, "avi")
    assert not players.container_ok(p, "")


def test_techo5_direct_h264_aac_mkv():
    assert players.can_direct_play(player("techo5"), media("mkv"))


def test_techo5_rejects_avi_even_with_known_codecs():
    # Xvid + AC-3 in AVI: codecs are on the list, the container is not
    m = media("avi", vcodec="mpeg4", acodec="ac3")
    assert not players.can_direct_play(player("techo5"), m)


def test_rejects_ten_bit_h264():
    assert not players.can_direct_play(player("techo5"), media(bit_depth=10))


def test_techo5_width_limit():
    assert players.can_direct_play(player("techo5"), media(width=1920))
    assert not players.can_direct_play(player("techo5"), media(width=3840))


def test_browser_allows_4k_h264_but_not_hevc():
    b = player("browser")
    assert players.can_direct_play(b, media(width=3840))
    assert not players.can_direct_play(b, media(vcodec="hevc"))


def test_browser_does_not_demux_ts():
    assert not players.can_direct_play(player("browser"), media("ts"))


def test_ha_is_conservative_on_audio():
    ha = player("ha")
    assert players.can_direct_play(ha, media("mp4", acodec="aac"))
    assert not players.can_direct_play(ha, media("mp4", acodec="ac3"))


@pytest.mark.parametrize("kind", ["generic", "group"])
def test_proxy_only_kinds_never_direct(kind):
    assert not players.can_direct_play(player(kind), media())


def test_landmine_blocks_direct(monkeypatch):
    p = player("techo5")
    assert players.can_direct_play(p, media("mkv"))
    monkeypatch.setattr(landmines, "hit", lambda kind, container, vcodec="": True)
    assert not players.can_direct_play(p, media("mkv"))


def test_old_cached_profile_without_containers_is_not_blocked():
    p = Player(name="old", kind="techo5", config_json="{}", profile_json=(
        '{"direct_video": ["h264"], "direct_audio": ["aac"], "max_width": 1920}'))
    assert players.can_direct_play(p, media("avi"))
