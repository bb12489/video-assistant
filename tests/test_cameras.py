import asyncio
import json
import time

import httpx
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlmodel import Session

from va import camerasign, cameras, go2rtc, playback
from va.db import Player, Source, engine
from va.providers import source_for, source_kinds


def run(c):
    return asyncio.run(c)


@pytest.fixture(autouse=True)
def _tables():
    from sqlmodel import SQLModel
    SQLModel.metadata.create_all(engine)


def fake_go2rtc(handler):
    return httpx.MockTransport(handler)


CFG = {"url": "http://g:1984", "username": "u", "password": "p"}


# --- go2rtc client ----------------------------------------------------------
def test_list_streams_parses_names_and_producer_counts():
    seen = {}

    def h(req):
        seen["auth"] = req.headers.get("authorization")
        seen["path"] = req.url.path
        return httpx.Response(200, json={
            "porch": {"producers": [{"url": "rtsp://x"}], "consumers": None},
            "dead": {"producers": None}})
    out = run(go2rtc.list_streams(CFG, fake_go2rtc(h)))
    assert out == [{"name": "dead", "producers": 0}, {"name": "porch", "producers": 1}]
    assert seen["path"] == "/api/streams" and seen["auth"].startswith("Basic ")


@pytest.mark.parametrize("resp,word", [
    (httpx.Response(401), "rechaz"), (httpx.Response(500), "500"),
    (httpx.Response(200, text="<html>"), "JSON"), (httpx.Response(200, json=[1]), "mapa")])
def test_list_streams_errors(resp, word):
    with pytest.raises(go2rtc.Go2RtcError) as e:
        run(go2rtc.list_streams(CFG, fake_go2rtc(lambda r: resp)))
    assert word in str(e.value)


def test_urls_quote_names_and_validate():
    assert go2rtc.stream_url({"url": "http://g:1984/"}, "a b&c") == \
        "http://g:1984/api/stream.mp4?src=a%20b%26c"
    assert go2rtc.valid_name("front door") and not go2rtc.valid_name("") \
        and not go2rtc.valid_name("a\nb") and not go2rtc.valid_name("x" * 200)
    assert go2rtc.auth_header({}) == {}


# --- signing ----------------------------------------------------------------
def test_signature_binds_source_name_and_expiry():
    exp, sig = camerasign.sign(1, "porch")
    assert camerasign.verify(1, "porch", exp, sig)
    assert not camerasign.verify(2, "porch", exp, sig)
    assert not camerasign.verify(1, "garage", exp, sig)
    assert not camerasign.verify(1, "porch", exp + 1, sig)
    assert not camerasign.verify(1, "porch", exp, "")
    assert not camerasign.verify(1, "porch", exp, sig, now=exp + 1)


def test_secret_is_stable_across_calls():
    assert camerasign._secret() == camerasign._secret()


# --- resolver ---------------------------------------------------------------
@pytest.fixture
def src():
    with Session(engine) as db:
        s = Source(kind="go2rtc", name="cams", config_json=json.dumps(CFG))
        db.add(s)
        db.commit()
        db.refresh(s)
        yield s.id
        db.delete(s)
        db.commit()


class Req:
    base_url = "http://va:8098/"


def _player(kind):
    return Player(name="p", kind=kind, profile_json="{}", config_json="{}")


def test_camera_provider_is_registered():
    assert "camera" in source_kinds() and source_for("camera").kind == "camera"


@pytest.mark.parametrize("kind,fmt", [("androidtv", "mp4"), ("techo5", "ts")])
def test_resolve_gives_signed_relay_url_in_player_format(src, kind, fmt):
    with Session(engine) as db:
        r = run(playback.resolve(db, Req(), {"kind": "camera", "src_id": src,
                                             "name": "front door"}, _player(kind)))
    assert r["via"] == "camera" and r["live"] and r["title"] == "front door"
    assert f"/play/camera/{src}/front%20door?fmt={fmt}&exp=" in r["url"]
    q = dict(x.split("=") for x in r["url"].split("?")[1].split("&"))
    assert camerasign.verify(src, "front door", int(q["exp"]), q["sig"])


def test_resolve_rejects_unknown_source_and_bad_name(src):
    with Session(engine) as db:
        with pytest.raises(HTTPException) as e:
            run(playback.resolve(db, Req(), {"kind": "camera", "src_id": 99999, "name": "x"},
                                 _player("techo5")))
        assert e.value.status_code == 404
        with pytest.raises(HTTPException) as e:
            run(playback.resolve(db, Req(), {"kind": "camera", "src_id": src, "name": ""},
                                 _player("techo5")))
        assert e.value.status_code == 400


# --- ffmpeg command ---------------------------------------------------------
def test_ffmpeg_copy_ts_has_auth_header_and_aac():
    c = cameras.ffmpeg_cmd(CFG, "porch", "ts", False)
    assert c[c.index("-c:v") + 1] == "copy" and c[-3:] == ["-f", "mpegts", "pipe:1"]
    assert "-headers" in c and "Authorization: Basic" in c[c.index("-headers") + 1]
    assert c[c.index("-c:a") + 1] == "aac" and "0:a:0?" in c


def test_ffmpeg_reencode_mp4_and_no_auth_header_when_none():
    c = cameras.ffmpeg_cmd({"url": "http://g:1984"}, "porch", "mp4", True)
    assert "libx264" in c and "-headers" not in c and "frag_keyframe+empty_moov+default_base_moof" in c


# --- HTTP -------------------------------------------------------------------
@pytest.fixture
def client(monkeypatch):
    from va.server import app
    from va.auth import require_user
    from va.db import User
    app.dependency_overrides[require_user] = lambda: User(id=1, username="t", role="admin")
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_relay_refuses_bad_or_expired_signature(client, src):
    exp, sig = camerasign.sign(src, "porch")
    assert client.get(f"/play/camera/{src}/porch?exp={exp}&sig=bad").status_code == 403
    old_exp, old_sig = camerasign.sign(src, "porch", now=time.time() - 99999)
    assert client.get(f"/play/camera/{src}/porch?exp={old_exp}&sig={old_sig}").status_code == 403
    assert client.get(f"/play/camera/{src}/porch").status_code == 422   # no signature at all


def test_relay_with_good_signature_runs_ffmpeg_command(client, src, monkeypatch):
    from va.routers import playback as pb
    seen = {}

    def fake(cmd, mime, headers=None, live=False):
        seen.update(cmd=cmd, mime=mime)
        from fastapi.responses import Response
        return Response(b"x", media_type=mime)
    monkeypatch.setattr(pb, "_stream_ffmpeg", fake)
    exp, sig = camerasign.sign(src, "porch")
    r = client.get(f"/play/camera/{src}/porch?fmt=mp4&exp={exp}&sig={sig}")
    assert r.status_code == 200 and seen["mime"] == "video/mp4"
    assert "http://g:1984/api/stream.mp4?src=porch" in seen["cmd"]


def test_add_source_validates_then_lists_cameras(client, monkeypatch):
    async def ls(cfg, transport=None):
        return [{"name": "porch", "producers": 1}]
    monkeypatch.setattr(go2rtc, "list_streams", ls)
    r = client.post("/api/sources/go2rtc", json={"name": "Cams", "url": "http://g:1984/"})
    assert r.status_code == 200 and r.json()["kind"] == "go2rtc"
    sid = r.json()["id"]
    cams = client.get("/api/cameras").json()["sources"]
    mine = [s for s in cams if s["id"] == sid][0]
    assert mine["ok"] and mine["cameras"][0]["target"] == \
        {"kind": "camera", "src_id": sid, "name": "porch"}
    assert "password" not in json.dumps(client.get(f"/api/sources/{sid}").json())
    assert client.delete(f"/api/sources/{sid}").status_code in (200, 204)


def test_add_source_rejects_bad_url_and_non_go2rtc(client, monkeypatch):
    assert client.post("/api/sources/go2rtc", json={"name": "x", "url": "ftp://g"}).status_code == 400

    async def boom(cfg, transport=None):
        raise go2rtc.Go2RtcError("no es go2rtc")
    monkeypatch.setattr(go2rtc, "list_streams", boom)
    assert client.post("/api/sources/go2rtc", json={"name": "x", "url": "http://g"}).status_code == 400


def test_dead_server_does_not_hide_others(client, monkeypatch):
    async def boom(cfg, transport=None):
        raise go2rtc.Go2RtcError("caído")
    with Session(engine) as db:
        s = Source(kind="go2rtc", name="dead", config_json=json.dumps(CFG))
        db.add(s); db.commit(); db.refresh(s); sid = s.id
    monkeypatch.setattr(go2rtc, "list_streams", boom)
    got = [x for x in client.get("/api/cameras").json()["sources"] if x["id"] == sid][0]
    assert got["ok"] is False and "caído" in got["error"]
    with Session(engine) as db:
        db.delete(db.get(Source, sid)); db.commit()
