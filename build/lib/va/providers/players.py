"""The built-in player kinds and their profiles.

A profile says what a family of screens can digest: direct-play codecs and
containers, maximum width, the transcode height, and how live TV is
normalized. Each kind is registered here; `players.PROFILES` is the live
registry table, so kinds registered elsewhere appear in it too.
"""
from .registry import register_player_kind

# codecs que el Show (ESPHome/TECHO5) digiere directamente — mismas listas
# que usa la integración de HA
#
# darr_norm: cómo se normaliza el TS de un canal de TV (Dispatcharr) para
# este reproductor. vh=0 copia el vídeo tal cual; vh=N re-codifica a N px de
# alto con tope de bitrate (vb nominal, vmr máximo) — el Show por WiFi no
# traga los ~5 Mbps de un 1080p TDT y el audio renquea. ab: bitrate de
# audio AAC. Cada reproductor puede sobreescribir esto (config_json) desde
# la UI; los valores del perfil son solo el default del kind.
#
# direct_containers: contenedores que el aparato sabe DESMONTAR tal cual. No
# basta con que el aparato decodifique los códecs: un Xvid dentro de un AVI le
# da «invalid data» al Show aunque mpeg4 esté en su lista de vídeo directo —
# el demuxer del trasto solo conoce MP4/MKV/TS/HLS. Sin esta comprobación,
# cualquier contenedor raro (avi, wmv, flv, ogm…) pasa el filtro de códecs y
# muere en el aparato. Vacío = nada en directo (genérico y grupos).
BUILTIN_PROFILES: dict[str, dict] = {
    "techo5": {
        "label": "TECHO5 Show",
        "direct_video": ["h264", "msmpeg4v3", "mpeg4", "mpeg2video"],
        "direct_audio": ["aac", "mp3", "ac3", "eac3"],
        "direct_containers": ["mp4", "mov", "m4v", "mkv", "ts"],
        "max_width": 1920,
        "maxh": 720,          # el proxy escala a esta altura si hace falta
        "darr_norm": {"vh": 540, "vb": "2200k", "vmr": "2600k", "ab": "160k", "ac": 2},
    },
    "generic": {
        "label": "Genérico",
        "direct_video": [],   # todo por proxy
        "direct_audio": [],
        "direct_containers": [],
        "max_width": 0,
        "maxh": 720,
        "darr_norm": {"vh": 540, "vb": "2200k", "vmr": "2600k", "ab": "160k", "ac": 2},
    },
    # la propia SPA: <video> nativo si encaja; si no, TS del proxy vía mpegts.js
    "browser": {
        "label": "Web",
        "direct_video": ["h264", "vp9", "av1"],
        # ac3/eac3 los decodifica Chrome en escritorio (probado con ficheros DD)
        "direct_audio": ["aac", "mp3", "opus", "vorbis", "flac", "alac",
                         "ac3", "eac3"],
        # demuxers nativos de Chrome/Chromium (el mkv lo traga con códecs
        # web-native dentro; el ts NO: ese va por mpegts.js, nunca crudo)
        "direct_containers": ["mp4", "mov", "m4v", "mkv", "webm"],
        "max_width": 3840,
        "maxh": 1080,
        "darr_norm": {"vh": 0, "ab": "160k", "ac": 0},
    },
    # media_player genérico de HA (descubierto): se le manda la URL con
    # media_player.play_media. Perfil conservador: solo h264+aac directo,
    # lo demás pasa por el proxy (Plex clients y TVs lo digieren bien).
    "ha": {
        "label": "Home Assistant",
        "direct_video": ["h264"],
        "direct_audio": ["aac", "mp3"],
        "direct_containers": ["mp4", "mov", "m4v", "mkv"],
        "max_width": 1920,
        "maxh": 720,
        "darr_norm": {"vh": 540, "vb": "2200k", "vmr": "2600k", "ab": "160k", "ac": 2},
    },
    # Android TV / Google TV con Chromecast integrado. Se REPRODUCE por su
    # entidad Cast (media_player.play_media con la URL); la entidad de Android
    # TV Remote del mismo aparato (config `remote_entity`) solo sirve para
    # lanzar apps y deep links, NO acepta URLs de vídeo. Perfil conservador y
    # SIN verificar en hardware: el receptor Cast por defecto no demuxea MKV
    # ni TS crudo, así que esos contenedores van normalizados, y el stream
    # normalizado es fMP4 (`stream_fmt`) en vez de TS. Aflojar tras probar.
    "androidtv": {
        "label": "Android TV (Cast)",
        "direct_video": ["h264"],
        "direct_audio": ["aac", "mp3", "opus", "vorbis", "flac"],
        "direct_containers": ["mp4", "mov", "m4v", "webm"],
        "max_width": 1920,
        "maxh": 1080,
        "stream_fmt": "mp4",
        "darr_norm": {"vh": 540, "vb": "2200k", "vmr": "2600k", "ab": "160k", "ac": 2},
    },
    # grupo de pantallas: no reproduce por sí mismo, hace de abanico hacia
    # sus miembros (cada uno resuelve con SU perfil)
    "group": {
        "label": "Grupo",
        "direct_video": [],
        "direct_audio": [],
        "direct_containers": [],
        "max_width": 0,
        "maxh": 720,
        "darr_norm": {"vh": 540, "ab": "160k", "ac": 2},
    },
}


for _kind, _profile in BUILTIN_PROFILES.items():
    register_player_kind(_kind, _profile)
