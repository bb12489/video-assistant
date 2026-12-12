"""Registries of source providers and player kinds.

Plain module-level state: providers register themselves when their module is
imported, and the rest of the server looks them up here instead of hard-coding
them.
"""
from __future__ import annotations

from .base import SourceProvider

_sources: dict[str, SourceProvider] = {}

# kind -> profile dict. This is the live table players.PROFILES points at, so
# kinds registered later (Android TV, Apple TV…) show up there too.
PLAYER_PROFILES: dict[str, dict] = {}


def register_source(provider: SourceProvider) -> SourceProvider:
    kind = provider.kind
    if kind in _sources:
        raise ValueError(f"source provider for kind {kind!r} already registered")
    _sources[kind] = provider
    return provider


def source_for(kind: str | None) -> SourceProvider | None:
    return _sources.get(kind) if kind else None


def source_kinds() -> list[str]:
    return list(_sources)


def register_player_kind(kind: str, profile: dict) -> None:
    if kind in PLAYER_PROFILES:
        raise ValueError(f"player kind {kind!r} already registered")
    PLAYER_PROFILES[kind] = profile
