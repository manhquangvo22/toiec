"""Adaptive TOEIC analytics, persistent study history, and 5/10/15-minute Quick Drill generator.

Pure Python 3.12 standard library. Strictly read-only on toeic_plan/ source files;
persists web practice history separately to study_history.json via atomic writes.
"""

from __future__ import annotations

import json
import os
import random
import re
import threading
import uuid
from collections import Counter, defaultdict
from collections.abc import Collection
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import audio_bank, parser, runtime_paths, sr_bridge

DEFAULT_HISTORY_PATH: Path = Path(__file__).resolve().parent / "study_history.json"
ALL_PARTS: tuple[str, ...] = tuple(f"Part {i}" for i in range(1, 8))

_HISTORY_LOCK = threading.RLock()

# Target per-part question quotas for balanced multi-part quick drills.
# Grouped parts (Part 3, 4, 6, 7) are selected in whole intact passage/talk groups.
_BALANCED_QUOTAS: dict[int, dict[str, int]] = {
    5: {
        "Part 2": 3,
        "Part 3": 3,
        "Part 5": 3,
        "Part 7": 2,
    },
    10: {
        "Part 2": 3,
        "Part 3": 3,
        "Part 4": 3,
        "Part 5": 4,
        "Part 6": 4,
        "Part 7": 2,
    },
    15: {
        "Part 2": 5,
        "Part 3": 6,
        "Part 4": 3,
        "Part 5": 6,
        "Part 6": 4,
        "Part 7": 6,
    },
}

_READING_QUOTAS: dict[int, dict[str, int]] = {
    5: {"Part 5": 4, "Part 6": 4},
    10: {"Part 5": 6, "Part 6": 4, "Part 7": 5},
    15: {"Part 5": 10, "Part 6": 8, "Part 7": 8},
}

_LISTENING_QUOTAS: dict[int, dict[str, int]] = {
    5: {"Part 2": 4, "Part 4": 3},
    10: {"Part 2": 6, "Part 3": 6, "Part 4": 3},
    15: {"Part 2": 8, "Part 3": 6, "Part 4": 6},
}

_VALID_MODES: frozenset[str] = frozenset({"balanced", "weakness", "reading", "listening", "part"})
_VALID_UNITS: frozenset[str] = frozenset({"questions", "groups"})
_VALID_PASSAGE_TYPES: frozenset[str] = frozenset({"all", "single", "multi"})
MAX_QUICK_DRILL_COUNT: int = 50
MAX_EXCLUDE_QIDS: int = 2000
MAX_GRADE_ITEMS: int = 250

PART_DRILL_SPECS: dict[str, dict[str, Any]] = {
    "Part 1": {
        "short_label": "P1 Ảnh",
        "name": "Mô tả hình ảnh",
        "skill": "listening",
        "unit": "questions",
        "unit_label": "câu",
        "default_count": 6,
        "supports_passage_type": False,
        "presets": [
            {"count": 3, "label": "3 câu"},
            {"count": 6, "label": "6 câu"},
        ],
    },
    "Part 2": {
        "short_label": "P2 Hỏi-Đáp",
        "name": "Hỏi – Đáp nhanh",
        "skill": "listening",
        "unit": "questions",
        "unit_label": "câu",
        "default_count": 10,
        "supports_passage_type": False,
        "presets": [
            {"count": 5, "label": "5 câu"},
            {"count": 10, "label": "10 câu"},
            {"count": 15, "label": "15 câu"},
        ],
    },
    "Part 3": {
        "short_label": "P3 Hội thoại",
        "name": "Hội thoại ngắn",
        "skill": "listening",
        "unit": "groups",
        "unit_label": "đoạn",
        "default_count": 1,
        "supports_passage_type": False,
        "presets": [
            {"count": 1, "label": "1 đoạn (3 câu)"},
            {"count": 2, "label": "2 đoạn (6 câu)"},
            {"count": 3, "label": "3 đoạn (9 câu)"},
        ],
    },
    "Part 4": {
        "short_label": "P4 Bài nói",
        "name": "Bài nói ngắn",
        "skill": "listening",
        "unit": "groups",
        "unit_label": "bài",
        "default_count": 1,
        "supports_passage_type": False,
        "presets": [
            {"count": 1, "label": "1 bài (3 câu)"},
            {"count": 2, "label": "2 bài (6 câu)"},
            {"count": 3, "label": "3 bài (9 câu)"},
        ],
    },
    "Part 5": {
        "short_label": "P5 Điền từ",
        "name": "Hoàn thành câu",
        "skill": "reading",
        "unit": "questions",
        "unit_label": "câu",
        "default_count": 10,
        "supports_passage_type": False,
        "presets": [
            {"count": 5, "label": "5 câu"},
            {"count": 10, "label": "10 câu"},
            {"count": 15, "label": "15 câu"},
            {"count": 20, "label": "20 câu"},
        ],
    },
    "Part 6": {
        "short_label": "P6 Đoạn văn",
        "name": "Hoàn thành đoạn văn",
        "skill": "reading",
        "unit": "groups",
        "unit_label": "đoạn",
        "default_count": 1,
        "supports_passage_type": False,
        "presets": [
            {"count": 1, "label": "1 đoạn (4 câu)"},
            {"count": 2, "label": "2 đoạn (8 câu)"},
            {"count": 3, "label": "3 đoạn (12 câu)"},
        ],
    },
    "Part 7": {
        "short_label": "P7 Đọc hiểu",
        "name": "Đọc hiểu đoạn văn",
        "skill": "reading",
        "unit": "groups",
        "unit_label": "bài",
        "default_count": 1,
        "supports_passage_type": True,
        "presets": [
            {"count": 1, "label": "1 bài"},
            {"count": 2, "label": "2 bài"},
            {"count": 3, "label": "3 bài"},
        ],
    },
}

_MULTI_PASSAGE_PACKS: frozenset[str] = frozenset(
    {"part7_double_passages", "part7_triple_passages"}
)
_RE_MULTI_PASSAGE_HTML = re.compile(
    r"Double\s+Passage|Triple\s+Passage|Text\s+[23]\b|Document\s+[23]\b|Bài\s+đôi|Bài\s+ba",
    re.IGNORECASE,
)
_RE_LEADING_TIMING_BLOCK = re.compile(
    r"^\s*(?:<p>(?:<(?:em|strong)>)*\s*(?:⏱️?\s*)?Bấm\s+giờ\s*:.*?</p>|"
    r"<blockquote>\s*<p>(?:<(?:em|strong)>)*\s*(?:⏱️?\s*)?(?:Bấm\s+giờ|Mục\s+tiêu\s+bấm\s+giờ)\s*:.*?</blockquote>)\s*",
    re.IGNORECASE | re.DOTALL,
)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _empty_history() -> dict[str, Any]:
    return {"version": 1, "sessions": [], "pack_status": {}}


def load_history(history_path: Path = DEFAULT_HISTORY_PATH) -> dict[str, Any]:
    """Read study_history.json safely, returning an empty schema if not yet created."""
    path = Path(history_path)
    if not path.is_file():
        return _empty_history()
    with _HISTORY_LOCK:
        raw = path.read_text(encoding="utf-8")
    if not raw.strip():
        return _empty_history()
    data = json.loads(raw)
    if not isinstance(data, dict) or not isinstance(data.get("sessions"), list):
        return _empty_history()
    if not isinstance(data.get("pack_status"), dict):
        data["pack_status"] = {}
    return data


def _save_history_unlocked(history_path: Path, data: dict[str, Any]) -> None:
    runtime_paths.atomic_write_json(history_path, data)


def _is_answered_item(item: dict[str, Any]) -> bool:
    """Return True only when the user actually selected an answer choice for this item."""
    return bool(str(item.get("chosen") or "").strip())


def _summarize_session_answered(ses: dict[str, Any]) -> dict[str, Any]:
    """Compute answered-only accuracy & pacing metrics for both new and legacy sessions."""
    raw_items = ses.get("items")
    if isinstance(raw_items, list) and len(raw_items) > 0:
        ans_items = [it for it in raw_items if isinstance(it, dict) and _is_answered_item(it)]
        answered = len(ans_items)
        correct = sum(1 for it in ans_items if bool(it.get("is_correct")))
        wrong = answered - correct
        total = max(answered, int(ses.get("total") or len(raw_items)))
        unanswered = max(0, total - answered)
        acc = round(correct / answered * 100.0, 1) if answered > 0 else None
        timed = [
            float(it["seconds"])
            for it in ans_items
            if isinstance(it.get("seconds"), (int, float))
        ]
        total_sec = round(sum(timed), 1) if timed else 0.0
        avg_sec = round(total_sec / len(timed), 1) if timed else 0.0
        parts = sorted({str(it.get("part") or "Part 5") for it in ans_items})
        return {
            "total": total,
            "answered": answered,
            "unanswered_count": unanswered,
            "correct_count": correct,
            "wrong_count": wrong,
            "accuracy_pct": acc,
            "total_seconds": total_sec,
            "avg_seconds": avg_sec,
            "parts": parts,
        }

    answered = max(0, int(ses.get("answered") or 0))
    correct = min(answered, max(0, int(ses.get("correct_count") or 0)))
    wrong = max(0, answered - correct)
    total = max(answered, int(ses.get("total") or answered))
    unanswered = max(0, total - answered)
    acc = round(correct / answered * 100.0, 1) if answered > 0 else None
    total_sec = round(float(ses.get("total_seconds") or 0.0), 1)
    avg_sec = round(float(ses.get("avg_seconds") or 0.0), 1)
    parts = sorted((ses.get("by_part") or {}).keys())
    return {
        "total": total,
        "answered": answered,
        "unanswered_count": unanswered,
        "correct_count": correct,
        "wrong_count": wrong,
        "accuracy_pct": acc,
        "total_seconds": total_sec,
        "avg_seconds": avg_sec,
        "parts": parts,
    }


def _compute_pack_completion_from_data(data: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Derive per-pack completion status from recorded pack sessions and manual toggles."""
    summary: dict[str, dict[str, Any]] = {}
    for ses in data.get("sessions", []):
        if not isinstance(ses, dict) or ses.get("session_type") != "pack":
            continue
        raw_src = str(ses.get("source_id") or "").strip()
        if not raw_src:
            continue
        pack_id = raw_src.split("#", 1)[0].strip()
        if not pack_id:
            continue
        ses_stats = _summarize_session_answered(ses)
        if ses_stats["answered"] == 0:
            continue
        acc = ses_stats["accuracy_pct"]
        acc_val = round(float(acc), 1) if isinstance(acc, (int, float)) else None
        ts = str(ses.get("timestamp") or "") or None
        slot = summary.setdefault(
            pack_id,
            {
                "completed": True,
                "manual": False,
                "attempts": 0,
                "last_accuracy_pct": None,
                "best_accuracy_pct": None,
                "last_completed_at": None,
            },
        )
        slot["completed"] = True
        slot["attempts"] += 1
        if acc_val is not None:
            slot["last_accuracy_pct"] = acc_val
            if slot["best_accuracy_pct"] is None or acc_val > slot["best_accuracy_pct"]:
                slot["best_accuracy_pct"] = acc_val
        if ts:
            slot["last_completed_at"] = ts

    pack_status = data.get("pack_status")
    if isinstance(pack_status, dict):
        for pack_id, override in pack_status.items():
            if not isinstance(pack_id, str) or not pack_id.strip() or not isinstance(override, dict):
                continue
            raw_completed = override.get("completed")
            if not isinstance(raw_completed, bool):
                continue
            updated_at = str(override.get("updated_at") or "") or None
            slot = summary.setdefault(
                pack_id,
                {
                    "completed": False,
                    "manual": True,
                    "attempts": 0,
                    "last_accuracy_pct": None,
                    "best_accuracy_pct": None,
                    "last_completed_at": None,
                },
            )
            slot["completed"] = raw_completed
            slot["manual"] = slot["attempts"] == 0
            if raw_completed and not slot["last_completed_at"] and updated_at:
                slot["last_completed_at"] = updated_at

    return summary


def get_pack_completion_map(
    history_path: Path = DEFAULT_HISTORY_PATH,
) -> dict[str, dict[str, Any]]:
    """Return pack_id -> completion status derived from study_history.json."""
    return _compute_pack_completion_from_data(load_history(history_path))


def set_pack_completed(
    history_path: Path,
    pack_id: str,
    completed: bool,
) -> dict[str, Any]:
    """Explicitly mark a practice pack as completed or uncompleted in study_history.json."""
    if not isinstance(pack_id, str) or not pack_id.strip():
        raise ValueError("pack_id must be a non-empty string")
    if not isinstance(completed, bool):
        raise ValueError("completed must be a boolean")

    clean_id = pack_id.strip()
    path = Path(history_path)
    with _HISTORY_LOCK:
        if path.is_file():
            raw = path.read_text(encoding="utf-8")
            data = json.loads(raw) if raw.strip() else _empty_history()
            if not isinstance(data, dict) or not isinstance(data.get("sessions"), list):
                data = _empty_history()
        else:
            data = _empty_history()
        if not isinstance(data.get("pack_status"), dict):
            data["pack_status"] = {}
        data["pack_status"][clean_id] = {
            "completed": completed,
            "updated_at": _utc_now_iso(),
        }
        _save_history_unlocked(path, data)
        comp = _compute_pack_completion_from_data(data).get(
            clean_id,
            {
                "completed": completed,
                "manual": True,
                "attempts": 0,
                "last_accuracy_pct": None,
                "best_accuracy_pct": None,
                "last_completed_at": None,
            },
        )
    return {"pack_id": clean_id, **comp}


def estimate_minutes_from_parts(part_counts: dict[str, int]) -> int:
    """Estimate realistic completion minutes from per-Part ETS targets."""
    total_sec = sum(
        parser.ETS_TARGETS.get(part, 30) * count for part, count in part_counts.items()
    )
    return max(1, int(round(total_sec / 60.0)))


def classify_duration_bucket(estimated_minutes: int) -> str:
    if estimated_minutes <= 15:
        return "short"
    if estimated_minutes <= 35:
        return "medium"
    return "long"


def record_session(
    history_path: Path,
    *,
    session_type: str,
    source_id: str,
    title: str,
    grade_result: dict[str, Any],
    duration_target_minutes: int | None = None,
    mode: str | None = None,
) -> dict[str, Any]:
    """Persist answered items of a graded session to study_history.json and return its summary."""
    results = grade_result.get("results") or []
    total_count = int(grade_result.get("total", len(results)))
    by_part: dict[str, dict[str, Any]] = {}
    items_compact: list[dict[str, Any]] = []
    answered_count = 0
    correct_count = 0
    timed_values: list[float] = []

    for row in results:
        if not isinstance(row, dict) or not _is_answered_item(row):
            continue
        chosen = str(row.get("chosen") or "").strip()
        part = str(row.get("part") or "Part 5")
        ets = int(row.get("ets_target") or parser.ETS_TARGETS.get(part, 30))
        is_correct = bool(row.get("is_correct"))
        sec = row.get("seconds")
        sec_val = float(sec) if isinstance(sec, (int, float)) else None

        answered_count += 1
        if is_correct:
            correct_count += 1

        slot = by_part.setdefault(
            part,
            {
                "total": 0,
                "answered": 0,
                "correct": 0,
                "wrong": 0,
                "timed_count": 0,
                "total_seconds": 0.0,
                "slow_count": 0,
                "ets_target": ets,
            },
        )
        slot["total"] += 1
        slot["answered"] += 1
        if is_correct:
            slot["correct"] += 1
        else:
            slot["wrong"] += 1
        if sec_val is not None:
            timed_values.append(sec_val)
            slot["timed_count"] += 1
            slot["total_seconds"] += sec_val
            if sec_val > ets:
                slot["slow_count"] += 1

        items_compact.append(
            {
                "qid": str(row.get("qid") or ""),
                "source_pack": str(row.get("source_pack") or source_id),
                "part": part,
                "dang_cau": str(row.get("dang_cau") or ""),
                "chosen": chosen,
                "correct": str(row.get("correct") or ""),
                "is_correct": is_correct,
                "seconds": round(sec_val, 2) if sec_val is not None else None,
            }
        )

    # Do not record sessions where the user clicked no answers (e.g. peeking at the key)
    if answered_count == 0:
        return {
            "recorded": False,
            "session_id": None,
            "timestamp": _utc_now_iso(),
            "session_type": session_type,
            "source_id": source_id,
            "title": title,
            "mode": mode,
            "duration_target_minutes": duration_target_minutes,
            "total": total_count,
            "answered": 0,
            "unanswered_count": total_count,
            "correct_count": 0,
            "wrong_count": 0,
            "accuracy_pct": None,
            "total_seconds": 0.0,
            "avg_seconds": 0.0,
            "by_part": {},
            "items": [],
        }

    for slot in by_part.values():
        slot["accuracy_pct"] = round(
            (slot["correct"] / slot["answered"] * 100.0) if slot["answered"] else 0.0, 1
        )
        slot["avg_seconds"] = (
            round(slot["total_seconds"] / slot["timed_count"], 1)
            if slot["timed_count"]
            else None
        )
        slot["total_seconds"] = round(slot["total_seconds"], 1)

    wrong_count = answered_count - correct_count
    unanswered_count = max(0, total_count - answered_count)
    accuracy_pct = round(correct_count / answered_count * 100.0, 1)
    total_seconds = round(sum(timed_values), 1) if timed_values else 0.0
    avg_seconds = round(total_seconds / len(timed_values), 1) if timed_values else 0.0

    session = {
        "session_id": f"ses_{uuid.uuid4().hex[:10]}",
        "timestamp": _utc_now_iso(),
        "session_type": session_type,
        "source_id": source_id,
        "title": title,
        "mode": mode,
        "duration_target_minutes": duration_target_minutes,
        "total": total_count,
        "answered": answered_count,
        "unanswered_count": unanswered_count,
        "correct_count": correct_count,
        "wrong_count": wrong_count,
        "accuracy_pct": accuracy_pct,
        "total_seconds": total_seconds,
        "avg_seconds": avg_seconds,
        "by_part": by_part,
        "items": items_compact,
    }

    path = Path(history_path)
    with _HISTORY_LOCK:
        if path.is_file():
            raw = path.read_text(encoding="utf-8")
            data = json.loads(raw) if raw.strip() else _empty_history()
            if not isinstance(data, dict) or not isinstance(data.get("sessions"), list):
                data = _empty_history()
        else:
            data = _empty_history()
        if not isinstance(data.get("pack_status"), dict):
            data["pack_status"] = {}
        data["sessions"].append(session)
        # Keep the newest 200 sessions so file stays fast & compact
        if len(data["sessions"]) > 200:
            data["sessions"] = data["sessions"][-200:]
        # Submitting a graded pack with at least one answered item marks it completed
        if session_type == "pack":
            base_pack_id = str(source_id or "").split("#", 1)[0].strip()
            if base_pack_id:
                data["pack_status"][base_pack_id] = {
                    "completed": True,
                    "updated_at": session["timestamp"],
                }
        _save_history_unlocked(path, data)

    return {**session, "recorded": True}


def _load_baseline_stats(plan_dir: Path) -> tuple[dict[str, dict[str, Any]], dict[str, float]]:
    """Extract 2026 baseline accuracy and speed per Part from stats_report.json (read-only)."""
    stats_path = plan_dir / "stats_report.json"
    baseline_parts: dict[str, dict[str, Any]] = {}
    baseline_pacing: dict[str, float] = {}
    if not stats_path.is_file():
        return baseline_parts, baseline_pacing

    data = json.loads(stats_path.read_text(encoding="utf-8"))
    step2 = data.get("step2_part_and_category_denominators", {}).get("part_level", {})
    # Prefer recent 2026 stats if present, fallback to all_24_attempts_raw
    preferred = (
        step2.get("recent_2026_attempts")
        or step2.get("recent_2026")
        or step2.get("all_24_attempts_raw")
        or {}
    )
    for row in preferred.get("parts", []):
        part = row.get("part")
        if part in ALL_PARTS:
            baseline_parts[part] = {
                "answered": row.get("answered", 0),
                "accuracy_pct": row.get("accuracy_on_answered_pct"),
                "error_rate_pct": row.get("error_rate_on_answered_pct"),
            }

    pacing = data.get("step4_pacing_and_skipped_patterns", {}).get(
        "pure_single_part_pacing_summary", {}
    )
    for part, info in pacing.items():
        if part in ALL_PARTS and isinstance(info, dict):
            sec = info.get("recent_2026_weighted_sec_per_q") or info.get(
                "all_weighted_sec_per_q"
            )
            if isinstance(sec, (int, float)):
                baseline_pacing[part] = round(float(sec), 1)
    return baseline_parts, baseline_pacing


def build_analytics(
    plan_dir: Path = parser.PLAN_DIR,
    history_path: Path = DEFAULT_HISTORY_PATH,
    error_log_path: Path = sr_bridge.DEFAULT_ERROR_LOG,
) -> dict[str, Any]:
    """Compute holistic performance analytics and adaptive next-session recommendations."""
    history = load_history(history_path)
    sessions: list[dict[str, Any]] = history.get("sessions", [])

    baseline_parts, baseline_pacing = _load_baseline_stats(plan_dir)

    sr_summary: dict[str, Any] = {}
    sr_weights_by_part: dict[str, dict[str, Any]] = {}
    if Path(error_log_path).is_file():
        sr_status = sr_bridge.get_sr_status(error_log_path)
        sr_summary = sr_status.get("summary", {})
        for row in sr_status.get("weights", {}).get("parts", []):
            p = row.get("part")
            if p:
                sr_weights_by_part[p] = row

    # Aggregate web practice performance across all recorded sessions
    web_part_agg: dict[str, dict[str, Any]] = {
        p: {
            "answered": 0,
            "correct": 0,
            "wrong": 0,
            "timed_count": 0,
            "total_seconds": 0.0,
            "slow_count": 0,
        }
        for p in ALL_PARTS
    }
    topic_agg: dict[tuple[str, str], dict[str, Any]] = {}
    qid_history: dict[str, list[bool]] = defaultdict(list)

    total_questions_done = 0
    total_correct = 0
    total_timed_sec = 0.0
    total_timed_qs = 0
    non_empty_sessions: list[tuple[dict[str, Any], dict[str, Any]]] = []

    for ses in sessions:
        if not isinstance(ses, dict):
            continue
        ses_stats = _summarize_session_answered(ses)
        if ses_stats["answered"] == 0:
            continue
        non_empty_sessions.append((ses, ses_stats))

        for item in ses.get("items", []):
            if not isinstance(item, dict) or not _is_answered_item(item):
                continue
            part = item.get("part") or "Part 5"
            if part not in web_part_agg:
                continue
            is_correct = bool(item.get("is_correct"))
            sec = item.get("seconds")
            ets = parser.ETS_TARGETS.get(part, 30)

            total_questions_done += 1
            if is_correct:
                total_correct += 1
            p_slot = web_part_agg[part]
            p_slot["answered"] += 1
            if is_correct:
                p_slot["correct"] += 1
            else:
                p_slot["wrong"] += 1
            if isinstance(sec, (int, float)):
                p_slot["timed_count"] += 1
                p_slot["total_seconds"] += float(sec)
                total_timed_sec += float(sec)
                total_timed_qs += 1
                if float(sec) > ets:
                    p_slot["slow_count"] += 1

            qid = str(item.get("qid") or "")
            if qid:
                qid_history[qid].append(is_correct)

            dang_cau = str(item.get("dang_cau") or "").strip()
            if dang_cau:
                key = (part, dang_cau)
                t_slot = topic_agg.setdefault(
                    key, {"part": part, "topic": dang_cau, "total": 0, "correct": 0, "wrong": 0}
                )
                t_slot["total"] += 1
                if is_correct:
                    t_slot["correct"] += 1
                else:
                    t_slot["wrong"] += 1

    # Build per-Part diagnostic table
    by_part_rows: list[dict[str, Any]] = []
    for part in ALL_PARTS:
        ets = parser.ETS_TARGETS.get(part, 30)
        base = baseline_parts.get(part, {})
        base_acc = base.get("accuracy_pct")
        base_sec = baseline_pacing.get(part)
        agg = web_part_agg[part]
        web_ans = agg["answered"]
        web_acc = round(agg["correct"] / web_ans * 100.0, 1) if web_ans else None
        web_sec = (
            round(agg["total_seconds"] / agg["timed_count"], 1)
            if agg["timed_count"]
            else None
        )
        w_info = sr_weights_by_part.get(part, {})
        sr_weight_pct = round(float(w_info.get("weight_pct", 14.3)), 1)
        weekly_min = int(w_info.get("weekly_minutes_rounded", 35))

        effective_acc = web_acc if web_acc is not None else base_acc
        if web_ans == 0 and base_acc is None:
            status = "chưa có dữ liệu"
            priority_score = sr_weight_pct + 15.0
        elif effective_acc is not None and effective_acc < 70.0:
            status = "cần củng cố gấp"
            priority_score = (100.0 - effective_acc) + sr_weight_pct
        elif effective_acc is not None and effective_acc < 82.0:
            status = "đang cải thiện"
            priority_score = (100.0 - effective_acc) * 0.8 + sr_weight_pct
        else:
            status = "khá vững"
            priority_score = max(5.0, (100.0 - (effective_acc or 85.0)) * 0.5 + sr_weight_pct * 0.5)

        if web_sec is not None:
            pace_status = "đạt chuẩn ETS" if web_sec <= ets else "cần tăng tốc"
            if web_sec > ets:
                priority_score += 8.0
        elif base_sec is not None:
            pace_status = "đạt chuẩn ETS" if base_sec <= ets else "nền chậm hơn ETS"
        else:
            pace_status = "chưa đo tốc độ"

        by_part_rows.append(
            {
                "part": part,
                "ets_target_sec": ets,
                "baseline_accuracy_pct": base_acc,
                "baseline_sec_per_q": base_sec,
                "web_answered": web_ans,
                "web_correct": agg["correct"],
                "web_wrong": agg["wrong"],
                "web_accuracy_pct": web_acc,
                "web_avg_sec": web_sec,
                "sr_weight_pct": sr_weight_pct,
                "weekly_minutes": weekly_min,
                "status": status,
                "pace_status": pace_status,
                "priority_score": round(priority_score, 1),
            }
        )

    # Weak & strong topic breakdown from completed web sessions
    topic_list = list(topic_agg.values())
    for t in topic_list:
        t["accuracy_pct"] = round(t["correct"] / t["total"] * 100.0, 1) if t["total"] else 0.0
        t["error_rate_pct"] = round(t["wrong"] / t["total"] * 100.0, 1) if t["total"] else 0.0

    weak_topics = sorted(
        [t for t in topic_list if t["wrong"] > 0],
        key=lambda x: (-x["wrong"], -x["error_rate_pct"], x["part"]),
    )[:8]

    strong_topics = sorted(
        [t for t in topic_list if t["total"] >= 2 and t["accuracy_pct"] >= 80.0],
        key=lambda x: (-x["accuracy_pct"], -x["total"]),
    )[:6]

    # Rank parts by priority_score to power next-session recommendations
    ranked_parts = sorted(by_part_rows, key=lambda r: -r["priority_score"])
    top_weak_parts = [r["part"] for r in ranked_parts[:3]]
    top_part = ranked_parts[0]["part"] if ranked_parts else "Part 5"

    # Find best long-milestone pack matching the highest-priority part that has available packs
    packs = parser.list_packs(plan_dir)
    recommended_pack = None
    recommended_part = top_part
    for row in ranked_parts:
        cand_part = row["part"]
        matching = [
            p for p in packs if p.get("has_answers") and cand_part in (p.get("parts") or [])
        ]
        if matching:
            matching.sort(key=lambda p: -int(p.get("question_count", 0)))
            recommended_pack = matching[0]
            recommended_part = cand_part
            break
    if recommended_pack is None and packs:
        recommended_pack = packs[0]

    recommendations: list[dict[str, Any]] = [
        {
            "id": "rec_5m_weakness",
            "badge": "5 phút · Củng cố ngay",
            "title": f"Luyện nhanh 5 phút tập trung {', '.join(top_weak_parts[:2])}",
            "reason": (
                f"Ưu tiên câu từ nhóm có tỷ lệ lỗi/trọng số cao nhất ({top_weak_parts[0]}, {top_weak_parts[1]}) "
                "để lấp lỗ hổng ngay khi bạn rảnh 5 phút."
            ),
            "action_type": "quick_drill",
            "duration_minutes": 5,
            "mode": "weakness",
        },
        {
            "id": "rec_10m_balanced",
            "badge": "10 phút · Trộn chuẩn",
            "title": "Bài trộn nhanh 10 phút cả Nghe ETS & Đọc (Part 2–7)",
            "reason": "Giữ phản xạ toàn diện cả Nghe gốc ETS (Part 2–4) & Đọc (Part 5–7) với đồng hồ đếm ngược 10 phút.",
            "action_type": "quick_drill",
            "duration_minutes": 10,
            "mode": "balanced",
        },
    ]

    if recommended_pack:
        recommendations.append(
            {
                "id": "rec_long_pack",
                "badge": "Mốc dài · Khi có thời gian",
                "title": f"Chinh phục mốc dài: {recommended_pack['title']}",
                "reason": (
                    f"Bộ đề có {recommended_pack['question_count']} câu chứa nhiều bài {recommended_part} — "
                    "phù hợp khi bạn có 30–60 phút để luyện sức bền và tốc độ chuẩn ETS."
                ),
                "action_type": "pack",
                "pack_id": recommended_pack["id"],
            }
        )

    due_cnt = int(sr_summary.get("due_as_of_date", 0))
    if due_cnt > 0:
        recommendations.append(
            {
                "id": "rec_sr_due",
                "badge": f"SR đến hạn ({due_cnt} câu)",
                "title": f"Ôn lại {min(due_cnt, 10)} câu từng sai đến hạn hôm nay",
                "reason": "Lặp lại ngắt quãng (1–3–7–14 ngày) giúp khóa chặt các lỗi cũ trước khi học bài mới.",
                "action_type": "sr",
            }
        )

    recent_sessions = [
        {
            "session_id": s["session_id"],
            "timestamp": s["timestamp"],
            "session_type": s["session_type"],
            "source_id": s["source_id"],
            "title": s["title"],
            "total": st["total"],
            "answered": st["answered"],
            "unanswered_count": st["unanswered_count"],
            "correct_count": st["correct_count"],
            "wrong_count": st["wrong_count"],
            "accuracy_pct": st["accuracy_pct"],
            "avg_seconds": st["avg_seconds"],
            "total_seconds": st["total_seconds"],
            "parts": st["parts"],
        }
        for s, st in reversed(non_empty_sessions[-15:])
    ]

    mastered_qids = sum(1 for outcomes in qid_history.values() if outcomes and outcomes[-1] is True)
    recurring_wrong_qids = [
        qid for qid, outcomes in qid_history.items() if outcomes and outcomes[-1] is False
    ]

    return {
        "overview": {
            "sessions_completed": len(non_empty_sessions),
            "total_questions_done": total_questions_done,
            "total_correct": total_correct,
            "overall_accuracy_pct": round(
                (total_correct / total_questions_done * 100.0) if total_questions_done else 0.0,
                1,
            ),
            "avg_seconds_per_q": round(
                (total_timed_sec / total_timed_qs) if total_timed_qs else 0.0,
                1,
            ),
            "due_sr_count": due_cnt,
            "active_sr_count": int(sr_summary.get("active_open", 0)),
            "mastered_web_qids": mastered_qids,
            "need_review_web_qids": len(recurring_wrong_qids),
        },
        "top_weak_parts": top_weak_parts,
        "by_part": by_part_rows,
        "weak_topics": weak_topics,
        "strong_topics": strong_topics,
        "recent_sessions": recent_sessions,
        "recommendations": recommendations,
        "bank_stats": build_quick_drill_catalog(plan_dir)["by_part"],
    }


def _classify_part7_passage_type(group: list[dict[str, Any]]) -> str:
    """Classify a Part 7 intact group as 'single' or 'multi' (double/triple)."""
    if not group:
        return "single"
    src = str(group[0].get("source_pack") or "")
    if src in _MULTI_PASSAGE_PACKS or len(group) >= 5:
        return "multi"
    cleaned_ctx = _clean_quick_drill_context_html(str(group[0].get("context_html") or ""))
    if _RE_MULTI_PASSAGE_HTML.search(cleaned_ctx):
        return "multi"
    return "single"


def _clean_quick_drill_context_html(html: str) -> str:
    """Strip section-level full-pack timing banners from standalone Quick Drill context HTML."""
    if not html:
        return ""
    cleaned = html
    while True:
        updated = _RE_LEADING_TIMING_BLOCK.sub("", cleaned, count=1)
        if updated == cleaned:
            break
        cleaned = updated
    return cleaned.strip()


def build_quick_drill_catalog(plan_dir: Path = parser.PLAN_DIR) -> dict[str, Any]:
    """Return fast per-Part question bank inventory and canonical mini-drill presets."""
    groups_by_part = _collect_question_groups(plan_dir)
    ets_cov = audio_bank.get_ets_mp3_coverage(plan_dir)
    ets_p2_qids: set[str] = ets_cov["part2_qids"]
    ets_group_keys: set[str] = ets_cov["group_keys"]

    by_part: dict[str, dict[str, Any]] = {}
    total_questions = 0
    total_groups = 0

    for part in ALL_PARTS:
        spec = PART_DRILL_SPECS[part]
        groups = groups_by_part.get(part, [])
        q_count = sum(len(g) for g in groups)
        g_count = len(groups)
        total_questions += q_count
        total_groups += g_count

        ets_sec = parser.ETS_TARGETS.get(part, 30)
        avg_group_q = (q_count / g_count) if g_count else 1.0
        if part == "Part 2":
            ets_mp3_count = sum(
                1 for g in groups for q in g if str(q.get("qid") or "") in ets_p2_qids
            )
        elif part in {"Part 3", "Part 4"}:
            ets_mp3_count = sum(
                len(g)
                for g in groups
                if g and f"{g[0].get('source_pack', '')}:{g[0].get('qid', '')}" in ets_group_keys
            )
        else:
            ets_mp3_count = 0

        single_groups = 0
        multi_groups = 0
        if part == "Part 7":
            std_groups = [
                g for g in groups if not (len(g) == 1 and g[0].get("source_pack") == "sr_review_pack")
            ]
            for g in std_groups:
                if _classify_part7_passage_type(g) == "multi":
                    multi_groups += 1
                else:
                    single_groups += 1

        presets_out: list[dict[str, Any]] = []
        max_avail = g_count if spec["unit"] == "groups" else q_count
        for p_item in spec["presets"]:
            cnt = int(p_item["count"])
            if max_avail <= 0 or cnt > max_avail:
                continue
            est_q = int(round(cnt * avg_group_q)) if spec["unit"] == "groups" else cnt
            est_sec = max(30, est_q * ets_sec)
            presets_out.append(
                {
                    "count": cnt,
                    "unit": spec["unit"],
                    "label": p_item["label"],
                    "estimated_questions": est_q,
                    "estimated_seconds": est_sec,
                    "estimated_minutes": max(1, int(round(est_sec / 60.0))),
                }
            )

        by_part[part] = {
            "part": part,
            "short_label": spec["short_label"],
            "name": spec["name"],
            "skill": spec["skill"],
            "is_listening": spec["skill"] == "listening",
            "unit": spec["unit"],
            "unit_label": spec["unit_label"],
            "default_count": spec["default_count"],
            "supports_passage_type": spec["supports_passage_type"],
            "total_questions": q_count,
            "total_groups": g_count,
            "single_groups": single_groups if part == "Part 7" else 0,
            "multi_groups": multi_groups if part == "Part 7" else 0,
            "ets_target_sec": ets_sec,
            "audio_supported": spec["skill"] == "listening" and q_count > 0,
            "ets_mp3_questions": ets_mp3_count,
            "presets": presets_out,
        }

    return {
        "total_questions": total_questions,
        "total_groups": total_groups,
        "parts_order": list(ALL_PARTS),
        "by_part": by_part,
    }


def _collect_question_groups(
    plan_dir: Path,
) -> dict[str, list[list[dict[str, Any]]]]:
    """Collect intact question groups across all answer-backed packs, keyed by Part.

    Questions sharing a passage/table/conversation stay together as one indivisible unit
    so Quick Drills never present an orphan Part 6/7/3/4 question without its context.
    """
    by_part: dict[str, list[list[dict[str, Any]]]] = {p: [] for p in ALL_PARTS}
    packs = parser.list_packs(plan_dir)

    for pack_meta in packs:
        if not pack_meta.get("has_answers"):
            continue
        pack_id = pack_meta["id"]
        pack = parser.load_pack(pack_id, plan_dir)
        for sec in pack.get("sections", []):
            qs = sec.get("questions", [])
            i = 0
            while i < len(qs):
                q = qs[i]
                part = q.get("part") or "Part 5"
                if part not in by_part:
                    i += 1
                    continue

                ctx_id = q.get("context_id") or ""
                group: list[dict[str, Any]] = []
                if ctx_id:
                    # Bundle all consecutive questions sharing the same passage/graphic
                    while i < len(qs) and (qs[i].get("context_id") or "") == ctx_id:
                        enriched = dict(qs[i])
                        enriched["source_pack"] = pack_id
                        enriched["source_title"] = pack["title"]
                        group.append(enriched)
                        i += 1
                elif part in {"Part 3", "Part 4"}:
                    # Bundle Part 3/4 listening questions in ETS triplets of 3 within section
                    chunk = qs[i : i + 3]
                    if all((c.get("part") == part and not c.get("context_id")) for c in chunk):
                        for c in chunk:
                            enriched = dict(c)
                            enriched["source_pack"] = pack_id
                            enriched["source_title"] = pack["title"]
                            group.append(enriched)
                        i += len(chunk)
                    else:
                        enriched = dict(q)
                        enriched["source_pack"] = pack_id
                        enriched["source_title"] = pack["title"]
                        group.append(enriched)
                        i += 1
                else:
                    enriched = dict(q)
                    enriched["source_pack"] = pack_id
                    enriched["source_title"] = pack["title"]
                    group.append(enriched)
                    i += 1

                if group:
                    by_part[part].append(group)

    return by_part


def _score_group_for_selection(
    group: list[dict[str, Any]],
    last_wrong_qids: set[str],
    last_correct_qids: set[str],
    rng: random.Random,
) -> float:
    """Prioritize previously wrong items first, unseen items second, mastered items last."""
    score = rng.random() * 0.9
    for q in group:
        qid = q["qid"]
        if qid in last_wrong_qids:
            score += 4.0
        elif qid in last_correct_qids:
            score -= 2.5
        else:
            score += 1.0
    return score / max(1, len(group))


def generate_quick_drill(
    *,
    duration_minutes: int = 10,
    mode: str = "balanced",
    parts_filter: list[str] | None = None,
    part: str | None = None,
    count: int | None = None,
    unit: str | None = None,
    passage_type: str = "all",
    exclude_qids: Collection[str] | None = None,
    plan_dir: Path = parser.PLAN_DIR,
    history_path: Path = DEFAULT_HISTORY_PATH,
    error_log_path: Path = sr_bridge.DEFAULT_ERROR_LOG,
    seed: int | None = None,
) -> dict[str, Any]:
    """Generate a ready-to-play 5/10/15-min or single-Part bite-sized Quick Drill."""
    mode_norm = (mode or "balanced").strip().lower()
    if mode_norm not in _VALID_MODES:
        raise ValueError(f"Invalid mode '{mode}'; expected one of {sorted(_VALID_MODES)}")

    # Normalize optional single-Part target
    target_part: str | None = None
    if part is not None:
        if not isinstance(part, str) or not part.strip():
            raise ValueError("Field 'part' must be a non-empty Part string (e.g. 'Part 5')")
        target_part = sr_bridge.normalize_part(part)
        if target_part not in ALL_PARTS:
            raise ValueError(f"Invalid part '{part}'; expected Part 1..Part 7")

    if parts_filter is not None:
        clean_parts = [sr_bridge.normalize_part(p) for p in parts_filter if str(p).strip()]
        clean_parts = list(dict.fromkeys(clean_parts))
        if not clean_parts:
            raise ValueError("parts_filter cannot be empty")
        if target_part is not None and clean_parts != [target_part]:
            raise ValueError("Conflicting 'part' and 'parts' parameters")
    else:
        clean_parts = []

    if mode_norm == "part":
        if target_part is None:
            if len(clean_parts) == 1:
                target_part = clean_parts[0]
            else:
                raise ValueError("mode='part' requires a single 'part' (Part 1..Part 7)")
    elif target_part is not None:
        mode_norm = "part"

    is_single_part_mode = mode_norm == "part"

    if not is_single_part_mode:
        if count is not None:
            raise ValueError("Field 'count' requires single-Part mode (specify 'part' or mode='part')")
        if isinstance(duration_minutes, bool) or not isinstance(duration_minutes, int):
            raise ValueError("duration_minutes must be an integer (5, 10, or 15)")
        if duration_minutes not in {5, 10, 15}:
            raise ValueError("duration_minutes must be one of 5, 10, 15")
    else:
        if (
            isinstance(duration_minutes, bool)
            or not isinstance(duration_minutes, int)
            or not (1 <= duration_minutes <= 240)
        ):
            raise ValueError("duration_minutes must be an integer between 1 and 240")

    if count is not None:
        if isinstance(count, bool) or not isinstance(count, int) or not (1 <= count <= MAX_QUICK_DRILL_COUNT):
            raise ValueError(f"Field 'count' must be an integer between 1 and {MAX_QUICK_DRILL_COUNT}")

    unit_norm: str | None = None
    if unit is not None:
        if not isinstance(unit, str) or unit.strip().lower() not in _VALID_UNITS:
            raise ValueError(f"Invalid unit '{unit}'; expected one of {sorted(_VALID_UNITS)}")
        unit_norm = unit.strip().lower()

    passage_type_norm = (passage_type or "all").strip().lower()
    if passage_type_norm not in _VALID_PASSAGE_TYPES:
        raise ValueError(
            f"Invalid passage_type '{passage_type}'; expected one of {sorted(_VALID_PASSAGE_TYPES)}"
        )

    excluded_set: set[str] = set()
    if exclude_qids is not None:
        if len(exclude_qids) > MAX_EXCLUDE_QIDS:
            raise ValueError(f"Field 'exclude_qids' cannot exceed {MAX_EXCLUDE_QIDS} items")
        for raw_qid in exclude_qids:
            if not isinstance(raw_qid, str) or not raw_qid.strip():
                raise ValueError("Every entry in 'exclude_qids' must be a non-empty string")
            excluded_set.add(raw_qid.strip())

    # Only pay build_analytics() SR subprocess cost when weakness mode actually needs it
    analytics_data: dict[str, Any] = {}
    if mode_norm == "weakness" and not clean_parts:
        analytics_data = build_analytics(
            plan_dir=plan_dir,
            history_path=history_path,
            error_log_path=error_log_path,
        )

    history = load_history(history_path)
    last_outcome: dict[str, bool] = {}
    for ses in history.get("sessions", []):
        for item in ses.get("items", []):
            if not isinstance(item, dict) or not _is_answered_item(item):
                continue
            qid = item.get("qid")
            if qid:
                last_outcome[str(qid)] = bool(item.get("is_correct"))
    last_wrong_qids = {qid for qid, ok in last_outcome.items() if not ok}
    last_correct_qids = {qid for qid, ok in last_outcome.items() if ok}

    groups_by_part = _collect_question_groups(plan_dir)
    rng = random.Random(seed)

    selected_questions: list[dict[str, Any]] = []
    used_qids: set[str] = set()
    selected_groups_count = 0
    pool_reset = False
    requested_count: int | None = None
    effective_unit = "questions"
    total_avail_q = 0
    total_avail_g = 0

    if is_single_part_mode and target_part is not None:
        spec = PART_DRILL_SPECS[target_part]
        effective_unit = unit_norm or str(spec["unit"])
        requested_count = count if count is not None else int(spec["default_count"])

        candidates = list(groups_by_part.get(target_part, []))
        if target_part == "Part 7":
            non_orphan = [
                g
                for g in candidates
                if not (len(g) == 1 and g[0].get("source_pack") == "sr_review_pack")
            ]
            if non_orphan:
                candidates = non_orphan
            if passage_type_norm != "all":
                filtered = [
                    g for g in candidates if _classify_part7_passage_type(g) == passage_type_norm
                ]
                if filtered:
                    candidates = filtered

        total_avail_g = len(candidates)
        total_avail_q = sum(len(g) for g in candidates)
        if not candidates:
            raise RuntimeError(f"Không tìm thấy câu hỏi có đáp án cho {target_part}.")

        candidates.sort(
            key=lambda g: -_score_group_for_selection(g, last_wrong_qids, last_correct_qids, rng)
        )

        fresh_candidates = [
            g for g in candidates if not any(q["qid"] in excluded_set for q in g)
        ]
        recycled_candidates = [
            g for g in candidates if any(q["qid"] in excluded_set for q in g)
        ]

        def _pick_from_pool(pool: list[list[dict[str, Any]]]) -> None:
            nonlocal selected_groups_count
            for grp in pool:
                if effective_unit == "groups":
                    if selected_groups_count >= requested_count:
                        break
                else:
                    if len(selected_questions) >= requested_count:
                        break
                    if (
                        selected_questions
                        and target_part in {"Part 3", "Part 4", "Part 6", "Part 7"}
                        and len(selected_questions) + len(grp) > requested_count + 2
                    ):
                        continue
                if any(q["qid"] in used_qids for q in grp):
                    continue
                for q in grp:
                    selected_questions.append(dict(q))
                    used_qids.add(q["qid"])
                selected_groups_count += 1

        _pick_from_pool(fresh_candidates)
        need_more = (
            selected_groups_count < requested_count
            if effective_unit == "groups"
            else len(selected_questions) < requested_count
        )
        if need_more and recycled_candidates:
            pool_reset = True
            _pick_from_pool(recycled_candidates)
    else:
        # Legacy multi-Part 5/10/15-min modes (100% backward compatible)
        if clean_parts:
            total_budget_sec = duration_minutes * 60
            per_part_budget = total_budget_sec / len(clean_parts)
            quotas = {
                p: max(1, int(round(per_part_budget / parser.ETS_TARGETS.get(p, 30))))
                for p in clean_parts
            }
        elif mode_norm == "balanced":
            quotas = dict(_BALANCED_QUOTAS[duration_minutes])
        elif mode_norm == "reading":
            quotas = dict(_READING_QUOTAS[duration_minutes])
        elif mode_norm == "listening":
            quotas = dict(_LISTENING_QUOTAS[duration_minutes])
        else:
            weak_parts = analytics_data.get("top_weak_parts") or ["Part 5", "Part 7", "Part 4"]
            chosen_parts = weak_parts[:3]
            total_budget_sec = duration_minutes * 60
            weights = [0.45, 0.35, 0.20][: len(chosen_parts)]
            quotas = {}
            for p, w in zip(chosen_parts, weights):
                ets = parser.ETS_TARGETS.get(p, 30)
                quotas[p] = max(2, int(round(total_budget_sec * w / ets)))

        for p_name in ALL_PARTS:
            target_n = quotas.get(p_name, 0)
            if target_n <= 0:
                continue
            candidates = list(groups_by_part.get(p_name, []))
            if p_name == "Part 7":
                non_orphan = [
                    g
                    for g in candidates
                    if not (len(g) == 1 and g[0].get("source_pack") == "sr_review_pack")
                ]
                if non_orphan:
                    candidates = non_orphan
            if not candidates:
                continue

            candidates.sort(
                key=lambda g: (
                    -_score_group_for_selection(g, last_wrong_qids, last_correct_qids, rng),
                    abs(len(g) - min(target_n, 4)) if p_name in {"Part 6", "Part 7"} else 0,
                )
            )
            ordered_pool = [
                g for g in candidates if not any(q["qid"] in excluded_set for q in g)
            ] + [
                g for g in candidates if any(q["qid"] in excluded_set for q in g)
            ]

            picked_for_part = 0
            for grp in ordered_pool:
                if picked_for_part >= target_n:
                    break
                if any(q["qid"] in used_qids for q in grp):
                    continue
                if picked_for_part > 0 and picked_for_part + len(grp) > target_n + 2:
                    continue
                for q in grp:
                    selected_questions.append(dict(q))
                    used_qids.add(q["qid"])
                picked_for_part += len(grp)
                selected_groups_count += 1
        total_avail_q = sum(len(g) for gs in groups_by_part.values() for g in gs)
        total_avail_g = sum(len(gs) for gs in groups_by_part.values())

    if not selected_questions:
        raise RuntimeError("Không tìm thấy câu hỏi có đáp án để tạo bài luyện nhanh.")

    # Assign clean sequential global_num / local_num, clean timing banners, and namespace context_id
    part_counts: Counter[str] = Counter()
    for idx, q in enumerate(selected_questions, start=1):
        q["global_num"] = idx
        q["local_num"] = idx
        if q.get("context_id"):
            q["context_id"] = f"{q['source_pack']}::{q['context_id']}"
        if q.get("context_html"):
            q["context_html"] = _clean_quick_drill_context_html(str(q["context_html"]))
        part_counts[q["part"]] += 1

    # Attach original ETS MP3 audio metadata for Part 2-4 questions + continuous Full Audio timeline
    audio_bank.attach_audio_to_questions(selected_questions, plan_dir)
    quick_full_audio = audio_bank.build_full_audio_payload(
        selected_questions,
        plan_dir,
        title="",
        is_quick_drill=True,
    )

    if is_single_part_mode and target_part is not None:
        countdown_seconds = sum(
            parser.ETS_TARGETS.get(q["part"], 30) for q in selected_questions
        )
        effective_duration_minutes = estimate_minutes_from_parts(dict(part_counts))
        spec = PART_DRILL_SPECS[target_part]
        ptype_suffix = ""
        if target_part == "Part 7" and passage_type_norm == "single":
            ptype_suffix = " · Bài đơn"
        elif target_part == "Part 7" and passage_type_norm == "multi":
            ptype_suffix = " · Bài đôi/ba"

        if effective_unit == "groups":
            size_label = f"{selected_groups_count} {spec['unit_label']} · {len(selected_questions)} câu"
        else:
            size_label = f"{len(selected_questions)} câu"

        title = f"Luyện nhanh {target_part} ({spec['name']}{ptype_suffix}) — {size_label}"
        reset_note = (
            " Đã xoay hết kho câu hỏi gần đây nên hệ thống tự trộn lại từ đầu."
            if pool_reset
            else ""
        )
        reason = (
            f"Tập trung riêng {target_part} ({size_label}{ptype_suffix}), "
            f"ưu tiên câu từng sai hoặc chưa làm và giữ nguyên đoạn văn/hội thoại.{reset_note}"
        )
    else:
        countdown_seconds = duration_minutes * 60
        effective_duration_minutes = duration_minutes
        mode_labels = {
            "balanced": "Đủ các phần (Trộn chuẩn)",
            "weakness": "Củng cố điểm yếu",
            "reading": "Đọc nhanh (Part 5–7)",
            "listening": "Nghe nhanh (Part 2–4 ETS)",
        }
        weak_top = analytics_data.get("top_weak_parts") or []
        title = (
            f"Luyện nhanh {duration_minutes} phút — "
            f"{mode_labels[mode_norm]} ({len(selected_questions)} câu)"
        )
        reason = (
            f"Ưu tiên củng cố {', '.join(weak_top[:3])} dựa trên lịch sử làm bài & dữ liệu lỗi SR, "
            "ưu tiên câu từng sai hoặc chưa làm và giữ nguyên đoạn văn/bảng biểu cho Part 6–7."
            if mode_norm == "weakness"
            else f"Chọn lọc {len(selected_questions)} câu trải đều {len(part_counts)} Part "
            f"({', '.join(sorted(part_counts.keys()))}) vừa khung {duration_minutes} phút, "
            "ưu tiên câu mới và câu cần ôn lại."
        )

    payload: dict[str, Any] = {
        "drill_id": f"qd_{uuid.uuid4().hex[:10]}",
        "title": title,
        "duration_minutes": effective_duration_minutes,
        "countdown_seconds": countdown_seconds,
        "mode": mode_norm,
        "part": target_part,
        "requested_count": requested_count,
        "unit": effective_unit,
        "passage_type": passage_type_norm if target_part == "Part 7" else "all",
        "group_count": selected_groups_count,
        "pool_reset": pool_reset,
        "total_available_questions": total_avail_q,
        "total_available_groups": total_avail_g,
        "focus_parts": sorted(part_counts.keys()),
        "part_breakdown": dict(sorted(part_counts.items())),
        "selection_reason": reason,
        "question_count": len(selected_questions),
        "questions": selected_questions,
    }
    if quick_full_audio is not None:
        quick_full_audio["title"] = f"Full Audio · {title}"
        payload["full_audio"] = quick_full_audio
    return payload


def grade_quick_drill(
    *,
    items: list[dict[str, Any]],
    answers: dict[str, str],
    timings: dict[str, float] | None = None,
    title: str = "Luyện nhanh",
    duration_minutes: int | None = None,
    mode: str | None = None,
    part: str | None = None,
    plan_dir: Path = parser.PLAN_DIR,
    history_path: Path = DEFAULT_HISTORY_PATH,
    error_log_path: Path = sr_bridge.DEFAULT_ERROR_LOG,
) -> dict[str, Any]:
    """Grade a cross-pack Quick Drill, record it to study_history.json, and return analytics."""
    if not items:
        raise ValueError("Field 'items' must be a non-empty list")
    if len(items) > MAX_GRADE_ITEMS:
        raise ValueError(f"Field 'items' cannot exceed {MAX_GRADE_ITEMS} questions")

    # Group requested QIDs by their source_pack so each pack is graded once
    pack_qids: dict[str, list[str]] = defaultdict(list)
    seen_pairs: set[tuple[str, str]] = set()
    for item in items:
        qid = str(item.get("qid") or "").strip()
        src = str(item.get("source_pack") or "").strip()
        if not qid or not src:
            raise ValueError("Every item requires non-empty 'qid' and 'source_pack'")
        pair = (src, qid)
        if pair in seen_pairs:
            raise ValueError(f"Duplicate item ({src}, {qid}) in 'items'")
        seen_pairs.add(pair)
        pack_qids[src].append(qid)

    graded_lookup: dict[tuple[str, str], dict[str, Any]] = {}
    for pack_id, qids in pack_qids.items():
        sub_answers = {qid: answers.get(qid, "") for qid in qids if qid in answers}
        sub_timings = (
            {qid: timings[qid] for qid in qids if timings and qid in timings}
            if timings
            else None
        )
        pack_grade = parser.grade_pack(
            pack_id,
            sub_answers,
            section_index=None,
            timings=sub_timings,
            plan_dir=plan_dir,
        )
        for row in pack_grade.get("results", []):
            graded_lookup[(pack_id, row["qid"])] = row

    ordered_results: list[dict[str, Any]] = []
    correct_count = 0
    answered_count = 0
    timed_values: list[float] = []

    for idx, item in enumerate(items, start=1):
        qid = str(item["qid"]).strip()
        src = str(item["source_pack"]).strip()
        row = graded_lookup.get((src, qid))
        if row is None:
            raise KeyError(f"Question '{qid}' not found in source pack '{src}'")
        row_copy = dict(row)
        row_copy["global_num"] = idx
        row_copy["local_num"] = idx
        row_copy["source_pack"] = src
        is_answered = _is_answered_item(row_copy)
        row_copy["is_answered"] = is_answered
        if is_answered:
            answered_count += 1
            if row_copy.get("is_correct"):
                correct_count += 1
            if isinstance(row_copy.get("seconds"), (int, float)):
                timed_values.append(float(row_copy["seconds"]))
        ordered_results.append(row_copy)

    total = len(ordered_results)
    unanswered_count = total - answered_count
    wrong_count = answered_count - correct_count
    accuracy_pct = round(correct_count / answered_count * 100.0, 1) if answered_count > 0 else None
    total_seconds = round(sum(timed_values), 1)
    avg_seconds = round(total_seconds / len(timed_values), 1) if timed_values else 0.0

    grade_payload: dict[str, Any] = {
        "pack_id": "quick_drill",
        "title": title,
        "total": total,
        "answered": answered_count,
        "unanswered_count": unanswered_count,
        "correct_count": correct_count,
        "wrong_count": wrong_count,
        "accuracy_pct": accuracy_pct,
        "total_seconds": total_seconds,
        "avg_seconds": avg_seconds,
        "results": ordered_results,
    }

    part_slug = ""
    if part:
        norm_p = sr_bridge.normalize_part(part)
        part_slug = norm_p.lower().replace(" ", "")
    elif mode == "part" and ordered_results:
        first_p = str(ordered_results[0].get("part") or "")
        part_slug = first_p.lower().replace(" ", "")

    source_id = (
        f"quick_{part_slug}_{total}q"
        if mode == "part" and part_slug
        else f"quick_{duration_minutes or 10}m_{mode or 'balanced'}"
    )

    session_record = record_session(
        history_path,
        session_type="quick_drill",
        source_id=source_id,
        title=title,
        grade_result=grade_payload,
        duration_target_minutes=duration_minutes,
        mode=mode,
    )
    updated_analytics = build_analytics(
        plan_dir=plan_dir,
        history_path=history_path,
        error_log_path=error_log_path,
    )
    grade_payload["session"] = {
        "recorded": bool(session_record.get("recorded", True)),
        "session_id": session_record["session_id"],
        "by_part": session_record["by_part"],
    }
    grade_payload["next_recommendations"] = updated_analytics["recommendations"][:3]
    return grade_payload
