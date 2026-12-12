"""The built-in source providers.

Thin adapters over the resolvers that still live in `playback`: they exist so
`playback.resolve` no longer needs to know which sources there are. The
resolvers are looked up on the module at call time, which keeps them easy to
replace in tests and avoids an import cycle with `playback`.
"""
from __future__ import annotations

from .base import SourceProvider
from .registry import register_source


class PlexSource(SourceProvider):
    kind = "plex"

    async def resolve(self, db, request, target, player, audio="", subs="",
                      caps=None, force_proxy=False):
        from .. import playback
        return await playback._resolve_plex(db, request, target, player, audio,
                                            subs, caps, force_proxy)


class FileSource(SourceProvider):
    """Local, NFS and CIFS libraries."""
    kind = "file"

    async def resolve(self, db, request, target, player, audio="", subs="",
                      caps=None, force_proxy=False):
        from .. import playback
        return await playback._resolve_file(db, request, target, player, audio,
                                            subs, caps, force_norm=force_proxy)


class LiveTVSource(SourceProvider):
    """Dispatcharr live channels. Always normalized per player, so the audio,
    subtitle and force-proxy options do not apply."""
    kind = "darr"

    async def resolve(self, db, request, target, player, audio="", subs="",
                      caps=None, force_proxy=False):
        from .. import playback
        return await playback._resolve_darr(db, request, target, player)


class VodSource(SourceProvider):
    """Dispatcharr video on demand."""
    kind = "darrvod"

    async def resolve(self, db, request, target, player, audio="", subs="",
                      caps=None, force_proxy=False):
        from .. import playback
        return await playback._resolve_darr_vod(db, request, target, player,
                                                audio, subs,
                                                force_norm=force_proxy)


class CameraSource(SourceProvider):
    """Cameras served by go2rtc. Live only: no audio/subtitle options."""
    kind = "camera"

    async def resolve(self, db, request, target, player, audio="", subs="",
                      caps=None, force_proxy=False):
        from .. import cameras
        return await cameras.resolve_camera(db, request, target, player)


for _cls in (PlexSource, FileSource, LiveTVSource, VodSource, CameraSource):
    register_source(_cls())
