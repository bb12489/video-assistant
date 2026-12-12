"""Which catalog service is which streaming app.

The catalog names services its own way ("Disney Plus", "Disney+", id 337…).
The handoff providers (later) are keyed by a stable `key`. This table maps a
catalog name to that key by a normalized name (lowercase, "+" read as "plus",
everything but letters and digits dropped), so spelling variants still match.

These aliases are written from how TMDB names the services and are NOT
verified against a live catalog. A service not listed here has no handoff
key (None): it can still be shown and marked as subscribed, just not opened.
Add aliases or ids here when a real catalog shows a name that did not match.
"""
from __future__ import annotations

import re

from .models import Service

# key -> normalized aliases
KNOWN_SERVICES: dict[str, tuple[str, ...]] = {
    "netflix": ("netflix",),
    "disney_plus": ("disneyplus",),
    "max": ("max", "hbomax"),
    "prime_video": ("amazonprimevideo", "primevideo", "amazonvideo"),
    "hulu": ("hulu",),
    "apple_tv_plus": ("appletvplus",),
    "paramount_plus": ("paramountplus",),
    "peacock": ("peacock", "peacockpremium"),
    "youtube": ("youtube",),
}

# optional exact catalog ids that win over names (fill from a real catalog)
KNOWN_IDS: dict[int, str] = {}

_BY_ALIAS = {alias: key for key, aliases in KNOWN_SERVICES.items() for alias in aliases}


def normalize(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (name or "").lower().replace("+", "plus"))


def handoff_key(service: Service) -> str | None:
    """Stable key of the app that opens this service, or None if unknown."""
    return KNOWN_IDS.get(service.id) or _BY_ALIAS.get(normalize(service.name))
