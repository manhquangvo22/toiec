#!/usr/bin/env python3
"""Zero-token local TOEIC study CLI for offline practice, grading, and SR snapshots.

Pure Python 3 standard library (zero external dependencies, works with /usr/bin/python3).
Read-only on all source/exercise/answer/plan files; only delegates error_log.json
reads/writes to toeic-error-tracker/scripts/sr_engine.py.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

PLAN_DIR = Path(__file__).resolve().parent
DEFAULT_ERROR_LOG = PLAN_DIR / "error_log.json"
DEFAULT_SR_ENGINE = Path("/home/quang/.gemini/config/skills/toeic-error-tracker/scripts/sr_engine.py")
if not DEFAULT_SR_ENGINE.exists():
    DEFAULT_SR_ENGINE = Path.home() / ".gemini/config/skills/toeic-error-tracker/scripts/sr_engine.py"

# ETS target seconds per question for timed quiz feedback
ETS_QUIZ_TARGETS: dict[str, int] = {
    "Part 1": 30,
    "Part 2": 22,
    "Part 3": 26,
    "Part 4": 30,
    "Part 5": 25,
    "Part 6": 35,
    "Part 7": 60,
}

# Regexes for robust TOEIC Markdown parsing across all packs (W1-W4, Phase 2, SR packs)
_Q_HEADER_RE = re.compile(
    r"^\s*\*\*(?:(?:Câu|Q)\s*)?(\d+)\.?\s*\[\`?([A-Z][A-Z0-9_]+)\`?\]\*\*\s*(.*)$"
)
_Q_HEADER_ALT_RE = re.compile(
    r"^\s*\*\*(?:(?:Câu|Q)\s*)?(\d+)\.?\s+\`([A-Z][A-Z0-9_]+)\`\*\*\s*(.*)$"
)
_OPT_RE = re.compile(r"^\s*(?:[-*]\s*)?(?:\*\*)?\(([A-D])\)(?:\*\*)?\s+(.*\S)\s*$")
_OPT_ALT_RE = re.compile(r"^\s*(?:[-*]\s*)?(?:\*\*)?([A-D])\.(?:\*\*)?\s+(.*\S)\s*$")

_DETAIL_HDR_SAME_LINE_RE = re.compile(
    r"^\s*#{3,4}\s+(?:(?:Câu|Q)\s*)?(\d+)\.?\s+\[?\`?([A-Z][A-Z0-9_]+)\`?\]?\s*"
    r"[—–\-:]\s*Đáp án(?: đúng)?\s*:\s*\*{0,2}\(?([A-D])\)?\*{0,2}\s*(.*)$",
    re.IGNORECASE,
)
_DETAIL_HDR_ONLY_RE = re.compile(
    r"^\s*#{3,4}\s+(?:(?:Câu|Q)\s*)?(\d+)\.?\s+\[?\`?([A-Z][A-Z0-9_]+)\`?\]?\s*$"
)
_DETAIL_ANS_BULLET_RE = re.compile(
    r"^\s*[-*]\s*\*\*Đáp án(?: đúng)?\s*:\*\*\s*\*{0,2}\(?([A-D])\)?\*{0,2}\s*(.*)$",
    re.IGNORECASE,
)
_DANG_CAU_RE = re.compile(r"^\s*[-*]\s*\*\*Dạng câu\s*:\*\*\s*(.+)$", re.IGNORECASE)
_PART_MENTION_RE = re.compile(r"\bPart\s*([1-7])\b", re.IGNORECASE)
_ID_PART_RE = re.compile(r"(?:^|_)P([1-7])(?:_|\d|$)", re.IGNORECASE)
_AUDIO_DATA_URI_RE = re.compile(r"data:audio/(?:mpeg|mp3);base64,[A-Za-z0-9+/=\s]+", re.IGNORECASE)


@dataclass
class ExerciseQuestion:
    global_num: int
    local_num: int
    qid: str
    stem: str
    options: dict[str, str]
    section_idx: int
    section_title: str
    part: str
    context: str = ""


@dataclass
class ExerciseSection:
    index: int  # 1-based section index (only sections with >= 1 question)
    title: str
    part_hint: str | None
    questions: list[ExerciseQuestion] = field(default_factory=list)


@dataclass
class ExercisePack:
    path: Path
    title: str
    sections: list[ExerciseSection]
    questions: list[ExerciseQuestion]


@dataclass
class DetailedAnswer:
    qid: str
    letter: str
    answer_text: str
    dang_cau: str
    part_hint: str | None
    explanation_md: str
    transcript_md: str = ""


@dataclass
class AnswerPack:
    path: Path
    details: dict[str, DetailedAnswer]
    detail_order: list[str]
    quick_map: dict[str, str]  # qid -> letter (if explicit IDs or mapped via detail_order)


# ---------------------------------------------------------------------------
# Subprocess wrapper for sr_engine.py
# ---------------------------------------------------------------------------

def run_sr_engine(
    args: list[str],
    sr_engine_path: Path = DEFAULT_SR_ENGINE,
    expect_json: bool = False,
) -> Any:
    """Invoke sr_engine.py using the current Python interpreter."""
    if not sr_engine_path.exists():
        raise FileNotFoundError(f"sr_engine.py not found at {sr_engine_path}")
    cmd = [sys.executable, str(sr_engine_path), *args]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout).strip()
        raise RuntimeError(f"sr_engine.py failed ({proc.returncode}): {err}")
    if expect_json:
        return json.loads(proc.stdout)
    return proc.stdout


# ---------------------------------------------------------------------------
# Exercise & Answer Markdown Parsers
# ---------------------------------------------------------------------------

def _detect_part_from_text(text: str) -> str | None:
    matches = _PART_MENTION_RE.findall(text or "")
    unique = []
    for m in matches:
        p = f"Part {m}"
        if p not in unique:
            unique.append(p)
    if len(unique) == 1:
        return unique[0]
    return None


def _infer_question_part(
    qid: str,
    options: dict[str, str],
    sub_heading: str,
    section_title: str,
    file_title: str,
    context: str,
) -> str:
    # 1. Explicit single Part mention in sub-heading (e.g. "### Phần 3A — Part 2:")
    p = _detect_part_from_text(sub_heading)
    if p:
        return p
    # 2. Question ID explicit marker like P2_P3_Q01, P2_P4_Q01, P2_P6_Q01, P2_P7_Q01
    m_id = _ID_PART_RE.search(qid)
    if m_id:
        return f"Part {m_id.group(1)}"
    # 3. 3-option A/B/C questions are always TOEIC Part 2
    if set(options.keys()) == {"A", "B", "C"}:
        return "Part 2"
    # 4. Sub-heading genre cues
    sub_low = (sub_heading or "").lower()
    if "conversation" in sub_low or "hội thoại" in sub_low:
        return "Part 3"
    if "talk" in sub_low or "telephone message" in sub_low or "bài nói" in sub_low:
        return "Part 4"
    # 5. Section heading explicit single Part mention
    p = _detect_part_from_text(section_title)
    if p:
        return p
    # 6. File title explicit single Part mention
    p = _detect_part_from_text(file_title)
    if p:
        return p
    # 7. Mixed section heuristics: passage with blank markers [1]..[16] -> Part 6; passage without -> Part 7
    if context:
        if re.search(r"—\s*\[\d+\]\s*—|\[\d+\]", context) and not re.search(r"refer to the following (?:article|review|form|text message|e-mail.*double|triple)", sub_low):
            if "part 6" in section_title.lower() or not any(w in (sub_heading + section_title).lower() for w in ("part 7", "single passage", "double passage", "triple passage")):
                return "Part 6"
        return "Part 7"
    return "Part 5"


def _is_meaningful_context(lines: list[str]) -> bool:
    """Return True if captured lines represent an actual reading passage or graphic table."""
    non_empty = [ln.strip() for ln in lines if ln.strip() and ln.strip() != "---"]
    if not non_empty:
        return False
    # Ignore pure instruction/timer blocks
    has_passage_body = False
    for ln in non_empty:
        if ln.startswith(">"):
            # Skip top-level study-guide quotes
            if any(
                kw in ln
                for kw in (
                    "Nguyên tắc làm bài",
                    "Cách luyện chuẩn",
                    "Directions:",
                    "Mục tiêu tốc độ",
                )
            ):
                continue
            has_passage_body = True
            break
        if ln.startswith("|") and "|" in ln[1:]:
            has_passage_body = True
            break
    return has_passage_body


def parse_exercise_file(path: Path) -> ExercisePack:
    """Parse any ETS-style TOEIC *_exercises.md file into structured sections & questions."""
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()

    file_title = path.stem
    for ln in lines:
        if ln.startswith("# "):
            file_title = ln[2:].strip()
            break

    raw_sections: list[tuple[str, list[ExerciseQuestion]]] = []
    cur_sec_title = file_title
    cur_sec_qs: list[ExerciseQuestion] = []
    cur_sub_heading = ""
    context_buf: list[str] = []
    saw_q_since_context = False

    questions: list[ExerciseQuestion] = []
    cur_q: ExerciseQuestion | None = None

    def flush_section() -> None:
        nonlocal cur_sec_qs
        if cur_sec_qs:
            raw_sections.append((cur_sec_title, cur_sec_qs))
            cur_sec_qs = []

    def finalize_question() -> None:
        nonlocal cur_q
        if cur_q is None:
            return
        cur_q.part = _infer_question_part(
            qid=cur_q.qid,
            options=cur_q.options,
            sub_heading=cur_sub_heading,
            section_title=cur_sec_title,
            file_title=file_title,
            context=cur_q.context,
        )
        cur_sec_qs.append(cur_q)
        questions.append(cur_q)
        cur_q = None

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

        # Sub-heading / Passage / Conversation / Talk heading (### ...)
        if ln.startswith("### ") and not ln.startswith("#### "):
            finalize_question()
            cur_sub_heading = ln[4:].strip()
            context_buf = [ln]
            saw_q_since_context = False
            continue

        # Sub-passage heading (#### ...)
        if ln.startswith("#### "):
            finalize_question()
            if saw_q_since_context:
                context_buf = [ln]
                saw_q_since_context = False
            else:
                context_buf.append(ln)
            continue

        # Question header line
        m_q = _Q_HEADER_RE.match(ln) or _Q_HEADER_ALT_RE.match(ln)
        if m_q:
            finalize_question()
            local_num = int(m_q.group(1))
            qid = m_q.group(2).strip()
            stem = m_q.group(3).strip()
            ctx_text = "\n".join(context_buf).strip() if _is_meaningful_context(context_buf) else ""
            cur_q = ExerciseQuestion(
                global_num=len(questions) + 1,
                local_num=local_num,
                qid=qid,
                stem=stem,
                options={},
                section_idx=len(raw_sections) + 1,
                section_title=cur_sec_title,
                part="",
                context=ctx_text,
            )
            saw_q_since_context = True
            continue

        # Inside a question: collect options
        if cur_q is not None:
            m_opt = _OPT_RE.match(ln) or _OPT_ALT_RE.match(ln)
            if m_opt:
                cur_q.options[m_opt.group(1).upper()] = m_opt.group(2).strip()
                continue
            if stripped == "---":
                finalize_question()
                continue
            if not stripped:
                # Blank line after options finishes the question block
                if cur_q.options:
                    finalize_question()
                continue
            # Continuation line of stem or option
            if not cur_q.options:
                cur_q.stem = (cur_q.stem + " " + stripped).strip()
            else:
                last_key = list(cur_q.options.keys())[-1]
                cur_q.options[last_key] = (cur_q.options[last_key] + " " + stripped).strip()
            continue

        # Outside a question: accumulate context lines (passages, blockquotes, graphic tables)
        if not saw_q_since_context:
            context_buf.append(ln)

    finalize_question()
    flush_section()

    sections: list[ExerciseSection] = []
    for idx, (sec_title, sec_qs) in enumerate(raw_sections, start=1):
        for q in sec_qs:
            q.section_idx = idx
        sections.append(
            ExerciseSection(
                index=idx,
                title=sec_title,
                part_hint=_detect_part_from_text(sec_title),
                questions=sec_qs,
            )
        )

    return ExercisePack(path=path, title=file_title, sections=sections, questions=questions)


def _extract_quick_key_entries(sec1_text: str) -> tuple[dict[str, str], list[str]]:
    """Extract Quick Answer Key from Section I.

    Returns:
      (explicit_id_map, sequential_letters)
    Handles markdown tables (with Mã câu + Đáp án columns), numbered bullets
    ('1. **B** · 2. **A**'), and explicit-ID bullets.
    """
    explicit_map: dict[str, str] = {}
    seq_letters: list[str] = []

    lines = sec1_text.splitlines()
    i = 0
    while i < len(lines):
        ln = lines[i].strip()
        # Markdown table block
        if ln.startswith("|") and i + 1 < len(lines) and re.match(r"^\|[\s:\-|]+\|$", lines[i + 1].strip()):
            headers = [h.strip().lower() for h in ln.strip("|").split("|")]
            id_col = None
            ans_col = None
            for col_i, h in enumerate(headers):
                if id_col is None and ("mã câu" in h or h == "id" or "question id" in h):
                    id_col = col_i
                if ans_col is None and ("đáp án" in h or "answer" in h) and "gốc" not in h and "cũ" not in h:
                    ans_col = col_i
            i += 2  # skip header + separator
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if id_col is not None and ans_col is not None and max(id_col, ans_col) < len(cells):
                    id_m = re.search(r"\`?([A-Z][A-Z0-9_]+)\`?", cells[id_col])
                    ans_m = re.search(r"\*{0,2}\(?([A-D])\)?\*{0,2}", cells[ans_col])
                    if id_m and ans_m:
                        qid = id_m.group(1)
                        letter = ans_m.group(1).upper()
                        explicit_map[qid] = letter
                        seq_letters.append(letter)
                elif ans_col is not None and ans_col < len(cells):
                    ans_m = re.search(r"\*{0,2}\(?([A-D])\)?\*{0,2}", cells[ans_col])
                    if ans_m:
                        seq_letters.append(ans_m.group(1).upper())
                i += 1
            continue

        # Numbered bullet format: e.g. "1. **B** · 2. **A** · 3. **C**"
        num_hits = re.findall(r"(?<!\d)(\d+)\.\s*\*{1,2}\(?([A-D])\)?\*{1,2}", ln)
        if num_hits:
            for _, letter in num_hits:
                seq_letters.append(letter.upper())
        else:
            # Explicit ID bullet line: e.g. "- `W2_D08_Q01`: **B**"
            id_hit = re.match(
                r"^[-*]\s*(?:\d+\.\s*)?\[?\`([A-Z][A-Z0-9_]+)\`\]?\s*[:—–\-]\s*\*{0,2}\(?([A-D])\)?\*{0,2}",
                ln,
            )
            if id_hit:
                qid, letter = id_hit.group(1), id_hit.group(2).upper()
                explicit_map[qid] = letter
                seq_letters.append(letter)
        i += 1

    return explicit_map, seq_letters


def parse_answer_file(path: Path) -> AnswerPack:
    """Parse any *_answers_and_explanations.md file for Quick Key & Detailed Explanations."""
    text = path.read_text(encoding="utf-8")

    # Split Section I (Quick Answer Key) and Section II (Detailed Explanations)
    m_sec2 = re.search(r"^##\s+II\b.*$", text, re.MULTILINE)
    if m_sec2:
        sec1_text = text[: m_sec2.start()]
        sec2_full = text[m_sec2.start() :]
    else:
        sec1_text = ""
        sec2_full = text

    # Trim Section III (grading rubric / SR command notes) if present
    m_sec3 = re.search(r"^##\s+III\b.*$", sec2_full, re.MULTILINE)
    sec2_text = sec2_full[: m_sec3.start()] if m_sec3 else sec2_full

    explicit_quick, seq_quick = _extract_quick_key_entries(sec1_text)

    # Parse Section II detailed per-question blocks (and capture Part 3/4 Talk/Conv transcripts)
    details: dict[str, DetailedAnswer] = {}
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
        nonlocal cur_qid, cur_letter, cur_ans_text, cur_dang_cau, cur_part_hint, cur_block_lines, cur_transcript_snapshot
        if cur_qid is None:
            return
        details[cur_qid] = DetailedAnswer(
            qid=cur_qid,
            letter=cur_letter.upper(),
            answer_text=cur_ans_text.strip(" *`"),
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
        # Track ### group headings (e.g. Conversation 1, Talk 1, PHẦN 1)
        if ln.startswith("### ") and not ln.startswith("#### "):
            flush_detail()
            p_hint = _detect_part_from_text(ln)
            if p_hint:
                cur_sec_part_hint = p_hint
            # Check if this ### heading starts a Talk / Conversation / Passage transcript block
            if re.search(r"\b(?:Conversation|Talk|Passage|Đoạn|Bài nói|Hội thoại)\b", ln, re.IGNORECASE):
                cur_group_transcript_lines = [ln]
                in_transcript_group = True
            else:
                cur_group_transcript_lines = []
                in_transcript_group = False
            continue

        # Detailed question heading (same line with Đáp án đúng)
        m_same = _DETAIL_HDR_SAME_LINE_RE.match(ln)
        if m_same:
            flush_detail()
            in_transcript_group = False
            cur_qid = m_same.group(2).strip()
            cur_letter = m_same.group(3).upper()
            cur_ans_text = m_same.group(4).strip()
            cur_block_lines = [ln]
            # Attach transcript snapshot only if it actually contains Transcript / Dịch nghĩa
            joined_tr = "\n".join(cur_group_transcript_lines).strip()
            if re.search(r"Transcript|Speakers:|Đoạn văn", joined_tr, re.IGNORECASE):
                cur_transcript_snapshot = joined_tr
            else:
                cur_transcript_snapshot = ""
            continue

        # Detailed question heading (answer on next bullet)
        m_only = _DETAIL_HDR_ONLY_RE.match(ln)
        if m_only:
            flush_detail()
            in_transcript_group = False
            cur_qid = m_only.group(2).strip()
            cur_block_lines = [ln]
            joined_tr = "\n".join(cur_group_transcript_lines).strip()
            if re.search(r"Transcript|Speakers:|Đoạn văn", joined_tr, re.IGNORECASE):
                cur_transcript_snapshot = joined_tr
            else:
                cur_transcript_snapshot = ""
            continue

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
            m_dc = _DANG_CAU_RE.match(ln)
            if m_dc and not cur_dang_cau:
                cur_dang_cau = m_dc.group(1).strip()
                p_dc = _detect_part_from_text(cur_dang_cau)
                if p_dc:
                    cur_part_hint = p_dc
            continue

        if in_transcript_group:
            cur_group_transcript_lines.append(ln)

    flush_detail()

    # Build quick_map
    quick_map: dict[str, str] = {}
    if explicit_quick:
        quick_map = dict(explicit_quick)
    elif len(seq_quick) == len(detail_order):
        quick_map = dict(zip(detail_order, seq_quick))

    return AnswerPack(
        path=path,
        details=details,
        detail_order=detail_order,
        quick_map=quick_map,
    )


def resolve_exercise_file(file_arg: str, plan_dir: Path = PLAN_DIR) -> Path:
    """Resolve exercise markdown file from absolute path, relative path, or short prefix."""
    p = Path(file_arg)
    if p.exists():
        return p.resolve()
    cand = plan_dir / file_arg
    if cand.exists():
        return cand.resolve()
    if not file_arg.endswith(".md"):
        for suffix in ("_exercises.md", ".md"):
            cand2 = plan_dir / f"{file_arg}{suffix}"
            if cand2.exists():
                return cand2.resolve()
    raise FileNotFoundError(f"Không tìm thấy file đề bài: {file_arg}")


def resolve_answer_file(ex_path: Path, override: str | None = None) -> Path:
    """Resolve matching *_answers_and_explanations.md for an exercise file."""
    if override:
        p = Path(override)
        if not p.exists():
            p = ex_path.parent / override
        if not p.exists():
            raise FileNotFoundError(f"Không tìm thấy file đáp án: {override}")
        return p.resolve()
    name = ex_path.name
    if name.endswith("_exercises.md"):
        ans_name = name[: -len("_exercises.md")] + "_answers_and_explanations.md"
    else:
        ans_name = ex_path.stem + "_answers_and_explanations.md"
    ans_path = ex_path.parent / ans_name
    if not ans_path.exists():
        raise FileNotFoundError(
            f"Không tìm thấy file đáp án tương ứng '{ans_name}' cạnh '{ex_path.name}'."
        )
    return ans_path


def select_section(pack: ExercisePack, section_spec: str | None) -> tuple[list[ExerciseQuestion], str]:
    """Select either a specific section (by 1-based index or label substring) or all questions."""
    if not section_spec:
        return pack.questions, "Toàn bộ đề"
    spec = section_spec.strip()
    if spec.lower() in {"all", "tatca", "tất cả", "*"}:
        return pack.questions, "Toàn bộ đề"

    # Match 1-based section index first
    if spec.isdigit():
        idx = int(spec)
        for sec in pack.sections:
            if sec.index == idx:
                return sec.questions, f"Phần {sec.index}: {sec.title}"
        raise ValueError(
            f"Section {idx} không tồn tại (file có {len(pack.sections)} phần: 1..{len(pack.sections)})."
        )

    # Match by substring in section title (e.g. '6A', 'NGÀY 2', 'Part 6', 'PHẦN B')
    spec_low = spec.lower()
    matches = [sec for sec in pack.sections if spec_low in sec.title.lower()]
    if len(matches) == 1:
        sec = matches[0]
        return sec.questions, f"Phần {sec.index}: {sec.title}"
    if len(matches) > 1:
        opts = ", ".join(f"[{s.index}] {s.title}" for s in matches)
        raise ValueError(f"Từ khóa section '{spec}' khớp nhiều phần: {opts}")
    raise ValueError(f"Không tìm thấy section khớp '{spec}'.")


# ---------------------------------------------------------------------------
# Helpers for formatting & SR logging
# ---------------------------------------------------------------------------

def _human_size(num_bytes: int) -> str:
    if num_bytes >= 1024 * 1024:
        return f"{num_bytes / (1024 * 1024):.2f} MB"
    if num_bytes >= 1024:
        return f"{num_bytes / 1024:.1f} KB"
    return f"{num_bytes} B"


def _format_de_bai(q: ExerciseQuestion) -> str:
    opts_str = " | ".join(f"{k}. {v}" for k, v in q.options.items())
    if q.stem:
        return f"{q.stem} || {opts_str}"
    return f"[{q.qid}] {opts_str}"


def _infer_default_cause(dang_cau: str) -> str:
    low = (dang_cau or "").lower()
    if "bẫy" in low or "part 2" in low or "hàm ý" in low:
        return "bẫy"
    if "từ vựng" in low or "collocation" in low or "đồng nghĩa" in low:
        return "thiếu từ vựng"
    if "suy luận" in low or "chi tiết" in low or "part 7" in low or "part 3" in low or "part 4" in low:
        return "đọc/nghe sót chi tiết"
    return "hổng ngữ pháp"


def _effective_part(q: ExerciseQuestion, detail: DetailedAnswer | None) -> str:
    if detail and detail.part_hint:
        return detail.part_hint
    return q.part or "Part 5"


def _log_graded_results(
    graded: list[dict[str, Any]],
    error_log_path: Path,
    log_date: str | None = None,
    cause_override: str | None = None,
    sister: bool = False,
) -> None:
    """Log every graded question into error_log.json strictly via sr_engine.py log."""
    counts: dict[str, int] = {}
    print(f"\n--- Ghi kết quả vào SR ({error_log_path}) qua sr_engine.py ---")
    for row in graded:
        q: ExerciseQuestion = row["question"]
        detail: DetailedAnswer | None = row["detail"]
        chosen: str = row["chosen"]
        correct_letter: str = row["correct"]
        is_correct: bool = row["is_correct"]
        part = _effective_part(q, detail)
        dang_cau = (detail.dang_cau if detail and detail.dang_cau else q.section_title)

        cmd = [
            "log",
            "--log",
            str(error_log_path),
            "--id",
            q.qid,
            "--result",
            "correct" if is_correct else "wrong",
            "--part",
            part,
            "--chosen",
            chosen,
            "--answer",
            correct_letter,
            "--dang-cau",
            dang_cau,
            "--de-bai",
            _format_de_bai(q),
            "--json",
        ]
        if not is_correct:
            cause = cause_override or _infer_default_cause(dang_cau)
            cmd.extend(["--cause", cause])
        if log_date:
            cmd.extend(["--date", log_date])
        if sister:
            cmd.append("--sister")

        outcome = run_sr_engine(cmd, expect_json=True)
        act = outcome.get("action", "unknown")
        counts[act] = counts.get(act, 0) + 1
        if not is_correct and outcome.get("item"):
            it = outcome["item"]
            sis_note = " [CẦN CÂU BIẾN THỂ]" if it.get("needs_sister_question") else ""
            print(
                f"  LOG {it['id']} ({it['part']}): {act} -> {it['priority_tier']} "
                f"(sai={it['mistake_count']}, hạn={it['next_review_date']}){sis_note}"
            )
    summary_parts = [f"{k}={v}" for k, v in sorted(counts.items())]
    print("Tổng hợp SR log: " + (", ".join(summary_parts) if summary_parts else "0 mục"))


def _print_grading_report(
    graded: list[dict[str, Any]],
    header_label: str,
    elapsed_ms: float,
    show_all: bool = False,
    timings: dict[str, float] | None = None,
) -> None:
    total = len(graded)
    correct_cnt = sum(1 for r in graded if r["is_correct"])
    wrong_rows = [r for r in graded if not r["is_correct"]]
    pct = (correct_cnt / total * 100.0) if total else 0.0

    print("=" * 72)
    print(f"KẾT QUẢ CHẤM BÀI — {header_label}")
    print(f"Điểm số: {correct_cnt}/{total} ({pct:.1f}%) | Đúng: {correct_cnt} | Sai/Bỏ qua: {len(wrong_rows)} | Chấm trong {elapsed_ms:.1f}ms")
    print("=" * 72)

    # Compact status table
    for idx, r in enumerate(graded, start=1):
        q: ExerciseQuestion = r["question"]
        part = _effective_part(q, r["detail"])
        mark = "OK" if r["is_correct"] else "SAI"
        time_note = ""
        if timings and q.qid in timings:
            sec = timings[q.qid]
            tgt = ETS_QUIZ_TARGETS.get(part, 30)
            pace = "OK" if sec <= tgt else f"+{sec - tgt:.1f}s CHẬM"
            time_note = f" | {sec:5.1f}s (ETS <= {tgt}s: {pace})"
        if r["is_correct"]:
            print(f"  {idx:2d}. [{q.qid:<14}] {part:<6} | [{mark}] {r['chosen']}{time_note}")
        else:
            print(
                f"  {idx:2d}. [{q.qid:<14}] {part:<6} | [{mark}] Chọn: {r['chosen'] or '-'} -> Đúng: {r['correct']}{time_note}"
            )

    # Timing summary (if quiz mode)
    if timings and graded:
        total_sec = sum(timings.get(r["question"].qid, 0.0) for r in graded)
        avg_sec = total_sec / len(graded)
        by_part_times: dict[str, list[float]] = {}
        slow_items: list[tuple[str, str, float, int]] = []
        for r in graded:
            q = r["question"]
            p = _effective_part(q, r["detail"])
            s = timings.get(q.qid, 0.0)
            by_part_times.setdefault(p, []).append(s)
            tgt = ETS_QUIZ_TARGETS.get(p, 30)
            if s > tgt:
                slow_items.append((q.qid, p, s, tgt))
        print("\n--- THỐNG KÊ TỐC ĐỘ SO VỚI CHUẨN ETS ---")
        print(f"Tổng thời gian: {total_sec:.1f}s ({total_sec/60:.1f} phút) | Trung bình: {avg_sec:.1f}s/câu")
        for p, vals in sorted(by_part_times.items()):
            tgt = ETS_QUIZ_TARGETS.get(p, 30)
            p_avg = sum(vals) / len(vals)
            verdict = "ĐẠT" if p_avg <= tgt else "VƯỢT CHUẨN"
            print(f"  - {p}: {p_avg:.1f}s/câu ({len(vals)} câu) vs ETS <= {tgt}s -> {verdict}")
        if slow_items:
            print("  Câu vượt tốc độ ETS: " + ", ".join(f"{qid} ({s:.1f}s/{tgt}s)" for qid, _, s, tgt in slow_items))

    # Detailed explanations
    to_explain = graded if show_all else wrong_rows
    if not to_explain:
        print("\nXuất sắc! Không có câu sai nào.")
        return

    title = "GIẢI THÍCH CHI TIẾT (TẤT CẢ CÂU)" if show_all else f"GIẢI THÍCH CHI TIẾT CÁC CÂU SAI ({len(wrong_rows)} CÂU)"
    print(f"\n--- {title} ---")
    printed_transcripts: set[str] = set()
    for r in to_explain:
        q = r["question"]
        detail: DetailedAnswer | None = r["detail"]
        print("")
        print(f">>> [{q.qid}] Bạn chọn: {r['chosen'] or '(bỏ qua)'} | Đáp án đúng: {r['correct']}")
        if q.stem:
            print(f"Đề: {q.stem}")
        if detail:
            if detail.transcript_md and detail.transcript_md not in printed_transcripts:
                printed_transcripts.add(detail.transcript_md)
                print("\n[Transcript / Ngữ cảnh bài nói]")
                print(detail.transcript_md)
                print("")
            print(detail.explanation_md)
        else:
            print("(Không tìm thấy mục giải thích chi tiết trong file đáp án.)")


# ---------------------------------------------------------------------------
# Subcommands
# ---------------------------------------------------------------------------

def cmd_status(args: argparse.Namespace) -> int:
    """Print ultra-compact (<250 tokens) snapshot for Quang or low-cost AI models."""
    err_log = Path(args.error_log).resolve()

    sum_cmd = ["summary", "--log", str(err_log), "--json"]
    if args.date:
        sum_cmd.extend(["--date", args.date])
    summary = run_sr_engine(sum_cmd, expect_json=True)

    w_cmd = ["weights", "--log", str(err_log), "--weekly-minutes", str(args.weekly_minutes), "--json"]
    weights = run_sr_engine(w_cmd, expect_json=True)

    # Scan exercise packs & audio players in PLAN_DIR
    ex_files = sorted(PLAN_DIR.glob("*_exercises.md"))
    total_qs = 0
    for f in ex_files:
        try:
            total_qs += len(parse_exercise_file(f).questions)
        except Exception:
            pass
    audio_dir = PLAN_DIR / "audio_players"
    audio_files = sorted(audio_dir.glob("*.html")) if audio_dir.is_dir() else []

    ta = summary["priority_tiers_active"]
    sister_ids: list[str] = summary.get("needs_sister_question_active_ids", [])
    sister_cnt = summary.get("needs_sister_question_active_count", 0)
    if sister_ids:
        shown = sister_ids[:6]
        extra = f"+{len(sister_ids) - 6}" if len(sister_ids) > 6 else ""
        sister_str = f"{sister_cnt} ({','.join(shown)}{extra})"
    else:
        sister_str = "0"

    w_tokens = []
    for row in weights["parts"]:
        p_num = row["part"].replace("Part ", "P")
        w_tokens.append(f"{p_num}:{row['weight_pct']:.1f}%({row['weekly_minutes_rounded']}m)")

    print(f"[TOEIC SNAPSHOT {summary['as_of_date']} | Target 700/990]")
    print(
        f"SR: active={summary['active_open']} due={summary['due_as_of_date']} "
        f"grad={summary['graduated']} arch={summary['archived']} | "
        f"★{ta['★']} ★★{ta['★★']} ★★★{ta['★★★']}"
    )
    print(f"Sister Alerts (★★/★★★): {sister_str}")
    print(f"7-Part Weights ({int(round(weights['weekly_minutes']))}m/wk): {' '.join(w_tokens)}")
    print(
        f"Library: {len(ex_files)} exercise packs ({total_qs} Qs) | "
        f"{len(audio_files)} offline audio players"
    )
    return 0


def cmd_due(args: argparse.Namespace) -> int:
    """Display top N due SR items cleanly (hiding answers unless --show-answers)."""
    err_log = Path(args.error_log).resolve()
    cmd = ["due", "--log", str(err_log), "--limit", str(args.limit), "--json"]
    if args.date:
        cmd.extend(["--date", args.date])
    if args.part:
        cmd.extend(["--part", args.part])
    res = run_sr_engine(cmd, expect_json=True)

    part_note = f" | Lọc: {res['part_filter']}" if res.get("part_filter") else ""
    mode_note = "HIỂN THỊ ĐÁP ÁN" if args.show_answers else "TỰ KIỂM TRA (ẨN ĐÁP ÁN)"
    print(
        f"=== ÔN TẬP SR ĐẾN HẠN ({res['date']}{part_note}) — "
        f"{res['returned']}/{res['total_due']} câu | {mode_note} ==="
    )
    if not res["items"]:
        print("Không có câu SR nào đến hạn.")
        return 0

    for idx, it in enumerate(res["items"], start=1):
        tier = it.get("priority_tier", "★")
        sis = " [CẦN CÂU BIẾN THỂ]" if it.get("needs_sister_question") else ""
        print(f"\n{idx:2d}. [{it['id']}] {it['part']} | {tier}{sis}")
        print(f"    Dạng: {it.get('dang_cau') or '-'}")
        de_bai = (it.get("de_bai") or "").strip()
        if de_bai:
            parts = [p.strip() for p in de_bai.split(" || ") if p.strip()]
            print(f"    Đề: {parts[0]}")
            for extra in parts[1:]:
                print(f"        {extra}")
        else:
            print("    Đề: (không có văn bản đề)")
        if args.show_answers:
            print(
                f"    >> Đáp án đúng: {it.get('dap_an_dung') or '-'} | "
                f"Lần trước chọn: {it.get('toi_chon') or '-'} | "
                f"Nguyên nhân: {it.get('nguyen_nhan_sai') or '-'}"
            )

    if not args.show_answers:
        print("\n(Gợi ý: chạy lại lệnh kèm --show-answers để xem đáp án và đối chiếu.)")
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    """List every *_exercises.md (with parsed question count) and audio_players/*.html."""
    ex_files = sorted(PLAN_DIR.glob("*_exercises.md"))
    print(f"=== BỘ ĐỀ LUYỆN TẬP OFFLINE ({PLAN_DIR}) ===")
    if not ex_files:
        print("  (Chưa có file *_exercises.md nào)")
    else:
        print(f"  {'File đề bài':<42} {'Số câu':>7} {'Số phần':>8} {'File đáp án':>12} {'Dung lượng':>11}")
        print("  " + "-" * 84)
        total_qs = 0
        for f in ex_files:
            pack = parse_exercise_file(f)
            q_cnt = len(pack.questions)
            total_qs += q_cnt
            ans_name = f.name[: -len("_exercises.md")] + "_answers_and_explanations.md"
            ans_ok = "CÓ" if (f.parent / ans_name).exists() else "THIẾU"
            print(
                f"  {f.name:<42} {q_cnt:>7} {len(pack.sections):>8} {ans_ok:>12} {_human_size(f.stat().st_size):>11}"
            )
        print("  " + "-" * 84)
        print(f"  {'TỔNG (' + str(len(ex_files)) + ' bộ đề)':<42} {total_qs:>7}")

    audio_dir = PLAN_DIR / "audio_players"
    audio_files = sorted(audio_dir.glob("*.html")) if audio_dir.is_dir() else []
    print(f"\n=== TRÌNH PHÁT AUDIO OFFLINE ({audio_dir}) ===")
    if not audio_files:
        print("  (Chưa có file audio_players/*.html nào)")
    else:
        print(f"  {'File HTML Audio Player':<48} {'Tracks MP3':>11} {'Dung lượng':>12}")
        print("  " + "-" * 75)
        total_bytes = 0
        total_tracks = 0
        for f in audio_files:
            size = f.stat().st_size
            total_bytes += size
            content = f.read_text(encoding="utf-8", errors="ignore")
            tracks = len(_AUDIO_DATA_URI_RE.findall(content))
            total_tracks += tracks
            print(f"  {f.name:<48} {tracks:>11} {_human_size(size):>12}")
        print("  " + "-" * 75)
        print(f"  {'TỔNG (' + str(len(audio_files)) + ' player)':<48} {total_tracks:>11} {_human_size(total_bytes):>12}")
    return 0


def _parse_answers_input(
    answers_str: str | None,
    map_str: str | None,
    scope_questions: list[ExerciseQuestion],
    all_questions: list[ExerciseQuestion],
) -> list[tuple[ExerciseQuestion, str]]:
    """Parse --answers ('1B 2A 3C ...' or 'B A C') or --map ('W1_D1_Q01=B,...')."""
    by_qid = {q.qid.upper(): q for q in all_questions}
    results: list[tuple[ExerciseQuestion, str]] = []
    seen_qids: set[str] = set()

    if map_str:
        tokens = [t.strip() for t in re.split(r"[,;\s]+", map_str.strip()) if t.strip()]
        for tok in tokens:
            m = re.match(r"^([A-Za-z0-9_]+)\s*[:=\-]\s*([A-Da-d])$", tok)
            if not m:
                raise ValueError(f"Sai định dạng --map ở '{tok}' (cần dạng ID=B, ví dụ W1_D1_Q01=B)")
            qid_key = m.group(1).upper()
            letter = m.group(2).upper()
            if qid_key not in by_qid:
                raise KeyError(f"Không tìm thấy mã câu '{m.group(1)}' trong file đề.")
            q = by_qid[qid_key]
            if q.qid in seen_qids:
                raise ValueError(f"Mã câu '{q.qid}' bị nhập trùng.")
            seen_qids.add(q.qid)
            results.append((q, letter))
        return results

    if not answers_str or not answers_str.strip():
        raise ValueError("Cần truyền --answers \"1B 2A ...\" hoặc --map \"W1_D1_Q01=B,...\"")

    raw = answers_str.strip()
    tokens = [t for t in re.split(r"[,;\s]+", raw) if t]

    # Case 1: Pure contiguous letters string like "BACD"
    if len(tokens) == 1 and re.fullmatch(r"[A-Da-d]+", tokens[0]):
        letters = list(tokens[0].upper())
        if len(letters) > len(scope_questions):
            raise ValueError(
                f"Bạn nhập {len(letters)} đáp án nhưng phạm vi chỉ có {len(scope_questions)} câu."
            )
        return [(scope_questions[i], letters[i]) for i in range(len(letters))]

    # Case 2: Space-separated single letters like "B A C D"
    if all(re.fullmatch(r"[A-Da-d]", t) for t in tokens):
        if len(tokens) > len(scope_questions):
            raise ValueError(
                f"Bạn nhập {len(tokens)} đáp án nhưng phạm vi chỉ có {len(scope_questions)} câu."
            )
        return [(scope_questions[i], tokens[i].upper()) for i in range(len(tokens))]

    # Case 3: Numbered or ID-keyed pairs like "1B 2A 3.C 4:D 5=A" or "W1_D1_Q01=B"
    by_local = {}
    for pos, q in enumerate(scope_questions, start=1):
        # Support 1-based index within scope; also keep local_num fallback if unique
        by_local[pos] = q
    local_num_map = {q.local_num: q for q in scope_questions}
    use_local_num = len(local_num_map) == len(scope_questions)

    for tok in tokens:
        m_id = re.match(r"^([A-Za-z][A-Za-z0-9_]+)\s*[:=\-]\s*([A-Da-d])$", tok)
        if m_id:
            qid_key = m_id.group(1).upper()
            if qid_key not in by_qid:
                raise KeyError(f"Không tìm thấy mã câu '{m_id.group(1)}' trong file đề.")
            q = by_qid[qid_key]
            letter = m_id.group(2).upper()
        else:
            m_num = re.match(r"^(\d+)\s*[.:\-=]?\s*([A-Da-d])$", tok)
            if not m_num:
                raise ValueError(
                    f"Không hiểu đáp án '{tok}' (dùng dạng '1B 2A 3C' hoặc '--map W1_D1_Q01=B')."
                )
            num = int(m_num.group(1))
            letter = m_num.group(2).upper()
            if num in by_local:
                q = by_local[num]
            elif use_local_num and num in local_num_map:
                q = local_num_map[num]
            else:
                raise ValueError(
                    f"Số câu {num} nằm ngoài phạm vi hiện tại (1..{len(scope_questions)})."
                )
        if q.qid in seen_qids:
            raise ValueError(f"Câu '{q.qid}' bị nhập trùng đáp án.")
        seen_qids.add(q.qid)
        results.append((q, letter))

    return results


def cmd_grade(args: argparse.Namespace) -> int:
    """Offline instant grading + Vietnamese explanations + optional SR logging."""
    t0 = time.perf_counter()
    ex_path = resolve_exercise_file(args.file)
    ans_path = resolve_answer_file(ex_path, args.answer_file)

    ex_pack = parse_exercise_file(ex_path)
    ans_pack = parse_answer_file(ans_path)

    scope_qs, scope_label = select_section(ex_pack, args.section)
    pairs = _parse_answers_input(args.answers, args.map, scope_qs, ex_pack.questions)

    graded: list[dict[str, Any]] = []
    for q, chosen in pairs:
        detail = ans_pack.details.get(q.qid)
        correct = (detail.letter if detail and detail.letter else ans_pack.quick_map.get(q.qid, ""))
        if not correct:
            raise KeyError(f"Không tìm thấy đáp án cho mã câu '{q.qid}' trong {ans_path.name}")
        graded.append(
            {
                "question": q,
                "detail": detail,
                "chosen": chosen,
                "correct": correct,
                "is_correct": chosen == correct,
            }
        )

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    _print_grading_report(
        graded=graded,
        header_label=f"{ex_path.name} ({scope_label})",
        elapsed_ms=elapsed_ms,
        show_all=args.show_all,
    )

    if args.log:
        _log_graded_results(
            graded=graded,
            error_log_path=Path(args.error_log).resolve(),
            log_date=args.date,
            cause_override=args.cause,
            sister=args.sister,
        )
    return 0


def cmd_quiz(args: argparse.Namespace) -> int:
    """Interactive timed terminal quiz mode with ETS pacing targets & offline grading."""
    ex_path = resolve_exercise_file(args.file)
    ans_path = resolve_answer_file(ex_path, args.answer_file)

    ex_pack = parse_exercise_file(ex_path)
    ans_pack = parse_answer_file(ans_path)

    # Pick section interactively if not specified and multiple sections exist
    section_spec = args.section
    if not section_spec and not args.all and len(ex_pack.sections) > 1:
        print(f"=== CHỌN PHẦN LUYỆN TẬP: {ex_path.name} ({len(ex_pack.questions)} câu) ===")
        for sec in ex_pack.sections:
            print(f"  [{sec.index}] {sec.title} ({len(sec.questions)} câu)")
        print("  [all] Làm toàn bộ file")
        try:
            choice = input("Chọn số phần (Enter = Phần 1, q = thoát): ").strip()
        except EOFError:
            choice = "1"
        if choice.lower() == "q":
            print("Đã thoát.")
            return 0
        section_spec = choice or "1"

    scope_qs, scope_label = select_section(ex_pack, section_spec)
    if args.limit and args.limit > 0:
        scope_qs = scope_qs[: args.limit]

    if not scope_qs:
        print("Không có câu hỏi nào trong phạm vi đã chọn.")
        return 1

    print("=" * 72)
    print(f"CHẾ ĐỘ LÀM BÀI BẤM GIỜ — {ex_path.name}")
    print(f"Phạm vi: {scope_label} ({len(scope_qs)} câu)")
    print("Lệnh: nhập A/B/C/D | s = bỏ qua | p = xem lại đoạn văn/bảng | q = dừng & chấm ngay")
    print("=" * 72)

    graded: list[dict[str, Any]] = []
    timings: dict[str, float] = {}
    last_context = ""

    for idx, q in enumerate(scope_qs, start=1):
        detail = ans_pack.details.get(q.qid)
        part = _effective_part(q, detail)
        ets_target = ETS_QUIZ_TARGETS.get(part, 30)
        valid_opts = sorted(q.options.keys()) or ["A", "B", "C", "D"]
        opt_hint = "/".join(valid_opts)

        # Display passage/graphic context once when entering a new passage group
        if q.context and q.context != last_context:
            print("\n" + "-" * 72)
            print("[NGỮ CẢNH / ĐOẠN VĂN / BẢNG BIỂU]")
            print(q.context)
            print("-" * 72)
            last_context = q.context

        print(f"\nCâu {idx}/{len(scope_qs)} [{q.qid}] ({part} · Mục tiêu ETS <= {ets_target}s)")
        if q.stem:
            print(f"  {q.stem}")
        else:
            print(f"  (Chọn phương án điền vào chỗ trống [{q.local_num}] trong đoạn văn trên)")
        for opt_k in valid_opts:
            print(f"    ({opt_k}) {q.options.get(opt_k, '')}")

        q_start = time.monotonic()
        chosen = ""
        stop_early = False
        while True:
            try:
                raw = input(f"Đáp án ({opt_hint}, s=bỏ qua, q=chấm): ").strip().upper()
            except (EOFError, KeyboardInterrupt):
                stop_early = True
                break
            if raw == "Q":
                stop_early = True
                break
            if raw == "P":
                if q.context:
                    print("\n[XEM LẠI NGỮ CẢNH]")
                    print(q.context)
                else:
                    print("  (Câu này không có đoạn văn/bảng kèm theo.)")
                continue
            if raw == "S":
                chosen = ""
                break
            if raw in valid_opts:
                chosen = raw
                break
            print(f"  Vui lòng nhập một trong [{opt_hint}], 's' (bỏ qua), 'p' (xem đoạn văn), hoặc 'q' (dừng & chấm).")

        if stop_early:
            print("\n(Đã dừng sớm — tiến hành chấm các câu đã trả lời.)")
            break

        elapsed = time.monotonic() - q_start
        timings[q.qid] = elapsed

        correct = (detail.letter if detail and detail.letter else ans_pack.quick_map.get(q.qid, ""))
        if not correct:
            raise KeyError(f"Không tìm thấy đáp án cho mã câu '{q.qid}' trong {ans_path.name}")
        is_correct = chosen == correct
        row = {
            "question": q,
            "detail": detail,
            "chosen": chosen,
            "correct": correct,
            "is_correct": is_correct,
        }
        graded.append(row)

        if args.instant:
            pace = "ĐẠT" if elapsed <= ets_target else "CHẬM"
            if is_correct:
                print(f"  => ĐÚNG ({correct}) | {elapsed:.1f}s ({pace} vs <= {ets_target}s)")
            else:
                print(f"  => SAI (Chọn {chosen or '-'}, Đúng {correct}) | {elapsed:.1f}s ({pace})")
                if detail:
                    print(detail.explanation_md)

    if not graded:
        print("Chưa có câu nào được trả lời.")
        return 0

    t_grade = time.perf_counter()
    _print_grading_report(
        graded=graded,
        header_label=f"QUIZ {ex_path.name} ({scope_label})",
        elapsed_ms=(time.perf_counter() - t_grade) * 1000.0,
        show_all=False,
        timings=timings,
    )

    if args.log:
        # Log all answered/skipped questions
        _log_graded_results(
            graded=graded,
            error_log_path=Path(args.error_log).resolve(),
            log_date=args.date,
            cause_override=args.cause,
            sister=args.sister,
        )
    return 0


# ---------------------------------------------------------------------------
# CLI Entrypoint
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="quick_study.py",
        description="Zero-token offline TOEIC study, grading, timed quiz & SR CLI.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # status
    p_status = sub.add_parser("status", help="Ultra-compact (<250 tokens) TOEIC & SR snapshot")
    p_status.add_argument("--date", default=None, help="As-of date YYYY-MM-DD (default: today)")
    p_status.add_argument("--weekly-minutes", type=float, default=270.0, help="Weekly study minutes (default: 270)")
    p_status.add_argument("--error-log", default=str(DEFAULT_ERROR_LOG), help="Path to error_log.json")

    # due
    p_due = sub.add_parser("due", help="Show top N due SR items cleanly (hides answers by default)")
    p_due.add_argument("--limit", type=int, default=10, help="Max due items to display (default: 10)")
    p_due.add_argument("--part", default=None, help="Filter by Part (e.g. 'Part 5' or '5')")
    p_due.add_argument("--date", default=None, help="As-of date YYYY-MM-DD (default: today)")
    p_due.add_argument("--show-answers", action="store_true", help="Reveal correct answers and past mistakes")
    p_due.add_argument("--error-log", default=str(DEFAULT_ERROR_LOG), help="Path to error_log.json")

    # list
    sub.add_parser("list", help="List all *_exercises.md packs and offline audio_players/*.html")

    # grade
    p_grade = sub.add_parser("grade", help="Grade answers offline in <0.1s with full Vietnamese explanations")
    p_grade.add_argument("--file", required=True, help="Exercise markdown file (e.g. week1_exercises.md)")
    p_grade.add_argument("--answers", default=None, help='Answers string, e.g. "1B 2A 3C" or "BACD"')
    p_grade.add_argument("--map", default=None, help='Explicit ID map, e.g. "W1_D1_Q01=B,W1_D1_Q02=A"')
    p_grade.add_argument("--section", default=None, help="Section index (e.g. 2) or title keyword (e.g. 6A)")
    p_grade.add_argument("--answer-file", default=None, help="Optional custom answer markdown file path")
    p_grade.add_argument("--show-all", action="store_true", help="Show explanations for correct answers too")
    p_grade.add_argument("--log", action="store_true", help="Log outcomes into error_log.json via sr_engine.py log")
    p_grade.add_argument("--sister", action="store_true", help="Pass --sister flag when logging to sr_engine.py")
    p_grade.add_argument("--date", default=None, help="Log date YYYY-MM-DD (default: today)")
    p_grade.add_argument("--cause", default=None, help="Override mistake cause when logging wrong answers")
    p_grade.add_argument("--error-log", default=str(DEFAULT_ERROR_LOG), help="Path to error_log.json")

    # quiz
    p_quiz = sub.add_parser("quiz", help="Interactive timed terminal quiz vs ETS pacing targets")
    p_quiz.add_argument("--file", required=True, help="Exercise markdown file (e.g. week1_exercises.md)")
    p_quiz.add_argument("--section", default=None, help="Section index (e.g. 1) or title keyword (e.g. 6A)")
    p_quiz.add_argument("--all", action="store_true", help="Quiz all questions in the file without menu")
    p_quiz.add_argument("--limit", type=int, default=0, help="Limit number of questions in this session")
    p_quiz.add_argument("--instant", action="store_true", help="Show feedback immediately after each question")
    p_quiz.add_argument("--answer-file", default=None, help="Optional custom answer markdown file path")
    p_quiz.add_argument("--log", action="store_true", help="Log outcomes into error_log.json via sr_engine.py log")
    p_quiz.add_argument("--sister", action="store_true", help="Pass --sister flag when logging to sr_engine.py")
    p_quiz.add_argument("--date", default=None, help="Log date YYYY-MM-DD (default: today)")
    p_quiz.add_argument("--cause", default=None, help="Override mistake cause when logging wrong answers")
    p_quiz.add_argument("--error-log", default=str(DEFAULT_ERROR_LOG), help="Path to error_log.json")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "status":
            return cmd_status(args)
        if args.command == "due":
            return cmd_due(args)
        if args.command == "list":
            return cmd_list(args)
        if args.command == "grade":
            return cmd_grade(args)
        if args.command == "quiz":
            return cmd_quiz(args)
    except (FileNotFoundError, KeyError, ValueError, RuntimeError) as exc:
        print(f"Lỗi: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
