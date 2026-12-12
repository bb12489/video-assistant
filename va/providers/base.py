"""Provider interfaces.

Video Assistant is built from providers, like Music Assistant:

* a **source provider** turns a target (a movie, an episode, a live channel…)
  into something a player can play;
* a **player kind** describes what a family of screens can digest (its
  profile), so the resolver can choose direct play or a transcode.

Handoff providers (open a streaming app on a player) and the catalog layer
will be added on top of these interfaces.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, ClassVar


class SourceProvider(ABC):
    """Resolves targets of one `kind` into a playable result.

    `kind` is the value of `target["kind"]` this provider handles. `resolve`
    returns the same dict the old module-level resolvers returned:
    {"url": ..., "title": ..., "via": ..., ...}.
    """

    kind: ClassVar[str]

    @abstractmethod
    async def resolve(self, db: Any, request: Any, target: dict, player: Any,
                      audio: str = "", subs: str = "",
                      caps: dict | None = None,
                      force_proxy: bool = False) -> dict:
        """Playable result for `target` on `player`.

        `force_proxy` skips direct play and resolves already normalized; it is
        what autoheal uses after a direct play failed on a device.
        """
