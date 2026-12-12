"""What the catalog layer returns: where a title streams, in one region."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Service:
    """A streaming service as the catalog source names it (TMDB provider)."""
    id: int
    name: str
    logo: str = ""


@dataclass
class Availability:
    """Where one title is available in one region. Empty lists mean the
    source knows the title but lists no service for that region."""
    region: str
    link: str = ""                      # web page (JustWatch via TMDB), not an app link
    flatrate: list[Service] = field(default_factory=list)   # included in a subscription
    rent: list[Service] = field(default_factory=list)
    buy: list[Service] = field(default_factory=list)


@dataclass(frozen=True)
class TitleHit:
    """A search result that can be looked up by TMDB id."""
    media: str          # "movie" | "tv"
    tmdb_id: int
    title: str
    year: str = ""
