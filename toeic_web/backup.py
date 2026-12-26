"""Cross-OS 1-click JSON backup export and validated import (Linux <-> Windows).

Pure Python 3.12 standard library. Bundles all three writable progress files
(`study_history.json`, `error_log.json`, and `vocab_data.json`) into a single
portable JSON snapshot with SHA-256 checksums, host-path sanitization, bounded
JSON nesting validation, dry-run preview, merge/replace modes, and rollback.
"""

from __future__ import annotations

import copy
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import analytics, runtime_paths, sr_bridge

BUNDLE_VERSION = 1
MAX_JSON_DEPTH = 16
MAX_SESSIONS = 2000
MAX_SR_ITEMS = 5000
MAX_VOCAB_WORDS = 10000
MAX_VOCAB_SETS = 500
MAX_PACK_STATUS = 500
_VALID_IMPORT_MODES = frozenset({"merge", "replace"})


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _canonical_sha256(obj: Any) -> str:
    encoded = json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode(
        "utf-8"
    )
    return hashlib.sha256(encoded).hexdigest()


def _check_json_depth(obj: Any, *, max_depth: int = MAX_JSON_DEPTH, _cur: int = 0) -> None:
    if _cur > max_depth:
        raise ValueError(f"Backup JSON exceeds maximum nesting depth ({max_depth})")
    if isinstance(obj, dict):
        for v in obj.values():
            _check_json_depth(v, max_depth=max_depth, _cur=_cur + 1)
    elif isinstance(obj, list):
        for v in obj:
            _check_json_depth(v, max_depth=max_depth, _cur=_cur + 1)


def _sanitize_meta_path(raw: Any) -> str:
    """Strip host-specific directories (e.g. /home/user/... or C:\\Users\\...) to basename."""
    if not isinstance(raw, str) or not raw.strip():
        return ""
    cleaned = raw.strip().replace("\\", "/")
    return cleaned.rsplit("/", 1)[-1]


def _sanitize_error_log(raw: dict[str, Any]) -> dict[str, Any]:
    data = copy.deepcopy(raw)
    meta = data.get("meta")
    if isinstance(meta, dict):
        if "source_csv" in meta:
            meta["source_csv"] = _sanitize_meta_path(meta.get("source_csv"))
        if "source_stats" in meta:
            meta["source_stats"] = _sanitize_meta_path(meta.get("source_stats"))
    return data


def _read_json_if_exists(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    raw = path.read_text(encoding="utf-8")
    if not raw.strip():
        return None
    parsed = json.loads(raw)
    return parsed if isinstance(parsed, dict) else None


def _validate_study_history(obj: Any) -> dict[str, Any]:
    if not isinstance(obj, dict):
        raise ValueError("Field 'study_history' must be a JSON object")
    sessions = obj.get("sessions")
    if not isinstance(sessions, list):
        raise ValueError("study_history.sessions must be a list")
    if len(sessions) > MAX_SESSIONS:
        raise ValueError(f"study_history.sessions exceeds limit ({MAX_SESSIONS})")
    for idx, ses in enumerate(sessions):
        if not isinstance(ses, dict):
            raise ValueError(f"study_history.sessions[{idx}] must be an object")
    pack_status = obj.get("pack_status", {})
    if not isinstance(pack_status, dict):
        raise ValueError("study_history.pack_status must be an object")
    if len(pack_status) > MAX_PACK_STATUS:
        raise ValueError(f"study_history.pack_status exceeds limit ({MAX_PACK_STATUS})")
    clean_ps: dict[str, dict[str, Any]] = {}
    for pid, entry in pack_status.items():
        if not isinstance(pid, str) or not pid.strip() or not isinstance(entry, dict):
            raise ValueError("Invalid entry in study_history.pack_status")
        if not isinstance(entry.get("completed"), bool):
            raise ValueError(f"pack_status['{pid}'].completed must be a boolean")
        clean_ps[pid.strip()] = {
            "completed": entry["completed"],
            "updated_at": str(entry.get("updated_at") or _utc_now_iso()),
        }
    return {
        "version": 1,
        "sessions": copy.deepcopy(sessions),
        "pack_status": clean_ps,
    }


def _validate_error_log(obj: Any) -> dict[str, Any]:
    if not isinstance(obj, dict):
        raise ValueError("Field 'error_log' must be a JSON object")
    items = obj.get("items")
    part_metrics = obj.get("part_metrics")
    if not isinstance(items, dict) or not isinstance(part_metrics, dict):
        raise ValueError("error_log must contain 'items' and 'part_metrics' objects")
    if len(items) > MAX_SR_ITEMS:
        raise ValueError(f"error_log.items exceeds limit ({MAX_SR_ITEMS})")
    for item_id, item in items.items():
        if not isinstance(item_id, str) or not item_id.strip() or not isinstance(item, dict):
            raise ValueError("Invalid item inside error_log.items")
        if "part" in item and item["part"] is not None:
            sr_bridge.normalize_part(str(item["part"]))
    return _sanitize_error_log(obj)


def _validate_vocab_data(obj: Any) -> dict[str, Any]:
    if not isinstance(obj, dict):
        raise ValueError("Field 'vocab_data' must be a JSON object")
    sets_list = obj.get("sets")
    words_list = obj.get("words")
    if not isinstance(sets_list, list) or not isinstance(words_list, list):
        raise ValueError("vocab_data must contain 'sets' and 'words' lists")
    if len(sets_list) > MAX_VOCAB_SETS:
        raise ValueError(f"vocab_data.sets exceeds limit ({MAX_VOCAB_SETS})")
    if len(words_list) > MAX_VOCAB_WORDS:
        raise ValueError(f"vocab_data.words exceeds limit ({MAX_VOCAB_WORDS})")
    return copy.deepcopy(obj)


def _merge_study_history(
    current: dict[str, Any],
    incoming: dict[str, Any],
) -> dict[str, Any]:
    by_sid: dict[str, dict[str, Any]] = {}
    for ses in current.get("sessions", []):
        sid = str(ses.get("session_id") or "")
        if sid:
            by_sid[sid] = copy.deepcopy(ses)
    for ses in incoming.get("sessions", []):
        sid = str(ses.get("session_id") or "")
        if sid and sid not in by_sid:
            by_sid[sid] = copy.deepcopy(ses)

    merged_sessions = sorted(
        by_sid.values(),
        key=lambda s: str(s.get("timestamp") or ""),
    )[-200:]

    merged_ps: dict[str, dict[str, Any]] = copy.deepcopy(current.get("pack_status") or {})
    for pid, inc_entry in (incoming.get("pack_status") or {}).items():
        cur_entry = merged_ps.get(pid)
        if cur_entry is None:
            merged_ps[pid] = copy.deepcopy(inc_entry)
        else:
            inc_ts = str(inc_entry.get("updated_at") or "")
            cur_ts = str(cur_entry.get("updated_at") or "")
            if inc_ts >= cur_ts:
                merged_ps[pid] = copy.deepcopy(inc_entry)

    return {
        "version": 1,
        "sessions": merged_sessions,
        "pack_status": merged_ps,
    }


def _sr_item_rank(item: dict[str, Any]) -> tuple[int, str, int]:
    hist = item.get("history") if isinstance(item.get("history"), list) else []
    last_date = ""
    if hist and isinstance(hist[-1], dict):
        last_date = str(hist[-1].get("date") or "")
    return (len(hist), last_date, int(item.get("mistake_count") or 0))


def _merge_error_log(
    current: dict[str, Any] | None,
    incoming: dict[str, Any],
) -> dict[str, Any]:
    if not current or not isinstance(current.get("items"), dict):
        res = _sanitize_error_log(incoming)
        res.setdefault("meta", {})["updated_at"] = _utc_now_iso()
        return res

    merged = _sanitize_error_log(current)
    merged_items = merged.setdefault("items", {})
    for item_id, inc_item in incoming.get("items", {}).items():
        cur_item = merged_items.get(item_id)
        if cur_item is None or _sr_item_rank(inc_item) >= _sr_item_rank(cur_item):
            merged_items[item_id] = copy.deepcopy(inc_item)

    merged.setdefault("meta", {})["updated_at"] = _utc_now_iso()
    return merged


def _vocab_word_rank(w: dict[str, Any]) -> tuple[int, int, str]:
    srs = w.get("srs") if isinstance(w.get("srs"), dict) else {}
    level = int(srs.get("level") or w.get("level") or 0)
    reviews = int(srs.get("review_count") or w.get("review_count") or 0)
    updated = str(w.get("updated_at") or w.get("last_reviewed_at") or "")
    return (level, reviews, updated)


def _merge_vocab_data(
    current: dict[str, Any] | None,
    incoming: dict[str, Any],
) -> dict[str, Any]:
    if not current or not isinstance(current.get("words"), list):
        return copy.deepcopy(incoming)

    merged = copy.deepcopy(current)

    # Merge sets by id
    sets_by_id: dict[str, dict[str, Any]] = {}
    for s in merged.get("sets", []):
        if isinstance(s, dict) and s.get("id"):
            sets_by_id[str(s["id"])] = s
    for s in incoming.get("sets", []):
        if isinstance(s, dict) and s.get("id") and str(s["id"]) not in sets_by_id:
            sets_by_id[str(s["id"])] = copy.deepcopy(s)
    merged["sets"] = list(sets_by_id.values())

    # Merge words by id or normalized word text
    words_by_key: dict[str, dict[str, Any]] = {}
    for w in merged.get("words", []):
        if not isinstance(w, dict):
            continue
        k = str(w.get("id") or w.get("word") or "").strip().lower()
        if k:
            words_by_key[k] = w
    for w in incoming.get("words", []):
        if not isinstance(w, dict):
            continue
        k = str(w.get("id") or w.get("word") or "").strip().lower()
        if not k:
            continue
        cur_w = words_by_key.get(k)
        if cur_w is None or _vocab_word_rank(w) > _vocab_word_rank(cur_w):
            words_by_key[k] = copy.deepcopy(w)
    merged["words"] = list(words_by_key.values())

    # Union sessions by id
    cur_sessions = merged.get("sessions") if isinstance(merged.get("sessions"), list) else []
    inc_sessions = incoming.get("sessions") if isinstance(incoming.get("sessions"), list) else []
    ses_seen: set[str] = {str(s.get("id")) for s in cur_sessions if isinstance(s, dict) and s.get("id")}
    for s in inc_sessions:
        if isinstance(s, dict):
            sid = str(s.get("id") or "")
            if not sid or sid not in ses_seen:
                cur_sessions.append(copy.deepcopy(s))
                if sid:
                    ses_seen.add(sid)
    merged["sessions"] = cur_sessions[-200:]
    merged["updated_at"] = _utc_now_iso()
    return merged


def _summarize_state(
    history_data: dict[str, Any] | None,
    error_log_data: dict[str, Any] | None,
    vocab_data: dict[str, Any] | None,
) -> dict[str, Any]:
    sessions = (history_data or {}).get("sessions") or []
    comp_map = analytics._compute_pack_completion_from_data(history_data or {})
    completed_packs = sum(1 for v in comp_map.values() if v.get("completed"))
    sr_items = len((error_log_data or {}).get("items") or {})
    vocab_words = len((vocab_data or {}).get("words") or [])
    vocab_sets = len((vocab_data or {}).get("sets") or [])
    return {
        "sessions": len(sessions),
        "completed_packs": completed_packs,
        "sr_items": sr_items,
        "vocab_sets": vocab_sets,
        "vocab_words": vocab_words,
    }


def export_backup(
    *,
    history_path: Path,
    error_log_path: Path,
    vocab_path: Path | None = None,
) -> tuple[dict[str, Any], str]:
    """Export all writable TOEIC Study progress into a portable JSON bundle."""
    with analytics._HISTORY_LOCK, sr_bridge._SR_WRITE_LOCK:
        history_data = analytics.load_history(history_path)
        error_raw = _read_json_if_exists(Path(error_log_path))
        error_data = _sanitize_error_log(error_raw) if error_raw else None
        vocab_data = (
            _read_json_if_exists(Path(vocab_path)) if vocab_path is not None else None
        )

    checksums: dict[str, str] = {
        "study_history": _canonical_sha256(history_data),
    }
    if error_data is not None:
        checksums["error_log"] = _canonical_sha256(error_data)
    if vocab_data is not None:
        checksums["vocab_data"] = _canonical_sha256(vocab_data)

    exported_at = _utc_now_iso()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    filename = f"toeic-study-backup-{stamp}.json"

    bundle: dict[str, Any] = {
        "bundle_version": BUNDLE_VERSION,
        "app": "TOEIC Study",
        "exported_at": exported_at,
        "summary": _summarize_state(history_data, error_data, vocab_data),
        "checksums": checksums,
        "study_history": history_data,
        "error_log": error_data,
        "vocab_data": vocab_data,
    }
    return bundle, filename


def import_backup(
    payload: dict[str, Any],
    *,
    history_path: Path,
    error_log_path: Path,
    vocab_path: Path | None = None,
    mode: str = "merge",
    dry_run: bool = True,
) -> dict[str, Any]:
    """Validate, preview (dry_run), or atomically apply a TOEIC Study JSON backup."""
    if not isinstance(payload, dict):
        raise ValueError("Backup payload must be a JSON object")
    _check_json_depth(payload)

    mode_norm = str(mode or "merge").strip().lower()
    if mode_norm not in _VALID_IMPORT_MODES:
        raise ValueError(f"Invalid mode '{mode}'; expected 'merge' or 'replace'")
    if not isinstance(dry_run, bool):
        raise ValueError("Field 'dry_run' must be a boolean")

    if payload.get("bundle_version") != BUNDLE_VERSION:
        raise ValueError(f"Unsupported bundle_version (expected {BUNDLE_VERSION})")

    raw_checksums = payload.get("checksums")
    if raw_checksums is not None and not isinstance(raw_checksums, dict):
        raise ValueError("Field 'checksums' must be an object or null")

    inc_history: dict[str, Any] | None = None
    inc_error: dict[str, Any] | None = None
    inc_vocab: dict[str, Any] | None = None

    if payload.get("study_history") is not None:
        inc_history = _validate_study_history(payload["study_history"])
        if raw_checksums and "study_history" in raw_checksums:
            if _canonical_sha256(payload["study_history"]) != raw_checksums["study_history"]:
                raise ValueError("Checksum mismatch for 'study_history'")

    if payload.get("error_log") is not None:
        inc_error = _validate_error_log(payload["error_log"])
        if raw_checksums and "error_log" in raw_checksums:
            if _canonical_sha256(payload["error_log"]) != raw_checksums["error_log"]:
                raise ValueError("Checksum mismatch for 'error_log'")

    if payload.get("vocab_data") is not None:
        inc_vocab = _validate_vocab_data(payload["vocab_data"])
        if raw_checksums and "vocab_data" in raw_checksums:
            if _canonical_sha256(payload["vocab_data"]) != raw_checksums["vocab_data"]:
                raise ValueError("Checksum mismatch for 'vocab_data'")

    if inc_history is None and inc_error is None and inc_vocab is None:
        raise ValueError("Backup contains no recognizable data sections")

    h_path = Path(history_path)
    e_path = Path(error_log_path)
    v_path = Path(vocab_path) if vocab_path is not None else None

    with analytics._HISTORY_LOCK, sr_bridge._SR_WRITE_LOCK:
        cur_history = analytics.load_history(h_path)
        cur_error = _read_json_if_exists(e_path)
        cur_vocab = _read_json_if_exists(v_path) if v_path is not None else None

        if mode_norm == "merge":
            next_history = (
                _merge_study_history(cur_history, inc_history)
                if inc_history is not None
                else cur_history
            )
            next_error = (
                _merge_error_log(cur_error, inc_error)
                if inc_error is not None
                else cur_error
            )
            next_vocab = (
                _merge_vocab_data(cur_vocab, inc_vocab)
                if (inc_vocab is not None and v_path is not None)
                else cur_vocab
            )
        else:
            next_history = inc_history if inc_history is not None else cur_history
            next_error = inc_error if inc_error is not None else cur_error
            next_vocab = (
                inc_vocab if (inc_vocab is not None and v_path is not None) else cur_vocab
            )

        current_summary = _summarize_state(cur_history, cur_error, cur_vocab)
        incoming_summary = _summarize_state(inc_history, inc_error, inc_vocab)
        resulting_summary = _summarize_state(next_history, next_error, next_vocab)

        if dry_run:
            return {
                "applied": False,
                "dry_run": True,
                "mode": mode_norm,
                "exported_at": payload.get("exported_at"),
                "current": current_summary,
                "incoming": incoming_summary,
                "resulting": resulting_summary,
            }

        # Write all changed target files with automatic byte-for-byte rollback on failure
        targets: list[tuple[Path, dict[str, Any]]] = []
        if inc_history is not None:
            targets.append((h_path, next_history))
        if inc_error is not None and next_error is not None:
            targets.append((e_path, next_error))
        if inc_vocab is not None and v_path is not None and next_vocab is not None:
            targets.append((v_path, next_vocab))

        originals: list[tuple[Path, bytes | None]] = [
            (p, p.read_bytes() if p.is_file() else None) for p, _ in targets
        ]

        written_paths: list[Path] = []
        try:
            for target_path, obj_to_write in targets:
                runtime_paths.atomic_write_json(target_path, obj_to_write)
                written_paths.append(target_path)
        except Exception:
            # Roll back every written file to exact pre-import bytes
            for orig_path, orig_bytes in originals:
                if orig_path not in written_paths:
                    continue
                try:
                    if orig_bytes is None:
                        if orig_path.exists():
                            orig_path.unlink()
                    else:
                        orig_path.write_bytes(orig_bytes)
                except OSError:
                    pass
            raise

    return {
        "applied": True,
        "dry_run": False,
        "mode": mode_norm,
        "exported_at": payload.get("exported_at"),
        "current": current_summary,
        "incoming": incoming_summary,
        "resulting": resulting_summary,
    }
