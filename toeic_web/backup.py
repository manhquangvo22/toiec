"""Cross-OS 1-click JSON backup export and validated import (Linux <-> Windows).

Pure Python 3.12 standard library. Bundles all three writable progress files
(`study_history.json`, `error_log.json`, and `vocab_data.json`) into a single
portable JSON snapshot with SHA-256 checksums, host-path sanitization, bounded
JSON nesting validation, dry-run preview, merge/replace modes, and rollback.
"""

from __future__ import annotations

import contextlib
import copy
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import analytics, runtime_paths, sr_bridge, vocab

BUNDLE_VERSION = 1
MAX_JSON_DEPTH = 16
MAX_SESSIONS = 2000
MAX_SR_ITEMS = 5000
MAX_VOCAB_WORDS = 10000
MAX_VOCAB_SETS = 500
MAX_VOCAB_TOMBSTONES = 4000
MAX_PACK_STATUS = 500
MAX_QUESTION_HISTORY = 20000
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
    raw_qh = obj.get("question_history")
    if raw_qh is not None:
        if not isinstance(raw_qh, dict):
            raise ValueError("study_history.question_history must be an object")
        if len(raw_qh) > MAX_QUESTION_HISTORY:
            raise ValueError(
                f"study_history.question_history exceeds limit ({MAX_QUESTION_HISTORY})"
            )
        for qid, qentry in raw_qh.items():
            if not isinstance(qid, str) or not qid.strip() or not isinstance(qentry, dict):
                raise ValueError("Invalid entry in study_history.question_history")
    clean_sessions = copy.deepcopy(sessions)
    clean_qh = analytics.merge_question_history_dicts(
        raw_qh if isinstance(raw_qh, dict) else {},
        {},
        clean_sessions,
    )
    return {
        "version": 1,
        "sessions": clean_sessions,
        "pack_status": clean_ps,
        "question_history": clean_qh,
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
    raw_sets = obj.get("sets")
    raw_words = obj.get("words")
    is_dict_schema = isinstance(raw_sets, dict) and isinstance(raw_words, dict)
    is_list_schema = isinstance(raw_sets, list) and isinstance(raw_words, list)
    if not (is_dict_schema or is_list_schema):
        raise ValueError(
            "vocab_data must contain 'sets' and 'words' objects (or legacy lists)"
        )
    if len(raw_sets) > MAX_VOCAB_SETS:
        raise ValueError(f"vocab_data.sets exceeds limit ({MAX_VOCAB_SETS})")
    if len(raw_words) > MAX_VOCAB_WORDS:
        raise ValueError(f"vocab_data.words exceeds limit ({MAX_VOCAB_WORDS})")
    if is_dict_schema:
        for sid, sdata in raw_sets.items():
            if not isinstance(sid, str) or not sid.strip() or not isinstance(sdata, dict):
                raise ValueError("Invalid entry inside vocab_data.sets")
        for wid, wdata in raw_words.items():
            if not isinstance(wid, str) or not wid.strip() or not isinstance(wdata, dict):
                raise ValueError("Invalid entry inside vocab_data.words")
    else:
        for sdata in raw_sets:
            if not isinstance(sdata, dict):
                raise ValueError("Invalid item inside vocab_data.sets")
        for wdata in raw_words:
            if not isinstance(wdata, dict):
                raise ValueError("Invalid item inside vocab_data.words")
    for tomb_field in ("deleted_sets", "deleted_words"):
        raw_tomb = obj.get(tomb_field)
        if raw_tomb is not None:
            if not isinstance(raw_tomb, dict):
                raise ValueError(f"vocab_data.{tomb_field} must be a JSON object")
            if len(raw_tomb) > MAX_VOCAB_TOMBSTONES:
                raise ValueError(f"vocab_data.{tomb_field} exceeds limit ({MAX_VOCAB_TOMBSTONES})")
            for tk, tv in raw_tomb.items():
                if not isinstance(tk, str) or not tk.strip() or not isinstance(tv, str) or not tv.strip():
                    raise ValueError(f"Invalid entry inside vocab_data.{tomb_field}")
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

    merged_qh = analytics.merge_question_history_dicts(
        current.get("question_history"),
        incoming.get("question_history"),
        merged_sessions,
    )

    return {
        "version": 1,
        "sessions": merged_sessions,
        "pack_status": merged_ps,
        "question_history": merged_qh,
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
    inc_clean = _sanitize_error_log(incoming)
    if not current or not isinstance(current.get("items"), dict):
        return inc_clean

    cur_clean = _sanitize_error_log(current)
    merged = copy.deepcopy(cur_clean)
    merged_items = merged.setdefault("items", {})
    for item_id, inc_item in inc_clean.get("items", {}).items():
        cur_item = merged_items.get(item_id)
        if cur_item is None or _sr_item_rank(inc_item) >= _sr_item_rank(cur_item):
            merged_items[item_id] = copy.deepcopy(inc_item)

    if merged.get("items") == inc_clean.get("items") and merged.get("part_metrics") == inc_clean.get("part_metrics"):
        if isinstance(inc_clean.get("meta"), dict):
            merged["meta"] = copy.deepcopy(inc_clean["meta"])
    elif merged.get("items") != cur_clean.get("items"):
        merged.setdefault("meta", {})["updated_at"] = _utc_now_iso()
    return merged


def _vocab_word_rank(w: dict[str, Any]) -> tuple[int, str, str, int, int, int]:
    srs = w.get("srs") if isinstance(w.get("srs"), dict) else {}
    raw_level = w.get("srs_level")
    if raw_level is None:
        raw_level = srs.get("level") if srs.get("level") is not None else w.get("level")
    level = int(raw_level or 0)

    raw_reviews = w.get("total_reviews")
    if raw_reviews is None:
        raw_reviews = (
            srs.get("review_count")
            if srs.get("review_count") is not None
            else w.get("review_count")
        )
    reviews = int(raw_reviews or 0)

    mastered = 1 if w.get("mastered") is True else 0
    correct = int(w.get("correct_reviews") or 0)
    last_rev = str(w.get("last_reviewed_at") or "")
    updated = str(w.get("updated_at") or "")
    return (reviews, last_rev, updated, level, mastered, correct)


def _merge_vocab_sessions(
    cur_sessions: Any,
    inc_sessions: Any,
) -> list[dict[str, Any]]:
    cur_list = cur_sessions if isinstance(cur_sessions, list) else []
    inc_list = inc_sessions if isinstance(inc_sessions, list) else []
    merged: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for s in (*cur_list, *inc_list):
        if not isinstance(s, dict):
            continue
        sid = str(s.get("session_id") or s.get("id") or "").strip()
        if sid:
            if sid in seen_ids:
                continue
            seen_ids.add(sid)
        merged.append(copy.deepcopy(s))
    if any(isinstance(s.get("timestamp"), str) for s in merged):
        merged.sort(key=lambda s: str(s.get("timestamp") or ""))
    return merged[-200:]


def _merge_vocab_profile(
    cur_profile: Any,
    inc_profile: Any,
    *,
    inc_is_newer: bool,
) -> dict[str, Any]:
    cur_p = copy.deepcopy(cur_profile) if isinstance(cur_profile, dict) else {}
    inc_p = copy.deepcopy(inc_profile) if isinstance(inc_profile, dict) else {}
    if not cur_p:
        return inc_p
    if not inc_p:
        return cur_p

    base = copy.deepcopy(inc_p if inc_is_newer else cur_p)
    base["longest_streak_days"] = max(
        int(cur_p.get("longest_streak_days") or 0),
        int(inc_p.get("longest_streak_days") or 0),
    )

    cur_date = str(cur_p.get("last_practice_date") or "")
    inc_date = str(inc_p.get("last_practice_date") or "")
    if inc_date > cur_date:
        base["last_practice_date"] = inc_p.get("last_practice_date")
        base["streak_days"] = int(inc_p.get("streak_days") or 0)
    elif cur_date > inc_date:
        base["last_practice_date"] = cur_p.get("last_practice_date")
        base["streak_days"] = int(cur_p.get("streak_days") or 0)
    else:
        base["last_practice_date"] = inc_p.get("last_practice_date") or cur_p.get("last_practice_date")
        base["streak_days"] = max(
            int(cur_p.get("streak_days") or 0),
            int(inc_p.get("streak_days") or 0),
        )

    cur_dp = cur_p.get("daily_progress") if isinstance(cur_p.get("daily_progress"), dict) else {}
    inc_dp = inc_p.get("daily_progress") if isinstance(inc_p.get("daily_progress"), dict) else {}
    cur_dp_date = str(cur_dp.get("date") or "")
    inc_dp_date = str(inc_dp.get("date") or "")
    if inc_dp_date > cur_dp_date:
        base["daily_progress"] = copy.deepcopy(inc_dp)
    elif cur_dp_date > inc_dp_date:
        base["daily_progress"] = copy.deepcopy(cur_dp)
    elif cur_dp or inc_dp:
        base["daily_progress"] = {
            "date": cur_dp_date or inc_dp_date,
            "reviewed": max(int(cur_dp.get("reviewed") or 0), int(inc_dp.get("reviewed") or 0)),
            "mastered_today": max(
                int(cur_dp.get("mastered_today") or 0),
                int(inc_dp.get("mastered_today") or 0),
            ),
        }
    return base


def _coerce_vocab_to_dict_schema(raw: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(raw)
    if isinstance(out.get("sets"), list):
        sets_dict: dict[str, dict[str, Any]] = {}
        for idx, s in enumerate(out["sets"]):
            if not isinstance(s, dict):
                continue
            sid = str(s.get("id") or f"set_{idx}").strip()
            entry = copy.deepcopy(s)
            entry["id"] = sid
            sets_dict[sid] = entry
        out["sets"] = sets_dict
    if isinstance(out.get("words"), list):
        words_dict: dict[str, dict[str, Any]] = {}
        for idx, w in enumerate(out["words"]):
            if not isinstance(w, dict):
                continue
            wid = str(w.get("id") or f"w_{idx}").strip()
            entry = copy.deepcopy(w)
            entry["id"] = wid
            words_dict[wid] = entry
        out["words"] = words_dict
    return out


def _vocab_word_semantic_key(w: dict[str, Any]) -> tuple[str, str] | None:
    sid = str(w.get("set_id") or "").strip()
    norm = str(w.get("normalized") or w.get("word") or "").strip().lower()
    if sid and norm:
        return (sid, norm)
    return None


def _merge_tombstone_maps(cur_map: Any, inc_map: Any) -> dict[str, str]:
    merged: dict[str, str] = {}
    for src in (cur_map, inc_map):
        if not isinstance(src, dict):
            continue
        for k, v in src.items():
            if not isinstance(k, str) or not k.strip() or not isinstance(v, str) or not v.strip():
                continue
            key = k.strip()
            ts = v.strip()
            if key not in merged or ts > merged[key]:
                merged[key] = ts
    if len(merged) > vocab.MAX_TOMBSTONES:
        merged = dict(sorted(merged.items(), key=lambda kv: (kv[1], kv[0]))[-vocab.MAX_TOMBSTONES :])
    return merged


def _entry_latest_ts(entry: dict[str, Any]) -> str:
    return max(
        str(entry.get("updated_at") or ""),
        str(entry.get("last_reviewed_at") or ""),
        str(entry.get("created_at") or ""),
    )


def _merge_vocab_data_dict(
    current: dict[str, Any],
    incoming: dict[str, Any],
) -> dict[str, Any]:
    cur = _coerce_vocab_to_dict_schema(current)
    inc = _coerce_vocab_to_dict_schema(incoming)
    cur_updated = str(cur.get("updated_at") or "")
    inc_updated = str(inc.get("updated_at") or "")
    inc_is_newer = inc_updated >= cur_updated

    merged_deleted_sets = _merge_tombstone_maps(cur.get("deleted_sets"), inc.get("deleted_sets"))
    merged_deleted_words = _merge_tombstone_maps(cur.get("deleted_words"), inc.get("deleted_words"))

    # Merge sets by set_id (newer updated_at wins)
    merged_sets: dict[str, dict[str, Any]] = {}
    for sid, sdata in (cur.get("sets") or {}).items():
        if isinstance(sid, str) and isinstance(sdata, dict):
            merged_sets[sid] = copy.deepcopy(sdata)
    for sid, inc_s in (inc.get("sets") or {}).items():
        if not isinstance(sid, str) or not isinstance(inc_s, dict):
            continue
        cur_s = merged_sets.get(sid)
        if cur_s is None:
            merged_sets[sid] = copy.deepcopy(inc_s)
        else:
            if str(inc_s.get("updated_at") or "") >= str(cur_s.get("updated_at") or ""):
                merged_sets[sid] = copy.deepcopy(inc_s)

    # Merge words by word_id or (set_id, normalized) preserving newer reviews/edits
    merged_words: dict[str, dict[str, Any]] = {}
    sem_to_wid: dict[tuple[str, str], str] = {}
    for wid, wdata in (cur.get("words") or {}).items():
        if not isinstance(wid, str) or not isinstance(wdata, dict):
            continue
        merged_words[wid] = copy.deepcopy(wdata)
        skey = _vocab_word_semantic_key(wdata)
        if skey is not None:
            sem_to_wid[skey] = wid

    for wid, inc_w in (inc.get("words") or {}).items():
        if not isinstance(wid, str) or not isinstance(inc_w, dict):
            continue
        skey = _vocab_word_semantic_key(inc_w)
        matched_wid: str | None = None
        if wid in merged_words:
            matched_wid = wid
        elif skey is not None and skey in sem_to_wid:
            matched_wid = sem_to_wid[skey]

        if matched_wid is None:
            merged_words[wid] = copy.deepcopy(inc_w)
            if skey is not None:
                sem_to_wid[skey] = wid
        else:
            cur_w = merged_words[matched_wid]
            if _vocab_word_rank(inc_w) >= _vocab_word_rank(cur_w):
                if matched_wid != wid:
                    merged_words.pop(matched_wid, None)
                merged_words[wid] = copy.deepcopy(inc_w)
                if skey is not None:
                    sem_to_wid[skey] = wid

    # Reconcile set deletion tombstones against active sets (newer re-creation/activity wins)
    for sid, del_ts in list(merged_deleted_sets.items()):
        if sid not in merged_sets:
            continue
        latest_set_ts = _entry_latest_ts(merged_sets[sid])
        for wdata in merged_words.values():
            if str(wdata.get("set_id") or "") == sid:
                w_ts = _entry_latest_ts(wdata)
                if w_ts > latest_set_ts:
                    latest_set_ts = w_ts
        if latest_set_ts > del_ts:
            merged_deleted_sets.pop(sid, None)
        else:
            merged_sets.pop(sid, None)

    # Reconcile word deletion tombstones and drop words belonging to deleted sets
    for wid, wdata in list(merged_words.items()):
        sid = str(wdata.get("set_id") or "")
        if sid and sid in merged_deleted_sets and sid not in merged_sets:
            merged_words.pop(wid, None)
            continue
        skey = _vocab_word_semantic_key(wdata)
        sem_key_str = f"{skey[0]}::{skey[1]}" if skey is not None else ""
        del_ts = max(
            merged_deleted_words.get(wid, ""),
            merged_deleted_words.get(sem_key_str, "") if sem_key_str else "",
        )
        if del_ts:
            if _entry_latest_ts(wdata) > del_ts:
                merged_deleted_words.pop(wid, None)
                if sem_key_str:
                    merged_deleted_words.pop(sem_key_str, None)
            else:
                merged_words.pop(wid, None)

    merged_sessions = _merge_vocab_sessions(cur.get("sessions"), inc.get("sessions"))
    merged = copy.deepcopy(cur)
    if "profile" in cur or "profile" in inc:
        merged["profile"] = _merge_vocab_profile(
            cur.get("profile"),
            inc.get("profile"),
            inc_is_newer=inc_is_newer,
        )
    merged["version"] = int(inc.get("version") or cur.get("version") or 1)
    merged["sets"] = merged_sets
    merged["words"] = merged_words
    merged["sessions"] = merged_sessions
    if "deleted_sets" in cur or "deleted_sets" in inc or merged_deleted_sets:
        merged["deleted_sets"] = merged_deleted_sets
    if "deleted_words" in cur or "deleted_words" in inc or merged_deleted_words:
        merged["deleted_words"] = merged_deleted_words

    # Preserve exact updated_at when merged state matches incoming or current so idle re-syncs stay up_to_date
    def _content_tuple(d: dict[str, Any]) -> tuple[Any, ...]:
        return (
            d.get("sets"),
            d.get("words"),
            d.get("profile"),
            d.get("sessions"),
            d.get("deleted_sets") or {},
            d.get("deleted_words") or {},
        )

    if _content_tuple(merged) == _content_tuple(inc) and inc_updated:
        merged["updated_at"] = inc_updated
    elif _content_tuple(merged) == _content_tuple(cur) and cur_updated:
        merged["updated_at"] = cur_updated
    else:
        merged["updated_at"] = _utc_now_iso()
    return merged


def _merge_vocab_data(
    current: dict[str, Any] | None,
    incoming: dict[str, Any],
) -> dict[str, Any]:
    if not current or (
        not isinstance(current.get("words"), (dict, list))
        or not isinstance(current.get("sets"), (dict, list))
    ):
        return copy.deepcopy(incoming)

    if isinstance(current.get("sets"), dict) or isinstance(incoming.get("sets"), dict):
        return _merge_vocab_data_dict(current, incoming)

    # Legacy list-based vocab_data merge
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

    merged["sessions"] = _merge_vocab_sessions(merged.get("sessions"), incoming.get("sessions"))
    if (
        merged.get("sets") == incoming.get("sets")
        and merged.get("words") == incoming.get("words")
        and merged.get("sessions") == incoming.get("sessions")
        and isinstance(incoming.get("updated_at"), str)
    ):
        merged["updated_at"] = incoming["updated_at"]
    elif (
        merged.get("sets") == current.get("sets")
        and merged.get("words") == current.get("words")
        and merged.get("sessions") == current.get("sessions")
        and isinstance(current.get("updated_at"), str)
    ):
        merged["updated_at"] = current["updated_at"]
    else:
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
    done_questions = len((history_data or {}).get("question_history") or {})
    sr_items = len((error_log_data or {}).get("items") or {})
    vocab_words = len((vocab_data or {}).get("words") or [])
    vocab_sets = len((vocab_data or {}).get("sets") or [])
    return {
        "sessions": len(sessions),
        "completed_packs": completed_packs,
        "done_questions": done_questions,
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
    v_path = Path(vocab_path) if vocab_path is not None else None
    vocab_lock = vocab._get_lock(v_path) if v_path is not None else contextlib.nullcontext()
    with analytics._HISTORY_LOCK, sr_bridge._SR_WRITE_LOCK, vocab_lock:
        history_data = analytics.load_history(history_path)
        error_raw = _read_json_if_exists(Path(error_log_path))
        error_data = _sanitize_error_log(error_raw) if error_raw else None
        vocab_data = _read_json_if_exists(v_path) if v_path is not None else None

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

    vocab_lock = vocab._get_lock(v_path) if v_path is not None else contextlib.nullcontext()
    with analytics._HISTORY_LOCK, sr_bridge._SR_WRITE_LOCK, vocab_lock:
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
