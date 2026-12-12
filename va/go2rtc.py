"""Minimal go2rtc client (https://github.com/AlexxIT/go2rtc).

Endpoints used, read from go2rtc's source (internal/streams/api.go,
internal/mp4, internal/api): GET /api/streams (name -> stream), GET
/api/stream.mp4?src=NAME (live fragmented MP4), GET /api/frame.jpeg?src=NAME
(snapshot). Auth, when enabled in go2rtc, is HTTP Basic. Not run against a real
go2rtc: tests use fake HTTP.
"""
import base64
from urllib.parse import quote

import httpx

TIMEOUT = 8.0


class Go2RtcError(Exception):
    pass


def valid_name(name: str) -> bool:
    return bool(name) and len(name) <= 128 and name.isprintable() and "\n" not in name


def auth_header(cfg: dict) -> dict:
    u, p = cfg.get("username"), cfg.get("password")
    if not u:
        return {}
    tok = base64.b64encode(f"{u}:{p or ''}".encode()).decode()
    return {"Authorization": f"Basic {tok}"}


def base(cfg: dict) -> str:
    return str(cfg["url"]).rstrip("/")


def stream_url(cfg: dict, name: str) -> str:
    """Live fragmented MP4 of one stream (what the relay feeds to ffmpeg)."""
    return f"{base(cfg)}/api/stream.mp4?src={quote(name, safe='')}"


def frame_url(cfg: dict, name: str) -> str:
    return f"{base(cfg)}/api/frame.jpeg?src={quote(name, safe='')}"


async def list_streams(cfg: dict, transport: httpx.AsyncBaseTransport | None = None) -> list[dict]:
    """[{name, producers}] for every stream go2rtc knows."""
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT, transport=transport) as c:
            r = await c.get(f"{base(cfg)}/api/streams", headers=auth_header(cfg))
    except httpx.HTTPError as e:
        raise Go2RtcError(f"go2rtc no responde: {e}") from e
    if r.status_code in (401, 403):
        raise Go2RtcError("go2rtc rechazó el usuario o la contraseña")
    if r.status_code != 200:
        raise Go2RtcError(f"go2rtc respondió {r.status_code}")
    try:
        data = r.json()
    except ValueError as e:
        raise Go2RtcError("la respuesta no es go2rtc (no es JSON)") from e
    if not isinstance(data, dict):
        raise Go2RtcError("la respuesta no es go2rtc (no es un mapa de streams)")
    return [{"name": n, "producers": len((s or {}).get("producers") or [])}
            for n, s in sorted(data.items())]


async def snapshot(cfg: dict, name: str,
                   transport: httpx.AsyncBaseTransport | None = None) -> tuple[bytes, str]:
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT, transport=transport) as c:
            r = await c.get(frame_url(cfg, name), headers=auth_header(cfg))
    except httpx.HTTPError as e:
        raise Go2RtcError(f"go2rtc no responde: {e}") from e
    if r.status_code != 200:
        raise Go2RtcError(f"go2rtc respondió {r.status_code}")
    return r.content, r.headers.get("content-type", "image/jpeg")
