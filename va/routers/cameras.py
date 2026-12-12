"""Cameras: list go2rtc streams, snapshots, and the signed live relay."""
import json

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlmodel import Session, select

from .. import camerasign, cameras, go2rtc, protect
from ..auth import require_user
from ..db import Source, User, get_session

router = APIRouter(tags=["cameras"])


def _sources(db: Session) -> list[Source]:
    return list(db.exec(select(Source).where(Source.kind.in_(cameras.KINDS),  # type: ignore
                                             Source.enabled == True)).all())  # noqa: E712


@router.get("/api/cameras")
async def list_cameras(user: User = Depends(require_user),
                       db: Session = Depends(get_session)):
    out = []
    for s in _sources(db):
        cfg = json.loads(s.config_json or "{}")
        item = {"id": s.id, "name": s.name, "type": s.kind, "ok": True, "error": "",
                "cameras": []}
        try:
            if s.kind == "go2rtc":
                for st in await go2rtc.list_streams(cfg):
                    item["cameras"].append({
                        "name": st["name"], "label": st["name"],
                        "producers": st["producers"],
                        "target": {"kind": "camera", "src_id": s.id, "name": st["name"]}})
            else:   # unifi_protect: `name` is the camera id, `label` what people see
                for c in await protect.list_cameras(cfg):
                    item["cameras"].append({
                        "name": c["id"], "label": c["name"], "state": c["state"],
                        "target": {"kind": "camera", "src_id": s.id, "name": c["id"],
                                   "label": c["name"]}})
        except (go2rtc.Go2RtcError, protect.ProtectError) as e:
            item["ok"], item["error"] = False, str(e)   # one dead server must not hide the others
        out.append(item)
    return {"sources": out}


@router.get("/api/cameras/{src_id}/snapshot")
async def snapshot(src_id: int, name: str, user: User = Depends(require_user),
                   db: Session = Depends(get_session)):
    kind, cfg = cameras.source(db, src_id)
    if not go2rtc.valid_name(name):
        raise HTTPException(400, "nombre de cámara no válido")
    try:
        if kind == "go2rtc":
            body, ctype = await go2rtc.snapshot(cfg, name)
        else:
            body, ctype = await protect.snapshot(cfg, name)
    except (go2rtc.Go2RtcError, protect.ProtectError) as e:
        raise HTTPException(502, str(e))
    return Response(body, media_type=ctype, headers={"Cache-Control": "no-store"})


@router.get("/play/camera/{src_id}/{name}")
async def relay(src_id: int, name: str, exp: int, sig: str, fmt: str = "ts", re: int = 0,
                db: Session = Depends(get_session)):
    """Live relay. No session (the player has none); the signature is the pass."""
    if not camerasign.verify(src_id, name, exp, sig):
        raise HTTPException(403, "enlace caducado o no válido")
    kind, cfg = cameras.source(db, src_id)
    fmt = "mp4" if fmt == "mp4" else "ts"
    if kind == "go2rtc":
        cmd = cameras.ffmpeg_cmd(cfg, name, fmt, bool(re))
    else:
        try:   # the RTSPS address carries a token that can change: ask at connect time
            cmd = cameras.ffmpeg_cmd_rtsp(await protect.rtsps_url(cfg, name), fmt, bool(re))
        except protect.ProtectError as e:
            raise HTTPException(502, str(e))
    from .playback import _stream_ffmpeg
    return _stream_ffmpeg(cmd, "video/mp4" if fmt == "mp4" else "video/mp2t",
                          {"Cache-Control": "no-store"}, live=True)
