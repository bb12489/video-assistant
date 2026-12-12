"""UniFi Protect client (official Integration API, API key).

Facts and where they come from: header `X-API-KEY`, base path
`/proxy/protect/integration`, `GET /v1/cameras`, `GET /v1/cameras/{id}/snapshot`,
`GET|POST /v1/cameras/{id}/rtsps-stream` (POST body {"qualities": [...]} creates
the streams). Read from the uiprotect library source (v25.8.1) and Ubiquiti's
OpenAPI. The RTSPS address the console returns ends in `?enableSrtp`, which
go2rtc rejects, so it is stripped (uiprotect does the same for go2rtc).
NOT run against a real Protect console: tests use fake HTTP.

The console usually has a self-signed certificate, so `verify_tls` defaults to
False in the stored config (set it true if yours has a real one).
"""
import httpx

TIMEOUT = 10.0
QUALITIES = ("high", "medium", "low")


class ProtectError(Exception):
    pass


def base(cfg: dict) -> str:
    return str(cfg["url"]).rstrip("/") + "/proxy/protect/integration"


def headers(cfg: dict) -> dict:
    return {"X-API-KEY": str(cfg.get("api_key", ""))}


def _client(cfg: dict, transport=None) -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=TIMEOUT, transport=transport,
                             verify=bool(cfg.get("verify_tls", False)))


async def _get(cfg, path, transport=None, **kw) -> httpx.Response:
    try:
        async with _client(cfg, transport) as c:
            r = await c.request(kw.pop("method", "GET"), base(cfg) + path,
                                headers=headers(cfg), **kw)
    except httpx.HTTPError as e:
        raise ProtectError(f"Protect no responde: {e}") from e
    if r.status_code in (401, 403):
        raise ProtectError("Protect rechazó la clave de API")
    if r.status_code == 503:
        raise ProtectError("la cámara no está disponible")
    if r.status_code >= 400:
        raise ProtectError(f"Protect respondió {r.status_code}")
    return r


async def list_cameras(cfg: dict, transport=None) -> list[dict]:
    """[{id, name, state}]."""
    r = await _get(cfg, "/v1/cameras", transport)
    try:
        data = r.json()
    except ValueError as e:
        raise ProtectError("la respuesta no es de Protect (no es JSON)") from e
    if not isinstance(data, list):
        raise ProtectError("la respuesta no es de Protect (no es una lista)")
    return [{"id": c["id"], "name": c.get("name") or c["id"], "state": c.get("state", "")}
            for c in data if isinstance(c, dict) and c.get("id")]


def clean_url(url: str) -> str:
    return url.removesuffix("?enableSrtp")


def _pick(streams: dict, prefer: str) -> str | None:
    order = [prefer] + [q for q in QUALITIES if q != prefer]
    for q in order:
        u = streams.get(q)
        if isinstance(u, str) and u:
            return clean_url(u)
    return None


async def rtsps_url(cfg: dict, camera_id: str, quality: str = "high", transport=None) -> str:
    """The RTSPS address for a camera, creating the streams first when the
    console has none yet."""
    path = f"/v1/cameras/{camera_id}/rtsps-stream"
    streams = (await _get(cfg, path, transport)).json() or {}
    url = _pick(streams, quality)
    if url:
        return url
    r = await _get(cfg, path, transport, method="POST", json={"qualities": list(QUALITIES)})
    url = _pick(r.json() or {}, quality)
    if not url:
        raise ProtectError("Protect no devolvió ninguna dirección RTSPS para esta cámara")
    return url


async def snapshot(cfg: dict, camera_id: str, transport=None) -> tuple[bytes, str]:
    r = await _get(cfg, f"/v1/cameras/{camera_id}/snapshot", transport)
    return r.content, r.headers.get("content-type", "image/jpeg")
