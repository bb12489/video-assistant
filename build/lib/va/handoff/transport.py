"""How a command reaches a player. Android TV: Home Assistant's
media_player.play_media on the Android TV Remote entity (`remote_entity`).
Its integration accepts content type URL or APP and passes the id to
androidtvremote2 send_launch_app_command, which turns a bare package name
into market://launch?id=<package> and sends anything with a scheme as is.
(Read from HA core 0.3.3 of the library; not run on a device.)"""
from .ladder import Sender


def androidtv_sender(cfg: dict) -> Sender:
    remote = cfg.get("remote_entity")
    if not remote:
        raise ValueError("this player has no remote_entity (Android TV Remote)")

    async def send(kind: str, value: str) -> None:
        from .. import ha, playback  # late: avoid import cycles
        await playback._alive_check(cfg.get("name", remote), remote)
        await ha.call_service(
            ha.ha_url(), ha.ha_token(), "media_player", "play_media",
            {"entity_id": remote, "media_content_id": value,
             "media_content_type": "app" if kind == "app" else "url"})
    return send


def sender_for(kind: str, cfg: dict) -> tuple[str, Sender] | None:
    """(platform, sender) for a player kind, or None when handoff is unsupported."""
    if kind == "androidtv":
        return "androidtv", androidtv_sender(cfg)
    return None
