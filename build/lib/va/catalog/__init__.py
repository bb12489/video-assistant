"""Catalog layer: which service streams a title, and whether you subscribe.

Seerr is the primary source; TMDB read directly is the fallback (used when
Seerr is not configured or fails). The result feeds the resolver's streaming
step: it names the app to open and the title to search for. It never gives a
service's own title id.
"""
from __future__ import annotations

from .. import settings
from .base import CatalogError, CatalogProvider, NotConfigured
from .models import Availability, Service, TitleHit
from .seerr_catalog import SeerrCatalog
from .service_map import handoff_key
from .tmdb_catalog import TmdbCatalog

# TMDB's terms require crediting JustWatch for watch-provider data, and Seerr
# gets the same data from TMDB, so every answer carries this line.
ATTRIBUTION = "Streaming availability data provided by JustWatch"

__all__ = ["ATTRIBUTION", "Availability", "CatalogError", "CatalogProvider",
           "NotConfigured", "Service", "TitleHit", "region", "status",
           "search", "services", "where_to_watch", "subscribed_ids"]


def _providers() -> list[CatalogProvider]:
    """Configured sources, in priority order."""
    return [p for p in (SeerrCatalog(), TmdbCatalog()) if p.configured()]


def region(override: str | None = None) -> str:
    return (override or settings.current().get("watchRegion") or "US").upper()


def subscribed_ids() -> set[int]:
    out = set()
    for v in settings.current().get("subscriptions") or []:
        try:
            out.add(int(v))
        except (TypeError, ValueError):
            pass
    return out


def status() -> dict:
    sources = [p.name for p in _providers()]
    return {"configured": bool(sources), "sources": sources,
            "region": region(), "subscriptions": sorted(subscribed_ids()),
            "attribution": ATTRIBUTION}


async def _first(call):
    """Run `call(provider)` on each configured source until one answers.
    Returns (provider name, result). Raises NotConfigured with none set up, or
    the last CatalogError when every source failed."""
    providers = _providers()
    if not providers:
        raise NotConfigured("configura Seerr o una clave de TMDB")
    last: CatalogError | None = None
    for p in providers:
        try:
            return p.name, await call(p)
        except CatalogError as e:
            last = e
    raise last  # type: ignore[misc]


def _svc_json(s: Service, subscribed: set[int]) -> dict:
    return {"id": s.id, "name": s.name, "logo": s.logo,
            "handoff": handoff_key(s), "subscribed": s.id in subscribed}


async def search(query: str, media: str | None = None) -> dict:
    src, hits = await _first(lambda p: p.search(query, media))
    return {"source": src, "results": [
        {"media": h.media, "tmdbId": h.tmdb_id, "title": h.title, "year": h.year}
        for h in hits]}


async def services(media: str = "movie", reg: str | None = None) -> dict:
    """The services of a region, to pick which ones you subscribe to."""
    reg = region(reg)
    src, items = await _first(lambda p: p.services(media, reg))
    subs = subscribed_ids()
    return {"source": src, "region": reg, "attribution": ATTRIBUTION,
            "services": sorted((_svc_json(s, subs) for s in items),
                               key=lambda s: (not s["subscribed"], s["name"].lower()))}


async def where_to_watch(media: str, tmdb_id: int, reg: str | None = None) -> dict:
    """Where a title streams, marking the services you subscribe to.
    `usable` is the part the resolver can act on: included-with-subscription
    services you have, each with the handoff key of the app that opens it
    (None when that app is not known)."""
    reg = region(reg)
    src, av = await _first(lambda p: p.availability(media, tmdb_id, reg))
    subs = subscribed_ids()
    flatrate = [_svc_json(s, subs) for s in av.flatrate]
    return {"source": src, "media": media, "tmdbId": tmdb_id, "region": av.region,
            "link": av.link, "attribution": ATTRIBUTION,
            "flatrate": flatrate,
            "rent": [_svc_json(s, subs) for s in av.rent],
            "buy": [_svc_json(s, subs) for s in av.buy],
            "usable": [s for s in flatrate if s["subscribed"]]}
