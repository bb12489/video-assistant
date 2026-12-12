"""resolve() routes a target to the right resolver by its `kind`.

The resolvers are replaced with recording stubs, so these tests pin the
routing and the force-proxy flag mapping without needing Plex, files or
Dispatcharr.
"""
import asyncio

import pytest
from fastapi import HTTPException

from va import playback
from va.db import Player


def _run(target, **kw):
    p = Player(name="x", kind="techo5", profile_json="{}", config_json="{}")
    return asyncio.run(playback.resolve("db", "req", target, p, **kw))


@pytest.fixture
def calls(monkeypatch):
    log = []

    def stub(name):
        async def fn(*args, **kwargs):
            log.append((name, args, kwargs))
            return {"via": name}
        return fn

    for name in ("_resolve_plex", "_resolve_file", "_resolve_darr", "_resolve_darr_vod"):
        monkeypatch.setattr(playback, name, stub(name))
    return log


@pytest.mark.parametrize("kind,resolver", [
    ("plex", "_resolve_plex"), ("file", "_resolve_file"),
    ("darr", "_resolve_darr"), ("darrvod", "_resolve_darr_vod"),
])
def test_routes_by_kind(calls, kind, resolver):
    assert _run({"kind": kind}) == {"via": resolver}
    assert [c[0] for c in calls] == [resolver]


def test_unknown_kind_is_400(calls):
    with pytest.raises(HTTPException) as e:
        _run({"kind": "netflix"})
    assert e.value.status_code == 400
    assert calls == []


def test_missing_kind_is_400(calls):
    with pytest.raises(HTTPException):
        _run({})


def test_force_proxy_reaches_plex_positionally(calls):
    _run({"kind": "plex"}, audio="es", subs="en", force_proxy=True)
    _, args, kwargs = calls[0]
    assert args[4:6] == ("es", "en")
    assert args[-1] is True


def test_force_proxy_becomes_force_norm_for_files_and_vod(calls):
    _run({"kind": "file"}, force_proxy=True)
    _run({"kind": "darrvod"}, force_proxy=True)
    assert calls[0][2] == {"force_norm": True}
    assert calls[1][2] == {"force_norm": True}


def test_live_tv_ignores_audio_subs_and_proxy_flag(calls):
    _run({"kind": "darr"}, audio="es", subs="en", force_proxy=True)
    _, args, kwargs = calls[0]
    assert len(args) == 4 and kwargs == {}
