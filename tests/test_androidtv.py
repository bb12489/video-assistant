"""Android TV: a Cast entity paired with its Android TV Remote entity."""
import asyncio
import json

import pytest
from sqlmodel import Session, SQLModel, create_engine, select

from va import ha, hadiscover, playback, players
from va.db import Player


def st(eid, name, state="idle"):
    return {"entity_id": eid, "state": state,
            "attributes": {"friendly_name": name, "supported_features": 1}}


def by_name(cands):
    return {c["name"]: c for c in cands}


def test_cast_paired_with_remote_by_name_is_androidtv():
    states = [st("media_player.living_tv", "Living Room TV"),
              st("media_player.living_room_tv_remote", "Living Room TV")]
    plat = {"media_player.living_tv": "cast",
            "media_player.living_room_tv_remote": "androidtv_remote"}
    c = by_name(hadiscover._media_players(states, (), {}, plat))
    assert list(c) == ["Living Room TV"]
    tv = c["Living Room TV"]
    assert tv["kind"] == "androidtv"
    assert tv["config"]["media_player_entity"] == "media_player.living_tv"
    assert tv["config"]["remote_entity"] == "media_player.living_room_tv_remote"


def test_pairing_by_name_ignores_case_and_spaces():
    states = [st("media_player.a", "Bus TV"), st("media_player.b", " bus tv ")]
    plat = {"media_player.a": "cast", "media_player.b": "androidtv_remote"}
    out = hadiscover._media_players(states, (), {}, plat)
    assert [c["kind"] for c in out] == ["androidtv"]


def test_pairing_by_registry_device_when_names_differ():
    states = [st("media_player.cast_x", "Bedroom"),
              st("media_player.remote_x", "BRAVIA 4K")]
    plat = {"media_player.cast_x": "cast", "media_player.remote_x": "androidtv_remote"}
    dev = {"media_player.cast_x": "dev1", "media_player.remote_x": "dev1"}
    out = hadiscover._media_players(states, (), dev, plat)
    assert [(c["name"], c["kind"]) for c in out] == [("Bedroom", "androidtv")]
    assert out[0]["config"]["remote_entity"] == "media_player.remote_x"


def test_remote_alone_is_not_offered_because_it_cannot_play_urls():
    states = [st("media_player.remote_only", "Den TV")]
    plat = {"media_player.remote_only": "androidtv_remote"}
    assert hadiscover._media_players(states, (), {}, plat) == []


def test_adb_androidtv_platform_is_also_not_offered_alone():
    states = [st("media_player.adb_tv", "Garage TV")]
    assert hadiscover._media_players(states, (), {}, {"media_player.adb_tv": "androidtv"}) == []


def test_cast_alone_stays_generic_ha():
    out = hadiscover._media_players([st("media_player.nest", "Kitchen")], (), {},
                                    {"media_player.nest": "cast"})
    assert [c["kind"] for c in out] == ["ha"]
    assert "remote_entity" not in out[0]["config"]


def test_unavailable_remote_does_not_pair():
    states = [st("media_player.c", "TV"), st("media_player.r", "TV", state="unavailable")]
    plat = {"media_player.c": "cast", "media_player.r": "androidtv_remote"}
    assert [c["kind"] for c in hadiscover._media_players(states, (), {}, plat)] == ["ha"]


def test_without_registry_info_nothing_changes():
    states = [st("media_player.a", "TV"), st("media_player.b", "Other")]
    assert [c["kind"] for c in hadiscover._media_players(states, ())] == ["ha", "ha"]


def test_androidtv_profile_is_conservative():
    prof = players.PROFILES["androidtv"]
    assert prof["stream_fmt"] == "mp4"
    assert prof["direct_video"] == ["h264"]
    assert "mkv" not in prof["direct_containers"]    # Cast default receiver
    assert "ts" not in prof["direct_containers"]


def test_stream_fmt_defaults_to_ts_and_androidtv_uses_mp4():
    mk = lambda kind: Player(name=kind, kind=kind, profile_json="{}", config_json="{}")  # noqa: E731
    for kind in ("techo5", "ha", "generic", "group"):
        assert players.stream_fmt(mk(kind)) == "ts"
    assert players.stream_fmt(mk("androidtv")) == "mp4"


def test_seek_restart_url_keeps_the_players_format():
    def started(kind):
        p = Player(name=kind, kind=kind, profile_json="{}", config_json="{}")
        r = {"url": "http://va/files/1/movie.mkv", "title": "x", "via": "file"}
        out = asyncio.run(playback._started(None, None, {}, p, r, 120, "", "", None))
        return out["url"]

    assert "&fmt=ts" in started("techo5")
    assert "&fmt=mp4" in started("androidtv")


# --- discovery against a fake Home Assistant ---------------------------------

@pytest.fixture
def fake_ha(monkeypatch):
    state = {"states": [], "registry": []}
    monkeypatch.setattr(ha, "ha_url", lambda: "http://ha")
    monkeypatch.setattr(ha, "ha_token", lambda: "tok")

    async def get_states(*a): return state["states"]
    async def get_services(*a): return {}
    async def get_entity_registry(*a): return state["registry"]
    async def get_device_registry(*a): return []

    monkeypatch.setattr(ha, "get_states", get_states)
    monkeypatch.setattr(ha, "get_services", get_services)
    monkeypatch.setattr(ha, "get_entity_registry", get_entity_registry)
    monkeypatch.setattr(ha, "get_device_registry", get_device_registry)
    return state


@pytest.fixture
def db():
    engine = create_engine("sqlite://")
    SQLModel.metadata.create_all(engine)
    with Session(engine) as s:
        yield s


def _tv_world(fake_ha):
    fake_ha["states"] = [st("media_player.tv_cast", "Living Room TV"),
                         st("media_player.tv_remote", "Living Room TV")]
    fake_ha["registry"] = [{"entity_id": "media_player.tv_cast", "platform": "cast"},
                           {"entity_id": "media_player.tv_remote",
                            "platform": "androidtv_remote"}]


def test_discover_creates_androidtv_player(fake_ha, db):
    _tv_world(fake_ha)
    assert asyncio.run(hadiscover.discover(db)) == 1
    p = db.exec(select(Player)).one()
    cfg = json.loads(p.config_json)
    assert (p.name, p.kind) == ("Living Room TV", "androidtv")
    assert json.loads(p.profile_json) == players.PROFILES["androidtv"]
    assert cfg["media_player_entity"] == "media_player.tv_cast"
    assert cfg["remote_entity"] == "media_player.tv_remote"
    # a second sweep finds nothing new and does not duplicate
    assert asyncio.run(hadiscover.discover(db)) == 0
    assert len(db.exec(select(Player)).all()) == 1


def test_discover_upgrades_existing_ha_player_and_keeps_user_overrides(fake_ha, db):
    _tv_world(fake_ha)
    db.add(Player(name="Living Room TV", kind="ha",
                  profile_json=json.dumps(players.PROFILES["ha"]),
                  config_json=json.dumps({"media_player_entity": "media_player.tv_cast",
                                          "ha_name": "Living Room TV",
                                          "darr_norm": {"vh": 480}})))
    db.commit()
    asyncio.run(hadiscover.discover(db))
    p = db.exec(select(Player)).one()
    cfg = json.loads(p.config_json)
    assert p.kind == "androidtv"
    assert json.loads(p.profile_json)["stream_fmt"] == "mp4"
    assert cfg["remote_entity"] == "media_player.tv_remote"
    assert cfg["darr_norm"] == {"vh": 480}          # user override survives


def test_discover_does_not_make_a_player_out_of_the_remote_alone(fake_ha, db):
    fake_ha["states"] = [st("media_player.tv_remote", "Den TV")]
    fake_ha["registry"] = [{"entity_id": "media_player.tv_remote",
                            "platform": "androidtv_remote"}]
    assert asyncio.run(hadiscover.discover(db)) == 0
    assert db.exec(select(Player)).all() == []
