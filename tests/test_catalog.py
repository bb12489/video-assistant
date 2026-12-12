"""Catalog layer: Seerr and TMDB sources, the facade, the service mapping,
the settings and the API. HTTP is faked with httpx.MockTransport."""
import asyncio

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, SQLModel, create_engine

from va import catalog, settings
from va.auth import require_user
from va.catalog import service_map as svc_map
from va.catalog.base import CatalogError, NotConfigured
from va.catalog.models import Service
from va.catalog.seerr_catalog import SeerrCatalog
from va.catalog.tmdb_catalog import TmdbCatalog


def run(coro):
    return asyncio.run(coro)


def cfg(monkeypatch, **kw):
    monkeypatch.setattr(settings, "_cur", {**settings.DEFAULTS, **kw})


def transport(handler):
    return httpx.MockTransport(handler)


SEERR = dict(seerrUrl="http://seerr:5055/", seerrApiKey="KEY")
TMDB = dict(tmdbApiKey="TKEY")

MOVIE_WP = [
    {"iso_3166_1": "US", "link": "https://www.themoviedb.org/movie/1/watch?locale=US",
     "flatrate": [{"id": 8, "name": "Netflix", "logoPath": "/n.jpg"},
                  {"id": 337, "name": "Disney Plus", "logoPath": "/d.jpg"}],
     "buy": [{"id": 2, "name": "Apple TV Store"}]},
    {"iso_3166_1": "ES", "flatrate": [{"id": 8, "name": "Netflix"}], "buy": []},
]


# --- Seerr ----------------------------------------------------------------

def test_seerr_not_configured_by_default(monkeypatch):
    cfg(monkeypatch)
    assert not SeerrCatalog().configured()
    cfg(monkeypatch, seerrUrl="http://x")          # url but no key
    assert not SeerrCatalog().configured()


def test_seerr_availability_uses_api_key_and_picks_region(monkeypatch):
    cfg(monkeypatch, **SEERR)
    seen = {}

    def handler(req):
        seen["url"], seen["key"] = str(req.url), req.headers.get("x-api-key")
        return httpx.Response(200, json={"id": 603, "watchProviders": MOVIE_WP})

    av = run(SeerrCatalog(transport(handler)).availability("movie", 603, "us"))
    assert seen == {"url": "http://seerr:5055/api/v1/movie/603", "key": "KEY"}
    assert av.region == "US"
    assert [s.name for s in av.flatrate] == ["Netflix", "Disney Plus"]
    assert [s.id for s in av.buy] == [2]
    assert av.rent == []                  # Seerr does not pass TMDB's rent list
    assert av.link.endswith("locale=US")


def test_seerr_region_without_data_is_empty_not_an_error(monkeypatch):
    cfg(monkeypatch, **SEERR)
    h = lambda req: httpx.Response(200, json={"watchProviders": MOVIE_WP})  # noqa: E731
    av = run(SeerrCatalog(transport(h)).availability("movie", 1, "JP"))
    assert av.region == "JP" and av.flatrate == [] and av.buy == []


def test_seerr_title_without_watch_providers_is_empty(monkeypatch):
    cfg(monkeypatch, **SEERR)
    h = lambda req: httpx.Response(200, json={"id": 5})  # noqa: E731
    assert run(SeerrCatalog(transport(h)).availability("tv", 5, "US")).flatrate == []


def test_seerr_search_keeps_movies_and_tv_only(monkeypatch):
    cfg(monkeypatch, **SEERR)
    body = {"results": [
        {"id": 83867, "mediaType": "tv", "name": "Andor", "firstAirDate": "2022-09-21"},
        {"id": 1, "mediaType": "person", "name": "Andor Someone"},
        {"id": 2, "mediaType": "movie", "title": "Andor Movie", "releaseDate": "1999-01-01"},
        {"id": 3, "mediaType": "tv"},                      # no title: dropped
    ]}
    params = {}

    def handler(req):
        params.update(dict(req.url.params))
        return httpx.Response(200, json=body)

    c = SeerrCatalog(transport(handler))
    hits = run(c.search("Andor"))
    assert params == {"query": "Andor"}
    assert [(h.media, h.tmdb_id, h.title, h.year) for h in hits] == [
        ("tv", 83867, "Andor", "2022"), ("movie", 2, "Andor Movie", "1999")]
    assert [h.tmdb_id for h in run(c.search("Andor", "tv"))] == [83867]


def test_seerr_services_passes_region(monkeypatch):
    cfg(monkeypatch, **SEERR)
    seen = {}

    def handler(req):
        seen.update(path=req.url.path, params=dict(req.url.params))
        return httpx.Response(200, json=[{"id": 8, "name": "Netflix", "logoPath": "/n"}])

    out = run(SeerrCatalog(transport(handler)).services("tv", "es"))
    assert seen == {"path": "/api/v1/watchproviders/tv", "params": {"watchRegion": "ES"}}
    assert out == [Service(8, "Netflix", "/n")]


@pytest.mark.parametrize("response", [
    httpx.Response(500), httpx.Response(401), httpx.Response(200, text="<html>"),
])
def test_seerr_bad_responses_become_catalog_errors(monkeypatch, response):
    cfg(monkeypatch, **SEERR)
    with pytest.raises(CatalogError):
        run(SeerrCatalog(transport(lambda req: response)).availability("movie", 1, "US"))


def test_seerr_network_failure_becomes_catalog_error(monkeypatch):
    cfg(monkeypatch, **SEERR)

    def boom(req):
        raise httpx.ConnectError("down")

    with pytest.raises(CatalogError):
        run(SeerrCatalog(transport(boom)).search("x"))


# --- TMDB -----------------------------------------------------------------

TMDB_WP = {"id": 603, "results": {
    "US": {"link": "https://tmdb/watch", "flatrate": [
        {"provider_id": 8, "provider_name": "Netflix", "logo_path": "/n"}],
        "rent": [{"provider_id": 3, "provider_name": "Google Play Movies"}],
        "buy": [{"provider_id": 2, "provider_name": "Apple TV Store"}]}}}


def test_tmdb_availability_includes_rent(monkeypatch):
    cfg(monkeypatch, **TMDB)
    seen = {}

    def handler(req):
        seen.update(path=req.url.path, key=req.url.params.get("api_key"))
        return httpx.Response(200, json=TMDB_WP)

    av = run(TmdbCatalog(transport(handler)).availability("movie", 603, "US"))
    assert seen == {"path": "/3/movie/603/watch/providers", "key": "TKEY"}
    assert [s.name for s in av.flatrate] == ["Netflix"]
    assert [s.name for s in av.rent] == ["Google Play Movies"]
    assert [s.name for s in av.buy] == ["Apple TV Store"]


def test_tmdb_missing_region_is_empty(monkeypatch):
    cfg(monkeypatch, **TMDB)
    h = lambda req: httpx.Response(200, json=TMDB_WP)  # noqa: E731
    assert run(TmdbCatalog(transport(h)).availability("movie", 603, "JP")).flatrate == []


def test_tmdb_search_and_services(monkeypatch):
    cfg(monkeypatch, **TMDB)

    def handler(req):
        if req.url.path.endswith("/search/multi"):
            return httpx.Response(200, json={"results": [
                {"id": 9, "media_type": "movie", "title": "Dune", "release_date": "2021-10-22"},
                {"id": 7, "media_type": "person", "name": "Someone"}]})
        assert req.url.params["watch_region"] == "US"
        return httpx.Response(200, json={"results": [
            {"provider_id": 337, "provider_name": "Disney Plus", "logo_path": "/d"}]})

    c = TmdbCatalog(transport(handler))
    assert [(h.tmdb_id, h.year) for h in run(c.search("Dune"))] == [(9, "2021")]
    assert run(c.services("movie", "us")) == [Service(337, "Disney Plus", "/d")]


# --- service mapping ------------------------------------------------------

@pytest.mark.parametrize("name,key", [
    ("Netflix", "netflix"), ("Disney Plus", "disney_plus"), ("Disney+", "disney_plus"),
    ("DISNEY PLUS", "disney_plus"), ("Max", "max"), ("HBO Max", "max"),
    ("Amazon Prime Video", "prime_video"), ("Apple TV+", "apple_tv_plus"),
    ("Paramount Plus", "paramount_plus"), ("Hulu", "hulu"),
    ("Some Local Channel", None), ("", None),
])
def test_handoff_key_by_name(name, key):
    assert svc_map.handoff_key(Service(1, name)) == key


def test_known_id_wins_over_name(monkeypatch):
    monkeypatch.setitem(svc_map.KNOWN_IDS, 999, "netflix")
    assert svc_map.handoff_key(Service(999, "Weird Name")) == "netflix"


# --- facade ---------------------------------------------------------------

def both(monkeypatch, seerr_handler, tmdb_handler):
    """Facade wired to fake transports, in Seerr-then-TMDB order."""
    cfg(monkeypatch, subscriptions=["337"], watchRegion="US", **SEERR, **TMDB)
    provs = [SeerrCatalog(transport(seerr_handler)), TmdbCatalog(transport(tmdb_handler))]
    monkeypatch.setattr(catalog, "_providers", lambda: [p for p in provs if p.configured()])


def test_where_to_watch_marks_subscriptions_and_usable(monkeypatch):
    both(monkeypatch,
         lambda r: httpx.Response(200, json={"watchProviders": MOVIE_WP}),
         lambda r: httpx.Response(500))
    out = run(catalog.where_to_watch("movie", 603))
    assert out["source"] == "seerr" and out["region"] == "US"
    assert out["attribution"] == catalog.ATTRIBUTION
    nf, dp = out["flatrate"]
    assert (nf["name"], nf["handoff"], nf["subscribed"]) == ("Netflix", "netflix", False)
    assert (dp["name"], dp["handoff"], dp["subscribed"]) == ("Disney Plus", "disney_plus", True)
    assert [s["name"] for s in out["usable"]] == ["Disney Plus"]
    assert out["buy"][0]["handoff"] is None            # Apple TV Store: no app mapping


def test_unsubscribed_title_has_nothing_usable(monkeypatch):
    cfg(monkeypatch, subscriptions=[], **SEERR)
    monkeypatch.setattr(catalog, "_providers", lambda: [SeerrCatalog(transport(
        lambda r: httpx.Response(200, json={"watchProviders": MOVIE_WP})))])
    assert run(catalog.where_to_watch("movie", 1))["usable"] == []


def test_falls_back_to_tmdb_when_seerr_fails(monkeypatch):
    both(monkeypatch, lambda r: httpx.Response(500),
         lambda r: httpx.Response(200, json=TMDB_WP))
    out = run(catalog.where_to_watch("movie", 603))
    assert out["source"] == "tmdb"
    assert [s["name"] for s in out["rent"]] == ["Google Play Movies"]


def test_all_sources_failing_raises_the_last_error(monkeypatch):
    both(monkeypatch, lambda r: httpx.Response(500), lambda r: httpx.Response(401))
    with pytest.raises(CatalogError, match="TMDB 401"):
        run(catalog.where_to_watch("movie", 1))


def test_nothing_configured_raises_not_configured(monkeypatch):
    cfg(monkeypatch)
    with pytest.raises(NotConfigured):
        run(catalog.where_to_watch("movie", 1))
    assert catalog.status()["configured"] is False


def test_region_override_and_default(monkeypatch):
    cfg(monkeypatch, watchRegion="ES")
    assert catalog.region() == "ES" and catalog.region("fr") == "FR"


def test_services_list_puts_subscribed_first(monkeypatch):
    cfg(monkeypatch, subscriptions=["337"], **SEERR)
    monkeypatch.setattr(catalog, "_providers", lambda: [SeerrCatalog(transport(
        lambda r: httpx.Response(200, json=[
            {"id": 8, "name": "Netflix"}, {"id": 337, "name": "Disney Plus"},
            {"id": 15, "name": "Hulu"}])))])
    names = [s["name"] for s in run(catalog.services("movie"))["services"]]
    assert names == ["Disney Plus", "Hulu", "Netflix"]


# --- settings -------------------------------------------------------------

@pytest.fixture
def db():
    engine = create_engine("sqlite://")
    SQLModel.metadata.create_all(engine)
    with Session(engine) as s:
        yield s


def test_subscriptions_setting_is_cleaned(db):
    out = settings.save(db, {"subscriptions": ["337", 8, "8", "junk", None, 15.0]})
    assert out["subscriptions"] == ["8", "15", "337"]
    assert settings.load(db)["subscriptions"] == ["8", "15", "337"]   # persisted
    assert settings.save(db, {"subscriptions": "not a list"})["subscriptions"] == []


def test_watch_region_setting_is_validated(db):
    assert settings.save(db, {"watchRegion": "es"})["watchRegion"] == "ES"
    assert settings.save(db, {"watchRegion": "Spain"})["watchRegion"] == "US"
    assert settings.save(db, {"watchRegion": ""})["watchRegion"] == "US"


def test_defaults_do_not_get_shared_between_saves(db):
    settings.save(db, {"subscriptions": [1]})
    assert settings.DEFAULTS["subscriptions"] == []


# --- API --------------------------------------------------------------------

@pytest.fixture
def client():
    from va.server import app
    app.dependency_overrides[require_user] = lambda: object()
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_api_status_when_unconfigured(client, monkeypatch):
    cfg(monkeypatch)
    r = client.get("/api/catalog/status")
    assert r.status_code == 200 and r.json()["configured"] is False


def test_api_availability_unconfigured_is_503(client, monkeypatch):
    cfg(monkeypatch)
    assert client.get("/api/catalog/availability?tmdb_id=603").status_code == 503


def test_api_availability_ok_and_upstream_failure_is_502(client, monkeypatch):
    cfg(monkeypatch, subscriptions=["8"], **SEERR)
    ok = lambda r: httpx.Response(200, json={"watchProviders": MOVIE_WP})  # noqa: E731
    monkeypatch.setattr(catalog, "_providers", lambda: [SeerrCatalog(transport(ok))])
    r = client.get("/api/catalog/availability?tmdb_id=603&media=movie&region=us")
    assert r.status_code == 200
    assert [s["name"] for s in r.json()["usable"]] == ["Netflix"]
    monkeypatch.setattr(catalog, "_providers", lambda: [SeerrCatalog(
        transport(lambda r: httpx.Response(500)))])
    assert client.get("/api/catalog/availability?tmdb_id=603").status_code == 502


@pytest.mark.parametrize("qs", ["tmdb_id=0", "tmdb_id=1&media=book", "tmdb_id=1&region=USA"])
def test_api_rejects_bad_parameters(client, qs):
    assert client.get(f"/api/catalog/availability?{qs}").status_code == 422
