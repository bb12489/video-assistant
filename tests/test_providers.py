"""The provider registries."""
import asyncio

import pytest

from va import playback, players
from va.db import Player
from va.providers import (SourceProvider, register_player_kind, register_source,
                          registry, source_for, source_kinds)


def test_builtin_sources_registered():
    assert set(source_kinds()) == {"plex", "file", "darr", "darrvod", "camera"}
    for kind in source_kinds():
        assert source_for(kind).kind == kind


def test_source_for_unknown_or_missing_kind_is_none():
    assert source_for("netflix") is None
    assert source_for(None) is None
    assert source_for("") is None


def test_duplicate_source_registration_is_refused():
    class Again(SourceProvider):
        kind = "plex"

        async def resolve(self, *a, **kw):
            return {}

    with pytest.raises(ValueError):
        register_source(Again())


def test_custom_source_is_routed_by_resolve(monkeypatch):
    class Demo(SourceProvider):
        kind = "demo"

        async def resolve(self, db, request, target, player, audio="", subs="",
                          caps=None, force_proxy=False):
            return {"url": "http://x/demo", "via": "demo", "force": force_proxy}

    monkeypatch.setitem(registry._sources, "demo", Demo())
    p = Player(name="x", kind="techo5", profile_json="{}", config_json="{}")
    out = asyncio.run(playback.resolve(None, None, {"kind": "demo"}, p,
                                       force_proxy=True))
    assert out == {"url": "http://x/demo", "via": "demo", "force": True}


def test_players_profiles_is_the_live_registry_table():
    assert players.PROFILES is registry.PLAYER_PROFILES


def test_newly_registered_player_kind_appears_in_profiles(monkeypatch):
    monkeypatch.setattr(registry, "PLAYER_PROFILES", dict(registry.PLAYER_PROFILES))
    register_player_kind("androidtv-test", {"label": "Test"})
    assert registry.PLAYER_PROFILES["androidtv-test"] == {"label": "Test"}


def test_duplicate_player_kind_is_refused():
    with pytest.raises(ValueError):
        register_player_kind("techo5", {})
