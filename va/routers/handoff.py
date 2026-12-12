"""Handoff API: which apps can be opened, and open a title in one on a player."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session

from .. import catalog, handoff, players
from ..auth import require_user
from ..db import Player, User, get_session
from ..handoff import registry
from ..handoff.open import open_title
from ..handoff.transport import sender_for

router = APIRouter(prefix="/api/handoff", tags=["handoff"])


class OpenIn(BaseModel):
    player_id: int
    media: str = Field("movie", pattern="^(movie|tv)$")
    tmdb_id: int = Field(gt=0)
    title: str = Field(min_length=1)
    service: str | None = None   # force an app key, skipping the catalog lookup


@router.get("/apps")
def apps(user: User = Depends(require_user)):
    return {"dataVersion": registry.data_version(),
            "apps": [{"key": k, "platforms": registry.platforms_of(k)}
                     for k in handoff.app_keys()]}


@router.post("/open")
async def open_(body: OpenIn, user: User = Depends(require_user),
                db: Session = Depends(get_session)):
    p = db.get(Player, body.player_id)
    if not p:
        raise HTTPException(404, "player not found")
    try:
        found = sender_for(p.kind, {**players.config_of(p), "name": p.name})
    except ValueError as e:
        raise HTTPException(409, str(e))
    if not found:
        return {"status": "unsupported", "result": None,
                "reason": f"handoff is not available for {p.kind} players yet"}
    platform, send = found
    if body.service and not registry.get_app(body.service, platform):
        raise HTTPException(400, f"unknown app {body.service!r} for {platform}")
    try:
        return await open_title(
            platform=platform, sender=send, where=catalog.where_to_watch,
            media=body.media, tmdb_id=body.tmdb_id, title=body.title,
            service=body.service)
    except catalog.NotConfigured as e:
        raise HTTPException(503, str(e))
    except catalog.CatalogError as e:
        raise HTTPException(502, str(e))
