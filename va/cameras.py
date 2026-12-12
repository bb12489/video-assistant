"""Camera source: go2rtc streams as live video.

target = {"kind": "camera", "src_id": N, "name": "<go2rtc stream name>",
          "reencode": false}
The player gets a VA relay URL (signed, see camerasign) that runs ffmpeg over
go2rtc's live MP4: video copied (most IP cameras are H.264), audio to AAC
(cameras often send G.711, which players cannot decode). `reencode` turns the
video into H.264 for H.265 cameras the player cannot decode (CPU heavy).
"""
import json
from urllib.parse import quote

from fastapi import HTTPException

from . import camerasign, go2rtc, players
from .db import Source


def source_cfg(db, src_id: int) -> dict:
    src = db.get(Source, int(src_id))
    if not src or src.kind != "go2rtc" or not src.enabled:
        raise HTTPException(404, "fuente go2rtc no encontrada")
    return json.loads(src.config_json or "{}")


async def resolve_camera(db, request, target: dict, player) -> dict:
    from . import playback
    source_cfg(db, target.get("src_id", 0))          # 404 early if it is not ours
    name = str(target.get("name", ""))
    if not go2rtc.valid_name(name):
        raise HTTPException(400, "nombre de cámara no válido")
    src_id = int(target["src_id"])
    exp, sig = camerasign.sign(src_id, name)
    fmt = players.stream_fmt(player)
    url = (f"{playback.stream_base(player, request)}/play/camera/{src_id}/"
           f"{quote(name, safe='')}?fmt={fmt}&exp={exp}&sig={sig}")
    if target.get("reencode"):
        url += "&re=1"
    return {"url": url, "title": name, "via": "camera", "live": True}


def ffmpeg_cmd(cfg: dict, name: str, fmt: str, reencode: bool) -> list[str]:
    """ffmpeg over go2rtc's live MP4. The Basic auth header (if any) is visible
    in the process list on the VA host; acceptable on a LAN box, noted."""
    # No -fflags nobuffer / -flags low_delay: with them a video-only feed came out
    # empty in a local test (see CLAUDE.md). Latency is the price.
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "warning"]
    hdr = go2rtc.auth_header(cfg)
    if hdr:
        cmd += ["-headers", f"Authorization: {hdr['Authorization']}\r\n"]
    cmd += ["-i", go2rtc.stream_url(cfg, name), "-map", "0:v:0", "-map", "0:a:0?", "-sn"]
    if reencode:
        cmd += ["-c:v", "libx264", "-preset", "ultrafast", "-tune", "zerolatency",
                "-pix_fmt", "yuv420p"]
    else:
        cmd += ["-c:v", "copy"]
    cmd += ["-c:a", "aac", "-b:a", "128k", "-ac", "2"]
    if fmt == "mp4":
        return cmd + ["-f", "mp4", "-movflags",
                      "frag_keyframe+empty_moov+default_base_moof", "pipe:1"]
    return cmd + ["-f", "mpegts", "pipe:1"]
