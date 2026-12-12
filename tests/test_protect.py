import asyncio
import json

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, SQLModel

from va import camerasign, cameras, playback, protect
from va.db import Player, Source, engine

CFG = {"url": "https://nvr.lan/", "api_key": "KEY123", "verify_tls": False}


def run(c):
    return asyncio.run(c)


@pytest.fixture(autouse=True)
def _tables():
    SQLModel.metadata.create_all(engine)


def transport(routes):
    """routes: {(method, path): response}; records requests."""
    seen = []

    def h(req):
        seen.append((req.method, req.url.path, req.headers.get("x-api-key"),
                     req.content.decode() if req.content else ""))
        r = routes.get((req.method, req.url.path))
        return r if r is not None else httpx.Response(404)
    t = httpx.MockTransport(h)
    t.seen = seen
    return t


P = "/proxy/protect/integration/v1/cameras"


def test_list_cameras_sends_api_key_header_and_parses():
    t = transport({("GET", P): httpx.Response(200, json=[
        {"id": "c1", "name": "Front", "state": "CONNECTED", "mac": "x"},
        {"id": "c2", "state": "DISCONNECTED"}, {"junk": 1}])})
    out = run(protect.list_cameras(CFG, t))
    assert out == [{"id": "c1", "name": "Front", "state": "CONNECTED"},
                   {"id": "c2", "name": "c2", "state": "DISCONNECTED"}]
    assert t.seen[0][:3] == ("GET", P, "KEY123")


@pytest.mark.parametrize("resp,word", [
    (httpx.Response(401), "clave"), (httpx.Response(500), "500"),
    (httpx.Response(200, text="<html>"), "JSON"), (httpx.Response(200, json={}), "lista")])
def test_list_cameras_errors(resp, word):
    with pytest.raises(protect.ProtectError) as e:
        run(protect.list_cameras(CFG, transport({("GET", P): resp})))
    assert word in str(e.value)


def test_rtsps_uses_existing_stream_and_strips_srtp_suffix():
    t = transport({("GET", P + "/c1/rtsps-stream"): httpx.Response(200, json={
        "high": "rtsps://nvr.lan:7441/tok?enableSrtp", "medium": None})})
    assert run(protect.rtsps_url(CFG, "c1", "high", t)) == "rtsps://nvr.lan:7441/tok"
    assert [m for m, *_ in t.seen] == ["GET"]          # nothing created


def test_rtsps_creates_streams_when_none_exist_and_falls_back_on_quality():
    t = transport({
        ("GET", P + "/c1/rtsps-stream"): httpx.Response(200, json={"high": None, "medium": None}),
        ("POST", P + "/c1/rtsps-stream"): httpx.Response(200, json={
            "high": None, "medium": "rtsps://nvr.lan:7441/m?enableSrtp"})})
    assert run(protect.rtsps_url(CFG, "c1", "high", t)) == "rtsps://nvr.lan:7441/m"
    post = [s for s in t.seen if s[0] == "POST"][0]
    assert json.loads(post[3]) == {"qualities": ["high", "medium", "low"]}


def test_rtsps_errors_when_console_gives_nothing():
    t = transport({("GET", P + "/c1/rtsps-stream"): httpx.Response(200, json={}),
                   ("POST", P + "/c1/rtsps-stream"): httpx.Response(200, json={})})
    with pytest.raises(protect.ProtectError):
        run(protect.rtsps_url(CFG, "c1", "high", t))


def test_snapshot_and_offline_camera():
    t = transport({("GET", P + "/c1/snapshot"): httpx.Response(200, content=b"JPG",
                                                               headers={"content-type": "image/jpeg"}),
                   ("GET", P + "/c2/snapshot"): httpx.Response(503)})
    assert run(protect.snapshot(CFG, "c1", t)) == (b"JPG", "image/jpeg")
    with pytest.raises(protect.ProtectError) as e:
        run(protect.snapshot(CFG, "c2", t))
    assert "disponible" in str(e.value)


def test_ffmpeg_rtsp_command():
    c = cameras.ffmpeg_cmd_rtsp("rtsps://h:7441/t", "ts", False)
    assert c[c.index("-rtsp_transport") + 1] == "tcp" and c[c.index("-i") + 1] == "rtsps://h:7441/t"
    assert c[c.index("-c:v") + 1] == "copy" and c[-3:] == ["-f", "mpegts", "pipe:1"]
    assert "libx264" in cameras.ffmpeg_cmd_rtsp("rtsps://h/t", "mp4", True)


# --- through the app --------------------------------------------------------
class Req:
    base_url = "http://va:8098/"


@pytest.fixture
def psrc():
    with Session(engine) as db:
        s = Source(kind="unifi_protect", name="NVR", config_json=json.dumps(CFG))
        db.add(s); db.commit(); db.refresh(s)
        yield s.id
        db.delete(s); db.commit()


@pytest.fixture
def client():
    from va.server import app
    from va.auth import require_user
    from va.db import User
    app.dependency_overrides[require_user] = lambda: User(id=1, username="t", role="admin")
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_resolve_uses_label_as_title_and_signs_the_camera_id(psrc):
    p = Player(name="p", kind="androidtv", profile_json="{}", config_json="{}")
    with Session(engine) as db:
        r = run(playback.resolve(db, Req(), {"kind": "camera", "src_id": psrc, "name": "c1",
                                             "label": "Front"}, p))
    assert r["title"] == "Front" and f"/play/camera/{psrc}/c1?fmt=mp4&exp=" in r["url"]


def test_list_includes_protect_with_label_and_target(client, psrc, monkeypatch):
    async def lc(cfg, transport=None):
        return [{"id": "c1", "name": "Front", "state": "CONNECTED"}]
    monkeypatch.setattr(protect, "list_cameras", lc)
    mine = [s for s in client.get("/api/cameras").json()["sources"] if s["id"] == psrc][0]
    assert mine["type"] == "unifi_protect" and mine["ok"]
    assert mine["cameras"][0]["label"] == "Front"
    assert mine["cameras"][0]["target"] == {"kind": "camera", "src_id": psrc, "name": "c1",
                                            "label": "Front"}


def test_snapshot_dispatches_to_protect(client, psrc, monkeypatch):
    async def snap(cfg, cid, transport=None):
        assert cid == "c1"
        return b"JPG", "image/jpeg"
    monkeypatch.setattr(protect, "snapshot", snap)
    r = client.get(f"/api/cameras/{psrc}/snapshot?name=c1")
    assert r.status_code == 200 and r.content == b"JPG"


def test_relay_fetches_rtsps_at_connect_time(client, psrc, monkeypatch):
    from va.routers import playback as pb
    seen = {}

    async def url(cfg, cid, quality="high", transport=None):
        seen["cid"] = cid
        return "rtsps://nvr.lan:7441/tok"

    def fake(cmd, mime, headers=None, live=False):
        seen["cmd"] = cmd
        from fastapi.responses import Response
        return Response(b"x", media_type=mime)
    monkeypatch.setattr(protect, "rtsps_url", url)
    monkeypatch.setattr(pb, "_stream_ffmpeg", fake)
    exp, sig = camerasign.sign(psrc, "c1")
    assert client.get(f"/play/camera/{psrc}/c1?exp={exp}&sig={sig}").status_code == 200
    assert seen["cid"] == "c1" and "rtsps://nvr.lan:7441/tok" in seen["cmd"]


def test_relay_reports_protect_failure_as_502(client, psrc, monkeypatch):
    async def url(cfg, cid, quality="high", transport=None):
        raise protect.ProtectError("caído")
    monkeypatch.setattr(protect, "rtsps_url", url)
    exp, sig = camerasign.sign(psrc, "c1")
    assert client.get(f"/play/camera/{psrc}/c1?exp={exp}&sig={sig}").status_code == 502


def test_add_protect_source_validates_and_hides_key(client, monkeypatch):
    async def lc(cfg, transport=None):
        return []
    monkeypatch.setattr(protect, "list_cameras", lc)
    r = client.post("/api/sources/unifi-protect",
                    json={"name": "NVR", "url": "https://nvr.lan/", "api_key": " K "})
    assert r.status_code == 200 and r.json()["kind"] == "unifi_protect"
    sid = r.json()["id"]
    with Session(engine) as db:
        assert json.loads(db.get(Source, sid).config_json)["api_key"] == "K"
    assert "api_key" not in json.dumps(client.get(f"/api/sources/{sid}").json())
    assert client.delete(f"/api/sources/{sid}").status_code == 200


def test_add_protect_source_rejects_bad_input(client, monkeypatch):
    assert client.post("/api/sources/unifi-protect",
                       json={"name": "x", "url": "ftp://n", "api_key": "k"}).status_code == 400
    assert client.post("/api/sources/unifi-protect",
                       json={"name": "x", "url": "https://n", "api_key": " "}).status_code == 400

    async def bad(cfg, transport=None):
        raise protect.ProtectError("Protect rechazó la clave de API")
    monkeypatch.setattr(protect, "list_cameras", bad)
    r = client.post("/api/sources/unifi-protect",
                    json={"name": "x", "url": "https://n", "api_key": "k"})
    assert r.status_code == 400 and "clave" in r.json()["detail"]
