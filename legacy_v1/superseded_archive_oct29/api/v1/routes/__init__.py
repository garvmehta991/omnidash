"""
OmniDash API Domain Blueprints.
"""

from .vitals import vitals_bp
from .contests import contests_bp
from .vault import vault_bp
from .timer import timer_bp
from .puzzles import puzzles_bp
from .typing import typing_bp
from .profiles import profiles_bp
from .courses import courses_bp
from .deadlines import deadlines_bp
from .config import config_bp
from .ritual import ritual_bp
from .stream import stream_bp
from .search import search_bp
from .calendar import calendar_bp
from .digest import digest_bp
from .capture import capture_bp
from .inbox import inbox_bp
from .quote import quote_bp
from .math import math_bp

ALL_BLUEPRINTS = [
    vitals_bp,
    contests_bp,
    vault_bp,
    timer_bp,
    puzzles_bp,
    typing_bp,
    profiles_bp,
    courses_bp,
    deadlines_bp,
    config_bp,
    ritual_bp,
    stream_bp,
    search_bp,
    calendar_bp,
    digest_bp,
    capture_bp,
    inbox_bp,
    quote_bp,
    math_bp,
]

__all__ = [
    "quote_bp",
    "math_bp",
    "vitals_bp",
    "contests_bp",
    "vault_bp",
    "timer_bp",
    "puzzles_bp",
    "typing_bp",
    "profiles_bp",
    "courses_bp",
    "deadlines_bp",
    "config_bp",
    "ritual_bp",
    "stream_bp",
    "search_bp",
    "calendar_bp",
    "digest_bp",
    "capture_bp",
    "inbox_bp",
    "ALL_BLUEPRINTS",
]
