"""Catalog straight from TMDB, for installs without Seerr.

Uses `tmdbApiKey` (the same key the metadata module uses). TMDB's watch
provider data comes from JustWatch, and TMDB's terms require crediting
JustWatch (see `va.catalog.ATTRIBUTION`); it is not full deep links, only
which service has the title.
"""
from __future__ import annotations

import httpx

from .. import settings
from .base import CatalogError, CatalogProvider
from .models import Availability, Service, TitleHit

TMDB_API = "https://api.themoviedb.org/3"


def _services(items) -> list[Service]:
    return [Service(int(i["provider_id"]), str(i.get("provider_name") or ""),
                    str(i.get("logo_path") or ""))
            for i in (items or []) if i.get("provider_id") is not None]


class TmdbCatalog(CatalogProvider):
    name = "tmdb"

    def __init__(self, transport: httpx.AsyncBaseTransport | None = None):
        self._transport = transport

    def configured(self) -> bool:
        return bool((settings.current().get("tmdbApiKey") or "").strip())

    async def _get(self, path: str, params: dict | None = None):
        key = (settings.current().get("tmdbApiKey") or "").strip()
        try:
            async with httpx.AsyncClient(timeout=10, transport=self._transport) as c:
                r = await c.get(f"{TMDB_API}{path}",
                                params={**(params or {}), "api_key": key})
        except httpx.HTTPError as e:
            raise CatalogError(f"TMDB no responde ({e.__class__.__name__})")
        if r.status_code >= 400:
            raise CatalogError(f"TMDB {r.status_code} en {path}")
        try:
            return r.json()
        except ValueError:
            raise CatalogError("TMDB devolvió algo que no es JSON")

    async def search(self, query: str, media: str | None = None) -> list[TitleHit]:
        d = await self._get("/search/multi", {"query": query})
        out = []
        for r in (d or {}).get("results") or []:
            m = r.get("media_type")
            if m not in ("movie", "tv") or (media and m != media):
                continue
            title = r.get("title") or r.get("name") or ""
            date = r.get("release_date") or r.get("first_air_date") or ""
            if r.get("id") is not None and title:
                out.append(TitleHit(m, int(r["id"]), title, date[:4]))
        return out[:10]

    async def availability(self, media: str, tmdb_id: int, region: str) -> Availability:
        d = await self._get(f"/{media}/{tmdb_id}/watch/providers")
        r = ((d or {}).get("results") or {}).get(region.upper())
        if not r:
            return Availability(region.upper())
        return Availability(region.upper(), r.get("link") or "",
                            flatrate=_services(r.get("flatrate")),
                            rent=_services(r.get("rent")),
                            buy=_services(r.get("buy")))

    async def services(self, media: str, region: str) -> list[Service]:
        d = await self._get(f"/watch/providers/{media}",
                            {"watch_region": region.upper()})
        return _services((d or {}).get("results"))
