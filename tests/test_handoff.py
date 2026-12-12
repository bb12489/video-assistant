import asyncio

import pytest

from va.handoff import registry, run_ladder
from va.handoff.open import open_title
from va.handoff.transport import androidtv_sender, sender_for


def run(c):
    return asyncio.run(c)


class Rec:
    def __init__(self, fail_kinds=()):
        self.sent, self.fail = [], set(fail_kinds)

    async def __call__(self, kind, value):
        if kind in self.fail:
            raise RuntimeError("boom")
        self.sent.append((kind, value))


def test_data_loads_and_has_known_apps():
    assert registry.data_version() >= 1
    assert "netflix" in registry.app_keys()
    assert registry.get_app("netflix", "androidtv")["package"] == "com.netflix.ninja"
    assert registry.get_app("netflix", "appletv") is None


def test_no_strategy_is_marked_verified():
    for k in registry.app_keys():
        for s in registry.get_app(k, "androidtv")["strategies"]:
            assert s["verified"] is False and s["last_confirmed"] is None


def test_search_level_is_tried_first_and_query_is_encoded():
    r = Rec()
    res = run(run_ladder("netflix", "androidtv", {"query": "Spider-Man: Far From Home"}, r))
    assert res.level == "search" and res.confirmed is False
    assert r.sent == [("url", "https://www.netflix.com/search?q=Spider-Man%3A%20Far%20From%20Home")]


def test_falls_to_launch_when_search_send_fails():
    r = Rec(fail_kinds={"url"})
    res = run(run_ladder("netflix", "androidtv", {"query": "x"}, r))
    assert res.level == "launch" and r.sent == [("app", "com.netflix.ninja")]
    assert [a.ok for a in res.attempts] == [False, True]


def test_missing_query_skips_search_and_launches():
    r = Rec()
    res = run(run_ladder("netflix", "androidtv", {}, r))
    assert res.level == "launch"


def test_app_without_strategies_just_launches():
    r = Rec()
    assert run(run_ladder("disney_plus", "androidtv", {"query": "x"}, r)).level == "launch"


def test_everything_failing_reports_failed():
    r = Rec(fail_kinds={"url", "app"})
    res = run(run_ladder("netflix", "androidtv", {"query": "x"}, r))
    assert res.level == "failed" and res.reason


def test_unknown_app_unsupported():
    res = run(run_ladder("nope", "androidtv", {}, Rec()))
    assert res.level == "unsupported"


def _where(flatrate, usable):
    async def w(media, tmdb):
        return {"flatrate": flatrate, "usable": usable, "attribution": "JW"}
    return w


def test_open_picks_first_usable_known_app():
    s = {"name": "Netflix", "handoff": "netflix"}
    r = Rec()
    out = run(open_title(platform="androidtv", sender=r, where=_where([s], [s]),
                         media="movie", tmdb_id=1, title="Heat"))
    assert out["status"] == "opened" and out["result"]["level"] == "search"


def test_open_unsupported_when_not_subscribed():
    s = {"name": "Netflix", "handoff": "netflix"}
    out = run(open_title(platform="androidtv", sender=Rec(), where=_where([s], []),
                         media="movie", tmdb_id=1, title="Heat"))
    assert out["status"] == "unsupported" and out["available_on"] == ["Netflix"]


def test_open_unsupported_when_nowhere():
    out = run(open_title(platform="androidtv", sender=Rec(), where=_where([], []),
                         media="movie", tmdb_id=1, title="Heat"))
    assert out["status"] == "unsupported" and "region" in out["reason"]


def test_forced_service_skips_catalog():
    async def boom(*a):
        raise AssertionError("catalog must not be called")
    out = run(open_title(platform="androidtv", sender=Rec(), where=boom, media="movie",
                         tmdb_id=1, title="x", service="disney_plus"))
    assert out["status"] == "opened" and out["result"]["level"] == "launch"


def test_sender_needs_remote_entity_and_only_androidtv_has_one():
    with pytest.raises(ValueError):
        androidtv_sender({})
    assert sender_for("techo5", {}) is None
    assert sender_for("androidtv", {"remote_entity": "media_player.tv"})[0] == "androidtv"


def test_sender_calls_ha_with_app_and_url_types(monkeypatch):
    from va import ha, playback
    calls = []

    async def fake_call(url, token, domain, service, data=None):
        calls.append((domain, service, data))

    async def alive(*a):
        return None
    monkeypatch.setattr(ha, "call_service", fake_call)
    monkeypatch.setattr(playback, "_alive_check", alive)
    send = androidtv_sender({"remote_entity": "media_player.tv_remote", "name": "TV"})
    run(send("app", "com.netflix.ninja"))
    run(send("url", "https://x/y"))
    assert calls[0][2] == {"entity_id": "media_player.tv_remote",
                           "media_content_id": "com.netflix.ninja", "media_content_type": "app"}
    assert calls[1][2]["media_content_type"] == "url"
