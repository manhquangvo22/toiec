"""Read-only ETS original MP3 audio indexing and text script preview for TOEIC Parts 2-4.

Pure Python 3.12 standard library. Strictly read-only on toeic_plan/ files:
- Streams original full-test ETS studio MP3 audio segments from
  ``toeic_plan/ets_audio/*.mp3`` indexed by ``toeic_plan/ets_audio/timestamps.json``.
- Never synthesizes or falls back to AI/browser TTS voice for Listening Parts 1-4.
- Extracts answer-free English dialogue/talk text lines solely for optional pre-grading
  script preview ("Hiện script") in the UI.
"""

from __future__ import annotations

import json
import os
import re
import threading
from pathlib import Path
from typing import Any

from . import parser, runtime_paths

_CACHE_LOCK = threading.Lock()
_ANSWER_TRANSCRIPT_CACHE: dict[Path, tuple[int, int, dict[str, str]]] = {}
_ETS_TIMESTAMPS_CACHE: dict[tuple[Path, ...], tuple[tuple[Any, ...], dict[str, Any]]] = {}
_ETS_TRACK_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,40}$")
_ETS_MIN_CONFIDENCE = 0.50

# Part 3 / Part 4 English script preview extraction patterns (read-only text display only)
_RE_SPEAKERS_META = re.compile(
    r"^\s*(?:>\s*|-\s*)?\*\*Speakers:\*\*\s*(.+?)\s*$",
    re.IGNORECASE,
)
_RE_SCRIPT_START = re.compile(
    r"^\s*(?:>\s*|-\s*)?(?:#{4}\s+)?\*{0,2}(?:Transcript|Audio\s+(?:Script|Transcript))\b",
    re.IGNORECASE,
)
_RE_SCRIPT_STOP = re.compile(
    r"^\s*(?:>\s*|-\s*)?(?:#{2,5}\s+)?\*{0,2}(?:Bản\s+dịch|Dịch\s+nghĩa|Dịch\s+câu\s+hỏi|"
    r"Giải\s+thích|Đáp\s+án|\d+\.\s+`[A-Z][A-Z0-9_]+`)",
    re.IGNORECASE,
)
_RE_SPEAKER_TURN = re.compile(
    r"^\*\*\s*((?:Woman|Man|Speaker|Narrator|Announcer|Host)(?:\s*\d+)?(?:\s*\([^)]+\))?)\s*:\s*\*\*\s*(.*)$"
    r"|^\*\*\s*((?:Woman|Man|Speaker|Narrator|Announcer|Host)(?:\s*\d+)?(?:\s*\([^)]+\))?)\s*\*\*\s*:\s*(.*)$",
    re.IGNORECASE,
)
_RE_HEADING_LINE = re.compile(r"^\s*#{1,6}\s+")
_RE_META_BULLET = re.compile(
    r"^\s*(?:>\s*|-\s*)?\*\*(?:Bối\s+cảnh|Chủ\s+đề|Dạng\s+bài|Mục\s+tiêu|Bảng\s+tham\s+chiếu|"
    r"Bảng\s+đối\s+chiếu|Lưu\s+ý|Speakers)\b",
    re.IGNORECASE,
)
_RE_TABLE_LINE = re.compile(r"^\s*(?:>\s*)?\|")
_RE_INLINE_CODE = re.compile(r"`([^`]+)`")
_RE_INLINE_BOLD = re.compile(r"\*\*(.+?)\*\*")
_RE_INLINE_ITALIC = re.compile(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)")


def _strip_markdown_inline(text: str) -> str:
    """Convert inline markdown formatting to clean plain text."""
    cleaned = text.strip()
    cleaned = _RE_INLINE_CODE.sub(r"\1", cleaned)
    cleaned = _RE_INLINE_BOLD.sub(r"\1", cleaned)
    cleaned = _RE_INLINE_ITALIC.sub(r"\1", cleaned)
    if len(cleaned) >= 2 and (
        (cleaned[0] == '"' and cleaned[-1] == '"')
        or (cleaned[0] == "“" and cleaned[-1] == "”")
    ):
        cleaned = cleaned[1:-1].strip()
    return re.sub(r"\s+", " ", cleaned).strip()


def _normalize_speaker_label(raw_label: str) -> str:
    """Normalize 'Woman 1 (Maya)' -> 'Woman 1' for readable display."""
    base = re.sub(r"\s*\([^)]*\)\s*", " ", raw_label).strip()
    return re.sub(r"\s+", " ", base) or "Speaker"


def extract_script_lines_from_transcript_md(transcript_md: str) -> list[dict[str, str]]:
    """Extract clean, answer-free English script lines for Part 3/4 text preview."""
    if not transcript_md or not transcript_md.strip():
        return []

    lines = transcript_md.splitlines()
    first_meta_speaker = ""
    for line in lines:
        if _RE_SCRIPT_STOP.match(line):
            break
        m_sp = _RE_SPEAKERS_META.match(line)
        if m_sp:
            first_entry = re.split(r"[,;/]+", m_sp.group(1))[0].strip()
            base = re.sub(r"\([^)]*\)", "", first_entry).strip()
            if base:
                first_meta_speaker = base.title()
            break

    script_lines: list[str] = []
    in_script = False
    has_explicit_start = any(_RE_SCRIPT_START.match(ln) for ln in lines)

    for line in lines:
        stripped = line.strip()
        if in_script:
            if stripped == "---" or _RE_SCRIPT_STOP.match(line) or _RE_HEADING_LINE.match(line):
                break
            if _RE_TABLE_LINE.match(line):
                continue
            unquoted = re.sub(r"^\s*>\s*", "", line).strip()
            if not unquoted:
                continue
            if _RE_SCRIPT_STOP.match(unquoted):
                break
            script_lines.append(unquoted)
            continue

        if _RE_SCRIPT_START.match(line):
            in_script = True
            unquoted = re.sub(r"^\s*(?:>\s*|-\s*)?", "", line).strip()
            m_inline = re.match(
                r"^(?:#{4}\s+)?\*{0,2}(?:Transcript|Audio\s+(?:Script|Transcript))[^:]*:\*{0,2}\s*(.+)$",
                unquoted,
                re.IGNORECASE,
            )
            if m_inline:
                tail = m_inline.group(1).strip()
                if tail and not tail.startswith("*"):
                    script_lines.append(tail)
            continue

        if not has_explicit_start:
            if _RE_SCRIPT_STOP.match(line):
                break
            unquoted = re.sub(r"^\s*>\s*", "", line).strip()
            if _RE_SPEAKER_TURN.match(unquoted):
                in_script = True
                script_lines.append(unquoted)

    if not script_lines:
        return []

    out: list[dict[str, str]] = []
    has_turn_tags = any(_RE_SPEAKER_TURN.match(ln) for ln in script_lines)

    if has_turn_tags:
        current_speaker: str | None = None
        current_parts: list[str] = []

        def _flush_turn() -> None:
            nonlocal current_speaker, current_parts
            if current_speaker and current_parts:
                cleaned = _strip_markdown_inline(" ".join(current_parts))
                if cleaned:
                    out.append({"speaker": current_speaker, "text": cleaned})
            current_speaker = None
            current_parts = []

        for ln in script_lines:
            if _RE_META_BULLET.match(ln):
                continue
            m_turn = _RE_SPEAKER_TURN.match(ln)
            if m_turn:
                _flush_turn()
                raw_label = m_turn.group(1) or m_turn.group(3) or "Speaker"
                body = (m_turn.group(2) or m_turn.group(4) or "").strip()
                current_speaker = _normalize_speaker_label(raw_label)
                if body:
                    current_parts.append(body)
            elif current_speaker:
                current_parts.append(ln)
        _flush_turn()
    else:
        monologue_lines = [ln for ln in script_lines if not _RE_META_BULLET.match(ln)]
        cleaned = _strip_markdown_inline(" ".join(monologue_lines))
        if cleaned:
            out.append({"speaker": first_meta_speaker or "Speaker", "text": cleaned})

    return out


def _load_pack_transcript_map(pack_id: str, plan_dir: Path) -> dict[str, str]:
    """Load qid -> transcript_md mapping for a JSON or Markdown pack with caching."""
    if not pack_id or "/" in pack_id or "\\" in pack_id or ".." in pack_id:
        return {}
    resolved_plan = Path(plan_dir).resolve()
    ans_path = (resolved_plan / f"{pack_id}_answers_and_explanations.md").resolve()
    is_json = False
    if ans_path.parent == resolved_plan and ans_path.is_file():
        source_path = ans_path
    else:
        json_path = parser._resolve_json_pack_path(pack_id, resolved_plan)
        if json_path is None:
            return {}
        source_path = json_path
        is_json = True

    st = source_path.stat()
    with _CACHE_LOCK:
        cached = _ANSWER_TRANSCRIPT_CACHE.get(source_path)
        if cached is not None and cached[0] == st.st_mtime_ns and cached[1] == st.st_size:
            return cached[2]

    if is_json:
        _, ans_pack, _ = parser._parse_json_pack_file(source_path)
    else:
        ans_pack = parser._parse_answer_file(source_path)
    mapping: dict[str, str] = {}
    for qid, detail in ans_pack.details.items():
        if detail.transcript_md:
            mapping[qid] = detail.transcript_md

    with _CACHE_LOCK:
        _ANSWER_TRANSCRIPT_CACHE[source_path] = (st.st_mtime_ns, st.st_size, mapping)
    return mapping


def _safe_ets_file_path(ets_dir: Path, filename: str) -> Path | None:
    """Resolve a regular non-symlink MP3 file strictly inside ets_dir."""
    if not filename or "/" in filename or "\\" in filename or ".." in filename:
        return None
    if not filename.endswith(".mp3"):
        return None
    candidate = ets_dir / filename
    try:
        if candidate.is_symlink():
            return None
        resolved_dir = ets_dir.resolve()
        resolved_file = candidate.resolve()
        if resolved_file.parent != resolved_dir:
            return None
        if not resolved_file.is_file():
            return None
    except OSError:
        return None
    return resolved_file


def _resolve_ets_audio_dirs(
    plan_dir: Path,
    fallback_plan_dir: Path | None = None,
) -> list[Path]:
    """Return ordered candidate ``ets_audio`` directories (active plan first, bundled fallback second)."""
    resolved_plan = Path(plan_dir).resolve()
    dirs: list[Path] = [resolved_plan / "ets_audio"]

    fb: Path | None = None
    if fallback_plan_dir is not None:
        fb = Path(fallback_plan_dir).resolve()
    else:
        ota_root = (os.environ.get("TOEIC_OTA_RUNTIME_ROOT") or "").strip()
        if ota_root:
            try:
                if resolved_plan.is_relative_to(Path(ota_root).expanduser().resolve()):
                    fb = runtime_paths.get_default_plan_dir()
            except OSError:
                fb = None

    if fb is not None and fb != resolved_plan:
        dirs.append(fb / "ets_audio")
    return dirs


def _resolve_ets_mp3_in_dirs(ets_dirs: list[Path], filename: str) -> Path | None:
    for ets_dir in ets_dirs:
        found = _safe_ets_file_path(ets_dir, filename)
        if found is not None:
            return found
    return None


def _load_ets_timestamps(
    plan_dir: Path,
    *,
    fallback_plan_dir: Path | None = None,
) -> dict[str, Any]:
    """Load toeic_plan/ets_audio/timestamps.json with mtime/size caching and MP3 fallback."""
    empty: dict[str, Any] = {"tracks": {}, "by_qid": {}, "by_group": {}}
    ets_dirs = _resolve_ets_audio_dirs(plan_dir, fallback_plan_dir)

    ts_path: Path | None = None
    for d in ets_dirs:
        cand = d / "timestamps.json"
        if d.is_dir() and not cand.is_symlink() and cand.is_file():
            ts_path = cand
            break
    if ts_path is None:
        return empty

    try:
        st = ts_path.stat()
        mp3_sigs = tuple(
            tuple(sorted(p.name for p in d.glob("*.mp3") if not p.is_symlink()))
            if d.is_dir()
            else ()
            for d in ets_dirs
        )
        dir_sig: tuple[Any, ...] = (st.st_mtime_ns, st.st_size, mp3_sigs)
    except OSError:
        return empty

    cache_key = (ts_path.resolve(),) + tuple(d.resolve() for d in ets_dirs)
    with _CACHE_LOCK:
        cached = _ETS_TIMESTAMPS_CACHE.get(cache_key)
        if cached is not None and cached[0] == dir_sig:
            return cached[1]

    try:
        raw = json.loads(ts_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return empty
    if not isinstance(raw, dict):
        return empty

    raw_tracks = raw.get("tracks") if isinstance(raw.get("tracks"), dict) else {}
    valid_tracks: dict[str, dict[str, Any]] = {}
    for track_id, meta in raw_tracks.items():
        if not isinstance(track_id, str) or not _ETS_TRACK_ID_RE.fullmatch(track_id):
            continue
        if not isinstance(meta, dict):
            continue
        filename = str(meta.get("file") or "")
        mp3_path = _resolve_ets_mp3_in_dirs(ets_dirs, filename)
        if mp3_path is None:
            continue
        valid_tracks[track_id] = {
            "file": filename,
            "duration_sec": float(meta.get("duration_sec") or 0.0),
            "mp3_url": f"/api/audio/ets/{track_id}.mp3",
        }

    by_qid: dict[str, dict[str, Any]] = {}
    raw_by_qid = raw.get("by_qid") if isinstance(raw.get("by_qid"), dict) else {}
    for qid, entry in raw_by_qid.items():
        if not isinstance(entry, dict):
            continue
        tid = str(entry.get("track_id") or "")
        if tid in valid_tracks:
            by_qid[str(qid)] = entry

    by_group: dict[str, dict[str, Any]] = {}
    raw_by_group = raw.get("by_group") if isinstance(raw.get("by_group"), dict) else {}
    for gkey, entry in raw_by_group.items():
        if not isinstance(entry, dict):
            continue
        tid = str(entry.get("track_id") or "")
        if tid in valid_tracks:
            by_group[str(gkey)] = entry

    payload = {"tracks": valid_tracks, "by_qid": by_qid, "by_group": by_group}
    with _CACHE_LOCK:
        _ETS_TIMESTAMPS_CACHE[cache_key] = (dir_sig, payload)
    return payload


def resolve_ets_mp3_path(
    plan_dir: Path,
    track_id: str,
    *,
    fallback_plan_dir: Path | None = None,
) -> Path | None:
    """Resolve a whitelisted ETS full-test MP3 file path safely (no symlinks/traversal)."""
    if not isinstance(track_id, str) or not _ETS_TRACK_ID_RE.fullmatch(track_id):
        return None
    ts_data = _load_ets_timestamps(plan_dir, fallback_plan_dir=fallback_plan_dir)
    meta = ts_data["tracks"].get(track_id)
    if not meta:
        return None
    ets_dirs = _resolve_ets_audio_dirs(plan_dir, fallback_plan_dir)
    return _resolve_ets_mp3_in_dirs(ets_dirs, str(meta.get("file") or ""))


def get_ets_mp3_coverage(
    plan_dir: Path,
    *,
    fallback_plan_dir: Path | None = None,
) -> dict[str, Any]:
    """Return QIDs and group keys currently backed by valid local ETS MP3 audio."""
    ts_data = _load_ets_timestamps(plan_dir, fallback_plan_dir=fallback_plan_dir)
    tracks = ts_data["tracks"]
    valid_qids: set[str] = set()
    for qid, entry in ts_data["by_qid"].items():
        tid = str(entry.get("track_id") or "")
        if (
            tid in tracks
            and float(entry.get("end_sec") or 0.0) > float(entry.get("start_sec") or 0.0)
            and float(entry.get("confidence") or 0.0) >= _ETS_MIN_CONFIDENCE
        ):
            valid_qids.add(qid)

    valid_groups: set[str] = set()
    for gkey, entry in ts_data["by_group"].items():
        tid = str(entry.get("track_id") or "")
        if (
            tid in tracks
            and float(entry.get("end_sec") or 0.0) > float(entry.get("start_sec") or 0.0)
            and float(entry.get("confidence") or 0.0) >= _ETS_MIN_CONFIDENCE
        ):
            valid_groups.add(gkey)

    return {
        "track_count": len(tracks),
        "part2_qids": valid_qids,
        "group_keys": valid_groups,
    }


def _build_part2_audio(
    ets_entry: dict[str, Any] | None,
    ets_tracks: dict[str, dict[str, Any]] | None,
) -> dict[str, Any]:
    """Build Part 2 ETS original MP3 segment payload (never AI TTS)."""
    if ets_entry and ets_tracks:
        track_id = str(ets_entry.get("track_id") or "")
        track_meta = ets_tracks.get(track_id)
        start_sec = float(ets_entry.get("start_sec") or 0.0)
        end_sec = float(ets_entry.get("end_sec") or 0.0)
        conf = float(ets_entry.get("confidence") or 0.0)
        if track_meta and end_sec > start_sec and conf >= _ETS_MIN_CONFIDENCE:
            return {
                "mode": "mp3_segment",
                "part": "Part 2",
                "scope": "question",
                "source_label": "Giọng gốc ETS (Part 2)",
                "hide_text_default": True,
                "hide_options_only": False,
                "track_id": track_id,
                "mp3_url": track_meta["mp3_url"],
                "start_sec": round(start_sec, 2),
                "end_sec": round(end_sec, 2),
                "full_duration_sec": round(float(track_meta.get("duration_sec") or 0.0), 2),
                "confidence": round(conf, 3),
            }

    return {
        "mode": "ets_audio_missing",
        "part": "Part 2",
        "scope": "question",
        "source_label": "Giọng gốc ETS (chưa có file MP3)",
        "hide_text_default": False,
        "hide_options_only": False,
        "audio_note": "Chưa có file MP3 gốc ETS trên máy này (không dùng giọng đọc AI).",
    }


def _build_group_listening_audio(
    group: list[dict[str, Any]],
    part: str,
    pack_id: str,
    plan_dir: Path,
    ets_group_entry: dict[str, Any] | None = None,
    ets_tracks: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Build shared Part 3/4 ETS original MP3 segment payload (never AI TTS)."""
    transcript_map = _load_pack_transcript_map(pack_id, plan_dir)
    transcript_md = ""
    for q in group:
        qid = str(q.get("qid") or "")
        if qid and transcript_map.get(qid):
            transcript_md = transcript_map[qid]
            break

    script_lines = extract_script_lines_from_transcript_md(transcript_md) if transcript_md else []
    unique_speakers = list(dict.fromkeys(line["speaker"] for line in script_lines))

    if part == "Part 3":
        spk_label = (
            f"Hội thoại {len(unique_speakers)} người nói (Part 3)"
            if len(unique_speakers) >= 2
            else "Hội thoại Part 3"
        )
    else:
        spk_label = "Bài nói độc thoại (Part 4)"

    q_nums = [int(q.get("local_num") or q.get("global_num") or idx + 1) for idx, q in enumerate(group)]
    range_label = (
        f"Câu {q_nums[0]}–{q_nums[-1]}" if len(q_nums) > 1 else f"Câu {q_nums[0]}"
    )

    if ets_group_entry and ets_tracks:
        track_id = str(ets_group_entry.get("track_id") or "")
        track_meta = ets_tracks.get(track_id)
        start_sec = float(ets_group_entry.get("start_sec") or 0.0)
        end_sec = float(ets_group_entry.get("end_sec") or 0.0)
        conf = float(ets_group_entry.get("confidence") or 0.0)
        if track_meta and end_sec > start_sec and conf >= _ETS_MIN_CONFIDENCE:
            dlg_start = float(ets_group_entry.get("dialogue_start_sec") or start_sec)
            dlg_end = float(ets_group_entry.get("dialogue_end_sec") or end_sec)
            return {
                "mode": "mp3_segment",
                "part": part,
                "scope": "group",
                "group_label": range_label,
                "source_label": f"{spk_label} · Giọng gốc ETS",
                "speakers": unique_speakers,
                "hide_text_default": True,
                "hide_options_only": False,
                "track_id": track_id,
                "mp3_url": track_meta["mp3_url"],
                "start_sec": round(start_sec, 2),
                "end_sec": round(end_sec, 2),
                "dialogue_start_sec": round(max(start_sec, min(end_sec, dlg_start)), 2),
                "dialogue_end_sec": round(max(start_sec, min(end_sec, dlg_end)), 2),
                "full_duration_sec": round(float(track_meta.get("duration_sec") or 0.0), 2),
                "confidence": round(conf, 3),
                "script_lines": script_lines,
            }

    return {
        "mode": "ets_audio_missing",
        "part": part,
        "scope": "group",
        "group_label": range_label,
        "source_label": f"{spk_label} · Chưa có file MP3 ETS",
        "speakers": unique_speakers,
        "hide_text_default": False,
        "hide_options_only": False,
        "audio_note": "Chưa có file MP3 gốc ETS trên máy này (không dùng giọng đọc AI).",
        "script_lines": script_lines,
    }


def attach_audio_to_questions(
    questions: list[dict[str, Any]],
    plan_dir: Path,
    *,
    default_pack_id: str | None = None,
    fallback_plan_dir: Path | None = None,
) -> list[dict[str, Any]]:
    """Attach ETS original MP3 audio metadata in-place to Part 2-4 questions."""
    if not questions:
        return questions

    ets_ts = _load_ets_timestamps(plan_dir, fallback_plan_dir=fallback_plan_dir)
    ets_tracks = ets_ts["tracks"]
    ets_by_qid = ets_ts["by_qid"]
    ets_by_group = ets_ts["by_group"]

    i = 0
    n = len(questions)
    while i < n:
        q = questions[i]
        part = str(q.get("part") or "")

        if part == "Part 2":
            qid = str(q.get("qid") or "")
            q["audio"] = _build_part2_audio(ets_by_qid.get(qid), ets_tracks)
            i += 1
            continue

        if part in {"Part 3", "Part 4"}:
            pack_id = str(q.get("source_pack") or default_pack_id or "").strip()
            ctx_id = str(q.get("context_id") or "")
            group: list[dict[str, Any]] = []

            if ctx_id:
                while (
                    i < n
                    and str(questions[i].get("part") or "") == part
                    and str(questions[i].get("context_id") or "") == ctx_id
                ):
                    group.append(questions[i])
                    i += 1
            else:
                tmap = _load_pack_transcript_map(pack_id, plan_dir) if pack_id else {}
                first_tr = tmap.get(str(q.get("qid") or ""), "")
                if first_tr:
                    while (
                        i < n
                        and str(questions[i].get("part") or "") == part
                        and not str(questions[i].get("context_id") or "")
                        and str(questions[i].get("source_pack") or default_pack_id or "").strip()
                        == pack_id
                        and tmap.get(str(questions[i].get("qid") or ""), "") == first_tr
                    ):
                        group.append(questions[i])
                        i += 1
                else:
                    chunk = questions[i : i + 3]
                    if all(
                        str(c.get("part") or "") == part and not str(c.get("context_id") or "")
                        for c in chunk
                    ):
                        group.extend(chunk)
                        i += len(chunk)
                    else:
                        group.append(q)
                        i += 1

            if group and pack_id:
                group_key = f"{pack_id}:{group[0].get('qid', '')}"
                audio_payload = _build_group_listening_audio(
                    group,
                    part,
                    pack_id,
                    plan_dir,
                    ets_by_group.get(group_key),
                    ets_tracks,
                )
                group_audio_id = f"aud_{pack_id}_{group[0].get('qid', i)}"
                for idx_in_g, item in enumerate(group):
                    item["audio_group_id"] = group_audio_id
                    if idx_in_g == 0:
                        item["audio"] = audio_payload
            continue

        i += 1

    return questions


def attach_audio_to_pack(
    pack: dict[str, Any],
    plan_dir: Path,
    *,
    fallback_plan_dir: Path | None = None,
) -> dict[str, Any]:
    """Attach ETS original MP3 audio metadata to every section of a loaded practice pack."""
    pack_id = str(pack.get("id") or "")
    for sec in pack.get("sections") or []:
        qs = sec.get("questions")
        if isinstance(qs, list) and qs:
            attach_audio_to_questions(
                qs,
                plan_dir,
                default_pack_id=pack_id,
                fallback_plan_dir=fallback_plan_dir,
            )
    return pack
