"""Catalog providers answer "what is this title and where does it stream?".

They never stream anything. Their answer decides which app a handoff provider
opens and what it types into the app's search.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import ClassVar

from .models import Availability, Service, TitleHit


class CatalogError(Exception):
    """The catalog source could not answer (network, auth, bad response)."""


class NotConfigured(CatalogError):
    """No catalog source is configured."""


class CatalogProvider(ABC):
    name: ClassVar[str]

    @abstractmethod
    def configured(self) -> bool: ...

    @abstractmethod
    async def search(self, query: str, media: str | None = None) -> list[TitleHit]:
        """Titles matching `query`, optionally only "movie" or "tv"."""

    @abstractmethod
    async def availability(self, media: str, tmdb_id: int,
                           region: str) -> Availability:
        """Services for one title in one region (ISO 3166-1 code)."""

    @abstractmethod
    async def services(self, media: str, region: str) -> list[Service]:
        """Every streaming service the source knows in a region."""
