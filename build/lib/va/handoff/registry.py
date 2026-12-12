"""Loads strategies.json (versioned data) and answers questions about it."""
import json
from functools import lru_cache
from importlib import resources


@lru_cache(maxsize=1)
def _data() -> dict:
    with resources.files(__package__).joinpath("strategies.json").open(encoding="utf-8") as f:
        return json.load(f)


def reload() -> None:
    _data.cache_clear()


def data_version() -> int:
    return int(_data().get("version", 0))


def app_keys() -> list[str]:
    return sorted(_data()["apps"])


def get_app(key: str, platform: str) -> dict | None:
    """{key,label,package,strategies} for an app on a platform, else None."""
    app = _data()["apps"].get(key)
    if not app or platform not in app:
        return None
    p = app[platform]
    return {"key": key, "label": app.get("label", key),
            "package": p["package"], "strategies": list(p.get("strategies", []))}


def platforms_of(key: str) -> list[str]:
    app = _data()["apps"].get(key) or {}
    return sorted(k for k in app if k != "label")
