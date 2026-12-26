#!/usr/bin/env python3
"""Spaced Repetition & Dynamic Cross-Part Weighting Engine for TOEIC Error Tracker.

Pure Python 3 standard library implementation (zero external dependencies).
Manages error_log.json state with 1-3-7-14 day spaced repetition, mistake
escalation (★ / ★★ / ★★★ + sister-question flags), and a 4-factor dynamic
cross-part weighting model with iterative water-filling floor enforcement.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
import tempfile
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

# Canonical TOEIC L&R part ordering and exam metadata
PARTS_ORDER: tuple[str, ...] = (
    "Part 1",
    "Part 2",
    "Part 3",
    "Part 4",
    "Part 5",
    "Part 6",
    "Part 7",
)

# Exact TOEIC L&R 200-question proportions (6, 25, 39, 30, 30, 16, 54 / 200)
DEFAULT_ETS_PART_SHARES: dict[str, float] = {
    "Part 1": 0.03,
    "Part 2": 0.125,
    "Part 3": 0.195,
    "Part 4": 0.15,
    "Part 5": 0.15,
    "Part 6": 0.08,
    "Part 7": 0.27,
}

# Standard ETS per-question target seconds (Listening ~45m/100Q, Reading 75m/100Q)
DEFAULT_ETS_TARGET_SEC_PER_Q: dict[str, float] = {
    "Part 1": 30.0,
    "Part 2": 22.0,
    "Part 3": 26.0,
    "Part 4": 30.0,
    "Part 5": 23.0,
    "Part 6": 32.5,
    "Part 7": 58.0,
}

DEFAULT_SR_INTERVALS_DAYS: list[int] = [1, 3, 7, 14]
DEFAULT_BASE_DATE: str = "2026-12-24"

# Priority order for staggering active items across Days 1-7 during init
INIT_PART_PRIORITY: dict[str, int] = {
    "Part 5": 0,
    "Part 2": 1,
    "Part 4": 2,
    "Part 6": 3,
    "Part 7": 4,
    "Part 3": 5,
    "Part 1": 6,
}

# 4-factor Cross-Part Weighting constants
FACTOR_WEIGHT_ERROR: float = 0.40
FACTOR_WEIGHT_ETS: float = 0.25
FACTOR_WEIGHT_PACING: float = 0.20
FACTOR_WEIGHT_GROWTH: float = 0.15

DIAGNOSTIC_ERROR_PRIOR: float = 0.25
MIN_SAMPLE_SIZE: int = 10
REPEAT_PENALTY_PER_EXCESS_WEIGHT: float = 0.04
REPEAT_PENALTY_CAP: float = 0.35
PACING_GAP_CAP: float = 5.0
MIN_PART_WEIGHT_FLOOR: float = 0.05

_ATTEMPT_RE = re.compile(r"^A(\d+)_", re.IGNORECASE)
_PART_RE = re.compile(r"^(?:part\s*|p)?([1-7])$", re.IGNORECASE)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def parse_iso_date(value: str) -> date:
    """Parse strict YYYY-MM-DD date string."""
    try:
        return date.fromisoformat(value.strip())
    except (ValueError, AttributeError) as exc:
        raise ValueError(f"Invalid ISO date '{value}'; expected YYYY-MM-DD") from exc


def parse_flexible_date(value: str) -> date:
    """Parse either ISO YYYY-MM-DD or Vietnamese DD/MM/YYYY date string."""
    raw = (value or "").strip()
    if not raw:
        raise ValueError("Empty date string")
    if "-" in raw:
        return parse_iso_date(raw)
    if "/" in raw:
        parts = raw.split("/")
        if len(parts) == 3:
            try:
                day_i, month_i, year_i = int(parts[0]), int(parts[1]), int(parts[2])
                return date(year_i, month_i, day_i)
            except ValueError as exc:
                raise ValueError(f"Invalid DD/MM/YYYY date '{value}'") from exc
    raise ValueError(f"Unrecognized date format '{value}'; expected YYYY-MM-DD or DD/MM/YYYY")


def normalize_part(part: Any) -> str:
    """Normalize part input ('Part 5', 'part 5', 'P5', '5', 5) -> 'Part 5'."""
    if part is None:
        raise ValueError("Part is required (expected 'Part 1'..'Part 7')")
    raw = str(part).strip()
    match = _PART_RE.match(raw)
    if not match:
        raise ValueError(f"Invalid TOEIC part '{part}'; expected 'Part 1'..'Part 7'")
    return f"Part {match.group(1)}"


def compute_priority_tier(mistake_count: int) -> str:
    if mistake_count >= 3:
        return "★★★"
    if mistake_count == 2:
        return "★★"
    return "★"


def compute_repetition_weight(mistake_count: int) -> float:
    if mistake_count >= 3:
        return 2.6
    if mistake_count == 2:
        return 1.8
    return 1.0


def _extract_attempt_number(item_id: str) -> int:
    match = _ATTEMPT_RE.match(item_id.strip())
    return int(match.group(1)) if match else 0


def _is_legacy_period(giai_doan: str) -> bool:
    text = (giai_doan or "").strip().lower()
    if "2026" in text:
        return False
    return any(tok in text for tok in ("2024-2025", "2024", "2025", "cũ", "archived", "legacy"))


def _is_truthy_vn(value: str) -> bool:
    return (value or "").strip().lower() in {"có", "co", "yes", "true", "1"}


def load_error_log(path: str | Path) -> dict[str, Any]:
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"Error log not found: {p}")
    with p.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict) or "items" not in data or "part_metrics" not in data:
        raise ValueError(f"Malformed error log JSON at {p}")
    return data


def save_error_log(data: dict[str, Any], path: str | Path) -> None:
    import time as _time
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    data.setdefault("meta", {})["updated_at"] = utc_now_iso()
    fd, tmp_name = tempfile.mkstemp(prefix=f".{p.name}.", suffix=".tmp", dir=str(p.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(data, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
        if os.name != "nt":
            os.chmod(tmp_name, 0o644)
        for attempt in range(5):
            try:
                os.replace(tmp_name, p)
                break
            except PermissionError:
                if attempt == 4:
                    raise
                _time.sleep(0.02 * (2 ** attempt))
    except Exception:
        if os.path.exists(tmp_name):
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
        raise


def _extract_part_metrics_from_stats(stats: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Extract 2026 baseline per-Part stats and single-part pacing from stats_report.json."""
    parts_rows: list[dict[str, Any]] | None = None

    try:
        parts_rows = (
            stats["step1_inventory_and_quality_audit"]["period_comparison"]
            ["recent_2026_active_att_1_to_18"]["dedup_summary"]
            ["latest_attempt_per_unique_question"]["part_table"]["parts"]
        )
    except (KeyError, TypeError):
        pass

    if parts_rows is None:
        try:
            parts_rows = (
                stats["step2_part_and_category_denominators"]["part_level"]
                ["deduplicated_latest_recent_2026"]["parts"]
            )
        except (KeyError, TypeError):
            pass

    if parts_rows is None and isinstance(stats.get("parts"), list):
        parts_rows = stats["parts"]

    if parts_rows is None:
        raise ValueError("Could not locate 2026 per-Part table in stats_report.json")

    by_part: dict[str, dict[str, Any]] = {}
    for row in parts_rows:
        part_name = normalize_part(row["part"])
        by_part[part_name] = row

    pacing_summary: dict[str, Any] = {}
    try:
        pacing_summary = stats["step4_pacing_and_skipped_patterns"]["pure_single_part_pacing_summary"]
    except (KeyError, TypeError):
        if isinstance(stats.get("pure_single_part_pacing_summary"), dict):
            pacing_summary = stats["pure_single_part_pacing_summary"]

    part_metrics: dict[str, dict[str, Any]] = {}
    for part in PARTS_ORDER:
        row = by_part.get(part, {})
        answered = int(row.get("answered", 0) or 0)
        wrong = int(row.get("wrong", 0) or 0)
        error_rate = round(wrong / answered, 6) if answered > 0 else 0.0
        sample_insufficient = bool(row.get("sample_insufficient", answered < MIN_SAMPLE_SIZE))

        pace_row = pacing_summary.get(part, {})
        sec_per_q = pace_row.get("recent_2026_weighted_sec_per_q")
        if sec_per_q is None:
            sec_per_q = pace_row.get("all_weighted_sec_per_q")
        sec_per_q_val = round(float(sec_per_q), 2) if sec_per_q is not None else None

        part_metrics[part] = {
            "answered": answered,
            "wrong": wrong,
            "error_rate": error_rate,
            "single_part_sec_per_q": sec_per_q_val,
            "ets_target_sec_per_q": DEFAULT_ETS_TARGET_SEC_PER_Q[part],
            "sample_insufficient": sample_insufficient,
            "live_logged_correct": 0,
            "live_logged_wrong": 0,
        }
    return part_metrics


def _stagger_active_items(items: dict[str, dict[str, Any]], base_dt: date) -> None:
    """Schedule active items evenly across Days 1-7 prioritized by Part weakness."""
    active_ids = [
        item_id
        for item_id, it in items.items()
        if it["active"] and not it.get("graduated", False)
    ]
    if not active_ids:
        return

    def sort_key(item_id: str) -> tuple[int, int, str, str]:
        it = items[item_id]
        last_date = it["history"][-1]["date"] if it["history"] else "0000-00-00"
        return (
            INIT_PART_PRIORITY.get(it["part"], 99),
            -it["mistake_count"],
            # More recent mistakes first within the same part/count
            "".join(chr(ord("9") - ord(c) + ord("0")) if c.isdigit() else c for c in last_date),
            item_id,
        )

    active_ids.sort(key=sort_key)
    total = len(active_ids)
    num_days = min(7, total)
    base_count, remainder = divmod(total, num_days)

    cursor = 0
    for day_offset in range(num_days):
        day_quota = base_count + (1 if day_offset < remainder else 0)
        review_date_str = (base_dt + timedelta(days=day_offset)).isoformat()
        for item_id in active_ids[cursor : cursor + day_quota]:
            items[item_id]["next_review_date"] = review_date_str
        cursor += day_quota


def init_error_log(
    csv_path: str | Path,
    stats_path: str | Path,
    out_path: str | Path,
    base_date: str = DEFAULT_BASE_DATE,
) -> dict[str, Any]:
    """Bootstrap error_log.json from normalized_errors.csv and stats_report.json."""
    base_dt = parse_iso_date(base_date)

    with Path(stats_path).open("r", encoding="utf-8") as fh:
        stats = json.load(fh)
    part_metrics = _extract_part_metrics_from_stats(stats)

    with Path(csv_path).open("r", encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))

    groups: dict[tuple[str, str], list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        de_thi = (row.get("de_thi") or "").strip()
        cau_so = (row.get("cau_so") or "").strip()
        if de_thi and cau_so:
            key = (de_thi, cau_so)
        else:
            key = ("__id__", (row.get("id") or "").strip())
        groups[key].append(row)

    items: dict[str, dict[str, Any]] = {}
    for _, group_rows in groups.items():
        # Order chronologically: earliest date first; higher attempt ID is older in STUDY4
        def chrono_key(r: dict[str, str]) -> tuple[str, int, int, str]:
            iso = parse_flexible_date(r.get("ngay", "")).isoformat()
            att_num = _extract_attempt_number(r.get("id", ""))
            repeat_flag = 1 if _is_truthy_vn(r.get("la_cau_trung_sai", "")) else 0
            return (iso, -att_num, repeat_flag, (r.get("id") or "").strip())

        ordered = sorted(group_rows, key=chrono_key)
        latest = ordered[-1]

        canonical_id = (latest.get("id") or "").strip()
        if not canonical_id:
            raise ValueError("CSV row missing 'id'")
        if canonical_id in items:
            raise ValueError(f"Duplicate canonical ID encountered: {canonical_id}")

        part = normalize_part(latest.get("part"))
        has_repeat_flag = any(_is_truthy_vn(r.get("la_cau_trung_sai", "")) for r in ordered)
        mistake_count = max(len(ordered), 2 if has_repeat_flag else 1)

        # Active if any occurrence belongs to the recent 2026 period (not legacy 2024-2025)
        active = any(not _is_legacy_period(r.get("giai_doan", "")) for r in ordered)

        history = [
            {
                "date": parse_flexible_date(r.get("ngay", "")).isoformat(),
                "result": "wrong",
                "chosen": (r.get("toi_chon") or "").strip(),
            }
            for r in ordered
        ]

        items[canonical_id] = {
            "id": canonical_id,
            "part": part,
            "dang_cau": (latest.get("dang_cau") or "").strip(),
            "de_bai": (latest.get("de_bai") or "").strip(),
            "toi_chon": (latest.get("toi_chon") or "").strip(),
            "dap_an_dung": (latest.get("dap_an_dung") or "").strip(),
            "nguyen_nhan_sai": (latest.get("nguyen_nhan_sai") or "").strip(),
            "giai_doan": (latest.get("giai_doan") or "").strip(),
            "de_thi": (latest.get("de_thi") or "").strip(),
            "cau_so": (latest.get("cau_so") or "").strip(),
            "source_ids": [(r.get("id") or "").strip() for r in ordered],
            "active": active,
            "graduated": False,
            "mistake_count": mistake_count,
            "streak_correct": 0,
            "sr_stage_index": 0,
            "next_review_date": None,
            "priority_tier": compute_priority_tier(mistake_count),
            "repetition_weight": compute_repetition_weight(mistake_count),
            "needs_sister_question": mistake_count >= 2,
            "history": history,
        }

    _stagger_active_items(items, base_dt)

    now_iso = utc_now_iso()
    data: dict[str, Any] = {
        "meta": {
            "version": "1.0",
            "created_at": now_iso,
            "updated_at": now_iso,
            "base_date": base_dt.isoformat(),
            "sr_intervals_days": list(DEFAULT_SR_INTERVALS_DAYS),
            "ets_part_shares": dict(DEFAULT_ETS_PART_SHARES),
            "source_csv": str(Path(csv_path).resolve()),
            "source_stats": str(Path(stats_path).resolve()),
        },
        "part_metrics": part_metrics,
        "items": items,
    }
    save_error_log(data, out_path)
    return data


def log_attempt(
    data: dict[str, Any],
    item_id: str,
    result: str,
    log_date: str | None = None,
    part: str | None = None,
    dang_cau: str | None = None,
    de_bai: str | None = None,
    chosen: str | None = None,
    answer: str | None = None,
    cause: str | None = None,
    sister: bool = False,
) -> dict[str, Any]:
    """Record a review or new practice result and apply SR escalation/graduation rules."""
    result_norm = result.strip().lower()
    if result_norm not in {"correct", "wrong"}:
        raise ValueError(f"Invalid result '{result}'; expected 'correct' or 'wrong'")

    clean_id = item_id.strip()
    if not clean_id:
        raise ValueError("Item ID cannot be empty")

    dt = parse_iso_date(log_date) if log_date else date.today()
    dt_str = dt.isoformat()

    intervals: list[int] = data.get("meta", {}).get("sr_intervals_days", DEFAULT_SR_INTERVALS_DAYS)
    items: dict[str, dict[str, Any]] = data["items"]
    part_metrics: dict[str, dict[str, Any]] = data["part_metrics"]

    if clean_id not in items:
        if result_norm == "wrong":
            if not part:
                raise ValueError(
                    f"New mistake item '{clean_id}' requires --part ('Part 1'..'Part 7')"
                )
            norm_part = normalize_part(part)
            next_date = (dt + timedelta(days=intervals[0])).isoformat()
            new_item: dict[str, Any] = {
                "id": clean_id,
                "part": norm_part,
                "dang_cau": (dang_cau or "Chưa phân loại").strip(),
                "de_bai": (de_bai or "").strip(),
                "toi_chon": (chosen or "").strip(),
                "dap_an_dung": (answer or "").strip(),
                "nguyen_nhan_sai": (cause or "").strip(),
                "giai_doan": "Live Practice",
                "de_thi": "",
                "cau_so": "",
                "source_ids": [clean_id],
                "active": True,
                "graduated": False,
                "mistake_count": 1,
                "streak_correct": 0,
                "sr_stage_index": 0,
                "next_review_date": next_date,
                "priority_tier": compute_priority_tier(1),
                "repetition_weight": compute_repetition_weight(1),
                "needs_sister_question": False,
                "history": [
                    {
                        "date": dt_str,
                        "result": "wrong",
                        "chosen": (chosen or "").strip(),
                    }
                ],
            }
            items[clean_id] = new_item
            part_metrics[norm_part]["live_logged_wrong"] += 1
            return {
                "action": "created",
                "item": new_item,
                "part_updated": norm_part,
            }
        else:
            # First-try correct on a non-mistake practice question: update Part live stats if --part given
            if not part:
                raise KeyError(
                    f"Item ID '{clean_id}' not found in error log. "
                    "Pass --part to record a first-try correct practice answer, or verify the ID."
                )
            norm_part = normalize_part(part)
            part_metrics[norm_part]["live_logged_correct"] += 1
            return {
                "action": "live_correct_only",
                "item": None,
                "part_updated": norm_part,
            }

    # Existing item update
    item = items[clean_id]
    if part:
        item["part"] = normalize_part(part)
    if dang_cau is not None:
        item["dang_cau"] = dang_cau.strip()
    if de_bai is not None:
        item["de_bai"] = de_bai.strip()
    if answer is not None:
        item["dap_an_dung"] = answer.strip()
    if cause is not None:
        item["nguyen_nhan_sai"] = cause.strip()

    item_part = normalize_part(item["part"])

    if result_norm == "wrong":
        if chosen is not None:
            item["toi_chon"] = chosen.strip()
        item["mistake_count"] = int(item["mistake_count"]) + 1
        item["streak_correct"] = 0
        item["sr_stage_index"] = 0
        item["graduated"] = False
        item["active"] = True
        item["next_review_date"] = (dt + timedelta(days=intervals[0])).isoformat()
        item["priority_tier"] = compute_priority_tier(item["mistake_count"])
        item["repetition_weight"] = compute_repetition_weight(item["mistake_count"])
        item["needs_sister_question"] = item["mistake_count"] >= 2
        item["history"].append(
            {
                "date": dt_str,
                "result": "wrong",
                "chosen": (chosen or "").strip(),
            }
        )
        part_metrics[item_part]["live_logged_wrong"] += 1
        return {
            "action": "escalated_wrong",
            "item": item,
            "part_updated": item_part,
        }

    # result_norm == "correct"
    item["streak_correct"] = int(item["streak_correct"]) + 1
    if sister:
        item["needs_sister_question"] = False

    cur_stage = int(item["sr_stage_index"])
    next_stage = min(cur_stage + 1, len(intervals))
    blocked_for_sister = (
        next_stage >= len(intervals) and bool(item.get("needs_sister_question", False))
    )

    if blocked_for_sister:
        # Hold at final review stage (stage 3) until sister question is passed
        item["sr_stage_index"] = len(intervals) - 1
        item["active"] = True
        item["graduated"] = False
        item["next_review_date"] = (dt + timedelta(days=intervals[0])).isoformat()
        action = "awaiting_sister_question"
    elif next_stage >= len(intervals):
        item["sr_stage_index"] = next_stage
        item["graduated"] = True
        item["next_review_date"] = None
        item["needs_sister_question"] = False
        action = "graduated"
    else:
        item["sr_stage_index"] = next_stage
        item["active"] = True
        item["graduated"] = False
        item["next_review_date"] = (dt + timedelta(days=intervals[next_stage])).isoformat()
        action = "advanced_correct"

    history_entry: dict[str, Any] = {
        "date": dt_str,
        "result": "correct",
        "chosen": (chosen or "").strip(),
    }
    if sister:
        history_entry["is_sister"] = True
    item["history"].append(history_entry)
    part_metrics[item_part]["live_logged_correct"] += 1
    return {
        "action": action,
        "item": item,
        "part_updated": item_part,
    }


def get_due_items(
    data: dict[str, Any],
    as_of_date: str | None = None,
    limit: int = 10,
    part_filter: str | None = None,
) -> dict[str, Any]:
    """Return active non-graduated items with next_review_date <= as_of_date."""
    target_dt = parse_iso_date(as_of_date) if as_of_date else date.today()
    norm_part = normalize_part(part_filter) if part_filter else None

    candidates: list[dict[str, Any]] = []
    for item in data["items"].values():
        if not item.get("active", False):
            continue
        if item.get("graduated", False):
            continue
        next_rev = item.get("next_review_date")
        if not next_rev:
            continue
        if norm_part and item.get("part") != norm_part:
            continue
        rev_dt = parse_iso_date(next_rev)
        if rev_dt <= target_dt:
            overdue_days = (target_dt - rev_dt).days
            enriched = dict(item)
            enriched["overdue_days"] = overdue_days
            enriched["sister_flag"] = (
                "[CẦN CÂU BIẾN THỂ]" if item.get("needs_sister_question", False) else ""
            )
            candidates.append(enriched)

    candidates.sort(
        key=lambda it: (
            -float(it["repetition_weight"]),
            -int(it["overdue_days"]),
            -int(it["mistake_count"]),
            str(it["id"]),
        )
    )

    total_due = len(candidates)
    selected = candidates[:limit] if limit and limit > 0 else candidates

    return {
        "date": target_dt.isoformat(),
        "part_filter": norm_part,
        "total_due": total_due,
        "returned": len(selected),
        "items": selected,
    }


def enforce_floor_waterfill(
    raw_weights: dict[str, float],
    floor: float = MIN_PART_WEIGHT_FLOOR,
) -> dict[str, float]:
    """Normalize weights onto simplex with exact >= floor constraint via iterative water-filling."""
    n = len(raw_weights)
    if n == 0:
        return {}
    if floor < 0.0 or floor * n > 1.0 + 1e-12:
        raise ValueError(f"Infeasible floor {floor} for {n} parts")

    non_neg = {k: max(0.0, float(v)) for k, v in raw_weights.items()}
    total = sum(non_neg.values())
    if total <= 0.0:
        weights = {k: 1.0 / n for k in non_neg}
    else:
        weights = {k: v / total for k, v in non_neg.items()}

    locked: set[str] = set()
    while True:
        below = [k for k, v in weights.items() if k not in locked and v < floor - 1e-15]
        if not below:
            break
        for k in below:
            locked.add(k)
            weights[k] = floor
        remaining_budget = 1.0 - floor * len(locked)
        unlocked = [k for k in weights if k not in locked]
        if not unlocked:
            break
        unlocked_sum = sum(non_neg[k] for k in unlocked)
        if unlocked_sum <= 0.0:
            share = remaining_budget / len(unlocked)
            for k in unlocked:
                weights[k] = share
        else:
            scale = remaining_budget / unlocked_sum
            for k in unlocked:
                weights[k] = non_neg[k] * scale

    return weights


def _allocate_integer_minutes(weights: dict[str, float], weekly_minutes: float) -> dict[str, int]:
    """Allocate integer weekly minutes summing exactly to round(weekly_minutes) via largest remainder."""
    total_int = int(round(weekly_minutes))
    exact = {k: v * total_int for k, v in weights.items()}
    floored = {k: int(exact[k]) for k in weights}
    remainder = total_int - sum(floored.values())
    ranked = sorted(weights.keys(), key=lambda k: (-(exact[k] - floored[k]), k))
    for k in ranked[:remainder]:
        floored[k] += 1
    return floored


def _classify_part_role(
    is_under_sampled: bool,
    effective_error_rate: float,
    pacing_ratio: float | None,
    repeat_item_count: int,
) -> str:
    if is_under_sampled:
        return "Chẩn đoán & Duy trì"
    if effective_error_rate >= 0.25 or (repeat_item_count > 0 and effective_error_rate >= 0.20):
        return "Ưu tiên vá lỗi"
    if pacing_ratio is not None and pacing_ratio > 1.5:
        return "Tăng tốc & Bấm giờ"
    return "Chẩn đoán & Duy trì"


def compute_part_weights(
    data: dict[str, Any],
    weekly_minutes: float = 270.0,
) -> dict[str, Any]:
    """Compute the 4-factor dynamic Cross-Part Weighting Model across Parts 1-7."""
    if weekly_minutes <= 0:
        raise ValueError("weekly_minutes must be > 0")

    part_metrics: dict[str, dict[str, Any]] = data["part_metrics"]
    ets_shares_cfg: dict[str, float] = data.get("meta", {}).get(
        "ets_part_shares", DEFAULT_ETS_PART_SHARES
    )
    items: dict[str, dict[str, Any]] = data["items"]

    # Aggregate active non-graduated repeated-mistake penalties per Part
    repeat_counts: dict[str, int] = {p: 0 for p in PARTS_ORDER}
    repeat_penalties: dict[str, float] = {p: 0.0 for p in PARTS_ORDER}
    for item in items.values():
        if not item.get("active", False) or item.get("graduated", False):
            continue
        p = item.get("part")
        if p in repeat_penalties and int(item.get("mistake_count", 1)) >= 2:
            repeat_counts[p] += 1
            excess_w = max(0.0, float(item.get("repetition_weight", 1.0)) - 1.0)
            repeat_penalties[p] += REPEAT_PENALTY_PER_EXCESS_WEIGHT * excess_w

    raw_error: dict[str, float] = {}
    raw_ets: dict[str, float] = {}
    raw_pacing: dict[str, float] = {}
    details_meta: dict[str, dict[str, Any]] = {}

    for part in PARTS_ORDER:
        pm = part_metrics.get(part, {})
        base_ans = int(pm.get("answered", 0) or 0)
        base_wrg = int(pm.get("wrong", 0) or 0)
        live_cor = int(pm.get("live_logged_correct", 0) or 0)
        live_wrg = int(pm.get("live_logged_wrong", 0) or 0)

        total_ans = base_ans + live_cor + live_wrg
        total_wrg = base_wrg + live_wrg
        observed_rate = (total_wrg / total_ans) if total_ans > 0 else 0.0
        is_under_sampled = total_ans < MIN_SAMPLE_SIZE

        # Under-sampled parts (< 10 answered) get conservative diagnostic prior 0.25 instead of 0.0
        effective_err = max(observed_rate, DIAGNOSTIC_ERROR_PRIOR) if is_under_sampled else observed_rate
        capped_repeat_pen = min(repeat_penalties[part], REPEAT_PENALTY_CAP)
        raw_error[part] = effective_err + capped_repeat_pen

        raw_ets[part] = float(ets_shares_cfg.get(part, DEFAULT_ETS_PART_SHARES[part]))

        actual_sec = pm.get("single_part_sec_per_q")
        target_sec = float(pm.get("ets_target_sec_per_q", DEFAULT_ETS_TARGET_SEC_PER_Q[part]))
        if actual_sec is not None and target_sec > 0:
            pacing_ratio: float | None = float(actual_sec) / target_sec
            gap = min(PACING_GAP_CAP, max(0.0, pacing_ratio - 1.0))
        else:
            pacing_ratio = None
            gap = 0.0
        raw_pacing[part] = gap

        details_meta[part] = {
            "total_answered": total_ans,
            "total_wrong": total_wrg,
            "observed_error_rate": observed_rate,
            "effective_error_rate": effective_err,
            "sample_insufficient": is_under_sampled,
            "repeat_items_active": repeat_counts[part],
            "repeat_penalty": capped_repeat_pen,
            "single_part_sec_per_q": actual_sec,
            "ets_target_sec_per_q": target_sec,
            "pacing_ratio": pacing_ratio,
        }

    # Normalize each of the 4 factors to sum to 1.0 across all 7 Parts
    n_parts = len(PARTS_ORDER)
    err_sum = sum(raw_error.values())
    f_error = {
        p: (raw_error[p] / err_sum if err_sum > 0 else 1.0 / n_parts) for p in PARTS_ORDER
    }

    ets_sum = sum(raw_ets.values())
    f_ets = {
        p: (raw_ets[p] / ets_sum if ets_sum > 0 else 1.0 / n_parts) for p in PARTS_ORDER
    }

    pace_sum = sum(raw_pacing.values())
    f_pacing = {
        p: (raw_pacing[p] / pace_sum if pace_sum > 0 else 1.0 / n_parts) for p in PARTS_ORDER
    }

    f_growth = {p: 1.0 / n_parts for p in PARTS_ORDER}

    raw_combined = {
        p: (
            FACTOR_WEIGHT_ERROR * f_error[p]
            + FACTOR_WEIGHT_ETS * f_ets[p]
            + FACTOR_WEIGHT_PACING * f_pacing[p]
            + FACTOR_WEIGHT_GROWTH * f_growth[p]
        )
        for p in PARTS_ORDER
    }

    final_weights = enforce_floor_waterfill(raw_combined, floor=MIN_PART_WEIGHT_FLOOR)
    int_minutes = _allocate_integer_minutes(final_weights, weekly_minutes)

    rows: list[dict[str, Any]] = []
    for part in PARTS_ORDER:
        dm = details_meta[part]
        w = final_weights[part]
        role = _classify_part_role(
            is_under_sampled=dm["sample_insufficient"],
            effective_error_rate=dm["effective_error_rate"],
            pacing_ratio=dm["pacing_ratio"],
            repeat_item_count=dm["repeat_items_active"],
        )
        rows.append(
            {
                "part": part,
                "error_severity_factor": round(f_error[part], 6),
                "ets_exam_share_factor": round(f_ets[part], 6),
                "pacing_gap_factor": round(f_pacing[part], 6),
                "growth_maintenance_factor": round(f_growth[part], 6),
                "raw_combined_weight": round(raw_combined[part], 6),
                "weight": w,
                "weight_pct": round(w * 100.0, 2),
                "floor_applied": raw_combined[part] < MIN_PART_WEIGHT_FLOOR - 1e-12,
                "weekly_minutes": round(w * weekly_minutes, 1),
                "weekly_minutes_rounded": int_minutes[part],
                "role": role,
                "diagnostics": {
                    "total_answered": dm["total_answered"],
                    "total_wrong": dm["total_wrong"],
                    "observed_error_rate": round(dm["observed_error_rate"], 4),
                    "effective_error_rate": round(dm["effective_error_rate"], 4),
                    "sample_insufficient": dm["sample_insufficient"],
                    "repeat_items_active": dm["repeat_items_active"],
                    "repeat_penalty": round(dm["repeat_penalty"], 4),
                    "single_part_sec_per_q": dm["single_part_sec_per_q"],
                    "ets_target_sec_per_q": dm["ets_target_sec_per_q"],
                    "pacing_ratio": (
                        round(dm["pacing_ratio"], 2) if dm["pacing_ratio"] is not None else None
                    ),
                },
            }
        )

    return {
        "weekly_minutes": weekly_minutes,
        "factor_weights": {
            "error_severity": FACTOR_WEIGHT_ERROR,
            "ets_exam_share": FACTOR_WEIGHT_ETS,
            "pacing_gap": FACTOR_WEIGHT_PACING,
            "growth_maintenance": FACTOR_WEIGHT_GROWTH,
        },
        "floor": MIN_PART_WEIGHT_FLOOR,
        "total_weight": sum(final_weights.values()),
        "total_weight_pct": round(sum(final_weights.values()) * 100.0, 6),
        "parts": rows,
    }


def compute_summary(
    data: dict[str, Any],
    as_of_date: str | None = None,
) -> dict[str, Any]:
    """Compute a quick dashboard summary of error_log.json."""
    target_dt = parse_iso_date(as_of_date) if as_of_date else date.today()
    items = data["items"]
    part_metrics = data["part_metrics"]

    active_open = 0
    graduated = 0
    archived = 0
    due_today = 0

    tiers_all = {"★": 0, "★★": 0, "★★★": 0}
    tiers_active = {"★": 0, "★★": 0, "★★★": 0}
    stages_active = {0: 0, 1: 0, 2: 0, 3: 0}

    sister_active_ids: list[str] = []
    sister_archived_ids: list[str] = []
    by_part: dict[str, dict[str, int]] = {
        p: {
            "active_open": 0,
            "graduated": 0,
            "archived": 0,
            "needs_sister_active": 0,
            "live_logged_correct": int(part_metrics.get(p, {}).get("live_logged_correct", 0)),
            "live_logged_wrong": int(part_metrics.get(p, {}).get("live_logged_wrong", 0)),
        }
        for p in PARTS_ORDER
    }

    for item in items.values():
        tier = item.get("priority_tier", compute_priority_tier(int(item.get("mistake_count", 1))))
        tiers_all[tier] = tiers_all.get(tier, 0) + 1
        p = item.get("part")

        if item.get("graduated", False):
            graduated += 1
            if p in by_part:
                by_part[p]["graduated"] += 1
        elif item.get("active", False):
            active_open += 1
            tiers_active[tier] = tiers_active.get(tier, 0) + 1
            stage = int(item.get("sr_stage_index", 0))
            stages_active[stage] = stages_active.get(stage, 0) + 1
            if p in by_part:
                by_part[p]["active_open"] += 1
            if item.get("needs_sister_question", False):
                sister_active_ids.append(item["id"])
                if p in by_part:
                    by_part[p]["needs_sister_active"] += 1
            nrd = item.get("next_review_date")
            if nrd and parse_iso_date(nrd) <= target_dt:
                due_today += 1
        else:
            archived += 1
            if p in by_part:
                by_part[p]["archived"] += 1
            if item.get("needs_sister_question", False):
                sister_archived_ids.append(item["id"])

    sister_active_ids.sort()
    sister_archived_ids.sort()

    return {
        "as_of_date": target_dt.isoformat(),
        "base_date": data.get("meta", {}).get("base_date"),
        "total_items": len(items),
        "active_open": active_open,
        "graduated": graduated,
        "archived": archived,
        "due_as_of_date": due_today,
        "priority_tiers_active": tiers_active,
        "priority_tiers_all": tiers_all,
        "sr_stages_active": {
            "stage_0_1d": stages_active.get(0, 0),
            "stage_1_3d": stages_active.get(1, 0),
            "stage_2_7d": stages_active.get(2, 0),
            "stage_3_14d": stages_active.get(3, 0),
        },
        "needs_sister_question_active_count": len(sister_active_ids),
        "needs_sister_question_active_ids": sister_active_ids,
        "needs_sister_question_archived_count": len(sister_archived_ids),
        "needs_sister_question_archived_ids": sister_archived_ids,
        "by_part": by_part,
    }


# ---------------------------------------------------------------------------
# Human-readable CLI formatters
# ---------------------------------------------------------------------------

def _truncate(text: str, max_len: int = 88) -> str:
    clean = " ".join((text or "").split())
    if len(clean) <= max_len:
        return clean
    return clean[: max_len - 1].rstrip() + "…"


def format_due_table(result: dict[str, Any]) -> str:
    lines: list[str] = []
    part_note = f" | Lọc: {result['part_filter']}" if result["part_filter"] else ""
    lines.append(
        f"=== HÀNG ĐỢI ÔN TẬP SR (Ngày {result['date']}{part_note}) — "
        f"Hiển thị {result['returned']}/{result['total_due']} câu đến hạn ==="
    )
    if not result["items"]:
        lines.append("Không có câu nào đến hạn ôn tập.")
        return "\n".join(lines)

    for idx, it in enumerate(result["items"], start=1):
        tier = it["priority_tier"]
        highlight = ""
        if tier == "★★★":
            highlight = " [KHẨN CẤP ★★★]"
        elif tier == "★★":
            highlight = " [ƯU TIÊN CAO ★★]"
        sister = f" {it['sister_flag']}" if it["sister_flag"] else ""
        lines.append(
            f"{idx:2d}. [{it['id']}] {it['part']} | {tier} (w={it['repetition_weight']:.1f}, "
            f"sai={it['mistake_count']} lần, mốc SR={it['sr_stage_index']}) | "
            f"Hạn: {it['next_review_date']} (trễ {it['overdue_days']}d){highlight}{sister}"
        )
        lines.append(
            f"    Dạng: {it['dang_cau']} | Nguyên nhân: {it['nguyen_nhan_sai']} | "
            f"Chọn: {it['toi_chon'] or '-'} -> Đúng: {it['dap_an_dung'] or '-'}"
        )
        if it.get("de_bai"):
            lines.append(f"    Đề: {_truncate(it['de_bai'], 100)}")
    return "\n".join(lines)


def format_weights_table(result: dict[str, Any]) -> str:
    lines: list[str] = []
    lines.append(
        f"=== TRỌNG SỐ PHÂN BỔ ĐỘNG 7 PART (Mô hình 4 nhân tố: "
        f"Lỗi 40% + Tỉ trọng ETS 25% + Chênh tốc độ 20% + Duy trì 15% | Sàn >= 5.0%) ==="
    )
    lines.append(f"Quỹ thời gian tuần: {result['weekly_minutes']:.0f} phút")
    header = (
        f"{'Part':<7} {'F_Lỗi':>7} {'F_ETS':>7} {'F_TốcĐộ':>8} {'F_DuyTrì':>9} "
        f"{'Trọng số':>9} {'Phút/tuần':>12}  {'Vai trò khuyến nghị'}"
    )
    sep = "-" * 104
    lines.append(sep)
    lines.append(header)
    lines.append(sep)
    for row in result["parts"]:
        floor_tag = "*" if row["floor_applied"] else " "
        diag = row["diagnostics"]
        sample_tag = " [mẫu<10, prior 0.25]" if diag["sample_insufficient"] else ""
        pace_tag = f" ({diag['pacing_ratio']:.1f}x)" if diag["pacing_ratio"] is not None else ""
        lines.append(
            f"{row['part']:<7} "
            f"{row['error_severity_factor']*100:6.2f}% "
            f"{row['ets_exam_share_factor']*100:6.2f}% "
            f"{row['pacing_gap_factor']*100:7.2f}% "
            f"{row['growth_maintenance_factor']*100:8.2f}% "
            f"{row['weight_pct']:7.2f}%{floor_tag} "
            f"{row['weekly_minutes']:6.1f}p ({row['weekly_minutes_rounded']:2d}p)  "
            f"{row['role']}{pace_tag}{sample_tag}"
        )
    lines.append(sep)
    total_int = sum(r["weekly_minutes_rounded"] for r in result["parts"])
    lines.append(
        f"{'TỔNG':<7} {'100.00%':>7} {'100.00%':>7} {'100.00%':>8} {'100.00%':>9} "
        f"{result['total_weight_pct']:7.2f}%  "
        f"{result['weekly_minutes']:6.1f}p ({total_int:2d}p)"
    )
    return "\n".join(lines)


def format_summary_dashboard(summary: dict[str, Any]) -> str:
    lines: list[str] = []
    lines.append(
        f"=== TỔNG QUAN KHO LỖI TOEIC SR (Ngày {summary['as_of_date']} | Base: {summary['base_date']}) ==="
    )
    lines.append(
        f"Tổng câu theo dõi: {summary['total_items']} | "
        f"Đang ôn (active): {summary['active_open']} | "
        f"Đã tốt nghiệp (graduated): {summary['graduated']} | "
        f"Lưu trữ cũ (archived): {summary['archived']}"
    )
    lines.append(f"Đến hạn ôn tính đến {summary['as_of_date']}: {summary['due_as_of_date']} câu")
    ta = summary["priority_tiers_active"]
    tall = summary["priority_tiers_all"]
    lines.append(
        f"Phân tầng ưu tiên (Đang ôn): ★ = {ta['★']} | ★★ = {ta['★★']} | ★★★ = {ta['★★★']}"
    )
    lines.append(
        f"Phân tầng ưu tiên (Toàn bộ gồm lưu trữ): ★ = {tall['★']} | ★★ = {tall['★★']} | ★★★ = {tall['★★★']}"
    )
    st = summary["sr_stages_active"]
    lines.append(
        f"Tiến độ SR (Đang ôn): Mốc 0 (1d)={st['stage_0_1d']} | "
        f"Mốc 1 (3d)={st['stage_1_3d']} | Mốc 2 (7d)={st['stage_2_7d']} | Mốc 3 (14d)={st['stage_3_14d']}"
    )
    lines.append(
        f"Cần câu biến thể [CẦN CÂU BIẾN THỂ]: "
        f"Đang ôn = {summary['needs_sister_question_active_count']} "
        f"(Lưu trữ 2024-2025 sai lặp = {summary['needs_sister_question_archived_count']})"
    )
    if summary["needs_sister_question_active_ids"]:
        lines.append("  -> ID đang ôn cần biến thể: " + ", ".join(summary["needs_sister_question_active_ids"]))
    lines.append("")
    lines.append(f"{'Part':<8} {'Đang ôn':>8} {'Tốt nghiệp':>11} {'Lưu trữ':>8} {'Biến thể':>9} {'Live Đúng':>10} {'Live Sai':>9}")
    lines.append("-" * 69)
    for part in PARTS_ORDER:
        bp = summary["by_part"][part]
        lines.append(
            f"{part:<8} {bp['active_open']:>8} {bp['graduated']:>11} {bp['archived']:>8} "
            f"{bp['needs_sister_active']:>9} {bp['live_logged_correct']:>10} {bp['live_logged_wrong']:>9}"
        )
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# CLI entrypoint
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="sr_engine.py",
        description="TOEIC Spaced Repetition & Dynamic Cross-Part Weighting Engine",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # init
    p_init = sub.add_parser("init", help="Bootstrap error_log.json from CSV and stats_report.json")
    p_init.add_argument("--csv", required=True, help="Path to normalized_errors.csv")
    p_init.add_argument("--stats", required=True, help="Path to stats_report.json")
    p_init.add_argument("--out", required=True, help="Output path for error_log.json")
    p_init.add_argument(
        "--base-date",
        default=DEFAULT_BASE_DATE,
        help=f"Base start date YYYY-MM-DD for staggering Days 1-7 (default: {DEFAULT_BASE_DATE})",
    )

    # log
    p_log = sub.add_parser("log", help="Log a review or new practice result")
    p_log.add_argument("--log", required=True, dest="log_path", help="Path to error_log.json")
    p_log.add_argument("--id", required=True, dest="item_id", help="Question/item ID")
    p_log.add_argument(
        "--result",
        required=True,
        choices=["correct", "wrong"],
        help="Attempt outcome: correct or wrong",
    )
    p_log.add_argument("--date", dest="log_date", default=None, help="Date YYYY-MM-DD (default: today)")
    p_log.add_argument("--part", default=None, help="TOEIC Part ('Part 1'..'Part 7')")
    p_log.add_argument("--dang-cau", default=None, help="Question subtype (dang_cau)")
    p_log.add_argument("--de-bai", default=None, help="Question text (de_bai)")
    p_log.add_argument("--chosen", default=None, help="Option chosen by learner")
    p_log.add_argument("--answer", default=None, help="Correct answer key")
    p_log.add_argument("--cause", default=None, help="Mistake root cause (nguyen_nhan_sai)")
    p_log.add_argument(
        "--sister",
        action="store_true",
        help="Mark this attempt as a sister question (clears needs_sister_question when --result correct)",
    )
    p_log.add_argument("--json", action="store_true", dest="as_json", help="Output JSON")

    # due
    p_due = sub.add_parser("due", help="List active non-graduated items due on or before date")
    p_due.add_argument("--log", required=True, dest="log_path", help="Path to error_log.json")
    p_due.add_argument("--date", dest="as_of_date", default=None, help="Date YYYY-MM-DD (default: today)")
    p_due.add_argument("--limit", type=int, default=10, help="Max items to return (0 = all, default: 10)")
    p_due.add_argument("--part", default=None, help="Filter by Part (e.g. 'Part 5')")
    p_due.add_argument("--json", action="store_true", dest="as_json", help="Output JSON")

    # weights
    p_weights = sub.add_parser("weights", help="Compute 4-factor dynamic cross-part weights")
    p_weights.add_argument("--log", required=True, dest="log_path", help="Path to error_log.json")
    p_weights.add_argument(
        "--weekly-minutes",
        type=float,
        default=270.0,
        help="Weekly study budget in minutes (default: 270)",
    )
    p_weights.add_argument("--json", action="store_true", dest="as_json", help="Output JSON")

    # summary
    p_summary = sub.add_parser("summary", help="Show dashboard summary of error_log.json")
    p_summary.add_argument("--log", required=True, dest="log_path", help="Path to error_log.json")
    p_summary.add_argument("--date", dest="as_of_date", default=None, help="As-of date YYYY-MM-DD")
    p_summary.add_argument("--json", action="store_true", dest="as_json", help="Output JSON")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.command == "init":
            data = init_error_log(
                csv_path=args.csv,
                stats_path=args.stats,
                out_path=args.out,
                base_date=args.base_date,
            )
            active_cnt = sum(1 for it in data["items"].values() if it["active"])
            archived_cnt = sum(1 for it in data["items"].values() if not it["active"])
            repeat_cnt = sum(1 for it in data["items"].values() if it["mistake_count"] >= 2)
            print(
                f"Initialized {args.out}: {len(data['items'])} unique items "
                f"({active_cnt} active 2026 staggered across 7 days from {args.base_date}, "
                f"{archived_cnt} archived 2024-2025, {repeat_cnt} repeated mistakes detected)."
            )
            return 0

        if args.command == "log":
            data = load_error_log(args.log_path)
            outcome = log_attempt(
                data=data,
                item_id=args.item_id,
                result=args.result,
                log_date=args.log_date,
                part=args.part,
                dang_cau=args.dang_cau,
                de_bai=args.de_bai,
                chosen=args.chosen,
                answer=args.answer,
                cause=args.cause,
                sister=args.sister,
            )
            save_error_log(data, args.log_path)
            if args.as_json:
                print(json.dumps(outcome, indent=2, ensure_ascii=False))
            else:
                it = outcome["item"]
                if it is None:
                    print(
                        f"Logged first-try correct for {outcome['part_updated']} "
                        f"(ID: {args.item_id}, not added to mistake queue)."
                    )
                else:
                    sister = " [CẦN CÂU BIẾN THỂ]" if it["needs_sister_question"] else ""
                    status = (
                        "GRADUATED"
                        if it["graduated"]
                        else f"stage={it['sr_stage_index']}, next={it['next_review_date']}"
                    )
                    print(
                        f"[{outcome['action']}] {it['id']} ({it['part']}) -> "
                        f"{it['priority_tier']} (w={it['repetition_weight']:.1f}, "
                        f"mistakes={it['mistake_count']}, streak={it['streak_correct']}, {status}){sister}"
                    )
            return 0

        if args.command == "due":
            data = load_error_log(args.log_path)
            res = get_due_items(
                data=data,
                as_of_date=args.as_of_date,
                limit=args.limit,
                part_filter=args.part,
            )
            if args.as_json:
                print(json.dumps(res, indent=2, ensure_ascii=False))
            else:
                print(format_due_table(res))
            return 0

        if args.command == "weights":
            data = load_error_log(args.log_path)
            res = compute_part_weights(data=data, weekly_minutes=args.weekly_minutes)
            if args.as_json:
                print(json.dumps(res, indent=2, ensure_ascii=False))
            else:
                print(format_weights_table(res))
            return 0

        if args.command == "summary":
            data = load_error_log(args.log_path)
            res = compute_summary(data=data, as_of_date=args.as_of_date)
            if args.as_json:
                print(json.dumps(res, indent=2, ensure_ascii=False))
            else:
                print(format_summary_dashboard(res))
            return 0

    except (ValueError, KeyError, FileNotFoundError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
