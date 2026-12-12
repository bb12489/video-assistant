"""Open a title on a player: ask the catalog where it streams, pick a usable
app, run the ladder. Pure logic; the catalog call and the sender are passed in
so tests need no network."""
from typing import Awaitable, Callable

from . import registry
from .ladder import HandoffResult, Sender, run_ladder

WhereToWatch = Callable[[str, int], Awaitable[dict]]


async def open_title(*, platform: str, sender: Sender, where: WhereToWatch,
                     media: str, tmdb_id: int, title: str,
                     service: str | None = None) -> dict:
    """Returns {"status": "opened"|"failed"|"unsupported", "result": ..., "reason": ...}."""
    key = service
    if not key:
        av = await where(media, tmdb_id)
        usable = [s for s in av.get("usable", [])
                  if s.get("handoff") and registry.get_app(s["handoff"], platform)]
        if not usable:
            seen = [s["name"] for s in av.get("flatrate", [])]
            why = ("none of your subscribed services that have it can be opened on this player"
                   if seen else "no streaming service lists this title in your region")
            return {"status": "unsupported", "reason": why, "result": None,
                    "available_on": seen, "attribution": av.get("attribution")}
        key = usable[0]["handoff"]
    res: HandoffResult = await run_ladder(key, platform, {"query": title}, sender)
    ok = res.level not in ("failed", "unsupported")
    return {"status": "opened" if ok else ("failed" if res.level == "failed" else "unsupported"),
            "reason": res.reason, "result": res.to_json()}
