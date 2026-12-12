"""Cameras: list go2rtc streams, snapshots, and the signed live relay."""
import json

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlmodel import Session, select

from .. import camerasign, cameras, go2rtc
from ..auth import require_user
from ..db import Source, User, get_session

router = APIRouter(tags=["cameras"])


def _sources(db: Session) -> list[Source]:
    return list(db.exec(select(Source).where(Source.kind == "go2rtc",
                                             Source.enabled == True)).all())  # noqa: E712


@router.get("/api/cameras")
async def list_cameras(user: User = Depends(require_user),
                       db: Session = Depends(get_session)):
    out = []
    for s in _sources(db):
        cfg = json.loads(s.config_json or "{}")
        item = {"id": s.id, "name": s.name, "ok": True, "error": "", "cameras": []}
        try:
            for st in await go2rtc.list_streams(cfg):
                item["cameras"].append({
                    "name": st["name"], "producers": st["producers"],
                    "target": {"kind": "camera", "src_id": s.id, "name": st["name"]}})
        except go2rtc.Go2RtcError as e:   # one dead server must not hide the others
            item["ok"], item["error"] = False, str(e)
        out.append(item)
    return {"sources": out}


@router.get("/api/cameras/{src_id}/snapshot")
async def snapshot(src_id: int, name: str, user: User = Depends(require_user),
                   db: Session = Depends(get_session)):
    cfg = cameras.source_cfg(db, src_id)
    if not go2rtc.valid_name(name):
        raise HTTPException(400, "nombre de cámara no válido")
    try:
        body, ctype = await go2rtc.snapshot(cfg, name)
    except go2rtc.Go2RtcError as e:
        raise HTTPException(502, str(e))
    return Response(body, media_type=ctype, headers={"Cache-Control": "no-store"})


@router.get("/play/camera/{src_id}/{name}")
def relay(src_id: int, name: str, exp: int, sig: str, fmt: str = "ts", re: int = 0,
          db: Session = Depends(get_session)):
    """Live relay. No session (the player has none); the signature is the pass."""
    if not camerasign.verify(src_id, name, exp, sig):
        raise HTTPException(403, "enlace caducado o no válido")
    cfg = cameras.source_cfg(db, src_id)
    fmt = "mp4" if fmt == "mp4" else "ts"
    from .playback import _stream_ffmpeg
    return _stream_ffmpeg(cameras.ffmpeg_cmd(cfg, name, fmt, bool(re)),
                          "video/mp4" if fmt == "mp4" else "video/mp2t",
                          {"Cache-Control": "no-store"})
