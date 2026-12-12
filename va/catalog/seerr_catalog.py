"""Catalog from Seerr (the Overseerr/Jellyseerr successor).

Seerr's /movie/{id} and /tv/{id} already carry `watchProviders` per country
(flatrate and buy; it drops TMDB's rent list), and /search turns a title into
a TMDB id. Auth is the X-Api-Key header on {seerrUrl}/api/v1. This uses the
same `seerrUrl`/`seerrApiKey` settings as the request button in `va.seerr`.
"""
from __future__ import annotations

import httpx

from .. import settings
from .base import CatalogError, CatalogProvider
from .models import Availability, Service, TitleHit


def _services(items) -> list[Service]:
    return [Service(int(i["id"]), str(i.get("name") or ""), str(i.get("logoPath") or ""))
            for i in (items or []) if i.get("id") is not None]


class SeerrCatalog(CatalogProvider):
    name = "seerr"

    def __init__(self, transport: httpx.AsyncBaseTransport | None = None):
        self._transport = transport      # tests inject a fake

    def configured(self) -> bool:
        s = settings.current()
        return bool((s.get("seerrUrl") or "").strip()
                    and (s.get("seerrApiKey") or "").strip())

    async def _get(self, path: str, params: dict | None = None):
        s = settings.current()
        base = (s.get("seerrUrl") or "").strip().rstrip("/")
        key = (s.get("seerrApiKey") or "").strip()
        try:
            async with httpx.AsyncClient(timeout=10, transport=self._transport) as c:
                r = await c.get(f"{base}/api/v1{path}", params=params,
                                headers={"X-Api-Key": key})
        except httpx.HTTPError as e:
            raise CatalogError(f"Seerr no responde ({e.__class__.__name__})")
        if r.status_code >= 400:
            raise CatalogError(f"Seerr {r.status_code} en {path}")
        try:
            return r.json()
        except ValueError:
            raise CatalogError("Seerr devolvió algo que no es JSON")

    async def search(self, query: str, media: str | None = None) -> list[TitleHit]:
        d = await self._get("/search", {"query": query})
        out = []
        for r in (d or {}).get("results") or []:
            m = r.get("mediaType")
            if m not in ("movie", "tv") or (media and m != media):
                continue
            title = r.get("title") or r.get("name") or ""
            date = r.get("releaseDate") or r.get("firstAirDate") or ""
            if r.get("id") is not None and title:
                out.append(TitleHit(m, int(r["id"]), title, date[:4]))
        return out[:10]

    async def availability(self, media: str, tmdb_id: int, region: str) -> Availability:
        d = await self._get(f"/{media}/{tmdb_id}")
        region = region.upper()
        for wp in (d or {}).get("watchProviders") or []:
            if (wp.get("iso_3166_1") or "").upper() == region:
                return Availability(region, wp.get("link") or "",
                                    flatrate=_services(wp.get("flatrate")),
                                    buy=_services(wp.get("buy")))
        return Availability(region)

    async def services(self, media: str, region: str) -> list[Service]:
        path = "/watchproviders/movies" if media == "movie" else "/watchproviders/tv"
        return _services(await self._get(path, {"watchRegion": region.upper()}))
