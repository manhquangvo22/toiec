"""Pure Python 3.12 stdlib Vocabulary & Spaced Repetition (SRS) engine.

Reverse-engineered from luyentu.com/vocabulary (6 study modes, 6-level SRS 0->5,
set management, CSV/JSON/quick-text import/export, built-in TOEIC roadmap corpus,
and live auto-add/auto-extract while practicing TOEIC tests).

No coins/xu gamification — focused purely on mastery, SRS retention, and daily streak.
Thread-safe per-path locking with atomic temp-file + os.replace persistence.
"""

from __future__ import annotations

import csv
import datetime as dt
import html
import io
import json
import os
import random
import re
import sys
import threading
import unicodedata
import uuid
from pathlib import Path
from typing import Any

from . import parser as toeic_parser
from . import runtime_paths

DEFAULT_VOCAB_PATH: Path = Path(__file__).resolve().parent / "vocab_data.json"
AUTO_PRACTICE_SET_ID: str = "auto_practice"

MAX_BULK_IMPORT_ITEMS: int = 2000
MAX_RAW_IMPORT_BYTES: int = 512 * 1024
MAX_SESSIONS_HISTORY: int = 200
MAX_TOMBSTONES: int = 2000

ALLOWED_MODES: frozenset[str] = frozenset(
    {"flashcard", "quiz", "matching", "typing", "dictation", "special", "srs"}
)
ALLOWED_STATUS_FILTERS: frozenset[str] = frozenset(
    {"all", "unmastered", "mastered", "due"}
)
ALLOWED_ORDERS: frozenset[str] = frozenset(
    {"random", "original", "hardest", "due_first"}
)
ALLOWED_QUIZ_SUBMODES: frozenset[str] = frozenset(
    {"en_to_vi", "context", "vi_to_en"}
)
ALLOWED_SPECIAL_SUBMODES: frozenset[str] = frozenset({"mixed", "meteor"})
ALLOWED_SRS_MODES: frozenset[str] = frozenset(
    {"flashcard", "quiz", "context", "typing", "dictation"}
)
ALLOWED_EMOJIS: tuple[str, ...] = (
    "📚", "📖", "📝", "✏️", "📕", "⭐", "🎯", "💡", "🔥", "💎", "🎓", "🌟", "✨",
)

# 6-level SRS schedule (Lv0..Lv4 fixed; Lv5 configurable: 0 = mastered/no review, or 15/30/45/60 days)
SRS_BASE_INTERVAL_DAYS: dict[int, int] = {
    0: 0,
    1: 1,
    2: 3,
    3: 7,
    4: 14,
}
ALLOWED_LV5_INTERVAL_DAYS: frozenset[int] = frozenset({0, 15, 30, 45, 60})

DEFAULT_SETTINGS: dict[str, Any] = {
    "sound_effects": True,
    "volume": 70,
    "question_timer_sec": 30,
    "auto_advance": True,
    "auto_advance_sec": 3,
    "quiz_direction": "en_to_vi",
    "accent": "en-US",
    "tts_rate": 1.0,
    "auto_play_audio": True,
    "srs_lv5_interval_days": 0,
    "srs_mode_map": {
        "0": "quiz",
        "1": "quiz",
        "2": "typing",
        "3": "dictation",
        "4": "dictation",
    },
    "auto_add_on_submit": True,
}

_POS_ALIASES: dict[str, str] = {
    "n": "noun",
    "noun": "noun",
    "danh từ": "noun",
    "v": "verb",
    "verb": "verb",
    "động từ": "verb",
    "adj": "adjective",
    "adjective": "adjective",
    "tính từ": "adjective",
    "adv": "adverb",
    "adverb": "adverb",
    "trạng từ": "adverb",
    "prep": "preposition",
    "preposition": "preposition",
    "giới từ": "preposition",
    "conj": "conjunction",
    "conjunction": "conjunction",
    "liên từ": "conjunction",
    "pron": "pronoun",
    "pronoun": "pronoun",
    "phrasal verb": "phrasal verb",
    "phrase": "phrase",
    "cụm từ": "phrase",
    "collocation": "collocation",
    "idiom": "idiom",
}

_STOPWORDS: frozenset[str] = frozenset(
    {
        "a", "an", "the", "to", "in", "on", "at", "of", "for", "by", "with",
        "from", "as", "into", "about", "after", "before", "between", "through",
        "during", "under", "over", "he", "she", "it", "they", "we", "you", "i",
        "him", "her", "them", "us", "his", "its", "their", "our", "your", "my",
        "mine", "hers", "theirs", "ours", "yours", "myself", "himself",
        "herself", "itself", "themselves", "ourselves", "yourself", "this",
        "that", "these", "those", "who", "whom", "whose", "which", "what",
        "where", "when", "why", "how", "is", "are", "was", "were", "be", "been",
        "being", "am", "do", "does", "did", "has", "have", "had", "will",
        "would", "shall", "should", "can", "could", "may", "might", "must",
        "and", "or", "but", "so", "yet", "nor", "if", "not", "no", "yes",
        "very", "too", "also", "just", "only", "more", "most", "less", "least",
        "much", "many", "some", "any", "each", "every", "all", "both", "few",
        "other", "another", "such", "than", "then", "there", "here",
    }
)

_LOCKS_GUARD = threading.Lock()
_PATH_LOCKS: dict[Path, threading.Lock] = {}

_ROADMAP_CACHE_LOCK = threading.Lock()
_ROADMAP_CACHE: dict[Path, list[dict[str, Any]]] = {}

_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")
_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,80}$")


def _get_lock(vocab_path: Path) -> threading.Lock:
    resolved = vocab_path.resolve()
    with _LOCKS_GUARD:
        lock = _PATH_LOCKS.get(resolved)
        if lock is None:
            lock = threading.Lock()
            _PATH_LOCKS[resolved] = lock
        return lock


def _now_utc() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _iso_utc(value: dt.datetime | None = None) -> str:
    stamp = value or _now_utc()
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=dt.timezone.utc)
    return stamp.astimezone(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _parse_iso(raw: str | None) -> dt.datetime | None:
    if not raw or not isinstance(raw, str):
        return None
    text = raw.strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = dt.datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed.astimezone(dt.timezone.utc)


def _today_str(now: dt.datetime | None = None) -> str:
    return (now or _now_utc()).date().isoformat()


def normalize_word(raw: str) -> str:
    """Canonical lowercase normalized key for deduplication and answer comparison."""
    text = unicodedata.normalize("NFKC", str(raw or "")).strip().casefold()
    return _WS_RE.sub(" ", text)


def normalize_answer_text(raw: str) -> str:
    """Normalize typed/dictation answers (case-, whitespace-, and edge-punctuation-insensitive)."""
    text = unicodedata.normalize("NFKC", str(raw or "")).strip().casefold()
    text = text.replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')
    text = re.sub(r"^[\s.,!?;:\"'()\[\]]+|[\s.,!?;:\"'()\[\]]+$", "", text)
    return _WS_RE.sub(" ", text)


def normalize_pos(raw: str | None) -> str:
    cleaned = _WS_RE.sub(" ", unicodedata.normalize("NFKC", str(raw or "")).strip().casefold())
    if not cleaned:
        return ""
    return _POS_ALIASES.get(cleaned, cleaned[:40])


def _clean_str(value: Any, *, max_len: int, field_name: str = "field", required: bool = False) -> str:
    if value is None:
        if required:
            raise ValueError(f"Field '{field_name}' is required")
        return ""
    if not isinstance(value, str):
        raise ValueError(f"Field '{field_name}' must be a string")
    cleaned = unicodedata.normalize("NFKC", value).strip()
    if "\x00" in cleaned:
        raise ValueError(f"Field '{field_name}' contains invalid control characters")
    if required and not cleaned:
        raise ValueError(f"Field '{field_name}' cannot be empty")
    if len(cleaned) > max_len:
        cleaned = cleaned[:max_len].rstrip()
    return cleaned


def _validate_id(raw_id: str, label: str = "id") -> str:
    if not isinstance(raw_id, str) or not _SAFE_ID_RE.fullmatch(raw_id):
        raise ValueError(f"Invalid {label}: {raw_id!r}")
    return raw_id


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def _default_settings() -> dict[str, Any]:
    out = dict(DEFAULT_SETTINGS)
    out["srs_mode_map"] = dict(DEFAULT_SETTINGS["srs_mode_map"])
    return out


def _empty_store(now: dt.datetime | None = None) -> dict[str, Any]:
    now_iso = _iso_utc(now)
    return {
        "version": 1,
        "updated_at": now_iso,
        "profile": {
            "streak_days": 0,
            "longest_streak_days": 0,
            "last_practice_date": None,
            "daily_goal": 20,
            "daily_progress": {
                "date": _today_str(now),
                "reviewed": 0,
                "mastered_today": 0,
            },
            "settings": _default_settings(),
        },
        "sets": {},
        "words": {},
        "sessions": [],
        "deleted_sets": {},
        "deleted_words": {},
    }


def _word_tombstone_key(set_id: str, normalized: str) -> str:
    sid = str(set_id or "").strip()
    norm = str(normalized or "").strip().lower()
    if sid and norm:
        return f"{sid}::{norm}"
    return ""


def _sanitize_tombstones(raw: Any) -> dict[str, str]:
    if not isinstance(raw, dict):
        return {}
    cleaned: dict[str, str] = {}
    for k, v in raw.items():
        if isinstance(k, str) and k.strip() and isinstance(v, str) and v.strip():
            cleaned[k.strip()] = v.strip()
    if len(cleaned) <= MAX_TOMBSTONES:
        return cleaned
    newest = sorted(cleaned.items(), key=lambda kv: (kv[1], kv[0]))[-MAX_TOMBSTONES:]
    return dict(newest)


def _sanitize_settings(raw: Any, base: dict[str, Any] | None = None) -> dict[str, Any]:
    settings = dict(base or _default_settings())
    settings["srs_mode_map"] = dict(settings.get("srs_mode_map") or DEFAULT_SETTINGS["srs_mode_map"])
    if not isinstance(raw, dict):
        return settings

    for bool_key in ("sound_effects", "auto_advance", "auto_play_audio", "auto_add_on_submit"):
        if bool_key in raw and isinstance(raw[bool_key], bool):
            settings[bool_key] = raw[bool_key]

    if "volume" in raw and not isinstance(raw["volume"], bool) and isinstance(raw["volume"], (int, float)):
        settings["volume"] = max(0, min(100, int(raw["volume"])))

    if (
        "question_timer_sec" in raw
        and not isinstance(raw["question_timer_sec"], bool)
        and isinstance(raw["question_timer_sec"], int)
        and raw["question_timer_sec"] in {0, 15, 30, 45, 60}
    ):
        settings["question_timer_sec"] = raw["question_timer_sec"]

    if (
        "auto_advance_sec" in raw
        and not isinstance(raw["auto_advance_sec"], bool)
        and isinstance(raw["auto_advance_sec"], int)
        and 1 <= raw["auto_advance_sec"] <= 10
    ):
        settings["auto_advance_sec"] = raw["auto_advance_sec"]

    if "quiz_direction" in raw and raw["quiz_direction"] in ALLOWED_QUIZ_SUBMODES:
        settings["quiz_direction"] = raw["quiz_direction"]

    if "accent" in raw and raw["accent"] in {"en-US", "en-GB"}:
        settings["accent"] = raw["accent"]

    if (
        "tts_rate" in raw
        and not isinstance(raw["tts_rate"], bool)
        and isinstance(raw["tts_rate"], (int, float))
        and float(raw["tts_rate"]) in {0.75, 1.0, 1.25}
    ):
        settings["tts_rate"] = float(raw["tts_rate"])

    if (
        "srs_lv5_interval_days" in raw
        and not isinstance(raw["srs_lv5_interval_days"], bool)
        and isinstance(raw["srs_lv5_interval_days"], int)
        and raw["srs_lv5_interval_days"] in ALLOWED_LV5_INTERVAL_DAYS
    ):
        settings["srs_lv5_interval_days"] = raw["srs_lv5_interval_days"]

    if isinstance(raw.get("srs_mode_map"), dict):
        mode_map = dict(settings["srs_mode_map"])
        for lvl_key in ("0", "1", "2"):
            val = raw["srs_mode_map"].get(lvl_key)
            if val in ALLOWED_SRS_MODES:
                mode_map[lvl_key] = val
        # Levels 3->4 and 4->5 stay locked to dictation (matching luyentu.com SRS progression)
        mode_map["3"] = "dictation"
        mode_map["4"] = "dictation"
        settings["srs_mode_map"] = mode_map

    return settings


def _normalize_store(data: Any, now: dt.datetime | None = None) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise ValueError("Root vocabulary store must be a JSON object")
    sets = data.get("sets")
    words = data.get("words")
    if not isinstance(sets, dict) or not isinstance(words, dict):
        raise ValueError("Vocabulary store missing 'sets' or 'words' objects")

    store = _empty_store(now)
    store["updated_at"] = data.get("updated_at") if isinstance(data.get("updated_at"), str) else _iso_utc(now)

    raw_profile = data.get("profile") if isinstance(data.get("profile"), dict) else {}
    profile = store["profile"]
    for int_key in ("streak_days", "longest_streak_days", "daily_goal"):
        val = raw_profile.get(int_key)
        if not isinstance(val, bool) and isinstance(val, int) and val >= 0:
            profile[int_key] = val
    if profile["daily_goal"] <= 0:
        profile["daily_goal"] = 20
    if isinstance(raw_profile.get("last_practice_date"), str):
        profile["last_practice_date"] = raw_profile["last_practice_date"]

    today = _today_str(now)
    raw_dp = raw_profile.get("daily_progress") if isinstance(raw_profile.get("daily_progress"), dict) else {}
    if raw_dp.get("date") == today:
        profile["daily_progress"] = {
            "date": today,
            "reviewed": int(raw_dp.get("reviewed") or 0),
            "mastered_today": int(raw_dp.get("mastered_today") or 0),
        }
    profile["settings"] = _sanitize_settings(raw_profile.get("settings"))

    clean_sets: dict[str, dict[str, Any]] = {}
    for sid, sdata in sets.items():
        if not isinstance(sid, str) or not isinstance(sdata, dict):
            continue
        clean_sets[sid] = {
            "id": sid,
            "title": str(sdata.get("title") or sid),
            "description": str(sdata.get("description") or ""),
            "emoji": str(sdata.get("emoji") or "📚"),
            "folder": str(sdata.get("folder") or ""),
            "source": str(sdata.get("source") or "manual"),
            "order_index": int(sdata.get("order_index") or 0),
            "created_at": str(sdata.get("created_at") or store["updated_at"]),
            "updated_at": str(sdata.get("updated_at") or store["updated_at"]),
        }
    store["sets"] = clean_sets

    clean_words: dict[str, dict[str, Any]] = {}
    for wid, wdata in words.items():
        if not isinstance(wid, str) or not isinstance(wdata, dict):
            continue
        sid = str(wdata.get("set_id") or "")
        if sid not in clean_sets:
            continue
        word_text = str(wdata.get("word") or "").strip()
        if not word_text:
            continue
        lvl = wdata.get("srs_level", 0)
        if isinstance(lvl, bool) or not isinstance(lvl, int):
            lvl = 0
        lvl = max(0, min(5, lvl))
        mastered = bool(wdata.get("mastered", False))
        clean_words[wid] = {
            "id": wid,
            "set_id": sid,
            "word": word_text,
            "normalized": normalize_word(word_text),
            "phonetic": str(wdata.get("phonetic") or ""),
            "meaning": str(wdata.get("meaning") or ""),
            "pos": normalize_pos(wdata.get("pos")),
            "example": str(wdata.get("example") or ""),
            "note": str(wdata.get("note") or ""),
            "mastered": mastered,
            "srs_level": lvl,
            "due_at": wdata.get("due_at") if isinstance(wdata.get("due_at"), str) else None,
            "last_reviewed_at": (
                wdata.get("last_reviewed_at")
                if isinstance(wdata.get("last_reviewed_at"), str)
                else None
            ),
            "total_reviews": max(0, int(wdata.get("total_reviews") or 0)),
            "correct_reviews": max(0, int(wdata.get("correct_reviews") or 0)),
            "lapses": max(0, int(wdata.get("lapses") or 0)),
            "order_index": int(wdata.get("order_index") or 0),
            "source": str(wdata.get("source") or "manual"),
            "created_at": str(wdata.get("created_at") or store["updated_at"]),
            "updated_at": str(wdata.get("updated_at") or store["updated_at"]),
        }
    store["words"] = clean_words

    raw_sessions = data.get("sessions") if isinstance(data.get("sessions"), list) else []
    clean_sessions: list[dict[str, Any]] = []
    for sess in raw_sessions[:MAX_SESSIONS_HISTORY]:
        if not isinstance(sess, dict):
            continue
        clean_sessions.append(
            {
                "session_id": str(sess.get("session_id") or _new_id("vs")),
                "timestamp": str(sess.get("timestamp") or store["updated_at"]),
                "mode": str(sess.get("mode") or "quiz"),
                "submode": str(sess.get("submode") or ""),
                "set_id": str(sess.get("set_id") or "all"),
                "set_title": str(sess.get("set_title") or "Tất cả bộ từ"),
                "total": max(0, int(sess.get("total") or 0)),
                "correct_count": max(0, int(sess.get("correct_count") or 0)),
                "wrong_count": max(0, int(sess.get("wrong_count") or 0)),
                "accuracy_pct": float(sess.get("accuracy_pct") or 0.0),
                "duration_seconds": max(0, int(sess.get("duration_seconds") or 0)),
                "wrong_word_ids": [
                    str(x) for x in (sess.get("wrong_word_ids") or []) if isinstance(x, str)
                ][:200],
            }
        )
    store["sessions"] = clean_sessions
    store["deleted_sets"] = _sanitize_tombstones(data.get("deleted_sets"))
    store["deleted_words"] = _sanitize_tombstones(data.get("deleted_words"))
    return store


def _backup_corrupt_file(vocab_path: Path) -> None:
    stamp = _now_utc().strftime("%Y%m%dT%H%M%SZ")
    backup = vocab_path.with_name(f"{vocab_path.stem}.corrupt.{stamp}.{uuid.uuid4().hex[:6]}.json")
    try:
        os.replace(vocab_path, backup)
        print(f"[vocab] Corrupt JSON backed up to {backup}", file=sys.stderr)
    except OSError as exc:
        print(f"[vocab] Failed to backup corrupt file {vocab_path}: {exc}", file=sys.stderr)


def _load_unlocked(vocab_path: Path, now: dt.datetime | None = None) -> tuple[dict[str, Any], bool]:
    if not vocab_path.exists():
        return _empty_store(now), False
    try:
        raw_text = vocab_path.read_text(encoding="utf-8")
        parsed = json.loads(raw_text)
        return _normalize_store(parsed, now), False
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        print(f"[vocab] Recovering from corrupt store {vocab_path}: {exc}", file=sys.stderr)
        _backup_corrupt_file(vocab_path)
        return _empty_store(now), True


def _save_unlocked(vocab_path: Path, store: dict[str, Any], now: dt.datetime | None = None) -> None:
    deleted_sets = _sanitize_tombstones(store.get("deleted_sets"))
    deleted_words = _sanitize_tombstones(store.get("deleted_words"))
    for sid in store.get("sets") or {}:
        deleted_sets.pop(sid, None)
    for wid, wdata in (store.get("words") or {}).items():
        deleted_words.pop(wid, None)
        if isinstance(wdata, dict):
            sem_key = _word_tombstone_key(
                str(wdata.get("set_id") or ""),
                str(wdata.get("normalized") or wdata.get("word") or ""),
            )
            if sem_key:
                deleted_words.pop(sem_key, None)
    store["deleted_sets"] = _sanitize_tombstones(deleted_sets)
    store["deleted_words"] = _sanitize_tombstones(deleted_words)
    store["updated_at"] = _iso_utc(now)
    runtime_paths.atomic_write_json(vocab_path, store)


def is_word_due(word: dict[str, Any], now: dt.datetime | None = None) -> bool:
    """Return True if the word is currently due for SRS review."""
    ref_now = now or _now_utc()
    level = int(word.get("srs_level") or 0)
    due_raw = word.get("due_at")
    if level >= 5 and not due_raw:
        return False
    if not due_raw:
        return level == 0
    due_dt = _parse_iso(due_raw)
    if due_dt is None:
        return True
    return due_dt <= ref_now


def _compute_next_due(level: int, settings: dict[str, Any], now: dt.datetime) -> str | None:
    if level >= 5:
        lv5_days = int(settings.get("srs_lv5_interval_days") or 0)
        if lv5_days <= 0:
            return None
        return _iso_utc(now + dt.timedelta(days=lv5_days))
    days = SRS_BASE_INTERVAL_DAYS.get(level, 1)
    if days <= 0:
        return _iso_utc(now)
    return _iso_utc(now + dt.timedelta(days=days))


def apply_srs_result(
    word: dict[str, Any],
    *,
    is_correct: bool,
    settings: dict[str, Any],
    now: dt.datetime | None = None,
    force_mastered: bool | None = None,
) -> tuple[int, int]:
    """Apply 6-level SRS transition (0..5) in-place and return (prev_level, new_level)."""
    ref_now = now or _now_utc()
    prev_level = max(0, min(5, int(word.get("srs_level") or 0)))
    word["total_reviews"] = int(word.get("total_reviews") or 0) + 1
    word["last_reviewed_at"] = _iso_utc(ref_now)
    word["updated_at"] = _iso_utc(ref_now)

    if is_correct:
        new_level = min(5, prev_level + 1)
        word["correct_reviews"] = int(word.get("correct_reviews") or 0) + 1
        word["srs_level"] = new_level
        word["due_at"] = _compute_next_due(new_level, settings, ref_now)
        if force_mastered is True or new_level >= 3:
            word["mastered"] = True
    else:
        new_level = max(0, prev_level - 1)
        word["lapses"] = int(word.get("lapses") or 0) + 1
        word["srs_level"] = new_level
        word["due_at"] = _iso_utc(ref_now)
        word["mastered"] = False

    if force_mastered is False:
        word["mastered"] = False
    return prev_level, new_level


def _touch_daily_streak(profile: dict[str, Any], reviewed_delta: int, mastered_delta: int, now: dt.datetime) -> None:
    today = _today_str(now)
    yesterday = (now.date() - dt.timedelta(days=1)).isoformat()
    dp = profile.get("daily_progress")
    if not isinstance(dp, dict) or dp.get("date") != today:
        dp = {"date": today, "reviewed": 0, "mastered_today": 0}
        profile["daily_progress"] = dp

    if reviewed_delta > 0:
        dp["reviewed"] = int(dp.get("reviewed") or 0) + reviewed_delta
        last_date = profile.get("last_practice_date")
        if last_date == today:
            pass
        elif last_date == yesterday:
            profile["streak_days"] = int(profile.get("streak_days") or 0) + 1
        else:
            profile["streak_days"] = 1
        profile["last_practice_date"] = today
        if profile["streak_days"] > int(profile.get("longest_streak_days") or 0):
            profile["longest_streak_days"] = profile["streak_days"]

    if mastered_delta > 0:
        dp["mastered_today"] = int(dp.get("mastered_today") or 0) + mastered_delta


def _compute_set_summaries(store: dict[str, Any], now: dt.datetime) -> list[dict[str, Any]]:
    counts: dict[str, dict[str, int]] = {
        sid: {"total": 0, "mastered": 0, "unmastered": 0, "due": 0}
        for sid in store["sets"]
    }
    for word in store["words"].values():
        bucket = counts.get(word["set_id"])
        if bucket is None:
            continue
        bucket["total"] += 1
        if word.get("mastered"):
            bucket["mastered"] += 1
        else:
            bucket["unmastered"] += 1
        if is_word_due(word, now):
            bucket["due"] += 1

    items: list[dict[str, Any]] = []
    for sid, sdata in store["sets"].items():
        c = counts[sid]
        pct = round((c["mastered"] / c["total"]) * 100.0, 1) if c["total"] > 0 else 0.0
        items.append(
            {
                **sdata,
                "total_words": c["total"],
                "mastered_count": c["mastered"],
                "unmastered_count": c["unmastered"],
                "due_count": c["due"],
                "mastery_pct": pct,
            }
        )
    items.sort(key=lambda s: (s.get("order_index", 0), s.get("title", "")))
    return items


# ---------------------------------------------------------------------------
# Public CRUD & Overview Operations
# ---------------------------------------------------------------------------


def get_overview(vocab_path: Path = DEFAULT_VOCAB_PATH, now: dt.datetime | None = None) -> dict[str, Any]:
    ref_now = now or _now_utc()
    with _get_lock(vocab_path):
        store, recovered = _load_unlocked(vocab_path, ref_now)

    sets = _compute_set_summaries(store, ref_now)
    total_words = len(store["words"])
    mastered_words = sum(1 for w in store["words"].values() if w.get("mastered"))
    unmastered_words = total_words - mastered_words
    due_words = sum(1 for w in store["words"].values() if is_word_due(w, ref_now))

    level_counts = {str(lvl): 0 for lvl in range(6)}
    for w in store["words"].values():
        lvl = max(0, min(5, int(w.get("srs_level") or 0)))
        level_counts[str(lvl)] += 1

    mastery_pct = round((mastered_words / total_words) * 100.0, 1) if total_words > 0 else 0.0
    result: dict[str, Any] = {
        "profile": store["profile"],
        "stats": {
            "total_sets": len(sets),
            "total_words": total_words,
            "mastered_words": mastered_words,
            "unmastered_words": unmastered_words,
            "due_words": due_words,
            "mastery_pct": mastery_pct,
            "srs_levels": level_counts,
        },
        "sets": sets,
        "sessions": store["sessions"][:30],
    }
    if recovered:
        result["recovered_from_corrupt"] = True
    return result


def update_settings(
    patch: dict[str, Any],
    vocab_path: Path = DEFAULT_VOCAB_PATH,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    if not isinstance(patch, dict):
        raise ValueError("Settings payload must be an object")
    ref_now = now or _now_utc()
    with _get_lock(vocab_path):
        store, _ = _load_unlocked(vocab_path, ref_now)
        updated = _sanitize_settings(patch, store["profile"]["settings"])
        store["profile"]["settings"] = updated
        if (
            "daily_goal" in patch
            and not isinstance(patch["daily_goal"], bool)
            and isinstance(patch["daily_goal"], int)
            and 5 <= patch["daily_goal"] <= 500
        ):
            store["profile"]["daily_goal"] = patch["daily_goal"]
        _save_unlocked(vocab_path, store, ref_now)
        return {"settings": updated, "daily_goal": store["profile"]["daily_goal"]}


def list_sets(vocab_path: Path = DEFAULT_VOCAB_PATH, now: dt.datetime | None = None) -> list[dict[str, Any]]:
    ref_now = now or _now_utc()
    with _get_lock(vocab_path):
        store, _ = _load_unlocked(vocab_path, ref_now)
    return _compute_set_summaries(store, ref_now)


def create_set(
    *,
    title: str,
    description: str = "",
    emoji: str = "📚",
    folder: str = "",
    set_id: str | None = None,
    source: str = "manual",
    vocab_path: Path = DEFAULT_VOCAB_PATH,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    clean_title = _clean_str(title, max_len=100, field_name="title", required=True)
    clean_desc = _clean_str(description, max_len=300, field_name="description")
    clean_folder = _clean_str(folder, max_len=80, field_name="folder")
    clean_emoji = _clean_str(emoji, max_len=8, field_name="emoji") or "📚"
    ref_now = now or _now_utc()
    now_iso = _iso_utc(ref_now)

    with _get_lock(vocab_path):
        store, _ = _load_unlocked(vocab_path, ref_now)
        sid = _validate_id(set_id, "set_id") if set_id else _new_id("set")
        if sid in store["sets"]:
            raise ValueError(f"Vocabulary set already exists: {sid}")
        min_order = min((int(s.get("order_index") or 0) for s in store["sets"].values()), default=0)
        entry = {
            "id": sid,
            "title": clean_title,
            "description": clean_desc,
            "emoji": clean_emoji,
            "folder": clean_folder,
            "source": _clean_str(source, max_len=40, field_name="source") or "manual",
            "order_index": min_order - 1,
            "created_at": now_iso,
            "updated_at": now_iso,
        }
        store["sets"][sid] = entry
        _save_unlocked(vocab_path, store, ref_now)
        return {
            **entry,
            "total_words": 0,
            "mastered_count": 0,
            "unmastered_count": 0,
            "due_count": 0,
            "mastery_pct": 0.0,
        }


def update_set(
    set_id: str,
    patch: dict[str, Any],
    vocab_path: Path = DEFAULT_VOCAB_PATH,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    sid = _validate_id(set_id, "set_id")
    if not isinstance(patch, dict):
        raise ValueError("Update payload must be an object")
    ref_now = now or _now_utc()
    with _get_lock(vocab_path):
        store, _ = _load_unlocked(vocab_path, ref_now)
        existing = store["sets"].get(sid)
        if existing is None:
            raise KeyError(f"Set not found: {sid}")
        if "title" in patch:
            existing["title"] = _clean_str(patch["title"], max_len=100, field_name="title", required=True)
        if "description" in patch:
            existing["description"] = _clean_str(patch["description"], max_len=300, field_name="description")
        if "emoji" in patch:
            existing["emoji"] = _clean_str(patch["emoji"], max_len=8, field_name="emoji") or "📚"
        if "folder" in patch:
            existing["folder"] = _clean_str(patch["folder"], max_len=80, field_name="folder")
        existing["updated_at"] = _iso_utc(ref_now)
        _save_unlocked(vocab_path, store, ref_now)
        summaries = {s["id"]: s for s in _compute_set_summaries(store, ref_now)}
        return summaries[sid]


def delete_set(
    set_id: str,
    vocab_path: Path = DEFAULT_VOCAB_PATH,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    sid = _validate_id(set_id, "set_id")
    ref_now = now or _now_utc()
    with _get_lock(vocab_path):
        store, _ = _load_unlocked(vocab_path, ref_now)
        if sid not in store["sets"]:
            raise KeyError(f"Set not found: {sid}")
        now_iso = _iso_utc(ref_now)
        del store["sets"][sid]
        store.setdefault("deleted_sets", {})[sid] = now_iso
        deleted_words = store.setdefault("deleted_words", {})
        removed_ids = [wid for wid, w in store["words"].items() if w["set_id"] == sid]
        for wid in removed_ids:
            w = store["words"].pop(wid)
            deleted_words[wid] = now_iso
            sem_key = _word_tombstone_key(sid, str(w.get("normalized") or w.get("word") or ""))
            if sem_key:
                deleted_words[sem_key] = now_iso
        _save_unlocked(vocab_path, store, ref_now)
        return {"deleted_set_id": sid, "deleted_words": len(removed_ids)}


def list_words(
    *,
    set_id: str | None = None,
    status: str = "all",
    srs_level: int | None = None,
    query: str = "",
    vocab_path: Path = DEFAULT_VOCAB_PATH,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    if status not in ALLOWED_STATUS_FILTERS:
        raise ValueError(f"Invalid status filter: {status!r}")
    ref_now = now or _now_utc()
    q_norm = normalize_word(query) if query else ""

    with _get_lock(vocab_path):
        store, _ = _load_unlocked(vocab_path, ref_now)

    if set_id and set_id != "all" and set_id not in store["sets"]:
        raise KeyError(f"Set not found: {set_id}")

    set_titles = {sid: s["title"] for sid, s in store["sets"].items()}
    matched: list[dict[str, Any]] = []
    for word in store["words"].values():
        if set_id and set_id != "all" and word["set_id"] != set_id:
            continue
        due_now = is_word_due(word, ref_now)
        if status == "mastered" and not word.get("mastered"):
            continue
        if status == "unmastered" and word.get("mastered"):
            continue
        if status == "due" and not due_now:
            continue
        if srs_level is not None and int(word.get("srs_level") or 0) != srs_level:
            continue
        if q_norm:
            hay = " ".join(
                [
                    word.get("word", ""),
                    word.get("meaning", ""),
                    word.get("phonetic", ""),
                    word.get("pos", ""),
                    word.get("example", ""),
                    word.get("note", ""),
                ]
            )
            if q_norm not in normalize_word(hay):
                continue
        matched.append(
            {
                **word,
                "set_title": set_titles.get(word["set_id"], word["set_id"]),
                "is_due": due_now,
            }
        )

    matched.sort(key=lambda w: (w.get("set_id", ""), w.get("order_index", 0), w.get("word", "").lower()))
    return {"total": len(matched), "words": matched}


def _find_duplicate_word_in_set(
    store: dict[str, Any],
    set_id: str,
    norm_word: str,
    norm_pos: str,
) -> dict[str, Any] | None:
    for w in store["words"].values():
        if w["set_id"] == set_id and w["normalized"] == norm_word:
            if not norm_pos or not w.get("pos") or w.get("pos") == norm_pos:
                return w
    return None


def _ensure_auto_practice_set_unlocked(store: dict[str, Any], now_iso: str) -> dict[str, Any]:
    existing = store["sets"].get(AUTO_PRACTICE_SET_ID)
    if existing is not None:
        return existing
    min_order = min((int(s.get("order_index") or 0) for s in store["sets"].values()), default=0)
    created = {
        "id": AUTO_PRACTICE_SET_ID,
        "title": "Từ mới khi làm bài",
        "description": "Tự động lưu từ mới và cụm Collocation gặp trong quá trình luyện đề TOEIC.",
        "emoji": "✨",
        "folder": "Tự động",
        "source": "auto_practice",
        "order_index": min_order - 1,
        "created_at": now_iso,
        "updated_at": now_iso,
    }
    store["sets"][AUTO_PRACTICE_SET_ID] = created
    return created


def add_word(
    *,
    set_id: str,
    word: str,
    meaning: str,
    phonetic: str = "",
    pos: str = "",
    example: str = "",
    note: str = "",
    mastered: bool = False,
    srs_level: int = 0,
    source: str = "manual",
    vocab_path: Path = DEFAULT_VOCAB_PATH,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    sid = _validate_id(set_id, "set_id")
    clean_word = _clean_str(word, max_len=140, field_name="word", required=True)
    clean_meaning = _clean_str(meaning, max_len=500, field_name="meaning", required=True)
    clean_phonetic = _clean_str(phonetic, max_len=120, field_name="phonetic")
    clean_pos = normalize_pos(pos)
    clean_example = _clean_str(example, max_len=1000, field_name="example")
    clean_note = _clean_str(note, max_len=1000, field_name="note")
    if isinstance(mastered, bool) is False:
        raise ValueError("Field 'mastered' must be a boolean")
    if isinstance(srs_level, bool) or not isinstance(srs_level, int) or not (0 <= srs_level <= 5):
        raise ValueError("Field 'srs_level' must be an integer between 0 and 5")

    ref_now = now or _now_utc()
    now_iso = _iso_utc(ref_now)
    norm_w = normalize_word(clean_word)

    with _get_lock(vocab_path):
        store, _ = _load_unlocked(vocab_path, ref_now)
        if sid == AUTO_PRACTICE_SET_ID and sid not in store["sets"]:
            _ensure_auto_practice_set_unlocked(store, now_iso)
        if sid not in store["sets"]:
            raise KeyError(f"Set not found: {sid}")

        dup = _find_duplicate_word_in_set(store, sid, norm_w, clean_pos)
        if dup is not None:
            if clean_meaning and not dup.get("meaning"):
                dup["meaning"] = clean_meaning
            if clean_phonetic and not dup.get("phonetic"):
                dup["phonetic"] = clean_phonetic
            if clean_pos and not dup.get("pos"):
                dup["pos"] = clean_pos
            if clean_example and not dup.get("example"):
                dup["example"] = clean_example
            if clean_note and not dup.get("note"):
                dup["note"] = clean_note
            dup["updated_at"] = now_iso
            _save_unlocked(vocab_path, store, ref_now)
            return {"status": "duplicate_merged", "word": {**dup, "is_due": is_word_due(dup, ref_now)}}

        next_order = sum(1 for w in store["words"].values() if w["set_id"] == sid)
        wid = _new_id("w")
        entry = {
            "id": wid,
            "set_id": sid,
            "word": clean_word,
            "normalized": norm_w,
            "phonetic": clean_phonetic,
            "meaning": clean_meaning,
            "pos": clean_pos,
            "example": clean_example,
            "note": clean_note,
            "mastered": mastered,
            "srs_level": srs_level,
            "due_at": _compute_next_due(srs_level, store["profile"]["settings"], ref_now)
            if srs_level > 0
            else now_iso,
            "last_reviewed_at": None,
            "total_reviews": 0,
            "correct_reviews": 0,
            "lapses": 0,
            "order_index": next_order,
            "source": _clean_str(source, max_len=40, field_name="source") or "manual",
            "created_at": now_iso,
            "updated_at": now_iso,
        }
        store["words"][wid] = entry
        store["sets"][sid]["updated_at"] = now_iso
        _save_unlocked(vocab_path, store, ref_now)
        return {"status": "added", "word": {**entry, "is_due": is_word_due(entry, ref_now)}}


def update_word(
    word_id: str,
    patch: dict[str, Any],
    vocab_path: Path = DEFAULT_VOCAB_PATH,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    wid = _validate_id(word_id, "word_id")
    if not isinstance(patch, dict):
        raise ValueError("Update payload must be an object")
    ref_now = now or _now_utc()
    now_iso = _iso_utc(ref_now)

    with _get_lock(vocab_path):
        store, _ = _load_unlocked(vocab_path, ref_now)
        entry = store["words"].get(wid)
        if entry is None:
            raise KeyError(f"Word not found: {wid}")

        if "set_id" in patch:
            new_sid = _validate_id(patch["set_id"], "set_id")
            if new_sid not in store["sets"]:
                raise KeyError(f"Set not found: {new_sid}")
            entry["set_id"] = new_sid
        if "word" in patch:
            clean_w = _clean_str(patch["word"], max_len=140, field_name="word", required=True)
            entry["word"] = clean_w
            entry["normalized"] = normalize_word(clean_w)
        if "meaning" in patch:
            entry["meaning"] = _clean_str(patch["meaning"], max_len=500, field_name="meaning", required=True)
        if "phonetic" in patch:
            entry["phonetic"] = _clean_str(patch["phonetic"], max_len=120, field_name="phonetic")
        if "pos" in patch:
            entry["pos"] = normalize_pos(patch["pos"])
        if "example" in patch:
            entry["example"] = _clean_str(patch["example"], max_len=1000, field_name="example")
        if "note" in patch:
            entry["note"] = _clean_str(patch["note"], max_len=1000, field_name="note")
        if "mastered" in patch:
            if not isinstance(patch["mastered"], bool):
                raise ValueError("Field 'mastered' must be a boolean")
            entry["mastered"] = patch["mastered"]
            if not patch["mastered"] and entry["srs_level"] >= 5:
                entry["srs_level"] = 0
                entry["due_at"] = now_iso
        if "srs_level" in patch:
            lvl = patch["srs_level"]
            if isinstance(lvl, bool) or not isinstance(lvl, int) or not (0 <= lvl <= 5):
                raise ValueError("Field 'srs_level' must be an integer between 0 and 5")
            entry["srs_level"] = lvl
            entry["due_at"] = _compute_next_due(lvl, store["profile"]["settings"], ref_now)
            if lvl == 5 and "mastered" not in patch:
                entry["mastered"] = True
            elif lvl == 0 and "mastered" not in patch:
                entry["mastered"] = False

        entry["updated_at"] = now_iso
        _save_unlocked(vocab_path, store, ref_now)
        return {**entry, "is_due": is_word_due(entry, ref_now)}


def delete_word(
    word_id: str,
    vocab_path: Path = DEFAULT_VOCAB_PATH,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    wid = _validate_id(word_id, "word_id")
    ref_now = now or _now_utc()
    with _get_lock(vocab_path):
        store, _ = _load_unlocked(vocab_path, ref_now)
        if wid not in store["words"]:
            raise KeyError(f"Word not found: {wid}")
        now_iso = _iso_utc(ref_now)
        removed_word = store["words"].pop(wid)
        deleted_words = store.setdefault("deleted_words", {})
        deleted_words[wid] = now_iso
        sem_key = _word_tombstone_key(
            str(removed_word.get("set_id") or ""),
            str(removed_word.get("normalized") or removed_word.get("word") or ""),
        )
        if sem_key:
            deleted_words[sem_key] = now_iso
        _save_unlocked(vocab_path, store, ref_now)
        return {"deleted_word_id": wid}


# ---------------------------------------------------------------------------
# Import / Export (CSV luyentu.com, JSON, quick text)
# ---------------------------------------------------------------------------


def _parse_csv_rows(raw_text: str) -> list[dict[str, Any]]:
    cleaned = raw_text.lstrip("\ufeff")
    reader = csv.DictReader(io.StringIO(cleaned))
    if not reader.fieldnames:
        raise ValueError("CSV input has no header row")
    out: list[dict[str, Any]] = []
    for row in reader:
        norm_row = {str(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
        word = norm_row.get("từ vựng") or norm_row.get("tu vung") or norm_row.get("word") or norm_row.get("term") or ""
        meaning = norm_row.get("nghĩa") or norm_row.get("nghia") or norm_row.get("meaning") or norm_row.get("definition") or ""
        if not word or not meaning:
            continue
        out.append(
            {
                "word": word,
                "phonetic": norm_row.get("phiên âm") or norm_row.get("phien am") or norm_row.get("phonetic") or norm_row.get("ipa") or "",
                "meaning": meaning,
                "pos": norm_row.get("loại từ") or norm_row.get("loai tu") or norm_row.get("pos") or norm_row.get("part_of_speech") or "",
                "example": norm_row.get("ví dụ") or norm_row.get("vi du") or norm_row.get("example") or "",
                "note": norm_row.get("ghi chú") or norm_row.get("ghi chu") or norm_row.get("note") or "",
            }
        )
    return out


def _parse_quick_text_rows(raw_text: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for raw_line in raw_text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        parts: list[str]
        if "\t" in line:
            parts = [p.strip() for p in line.split("\t")]
        elif " - " in line:
            parts = [p.strip() for p in line.split(" - ", 1)]
        elif " — " in line:
            parts = [p.strip() for p in line.split(" — ", 1)]
        elif ":" in line:
            parts = [p.strip() for p in line.split(":", 1)]
        else:
            continue
        if len(parts) < 2 or not parts[0] or not parts[1]:
            continue
        out.append(
            {
                "word": parts[0],
                "meaning": parts[1],
                "phonetic": parts[2] if len(parts) > 2 else "",
                "pos": parts[3] if len(parts) > 3 else "",
                "example": parts[4] if len(parts) > 4 else "",
                "note": parts[5] if len(parts) > 5 else "",
            }
        )
    return out


def import_vocab(
    *,
    fmt: str,
    content: str | None = None,
    items: list[dict[str, Any]] | None = None,
    set_id: str | None = None,
    new_set_title: str | None = None,
    new_set_emoji: str = "📚",
    new_set_description: str = "",
    source: str = "import",
    vocab_path: Path = DEFAULT_VOCAB_PATH,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    if fmt not in {"csv", "json", "text", "items"}:
        raise ValueError(f"Unsupported import format: {fmt!r}")

    parsed_items: list[dict[str, Any]]
    if fmt == "items":
        if not isinstance(items, list):
            raise ValueError("Field 'items' must be a list")
        parsed_items = items
    else:
        if not isinstance(content, str) or not content.strip():
            raise ValueError("Field 'content' must be a non-empty string")
        if len(content.encode("utf-8")) > MAX_RAW_IMPORT_BYTES:
            raise ValueError(f"Import content exceeds {MAX_RAW_IMPORT_BYTES} bytes")
        if fmt == "csv":
            parsed_items = _parse_csv_rows(content)
        elif fmt == "text":
            parsed_items = _parse_quick_text_rows(content)
        else:
            try:
                raw_json = json.loads(content)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON import: {exc.msg}") from exc
            if isinstance(raw_json, dict) and isinstance(raw_json.get("words"), list):
                parsed_items = raw_json["words"]
            elif isinstance(raw_json, list):
                parsed_items = raw_json
            else:
                raise ValueError("JSON import must be a list of words or an object containing 'words'")

    if len(parsed_items) > MAX_BULK_IMPORT_ITEMS:
        raise ValueError(f"Too many items in one import (max {MAX_BULK_IMPORT_ITEMS})")
    if not parsed_items:
        raise ValueError("No valid vocabulary rows found to import")

    ref_now = now or _now_utc()
    now_iso = _iso_utc(ref_now)

    with _get_lock(vocab_path):
        store, _ = _load_unlocked(vocab_path, ref_now)

        target_sid: str
        if set_id:
            target_sid = _validate_id(set_id, "set_id")
            if target_sid not in store["sets"]:
                raise KeyError(f"Set not found: {target_sid}")
        else:
            title = _clean_str(
                new_set_title or f"Bộ từ nhập ({_today_str(ref_now)})",
                max_len=100,
                field_name="new_set_title",
                required=True,
            )
            target_sid = _new_id("set")
            min_order = min((int(s.get("order_index") or 0) for s in store["sets"].values()), default=0)
            store["sets"][target_sid] = {
                "id": target_sid,
                "title": title,
                "description": _clean_str(new_set_description, max_len=300, field_name="new_set_description"),
                "emoji": _clean_str(new_set_emoji, max_len=8, field_name="new_set_emoji") or "📚",
                "folder": "",
                "source": _clean_str(source, max_len=40, field_name="source") or "import",
                "order_index": min_order - 1,
                "created_at": now_iso,
                "updated_at": now_iso,
            }

        added = 0
        merged = 0
        skipped = 0
        next_order = sum(1 for w in store["words"].values() if w["set_id"] == target_sid)

        for raw in parsed_items:
            if not isinstance(raw, dict):
                skipped += 1
                continue
            raw_w = str(raw.get("word") or "").strip()
            raw_m = str(raw.get("meaning") or "").strip()
            if not raw_w or not raw_m:
                skipped += 1
                continue
            clean_w = _clean_str(raw_w, max_len=140, field_name="word")
            clean_m = _clean_str(raw_m, max_len=500, field_name="meaning")
            clean_ph = _clean_str(raw.get("phonetic") or "", max_len=120, field_name="phonetic")
            clean_pos = normalize_pos(raw.get("pos"))
            clean_ex = _clean_str(raw.get("example") or "", max_len=1000, field_name="example")
            clean_note = _clean_str(raw.get("note") or "", max_len=1000, field_name="note")
            mastered = bool(raw.get("mastered", False))
            srs_lvl = raw.get("srs_level", 0)
            if isinstance(srs_lvl, bool) or not isinstance(srs_lvl, int):
                srs_lvl = 0
            srs_lvl = max(0, min(5, srs_lvl))
            norm_w = normalize_word(clean_w)

            dup = _find_duplicate_word_in_set(store, target_sid, norm_w, clean_pos)
            if dup is not None:
                changed = False
                if clean_ph and not dup.get("phonetic"):
                    dup["phonetic"] = clean_ph
                    changed = True
                if clean_pos and not dup.get("pos"):
                    dup["pos"] = clean_pos
                    changed = True
                if clean_ex and not dup.get("example"):
                    dup["example"] = clean_ex
                    changed = True
                if clean_note and not dup.get("note"):
                    dup["note"] = clean_note
                    changed = True
                if changed:
                    dup["updated_at"] = now_iso
                merged += 1
                continue

            wid = _new_id("w")
            store["words"][wid] = {
                "id": wid,
                "set_id": target_sid,
                "word": clean_w,
                "normalized": norm_w,
                "phonetic": clean_ph,
                "meaning": clean_m,
                "pos": clean_pos,
                "example": clean_ex,
                "note": clean_note,
                "mastered": mastered,
                "srs_level": srs_lvl,
                "due_at": raw.get("due_at")
                if isinstance(raw.get("due_at"), str)
                else (
                    _compute_next_due(srs_lvl, store["profile"]["settings"], ref_now)
                    if srs_lvl > 0
                    else now_iso
                ),
                "last_reviewed_at": None,
                "total_reviews": 0,
                "correct_reviews": 0,
                "lapses": 0,
                "order_index": next_order,
                "source": _clean_str(source, max_len=40, field_name="source") or "import",
                "created_at": now_iso,
                "updated_at": now_iso,
            }
            next_order += 1
            added += 1

        store["sets"][target_sid]["updated_at"] = now_iso
        _save_unlocked(vocab_path, store, ref_now)
        summaries = {s["id"]: s for s in _compute_set_summaries(store, ref_now)}
        return {
            "set": summaries[target_sid],
            "added": added,
            "merged_duplicates": merged,
            "skipped": skipped,
        }


def export_vocab(
    *,
    fmt: str = "csv",
    set_id: str | None = None,
    vocab_path: Path = DEFAULT_VOCAB_PATH,
) -> tuple[bytes, str, str]:
    """Return (payload_bytes, content_type, download_filename)."""
    if fmt not in {"csv", "json"}:
        raise ValueError(f"Unsupported export format: {fmt!r}")
    data = list_words(set_id=set_id, status="all", vocab_path=vocab_path)
    words = data["words"]
    stem = f"toeic_vocab_{set_id}" if set_id and set_id != "all" else "toeic_vocab_all"
    stamp = _today_str()

    if fmt == "json":
        payload = json.dumps(
            {
                "exported_at": _iso_utc(),
                "set_id": set_id or "all",
                "total": len(words),
                "words": [
                    {
                        "word": w["word"],
                        "phonetic": w["phonetic"],
                        "meaning": w["meaning"],
                        "pos": w["pos"],
                        "example": w["example"],
                        "note": w["note"],
                        "mastered": w["mastered"],
                        "srs_level": w["srs_level"],
                        "set_title": w.get("set_title", ""),
                    }
                    for w in words
                ],
            },
            ensure_ascii=False,
            indent=2,
        ).encode("utf-8")
        return payload, "application/json; charset=utf-8", f"{stem}_{stamp}.json"

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Từ vựng", "Phiên âm", "Nghĩa", "Loại từ", "Ví dụ", "Ghi chú"])
    for w in words:
        writer.writerow([w["word"], w["phonetic"], w["meaning"], w["pos"], w["example"], w["note"]])
    csv_bytes = ("\ufeff" + buf.getvalue()).encode("utf-8")
    return csv_bytes, "text/csv; charset=utf-8", f"{stem}_{stamp}.csv"


# ---------------------------------------------------------------------------
# Practice Session Generator & Grader (6 Modes + SRS, ZERO coins/xu)
# ---------------------------------------------------------------------------


def _build_cloze_sentence(word_text: str, example: str) -> str | None:
    if not example or not word_text:
        return None
    target = word_text.strip()
    if not target:
        return None
    pattern = re.compile(rf"\b{re.escape(target)}(?:s|es|ed|ing|d)?\b", re.IGNORECASE)
    if pattern.search(example):
        return pattern.sub("______", example, count=1)
    # Try matching first significant word of multi-word phrase
    first_token = target.split()[0]
    if len(first_token) >= 4:
        p2 = re.compile(rf"\b{re.escape(first_token)}(?:s|es|ed|ing|d)?\b", re.IGNORECASE)
        if p2.search(example):
            return p2.sub("______", example, count=1)
    return None


def _build_masked_hint(word_text: str) -> str:
    tokens = word_text.split()
    masked_tokens: list[str] = []
    for tok in tokens:
        if len(tok) <= 1:
            masked_tokens.append(tok)
        else:
            masked_tokens.append(tok[0] + " " + " ".join("_" if ch.isalnum() else ch for ch in tok[1:]))
    return "   ".join(masked_tokens)


def _pick_distractors(
    target: dict[str, Any],
    all_words: list[dict[str, Any]],
    *,
    field: str,
    rng: random.Random,
    needed: int = 3,
) -> list[dict[str, Any]]:
    target_id = target["id"]
    target_norm_word = target["normalized"]
    target_norm_meaning = normalize_word(target["meaning"])
    target_set = target["set_id"]
    target_pos = target.get("pos", "")

    tiers: list[list[dict[str, Any]]] = [[], [], [], []]
    for cand in all_words:
        if cand["id"] == target_id:
            continue
        if cand["normalized"] == target_norm_word:
            continue
        if normalize_word(cand["meaning"]) == target_norm_meaning:
            continue
        if not str(cand.get(field) or "").strip():
            continue
        same_set = cand["set_id"] == target_set
        same_pos = bool(target_pos and cand.get("pos") == target_pos)
        if same_set and same_pos:
            tiers[0].append(cand)
        elif same_set:
            tiers[1].append(cand)
        elif same_pos:
            tiers[2].append(cand)
        else:
            tiers[3].append(cand)

    chosen: list[dict[str, Any]] = []
    seen_vals: set[str] = {normalize_word(str(target.get(field) or ""))}
    for tier in tiers:
        rng.shuffle(tier)
        for cand in tier:
            val_norm = normalize_word(str(cand.get(field) or ""))
            if val_norm in seen_vals:
                continue
            seen_vals.add(val_norm)
            chosen.append(cand)
            if len(chosen) >= needed:
                return chosen
    return chosen


def _make_quiz_options(
    target: dict[str, Any],
    all_words: list[dict[str, Any]],
    *,
    show_field: str,
    rng: random.Random,
) -> list[dict[str, Any]]:
    distractors = _pick_distractors(target, all_words, field=show_field, rng=rng, needed=3)
    pool = [{"text": target[show_field], "word_id": target["id"], "is_correct": True}] + [
        {"text": d[show_field], "word_id": d["id"], "is_correct": False}
        for d in distractors
    ]
    rng.shuffle(pool)
    keys = ("1", "2", "3", "4")
    return [
        {
            "key": keys[idx],
            "text": opt["text"],
            "word_id": opt["word_id"],
            "is_correct": opt["is_correct"],
        }
        for idx, opt in enumerate(pool)
    ]


def _word_difficulty_score(word: dict[str, Any]) -> float:
    lapses = int(word.get("lapses") or 0)
    total = int(word.get("total_reviews") or 0)
    correct = int(word.get("correct_reviews") or 0)
    wrong = max(0, total - correct)
    lvl = int(word.get("srs_level") or 0)
    return lapses * 3.0 + wrong * 1.5 + (5 - lvl) * 0.5


def start_session(
    *,
    mode: str,
    set_id: str = "all",
    status_filter: str = "unmastered",
    order: str = "random",
    count: int = 20,
    quiz_submode: str = "en_to_vi",
    special_submode: str = "mixed",
    word_ids: list[str] | None = None,
    seed: int | None = None,
    vocab_path: Path = DEFAULT_VOCAB_PATH,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    if mode not in ALLOWED_MODES:
        raise ValueError(f"Unsupported mode: {mode!r}")
    if status_filter not in ALLOWED_STATUS_FILTERS:
        raise ValueError(f"Unsupported status_filter: {status_filter!r}")
    if order not in ALLOWED_ORDERS:
        raise ValueError(f"Unsupported order: {order!r}")
    if quiz_submode not in ALLOWED_QUIZ_SUBMODES:
        raise ValueError(f"Unsupported quiz_submode: {quiz_submode!r}")
    if special_submode not in ALLOWED_SPECIAL_SUBMODES:
        raise ValueError(f"Unsupported special_submode: {special_submode!r}")
    if isinstance(count, bool) or not isinstance(count, int) or count < 0 or count > 500:
        raise ValueError("Field 'count' must be an integer between 0 and 500")

    ref_now = now or _now_utc()
    rng = random.Random(seed) if seed is not None else random.Random()

    with _get_lock(vocab_path):
        store, _ = _load_unlocked(vocab_path, ref_now)

    settings = store["profile"]["settings"]
    all_words = list(store["words"].values())

    if set_id != "all" and set_id not in store["sets"]:
        raise KeyError(f"Set not found: {set_id}")

    if word_ids:
        wanted = [wid for wid in word_ids if wid in store["words"]]
        pool = [store["words"][wid] for wid in wanted]
        effective_filter = "custom"
    else:
        effective_filter = "due" if mode == "srs" else status_filter
        pool = []
        for w in all_words:
            if set_id != "all" and w["set_id"] != set_id:
                continue
            if effective_filter == "unmastered" and w.get("mastered"):
                continue
            if effective_filter == "mastered" and not w.get("mastered"):
                continue
            if effective_filter == "due" and not is_word_due(w, ref_now):
                continue
            pool.append(w)

    if order == "random":
        rng.shuffle(pool)
    elif order == "original":
        pool.sort(key=lambda w: (w.get("set_id", ""), w.get("order_index", 0)))
    elif order == "hardest":
        pool.sort(key=lambda w: (-_word_difficulty_score(w), w.get("srs_level", 0)))
    elif order == "due_first":
        def _due_key(w: dict[str, Any]) -> tuple[int, str, int]:
            due_dt = _parse_iso(w.get("due_at"))
            return (0 if is_word_due(w, ref_now) else 1, due_dt.isoformat() if due_dt else "9999", int(w.get("srs_level") or 0))
        pool.sort(key=_due_key)

    available_count = len(pool)
    selected = pool if count == 0 else pool[:count]

    if mode == "matching" and len(selected) < 2:
        raise ValueError("Chế độ Nối từ với nghĩa cần ít nhất 2 từ. Hãy đổi bộ lọc hoặc thêm từ mới.")

    set_title = "Tất cả bộ từ" if set_id == "all" else store["sets"][set_id]["title"]
    srs_mode_map = settings.get("srs_mode_map") or DEFAULT_SETTINGS["srs_mode_map"]
    mixed_cycle = ("quiz", "typing", "dictation", "context")

    cards: list[dict[str, Any]] = []
    for idx, w in enumerate(selected):
        lvl = int(w.get("srs_level") or 0)
        card: dict[str, Any] = {
            "word_id": w["id"],
            "set_id": w["set_id"],
            "set_title": store["sets"][w["set_id"]]["title"],
            "word": w["word"],
            "phonetic": w["phonetic"],
            "meaning": w["meaning"],
            "pos": w["pos"],
            "example": w["example"],
            "note": w["note"],
            "mastered": bool(w.get("mastered")),
            "srs_level": lvl,
            "masked_hint": _build_masked_hint(w["word"]),
            "hints_disabled": False,
        }

        if mode == "srs":
            step_mode = srs_mode_map.get(str(min(4, lvl)), "dictation")
            if lvl >= 3:
                step_mode = "dictation"
                card["hints_disabled"] = True
            card["exercise_type"] = step_mode
        elif mode == "special":
            if special_submode == "meteor":
                card["exercise_type"] = "meteor"
            else:
                picked = mixed_cycle[idx % len(mixed_cycle)]
                if picked == "context" and not _build_cloze_sentence(w["word"], w["example"]):
                    picked = "quiz"
                card["exercise_type"] = picked
        elif mode == "quiz":
            card["exercise_type"] = "context" if quiz_submode == "context" else "quiz"
        else:
            card["exercise_type"] = mode

        ex_type = card["exercise_type"]
        if ex_type == "quiz":
            direction = quiz_submode if mode == "quiz" else "en_to_vi"
            card["quiz_direction"] = direction
            show_field = "word" if direction == "vi_to_en" else "meaning"
            card["options"] = _make_quiz_options(w, all_words, show_field=show_field, rng=rng)
        elif ex_type == "context":
            cloze = _build_cloze_sentence(w["word"], w["example"])
            if cloze:
                card["cloze_sentence"] = cloze
                card["quiz_direction"] = "context"
                card["options"] = _make_quiz_options(w, all_words, show_field="word", rng=rng)
            else:
                card["exercise_type"] = "quiz"
                card["quiz_direction"] = "en_to_vi"
                card["options"] = _make_quiz_options(w, all_words, show_field="meaning", rng=rng)

        cards.append(card)

    return {
        "session_id": _new_id("vs"),
        "mode": mode,
        "submode": quiz_submode if mode == "quiz" else (special_submode if mode == "special" else ""),
        "set_id": set_id,
        "set_title": set_title,
        "status_filter": effective_filter,
        "available_count": available_count,
        "total": len(cards),
        "settings": settings,
        "cards": cards,
    }


def submit_session(
    *,
    mode: str,
    results: list[dict[str, Any]],
    set_id: str = "all",
    submode: str = "",
    duration_seconds: int = 0,
    vocab_path: Path = DEFAULT_VOCAB_PATH,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    if mode not in ALLOWED_MODES:
        raise ValueError(f"Unsupported mode: {mode!r}")
    if not isinstance(results, list) or not results:
        raise ValueError("Field 'results' must be a non-empty list")
    if isinstance(duration_seconds, bool) or not isinstance(duration_seconds, (int, float)) or duration_seconds < 0:
        raise ValueError("Field 'duration_seconds' must be a number >= 0")

    ref_now = now or _now_utc()
    now_iso = _iso_utc(ref_now)

    with _get_lock(vocab_path):
        store, _ = _load_unlocked(vocab_path, ref_now)
        settings = store["profile"]["settings"]

        graded_items: list[dict[str, Any]] = []
        correct_count = 0
        wrong_word_ids: list[str] = []
        mastered_delta = 0

        for item in results:
            if not isinstance(item, dict):
                continue
            wid = item.get("word_id")
            if not isinstance(wid, str) or wid not in store["words"]:
                continue
            word = store["words"][wid]
            was_mastered = bool(word.get("mastered"))

            if "is_correct" in item and isinstance(item["is_correct"], bool):
                is_correct = item["is_correct"]
            elif "user_answer" in item and isinstance(item["user_answer"], str):
                is_correct = normalize_answer_text(item["user_answer"]) == normalize_answer_text(word["word"])
            else:
                raise ValueError(f"Result item for '{wid}' requires boolean 'is_correct' or string 'user_answer'")

            force_mastered: bool | None = None
            if mode == "flashcard":
                force_mastered = True if is_correct else False

            prev_lvl, new_lvl = apply_srs_result(
                word,
                is_correct=is_correct,
                settings=settings,
                now=ref_now,
                force_mastered=force_mastered,
            )
            if is_correct:
                correct_count += 1
            else:
                if wid not in wrong_word_ids:
                    wrong_word_ids.append(wid)
            if not was_mastered and word.get("mastered"):
                mastered_delta += 1

            graded_items.append(
                {
                    "word_id": wid,
                    "set_id": word.get("set_id", ""),
                    "word": word["word"],
                    "meaning": word["meaning"],
                    "phonetic": word.get("phonetic", ""),
                    "pos": word.get("pos", ""),
                    "example": word.get("example", ""),
                    "note": word.get("note", ""),
                    "is_correct": is_correct,
                    "prev_level": prev_lvl,
                    "new_level": new_lvl,
                    "mastered": bool(word.get("mastered")),
                    "due_at": word.get("due_at"),
                }
            )

        if not graded_items:
            raise ValueError("No valid word_ids found in submitted results")

        total = len(graded_items)
        wrong_count = total - correct_count
        accuracy_pct = round((correct_count / total) * 100.0, 1) if total > 0 else 0.0

        _touch_daily_streak(store["profile"], total, mastered_delta, ref_now)

        set_title = (
            store["sets"][set_id]["title"]
            if set_id in store["sets"]
            else "Tất cả bộ từ"
        )
        session_record = {
            "session_id": _new_id("vs"),
            "timestamp": now_iso,
            "mode": mode,
            "submode": _clean_str(submode, max_len=40, field_name="submode"),
            "set_id": set_id,
            "set_title": set_title,
            "total": total,
            "correct_count": correct_count,
            "wrong_count": wrong_count,
            "accuracy_pct": accuracy_pct,
            "duration_seconds": int(duration_seconds),
            "wrong_word_ids": wrong_word_ids,
        }
        store["sessions"].insert(0, session_record)
        store["sessions"] = store["sessions"][:MAX_SESSIONS_HISTORY]
        _save_unlocked(vocab_path, store, ref_now)

        return {
            "session": session_record,
            "items": graded_items,
            "profile": store["profile"],
        }


# ---------------------------------------------------------------------------
# Built-in TOEIC Roadmap Corpus (Read-Only from toeic_plan/*.md)
# ---------------------------------------------------------------------------


def _parse_cheat_sheet_collocations(plan_dir: Path) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    path = plan_dir / "personal_cheat_sheet.md"
    if not path.is_file():
        return [], []
    text = path.read_text(encoding="utf-8", errors="replace")
    collocations: list[dict[str, str]] = []
    confusables: list[dict[str, str]] = []

    current_topic = ""
    in_confusables = False
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if line.startswith("### Chủ điểm"):
            current_topic = re.sub(r"\*.*?\*", "", line.lstrip("#").strip()).strip()
            in_confusables = False
            continue
        if "Bảng Tính từ & Trạng từ công sở dễ nhầm" in line:
            in_confusables = True
            continue
        if line.startswith("## ") and "PHẦN 2" not in line:
            in_confusables = False

        if not in_confusables:
            m = re.match(r"^\d+\.\s+\*\*(.+?)\*\*\s*(?:`🔥\s*\[[^\]]+\]`\s*)?—\s*(.+)$", line)
            if m:
                raw_phrase = m.group(1).replace("`", "").strip()
                raw_rest = m.group(2).strip()
                note = ""
                note_m = re.search(r"\*\((.+?)\)\*\s*$", raw_rest)
                if note_m:
                    note = note_m.group(1).replace("`", "").strip()
                    raw_rest = raw_rest[: note_m.start()].strip()
                meaning = raw_rest.replace("`", "").strip(" —-")
                if raw_phrase and meaning:
                    collocations.append(
                        {
                            "word": raw_phrase,
                            "meaning": meaning,
                            "pos": "collocation",
                            "phonetic": "",
                            "example": "",
                            "note": note or current_topic,
                        }
                    )
        else:
            if line.startswith("|") and not line.startswith("| Cặp từ") and not line.startswith("|---"):
                cells = [c.strip() for c in line.strip("|").split("|")]
                if len(cells) >= 2:
                    pair_text = cells[0].replace("**", "").replace("`", "").strip()
                    diff_text = cells[1].replace("**", "").replace("`", "").strip()
                    example_note = cells[2].replace("**", "").replace("`", "").strip() if len(cells) >= 3 else ""
                    if pair_text and diff_text:
                        confusables.append(
                            {
                                "word": pair_text,
                                "meaning": diff_text,
                                "pos": "adjective",
                                "phonetic": "",
                                "example": "",
                                "note": example_note,
                            }
                        )
    return collocations, confusables


def _parse_phase2_part5_vocab(plan_dir: Path) -> list[dict[str, str]]:
    path = plan_dir / "phase2_part5_vocab_answers_and_explanations.md"
    if not path.is_file():
        return []
    text = path.read_text(encoding="utf-8", errors="replace")
    entries: list[dict[str, str]] = []
    blocks = re.split(r"^####\s+\d+\.\s+", text, flags=re.MULTILINE)
    for block in blocks[1:]:
        col_m = re.search(
            r"\*\*Cụm Collocation trọng tâm:\*\*\s*\*\*(.+?)\*\*\s*\(\*(.+?)\*\)",
            block,
        )
        if not col_m:
            continue
        phrase = col_m.group(1).replace("`", "").strip()
        meaning = col_m.group(2).replace("`", "").strip()
        ex_m = re.search(r"\*\*Dịch nghĩa:\*\*\s*(.+)", block)
        trap_m = re.search(r"\*\*Bẫy / Mẹo ghi nhớ:\*\*\s*(.+)", block)
        entries.append(
            {
                "word": phrase,
                "meaning": meaning,
                "pos": "collocation",
                "phonetic": "",
                "example": ex_m.group(1).strip() if ex_m else "",
                "note": trap_m.group(1).replace("**", "").replace("`", "").strip() if trap_m else "",
            }
        )
    return entries


def _parse_week5_collocations(plan_dir: Path) -> list[dict[str, str]]:
    path = plan_dir / "week5_answers_and_explanations.md"
    if not path.is_file():
        return []
    text = path.read_text(encoding="utf-8", errors="replace")
    marker = "Bảng rà soát Chủ Nhật — 20 Cụm Collocation"
    idx = text.find(marker)
    if idx < 0:
        return []
    entries: list[dict[str, str]] = []
    for raw_line in text[idx:].splitlines():
        line = raw_line.strip()
        if not line.startswith("|"):
            if entries and line.startswith("#"):
                break
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) >= 4 and cells[0].isdigit():
            phrase = cells[2].replace("**", "").replace("`", "").strip()
            meaning = cells[3].replace("**", "").replace("`", "").strip()
            qid = cells[1].replace("`", "").strip()
            if phrase and meaning:
                entries.append(
                    {
                        "word": phrase,
                        "meaning": meaning,
                        "pos": "collocation",
                        "phonetic": "",
                        "example": "",
                        "note": f"Tuần 5 · {qid}",
                    }
                )
    return entries


def list_roadmap_sets(plan_dir: Path = toeic_parser.PLAN_DIR) -> list[dict[str, Any]]:
    resolved = plan_dir.resolve()
    with _ROADMAP_CACHE_LOCK:
        cached = _ROADMAP_CACHE.get(resolved)
        if cached is not None:
            return cached

    collocations, confusables = _parse_cheat_sheet_collocations(resolved)
    part5_vocab = _parse_phase2_part5_vocab(resolved)
    week5_colls = _parse_week5_collocations(resolved)

    built: list[dict[str, Any]] = []
    specs = [
        (
            "roadmap_cheat_sheet_collocations",
            "100+ Collocation Công sở TOEIC (Sổ tay cá nhân)",
            "Toàn bộ cụm Collocation trọng tâm 6 chủ điểm từ sổ tay ôn thi TOEIC.",
            "🔥",
            "TOEIC Part 5",
            collocations,
        ),
        (
            "roadmap_phase2_part5_vocab",
            "72 Cụm Từ vựng Part 5 Chuyên sâu",
            "72 cụm từ vựng kinh doanh & vận hành trích từ bộ luyện Giai đoạn 2.",
            "🎯",
            "TOEIC Part 5",
            part5_vocab,
        ),
        (
            "roadmap_cheat_sheet_confusables",
            "16 Cặp Tính/Trạng từ Dễ Nhầm (Confusables)",
            "Phân biệt nhanh các cặp tính từ và trạng từ công sở dễ sập bẫy nhất.",
            "💡",
            "Bẫy ngữ nghĩa",
            confusables,
        ),
        (
            "roadmap_week5_logistics",
            "20 Collocation Mua sắm, Đơn hàng & Vận chuyển",
            "Bảng rà soát 20 cụm từ trọng tâm chủ đề Logistics & Đơn hàng.",
            "📦",
            "TOEIC Logistics",
            week5_colls,
        ),
    ]
    for rid, title, desc, emoji, category, words in specs:
        if not words:
            continue
        built.append(
            {
                "id": rid,
                "title": title,
                "description": desc,
                "emoji": emoji,
                "category": category,
                "total_words": len(words),
                "words": words,
            }
        )

    with _ROADMAP_CACHE_LOCK:
        _ROADMAP_CACHE[resolved] = built
    return built


def adopt_roadmap_set(
    roadmap_id: str,
    *,
    plan_dir: Path = toeic_parser.PLAN_DIR,
    vocab_path: Path = DEFAULT_VOCAB_PATH,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    rid = _validate_id(roadmap_id, "roadmap_id")
    roadmaps = {r["id"]: r for r in list_roadmap_sets(plan_dir)}
    target = roadmaps.get(rid)
    if target is None:
        raise KeyError(f"Roadmap set not found: {rid}")

    ref_now = now or _now_utc()
    with _get_lock(vocab_path):
        store, _ = _load_unlocked(vocab_path, ref_now)
        already_exists = rid in store["sets"]
        if not already_exists:
            min_order = min((int(s.get("order_index") or 0) for s in store["sets"].values()), default=0)
            now_iso = _iso_utc(ref_now)
            store["sets"][rid] = {
                "id": rid,
                "title": target["title"],
                "description": target["description"],
                "emoji": target["emoji"],
                "folder": "Lộ trình TOEIC",
                "source": "roadmap",
                "order_index": min_order - 1,
                "created_at": now_iso,
                "updated_at": now_iso,
            }
            _save_unlocked(vocab_path, store, ref_now)

    return import_vocab(
        fmt="items",
        items=target["words"],
        set_id=rid,
        source="roadmap",
        vocab_path=vocab_path,
        now=ref_now,
    )


# ---------------------------------------------------------------------------
# Auto-Add & Auto-Extract New Words While Practicing TOEIC
# ---------------------------------------------------------------------------


def _strip_html(raw: str) -> str:
    if not raw:
        return ""
    text = re.sub(r"<br\s*/?>", "\n", raw, flags=re.IGNORECASE)
    text = re.sub(r"</(?:p|div|li|h[1-6]|tr)>", "\n", text, flags=re.IGNORECASE)
    text = _TAG_RE.sub("", text)
    return html.unescape(text)


def lookup_word_hint(
    term: str,
    *,
    vocab_path: Path = DEFAULT_VOCAB_PATH,
    plan_dir: Path = toeic_parser.PLAN_DIR,
) -> dict[str, Any]:
    clean_term = _clean_str(term, max_len=140, field_name="term", required=True)
    norm_term = normalize_word(clean_term)

    with _get_lock(vocab_path):
        store, _ = _load_unlocked(vocab_path)

    existing_word: dict[str, Any] | None = None
    suggestions: list[dict[str, Any]] = []
    seen_norm: set[str] = set()

    for w in store["words"].values():
        if w["normalized"] == norm_term:
            existing_word = {
                **w,
                "set_title": store["sets"][w["set_id"]]["title"],
            }
            break
    for w in store["words"].values():
        if norm_term in w["normalized"] or w["normalized"] in norm_term:
            if w["normalized"] not in seen_norm:
                seen_norm.add(w["normalized"])
                suggestions.append(
                    {
                        "word": w["word"],
                        "phonetic": w["phonetic"],
                        "meaning": w["meaning"],
                        "pos": w["pos"],
                        "example": w["example"],
                        "source": f"Bộ từ: {store['sets'][w['set_id']]['title']}",
                    }
                )
            if len(suggestions) >= 5:
                break

    for rset in list_roadmap_sets(plan_dir):
        for rw in rset["words"]:
            r_norm = normalize_word(rw["word"])
            if r_norm == norm_term or (len(norm_term) >= 3 and norm_term in r_norm):
                if r_norm not in seen_norm:
                    seen_norm.add(r_norm)
                    suggestions.append(
                        {
                            "word": rw["word"],
                            "phonetic": rw.get("phonetic", ""),
                            "meaning": rw["meaning"],
                            "pos": rw.get("pos", "collocation"),
                            "example": rw.get("example", ""),
                            "source": f"Lộ trình: {rset['title']}",
                        }
                    )
            if len(suggestions) >= 8:
                break

    return {
        "term": clean_term,
        "found_in_deck": existing_word is not None,
        "existing_word": existing_word,
        "suggestions": suggestions,
    }


def quick_add_word(
    *,
    word: str,
    meaning: str = "",
    phonetic: str = "",
    pos: str = "",
    example: str = "",
    note: str = "",
    set_id: str | None = None,
    vocab_path: Path = DEFAULT_VOCAB_PATH,
    plan_dir: Path = toeic_parser.PLAN_DIR,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    clean_word = _clean_str(word, max_len=140, field_name="word", required=True)
    resolved_meaning = _clean_str(meaning, max_len=500, field_name="meaning")
    resolved_phonetic = _clean_str(phonetic, max_len=120, field_name="phonetic")
    resolved_pos = normalize_pos(pos)

    if not resolved_meaning or not resolved_phonetic:
        hint = lookup_word_hint(clean_word, vocab_path=vocab_path, plan_dir=plan_dir)
        exact = hint.get("existing_word")
        best = exact or (hint["suggestions"][0] if hint["suggestions"] else None)
        if best:
            if not resolved_meaning:
                resolved_meaning = str(best.get("meaning") or "")
            if not resolved_phonetic:
                resolved_phonetic = str(best.get("phonetic") or "")
            if not resolved_pos:
                resolved_pos = normalize_pos(best.get("pos"))

    if not resolved_meaning:
        resolved_meaning = "Từ mới từ bài luyện TOEIC (bấm sửa để thêm nghĩa)"

    target_sid = _validate_id(set_id, "set_id") if set_id else AUTO_PRACTICE_SET_ID
    return add_word(
        set_id=target_sid,
        word=clean_word,
        meaning=resolved_meaning,
        phonetic=resolved_phonetic,
        pos=resolved_pos,
        example=example,
        note=note,
        mastered=False,
        srs_level=0,
        source="auto_practice",
        vocab_path=vocab_path,
        now=now,
    )


def _extract_candidates_from_explanation(
    item: dict[str, Any],
    roadmap_index: list[tuple[str, dict[str, str]]],
) -> list[dict[str, str]]:
    qid = str(item.get("qid") or "").strip()
    expl_text = _strip_html(str(item.get("explanation_html") or ""))
    stem_text = _WS_RE.sub(" ", _strip_html(str(item.get("stem_html") or ""))).strip()
    correct_letter = str(item.get("correct") or "").strip().upper()

    found: list[dict[str, str]] = []
    seen: set[str] = set()

    def _add(w: str, m: str, pos: str = "", ex: str = "", note_extra: str = "") -> None:
        cw = _WS_RE.sub(" ", w.strip(" .,;:\"'`()[]"))
        cm = _WS_RE.sub(" ", m.strip(" .,;:\"'`"))
        if not cw or len(cw) < 2 or not cm:
            return
        nw = normalize_word(cw)
        if nw in _STOPWORDS or nw in seen:
            return
        if not re.search(r"[a-zA-Z]", cw):
            return
        seen.add(nw)
        example_sentence = ex or stem_text
        if example_sentence and len(example_sentence) > 260:
            example_sentence = example_sentence[:257] + "..."
        found.append(
            {
                "word": cw,
                "meaning": cm[:300],
                "pos": pos or ("collocation" if " " in cw else ""),
                "phonetic": "",
                "example": example_sentence,
                "note": f"Từ bài luyện ({qid})" + (f" · {note_extra}" if note_extra else "") if qid else note_extra,
            }
        )

    # 1. Explicit "Cụm Collocation trọng tâm: <phrase> (<meaning>)"
    for m in re.finditer(
        r"Cụm Collocation trọng tâm:\s*([A-Za-z][A-Za-z0-9'/\-\s]{1,70}?)\s*\(([^()]{2,180})\)",
        expl_text,
    ):
        _add(m.group(1), m.group(2), pos="collocation")

    # 2. Explicit "(X) word (ĐÚNG): meaning" in explanation options breakdown
    for m in re.finditer(
        r"\(([A-D])\)\s*([A-Za-z][A-Za-z'\-\s]{1,45}?)\s*(?:\(ĐÚNG\))?\s*:\s*([^\n—–]{2,160})",
        expl_text,
    ):
        opt_letter = m.group(1).upper()
        opt_word = m.group(2).strip()
        opt_meaning = m.group(3).strip()
        if correct_letter and opt_letter != correct_letter:
            continue
        if len(opt_word.split()) <= 4:
            filled_ex = (
                re.sub(r"_{2,}", opt_word, stem_text, count=1)
                if stem_text and "___" in stem_text
                else stem_text
            )
            _add(opt_word, opt_meaning, ex=filled_ex)

    # 3. Known TOEIC roadmap collocations appearing in wrong question stem/explanation
    combined_norm = normalize_word(stem_text + " " + expl_text)
    if combined_norm:
        for r_norm, rw in roadmap_index:
            if len(r_norm) >= 6 and " " in r_norm and r_norm in combined_norm:
                _add(rw["word"], rw["meaning"], pos=rw.get("pos", "collocation"))
                if len(found) >= 3:
                    break

    return found


def auto_extract_from_graded(
    *,
    items: list[dict[str, Any]],
    auto_save: bool = True,
    include_correct: bool = False,
    set_id: str | None = None,
    vocab_path: Path = DEFAULT_VOCAB_PATH,
    plan_dir: Path = toeic_parser.PLAN_DIR,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    """Extract new vocabulary/collocations from graded TOEIC questions and optionally save them."""
    if not isinstance(items, list):
        raise ValueError("Field 'items' must be a list")

    roadmap_index: list[tuple[str, dict[str, str]]] = []
    for rset in list_roadmap_sets(plan_dir):
        for rw in rset["words"]:
            roadmap_index.append((normalize_word(rw["word"]), rw))

    raw_candidates: list[dict[str, str]] = []
    seen_norm: set[str] = set()
    for item in items:
        if not isinstance(item, dict):
            continue
        if not include_correct and item.get("is_correct") is True:
            continue
        for cand in _extract_candidates_from_explanation(item, roadmap_index):
            nw = normalize_word(cand["word"])
            if nw not in seen_norm:
                seen_norm.add(nw)
                raw_candidates.append(cand)

    ref_now = now or _now_utc()
    now_iso = _iso_utc(ref_now)
    target_sid = _validate_id(set_id, "set_id") if set_id else AUTO_PRACTICE_SET_ID

    with _get_lock(vocab_path):
        store, _ = _load_unlocked(vocab_path, ref_now)
        existing_by_norm: dict[str, dict[str, Any]] = {
            w["normalized"]: w for w in store["words"].values()
        }

        new_candidates: list[dict[str, Any]] = []
        skipped_existing: list[dict[str, Any]] = []
        for cand in raw_candidates:
            nw = normalize_word(cand["word"])
            if nw in existing_by_norm:
                ex_w = existing_by_norm[nw]
                skipped_existing.append(
                    {
                        "word": ex_w["word"],
                        "meaning": ex_w["meaning"],
                        "mastered": bool(ex_w.get("mastered")),
                        "set_title": store["sets"][ex_w["set_id"]]["title"],
                    }
                )
            else:
                new_candidates.append(cand)

        added_words: list[dict[str, Any]] = []
        set_title = (
            store["sets"][target_sid]["title"]
            if target_sid in store["sets"]
            else "Từ mới khi làm bài"
        )

        if auto_save and new_candidates:
            if target_sid == AUTO_PRACTICE_SET_ID and target_sid not in store["sets"]:
                target_set = _ensure_auto_practice_set_unlocked(store, now_iso)
                set_title = target_set["title"]
            elif target_sid not in store["sets"]:
                raise KeyError(f"Set not found: {target_sid}")

            next_order = sum(1 for w in store["words"].values() if w["set_id"] == target_sid)
            for cand in new_candidates:
                wid = _new_id("w")
                entry = {
                    "id": wid,
                    "set_id": target_sid,
                    "word": cand["word"],
                    "normalized": normalize_word(cand["word"]),
                    "phonetic": cand.get("phonetic", ""),
                    "meaning": cand["meaning"],
                    "pos": normalize_pos(cand.get("pos")),
                    "example": cand.get("example", ""),
                    "note": cand.get("note", ""),
                    "mastered": False,
                    "srs_level": 0,
                    "due_at": now_iso,
                    "last_reviewed_at": None,
                    "total_reviews": 0,
                    "correct_reviews": 0,
                    "lapses": 0,
                    "order_index": next_order,
                    "source": "auto_practice",
                    "created_at": now_iso,
                    "updated_at": now_iso,
                }
                store["words"][wid] = entry
                added_words.append(entry)
                next_order += 1
            store["sets"][target_sid]["updated_at"] = now_iso
            _save_unlocked(vocab_path, store, ref_now)

        return {
            "set_id": target_sid,
            "set_title": set_title,
            "auto_saved": bool(auto_save and added_words),
            "added": added_words,
            "candidates": new_candidates,
            "skipped_existing": skipped_existing,
        }


# ---------------------------------------------------------------------------
# Luyentu.com One-Time Seeder Utility (used to migrate user's 18 exported CSVs)
# ---------------------------------------------------------------------------


def seed_from_luyentu_csv_dir(
    csv_dir: Path,
    *,
    set_meta: list[dict[str, Any]],
    unmastered_words_by_set: dict[str, set[str]],
    vocab_path: Path = DEFAULT_VOCAB_PATH,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    """Import exported luyentu.com CSV sets while preserving exact mastered/unmastered states."""
    ref_now = now or _now_utc()
    now_iso = _iso_utc(ref_now)
    total_sets = 0
    total_words = 0
    total_mastered = 0
    total_unmastered = 0

    with _get_lock(vocab_path):
        store, _ = _load_unlocked(vocab_path, ref_now)
        # Distribute SRS levels among mastered words to mirror user's luyentu snapshot (Lv1/Lv2/Lv3 due now)
        mastered_level_cycle = (0, 0, 0, 1, 1, 2, 2, 3)
        mastered_idx = 0

        for order_idx, meta in enumerate(set_meta):
            name = str(meta["name"])
            sid = f"luyentu_{name}"
            csv_file = csv_dir / str(meta["filename"])
            if not csv_file.is_file():
                continue

            raw_text = csv_file.read_text(encoding="utf-8-sig")
            rows = _parse_csv_rows(raw_text)
            if not rows:
                continue

            if sid not in store["sets"]:
                store["sets"][sid] = {
                    "id": sid,
                    "title": f"Bộ {name}",
                    "description": f"Nhập từ luyentu.com (Bộ từ {name})",
                    "emoji": str(meta.get("emoji") or "📚"),
                    "folder": "Luyentu.com",
                    "source": "luyentu",
                    "order_index": order_idx,
                    "created_at": now_iso,
                    "updated_at": now_iso,
                }
            total_sets += 1

            unmastered_set = {normalize_word(w) for w in unmastered_words_by_set.get(name, set())}
            all_unmastered = bool(meta.get("all_unmastered", False))

            next_order = sum(1 for w in store["words"].values() if w["set_id"] == sid)
            for row in rows:
                norm_w = normalize_word(row["word"])
                if _find_duplicate_word_in_set(store, sid, norm_w, normalize_pos(row["pos"])) is not None:
                    continue
                is_unmastered = all_unmastered or (norm_w in unmastered_set)
                is_mastered = not is_unmastered
                if is_mastered:
                    srs_lvl = mastered_level_cycle[mastered_idx % len(mastered_level_cycle)]
                    mastered_idx += 1
                    total_mastered += 1
                else:
                    srs_lvl = 0
                    total_unmastered += 1

                wid = _new_id("w")
                store["words"][wid] = {
                    "id": wid,
                    "set_id": sid,
                    "word": row["word"],
                    "normalized": norm_w,
                    "phonetic": row["phonetic"],
                    "meaning": row["meaning"],
                    "pos": normalize_pos(row["pos"]),
                    "example": row["example"],
                    "note": row["note"],
                    "mastered": is_mastered,
                    "srs_level": srs_lvl,
                    "due_at": now_iso,
                    "last_reviewed_at": None,
                    "total_reviews": 1 if is_mastered else 0,
                    "correct_reviews": 1 if is_mastered else 0,
                    "lapses": 0,
                    "order_index": next_order,
                    "source": "luyentu",
                    "created_at": now_iso,
                    "updated_at": now_iso,
                }
                next_order += 1
                total_words += 1

        _save_unlocked(vocab_path, store, ref_now)

    return {
        "sets_imported": total_sets,
        "words_imported": total_words,
        "mastered": total_mastered,
        "unmastered": total_unmastered,
    }
