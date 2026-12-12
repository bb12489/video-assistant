"""Handoff: open a streaming app on a player instead of streaming its video.

Levels, best first: ``title`` (the title's own page), ``search`` (the app's
search for the title), ``launch`` (just open the app). The ladder tries the
best level the data offers and falls to the next one when sending fails.

Limits, stated plainly: the Android TV Remote protocol is fire-and-forget, so
"sent" means the command left, not that the app handled the link. Nothing here
has been run on a real device.
"""
from .ladder import Attempt, HandoffResult, run_ladder
from .registry import app_keys, get_app, platforms_of

__all__ = ["Attempt", "HandoffResult", "run_ladder", "app_keys", "get_app", "platforms_of"]
