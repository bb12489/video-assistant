"""The ladder: pick the best level the data offers for this input and try
down the rungs until one is sent."""
from dataclasses import dataclass, field
from typing import Awaitable, Callable
from urllib.parse import quote

from . import registry

# send(kind, value): kind "url" (an app link) or "app" (a package name).
Sender = Callable[[str, str], Awaitable[None]]


@dataclass
class Attempt:
    level: str
    kind: str
    value: str
    ok: bool
    error: str = ""
    verified: bool = False


@dataclass
class HandoffResult:
    app: str
    platform: str
    level: str            # title | search | launch | failed | unsupported
    attempts: list[Attempt] = field(default_factory=list)
    reason: str = ""
    # The protocol cannot confirm the app handled it; always False for now.
    confirmed: bool = False

    def to_json(self) -> dict:
        return {"app": self.app, "platform": self.platform, "level": self.level,
                "reason": self.reason, "confirmed": self.confirmed,
                "attempts": [a.__dict__ for a in self.attempts]}


def _fill(template: str, ctx: dict) -> str | None:
    """Fill {query}/{title_id}; None when an input the template needs is missing."""
    vals = {"query": quote(ctx.get("query") or "", safe=""),
            "title_id": quote(str(ctx.get("title_id") or ""), safe="")}
    for name, v in vals.items():
        if "{" + name + "}" in template and not v:
            return None
    return template.format(**vals)


_ORDER = {"title": 0, "search": 1}


async def run_ladder(app_key: str, platform: str, ctx: dict, send: Sender) -> HandoffResult:
    app = registry.get_app(app_key, platform)
    if not app:
        return HandoffResult(app_key, platform, "unsupported",
                             reason=f"no handoff data for {app_key} on {platform}")
    rungs: list[tuple[str, str, str, bool]] = []
    for s in sorted(app["strategies"], key=lambda s: _ORDER.get(s["level"], 9)):
        url = _fill(s["url"], ctx)
        if url:
            rungs.append((s["level"], "url", url, bool(s.get("verified"))))
    rungs.append(("launch", "app", app["package"], False))

    res = HandoffResult(app_key, platform, "failed")
    for level, kind, value, verified in rungs:
        try:
            await send(kind, value)
        except Exception as e:  # fall through to the next rung
            res.attempts.append(Attempt(level, kind, value, False, str(e), verified))
            continue
        res.attempts.append(Attempt(level, kind, value, True, "", verified))
        res.level = level
        return res
    res.reason = "every level failed to send"
    return res
