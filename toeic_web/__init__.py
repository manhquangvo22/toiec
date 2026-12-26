"""Pure-stdlib TOEIC Web App package: Markdown rendering and exercise/answer parsing."""

from __future__ import annotations

from .markdown_render import render_inline, render_markdown
from .parser import (
    ETS_TARGETS,
    PLAN_DIR,
    grade_pack,
    list_audio_players,
    list_docs,
    list_packs,
    load_doc,
    load_pack,
)

__all__ = [
    "ETS_TARGETS",
    "PLAN_DIR",
    "grade_pack",
    "list_audio_players",
    "list_docs",
    "list_packs",
    "load_doc",
    "load_pack",
    "render_inline",
    "render_markdown",
]
