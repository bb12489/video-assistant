"""Catalog API: where a title streams, search, and the services list.

Read-only; the two settings it uses (`watchRegion`, `subscriptions`) are
saved through PUT /api/settings.
"""
from fastapi import APIRouter, Depends, HTTPException, Query

from .. import catalog
from ..auth import require_user
from ..db import User

router = APIRouter(prefix="/api/catalog", tags=["catalog"])

_MEDIA = Query("movie", pattern="^(movie|tv)$")


async def _run(coro):
    try:
        return await coro
    except catalog.NotConfigured as e:
        raise HTTPException(503, str(e))
    except catalog.CatalogError as e:
        raise HTTPException(502, str(e))


@router.get("/status")
def catalog_status(user: User = Depends(require_user)):
    return catalog.status()


@router.get("/search")
async def catalog_search(q: str = Query(min_length=1), media: str | None = Query(
        None, pattern="^(movie|tv)$"), user: User = Depends(require_user)):
    return await _run(catalog.search(q, media))


@router.get("/services")
async def catalog_services(media: str = _MEDIA, region: str | None = Query(
        None, pattern="^[A-Za-z]{2}$"), user: User = Depends(require_user)):
    return await _run(catalog.services(media, region))


@router.get("/availability")
async def catalog_availability(tmdb_id: int = Query(gt=0), media: str = _MEDIA,
                               region: str | None = Query(None, pattern="^[A-Za-z]{2}$"),
                               user: User = Depends(require_user)):
    return await _run(catalog.where_to_watch(media, tmdb_id, region))
