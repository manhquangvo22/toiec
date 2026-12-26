"""Pure Python 3.12 stdlib parser for TOEIC exercises, answer keys, study docs, and audio players.

Strictly read-only on ``toeic_plan/`` — never mutates any source data file.
Guarantees zero answer/transcript leakage from ``load_pack()``.
"""

from __future__ import annotations

import hashlib
import html
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import quote

from . import runtime_paths
from .markdown_render import render_inline, render_markdown

PLAN_DIR: Path = Path(__file__).resolve().parent.parent / "toeic_plan"
_DEFAULT_PART1_IMAGES_DIR: Path = Path(__file__).resolve().parent / "static" / "part1_images"
PART1_IMAGES_DIR: Path = _DEFAULT_PART1_IMAGES_DIR

ETS_TARGETS: dict[str, int] = {
    "Part 1": 30,
    "Part 2": 22,
    "Part 3": 26,
    "Part 4": 30,
    "Part 5": 25,
    "Part 6": 35,
    "Part 7": 60,
}

# Strict pack_id validation regex (blocks path traversal and arbitrary filenames)
_PACK_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")

# Whitelisted study guide markdown documents (ordered for UI presentation)
_DOC_SPECS: tuple[tuple[str, str, str], ...] = (
    (
        "study_plan",
        "study_plan.md",
        "Lộ trình học TOEIC L&R 6 tháng cá nhân hóa (30 phút/ngày T2–T6 + Full Test cuối tuần), mục tiêu 700/990.",
    ),
    (
        "personal_cheat_sheet",
        "personal_cheat_sheet.md",
        "Sổ tay công thức, bẫy ngữ pháp–từ vựng và chiến thuật phá bẫy tổng hợp từ lỗi sai thực tế.",
    ),
    (
        "weakness_report",
        "weakness_report.md",
        "Báo cáo kiểm tra dữ liệu và phân tích điểm yếu chi tiết theo từng Part (độ chính xác & tốc độ).",
    ),
    (
        "LITE_MODEL_HANDOFF",
        "LITE_MODEL_HANDOFF.md",
        "Bản tóm tắt hồ sơ & trạng thái học tập gọn nhẹ để bàn giao nhanh cho phiên học tiếp theo.",
    ),
)
_ALLOWED_DOCS: dict[str, tuple[str, str]] = {
    doc_id: (filename, desc) for doc_id, filename, desc in _DOC_SPECS
}

# Category display order for list_packs()
_CATEGORY_ORDER: dict[str, int] = {
    "Ôn tập SR": 0,
    "Tuần 1–10": 1,
    "Giai đoạn 2": 2,
    "Chuyên đề Part 1–7": 3,
    "Mock & Nước rút": 4,
    "Kho đề ETS 2025": 5,
    "Kho đề ETS 2024": 6,
    "Kho đề ETS 2023": 7,
    "Kho đề ETS 2022": 8,
    "Kho đề ETS 2021": 9,
    "Kho đề ETS 2020": 10,
    "Kho đề Tomato": 11,
    "Kho đề ETS": 12,
}

# ---------------------------------------------------------------------------
# Compiled regex patterns for robust TOEIC Markdown parsing
# ---------------------------------------------------------------------------

# Exercise question headers & options
_Q_HEADER_BRACKET_RE = re.compile(
    r"^\s*\*\*(?:(?:Câu|Q)\s*)?(\d+)\.?\s*\[`?([A-Z][A-Z0-9_]+)`?\]\*\*\s*(.*)$"
)
_Q_HEADER_TICK_RE = re.compile(
    r"^\s*\*\*(?:(?:Câu|Q)\s*)?(\d+)\.?\s+`([A-Z][A-Z0-9_]+)`\*\*\s*(.*)$"
)
_Q_HEADER_HEADING_RE = re.compile(
    r"^\s*#{3,5}\s+(?:(?:Câu|Q)\s*)?(\d+)\.?\s+\[?`?([A-Z][A-Z0-9_]+)`?\]?\s*(.*)$"
)
_OPT_PAREN_RE = re.compile(r"^\s*(?:[-*]\s*)?(?:\*\*)?\(([A-D])\)(?:\*\*)?\s+(.*\S)\s*$")
_OPT_DOT_RE = re.compile(r"^\s*(?:[-*]\s*)?(?:\*\*)?([A-D])\.(?:\*\*)?\s+(.*\S)\s*$")

# Exercise heading helpers
_QUESTIONS_ONLY_HDR_RE = re.compile(r"^#{3,4}\s+Questions?\b", re.IGNORECASE)
_SUBSEC_CONTAINER_RE = re.compile(r"^###\s+Ph[ầa]n\s+\d+[A-Z]\b", re.IGNORECASE)

# Part detection helpers
_PART_MENTION_RE = re.compile(r"\bPart\s*([1-7])\b", re.IGNORECASE)
# Only match explicit _P[1-7]_ segment inside QID (avoids Phase prefixes like P2_V1_ or P4S_)
_ID_INTERNAL_PART_RE = re.compile(r"_P([1-7])(?:_|\d|$)", re.IGNORECASE)
_ID_START_PART_PREFIXES: tuple[tuple[str, str], ...] = (
    ("P1_", "Part 1"),
    ("P2B_", "Part 2"),
    ("P3A_", "Part 3"),
    ("P5G_", "Part 5"),
    ("P7S_", "Part 7"),
    ("P7D_", "Part 7"),
    ("P7I_", "Part 7"),
    ("P7T_", "Part 7"),
)

# Answer file Section I (Quick Answer Key)
_TABLE_SEP_LINE_RE = re.compile(r"^\|[\s:\-|]+\|$")
_INLINE_QID_ANS_RE = re.compile(
    r"`([A-Z][A-Z0-9_]+)`\s*(?:[:—–\-]\s*)?\*{1,2}\(?([A-D])\)?\*{1,2}"
)
_SEQ_NUM_ANS_RE = re.compile(r"(?<!\d)(\d+)\.\s*\*{1,2}\(?([A-D])\)?\*{1,2}")
_EXPLICIT_BULLET_ANS_RE = re.compile(
    r"^[-*]\s*(?:\d+\.\s*)?\[?`([A-Z][A-Z0-9_]+)`\]?\s*[:—–\-]\s*\*{0,2}\(?([A-D])\)?\*{0,2}"
)

# Answer file Section II (Detailed Explanations & Transcripts)
_DETAIL_HDR_SAME_LINE_RE = re.compile(
    r"^\s*#{3,6}\s+(?:(?:Câu|Q)\s*)?(\d+)\.?\s+\[?`?([A-Z][A-Z0-9_]+)`?\]?"
    r"(?:\s*\([^)]*\))?\s*"
    r"[—–\-:]\s*Đáp án(?: đúng)?\s*:\s*\*{0,2}\(?([A-D])\)?\*{0,2}\s*(.*)$",
    re.IGNORECASE,
)
_DETAIL_HDR_BOLD_SAME_LINE_RE = re.compile(
    r"^\s*\*\*(?:(?:Câu|Q)\s*)?(\d+)\.?\s*\[?`?([A-Z][A-Z0-9_]+)`?\]?"
    r"(?:\s*\([^)]*\))?\*\*\s*"
    r"[—–\-:]\s*Đáp án(?: đúng)?\s*:\s*\*{0,2}\(?([A-D])\)?\*{0,2}\s*(.*)$",
    re.IGNORECASE,
)
_DETAIL_HDR_ONLY_RE = re.compile(
    r"^\s*(?:#{3,6}\s+|\*\*)(?:(?:Câu|Q)\s*)?(\d+)\.?\s+\[?`?([A-Z][A-Z0-9_]+)`?\]?"
    r"(?:\s*\([^)]*\))?\*{0,2}\s*$"
)
_DETAIL_ANS_BULLET_RE = re.compile(
    r"^\s*[-*]\s*\*\*Đáp án(?: đúng)?\s*:\*\*\s*\*{0,2}\(?([A-D])\)?\*{0,2}\s*(.*)$",
    re.IGNORECASE,
)
_DANG_CAU_RE = re.compile(
    r"^\s*[-*]\s*\*\*Dạng câu(?: hỏi)?\s*:\*\*\s*(.+)$",
    re.IGNORECASE,
)
_TRANSCRIPT_SUBHDR_RE = re.compile(
    r"^#{3,5}\s+(?:Transcript|Audio\s+Script|Dịch\s+nghĩa|Bản\s+dịch|"
    r"Bảng\s+(?:đối\s+chiếu|tham\s+chiếu)|Graphic)\b",
    re.IGNORECASE,
)
_GROUP_HEADING_RE = re.compile(
    r"^#{3,4}\s+.*?\b(?:Conversation|Hội\s+thoại|Talk|Bài\s+nói|Tin\s+nhắn\s+thoại|"
    r"Double\s+Passage|Triple\s+Passage|Passage|Text\s+\d+|Đoạn\s+\d+|Memo\s+\d+|"
    r"Bản\s+dịch\s+tiếng\s+Việt)\b",
    re.IGNORECASE,
)
_TRANSCRIPT_CONTENT_RE = re.compile(
    r"Transcript|Audio\s+Script|Speakers:|Dịch\s+nghĩa|Bản\s+dịch|Đoạn\s+văn|"
    r"Bối\s+cảnh|\*\*Woman|\*\*Man|\*\*Speaker",
    re.IGNORECASE,
)

# Audio player HTML title extraction
_HTML_TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)

# Source document listing & validation helpers
_ALLOWED_SOURCE_SUFFIXES: frozenset[str] = frozenset({".pdf", ".md"})
_SOURCE_GROUP_ORDER: dict[str, int] = {
    "Bộ đề": 0,
    "Khóa đáp án 5 đề": 1,
    "Bản OCR Markdown có thể chỉnh sửa": 2,
    "Đáp án và giải thích Part 5–6": 3,
    "Đáp án Part 7": 4,
    "Tài liệu nguồn khác": 5,
}
_SOURCE_OCR_TEST_RE = re.compile(r"^Zenlish-2020-Test(\d+)\.md$")
_SOURCE_PART56_RE = re.compile(r"^Zenlish-Part56-Test(\d+)\.pdf$")
_SOURCE_PART7_RE = re.compile(r"^Zenlish-Part7-Test(\d+)\.pdf$")


# ---------------------------------------------------------------------------
# Internal immutable-style data structures & mtime cache
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class _ExerciseQuestion:
    global_num: int
    local_num: int
    qid: str
    stem: str
    options: tuple[tuple[str, str], ...]
    section_idx: int
    section_title: str
    part: str
    context: str


@dataclass(frozen=True)
class _ExerciseSection:
    index: int
    title: str
    part_hint: str | None
    questions: tuple[_ExerciseQuestion, ...]


@dataclass(frozen=True)
class _ExercisePack:
    pack_id: str
    path: Path
    title: str
    intro_md: str
    sections: tuple[_ExerciseSection, ...]
    questions: tuple[_ExerciseQuestion, ...]


@dataclass(frozen=True)
class _DetailedAnswer:
    qid: str
    letter: str
    answer_text: str
    dang_cau: str
    part_hint: str | None
    explanation_md: str
    transcript_md: str


@dataclass(frozen=True)
class _AnswerPack:
    path: Path
    details: dict[str, _DetailedAnswer]
    detail_order: tuple[str, ...]
    explicit_quick: dict[str, str]
    seq_quick: tuple[str, ...]
    quick_dang_cau: dict[str, str]


# Mtime-keyed parse caches: (resolved_path_str, mtime_ns, size) -> parsed dataclass
_EX_CACHE: dict[tuple[str, int, int], _ExercisePack] = {}
_ANS_CACHE: dict[tuple[str, int, int], _AnswerPack] = {}
_JSON_PACK_CACHE: dict[tuple[str, int, int], tuple[_ExercisePack, _AnswerPack, str]] = {}


# ---------------------------------------------------------------------------
# Part detection, categorization, and validation helpers
# ---------------------------------------------------------------------------

def _validate_pack_id(pack_id: str) -> str:
    """Strictly validate ``pack_id`` against ``[A-Za-z0-9_-]+``."""
    if not isinstance(pack_id, str) or not _PACK_ID_RE.fullmatch(pack_id):
        raise FileNotFoundError(f"Invalid or unknown pack_id: {pack_id!r}")
    return pack_id


def _resolve_packs_dir(plan_dir: Path) -> Path | None:
    """Return resolved ``plan_dir / 'packs'`` only if it is a real, contained directory."""
    base = plan_dir.resolve()
    raw_dir = base / "packs"
    if raw_dir.is_symlink() or not raw_dir.is_dir():
        return None
    resolved_dir = raw_dir.resolve()
    if not resolved_dir.is_relative_to(base):
        return None
    return resolved_dir


def _resolve_json_pack_path(pack_id: str, plan_dir: Path) -> Path | None:
    """Resolve ``plan_dir / 'packs' / f'{pack_id}.json'`` safely, rejecting symlinks/escapes."""
    _validate_pack_id(pack_id)
    packs_dir = _resolve_packs_dir(plan_dir)
    if packs_dir is None:
        return None
    raw_candidate = packs_dir / f"{pack_id}.json"
    if raw_candidate.is_symlink():
        return None
    resolved = raw_candidate.resolve()
    if resolved.parent != packs_dir or resolved.suffix.lower() != ".json" or not resolved.is_file():
        return None
    return resolved


def _resolve_pack_paths(pack_id: str, plan_dir: Path) -> tuple[Path, Path]:
    """Validate ``pack_id`` and resolve exercise + answer paths safely within ``plan_dir``."""
    _validate_pack_id(pack_id)
    base = plan_dir.resolve()
    ex_path = (base / f"{pack_id}_exercises.md").resolve()
    if ex_path.parent != base or not ex_path.is_file():
        raise FileNotFoundError(f"Exercise pack not found: {pack_id!r}")
    ans_path = (base / f"{pack_id}_answers_and_explanations.md").resolve()
    if ans_path.parent != base:
        raise FileNotFoundError(f"Invalid answer path for pack: {pack_id!r}")
    return ex_path, ans_path


def _parse_json_pack_file(path: Path) -> tuple[_ExercisePack, _AnswerPack, str]:
    """Parse a structured ``packs/<pack_id>.json`` question bank file with mtime caching."""
    resolved = path.resolve()
    stat = resolved.stat()
    cache_key = (str(resolved), stat.st_mtime_ns, stat.st_size)
    cached = _JSON_PACK_CACHE.get(cache_key)
    if cached is not None:
        return cached

    raw = json.loads(resolved.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"JSON pack must be an object: {resolved.name}")

    pack_id = str(raw.get("id") or resolved.stem).strip()
    _validate_pack_id(pack_id)
    file_title = str(raw.get("title") or pack_id).strip()
    intro_md = str(raw.get("intro_md") or "").strip()
    category = str(raw.get("category") or "").strip() or _categorize_pack(pack_id)

    sections: list[_ExerciseSection] = []
    all_questions: list[_ExerciseQuestion] = []
    details: dict[str, _DetailedAnswer] = {}
    detail_order: list[str] = []
    explicit_quick: dict[str, str] = {}
    seq_quick: list[str] = []
    quick_dang_cau: dict[str, str] = {}

    raw_sections = raw.get("sections")
    if not isinstance(raw_sections, list):
        raise ValueError(f"JSON pack 'sections' must be a list: {resolved.name}")

    for sec_idx, raw_sec in enumerate(raw_sections, start=1):
        if not isinstance(raw_sec, dict):
            continue
        sec_title = str(raw_sec.get("title") or f"Section {sec_idx}").strip()
        sec_part_hint = str(raw_sec.get("part_hint") or "").strip() or _detect_part_from_text(sec_title)
        raw_qs = raw_sec.get("questions")
        if not isinstance(raw_qs, list):
            continue

        sec_qs: list[_ExerciseQuestion] = []
        for q_pos, raw_q in enumerate(raw_qs, start=1):
            if not isinstance(raw_q, dict):
                continue
            qid = str(raw_q.get("qid") or "").strip()
            if not qid:
                continue
            local_num = int(raw_q.get("local_num") or q_pos)
            stem = str(raw_q.get("stem") or "").strip()
            context_md = str(raw_q.get("context_md") or "").strip()

            raw_opts = raw_q.get("options")
            opt_map: dict[str, str] = {}
            if isinstance(raw_opts, dict):
                for k in ("A", "B", "C", "D"):
                    val = raw_opts.get(k)
                    if isinstance(val, str) and val.strip():
                        opt_map[k] = val.strip()
            elif isinstance(raw_opts, list):
                for item in raw_opts:
                    if isinstance(item, dict):
                        k = str(item.get("key") or "").strip().upper()
                        v = str(item.get("text") or "").strip()
                        if k in ("A", "B", "C", "D") and v:
                            opt_map[k] = v
            ordered_opts = tuple((k, opt_map[k]) for k in ("A", "B", "C", "D") if k in opt_map)

            part_raw = str(raw_q.get("part") or "").strip()
            part = (
                part_raw
                if re.fullmatch(r"Part [1-7]", part_raw)
                else _infer_question_part(
                    qid=qid,
                    options=opt_map,
                    sub_heading="",
                    section_title=sec_title,
                    file_title=file_title,
                    context=context_md,
                )
            )

            q_obj = _ExerciseQuestion(
                global_num=len(all_questions) + 1,
                local_num=local_num,
                qid=qid,
                stem=stem,
                options=ordered_opts,
                section_idx=len(sections) + 1,
                section_title=sec_title,
                part=part,
                context=context_md,
            )
            sec_qs.append(q_obj)
            all_questions.append(q_obj)

            letter = _normalize_chosen_letter(raw_q.get("correct", ""))
            ans_text = str(raw_q.get("answer_text") or "").strip()
            if not ans_text and letter and letter in opt_map:
                ans_text = opt_map[letter]
            dang_cau = str(raw_q.get("dang_cau") or "").strip()
            expl_md = str(raw_q.get("explanation_md") or "").strip()
            tr_md = str(raw_q.get("transcript_md") or "").strip()

            if letter:
                explicit_quick[qid] = letter
                seq_quick.append(letter)
                if dang_cau:
                    quick_dang_cau[qid] = dang_cau
                details[qid] = _DetailedAnswer(
                    qid=qid,
                    letter=letter,
                    answer_text=ans_text,
                    dang_cau=dang_cau,
                    part_hint=part,
                    explanation_md=expl_md,
                    transcript_md=tr_md,
                )
                detail_order.append(qid)

        if sec_qs:
            sections.append(
                _ExerciseSection(
                    index=len(sections) + 1,
                    title=sec_title,
                    part_hint=sec_part_hint,
                    questions=tuple(sec_qs),
                )
            )

    ex_pack = _ExercisePack(
        pack_id=pack_id,
        path=resolved,
        title=file_title,
        intro_md=intro_md,
        sections=tuple(sections),
        questions=tuple(all_questions),
    )
    ans_pack = _AnswerPack(
        path=resolved,
        details=details,
        detail_order=tuple(detail_order),
        explicit_quick=explicit_quick,
        seq_quick=tuple(seq_quick),
        quick_dang_cau=quick_dang_cau,
    )
    result = (ex_pack, ans_pack, category)
    _JSON_PACK_CACHE[cache_key] = result
    return result


def _load_pack_source(
    pack_id: str,
    plan_dir: Path,
) -> tuple[_ExercisePack, _AnswerPack | None]:
    """Load parsed ``(_ExercisePack, _AnswerPack | None)`` from Markdown pair or JSON pack."""
    _validate_pack_id(pack_id)
    base = plan_dir.resolve()
    ex_path = (base / f"{pack_id}_exercises.md").resolve()
    if ex_path.parent == base and ex_path.is_file():
        ans_path = (base / f"{pack_id}_answers_and_explanations.md").resolve()
        if ans_path.parent != base:
            raise FileNotFoundError(f"Invalid answer path for pack: {pack_id!r}")
        ex_pack = _parse_exercise_file(ex_path)
        ans_pack = _parse_answer_file(ans_path) if ans_path.is_file() else None
        return ex_pack, ans_pack

    json_path = _resolve_json_pack_path(pack_id, plan_dir)
    if json_path is not None:
        ex_pack, ans_pack, _ = _parse_json_pack_file(json_path)
        return ex_pack, ans_pack if ans_pack.details else None

    raise FileNotFoundError(f"Exercise pack not found: {pack_id!r}")


def _detect_part_from_text(text: str) -> str | None:
    """Return ``'Part N'`` if text mentions exactly one unique TOEIC Part (1..7)."""
    matches = _PART_MENTION_RE.findall(text or "")
    unique: list[str] = []
    for m in matches:
        p = f"Part {m}"
        if p not in unique:
            unique.append(p)
    return unique[0] if len(unique) == 1 else None


def _infer_question_part(
    qid: str,
    options: dict[str, str],
    sub_heading: str,
    section_title: str,
    file_title: str,
    context: str,
) -> str:
    """Infer TOEIC Part (``'Part 1'``..``'Part 7'``) accurately across all pack formats."""
    # 1. Explicit single Part mention in immediate sub-heading (e.g. "### Phần 3A — Part 2:")
    p = _detect_part_from_text(sub_heading)
    if p:
        return p

    # 2. Internal _P[1-7]_ marker inside QID (e.g. P2_P3_Q01, P2_P4_Q01, W5_P6_Q01)
    m_internal = _ID_INTERNAL_PART_RE.search(qid)
    if m_internal:
        return f"Part {m_internal.group(1)}"

    # 3. 3-option A/B/C questions are always TOEIC Part 2
    if set(options.keys()) == {"A", "B", "C"}:
        return "Part 2"

    # 4. Explicit single Part mention in section heading (e.g. "## PHẦN 1B — LISTENING PART 3")
    p = _detect_part_from_text(section_title)
    if p:
        return p

    # 5. Sub-heading listening genre cues
    sub_low = (sub_heading or "").lower()
    if "conversation" in sub_low or "hội thoại" in sub_low:
        return "Part 3"
    if any(
        kw in sub_low
        for kw in (
            "talk",
            "telephone message",
            "tin nhắn thoại",
            "bài nói",
            "announcement",
            "broadcast",
            "guided tour",
            "news report",
            "excerpt from a meeting",
            "tour information",
        )
    ):
        return "Part 4"

    # 6. Explicit single Part mention in file title (e.g. Part 1 diagnostic, Phase 2 Part 5 vocab)
    p = _detect_part_from_text(file_title)
    if p:
        return p

    # 7. Unambiguous start-of-ID prefixes (never ambiguous Phase prefixes like P2_ / P4S_)
    qid_up = qid.upper()
    for prefix, part_label in _ID_START_PART_PREFIXES:
        if qid_up.startswith(prefix):
            return part_label

    # 8. Mixed reading section heuristics based on context presence & Part 6 blank markers
    if context:
        combined_low = f"{sub_heading} {section_title}".lower()
        if re.search(r"—\s*\[\d+\]\s*—|\[\d+\]", context) and not any(
            w in combined_low
            for w in ("part 7", "single passage", "double passage", "triple passage")
        ):
            return "Part 6"
        return "Part 7"

    return "Part 5"


def _categorize_pack(pack_id: str) -> str:
    """Group ``pack_id`` into one of the Vietnamese UI categories."""
    low = pack_id.lower()
    if low.startswith("sr_") or "review" in low:
        return "Ôn tập SR"
    if re.fullmatch(r"week\d+", low):
        return "Tuần 1–10"
    if low.startswith("phase2_"):
        return "Giai đoạn 2"
    if low.startswith(("mock_", "phase4_")) or "sprint" in low or "final" in low:
        return "Mock & Nước rút"
    m_ets = re.match(r"^ets(20\d{2})_", low)
    if m_ets:
        return f"Kho đề ETS {m_ets.group(1)}"
    if low.startswith("tomato_"):
        return "Kho đề Tomato"
    if low.startswith("ets"):
        return "Kho đề ETS"
    return "Chuyên đề Part 1–7"


def _pack_sort_key(pack_id: str, category: str) -> tuple[int, int, str]:
    """Natural sort key grouping by category and sorting weeks/tests/parts numerically."""
    cat_rank = _CATEGORY_ORDER.get(category, 99)
    low = pack_id.lower()
    m_week = re.fullmatch(r"week(\d+)", low)
    if m_week:
        return (cat_rank, int(m_week.group(1)), pack_id)
    m_test = re.search(r"(?:_|^)(?:test|t)(\d+)(?:_|$)", low)
    if m_test:
        return (cat_rank, int(m_test.group(1)), pack_id)
    m_part = re.search(r"part(\d+)", low)
    if m_part:
        return (cat_rank, int(m_part.group(1)), pack_id)
    return (cat_rank, 999, pack_id)


def _part_sort_key(part: str) -> tuple[int, str]:
    """Sort TOEIC parts naturally as Part 1 .. Part 7."""
    m = _PART_MENTION_RE.search(part)
    return (int(m.group(1)) if m else 99, part)


# ---------------------------------------------------------------------------
# Exercise Markdown parser
# ---------------------------------------------------------------------------

def _is_meaningful_context(lines: list[str]) -> bool:
    """Return True if accumulated lines contain a genuine reading passage or graphic table."""
    non_empty = [ln.strip() for ln in lines if ln.strip() and ln.strip() != "---"]
    if not non_empty:
        return False

    for ln in non_empty:
        if ln.startswith(">"):
            if any(
                kw in ln
                for kw in (
                    "Nguyên tắc làm bài",
                    "Cách luyện chuẩn",
                    "Directions:",
                    "Mục tiêu tốc độ",
                    "Mục tiêu theo",
                )
            ):
                continue
            return True
        if ln.startswith("|") and "|" in ln[1:]:
            return True
        if ln.startswith("```"):
            return True
    return False


def _clean_context_lines(lines: list[str]) -> str:
    """Trim leading/trailing blank lines and standalone horizontal rules from context buffer."""
    cleaned = list(lines)
    while cleaned and (not cleaned[0].strip() or cleaned[0].strip() == "---"):
        cleaned.pop(0)
    while cleaned and (not cleaned[-1].strip() or cleaned[-1].strip() == "---"):
        cleaned.pop()
    return "\n".join(cleaned).strip()


def _parse_exercise_file(path: Path) -> _ExercisePack:
    """Parse an ETS-style TOEIC ``*_exercises.md`` file with mtime caching."""
    resolved = path.resolve()
    stat = resolved.stat()
    cache_key = (str(resolved), stat.st_mtime_ns, stat.st_size)
    cached = _EX_CACHE.get(cache_key)
    if cached is not None:
        return cached

    text = resolved.read_text(encoding="utf-8")
    lines = text.splitlines()

    pack_id = resolved.name[: -len("_exercises.md")] if resolved.name.endswith("_exercises.md") else resolved.stem

    # Extract H1 title and intro markdown before the first ## section
    file_title = pack_id
    intro_lines: list[str] = []
    seen_h1 = False
    for ln in lines:
        if ln.startswith("## ") and not ln.startswith("### "):
            break
        if ln.startswith("# ") and not ln.startswith("## ") and not seen_h1:
            file_title = ln[2:].strip()
            seen_h1 = True
            continue
        if seen_h1:
            intro_lines.append(ln)
    intro_md = _clean_context_lines(intro_lines)

    raw_sections: list[tuple[str, list[_ExerciseQuestion]]] = []
    cur_sec_title = file_title
    cur_sec_qs: list[_ExerciseQuestion] = []
    cur_sub_heading = ""
    context_buf: list[str] = []
    saw_q_since_context = False

    questions: list[_ExerciseQuestion] = []

    # Mutable state for the question currently being collected
    cur_local_num: int | None = None
    cur_qid: str = ""
    cur_stem_parts: list[str] = []
    cur_options: dict[str, str] = {}
    cur_context: str = ""

    def flush_section() -> None:
        nonlocal cur_sec_qs
        if cur_sec_qs:
            raw_sections.append((cur_sec_title, cur_sec_qs))
            cur_sec_qs = []

    def finalize_question() -> None:
        nonlocal cur_local_num, cur_qid, cur_stem_parts, cur_options, cur_context
        if cur_local_num is None:
            return
        stem = " ".join(p for p in cur_stem_parts if p).strip()
        part = _infer_question_part(
            qid=cur_qid,
            options=cur_options,
            sub_heading=cur_sub_heading,
            section_title=cur_sec_title,
            file_title=file_title,
            context=cur_context,
        )
        ordered_opts = tuple(
            (k, cur_options[k]) for k in ("A", "B", "C", "D") if k in cur_options
        )
        q_obj = _ExerciseQuestion(
            global_num=len(questions) + 1,
            local_num=cur_local_num,
            qid=cur_qid,
            stem=stem,
            options=ordered_opts,
            section_idx=len(raw_sections) + 1,
            section_title=cur_sec_title,
            part=part,
            context=cur_context,
        )
        cur_sec_qs.append(q_obj)
        questions.append(q_obj)
        cur_local_num = None
        cur_qid = ""
        cur_stem_parts = []
        cur_options = {}
        cur_context = ""

    for ln in lines:
        stripped = ln.strip()

        # Major section heading (## ...)
        if ln.startswith("## ") and not ln.startswith("### "):
            finalize_question()
            flush_section()
            cur_sec_title = ln[3:].strip()
            cur_sub_heading = ""
            context_buf = []
            saw_q_since_context = False
            continue

        # Question header line (checked BEFORE ###/#### so heading-style questions still work)
        m_q = (
            _Q_HEADER_BRACKET_RE.match(ln)
            or _Q_HEADER_TICK_RE.match(ln)
            or _Q_HEADER_HEADING_RE.match(ln)
        )
        if m_q:
            finalize_question()
            cur_local_num = int(m_q.group(1))
            cur_qid = m_q.group(2).strip()
            init_stem = m_q.group(3).strip()
            cur_stem_parts = [init_stem] if init_stem else []
            cur_options = {}
            cur_context = (
                _clean_context_lines(context_buf)
                if _is_meaningful_context(context_buf)
                else ""
            )
            saw_q_since_context = True
            continue

        # Sub-heading / Passage / Conversation / Talk heading (### ...)
        if ln.startswith("### ") and not ln.startswith("#### "):
            finalize_question()
            # Do not clobber cur_sub_heading with a pure "### Questions (...)" divider
            is_q_divider = bool(
                _QUESTIONS_ONLY_HDR_RE.match(ln) and "refer to" not in ln.lower()
            )
            if not is_q_divider:
                cur_sub_heading = ln[4:].strip()
            if saw_q_since_context:
                context_buf = [] if is_q_divider else [ln]
                saw_q_since_context = False
            else:
                if not is_q_divider:
                    context_buf.append(ln)
            continue

        # Sub-passage heading (#### ...)
        if ln.startswith("#### ") and not ln.startswith("##### "):
            finalize_question()
            is_q_divider = bool(
                _QUESTIONS_ONLY_HDR_RE.match(ln) and "refer to" not in ln.lower()
            )
            if saw_q_since_context:
                context_buf = [] if is_q_divider else [ln]
                saw_q_since_context = False
            elif not is_q_divider:
                # If prior context_buf only held a Part sub-section container (e.g. "### Phần 3B — Part 7")
                # with no passage body yet, replace it so Đoạn 1 stays crisp like Đoạn 2..4.
                if (
                    not _is_meaningful_context(context_buf)
                    and any(_SUBSEC_CONTAINER_RE.match(x) for x in context_buf)
                ):
                    context_buf = [ln]
                else:
                    context_buf.append(ln)
            continue

        # Inside a question: collect stem continuation lines and options
        if cur_local_num is not None:
            m_opt = _OPT_PAREN_RE.match(ln) or _OPT_DOT_RE.match(ln)
            if m_opt:
                cur_options[m_opt.group(1).upper()] = m_opt.group(2).strip()
                continue
            if stripped == "---":
                finalize_question()
                continue
            if not stripped:
                if cur_options:
                    finalize_question()
                continue
            if not cur_options:
                # Strip leading '>' for Part 1 photo description quote lines inside question stem
                stem_line = re.sub(r"^>\s*", "", stripped)
                if stem_line:
                    cur_stem_parts.append(stem_line)
            else:
                last_key = list(cur_options.keys())[-1]
                cur_options[last_key] = f"{cur_options[last_key]} {stripped}".strip()
            continue

        # Outside a question: accumulate context lines (passages, blockquotes, graphic tables)
        if not saw_q_since_context:
            context_buf.append(ln)

    finalize_question()
    flush_section()

    # Rebuild immutable ExerciseSection objects with normalized 1-based section indices
    sections: list[_ExerciseSection] = []
    all_questions: list[_ExerciseQuestion] = []
    for idx, (sec_title, sec_qs) in enumerate(raw_sections, start=1):
        fixed_qs = tuple(
            _ExerciseQuestion(
                global_num=q.global_num,
                local_num=q.local_num,
                qid=q.qid,
                stem=q.stem,
                options=q.options,
                section_idx=idx,
                section_title=q.section_title,
                part=q.part,
                context=q.context,
            )
            for q in sec_qs
        )
        all_questions.extend(fixed_qs)
        sections.append(
            _ExerciseSection(
                index=idx,
                title=sec_title,
                part_hint=_detect_part_from_text(sec_title),
                questions=fixed_qs,
            )
        )

    pack = _ExercisePack(
        pack_id=pack_id,
        path=resolved,
        title=file_title,
        intro_md=intro_md,
        sections=tuple(sections),
        questions=tuple(all_questions),
    )
    _EX_CACHE[cache_key] = pack
    return pack


# ---------------------------------------------------------------------------
# Answer & Explanation Markdown parser
# ---------------------------------------------------------------------------

def _extract_quick_key_entries(
    sec1_text: str,
) -> tuple[dict[str, str], list[str], dict[str, str]]:
    """Extract Quick Answer Key entries from Section I across all formatting variants.

    Handles:
    - Markdown tables (with ``Mã câu`` / ``ID``, ``Đáp án`` / ``Answer``, optional ``Dạng câu``)
    - Inline QID-letter pairs (e.g. `` `P2_P4_Q01` **C** · `P2_P4_Q02` **A** `` or
      ``1. `P7T_Q01`: **C**``)
    - Sequential numbered keys (e.g. ``1. **B** · 2. **A** · 3. **C**``)
    - Explicit-ID bullets (e.g. ``- `W2_D08_Q01`: **B**``)

    Returns:
        ``(explicit_map, sequential_letters, quick_dang_cau)``
    """
    explicit_map: dict[str, str] = {}
    seq_letters: list[str] = []
    quick_dang_cau: dict[str, str] = {}

    lines = sec1_text.splitlines()
    i = 0
    while i < len(lines):
        ln = lines[i].strip()

        # 1. Markdown table block
        if (
            ln.startswith("|")
            and i + 1 < len(lines)
            and _TABLE_SEP_LINE_RE.match(lines[i + 1].strip())
        ):
            headers = [h.strip().lower() for h in ln.strip("|").split("|")]
            id_col: int | None = None
            ans_col: int | None = None
            dang_col: int | None = None
            for col_i, h in enumerate(headers):
                if id_col is None and ("mã câu" in h or h == "id" or "question id" in h):
                    id_col = col_i
                if (
                    ans_col is None
                    and ("đáp án" in h or "answer" in h)
                    and "gốc" not in h
                    and "cũ" not in h
                    and "chọn" not in h
                ):
                    ans_col = col_i
                if dang_col is None and ("dạng câu" in h or "trọng tâm" in h or "loại câu" in h):
                    dang_col = col_i

            i += 2  # skip header + separator
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if id_col is not None and ans_col is not None and max(id_col, ans_col) < len(cells):
                    id_m = re.search(r"`?([A-Z][A-Z0-9_]+)`?", cells[id_col])
                    ans_m = re.search(r"\*{0,2}\(?([A-D])\)?\*{0,2}", cells[ans_col])
                    if id_m and ans_m:
                        qid = id_m.group(1)
                        letter = ans_m.group(1).upper()
                        explicit_map[qid] = letter
                        seq_letters.append(letter)
                        if dang_col is not None and dang_col < len(cells) and cells[dang_col]:
                            quick_dang_cau[qid] = cells[dang_col]
                elif ans_col is not None and ans_col < len(cells):
                    ans_m = re.search(r"\*{0,2}\(?([A-D])\)?\*{0,2}", cells[ans_col])
                    if ans_m:
                        seq_letters.append(ans_m.group(1).upper())
                i += 1
            continue

        # Skip blockquotes, headings, and summary notes outside tables
        if not ln or ln.startswith((">", "#", "---")):
            i += 1
            continue

        # 2. Inline explicit QID + letter pairs (e.g. `P2_P4_Q01` **C** · `P2_P4_Q02` **A**)
        inline_hits = _INLINE_QID_ANS_RE.findall(ln)
        if inline_hits:
            for qid, letter in inline_hits:
                up = letter.upper()
                explicit_map[qid] = up
                seq_letters.append(up)
            i += 1
            continue

        # 3. Numbered sequential key format (e.g. "1. **B** · 2. **A** · 3. **C**")
        num_hits = _SEQ_NUM_ANS_RE.findall(ln)
        if num_hits:
            for _, letter in num_hits:
                seq_letters.append(letter.upper())
            i += 1
            continue

        # 4. Single explicit-ID bullet (e.g. "- `W2_D08_Q01`: **B**")
        id_hit = _EXPLICIT_BULLET_ANS_RE.match(ln)
        if id_hit:
            qid, letter = id_hit.group(1), id_hit.group(2).upper()
            explicit_map[qid] = letter
            seq_letters.append(letter)

        i += 1

    return explicit_map, seq_letters, quick_dang_cau


def _clean_answer_text(raw: str) -> str:
    """Strip surrounding Markdown emphasis/backticks from an answer text snippet."""
    cleaned = raw.strip()
    if cleaned.startswith("**") and cleaned.endswith("**") and len(cleaned) >= 4:
        cleaned = cleaned[2:-2].strip()
    elif cleaned.endswith("**") and "**" not in cleaned[:-2]:
        cleaned = cleaned[:-2].strip()
    cleaned = cleaned.strip("`").strip()
    return cleaned


def _extract_transcript_if_meaningful(lines: list[str]) -> str:
    """Return cleaned transcript/translation Markdown if lines contain real content."""
    cleaned = list(lines)
    while cleaned and (not cleaned[-1].strip() or cleaned[-1].strip() == "---"):
        cleaned.pop()
    while cleaned and (not cleaned[0].strip() or cleaned[0].strip() == "---"):
        cleaned.pop(0)
    if len(cleaned) <= 1:
        return ""
    joined = "\n".join(cleaned).strip()
    if _TRANSCRIPT_CONTENT_RE.search(joined):
        return joined
    # Fallback: at least one blockquote line or >= 2 body lines below heading
    body_lines = [ln for ln in cleaned[1:] if ln.strip() and ln.strip() != "---"]
    if any(ln.strip().startswith(">") for ln in body_lines):
        return joined
    return ""


def _parse_answer_file(path: Path) -> _AnswerPack:
    """Parse any ``*_answers_and_explanations.md`` file with mtime caching."""
    resolved = path.resolve()
    stat = resolved.stat()
    cache_key = (str(resolved), stat.st_mtime_ns, stat.st_size)
    cached = _ANS_CACHE.get(cache_key)
    if cached is not None:
        return cached

    text = resolved.read_text(encoding="utf-8")

    # Split Section I (Quick Answer Key) and Section II (Detailed Explanations)
    m_sec2 = re.search(r"^##\s+II\b.*$", text, re.MULTILINE)
    if m_sec2:
        sec1_text = text[: m_sec2.start()]
        sec2_full = text[m_sec2.start() :]
    else:
        sec1_text = ""
        sec2_full = text

    # Trim Section III (rubric / SR commands) if present
    m_sec3 = re.search(r"^##\s+III\b.*$", sec2_full, re.MULTILINE)
    sec2_text = sec2_full[: m_sec3.start()] if m_sec3 else sec2_full

    explicit_quick, seq_quick, quick_dang_cau = _extract_quick_key_entries(sec1_text)

    details: dict[str, _DetailedAnswer] = {}
    detail_order: list[str] = []

    lines = sec2_text.splitlines()
    cur_group_transcript_lines: list[str] = []
    in_transcript_group = False

    cur_qid: str | None = None
    cur_letter: str = ""
    cur_ans_text: str = ""
    cur_dang_cau: str = ""
    cur_part_hint: str | None = None
    cur_block_lines: list[str] = []
    cur_transcript_snapshot: str = ""
    cur_sec_part_hint: str | None = None

    def flush_detail() -> None:
        nonlocal cur_qid, cur_letter, cur_ans_text, cur_dang_cau
        nonlocal cur_part_hint, cur_block_lines, cur_transcript_snapshot
        if cur_qid is None:
            return
        details[cur_qid] = _DetailedAnswer(
            qid=cur_qid,
            letter=cur_letter.upper(),
            answer_text=_clean_answer_text(cur_ans_text),
            dang_cau=cur_dang_cau.strip(),
            part_hint=cur_part_hint or cur_sec_part_hint,
            explanation_md="\n".join(cur_block_lines).strip(),
            transcript_md=cur_transcript_snapshot.strip(),
        )
        detail_order.append(cur_qid)
        cur_qid = None
        cur_letter = ""
        cur_ans_text = ""
        cur_dang_cau = ""
        cur_part_hint = None
        cur_block_lines = []
        cur_transcript_snapshot = ""

    for ln in lines:
        # 1. Check detailed question headings FIRST (supports ###..###### and bold **N. `QID`**)
        m_same = _DETAIL_HDR_SAME_LINE_RE.match(ln) or _DETAIL_HDR_BOLD_SAME_LINE_RE.match(ln)
        if m_same:
            flush_detail()
            in_transcript_group = False
            cur_qid = m_same.group(2).strip()
            cur_letter = m_same.group(3).upper()
            cur_ans_text = m_same.group(4).strip()
            cur_block_lines = [ln]
            cur_transcript_snapshot = _extract_transcript_if_meaningful(cur_group_transcript_lines)
            continue

        m_only = _DETAIL_HDR_ONLY_RE.match(ln)
        if m_only:
            flush_detail()
            in_transcript_group = False
            cur_qid = m_only.group(2).strip()
            cur_block_lines = [ln]
            cur_transcript_snapshot = _extract_transcript_if_meaningful(cur_group_transcript_lines)
            continue

        # 2. Check non-question ### and #### group / section / transcript headings
        if (ln.startswith("### ") and not ln.startswith("#### ")) or (
            ln.startswith("#### ") and not ln.startswith("##### ")
        ):
            flush_detail()
            p_hint = _detect_part_from_text(ln)
            if p_hint:
                cur_sec_part_hint = p_hint

            # Sub-heading inside an active transcript block (e.g. "#### Transcript (Audio Script)",
            # "#### Dịch nghĩa hội thoại") -> append instead of resetting
            if in_transcript_group and _TRANSCRIPT_SUBHDR_RE.match(ln):
                cur_group_transcript_lines.append(ln)
            elif _GROUP_HEADING_RE.match(ln):
                cur_group_transcript_lines = [ln]
                in_transcript_group = True
            else:
                cur_group_transcript_lines = []
                in_transcript_group = False
            continue

        # 3. Accumulate body of current question explanation
        if cur_qid is not None:
            if ln.strip() == "---":
                flush_detail()
                continue
            cur_block_lines.append(ln)
            if not cur_letter:
                m_ans = _DETAIL_ANS_BULLET_RE.match(ln)
                if m_ans:
                    cur_letter = m_ans.group(1).upper()
                    cur_ans_text = m_ans.group(2).strip()
            if not cur_dang_cau:
                m_dc = _DANG_CAU_RE.match(ln)
                if m_dc:
                    cur_dang_cau = m_dc.group(1).strip()
                    p_dc = _detect_part_from_text(cur_dang_cau)
                    if p_dc:
                        cur_part_hint = p_dc
            continue

        # 4. Accumulate transcript / translation group lines before first question in group
        if in_transcript_group:
            cur_group_transcript_lines.append(ln)

    flush_detail()

    ans_pack = _AnswerPack(
        path=resolved,
        details=details,
        detail_order=tuple(detail_order),
        explicit_quick=explicit_quick,
        seq_quick=tuple(seq_quick),
        quick_dang_cau=quick_dang_cau,
    )
    _ANS_CACHE[cache_key] = ans_pack
    return ans_pack


def _resolve_answer_letters(
    ex_pack: _ExercisePack,
    ans_pack: _AnswerPack,
) -> dict[str, str]:
    """Resolve ``qid -> correct letter`` across detailed blocks, explicit quick keys, and sequential quick keys."""
    resolved: dict[str, str] = {}

    # 1. Sequential quick key mapped 1-to-1 to exercise question order when lengths match
    if len(ans_pack.seq_quick) == len(ex_pack.questions) and ex_pack.questions:
        candidate = {
            q.qid: letter
            for q, letter in zip(ex_pack.questions, ans_pack.seq_quick)
        }
        # Cross-verify against any overlapping detailed answers to guarantee alignment integrity
        conflicts = [
            qid
            for qid, det in ans_pack.details.items()
            if det.letter and qid in candidate and candidate[qid] != det.letter
        ]
        if not conflicts:
            resolved.update(candidate)

    # 2. Explicit QID quick key map from Section I
    for qid, letter in ans_pack.explicit_quick.items():
        if letter:
            resolved[qid] = letter

    # 3. Detailed per-question Section II answers (highest authority)
    for qid, det in ans_pack.details.items():
        if det.letter:
            resolved[qid] = det.letter

    return resolved


def _compute_context_id(pack_id: str, section_idx: int, context_md: str) -> str:
    """Compute a deterministic context ID shared by all questions of the same passage/graphic."""
    if not context_md:
        return ""
    digest = hashlib.sha256(
        f"{pack_id}:{section_idx}:{context_md}".encode("utf-8")
    ).hexdigest()[:12]
    return f"ctx_{digest}"


def _format_de_bai(q: _ExerciseQuestion) -> str:
    """Format compact single-line question + options summary for SR logging."""
    opts_str = " | ".join(f"{k}. {v}" for k, v in q.options)
    if q.stem:
        return f"{q.stem} || {opts_str}"
    return f"[{q.qid}] {opts_str}"


def _normalize_chosen_letter(raw: Any) -> str:
    """Normalize a user-submitted answer value to ``'A'..'D'`` or ``''``."""
    if not isinstance(raw, str):
        return ""
    cleaned = raw.strip().strip("().").upper()
    return cleaned if cleaned in ("A", "B", "C", "D") else ""


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def list_packs(plan_dir: Path = PLAN_DIR) -> list[dict[str, Any]]:
    """List all TOEIC exercise packs available in ``plan_dir`` (Markdown + JSON packs).

    Args:
        plan_dir: Directory containing ``*_exercises.md`` files and optional ``packs/*.json``.

    Returns:
        Sorted list of pack metadata dicts with keys:
        ``id``, ``filename``, ``title``, ``category``, ``question_count``,
        ``section_count``, ``has_answers``, ``answer_count``, ``parts``.
    """
    base = plan_dir.resolve()
    if not base.is_dir():
        return []

    rows: list[tuple[tuple[int, int, str], dict[str, Any]]] = []
    seen_ids: set[str] = set()

    def _append_pack_row(
        ex_pack: _ExercisePack,
        ans_pack: _AnswerPack | None,
        category: str,
        filename: str,
    ) -> None:
        pack_id = ex_pack.pack_id
        if pack_id in seen_ids:
            return
        seen_ids.add(pack_id)
        has_answers = ans_pack is not None
        answer_count = 0
        if ans_pack is not None:
            resolved = _resolve_answer_letters(ex_pack, ans_pack)
            answer_count = sum(1 for q in ex_pack.questions if q.qid in resolved)

        parts = sorted({q.part for q in ex_pack.questions if q.part}, key=_part_sort_key)
        est_sec = sum(ETS_TARGETS.get(q.part, 30) for q in ex_pack.questions)
        estimated_minutes = max(1, int(round(est_sec / 60.0)))
        if estimated_minutes <= 15:
            duration_bucket = "short"
        elif estimated_minutes <= 35:
            duration_bucket = "medium"
        else:
            duration_bucket = "long"

        item: dict[str, Any] = {
            "id": pack_id,
            "filename": filename,
            "title": ex_pack.title,
            "category": category,
            "question_count": len(ex_pack.questions),
            "section_count": len(ex_pack.sections),
            "has_answers": has_answers,
            "answer_count": answer_count,
            "parts": parts,
            "estimated_minutes": estimated_minutes,
            "duration_bucket": duration_bucket,
        }
        rows.append((_pack_sort_key(pack_id, category), item))

    for ex_path in sorted(base.glob("*_exercises.md")):
        if ex_path.is_symlink() or not ex_path.is_file():
            continue
        ex_pack = _parse_exercise_file(ex_path)
        ans_path = base / f"{ex_pack.pack_id}_answers_and_explanations.md"
        ans_pack = _parse_answer_file(ans_path) if ans_path.is_file() else None
        _append_pack_row(
            ex_pack,
            ans_pack,
            _categorize_pack(ex_pack.pack_id),
            ex_path.name,
        )

    packs_dir = _resolve_packs_dir(base)
    if packs_dir is not None:
        for json_path in sorted(packs_dir.glob("*.json")):
            if json_path.is_symlink() or not json_path.is_file():
                continue
            resolved_jp = json_path.resolve()
            if resolved_jp.parent != packs_dir or not _PACK_ID_RE.fullmatch(json_path.stem):
                continue
            ex_pack, ans_pack, category = _parse_json_pack_file(resolved_jp)
            if not ex_pack.questions:
                continue
            _append_pack_row(
                ex_pack,
                ans_pack if ans_pack.details else None,
                category,
                f"packs/{json_path.name}",
            )

    rows.sort(key=lambda pair: pair[0])
    return [item for _, item in rows]


def _get_part1_images_dir() -> Path:
    """Resolve Part 1 images directory dynamically for frozen/relocated bundles."""
    if PART1_IMAGES_DIR != _DEFAULT_PART1_IMAGES_DIR:
        return PART1_IMAGES_DIR
    candidate = runtime_paths.get_static_dir() / "part1_images"
    if candidate.is_dir():
        return candidate
    return PART1_IMAGES_DIR


def _resolve_question_image_url(qid: str, part: str) -> str | None:
    """Return static image URL for Part 1 questions when a local photo/illustration exists."""
    if part != "Part 1" or not qid or not _PACK_ID_RE.fullmatch(qid):
        return None
    img_dir = _get_part1_images_dir()
    for ext in (".jpg", ".jpeg", ".png", ".webp", ".svg"):
        cand = img_dir / f"{qid}{ext}"
        if cand.is_file() and not cand.is_symlink():
            return f"/static/part1_images/{qid}{ext}"
    return None


def load_pack(pack_id: str, plan_dir: Path = PLAN_DIR) -> dict[str, Any]:
    """Load an exercise pack for interactive practice (STRICTLY zero answers or transcripts).

    Args:
        pack_id: Exercise pack identifier (stem without ``_exercises`` or JSON stem).
        plan_dir: Directory containing ``*_exercises.md`` files and optional ``packs/*.json``.

    Returns:
        Structured dictionary containing pack metadata, rendered ``intro_html``,
        and all sections with rendered stems, options, and shared passage contexts.

    Raises:
        FileNotFoundError: If ``pack_id`` is invalid or the exercise file does not exist.
    """
    ex_pack, ans_pack = _load_pack_source(pack_id, plan_dir)

    intro_html, _ = render_markdown(ex_pack.intro_md) if ex_pack.intro_md else ("", [])

    # Render each unique (section_idx, context_md) at most once per pack load
    rendered_ctx_cache: dict[tuple[int, str], tuple[str, str]] = {}

    sections_out: list[dict[str, Any]] = []
    for sec in ex_pack.sections:
        qs_out: list[dict[str, Any]] = []
        for q in sec.questions:
            if q.context:
                ctx_key = (sec.index, q.context)
                if ctx_key not in rendered_ctx_cache:
                    ctx_id = _compute_context_id(pack_id, sec.index, q.context)
                    ctx_html, _ = render_markdown(q.context)
                    rendered_ctx_cache[ctx_key] = (ctx_id, ctx_html)
                context_id, context_html = rendered_ctx_cache[ctx_key]
            else:
                context_id, context_html = "", ""

            image_url = _resolve_question_image_url(q.qid, q.part)
            qs_out.append(
                {
                    "global_num": q.global_num,
                    "local_num": q.local_num,
                    "qid": q.qid,
                    "part": q.part,
                    "ets_target": ETS_TARGETS.get(q.part, 30),
                    "stem": q.stem,
                    "stem_html": render_inline(q.stem) if q.stem else "",
                    "image_url": image_url,
                    "options": [
                        {
                            "key": opt_key,
                            "text": opt_text,
                            "html": render_inline(opt_text),
                        }
                        for opt_key, opt_text in q.options
                    ],
                    "context_id": context_id,
                    "context_html": context_html,
                }
            )

        sec_est_sec = sum(ETS_TARGETS.get(q.part, 30) for q in sec.questions)
        sections_out.append(
            {
                "index": sec.index,
                "title": sec.title,
                "part_hint": sec.part_hint,
                "question_count": len(sec.questions),
                "estimated_minutes": max(1, int(round(sec_est_sec / 60.0))),
                "questions": qs_out,
            }
        )

    total_est_sec = sum(ETS_TARGETS.get(q.part, 30) for q in ex_pack.questions)
    rel_filename = (
        f"packs/{ex_pack.path.name}"
        if ex_pack.path.suffix.lower() == ".json"
        else ex_pack.path.name
    )
    return {
        "id": pack_id,
        "filename": rel_filename,
        "title": ex_pack.title,
        "intro_html": intro_html,
        "has_answers": ans_pack is not None,
        "question_count": len(ex_pack.questions),
        "estimated_minutes": max(1, int(round(total_est_sec / 60.0))),
        "sections": sections_out,
    }


def grade_pack(
    pack_id: str,
    answers: dict[str, str],
    section_index: int | None = None,
    timings: dict[str, float] | None = None,
    plan_dir: Path = PLAN_DIR,
) -> dict[str, Any]:
    """Grade user answers for a whole pack or a specific 1-based section.

    Args:
        pack_id: Exercise pack identifier (stem without ``_exercises`` or JSON stem).
        answers: Mapping of ``qid -> chosen letter`` (``"A".."D"`` or ``""``).
        section_index: Optional 1-based section index to grade.
        timings: Optional mapping of ``qid -> seconds spent``.
        plan_dir: Directory containing exercise and answer files.

    Returns:
        Detailed grading summary including score, accuracy percentage, pacing
        metrics against ETS targets, and per-question rendered explanations
        and listening transcripts.

    Raises:
        FileNotFoundError: If ``pack_id`` is invalid, exercise file is missing,
            or answers are missing.
        ValueError: If ``section_index`` is out of range for the pack.
    """
    ex_pack, ans_pack = _load_pack_source(pack_id, plan_dir)
    if ans_pack is None:
        raise FileNotFoundError(
            f"Answer file not found for pack {pack_id!r}"
        )

    resolved_letters = _resolve_answer_letters(ex_pack, ans_pack)

    if section_index is not None:
        selected_sec = next(
            (s for s in ex_pack.sections if s.index == section_index),
            None,
        )
        if selected_sec is None:
            raise ValueError(
                f"Section {section_index} not found in pack {pack_id!r} "
                f"(valid: 1..{len(ex_pack.sections)})"
            )
        target_questions = selected_sec.questions
    else:
        target_questions = ex_pack.questions

    # Cache rendered transcript HTML per unique transcript_md within this grading call
    transcript_html_cache: dict[str, str] = {}

    results: list[dict[str, Any]] = []
    answered_count = 0
    correct_count = 0
    timed_values: list[float] = []

    for q in target_questions:
        detail = ans_pack.details.get(q.qid)
        correct_letter = resolved_letters.get(q.qid, "")
        chosen_letter = _normalize_chosen_letter(answers.get(q.qid, ""))
        if chosen_letter:
            answered_count += 1

        is_correct = bool(correct_letter and chosen_letter == correct_letter)
        if is_correct:
            correct_count += 1

        # Determine effective part & ETS target
        part = q.part or (detail.part_hint if detail and detail.part_hint else "Part 5")
        ets_target = ETS_TARGETS.get(part, 30)

        # Resolve answer_text with clean fallback to the matching option text
        opt_map = dict(q.options)
        if detail and detail.answer_text:
            answer_text = detail.answer_text
        elif correct_letter and correct_letter in opt_map:
            answer_text = opt_map[correct_letter]
        else:
            answer_text = ""

        # Resolve dang_cau with fallback to Quick Key table or section title
        if detail and detail.dang_cau:
            dang_cau = detail.dang_cau
        elif q.qid in ans_pack.quick_dang_cau:
            dang_cau = ans_pack.quick_dang_cau[q.qid]
        else:
            dang_cau = q.section_title

        # Render explanation HTML
        if detail and detail.explanation_md:
            explanation_html, _ = render_markdown(detail.explanation_md)
        elif correct_letter:
            ans_suffix = f" {render_inline(answer_text)}" if answer_text else ""
            explanation_html = (
                f"<p>Đáp án đúng: <strong>({correct_letter})</strong>{ans_suffix} "
                f"<em>(trích từ Bảng đáp án nhanh — file nguồn chưa có giải thích chi tiết mục này)</em>.</p>"
            )
        else:
            explanation_html = ""

        # Render transcript HTML (cached per unique transcript block)
        if detail and detail.transcript_md:
            tr_md = detail.transcript_md
            if tr_md not in transcript_html_cache:
                transcript_html_cache[tr_md], _ = render_markdown(tr_md)
            transcript_html = transcript_html_cache[tr_md]
        else:
            transcript_html = ""

        # Pacing metrics
        seconds: float | None = None
        pace_ok: bool | None = None
        if timings is not None and q.qid in timings and timings[q.qid] is not None:
            sec_val = max(0.0, float(timings[q.qid]))
            seconds = round(sec_val, 2)
            pace_ok = sec_val <= ets_target
            timed_values.append(sec_val)

        results.append(
            {
                "qid": q.qid,
                "global_num": q.global_num,
                "local_num": q.local_num,
                "part": part,
                "ets_target": ets_target,
                "chosen": chosen_letter,
                "correct": correct_letter,
                "is_correct": is_correct,
                "answer_text": answer_text,
                "dang_cau": dang_cau,
                "de_bai": _format_de_bai(q),
                "explanation_html": explanation_html,
                "transcript_html": transcript_html,
                "seconds": seconds,
                "pace_ok": pace_ok,
            }
        )

    total = len(target_questions)
    wrong_count = total - correct_count
    accuracy_pct = round(correct_count / total * 100.0, 1) if total else 0.0
    total_seconds = round(sum(timed_values), 1) if timed_values else 0.0
    avg_seconds = round(total_seconds / len(timed_values), 1) if timed_values else 0.0

    return {
        "pack_id": pack_id,
        "title": ex_pack.title,
        "total": total,
        "answered": answered_count,
        "correct_count": correct_count,
        "wrong_count": wrong_count,
        "accuracy_pct": accuracy_pct,
        "total_seconds": total_seconds,
        "avg_seconds": avg_seconds,
        "results": results,
    }


def _extract_markdown_h1_from_text(text: str, fallback: str) -> str:
    """Return the first H1 heading from Markdown text, falling back to stem."""
    for line in text.splitlines():
        if line.startswith("# ") and not line.startswith("## "):
            return line[2:].strip()
    return fallback


def _extract_markdown_h1(path: Path) -> str:
    """Read the first H1 heading from a Markdown file, falling back to stem."""
    try:
        with path.open("r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if line.startswith("# ") and not line.startswith("## "):
                    return line[2:].strip()
    except OSError:
        return path.stem
    return path.stem


def list_docs(plan_dir: Path = PLAN_DIR) -> list[dict[str, Any]]:
    """List available whitelisted study guide Markdown documents in ``plan_dir``.

    Returns:
        List of dicts with keys: ``id``, ``filename``, ``title``, ``description``,
        ``size_bytes``.
    """
    base = plan_dir.resolve()
    docs: list[dict[str, Any]] = []
    for doc_id, filename, description in _DOC_SPECS:
        path = base / filename
        if not path.is_file():
            continue
        docs.append(
            {
                "id": doc_id,
                "filename": filename,
                "title": _extract_markdown_h1(path),
                "description": description,
                "size_bytes": path.stat().st_size,
            }
        )
    return docs


def load_doc(doc_id: str, plan_dir: Path = PLAN_DIR) -> dict[str, Any]:
    """Load and render a whitelisted study guide Markdown document.

    Args:
        doc_id: Whitelisted document ID (e.g. ``'study_plan'``).
        plan_dir: Directory containing study guide files.

    Returns:
        Dict with keys: ``id``, ``filename``, ``title``, ``html``, ``toc``.

    Raises:
        FileNotFoundError: If ``doc_id`` is not whitelisted or file does not exist.
    """
    if not isinstance(doc_id, str) or doc_id not in _ALLOWED_DOCS:
        raise FileNotFoundError(f"Unknown or disallowed doc_id: {doc_id!r}")

    filename, _ = _ALLOWED_DOCS[doc_id]
    base = plan_dir.resolve()
    path = (base / filename).resolve()
    if path.parent != base or not path.is_file():
        raise FileNotFoundError(f"Study document not found: {filename}")

    md_text = path.read_text(encoding="utf-8")
    title = _extract_markdown_h1(path)
    rendered_html, toc = render_markdown(md_text)

    return {
        "id": doc_id,
        "filename": filename,
        "title": title,
        "html": rendered_html,
        "toc": toc,
    }


def list_audio_players(plan_dir: Path = PLAN_DIR) -> list[dict[str, Any]]:
    """Scan ``plan_dir / 'audio_players' / '*.html'`` and return player metadata.

    Reads only the header portion of each HTML file to extract ``<title>``
    efficiently without loading multi-megabyte embedded base64 audio payloads.

    Returns:
        Sorted list of dicts with keys: ``id``, ``filename``, ``title``,
        ``size_bytes``, ``url``.
    """
    audio_dir = plan_dir.resolve() / "audio_players"
    if not audio_dir.is_dir():
        return []

    players: list[dict[str, Any]] = []
    for html_path in sorted(audio_dir.glob("*.html")):
        if not html_path.is_file():
            continue
        with html_path.open("r", encoding="utf-8", errors="replace") as fh:
            head = fh.read(8192)
        m_title = _HTML_TITLE_RE.search(head)
        if m_title:
            title = re.sub(r"\s+", " ", html.unescape(m_title.group(1))).strip()
        else:
            title = html_path.stem

        players.append(
            {
                "id": html_path.stem,
                "filename": html_path.name,
                "title": title or html_path.stem,
                "size_bytes": html_path.stat().st_size,
                "url": f"/audio/{html_path.name}",
            }
        )
    return players


def _classify_source_metadata(
    filename: str,
    kind: str,
    resolved_path: Path,
) -> tuple[str, str, str, bool]:
    """Return ``(group, title, description, primary)`` for a source document."""
    if filename == "Zenlish-5-de-TOEIC-2020.pdf":
        return (
            "Bộ đề",
            "5 đề TOEIC chuẩn quốc tế 2020",
            "Tài liệu gốc Zenlish, 206 trang.",
            True,
        )
    if filename == "Zenlish-2020-Answer-Key.md":
        return (
            "Khóa đáp án 5 đề",
            "Zenlish 2020 — Khóa đáp án",
            "Đáp án Test 01–05 đã đối chiếu 100% trang PDF gốc; có thể xem hoặc tải về.",
            False,
        )
    m_ocr = _SOURCE_OCR_TEST_RE.fullmatch(filename)
    if m_ocr:
        num = m_ocr.group(1)
        return (
            "Bản OCR Markdown có thể chỉnh sửa",
            f"Test {num}",
            f"Bản OCR Markdown của Test {num}; đối chiếu PDF gốc khi cần độ chính xác tuyệt đối.",
            False,
        )
    m_p56 = _SOURCE_PART56_RE.fullmatch(filename)
    if m_p56:
        num = m_p56.group(1)
        return (
            "Đáp án và giải thích Part 5–6",
            f"Test {num}",
            "Đáp án và giải thích chi tiết.",
            False,
        )
    m_p7 = _SOURCE_PART7_RE.fullmatch(filename)
    if m_p7:
        num = m_p7.group(1)
        return (
            "Đáp án Part 7",
            f"Test {num}",
            "Tài liệu đáp án và bản dịch Part 7.",
            False,
        )
    if kind == "md":
        return (
            "Tài liệu nguồn khác",
            _extract_markdown_h1(resolved_path),
            "Tài liệu tham khảo Markdown.",
            False,
        )
    return (
        "Tài liệu nguồn khác",
        resolved_path.stem,
        "Tài liệu tham khảo PDF.",
        False,
    )


def _resolve_sources_dir(plan_dir: Path) -> Path | None:
    """Return resolved ``plan_dir / 'sources'`` only if it is a real, contained directory."""
    plan_resolved = plan_dir.resolve()
    raw_sources_dir = plan_resolved / "sources"
    if raw_sources_dir.is_symlink():
        raise ValueError("Sources directory cannot be a symbolic link")
    if not raw_sources_dir.is_dir():
        return None
    sources_dir = raw_sources_dir.resolve()
    if not sources_dir.is_relative_to(plan_resolved):
        raise ValueError("Sources directory escapes plan_dir")
    return sources_dir


def list_sources(plan_dir: Path = PLAN_DIR) -> list[dict[str, Any]]:
    """Scan ``plan_dir / 'sources'`` for regular ``.pdf`` and ``.md`` source files.

    Skips directories, symbolic links, unsupported extensions, and any file
    whose resolved path escapes ``sources``.

    Returns:
        List of source metadata dicts sorted by logical group order and filename.
    """
    try:
        sources_dir = _resolve_sources_dir(plan_dir)
    except ValueError:
        return []
    if sources_dir is None:
        return []

    rows: list[tuple[tuple[int, str], dict[str, Any]]] = []
    for entry in sources_dir.iterdir():
        if entry.is_symlink():
            continue
        if not entry.is_file():
            continue
        suffix = entry.suffix.lower()
        if suffix not in _ALLOWED_SOURCE_SUFFIXES:
            continue
        resolved = entry.resolve()
        if resolved.parent != sources_dir or resolved.suffix.lower() not in _ALLOWED_SOURCE_SUFFIXES:
            continue

        filename = entry.name
        quoted_name = quote(filename, safe="")
        kind = "pdf" if suffix == ".pdf" else "md"
        group, title, description, primary = _classify_source_metadata(
            filename,
            kind,
            resolved,
        )
        item: dict[str, Any] = {
            "id": filename,
            "filename": filename,
            "title": title,
            "description": description,
            "group": group,
            "kind": kind,
            "primary": primary,
            "size_bytes": resolved.stat().st_size,
            "url": f"/source/{quoted_name}",
            "preview_api_url": f"/api/sources/{quoted_name}" if kind == "md" else None,
        }
        sort_key = (_SOURCE_GROUP_ORDER.get(group, 99), filename)
        rows.append((sort_key, item))

    rows.sort(key=lambda pair: pair[0])
    return [item for _, item in rows]


def _validate_source_markdown_filename(filename: str) -> str:
    """Validate a single safe ``.md`` filename inside ``sources/``."""
    if (
        not isinstance(filename, str)
        or not filename
        or filename in {".", ".."}
        or ".." in filename
        or "/" in filename
        or "\\" in filename
        or "\x00" in filename
        or any(ord(ch) < 32 or ord(ch) == 127 for ch in filename)
        or Path(filename).name != filename
        or Path(filename).suffix.lower() != ".md"
    ):
        raise ValueError(f"Invalid source markdown filename: {filename!r}")
    return filename


def load_source_markdown(filename: str, plan_dir: Path = PLAN_DIR) -> dict[str, Any]:
    """Load and render a Markdown file from ``plan_dir / 'sources'``.

    Args:
        filename: Single-segment ``.md`` filename inside ``sources/``.
        plan_dir: Base plan directory containing ``sources/``.

    Returns:
        Dict with keys: ``id``, ``filename``, ``title``, ``html``, ``toc``,
        ``url``, ``size_bytes``.

    Raises:
        ValueError: If ``filename`` is invalid, non-``.md``, a symbolic link,
            non-UTF-8, or escapes ``sources/``.
        FileNotFoundError: If the target file does not exist or is not a regular file.
    """
    _validate_source_markdown_filename(filename)

    sources_dir = _resolve_sources_dir(plan_dir)
    if sources_dir is None:
        raise FileNotFoundError(f"Source markdown not found: {filename}")
    raw_candidate = sources_dir / filename
    if raw_candidate.is_symlink():
        raise ValueError(f"Symbolic links are not permitted: {filename!r}")

    path = raw_candidate.resolve()
    if path.parent != sources_dir or path.suffix.lower() != ".md":
        raise ValueError(f"Invalid source markdown path: {filename!r}")
    if not path.is_file():
        raise FileNotFoundError(f"Source markdown not found: {filename}")

    try:
        md_text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError(f"Source markdown must be valid UTF-8: {filename!r}") from exc
    title = _extract_markdown_h1_from_text(md_text, path.stem)
    rendered_html, toc = render_markdown(md_text)
    quoted_name = quote(filename, safe="")

    return {
        "id": filename,
        "filename": filename,
        "title": title,
        "html": rendered_html,
        "toc": toc,
        "url": f"/source/{quoted_name}",
        "size_bytes": path.stat().st_size,
    }
