"""Read-only audio script extraction and embedded MP3 clip indexing for TOEIC Parts 1-4.

Pure Python 3.12 standard library. Strictly read-only on toeic_plan/ files:
- Indexes discrete base64 MP3 clips embedded inside toeic_plan/audio_players/*.html
  with (mtime_ns, st_size) invalidation so matching QIDs stream real Studio MP3 audio.
- Extracts answer-free English spoken audio scripts for 100% of Part 1, Part 2,
  Part 3 (multi-speaker dialogues), and Part 4 (monologue talks) so the web UI can
  provide inline audio playback without leaking answers or Vietnamese translations.
"""

from __future__ import annotations

import base64
import hashlib
import json
import re
import threading
from pathlib import Path
from typing import Any

from . import parser

_CACHE_LOCK = threading.Lock()
_EMBEDDED_AUDIO_CACHE: dict[Path, tuple[tuple[tuple[str, int, int], ...], dict[str, Any]]] = {}
_ANSWER_TRANSCRIPT_CACHE: dict[Path, tuple[int, int, dict[str, str]]] = {}
_ETS_TIMESTAMPS_CACHE: dict[Path, tuple[tuple[Any, ...], dict[str, Any]]] = {}
_ETS_TRACK_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,40}$")
_ETS_MIN_CONFIDENCE = 0.50

# Regexes for reading embedded JS data blobs from toeic_plan/audio_players/*.html
_RE_PACK_DATA = re.compile(r"^\s*const\s+PACK_DATA\s*=\s*(\{.*\})\s*;\s*$", re.MULTILINE)
_RE_PACK_ALT = re.compile(r"^\s*const\s+PACK\s*=\s*(\{.*\})\s*;\s*$", re.MULTILINE)
_RE_AUDIO_CLIPS = re.compile(r"^\s*const\s+AUDIO_CLIPS\s*=\s*(\{.*\})\s*;\s*$", re.MULTILINE)
_RE_AUDIO_B64 = re.compile(r"^\s*const\s+AUDIO_B64\s*=\s*(\{.*\})\s*;\s*$", re.MULTILINE)

# Part 3 / Part 4 English transcript extraction patterns (verified across all 83 groups)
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
_RE_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z\"“'(\[])")
_RE_VI_GENDER_FEMALE = re.compile(r"giọng\s+nữ|\bwoman\b|\bfemale\b", re.IGNORECASE)
_RE_VI_GENDER_MALE = re.compile(r"giọng\s+nam|\bman\b|\bmale\b", re.IGNORECASE)
_RE_ACCENT_PAREN = re.compile(r"\b(US|UK|AU|CA|British|American|Australian|Canadian)\b", re.IGNORECASE)

_ACCENT_MAP: dict[str, str] = {
    "us": "en-US",
    "american": "en-US",
    "uk": "en-GB",
    "british": "en-GB",
    "au": "en-AU",
    "australian": "en-AU",
    "ca": "en-CA",
    "canadian": "en-CA",
}

_PART2_CLIP_ORDER: tuple[tuple[str, int, str], ...] = (
    ("num", 450, "Số câu"),
    ("prompt", 900, "Câu hỏi"),
    ("la", 160, "(A)"),
    ("a", 750, "Phương án A"),
    ("lb", 160, "(B)"),
    ("b", 750, "Phương án B"),
    ("lc", 160, "(C)"),
    ("c", 350, "Phương án C"),
)


def _strip_markdown_to_speech(text: str) -> str:
    """Convert inline markdown formatting to clean spoken plain text."""
    cleaned = text.strip()
    cleaned = _RE_INLINE_CODE.sub(r"\1", cleaned)
    cleaned = _RE_INLINE_BOLD.sub(r"\1", cleaned)
    cleaned = _RE_INLINE_ITALIC.sub(r"\1", cleaned)
    cleaned = cleaned.replace("—", ", ").replace("–", ", ")
    # Strip matching wrapping quotes used around monologue transcripts
    if len(cleaned) >= 2 and (
        (cleaned[0] == '"' and cleaned[-1] == '"')
        or (cleaned[0] == "“" and cleaned[-1] == "”")
    ):
        cleaned = cleaned[1:-1].strip()
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def _parse_speakers_header(meta_line: str) -> dict[str, tuple[str, str]]:
    """Parse '**Speakers:** Woman (US), Man (UK)' into label -> (gender, accent)."""
    roles: dict[str, tuple[str, str]] = {}
    for raw_entry in re.split(r"[,;/]+", meta_line):
        entry = raw_entry.strip()
        if not entry:
            continue
        m_accent = _RE_ACCENT_PAREN.search(entry)
        accent = _ACCENT_MAP.get(m_accent.group(1).lower(), "en-US") if m_accent else "en-US"
        base = re.sub(r"\([^)]*\)", "", entry).strip()
        low = base.lower()
        gender = "female" if "woman" in low or "female" in low else "male"
        if base:
            roles[low] = (gender, accent)
    return roles


def _normalize_speaker_label(raw_label: str) -> str:
    """Normalize 'Woman 1 (Maya)' -> 'Woman 1' while keeping readable display."""
    base = re.sub(r"\s*\([^)]*\)\s*", " ", raw_label).strip()
    return re.sub(r"\s+", " ", base) or "Speaker"


def _resolve_voice(
    speaker_label: str,
    speaker_roles: dict[str, tuple[str, str]],
    speaker_order: list[str],
    default_gender: str = "female",
) -> tuple[str, str]:
    """Resolve deterministic (gender, accent) for a speaker label."""
    key = speaker_label.lower()
    if key in speaker_roles:
        return speaker_roles[key]
    for role_key, role_val in speaker_roles.items():
        if key.startswith(role_key) or role_key.startswith(key):
            return role_val

    if "woman" in key or "female" in key:
        gender = "female"
    elif "man" in key or "male" in key:
        gender = "male"
    else:
        gender = default_gender

    if speaker_label not in speaker_order:
        speaker_order.append(speaker_label)
    idx = speaker_order.index(speaker_label)
    accents = ("en-US", "en-GB", "en-AU", "en-CA")
    return gender, accents[idx % len(accents)]


def _chunk_speech_text(text: str, max_chars: int = 220) -> list[str]:
    """Split long monologues into sentence chunks so browser speechSynthesis never stalls."""
    cleaned = _strip_markdown_to_speech(text)
    if not cleaned:
        return []
    if len(cleaned) <= max_chars:
        return [cleaned]

    sentences = [s.strip() for s in _RE_SENTENCE_SPLIT.split(cleaned) if s.strip()]
    if not sentences:
        return [cleaned]

    chunks: list[str] = []
    current = ""
    for sent in sentences:
        if not current:
            current = sent
        elif len(current) + 1 + len(sent) <= max_chars:
            current = f"{current} {sent}"
        else:
            chunks.append(current)
            current = sent
    if current:
        chunks.append(current)
    return chunks


def extract_english_turns_from_transcript_md(
    transcript_md: str,
    *,
    part: str = "Part 4",
) -> list[dict[str, Any]]:
    """Extract clean, answer-free English speech segments from a Part 3/4 transcript_md block."""
    if not transcript_md or not transcript_md.strip():
        return []

    lines = transcript_md.splitlines()
    speaker_roles: dict[str, tuple[str, str]] = {}
    default_gender = "female"

    # First pass: collect optional **Speakers:** or giọng nam/nữ hint before script body
    for line in lines:
        if _RE_SCRIPT_STOP.match(line):
            break
        m_sp = _RE_SPEAKERS_META.match(line)
        if m_sp:
            speaker_roles.update(_parse_speakers_header(m_sp.group(1)))
        elif _RE_VI_GENDER_MALE.search(line) and not _RE_VI_GENDER_FEMALE.search(line):
            default_gender = "male"
        elif _RE_VI_GENDER_FEMALE.search(line) and not _RE_VI_GENDER_MALE.search(line):
            default_gender = "female"

    # Second pass: isolate only English script lines between start marker and Vietnamese/stop marker
    script_lines: list[str] = []
    in_script = False
    has_explicit_start = any(_RE_SCRIPT_START.match(ln) for ln in lines)

    for line in lines:
        stripped = line.strip()

        if in_script:
            if stripped == "---":
                break
            if _RE_SCRIPT_STOP.match(line):
                break
            if _RE_HEADING_LINE.match(line):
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

        # Not yet inside script
        if _RE_SCRIPT_START.match(line):
            in_script = True
            # Handle inline script text on the same line after a colon (if any)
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

    # Third pass: convert script lines into speaker turns or sentence-chunked monologue
    segments: list[dict[str, Any]] = []
    speaker_order: list[str] = []
    has_turn_tags = any(_RE_SPEAKER_TURN.match(ln) for ln in script_lines)

    if has_turn_tags:
        current_speaker: str | None = None
        current_parts: list[str] = []

        def _flush_turn() -> None:
            nonlocal current_speaker, current_parts
            if not current_speaker or not current_parts:
                current_speaker = None
                current_parts = []
                return
            joined = " ".join(current_parts)
            gender, accent = _resolve_voice(
                current_speaker, speaker_roles, speaker_order, default_gender
            )
            chunks = _chunk_speech_text(joined, max_chars=240)
            for idx, chunk in enumerate(chunks):
                segments.append(
                    {
                        "speaker": current_speaker,
                        "gender": gender,
                        "accent": accent,
                        "text": chunk,
                        "pause_ms": 480 if idx == len(chunks) - 1 else 180,
                    }
                )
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
        full_text = " ".join(monologue_lines)
        speaker_label = "Speaker"
        if speaker_roles:
            first_key = next(iter(speaker_roles))
            gender, accent = speaker_roles[first_key]
            speaker_label = first_key.title()
        else:
            gender, accent = default_gender, "en-US"

        chunks = _chunk_speech_text(full_text, max_chars=220)
        for idx, chunk in enumerate(chunks):
            segments.append(
                {
                    "speaker": speaker_label,
                    "gender": gender,
                    "accent": accent,
                    "text": chunk,
                    "pause_ms": 420 if idx == len(chunks) - 1 else 260,
                }
            )

    return segments


def _load_pack_transcript_map(pack_id: str, plan_dir: Path) -> dict[str, str]:
    """Load qid -> transcript_md mapping for a Markdown or JSON pack with mtime/size caching."""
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


def _decode_base64_audio(raw_value: str) -> bytes | None:
    """Decode raw base64 or data:audio/...;base64,... string into MP3 bytes."""
    if not isinstance(raw_value, str) or not raw_value.strip():
        return None
    val = raw_value.strip()
    if val.startswith("data:"):
        comma_idx = val.find(",")
        if comma_idx == -1:
            return None
        val = val[comma_idx + 1 :].strip()
    try:
        return base64.b64decode(val, validate=False)
    except (ValueError, TypeError):
        return None


def _build_embedded_audio_index(plan_dir: Path) -> dict[str, Any]:
    """Lazily parse toeic_plan/audio_players/*.html into an in-memory read-only clip index."""
    audio_dir = (Path(plan_dir) / "audio_players").resolve()
    if not audio_dir.is_dir():
        return {"by_qid": {}, "clips": {}}

    html_files = sorted(p for p in audio_dir.glob("*.html") if p.is_file())
    sig = tuple((p.name, p.stat().st_mtime_ns, p.stat().st_size) for p in html_files)

    with _CACHE_LOCK:
        cached = _EMBEDDED_AUDIO_CACHE.get(audio_dir)
        if cached is not None and cached[0] == sig:
            return cached[1]

    by_qid: dict[str, dict[str, Any]] = {}
    clips_store: dict[tuple[str, str], tuple[bytes, str]] = {}

    for html_path in html_files:
        player_id = html_path.stem
        try:
            text = html_path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue

        m_pack = _RE_PACK_DATA.search(text) or _RE_PACK_ALT.search(text)
        m_clips = _RE_AUDIO_CLIPS.search(text) or _RE_AUDIO_B64.search(text)
        if not m_pack or not m_clips:
            continue

        try:
            pack_data = json.loads(m_pack.group(1))
            audio_clips = json.loads(m_clips.group(1))
        except json.JSONDecodeError:
            continue

        if not isinstance(pack_data, dict) or not isinstance(audio_clips, dict):
            continue

        questions = pack_data.get("questions")
        if not isinstance(questions, list):
            continue

        used_clip_keys: set[str] = set()
        for q_obj in questions:
            if not isinstance(q_obj, dict):
                continue
            qid = str(q_obj.get("id") or q_obj.get("qid") or "").strip()
            q_clips = q_obj.get("clips")
            if not qid or not isinstance(q_clips, dict):
                continue

            sequence: list[dict[str, Any]] = []
            for slot_key, pause_ms, label in _PART2_CLIP_ORDER:
                clip_key = q_clips.get(slot_key)
                if isinstance(clip_key, str) and clip_key in audio_clips:
                    used_clip_keys.add(clip_key)
                    sequence.append(
                        {
                            "clip_key": clip_key,
                            "url": f"/api/audio/clip/{player_id}/{clip_key}.mp3",
                            "pause_ms": pause_ms,
                            "label": label,
                        }
                    )
            if sequence:
                by_qid[qid] = {
                    "player_id": player_id,
                    "player_file": html_path.name,
                    "accent_pair": str(q_obj.get("accent_pair") or ""),
                    "mp3_sequence": sequence,
                }

        for clip_key in used_clip_keys:
            raw_b64 = audio_clips.get(clip_key)
            raw_bytes = _decode_base64_audio(raw_b64) if isinstance(raw_b64, str) else None
            if raw_bytes:
                digest = hashlib.sha256(raw_bytes).hexdigest()[:16]
                etag = f'W/"{len(raw_bytes):x}-{digest}"'
                clips_store[(player_id, clip_key)] = (raw_bytes, etag)

    index = {"by_qid": by_qid, "clips": clips_store}
    with _CACHE_LOCK:
        _EMBEDDED_AUDIO_CACHE[audio_dir] = (sig, index)
    return index


def get_audio_clip_bytes(
    plan_dir: Path,
    player_id: str,
    clip_key: str,
) -> tuple[bytes, str] | None:
    """Fetch cached MP3 bytes and weak ETag for an embedded audio clip."""
    index = _build_embedded_audio_index(plan_dir)
    return index["clips"].get((player_id, clip_key))


def get_embedded_mp3_qids(plan_dir: Path) -> set[str]:
    """Return the set of QIDs backed by real embedded Studio MP3 clips."""
    index = _build_embedded_audio_index(plan_dir)
    return set(index["by_qid"].keys())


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


def _load_ets_timestamps(plan_dir: Path) -> dict[str, Any]:
    """Load toeic_plan/ets_audio/timestamps.json with mtime/size caching."""
    empty: dict[str, Any] = {"tracks": {}, "by_qid": {}, "by_group": {}}
    ets_dir = Path(plan_dir) / "ets_audio"
    ts_path = ets_dir / "timestamps.json"
    try:
        if not ets_dir.is_dir() or ts_path.is_symlink() or not ts_path.is_file():
            return empty
        st = ts_path.stat()
        dir_sig = (
            st.st_mtime_ns,
            st.st_size,
            tuple(sorted(p.name for p in ets_dir.glob("*.mp3") if not p.is_symlink())),
        )
    except OSError:
        return empty

    cache_key = ts_path.resolve()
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
        mp3_path = _safe_ets_file_path(ets_dir, filename)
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


def resolve_ets_mp3_path(plan_dir: Path, track_id: str) -> Path | None:
    """Resolve a whitelisted ETS full-test MP3 file path safely (no symlinks/traversal)."""
    if not isinstance(track_id, str) or not _ETS_TRACK_ID_RE.fullmatch(track_id):
        return None
    ts_data = _load_ets_timestamps(plan_dir)
    meta = ts_data["tracks"].get(track_id)
    if not meta:
        return None
    return _safe_ets_file_path(Path(plan_dir) / "ets_audio", str(meta.get("file") or ""))


def _build_part1_audio(q: dict[str, Any], display_num: int) -> dict[str, Any]:
    options = q.get("options") or []
    segments: list[dict[str, Any]] = [
        {
            "speaker": "Narrator",
            "gender": "male",
            "accent": "en-US",
            "text": f"Number {display_num}. Look at the scene description.",
            "pause_ms": 650,
        }
    ]
    for opt in options:
        letter = str(opt.get("key") or opt.get("letter") or "").strip().upper()
        opt_text = _strip_markdown_to_speech(str(opt.get("text") or ""))
        if letter and opt_text:
            segments.append(
                {
                    "speaker": "Speaker",
                    "gender": "female" if display_num % 2 == 1 else "male",
                    "accent": "en-US" if display_num % 3 != 0 else "en-GB",
                    "text": f"{letter}. {opt_text}",
                    "pause_ms": 800,
                }
            )
    return {
        "mode": "tts_segments",
        "part": "Part 1",
        "scope": "question",
        "source_label": "Audio Part 1 (4 câu mô tả A–D)",
        "hide_text_default": False,
        "hide_options_only": True,
        "segments": segments,
    }


def _build_part2_audio(
    q: dict[str, Any],
    display_num: int,
    mp3_entry: dict[str, Any] | None,
    ets_entry: dict[str, Any] | None = None,
    ets_tracks: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    stem_text = _strip_markdown_to_speech(str(q.get("stem") or ""))
    options = q.get("options") or []
    prompt_gender = "female" if display_num % 2 == 1 else "male"
    reply_gender = "male" if prompt_gender == "female" else "female"
    prompt_accent = "en-US" if display_num % 3 != 0 else "en-GB"
    reply_accent = "en-GB" if prompt_accent == "en-US" else "en-US"

    segments: list[dict[str, Any]] = [
        {
            "speaker": "Narrator",
            "gender": "male",
            "accent": "en-US",
            "text": f"Number {display_num}.",
            "pause_ms": 450,
        }
    ]
    if stem_text:
        segments.append(
            {
                "speaker": "Speaker 1",
                "gender": prompt_gender,
                "accent": prompt_accent,
                "text": stem_text,
                "pause_ms": 900,
            }
        )
    for opt in options:
        letter = str(opt.get("key") or opt.get("letter") or "").strip().upper()
        opt_text = _strip_markdown_to_speech(str(opt.get("text") or ""))
        if letter and opt_text:
            segments.append(
                {
                    "speaker": "Speaker 2",
                    "gender": reply_gender,
                    "accent": reply_accent,
                    "text": f"{letter}. {opt_text}",
                    "pause_ms": 750,
                }
            )

    if mp3_entry:
        accent_note = f" · {mp3_entry['accent_pair']}" if mp3_entry.get("accent_pair") else ""
        return {
            "mode": "mp3_sequence",
            "part": "Part 2",
            "scope": "question",
            "source_label": f"Studio MP3{accent_note}",
            "hide_text_default": True,
            "hide_options_only": False,
            "mp3_sequence": mp3_entry["mp3_sequence"],
            "segments": segments,
        }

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
                "segments": segments,
            }

    return {
        "mode": "tts_segments",
        "part": "Part 2",
        "scope": "question",
        "source_label": "Audio Part 2 (Hỏi–Đáp đa giọng)",
        "hide_text_default": True,
        "hide_options_only": False,
        "segments": segments,
    }


def _build_group_listening_audio(
    group: list[dict[str, Any]],
    part: str,
    pack_id: str,
    plan_dir: Path,
    ets_group_entry: dict[str, Any] | None = None,
    ets_tracks: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any] | None:
    """Build shared Part 3 dialogue or Part 4 monologue audio payload for an intact group."""
    transcript_map = _load_pack_transcript_map(pack_id, plan_dir)
    transcript_md = ""
    for q in group:
        qid = str(q.get("qid") or "")
        if qid and transcript_map.get(qid):
            transcript_md = transcript_map[qid]
            break

    if not transcript_md:
        return None

    segments = extract_english_turns_from_transcript_md(transcript_md, part=part)
    if not segments:
        return None

    unique_speakers = list(dict.fromkeys(seg["speaker"] for seg in segments))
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
                "segments": segments,
            }
        # Low confidence indicates mismatched pack transcript vs original studio MP3
        return {
            "mode": "tts_segments",
            "part": part,
            "scope": "group",
            "group_label": range_label,
            "source_label": spk_label,
            "speakers": unique_speakers,
            "hide_text_default": True,
            "hide_options_only": False,
            "audio_note": "Tạm dùng giọng đọc trình duyệt vì audio gốc của nhóm này không khớp nội dung đề hiện tại.",
            "segments": segments,
        }

    return {
        "mode": "tts_segments",
        "part": part,
        "scope": "group",
        "group_label": range_label,
        "source_label": spk_label,
        "speakers": unique_speakers,
        "hide_text_default": True,
        "hide_options_only": False,
        "segments": segments,
    }


def attach_audio_to_questions(
    questions: list[dict[str, Any]],
    plan_dir: Path,
    *,
    default_pack_id: str | None = None,
) -> list[dict[str, Any]]:
    """Attach answer-free audio metadata in-place to Part 1-4 questions and return the list."""
    if not questions:
        return questions

    mp3_index = _build_embedded_audio_index(plan_dir)["by_qid"]
    ets_ts = _load_ets_timestamps(plan_dir)
    ets_tracks = ets_ts["tracks"]
    ets_by_qid = ets_ts["by_qid"]
    ets_by_group = ets_ts["by_group"]

    i = 0
    n = len(questions)
    while i < n:
        q = questions[i]
        part = str(q.get("part") or "")
        display_num = int(q.get("local_num") or q.get("global_num") or i + 1)

        if part == "Part 1":
            q["audio"] = _build_part1_audio(q, display_num)
            i += 1
            continue

        if part == "Part 2":
            qid = str(q.get("qid") or "")
            q["audio"] = _build_part2_audio(
                q,
                display_num,
                mp3_index.get(qid),
                ets_by_qid.get(qid),
                ets_tracks,
            )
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
                # Group consecutive Part 3/4 triplets from the same pack sharing the same transcript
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
                if audio_payload:
                    group_audio_id = f"aud_{pack_id}_{group[0].get('qid', i)}"
                    for idx_in_g, item in enumerate(group):
                        item["audio_group_id"] = group_audio_id
                        if idx_in_g == 0:
                            item["audio"] = audio_payload
            continue

        i += 1

    return questions


def attach_audio_to_pack(pack: dict[str, Any], plan_dir: Path) -> dict[str, Any]:
    """Attach Part 1-4 audio metadata to every section of a loaded practice pack."""
    pack_id = str(pack.get("id") or "")
    for sec in pack.get("sections") or []:
        qs = sec.get("questions")
        if isinstance(qs, list) and qs:
            attach_audio_to_questions(qs, plan_dir, default_pack_id=pack_id)
    return pack
