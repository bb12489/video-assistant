"""Providers: sources, player kinds (and later handoff and catalog)."""
from . import players as _players  # noqa: F401  (registers the built-in player kinds)
from . import sources as _sources  # noqa: F401  (registers the built-in sources)
from .base import SourceProvider
from .registry import (PLAYER_PROFILES, register_player_kind, register_source,
                       source_for, source_kinds)

__all__ = ["SourceProvider", "PLAYER_PROFILES", "register_player_kind",
           "register_source", "source_for", "source_kinds"]
