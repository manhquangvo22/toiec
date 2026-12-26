#!/usr/bin/env python3
"""Read-only QA audit tool for the TOEIC study library.

Pure Python 3 standard library (zero external dependencies, 100% read-only).
Audits:
  1. Every *_exercises.md and matching *_answers_and_explanations.md pair:
     - Matching answer file presence (and orphaned answer files)
     - 100% 1-1 QID match between exercise file and Section II detailed answers
     - Quick Answer Key (Section I) 100% agreement with Section II when present
     - Zero answer-key leaks ("Đáp án đúng:") inside *_exercises.md
     - A/B/C/D answer distribution summary (per pack & aggregate)
  2. Every audio_players/*.html file:
     - Extract inline data:audio/(mpeg|mp3);base64,... clips and JS audio maps
     - Validate strict base64 decoding and MP3 header (ID3 or 0xFF + 0xE0 sync)
     - Report clip counts, decoded audio bytes, and HTML file size
  3. Source data integrity:
     - normalized_errors.csv readable with valid header and non-empty rows
     - stats_report.json valid non-empty JSON object
     - error_log.json valid JSON with all required fields on every entry in items
  4. Reference sources & answer-key verification (when sources/ exists):
     - Reject symlinks, unexpected subdirectories, and disallowed extensions (only .pdf, .md)
     - Verify .pdf files are non-empty with valid %PDF- magic header
     - Verify .md files are non-empty valid UTF-8
     - Parse Zenlish-2020-Answer-Key.md (Test 01..Test 05, Q001-Q200, A/B/C/D only, 0 'D' in Part 2)
     - Cross-check Part 5-6 answers against Zenlish-Part56-Test01/02/04.pdf when pdftotext is available

Exit code 0 if ALL checks pass, exit code 1 if ANY defect is found.
"""

from __future__ import annotations

import argparse
import base64
import binascii
import csv
import json
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

DEFAULT_ROOT = Path(__file__).resolve().parent

REQUIRED_ERROR_LOG_ITEM_FIELDS: tuple[str, ...] = (
    "id",
    "part",
    "dang_cau",
    "de_bai",
    "toi_chon",
    "dap_an_dung",
    "nguyen_nhan_sai",
    "giai_doan",
    "de_thi",
    "cau_so",
    "source_ids",
    "active",
    "graduated",
    "mistake_count",
    "streak_correct",
    "sr_stage_index",
    "next_review_date",
    "priority_tier",
    "repetition_weight",
    "needs_sister_question",
    "history",
)

# Exercise question headers:
# Supports: **1. [`QID`]**, **1. [QID]**, **1. `QID`** (with optional Câu/Q prefix)
_EX_Q_RE = re.compile(
    r"^\s*\*\*(?:(?:Câu|Q)\s*)?(\d+)\.?\s*"
    r"(?:\[\s*`?([A-Za-z][A-Za-z0-9_-]*)`?\s*\]|`([A-Za-z][A-Za-z0-9_-]*)`)\*\*"
)
_EX_OPT_RE = re.compile(
    r"^\s*(?:[-*]\s*)?(?:\*\*)?(?:\(([A-D])\)|([A-D])\.)(?:\*\*)?\s+\S"
)
_LEAK_RE = re.compile(r"Đáp án đúng\s*:", re.IGNORECASE)

# Answer file section dividers
_SEC1_RE = re.compile(r"^##\s+I(?:\b|\.)", re.MULTILINE)
_SEC2_RE = re.compile(r"^##\s+II(?:\b|\.)", re.MULTILINE)
_SEC3_RE = re.compile(r"^##\s+III(?:\b|\.)", re.MULTILINE)

# Section II detailed answer headers:
# 1) Heading (### / #### / ##### / ######) with same-line answer
_DETAIL_HDR_SAME_RE = re.compile(
    r"^\s*#{3,6}\s+(?:(?:Câu|Q)\s*)?(\d+)\.?\s+"
    r"(?:\[\s*`?([A-Za-z][A-Za-z0-9_-]*)`?\s*\]|`([A-Za-z][A-Za-z0-9_-]*)`|([A-Za-z][A-Za-z0-9_-]*\d[A-Za-z0-9_-]*))"
    r"(?:\s*\([^)]*\))?\s*[—–\-:]\s*"
    r"(?:\*\*)?Đáp án(?: đúng)?\s*:(?:\*\*)?\s*\*{0,2}\(?([A-D])\)?\*{0,2}",
    re.IGNORECASE,
)

# 2) Bold (**N. QID** or **N. [`QID`]** or **N. [QID]** or **N. `QID`**) with same-line answer
_DETAIL_BOLD_SAME_RE = re.compile(
    r"^\s*\*\*(?:(?:Câu|Q)\s*)?(\d+)\.?\s+"
    r"(?:\[\s*`?([A-Za-z][A-Za-z0-9_-]*)`?\s*\]|`([A-Za-z][A-Za-z0-9_-]*)`|([A-Za-z][A-Za-z0-9_-]*\d[A-Za-z0-9_-]*))"
    r"(?:\s*\([^)]*\))?(?:\*\*)?\s*[—–\-:]\s*"
    r"(?:\*\*)?Đáp án(?: đúng)?\s*:(?:\*\*)?\s*\*{0,2}\(?([A-D])\)?\*{0,2}",
    re.IGNORECASE,
)

# 3) Heading-only question header (answer expected on subsequent bullet)
_DETAIL_HDR_ONLY_RE = re.compile(
    r"^\s*#{3,6}\s+(?:(?:Câu|Q)\s*)?(\d+)\.?\s+"
    r"(?:\[\s*`?([A-Za-z][A-Za-z0-9_-]*)`?\s*\]|`([A-Za-z][A-Za-z0-9_-]*)`|([A-Za-z][A-Za-z0-9_-]*\d[A-Za-z0-9_-]*))"
    r"(?:\s*\([^)]*\))?\s*(?:[—–\-:].*)?$",
    re.IGNORECASE,
)

# 4) Bold-only question header (answer expected on subsequent bullet)
_DETAIL_BOLD_ONLY_RE = re.compile(
    r"^\s*\*\*(?:(?:Câu|Q)\s*)?(\d+)\.?\s+"
    r"(?:\[\s*`?([A-Za-z][A-Za-z0-9_-]*)`?\s*\]|`([A-Za-z][A-Za-z0-9_-]*)`|([A-Za-z][A-Za-z0-9_-]*\d[A-Za-z0-9_-]*))"
    r"(?:\s*\([^)]*\))?\*\*\s*(?:[—–\-:].*)?$",
    re.IGNORECASE,
)

# 5) Bullet answer line inside a Section II question block
_DETAIL_BULLET_ANS_RE = re.compile(
    r"^\s*[-*]\s*\*\*Đáp án(?: đúng)?\s*:\*\*\s*\*{0,2}\(?([A-D])\)?\*{0,2}(?:\b|\s|\)|$)",
    re.IGNORECASE,
)

# Section I Quick Answer Key patterns
_MD_TABLE_SEP_RE = re.compile(r"^\|[\s:\-|]+\|$")
_QK_INLINE_EXPLICIT_RE = re.compile(
    r"`([A-Za-z][A-Za-z0-9_-]+)`\s*(?:[:—–\-]\s*)?(?:\*\*\(?([A-D])\)?\*\*|\*\(?([A-D])\)?\*)"
)
_QK_BULLET_EXPLICIT_RE = re.compile(
    r"^\s*[-*]\s*(?:\d+\.\s*)?\[?`([A-Za-z][A-Za-z0-9_-]+)`\]?\s*[:—–\-]\s*\*{0,2}\(?([A-D])\)?\*{0,2}(?:\b|\s|\(|$)"
)
_QK_NUMBERED_RE = re.compile(
    r"(?<!\d)(\d+)\.\s*(?:\*\*\(?([A-D])\)?\*\*|\*\(?([A-D])\)?\*)"
)

# Audio HTML extraction patterns
_DATA_URI_PREFIX_RE = re.compile(
    r"^data:audio/(?:mpeg|mp3);base64,",
    re.IGNORECASE,
)
_DATA_URI_QUOTED_RE = re.compile(
    r"""(["'`])data:audio/(?:mpeg|mp3);base64,([^"'`]+)\1""",
    re.IGNORECASE,
)
_DATA_URI_UNQUOTED_RE = re.compile(
    r"data:audio/(?:mpeg|mp3);base64,([A-Za-z0-9+/=]{16,})",
    re.IGNORECASE,
)
_JS_AUDIO_CONST_RE = re.compile(
    r"(?:(?:const|let|var)\s+|window\.)((?=[A-Z])[A-Z0-9_]*(?:AUDIO|CLIPS|MP3)[A-Z0-9_]*)\s*=\s*"
)
_JS_PACK_CONST_RE = re.compile(
    r"(?:(?:const|let|var)\s+|window\.)(PACK_DATA|PACK)\s*=\s*"
)

# Reference sources & Zenlish answer-key constants
ALLOWED_SOURCE_EXTENSIONS: frozenset[str] = frozenset({".pdf", ".md"})
ZENLISH_ANSWER_KEY_NAME = "Zenlish-2020-Answer-Key.md"
ZENLISH_EXPECTED_TESTS: tuple[str, ...] = (
    "Test 01",
    "Test 02",
    "Test 03",
    "Test 04",
    "Test 05",
)
ZENLISH_PART56_PDFS: tuple[tuple[str, str, int, int], ...] = (
    # (test_name, pdf_filename, min_with_pdftohtml, min_pdftotext_only)
    ("Test 01", "Zenlish-Part56-Test01.pdf", 46, 46),
    ("Test 02", "Zenlish-Part56-Test02.pdf", 46, 46),
    # Test 04 Q134 has no letter, red highlight, or (A)-(D) gloss table in the source PDF
    ("Test 04", "Zenlish-Part56-Test04.pdf", 45, 38),
)
_AK_TEST_HDR_RE = re.compile(r"^##\s+(Test\s+\d+)\s*$")
_AK_ROW_RE = re.compile(r"^Q(\d{3})[–\-](\d{3}):\s*(\S+)\s*$")


@dataclass
class ExerciseParseResult:
    qids: list[str] = field(default_factory=list)
    duplicates: list[str] = field(default_factory=list)
    option_counts: dict[str, int] = field(default_factory=dict)
    leaks: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class QuickKeyParseResult:
    entries: list[tuple[str | None, str]] = field(default_factory=list)
    explicit_map: dict[str, str] = field(default_factory=dict)
    duplicates: list[str] = field(default_factory=list)
    formats: list[str] = field(default_factory=list)


@dataclass
class AnswerParseResult:
    has_section_1: bool = False
    has_section_2: bool = False
    quick_key: QuickKeyParseResult = field(default_factory=QuickKeyParseResult)
    detail_map: dict[str, str] = field(default_factory=dict)
    detail_order: list[str] = field(default_factory=list)
    detail_duplicates: list[str] = field(default_factory=list)
    detail_missing_letter: list[str] = field(default_factory=list)


def _first_non_none(*values: str | None) -> str:
    for val in values:
        if val is not None:
            return val
    raise ValueError("Expected at least one captured regex group")


def parse_exercise_file(path: Path) -> ExerciseParseResult:
    """Parse question IDs, option counts, and answer leaks from an *_exercises.md file."""
    text = path.read_text(encoding="utf-8")
    result = ExerciseParseResult()
    seen: set[str] = set()
    cur_qid: str | None = None
    cur_opts: set[str] = set()

    def flush_opts() -> None:
        nonlocal cur_qid, cur_opts
        if cur_qid is not None:
            result.option_counts[cur_qid] = len(cur_opts)
        cur_qid = None
        cur_opts = set()

    for line_no, line in enumerate(text.splitlines(), start=1):
        if _LEAK_RE.search(line):
            result.leaks.append({"line": line_no, "snippet": line.strip()[:120]})

        m_q = _EX_Q_RE.match(line)
        if m_q:
            flush_opts()
            qid = _first_non_none(m_q.group(2), m_q.group(3)).strip()
            if qid in seen:
                result.duplicates.append(qid)
            seen.add(qid)
            result.qids.append(qid)
            cur_qid = qid
            continue

        if cur_qid is not None:
            m_opt = _EX_OPT_RE.match(line)
            if m_opt:
                letter = _first_non_none(m_opt.group(1), m_opt.group(2)).upper()
                cur_opts.add(letter)
            elif line.startswith("## ") or line.startswith("### ") or line.strip() == "---":
                flush_opts()

    flush_opts()
    return result


def parse_quick_answer_key(sec1_text: str) -> QuickKeyParseResult:
    """Parse Section I Quick Answer Key across tables, explicit backtick QIDs, and numbered bullets."""
    result = QuickKeyParseResult()
    formats_seen: set[str] = set()
    lines = sec1_text.splitlines()
    i = 0

    while i < len(lines):
        ln = lines[i].strip()

        # 1) Markdown table block
        if ln.startswith("|") and i + 1 < len(lines) and _MD_TABLE_SEP_RE.match(lines[i + 1].strip()):
            headers = [h.strip().lower() for h in ln.strip("|").split("|")]
            id_col: int | None = None
            ans_col: int | None = None
            for col_idx, h in enumerate(headers):
                if id_col is None and (
                    "mã câu" in h or h == "id" or "question id" in h or h == "qid"
                ):
                    id_col = col_idx
                if (
                    ans_col is None
                    and ("đáp án" in h or "answer" in h)
                    and not any(skip in h for skip in ("gốc", "cũ", "chọn", "original"))
                ):
                    ans_col = col_idx
            i += 2
            while i < len(lines) and lines[i].strip().startswith("|"):
                if ans_col is not None:
                    cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                    if ans_col < len(cells):
                        m_ans = re.match(
                            r"^\*{0,2}\(?([A-D])\)?\*{0,2}(?:\b|\s|\(|$)",
                            cells[ans_col],
                        )
                        if m_ans:
                            letter = m_ans.group(1).upper()
                            formats_seen.add("table")
                            qid: str | None = None
                            if id_col is not None and id_col < len(cells):
                                m_id = re.search(r"`?([A-Za-z][A-Za-z0-9_-]+)`?", cells[id_col])
                                if m_id:
                                    qid = m_id.group(1)
                            if qid is not None:
                                if qid in result.explicit_map:
                                    result.duplicates.append(qid)
                                result.explicit_map[qid] = letter
                            result.entries.append((qid, letter))
                i += 1
            continue

        # 2) Inline backtick explicit-QID format (e.g. `P2_P4_Q01` **C** or 1. `P7T_Q01`: **C**)
        explicit_hits = _QK_INLINE_EXPLICIT_RE.findall(ln)
        if explicit_hits:
            formats_seen.add("inline_qid")
            for qid, l1, l2 in explicit_hits:
                letter = (l1 or l2).upper()
                if qid in result.explicit_map:
                    result.duplicates.append(qid)
                result.explicit_map[qid] = letter
                result.entries.append((qid, letter))
            i += 1
            continue

        # 3) Single explicit-QID bullet (e.g. - `Q01`: B)
        m_eb = _QK_BULLET_EXPLICIT_RE.match(ln)
        if m_eb:
            formats_seen.add("bullet_qid")
            qid = m_eb.group(1)
            letter = m_eb.group(2).upper()
            if qid in result.explicit_map:
                result.duplicates.append(qid)
            result.explicit_map[qid] = letter
            result.entries.append((qid, letter))
            i += 1
            continue

        # 4) Numbered bullets (e.g. 1. **B** · 2. **A** · 3. **C**)
        num_hits = _QK_NUMBERED_RE.findall(ln)
        if num_hits:
            formats_seen.add("numbered_bullet")
            for _, l1, l2 in num_hits:
                letter = (l1 or l2).upper()
                result.entries.append((None, letter))
            i += 1
            continue

        i += 1

    result.formats = sorted(formats_seen)
    return result


def parse_answer_file(path: Path) -> AnswerParseResult:
    """Parse Section I Quick Answer Key and Section II Detailed Answers."""
    text = path.read_text(encoding="utf-8")
    result = AnswerParseResult()

    m_sec1 = _SEC1_RE.search(text)
    m_sec2 = _SEC2_RE.search(text)
    result.has_section_1 = m_sec1 is not None
    result.has_section_2 = m_sec2 is not None

    if m_sec1 and m_sec2 and m_sec1.start() < m_sec2.start():
        sec1_text = text[m_sec1.start() : m_sec2.start()]
        result.quick_key = parse_quick_answer_key(sec1_text)
    elif m_sec1 and not m_sec2:
        sec1_text = text[m_sec1.start() :]
        result.quick_key = parse_quick_answer_key(sec1_text)

    if not m_sec2:
        return result

    sec2_full = text[m_sec2.start() :]
    m_sec3 = _SEC3_RE.search(sec2_full)
    sec2_text = sec2_full[: m_sec3.start()] if m_sec3 else sec2_full

    cur_qid: str | None = None
    cur_letter: str = ""

    def flush_detail() -> None:
        nonlocal cur_qid, cur_letter
        if cur_qid is None:
            return
        if cur_qid in result.detail_map:
            result.detail_duplicates.append(cur_qid)
        result.detail_order.append(cur_qid)
        if cur_letter:
            result.detail_map[cur_qid] = cur_letter
        else:
            result.detail_map[cur_qid] = ""
            result.detail_missing_letter.append(cur_qid)
        cur_qid = None
        cur_letter = ""

    for line in sec2_text.splitlines():
        m_same = _DETAIL_HDR_SAME_RE.match(line) or _DETAIL_BOLD_SAME_RE.match(line)
        if m_same:
            flush_detail()
            cur_qid = _first_non_none(m_same.group(2), m_same.group(3), m_same.group(4)).strip()
            cur_letter = m_same.group(5).upper()
            continue

        m_hdr = _DETAIL_HDR_ONLY_RE.match(line) or _DETAIL_BOLD_ONLY_RE.match(line)
        if m_hdr:
            flush_detail()
            cur_qid = _first_non_none(m_hdr.group(2), m_hdr.group(3), m_hdr.group(4)).strip()
            cur_letter = ""
            continue

        if cur_qid is not None and not cur_letter:
            m_bul = _DETAIL_BULLET_ANS_RE.match(line)
            if m_bul:
                cur_letter = m_bul.group(1).upper()

    flush_detail()
    return result


def _format_distribution(counts: Counter[str]) -> dict[str, Any]:
    total = sum(counts.get(k, 0) for k in ("A", "B", "C", "D"))
    return {
        "total": total,
        "counts": {k: counts.get(k, 0) for k in ("A", "B", "C", "D")},
        "pct": {
            k: round(100.0 * counts.get(k, 0) / total, 1) if total else 0.0
            for k in ("A", "B", "C", "D")
        },
    }


def _check_quick_key_agreement(
    ex_qids: list[str],
    ans: AnswerParseResult,
) -> tuple[dict[str, Any], list[str]]:
    """Compare Section I Quick Answer Key against Section II detailed answers."""
    defects: list[str] = []
    qk = ans.quick_key
    info: dict[str, Any] = {
        "present": ans.has_section_1,
        "count": len(qk.entries),
        "explicit_count": len(qk.explicit_map),
        "formats": qk.formats,
        "mismatches": [],
        "missing_in_quick": [],
        "extra_in_quick": [],
        "duplicates": qk.duplicates,
    }

    if not ans.has_section_1:
        return info, defects

    if not qk.entries:
        defects.append("Section I Quick Answer Key header exists but 0 answer entries were parsed")
        return info, defects

    if qk.duplicates:
        defects.append(f"Duplicate QIDs in Quick Answer Key: {', '.join(qk.duplicates[:10])}")

    all_explicit = all(qid is not None for qid, _ in qk.entries)
    if all_explicit:
        # Direct 1-to-1 comparison by explicit QID
        for qid, detail_letter in ans.detail_map.items():
            if qid not in qk.explicit_map:
                info["missing_in_quick"].append(qid)
            elif detail_letter and qk.explicit_map[qid] != detail_letter:
                info["mismatches"].append(
                    {"qid": qid, "quick": qk.explicit_map[qid], "detail": detail_letter}
                )
        for qid in qk.explicit_map:
            if qid not in ans.detail_map and qid not in set(ex_qids):
                info["extra_in_quick"].append(qid)

        if info["missing_in_quick"]:
            defects.append(
                f"Quick Answer Key missing {len(info['missing_in_quick'])} QIDs from Section II: "
                f"{', '.join(info['missing_in_quick'][:5])}"
            )
        if info["extra_in_quick"]:
            defects.append(
                f"Quick Answer Key has {len(info['extra_in_quick'])} unknown QIDs: "
                f"{', '.join(info['extra_in_quick'][:5])}"
            )
        if info["mismatches"]:
            sample = ", ".join(
                f"{m['qid']}(QK={m['quick']}!=S2={m['detail']})" for m in info["mismatches"][:5]
            )
            defects.append(
                f"Quick Answer Key disagrees with Section II on {len(info['mismatches'])} question(s): {sample}"
            )
        return info, defects

    # Sequential (or mixed) quick key: verify explicit entries directly and align sequential entries
    for qid, qk_letter in qk.explicit_map.items():
        if qid in ans.detail_map and ans.detail_map[qid] and ans.detail_map[qid] != qk_letter:
            info["mismatches"].append(
                {"qid": qid, "quick": qk_letter, "detail": ans.detail_map[qid]}
            )

    ref_order: list[str] | None = None
    if len(qk.entries) == len(ex_qids):
        ref_order = ex_qids
    elif len(qk.entries) == len(ans.detail_order):
        ref_order = ans.detail_order
    else:
        defects.append(
            f"Quick Answer Key count ({len(qk.entries)}) does not match Exercise count ({len(ex_qids)}) "
            f"or Section II count ({len(ans.detail_order)})"
        )

    if ref_order is not None:
        seen_mismatch_qids = {m["qid"] for m in info["mismatches"]}
        for ref_qid, (entry_qid, qk_letter) in zip(ref_order, qk.entries):
            target_qid = entry_qid or ref_qid
            if target_qid in seen_mismatch_qids:
                continue
            detail_letter = ans.detail_map.get(target_qid, "")
            if detail_letter and detail_letter != qk_letter:
                info["mismatches"].append(
                    {"qid": target_qid, "quick": qk_letter, "detail": detail_letter}
                )
                seen_mismatch_qids.add(target_qid)

    if info["mismatches"]:
        sample = ", ".join(
            f"{m['qid']}(QK={m['quick']}!=S2={m['detail']})" for m in info["mismatches"][:5]
        )
        defects.append(
            f"Quick Answer Key disagrees with Section II on {len(info['mismatches'])} question(s): {sample}"
        )

    return info, defects


def audit_markdown_packs(root: Path) -> dict[str, Any]:
    """Audit all *_exercises.md and *_answers_and_explanations.md files in root."""
    ex_files = sorted(root.glob("*_exercises.md"))
    ans_files = sorted(root.glob("*_answers_and_explanations.md"))

    ex_stems = {p.name[: -len("_exercises.md")] for p in ex_files}
    ans_stems = {p.name[: -len("_answers_and_explanations.md")] for p in ans_files}
    orphaned_answers = sorted(
        f"{stem}_answers_and_explanations.md" for stem in (ans_stems - ex_stems)
    )

    packs: list[dict[str, Any]] = []
    agg_all: Counter[str] = Counter()
    agg_4opt: Counter[str] = Counter()
    agg_3opt: Counter[str] = Counter()

    for ex_path in ex_files:
        stem = ex_path.name[: -len("_exercises.md")]
        ans_path = root / f"{stem}_answers_and_explanations.md"
        defects: list[str] = []

        ex_res = parse_exercise_file(ex_path)
        if not ex_res.qids:
            defects.append(f"{ex_path.name}: 0 question IDs parsed")
        if ex_res.duplicates:
            defects.append(
                f"{ex_path.name}: duplicate QIDs ({', '.join(ex_res.duplicates[:5])})"
            )
        if ex_res.leaks:
            lines_str = ", ".join(f"L{lk['line']}" for lk in ex_res.leaks[:5])
            defects.append(
                f"{ex_path.name}: {len(ex_res.leaks)} answer-key leak(s) ('Đáp án đúng:') at {lines_str}"
            )

        pack_dist: Counter[str] = Counter()
        ans_exists = ans_path.exists()
        sec2_count = 0
        missing_in_sec2: list[str] = []
        extra_in_sec2: list[str] = []
        sec2_dups: list[str] = []
        sec2_missing_letter: list[str] = []
        qk_info: dict[str, Any] = {
            "present": False,
            "count": 0,
            "explicit_count": 0,
            "formats": [],
            "mismatches": [],
            "missing_in_quick": [],
            "extra_in_quick": [],
            "duplicates": [],
        }

        if not ans_exists:
            defects.append(f"Missing answer file: {ans_path.name}")
        else:
            ans_res = parse_answer_file(ans_path)
            sec2_count = len(ans_res.detail_map)
            sec2_dups = ans_res.detail_duplicates
            sec2_missing_letter = ans_res.detail_missing_letter

            if not ans_res.has_section_2:
                defects.append(f"{ans_path.name}: missing '## II' detailed answers section")

            ex_set = set(ex_res.qids)
            ans_set = set(ans_res.detail_map.keys())
            missing_in_sec2 = [q for q in ex_res.qids if q not in ans_set]
            extra_in_sec2 = [q for q in ans_res.detail_order if q not in ex_set]

            if missing_in_sec2:
                defects.append(
                    f"Section II missing {len(missing_in_sec2)} QID(s) from exercise file "
                    f"(e.g. {', '.join(missing_in_sec2[:5])})"
                )
            if extra_in_sec2:
                defects.append(
                    f"Section II has {len(extra_in_sec2)} extra QID(s) not in exercise file "
                    f"(e.g. {', '.join(extra_in_sec2[:5])})"
                )
            if sec2_dups:
                defects.append(
                    f"Section II has duplicate QIDs: {', '.join(sec2_dups[:5])}"
                )
            if sec2_missing_letter:
                defects.append(
                    f"Section II entries missing valid A/B/C/D answer: "
                    f"{', '.join(sec2_missing_letter[:5])}"
                )

            qk_info, qk_defects = _check_quick_key_agreement(ex_res.qids, ans_res)
            defects.extend(qk_defects)

            for qid, letter in ans_res.detail_map.items():
                if letter in ("A", "B", "C", "D"):
                    pack_dist[letter] += 1
                    agg_all[letter] += 1
                    opt_cnt = ex_res.option_counts.get(qid, 4)
                    if opt_cnt == 3:
                        agg_3opt[letter] += 1
                    else:
                        agg_4opt[letter] += 1

        packs.append(
            {
                "pack": stem,
                "exercise_file": ex_path.name,
                "answer_file": ans_path.name,
                "answer_exists": ans_exists,
                "exercise_q_count": len(ex_res.qids),
                "sec2_q_count": sec2_count,
                "missing_in_sec2": missing_in_sec2,
                "extra_in_sec2": extra_in_sec2,
                "exercise_duplicates": ex_res.duplicates,
                "sec2_duplicates": sec2_dups,
                "sec2_missing_letter": sec2_missing_letter,
                "quick_key": qk_info,
                "leaks": ex_res.leaks,
                "distribution": _format_distribution(pack_dist),
                "passed": len(defects) == 0,
                "defects": defects,
            }
        )

    all_defects: list[str] = []
    for orphan in orphaned_answers:
        all_defects.append(f"Orphaned answer file with no matching *_exercises.md: {orphan}")
    for p in packs:
        for d in p["defects"]:
            all_defects.append(f"[{p['pack']}] {d}")

    return {
        "pack_count": len(packs),
        "packs_passed": sum(1 for p in packs if p["passed"]),
        "packs_failed": sum(1 for p in packs if not p["passed"]),
        "orphaned_answer_files": orphaned_answers,
        "packs": packs,
        "answer_distribution": {
            "all": _format_distribution(agg_all),
            "four_option": _format_distribution(agg_4opt),
            "three_option_part2": _format_distribution(agg_3opt),
        },
        "passed": len(all_defects) == 0,
        "defects": all_defects,
    }


def _is_valid_mp3_header(raw: bytes) -> bool:
    """Return True if raw bytes begin with an ID3 tag or an MPEG audio frame sync."""
    if len(raw) < 4:
        return False
    if raw[:3] == b"ID3":
        return True
    return raw[0] == 0xFF and (raw[1] & 0xE0) == 0xE0


def _collect_pack_clip_refs(pack_obj: Any) -> list[str]:
    """Collect expected audio clip keys referenced by known PACK_DATA / PACK structures."""
    refs: list[str] = []
    if not isinstance(pack_obj, dict):
        return refs

    check_key = pack_obj.get("check_key")
    if isinstance(check_key, str) and check_key:
        refs.append(check_key)

    questions = pack_obj.get("questions")
    if isinstance(questions, list):
        for q in questions:
            if isinstance(q, dict):
                clips = q.get("clips")
                if isinstance(clips, dict):
                    for val in clips.values():
                        if isinstance(val, str) and val:
                            refs.append(val)

    talks = pack_obj.get("talks")
    if isinstance(talks, list):
        for talk in talks:
            if not isinstance(talk, dict):
                continue
            for key_name in ("intro_key", "talk_key", "audio_key"):
                val = talk.get(key_name)
                if isinstance(val, str) and val:
                    refs.append(val)
            t_qs = talk.get("questions")
            if isinstance(t_qs, list):
                for q in t_qs:
                    if isinstance(q, dict):
                        for key_name in ("audio_key", "clip_key", "q_key"):
                            val = q.get(key_name)
                            if isinstance(val, str) and val:
                                refs.append(val)
    return refs


def audit_audio_players(root: Path) -> dict[str, Any]:
    """Audit all audio_players/*.html embedded MP3 clips."""
    audio_dir = root / "audio_players"
    html_files = sorted(audio_dir.glob("*.html")) if audio_dir.is_dir() else []
    decoder = json.JSONDecoder()

    players: list[dict[str, Any]] = []
    all_defects: list[str] = []

    for html_path in html_files:
        defects: list[str] = [
            f"Disallowed AI-voice audio_players HTML file present: {html_path.name}"
        ]
        size_bytes = html_path.stat().st_size
        text = html_path.read_text(encoding="utf-8")

        clips: list[tuple[str, str]] = []
        matched_spans: list[tuple[int, int]] = []

        # 1) Quoted inline data:audio/(mpeg|mp3);base64,... URIs
        for idx, m in enumerate(_DATA_URI_QUOTED_RE.finditer(text), start=1):
            payload = m.group(2)
            if payload.strip():
                clips.append((f"data_uri#{idx}", payload))
                matched_spans.append((m.start(), m.end()))

        # 2) Unquoted inline data:audio/(mpeg|mp3);base64,... URIs not already captured
        for idx, m in enumerate(_DATA_URI_UNQUOTED_RE.finditer(text), start=1):
            if any(s <= m.start() and m.end() <= e for s, e in matched_spans):
                continue
            clips.append((f"data_uri_raw#{idx}", m.group(1)))

        # 3) JS audio map constants (e.g. const AUDIO_CLIPS = {...}; const AUDIO_B64 = {...};)
        audio_map_keys: set[str] = set()
        for m in _JS_AUDIO_CONST_RE.finditer(text):
            var_name = m.group(1)
            pos = m.end()
            if pos >= len(text) or text[pos] not in "{[":
                continue
            try:
                obj, _ = decoder.raw_decode(text, pos)
            except json.JSONDecodeError as exc:
                defects.append(f"Invalid JSON in JS constant {var_name}: {exc}")
                continue

            if isinstance(obj, dict):
                for key, val in obj.items():
                    audio_map_keys.add(str(key))
                    if not isinstance(val, str):
                        defects.append(f"{var_name}.{key}: expected base64 string, got {type(val).__name__}")
                        continue
                    if _DATA_URI_PREFIX_RE.match(val):
                        continue
                    clips.append((f"{var_name}.{key}", val))
            elif isinstance(obj, list):
                for idx, val in enumerate(obj):
                    if not isinstance(val, str):
                        defects.append(f"{var_name}[{idx}]: expected base64 string, got {type(val).__name__}")
                        continue
                    if _DATA_URI_PREFIX_RE.match(val):
                        continue
                    clips.append((f"{var_name}[{idx}]", val))

        # Optional reference check if PACK_DATA/PACK and a JS audio map are both present
        missing_refs: list[str] = []
        if audio_map_keys:
            for m_pack in _JS_PACK_CONST_RE.finditer(text):
                pos = m_pack.end()
                if pos < len(text) and text[pos] == "{":
                    try:
                        pack_obj, _ = decoder.raw_decode(text, pos)
                    except json.JSONDecodeError:
                        continue
                    for ref in _collect_pack_clip_refs(pack_obj):
                        if ref not in audio_map_keys and ref not in missing_refs:
                            missing_refs.append(ref)

        valid_clips = 0
        invalid_clips: list[dict[str, str]] = []
        decoded_audio_bytes = 0

        for label, b64_payload in clips:
            cleaned = re.sub(r"\s+", "", b64_payload)
            if not cleaned:
                invalid_clips.append({"clip": label, "reason": "empty base64 payload"})
                continue
            try:
                raw = base64.b64decode(cleaned, validate=True)
            except (binascii.Error, ValueError) as exc:
                invalid_clips.append({"clip": label, "reason": f"base64 decode error: {exc}"})
                continue

            decoded_audio_bytes += len(raw)
            if _is_valid_mp3_header(raw):
                valid_clips += 1
            else:
                invalid_clips.append(
                    {"clip": label, "reason": f"invalid MP3 header (0x{raw[:4].hex()})"}
                )

        if not clips:
            defects.append("No embedded MP3 audio clips found")
        if invalid_clips:
            sample = ", ".join(f"{c['clip']} ({c['reason']})" for c in invalid_clips[:5])
            defects.append(f"{len(invalid_clips)} invalid MP3 clip(s): {sample}")
        if missing_refs:
            defects.append(
                f"{len(missing_refs)} clip key(s) referenced in PACK data missing from audio map: "
                f"{', '.join(missing_refs[:5])}"
            )

        for d in defects:
            all_defects.append(f"[audio_players/{html_path.name}] {d}")

        players.append(
            {
                "file": html_path.name,
                "size_bytes": size_bytes,
                "clip_count": len(clips),
                "valid_clips": valid_clips,
                "invalid_clips": invalid_clips,
                "decoded_audio_bytes": decoded_audio_bytes,
                "missing_clip_refs": missing_refs,
                "passed": len(defects) == 0,
                "defects": defects,
            }
        )

    return {
        "player_count": len(players),
        "players_passed": sum(1 for p in players if p["passed"]),
        "players_failed": sum(1 for p in players if not p["passed"]),
        "total_clips": sum(p["clip_count"] for p in players),
        "total_valid_clips": sum(p["valid_clips"] for p in players),
        "players": players,
        "passed": len(all_defects) == 0,
        "defects": all_defects,
    }


def _is_strict_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_strict_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _validate_error_log_item(item: Any, dict_key: str | None = None) -> list[str]:
    """Validate required fields and types on one error_log.json item entry."""
    if not isinstance(item, dict):
        return [f"expected object, got {type(item).__name__}"]

    issues: list[str] = []
    missing = [f for f in REQUIRED_ERROR_LOG_ITEM_FIELDS if f not in item]
    if missing:
        issues.append(f"missing fields: {', '.join(missing)}")
        return issues

    if not isinstance(item["id"], str) or not item["id"].strip():
        issues.append("field 'id' must be non-empty string")
    elif dict_key is not None and item["id"] != dict_key:
        issues.append(f"dict key '{dict_key}' != item.id '{item['id']}'")

    for str_field in ("part", "dap_an_dung"):
        if not isinstance(item[str_field], str) or not item[str_field].strip():
            issues.append(f"field '{str_field}' must be non-empty string")

    for opt_str_field in ("dang_cau", "de_bai", "toi_chon", "nguyen_nhan_sai", "giai_doan", "priority_tier"):
        if not isinstance(item[opt_str_field], str):
            issues.append(f"field '{opt_str_field}' must be string")

    for bool_field in ("active", "graduated", "needs_sister_question"):
        if not isinstance(item[bool_field], bool):
            issues.append(f"field '{bool_field}' must be bool")

    for int_field in ("mistake_count", "streak_correct", "sr_stage_index"):
        if not _is_strict_int(item[int_field]):
            issues.append(f"field '{int_field}' must be int")

    if not _is_strict_number(item["repetition_weight"]):
        issues.append("field 'repetition_weight' must be number")

    for list_field in ("source_ids", "history"):
        if not isinstance(item[list_field], list):
            issues.append(f"field '{list_field}' must be list")

    nrd = item["next_review_date"]
    if nrd is not None and not isinstance(nrd, str):
        issues.append("field 'next_review_date' must be string or null")
    if item.get("active") is True and item.get("graduated") is False:
        if not isinstance(nrd, str) or not nrd.strip():
            issues.append("active ungraduated item must have non-empty 'next_review_date'")

    return issues


def audit_source_data(root: Path) -> dict[str, Any]:
    """Audit normalized_errors.csv, stats_report.json, and error_log.json."""
    all_defects: list[str] = []

    # 1) normalized_errors.csv
    csv_path = root / "normalized_errors.csv"
    csv_defects: list[str] = []
    csv_info: dict[str, Any] = {
        "file": csv_path.name,
        "exists": csv_path.exists(),
        "size_bytes": csv_path.stat().st_size if csv_path.exists() else 0,
        "columns": [],
        "row_count": 0,
        "passed": False,
        "defects": csv_defects,
    }
    if not csv_path.exists():
        csv_defects.append("File not found")
    else:
        try:
            with csv_path.open("r", encoding="utf-8-sig", newline="") as fh:
                reader = csv.DictReader(fh)
                fieldnames = list(reader.fieldnames or [])
                csv_info["columns"] = fieldnames
                if not fieldnames:
                    csv_defects.append("CSV header is empty")
                elif any(not (col and col.strip()) for col in fieldnames):
                    csv_defects.append("CSV header contains empty column name")
                non_empty_rows = 0
                for row in reader:
                    if any((val or "").strip() for val in row.values() if isinstance(val, str)):
                        non_empty_rows += 1
                csv_info["row_count"] = non_empty_rows
                if non_empty_rows == 0:
                    csv_defects.append("CSV contains 0 non-empty data rows")
        except (OSError, UnicodeError, csv.Error) as exc:
            csv_defects.append(f"Failed to read CSV: {exc}")
    csv_info["passed"] = len(csv_defects) == 0
    for d in csv_defects:
        all_defects.append(f"[normalized_errors.csv] {d}")

    # 2) stats_report.json
    stats_path = root / "stats_report.json"
    stats_defects: list[str] = []
    stats_info: dict[str, Any] = {
        "file": stats_path.name,
        "exists": stats_path.exists(),
        "size_bytes": stats_path.stat().st_size if stats_path.exists() else 0,
        "top_keys": [],
        "passed": False,
        "defects": stats_defects,
    }
    if not stats_path.exists():
        stats_defects.append("File not found")
    else:
        try:
            stats_obj = json.loads(stats_path.read_text(encoding="utf-8"))
            if not isinstance(stats_obj, dict) or not stats_obj:
                stats_defects.append("Expected non-empty top-level JSON object")
            else:
                stats_info["top_keys"] = sorted(stats_obj.keys())
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            stats_defects.append(f"Invalid JSON: {exc}")
    stats_info["passed"] = len(stats_defects) == 0
    for d in stats_defects:
        all_defects.append(f"[stats_report.json] {d}")

    # 3) error_log.json
    errlog_path = root / "error_log.json"
    errlog_defects: list[str] = []
    errlog_info: dict[str, Any] = {
        "file": errlog_path.name,
        "exists": errlog_path.exists(),
        "size_bytes": errlog_path.stat().st_size if errlog_path.exists() else 0,
        "item_count": 0,
        "active_count": 0,
        "graduated_count": 0,
        "invalid_items": [],
        "passed": False,
        "defects": errlog_defects,
    }
    if not errlog_path.exists():
        errlog_defects.append("File not found")
    else:
        try:
            errlog_obj = json.loads(errlog_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            errlog_defects.append(f"Invalid JSON: {exc}")
            errlog_obj = None

        if errlog_obj is not None:
            if not isinstance(errlog_obj, dict):
                errlog_defects.append("Expected top-level JSON object")
            elif "items" not in errlog_obj:
                errlog_defects.append("Missing top-level 'items' field")
            else:
                items = errlog_obj["items"]
                if isinstance(items, dict):
                    entries: list[tuple[str | None, Any]] = list(items.items())
                elif isinstance(items, list):
                    entries = [(None, it) for it in items]
                else:
                    entries = []
                    errlog_defects.append(
                        f"Field 'items' must be dict or list, got {type(items).__name__}"
                    )

                if isinstance(items, (dict, list)) and len(entries) == 0:
                    errlog_defects.append("Field 'items' is empty")

                errlog_info["item_count"] = len(entries)
                invalid_items: list[dict[str, Any]] = []
                active_count = 0
                graduated_count = 0

                for idx, (dkey, item) in enumerate(entries):
                    if isinstance(item, dict):
                        if item.get("active") is True:
                            active_count += 1
                        if item.get("graduated") is True:
                            graduated_count += 1
                    item_issues = _validate_error_log_item(item, dict_key=dkey)
                    if item_issues:
                        item_label = dkey or (
                            item.get("id") if isinstance(item, dict) else f"index#{idx}"
                        )
                        invalid_items.append({"item": str(item_label), "issues": item_issues})

                errlog_info["active_count"] = active_count
                errlog_info["graduated_count"] = graduated_count
                errlog_info["invalid_items"] = invalid_items
                if invalid_items:
                    sample = ", ".join(
                        f"{it['item']} ({'; '.join(it['issues'])})" for it in invalid_items[:5]
                    )
                    errlog_defects.append(
                        f"{len(invalid_items)} invalid item(s) in 'items': {sample}"
                    )

    errlog_info["passed"] = len(errlog_defects) == 0
    for d in errlog_defects:
        all_defects.append(f"[error_log.json] {d}")

    return {
        "normalized_errors_csv": csv_info,
        "stats_report_json": stats_info,
        "error_log_json": errlog_info,
        "passed": len(all_defects) == 0,
        "defects": all_defects,
    }


def parse_zenlish_answer_key(
    text: str,
) -> tuple[dict[str, dict[int, str]], dict[str, dict[str, Any]], list[str]]:
    """Parse Zenlish-2020-Answer-Key.md and validate tests, ranges, letters, and Part 2."""
    tests: dict[str, dict[int, str]] = {}
    defects: list[str] = []
    current_test: str | None = None

    for line_no, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.strip()
        if not line:
            continue

        m_hdr = _AK_TEST_HDR_RE.match(line)
        if m_hdr:
            test_name = re.sub(r"\s+", " ", m_hdr.group(1))
            if test_name in tests:
                defects.append(f"L{line_no}: duplicate section heading '{test_name}'")
            else:
                tests[test_name] = {}
            current_test = test_name
            continue

        if re.match(r"^Q\d", line):
            if current_test is None:
                defects.append(f"L{line_no}: answer-key row appears before any '## Test NN' header")
                continue
            m_row = _AK_ROW_RE.match(line)
            if not m_row:
                defects.append(f"L{line_no} ({current_test}): malformed answer-key row '{line[:60]}'")
                continue
            start_q = int(m_row.group(1))
            end_q = int(m_row.group(2))
            letters = m_row.group(3)
            expected_len = end_q - start_q + 1
            if start_q > end_q or len(letters) != expected_len:
                defects.append(
                    f"L{line_no} ({current_test}): Q{start_q:03d}-Q{end_q:03d} expected "
                    f"{expected_len} answers, got {len(letters)}"
                )
                continue
            for offset, ch in enumerate(letters):
                q_num = start_q + offset
                if ch not in ("A", "B", "C", "D"):
                    defects.append(
                        f"L{line_no} ({current_test}): Q{q_num:03d} has invalid letter {ch!r}"
                    )
                if q_num in tests[current_test]:
                    defects.append(
                        f"L{line_no} ({current_test}): duplicate question Q{q_num:03d}"
                    )
                else:
                    tests[current_test][q_num] = ch

    for expected_test in ZENLISH_EXPECTED_TESTS:
        if expected_test not in tests:
            defects.append(f"Missing expected section '## {expected_test}'")

    test_summaries: dict[str, dict[str, Any]] = {}
    expected_qset = set(range(1, 201))
    ordered_names = list(ZENLISH_EXPECTED_TESTS) + [
        t for t in tests if t not in ZENLISH_EXPECTED_TESTS
    ]

    for test_name in ordered_names:
        if test_name not in tests:
            continue
        ans_map = tests[test_name]
        t_defects: list[str] = []
        missing_qs = sorted(expected_qset - set(ans_map.keys()))
        extra_qs = sorted(set(ans_map.keys()) - expected_qset)
        invalid_qs = sorted(q for q, ch in ans_map.items() if ch not in ("A", "B", "C", "D"))
        part2_d_qs = sorted(q for q in range(7, 32) if ans_map.get(q) == "D")

        if missing_qs:
            sample = ", ".join(f"Q{q:03d}" for q in missing_qs[:5])
            t_defects.append(f"{test_name}: missing {len(missing_qs)} question(s) (e.g. {sample})")
        if extra_qs:
            sample = ", ".join(f"Q{q:03d}" for q in extra_qs[:5])
            t_defects.append(f"{test_name}: unexpected out-of-range question(s) ({sample})")
        if invalid_qs:
            sample = ", ".join(f"Q{q:03d}={ans_map[q]!r}" for q in invalid_qs[:5])
            t_defects.append(f"{test_name}: invalid answer letter(s) ({sample})")
        if part2_d_qs:
            sample = ", ".join(f"Q{q:03d}" for q in part2_d_qs[:5])
            t_defects.append(
                f"{test_name}: Part 2 (Q007-Q031) contains {len(part2_d_qs)} 'D' answer(s): {sample}"
            )

        defects.extend(t_defects)
        counts: Counter[str] = Counter(ch for ch in ans_map.values() if ch in ("A", "B", "C", "D"))
        test_summaries[test_name] = {
            "question_count": len(ans_map),
            "missing_count": len(missing_qs),
            "extra_count": len(extra_qs),
            "part2_d_count": len(part2_d_qs),
            "part2_d_questions": [f"Q{q:03d}" for q in part2_d_qs],
            "distribution": _format_distribution(counts),
            "passed": len(t_defects) == 0,
            "defects": t_defects,
        }

    return tests, test_summaries, defects


def _match_part6_gloss_answer(l_lines: list[str], r_lines: list[str]) -> str | None:
    """Resolve a Part 6 answer when explanation writes 'chọn <option text/gloss>' without a letter."""
    r_text = "\n".join(r_lines)
    m_phr = re.search(r"ch[ọo]n\s*[:\s]+(.+)", r_text, re.IGNORECASE | re.DOTALL)
    if not m_phr:
        return None
    phrase = re.sub(r"\s+", " ", m_phr.group(1).lower())
    opt_map: dict[str, list[str]] = {}
    for src in (l_lines, r_lines):
        for line in src:
            mo = re.match(r"^\(([A-D])\)\s*(.+)$", line)
            if mo:
                val = re.sub(r"\s+", " ", mo.group(2).strip().lower()).rstrip(".,;:")
                if len(val) >= 3:
                    opt_map.setdefault(mo.group(1), []).append(val)
    hits = [ltr for ltr, vals in opt_map.items() if any(v in phrase for v in vals)]
    if len(set(hits)) == 1:
        return hits[0]
    return None


def _extract_part6_from_layout(p6_text: str) -> dict[int, str]:
    """Extract Part 6 (Q131-Q146) answers from pdftotext -layout using left/right column splitting."""
    left_blocks: dict[int, list[str]] = {}
    right_blocks: dict[int, list[str]] = {}
    cur_lq: int | None = None
    cur_rq: int | None = None

    for raw_ln in p6_text.splitlines():
        ln = raw_ln.lstrip("\f")
        if re.search(r"Questions?\s+1\d\d\s*[-–]\s*1\d\d", ln, re.IGNORECASE):
            cur_lq = None
            cur_rq = None
            continue

        m_lead = re.match(r"^(\s{15,})(.*)$", ln)
        if m_lead:
            l_part, r_part = "", m_lead.group(2).strip()
        else:
            gaps = [
                (m.start(), m.end())
                for m in re.finditer(r" {3,}", ln)
                if m.start() >= 3 and m.end() <= 68
            ]
            if gaps:
                best = min(gaps, key=lambda g: abs(g[1] - 48))
                l_part = ln[: best[0]].strip()
                r_part = ln[best[1] :].strip()
            else:
                l_part = ln.strip()
                r_part = ""

        if l_part:
            m_lq = re.match(r"^(13[1-9]|14[0-6])\.?$", l_part)
            if m_lq:
                cur_lq = int(m_lq.group(1))
                left_blocks.setdefault(cur_lq, [])
            elif cur_lq is not None:
                left_blocks[cur_lq].append(l_part)

        if r_part:
            m_rq = re.match(r"^(?:Câu\s+)?(13[1-9]|14[0-6])(?:\.|\s|$)", r_part)
            if m_rq:
                cur_rq = int(m_rq.group(1))
                right_blocks.setdefault(cur_rq, []).append(r_part)
            elif cur_rq is not None:
                right_blocks[cur_rq].append(r_part)

    answers: dict[int, str] = {}
    for q in range(131, 147):
        r_lines = right_blocks.get(q, [])
        l_lines = left_blocks.get(q, [])
        r_text = "\n".join(r_lines)
        m_key = re.search(r"\bKEY\s*[:\s]?\s*([A-D])\b", r_text)
        if m_key:
            answers[q] = m_key.group(1)
            continue
        m_ch = re.search(r"Ch[ọo]n\s+(?:câu\s+)?([A-D])(?:\.|\b)", r_text, re.IGNORECASE)
        if m_ch:
            answers[q] = m_ch.group(1).upper()
            continue
        gloss_ans = _match_part6_gloss_answer(l_lines, r_lines)
        if gloss_ans:
            answers[q] = gloss_ans

    return answers


def _extract_part6_from_pdftohtml(
    pdf_path: Path, pdftohtml_bin: str
) -> tuple[dict[int, str], dict[int, str], list[str]]:
    """Extract Part 6 (Q131-Q146) text answers and red-highlighted option answers via pdftohtml -xml."""
    proc = subprocess.run(
        [pdftohtml_bin, "-xml", "-stdout", str(pdf_path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
        check=False,
    )
    if proc.returncode != 0 or not proc.stdout.strip():
        return {}, {}, [f"pdftohtml failed (rc={proc.returncode})"]

    try:
        xml_root = ET.fromstring(proc.stdout)
    except ET.ParseError as exc:
        return {}, {}, [f"pdftohtml XML parse error: {exc}"]

    red_fonts = {
        fs.attrib["id"]
        for fs in xml_root.findall(".//fontspec")
        if fs.attrib.get("color", "").lower() == "#ff0000"
    }

    in_p6 = False
    left_blocks: dict[int, list[tuple[bool, str]]] = {}
    right_blocks: dict[int, list[str]] = {}
    cur_lq: int | None = None
    cur_rq: int | None = None

    for page in xml_root.findall("page"):
        els: list[tuple[int, int, bool, str]] = []
        for el in page.findall("text"):
            txt = "".join(el.itertext()).strip()
            if not txt:
                continue
            els.append(
                (
                    int(el.attrib["top"]),
                    int(el.attrib["left"]),
                    el.attrib["font"] in red_fonts,
                    txt,
                )
            )
        els.sort(key=lambda item: (item[0], item[1]))

        l_rows: list[dict[str, Any]] = []
        r_rows: list[dict[str, Any]] = []
        for y, x, is_red, txt in els:
            if re.search(r"PART\s*6", txt, re.IGNORECASE):
                in_p6 = True
                continue
            if not in_p6:
                continue
            target = l_rows if x < 465 else r_rows
            if target and abs(y - target[-1]["y"]) <= 5:
                target[-1]["parts"].append((x, is_red, txt))
            else:
                target.append({"y": y, "parts": [(x, is_red, txt)]})

        for row in l_rows:
            row_txt = " ".join(p[2] for p in sorted(row["parts"])).strip()
            any_red = any(p[1] for p in row["parts"])
            if re.search(r"Questions?\s+1\d\d", row_txt, re.IGNORECASE):
                cur_lq = None
                continue
            m_q = re.match(r"^(13[1-9]|14[0-6])\.?$", row_txt)
            if m_q:
                cur_lq = int(m_q.group(1))
                left_blocks.setdefault(cur_lq, [])
                continue
            if cur_lq is not None:
                left_blocks[cur_lq].append((any_red, row_txt))

        for row in r_rows:
            row_txt = " ".join(p[2] for p in sorted(row["parts"])).strip()
            if re.search(r"Questions?\s+1\d\d", row_txt, re.IGNORECASE):
                cur_rq = None
                continue
            m_q = re.match(r"^(?:Câu\s+)?(13[1-9]|14[0-6])(?:\.|\s|$)", row_txt)
            if m_q:
                cur_rq = int(m_q.group(1))
                right_blocks.setdefault(cur_rq, []).append(row_txt)
                continue
            if cur_rq is not None:
                right_blocks[cur_rq].append(row_txt)

    text_answers: dict[int, str] = {}
    red_answers: dict[int, str] = {}
    for q in range(131, 147):
        r_lines = right_blocks.get(q, [])
        l_lines = [txt for _, txt in left_blocks.get(q, [])]
        r_text = "\n".join(r_lines)

        m_key = re.search(r"\bKEY\s*[:\s]?\s*([A-D])\b", r_text)
        if m_key:
            text_answers[q] = m_key.group(1)
        else:
            m_ch = re.search(r"Ch[ọo]n\s+(?:câu\s+)?([A-D])(?:\.|\b)", r_text, re.IGNORECASE)
            if m_ch:
                text_answers[q] = m_ch.group(1).upper()
            else:
                gloss_ans = _match_part6_gloss_answer(l_lines, r_lines)
                if gloss_ans:
                    text_answers[q] = gloss_ans

        red_opts: set[str] = set()
        for is_red, row_txt in left_blocks.get(q, []):
            if is_red:
                m_opt = re.match(r"^\(([A-D])\)", row_txt)
                if m_opt:
                    red_opts.add(m_opt.group(1))
        if len(red_opts) == 1:
            red_answers[q] = next(iter(red_opts))

    return text_answers, red_answers, []


def _extract_part56_pdf_answers(
    pdf_path: Path,
    pdftotext_bin: str,
    pdftohtml_bin: str | None,
) -> tuple[dict[int, str], list[str]]:
    """Extract Part 5 (Q101-Q130) and Part 6 (Q131-Q146) answers from a Zenlish Part 5-6 PDF."""
    defects: list[str] = []
    proc = subprocess.run(
        [pdftotext_bin, "-layout", str(pdf_path), "-"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
        check=False,
    )
    if proc.returncode != 0 or not proc.stdout.strip():
        return {}, [f"pdftotext failed (rc={proc.returncode})"]

    layout = proc.stdout
    m_p6 = re.search(r"TEST\s*0?\d\s*[–\-]\s*PART\s*6", layout, re.IGNORECASE)
    p5_text = layout[: m_p6.start()] if m_p6 else layout
    p6_text = layout[m_p6.start() :] if m_p6 else ""

    answers: dict[int, str] = {}

    # 1) Part 5 (Q101-Q130) via 4-column table Đáp án column + 'Chọn <letter>' fallback
    p5_blocks: dict[int, list[str]] = {}
    cur_q: int | None = None
    for raw_ln in p5_text.splitlines():
        ln = raw_ln.lstrip("\f")
        m_q = re.match(r"^\s*(1[0-2]\d|130)(?:\.|\s+)(.*)$", ln)
        if m_q:
            q_num = int(m_q.group(1))
            if 101 <= q_num <= 130 and q_num not in p5_blocks:
                cur_q = q_num
                p5_blocks[cur_q] = [ln]
                continue
        if cur_q is not None:
            p5_blocks[cur_q].append(ln)

    for q_num, blines in sorted(p5_blocks.items()):
        m_col = re.match(r"^.{18,42}?\s+([A-D])\s{2,}", blines[0])
        if m_col:
            answers[q_num] = m_col.group(1)
            continue
        block_str = "\n".join(blines)
        m_ch = re.search(r"Ch[ọo]n\s+(?:câu\s+)?([A-D])(?:\b|\.|/)", block_str, re.IGNORECASE)
        if m_ch:
            answers[q_num] = m_ch.group(1).upper()

    # 2) Part 6 (Q131-Q146) via pdftohtml XML (exact columns + #ff0000 highlight) or layout split
    if pdftohtml_bin is not None:
        p6_text_ans, p6_red_ans, xml_defects = _extract_part6_from_pdftohtml(
            pdf_path, pdftohtml_bin
        )
        defects.extend(xml_defects)
        for q_num in range(131, 147):
            t_ans = p6_text_ans.get(q_num)
            r_ans = p6_red_ans.get(q_num)
            if t_ans and r_ans and t_ans != r_ans:
                defects.append(
                    f"Internal PDF conflict at Q{q_num:03d}: text={t_ans} != red_highlight={r_ans}"
                )
            chosen = t_ans or r_ans
            if chosen:
                answers[q_num] = chosen
    else:
        answers.update(_extract_part6_from_layout(p6_text))

    return answers, defects


def audit_reference_sources(root: Path) -> dict[str, Any]:
    """Audit sources/ files, Zenlish-2020-Answer-Key.md, and Part 5-6 PDF cross-checks."""
    sources_dir = root / "sources"
    all_defects: list[str] = []

    if not sources_dir.exists() and not sources_dir.is_symlink():
        return {
            "present": False,
            "file_count": 0,
            "files_passed": 0,
            "files_failed": 0,
            "files": [],
            "answer_key": None,
            "part56_crosscheck": {
                "pdftotext_available": shutil.which("pdftotext") is not None,
                "pdftohtml_available": shutil.which("pdftohtml") is not None,
                "checks": [],
                "passed": True,
            },
            "passed": True,
            "defects": [],
        }

    if sources_dir.is_symlink():
        defect = "[sources] Directory must not be a symlink"
        return {
            "present": True,
            "file_count": 0,
            "files_passed": 0,
            "files_failed": 0,
            "files": [],
            "answer_key": None,
            "part56_crosscheck": {
                "pdftotext_available": shutil.which("pdftotext") is not None,
                "pdftohtml_available": shutil.which("pdftohtml") is not None,
                "checks": [],
                "passed": True,
            },
            "passed": False,
            "defects": [defect],
        }

    if not sources_dir.is_dir():
        defect = "[sources] Expected directory, found non-directory entry"
        return {
            "present": True,
            "file_count": 0,
            "files_passed": 0,
            "files_failed": 0,
            "files": [],
            "answer_key": None,
            "part56_crosscheck": {
                "pdftotext_available": shutil.which("pdftotext") is not None,
                "pdftohtml_available": shutil.which("pdftohtml") is not None,
                "checks": [],
                "passed": True,
            },
            "passed": False,
            "defects": [defect],
        }

    files_info: list[dict[str, Any]] = []
    valid_pdfs: set[str] = set()
    answer_key_text: str | None = None

    for entry in sorted(sources_dir.iterdir(), key=lambda p: p.name):
        f_defects: list[str] = []
        ext = entry.suffix.lower()
        is_symlink = entry.is_symlink()
        size_bytes = 0
        details = ""

        if is_symlink:
            f_defects.append("Symlink is not allowed in sources/")
            details = "symlink (rejected)"
        elif entry.is_dir():
            f_defects.append("Unexpected subdirectory in sources/")
            details = "directory (rejected)"
        elif ext not in ALLOWED_SOURCE_EXTENSIONS:
            try:
                size_bytes = entry.stat().st_size
            except OSError:
                size_bytes = 0
            f_defects.append(
                f"Disallowed file extension {ext or '(none)'!r} (allowed: .pdf, .md)"
            )
            details = f"disallowed ext {ext or '(none)'}"
        elif ext == ".pdf":
            try:
                size_bytes = entry.stat().st_size
                if size_bytes == 0:
                    f_defects.append("PDF file is empty (0 bytes)")
                    details = "empty PDF"
                else:
                    with entry.open("rb") as fh:
                        magic = fh.read(5)
                    if magic != b"%PDF-":
                        f_defects.append(
                            f"Invalid PDF magic header ({magic!r}, expected b'%PDF-')"
                        )
                        details = "invalid PDF header"
                    else:
                        valid_pdfs.add(entry.name)
                        details = "%PDF- header"
            except OSError as exc:
                f_defects.append(f"Failed to read PDF: {exc}")
                details = "read error"
        elif ext == ".md":
            try:
                size_bytes = entry.stat().st_size
                if size_bytes == 0:
                    f_defects.append("Markdown file is empty (0 bytes)")
                    details = "empty UTF-8"
                else:
                    text = entry.read_text(encoding="utf-8")
                    if not text.strip():
                        f_defects.append("Markdown file contains only whitespace")
                        details = "whitespace-only"
                    else:
                        details = "UTF-8 text"
                        if entry.name == ZENLISH_ANSWER_KEY_NAME:
                            answer_key_text = text
            except (OSError, UnicodeError) as exc:
                f_defects.append(f"Invalid UTF-8 or unreadable file: {exc}")
                details = "invalid UTF-8"

        for d in f_defects:
            all_defects.append(f"[sources/{entry.name}] {d}")

        files_info.append(
            {
                "file": entry.name,
                "ext": ext if not is_symlink and not entry.is_dir() else ("symlink" if is_symlink else "dir"),
                "size_bytes": size_bytes,
                "details": details,
                "passed": len(f_defects) == 0,
                "defects": f_defects,
            }
        )

    # Answer-key validation
    ak_info: dict[str, Any] | None = None
    parsed_key_tests: dict[str, dict[int, str]] = {}
    if answer_key_text is not None:
        parsed_key_tests, test_summaries, ak_defects = parse_zenlish_answer_key(answer_key_text)
        for d in ak_defects:
            all_defects.append(f"[sources/{ZENLISH_ANSWER_KEY_NAME}] {d}")
        total_qs = sum(s["question_count"] for s in test_summaries.values())
        total_p2_d = sum(s["part2_d_count"] for s in test_summaries.values())
        ak_info = {
            "file": ZENLISH_ANSWER_KEY_NAME,
            "test_count": len(test_summaries),
            "total_questions": total_qs,
            "total_part2_d": total_p2_d,
            "tests": test_summaries,
            "passed": len(ak_defects) == 0,
            "defects": ak_defects,
        }
        # Enrich the Zenlish-2020-Answer-Key.md row details & pass state
        for finfo in files_info:
            if finfo["file"] == ZENLISH_ANSWER_KEY_NAME:
                finfo["details"] = (
                    f"UTF-8, {len(test_summaries)} tests ({total_qs} Qs, {total_p2_d} P2-D)"
                )
                if ak_defects:
                    finfo["passed"] = False
                    finfo["defects"].extend(ak_defects)

    # Part 5-6 PDF cross-check
    pdftotext_bin = shutil.which("pdftotext")
    pdftohtml_bin = shutil.which("pdftohtml")
    crosscheck_entries: list[dict[str, Any]] = []
    crosscheck_passed = True

    if pdftotext_bin is not None and parsed_key_tests:
        for test_name, pdf_name, min_with_html, min_text_only in ZENLISH_PART56_PDFS:
            pdf_path = sources_dir / pdf_name
            if pdf_name not in valid_pdfs or test_name not in parsed_key_tests:
                continue

            pdf_answers, ext_defects = _extract_part56_pdf_answers(
                pdf_path, pdftotext_bin, pdftohtml_bin
            )
            c_defects = list(ext_defects)
            min_expected = min_with_html if pdftohtml_bin is not None else min_text_only
            if len(pdf_answers) < min_expected:
                c_defects.append(
                    f"Extracted only {len(pdf_answers)}/46 answers from {pdf_name} "
                    f"(expected >= {min_expected})"
                )

            key_map = parsed_key_tests[test_name]
            mismatches: list[dict[str, Any]] = []
            matched_count = 0
            for q_num in range(101, 147):
                if q_num not in pdf_answers:
                    continue
                pdf_ans = pdf_answers[q_num]
                key_ans = key_map.get(q_num, "")
                if key_ans == pdf_ans:
                    matched_count += 1
                else:
                    mismatches.append({"q": f"Q{q_num:03d}", "key": key_ans, "pdf": pdf_ans})

            unkeyed = [f"Q{q:03d}" for q in range(101, 147) if q not in pdf_answers]
            if mismatches:
                sample = ", ".join(
                    f"{m['q']}(key={m['key'] or '?'}!=pdf={m['pdf']})" for m in mismatches[:8]
                )
                c_defects.append(
                    f"{test_name} Part 5-6 mismatch vs {ZENLISH_ANSWER_KEY_NAME} on "
                    f"{len(mismatches)} question(s): {sample}"
                )

            for d in c_defects:
                all_defects.append(f"[sources/{pdf_name}] {d}")

            entry_passed = len(c_defects) == 0
            if not entry_passed:
                crosscheck_passed = False
                for finfo in files_info:
                    if finfo["file"] == pdf_name:
                        finfo["passed"] = False
                        finfo["defects"].extend(c_defects)

            crosscheck_entries.append(
                {
                    "test": test_name,
                    "pdf_file": pdf_name,
                    "total_questions": 46,
                    "extracted_count": len(pdf_answers),
                    "matched_count": matched_count,
                    "mismatches": mismatches,
                    "unkeyed_in_pdf": unkeyed,
                    "passed": entry_passed,
                    "defects": c_defects,
                }
            )

    return {
        "present": True,
        "file_count": len(files_info),
        "files_passed": sum(1 for f in files_info if f["passed"]),
        "files_failed": sum(1 for f in files_info if not f["passed"]),
        "files": files_info,
        "answer_key": ak_info,
        "part56_crosscheck": {
            "pdftotext_available": pdftotext_bin is not None,
            "pdftohtml_available": pdftohtml_bin is not None,
            "checks": crosscheck_entries,
            "passed": crosscheck_passed,
        },
        "passed": len(all_defects) == 0,
        "defects": all_defects,
    }


_PACK_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")
_VALID_PARTS: frozenset[str] = frozenset(f"Part {i}" for i in range(1, 8))


def audit_json_packs(
    root: Path,
    *,
    existing_pack_ids: set[str] | None = None,
    existing_qids: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Audit all structured packs/*.json files for schema, uniqueness, and zero-leak compliance."""
    packs_dir = root / "packs"
    if not packs_dir.exists() and not packs_dir.is_symlink():
        return {
            "present": False,
            "pack_count": 0,
            "packs_passed": 0,
            "packs_failed": 0,
            "total_questions": 0,
            "packs": [],
            "answer_distribution": {
                "all": _format_distribution(Counter()),
                "four_option": _format_distribution(Counter()),
                "three_option_part2": _format_distribution(Counter()),
            },
            "passed": True,
            "defects": [],
        }

    all_defects: list[str] = []
    if packs_dir.is_symlink() or not packs_dir.is_dir():
        defect = "[packs] packs/ must be a regular directory (symlinks rejected)"
        return {
            "present": True,
            "pack_count": 0,
            "packs_passed": 0,
            "packs_failed": 0,
            "total_questions": 0,
            "packs": [],
            "answer_distribution": {
                "all": _format_distribution(Counter()),
                "four_option": _format_distribution(Counter()),
                "three_option_part2": _format_distribution(Counter()),
            },
            "passed": False,
            "defects": [defect],
        }

    known_pack_ids = set(existing_pack_ids or ())
    global_qids = dict(existing_qids or {})
    packs_out: list[dict[str, Any]] = []
    agg_all: Counter[str] = Counter()
    agg_4opt: Counter[str] = Counter()

    ts_by_qid: dict[str, Any] = {}
    ts_by_group: dict[str, Any] = {}
    ts_path = root / "ets_audio" / "timestamps.json"
    if ts_path.is_file() and not ts_path.is_symlink():
        try:
            ts_raw = json.loads(ts_path.read_text(encoding="utf-8"))
            if isinstance(ts_raw, dict):
                ts_by_qid = ts_raw.get("by_qid") if isinstance(ts_raw.get("by_qid"), dict) else {}
                ts_by_group = ts_raw.get("by_group") if isinstance(ts_raw.get("by_group"), dict) else {}
        except (OSError, json.JSONDecodeError):
            all_defects.append("[ets_audio/timestamps.json] Invalid JSON")
    agg_3opt: Counter[str] = Counter()

    for entry in sorted(packs_dir.iterdir(), key=lambda p: p.name):
        if entry.is_symlink():
            all_defects.append(f"[packs/{entry.name}] Symlink is not allowed in packs/")
            continue
        if entry.is_dir():
            all_defects.append(f"[packs/{entry.name}] Unexpected subdirectory in packs/")
            continue
        if entry.suffix.lower() != ".json":
            all_defects.append(f"[packs/{entry.name}] Disallowed extension (expected .json)")
            continue

        stem = entry.stem
        defects: list[str] = []
        pack_dist: Counter[str] = Counter()
        q_count = 0
        ans_count = 0
        leak_count = 0

        if not _PACK_ID_RE.fullmatch(stem):
            defects.append(f"Invalid pack filename stem {stem!r}")
        if stem in known_pack_ids:
            defects.append(f"Pack ID {stem!r} collides with an existing Markdown pack")
        known_pack_ids.add(stem)

        try:
            data = json.loads(entry.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            defects.append(f"Invalid JSON: {exc}")
            data = None

        if data is not None:
            if not isinstance(data, dict):
                defects.append("Top-level JSON value must be an object")
            else:
                declared_id = str(data.get("id") or "").strip()
                if declared_id != stem:
                    defects.append(f"Declared id {declared_id!r} != filename stem {stem!r}")
                if not str(data.get("title") or "").strip():
                    defects.append("Missing non-empty 'title'")
                sections = data.get("sections")
                if not isinstance(sections, list) or not sections:
                    defects.append("Missing non-empty 'sections' list")
                else:
                    local_qids: set[str] = set()
                    for s_idx, sec in enumerate(sections, start=1):
                        if not isinstance(sec, dict):
                            defects.append(f"Section #{s_idx} must be an object")
                            continue
                        qs = sec.get("questions")
                        if not isinstance(qs, list) or not qs:
                            defects.append(f"Section #{s_idx} has empty 'questions'")
                            continue
                        for q_idx, q in enumerate(qs, start=1):
                            if not isinstance(q, dict):
                                defects.append(f"Section #{s_idx} Q#{q_idx} must be an object")
                                continue
                            q_count += 1
                            qid = str(q.get("qid") or "").strip()
                            if not qid:
                                defects.append(f"Section #{s_idx} Q#{q_idx} missing qid")
                                continue
                            if qid in local_qids:
                                defects.append(f"Duplicate qid within pack: {qid}")
                            elif qid in global_qids:
                                defects.append(
                                    f"Duplicate qid across packs: {qid} (already in {global_qids[qid]})"
                                )
                            else:
                                global_qids[qid] = stem
                            local_qids.add(qid)

                            part = str(q.get("part") or "").strip()
                            if part not in _VALID_PARTS:
                                defects.append(f"{qid}: invalid part {part!r}")
                            elif part == "Part 1":
                                defects.append(f"{qid}: Part 1 AI-TTS pack is disallowed without real ETS audio")
                            elif part == "Part 2" and ts_by_qid:
                                ts_entry = ts_by_qid.get(qid)
                                if not isinstance(ts_entry, dict):
                                    defects.append(f"{qid}: Part 2 missing ETS audio timestamp in timestamps.json")
                                elif (
                                    float(ts_entry.get("confidence") or 0.0) < 0.50
                                    or float(ts_entry.get("end_sec") or 0.0) <= float(ts_entry.get("start_sec") or 0.0)
                                ):
                                    defects.append(f"{qid}: Part 2 ETS audio timestamp below confidence threshold")

                            opts = q.get("options")
                            if not isinstance(opts, dict):
                                defects.append(f"{qid}: 'options' must be a dict")
                                opt_keys: set[str] = set()
                            else:
                                opt_keys = {
                                    k for k, v in opts.items() if isinstance(v, str) and v.strip()
                                }
                                expected_keys = {"A", "B", "C"} if part == "Part 2" else {"A", "B", "C", "D"}
                                if opt_keys != expected_keys:
                                    defects.append(
                                        f"{qid}: expected options {sorted(expected_keys)}, got {sorted(opt_keys)}"
                                    )
                                for opt_val in opts.values():
                                    if isinstance(opt_val, str) and _LEAK_RE.search(opt_val):
                                        leak_count += 1
                                        defects.append(f"{qid}: answer-key leak inside options")

                            stem_txt = str(q.get("stem") or "").strip()
                            ctx_txt = str(q.get("context_md") or "").strip()
                            if part != "Part 6" and not stem_txt:
                                defects.append(f"{qid}: missing non-empty stem")
                            if _LEAK_RE.search(stem_txt) or _LEAK_RE.search(ctx_txt):
                                leak_count += 1
                                defects.append(f"{qid}: answer-key leak inside stem/context_md")

                            correct = str(q.get("correct") or "").strip().upper()
                            if correct not in opt_keys:
                                defects.append(
                                    f"{qid}: invalid correct letter {correct!r} for options {sorted(opt_keys)}"
                                )
                            else:
                                ans_count += 1
                                pack_dist[correct] += 1
                                agg_all[correct] += 1
                                if len(opt_keys) == 3:
                                    agg_3opt[correct] += 1
                                else:
                                    agg_4opt[correct] += 1

                            if not str(q.get("explanation_md") or "").strip():
                                defects.append(f"{qid}: missing non-empty explanation_md")

                        # Verify every Part 3 / Part 4 listening group has valid ETS audio timestamp (>= 0.50)
                        if ts_by_group and isinstance(qs, list):
                            gi = 0
                            while gi < len(qs):
                                qg = qs[gi]
                                gpart = str(qg.get("part") or "").strip() if isinstance(qg, dict) else ""
                                if gpart not in {"Part 3", "Part 4"}:
                                    gi += 1
                                    continue
                                g_ctx = str(qg.get("context_md") or "").strip()
                                g_tr = str(qg.get("transcript_md") or "").strip()
                                first_qid = str(qg.get("qid") or "").strip()
                                if g_ctx:
                                    while (
                                        gi < len(qs)
                                        and isinstance(qs[gi], dict)
                                        and str(qs[gi].get("part") or "").strip() == gpart
                                        and str(qs[gi].get("context_md") or "").strip() == g_ctx
                                    ):
                                        gi += 1
                                elif g_tr:
                                    while (
                                        gi < len(qs)
                                        and isinstance(qs[gi], dict)
                                        and str(qs[gi].get("part") or "").strip() == gpart
                                        and not str(qs[gi].get("context_md") or "").strip()
                                        and str(qs[gi].get("transcript_md") or "").strip() == g_tr
                                    ):
                                        gi += 1
                                else:
                                    gi += 3
                                gkey = f"{stem}:{first_qid}"
                                ts_g = ts_by_group.get(gkey)
                                if not isinstance(ts_g, dict):
                                    defects.append(f"{gkey}: {gpart} missing ETS audio timestamp in timestamps.json")
                                elif (
                                    float(ts_g.get("confidence") or 0.0) < 0.50
                                    or float(ts_g.get("end_sec") or 0.0) <= float(ts_g.get("start_sec") or 0.0)
                                ):
                                    defects.append(f"{gkey}: {gpart} ETS audio timestamp below confidence threshold")

                if q_count == 0:
                    defects.append("Pack contains 0 questions")

        for d in defects:
            all_defects.append(f"[packs/{stem}] {d}")

        packs_out.append(
            {
                "pack": stem,
                "file": entry.name,
                "question_count": q_count,
                "answer_count": ans_count,
                "leaks": leak_count,
                "distribution": _format_distribution(pack_dist),
                "passed": len(defects) == 0,
                "defects": defects,
            }
        )

    return {
        "present": True,
        "pack_count": len(packs_out),
        "packs_passed": sum(1 for p in packs_out if p["passed"]),
        "packs_failed": sum(1 for p in packs_out if not p["passed"]),
        "total_questions": sum(p["question_count"] for p in packs_out),
        "packs": packs_out,
        "answer_distribution": {
            "all": _format_distribution(agg_all),
            "four_option": _format_distribution(agg_4opt),
            "three_option_part2": _format_distribution(agg_3opt),
        },
        "passed": len(all_defects) == 0,
        "defects": all_defects,
    }


def run_audit(root: Path) -> dict[str, Any]:
    """Run all read-only QA audit checks against root and return structured report."""
    md_res = audit_markdown_packs(root)
    md_pack_ids = {p["pack"] for p in md_res["packs"]}
    md_qids: dict[str, str] = {}
    for ex_path in sorted(root.glob("*_exercises.md")):
        stem = ex_path.name[: -len("_exercises.md")]
        for qid in parse_exercise_file(ex_path).qids:
            md_qids.setdefault(qid, stem)

    json_res = audit_json_packs(
        root,
        existing_pack_ids=md_pack_ids,
        existing_qids=md_qids,
    )
    audio_res = audit_audio_players(root)
    src_res = audit_source_data(root)
    ref_res = audit_reference_sources(root)

    all_defects = [
        *md_res["defects"],
        *json_res["defects"],
        *audio_res["defects"],
        *src_res["defects"],
        *ref_res["defects"],
    ]
    overall_passed = len(all_defects) == 0

    return {
        "root": str(root),
        "overall_passed": overall_passed,
        "total_defects": len(all_defects),
        "summary": {
            "markdown_packs_total": md_res["pack_count"],
            "markdown_packs_passed": md_res["packs_passed"],
            "markdown_packs_failed": md_res["packs_failed"],
            "json_packs_present": json_res["present"],
            "json_packs_total": json_res["pack_count"],
            "json_packs_passed": json_res["packs_passed"],
            "json_packs_failed": json_res["packs_failed"],
            "json_packs_questions": json_res["total_questions"],
            "audio_players_total": audio_res["player_count"],
            "audio_players_passed": audio_res["players_passed"],
            "audio_players_failed": audio_res["players_failed"],
            "audio_clips_total": audio_res["total_clips"],
            "audio_clips_valid": audio_res["total_valid_clips"],
            "source_data_passed": src_res["passed"],
            "reference_sources_present": ref_res["present"],
            "reference_sources_total": ref_res["file_count"],
            "reference_sources_passed": ref_res["files_passed"],
            "reference_sources_failed": ref_res["files_failed"],
            "reference_sources_ok": ref_res["passed"],
        },
        "markdown_packs": md_res,
        "json_packs": json_res,
        "audio_players": audio_res,
        "source_data": src_res,
        "reference_sources": ref_res,
        "defects": all_defects,
    }


def _fmt_size(num_bytes: int) -> str:
    if num_bytes >= 1024 * 1024:
        return f"{num_bytes / (1024 * 1024):.2f} MB"
    if num_bytes >= 1024:
        return f"{num_bytes / 1024:.1f} KB"
    return f"{num_bytes} B"


def _fmt_dist_compact(dist: dict[str, Any]) -> str:
    c = dist["counts"]
    if dist["total"] == 0:
        return "-"
    return f"{c['A']:2d}/{c['B']:2d}/{c['C']:2d}/{c['D']:2d}"


def format_text_report(report: dict[str, Any]) -> str:
    """Format the audit report as a clean, aligned text summary table."""
    lines: list[str] = []
    lines.append(f"TOEIC LIBRARY QA AUDIT — {report['root']}")
    lines.append("=" * 96)

    # 1. Markdown packs table
    md = report["markdown_packs"]
    lines.append(
        f"\n[1] EXERCISE & ANSWER PACKS ({md['packs_passed']}/{md['pack_count']} PASS)"
    )
    hdr = (
        f"{'Pack':<32} {'ExQs':>4} {'SecII':>5} {'Quick':>6} "
        f"{'Leaks':>5} {'A/B/C/D':>11}  {'Status'}"
    )
    lines.append(hdr)
    lines.append("-" * len(hdr))

    for p in md["packs"]:
        qk = p["quick_key"]
        if not p["answer_exists"]:
            sec2_str = "MISS"
            qk_str = "-"
        else:
            sec2_str = str(p["sec2_q_count"])
            qk_str = str(qk["count"]) if qk["present"] else "N/A"
        status = "PASS" if p["passed"] else f"FAIL ({len(p['defects'])})"
        lines.append(
            f"{p['pack']:<32} {p['exercise_q_count']:>4} {sec2_str:>5} {qk_str:>6} "
            f"{len(p['leaks']):>5} {_fmt_dist_compact(p['distribution']):>11}  {status}"
        )

    if md["orphaned_answer_files"]:
        lines.append(
            f"  Orphaned answer files: {', '.join(md['orphaned_answer_files'])}"
        )

    # Answer distribution summary
    dist_all = md["answer_distribution"]["all"]
    dist_4 = md["answer_distribution"]["four_option"]
    dist_3 = md["answer_distribution"]["three_option_part2"]
    lines.append("\n    Answer Distribution Summary:")
    for label, d in (
        ("4-Option (P1/3/4/5/6/7)", dist_4),
        ("3-Option (Part 2)      ", dist_3),
        ("All Answered Questions ", dist_all),
    ):
        c, pct, tot = d["counts"], d["pct"], d["total"]
        lines.append(
            f"      {label}: n={tot:4d} | "
            f"A={c['A']:3d} ({pct['A']:4.1f}%)  "
            f"B={c['B']:3d} ({pct['B']:4.1f}%)  "
            f"C={c['C']:3d} ({pct['C']:4.1f}%)  "
            f"D={c['D']:3d} ({pct['D']:4.1f}%)"
        )

    # 1B. JSON question bank packs
    jp = report.get("json_packs")
    if jp and jp["present"]:
        lines.append(
            f"\n[1B] JSON QUESTION BANK PACKS ({jp['packs_passed']}/{jp['pack_count']} PASS · "
            f"{jp['total_questions']} Qs)"
        )
        jhdr = f"{'JSON Pack':<36} {'Qs':>4} {'Ans':>4} {'Leaks':>5} {'A/B/C/D':>13}  {'Status'}"
        lines.append(jhdr)
        lines.append("-" * len(jhdr))
        for p in jp["packs"]:
            status = "PASS" if p["passed"] else f"FAIL ({len(p['defects'])})"
            lines.append(
                f"{p['pack']:<36} {p['question_count']:>4} {p['answer_count']:>4} "
                f"{p['leaks']:>5} {_fmt_dist_compact(p['distribution']):>13}  {status}"
            )
        if jp["total_questions"] > 0:
            lines.append("\n    JSON Bank Answer Distribution Summary:")
            for label, d in (
                ("4-Option (P1/3/4/5/6/7)", jp["answer_distribution"]["four_option"]),
                ("3-Option (Part 2)      ", jp["answer_distribution"]["three_option_part2"]),
                ("All JSON Questions     ", jp["answer_distribution"]["all"]),
            ):
                c, pct, tot = d["counts"], d["pct"], d["total"]
                lines.append(
                    f"      {label}: n={tot:4d} | "
                    f"A={c['A']:4d} ({pct['A']:4.1f}%)  "
                    f"B={c['B']:4d} ({pct['B']:4.1f}%)  "
                    f"C={c['C']:4d} ({pct['C']:4.1f}%)  "
                    f"D={c['D']:4d} ({pct['D']:4.1f}%)"
                )

    # 2. Audio players table
    audio = report["audio_players"]
    lines.append(
        f"\n[2] AUDIO PLAYERS ({audio['players_passed']}/{audio['player_count']} PASS · "
        f"{audio['total_valid_clips']}/{audio['total_clips']} valid MP3 clips)"
    )
    if audio["players"]:
        ahdr = f"{'Player HTML':<38} {'HTML Size':>10} {'Clips':>6} {'Valid':>6} {'Audio Size':>11}  {'Status'}"
        lines.append(ahdr)
        lines.append("-" * len(ahdr))
        for ap in audio["players"]:
            status = "PASS" if ap["passed"] else f"FAIL ({len(ap['defects'])})"
            lines.append(
                f"{ap['file']:<38} {_fmt_size(ap['size_bytes']):>10} {ap['clip_count']:>6} "
                f"{ap['valid_clips']:>6} {_fmt_size(ap['decoded_audio_bytes']):>11}  {status}"
            )
    else:
        lines.append("  (No audio_players/*.html files found)")

    # 3. Source data integrity table
    src = report["source_data"]
    csv_i = src["normalized_errors_csv"]
    stats_i = src["stats_report_json"]
    el_i = src["error_log_json"]
    src_passed = sum(1 for x in (csv_i, stats_i, el_i) if x["passed"])
    lines.append(f"\n[3] SOURCE DATA INTEGRITY ({src_passed}/3 PASS)")
    shdr = f"{'File':<26} {'Size':>10}  {'Details':<44} {'Status'}"
    lines.append(shdr)
    lines.append("-" * len(shdr))
    csv_desc = f"{csv_i['row_count']} rows, {len(csv_i['columns'])} cols"
    stats_desc = f"{len(stats_i['top_keys'])} top-level keys"
    el_desc = (
        f"{el_i['item_count']} items "
        f"(active={el_i['active_count']}, grad={el_i['graduated_count']})"
    )
    lines.append(
        f"{csv_i['file']:<26} {_fmt_size(csv_i['size_bytes']):>10}  "
        f"{csv_desc:<44} "
        f"{'PASS' if csv_i['passed'] else 'FAIL'}"
    )
    lines.append(
        f"{stats_i['file']:<26} {_fmt_size(stats_i['size_bytes']):>10}  "
        f"{stats_desc:<44} "
        f"{'PASS' if stats_i['passed'] else 'FAIL'}"
    )
    lines.append(
        f"{el_i['file']:<26} {_fmt_size(el_i['size_bytes']):>10}  "
        f"{el_desc:<44} "
        f"{'PASS' if el_i['passed'] else 'FAIL'}"
    )

    # 4. Reference sources & answer-key verification
    ref = report["reference_sources"]
    if not ref["present"]:
        lines.append("\n[4] REFERENCE SOURCES & ANSWER-KEY VERIFICATION (N/A — sources/ not present)")
    else:
        lines.append(
            f"\n[4] REFERENCE SOURCES & ANSWER-KEY VERIFICATION "
            f"({ref['files_passed']}/{ref['file_count']} PASS)"
        )
        if ref["files"]:
            rhdr = f"{'Source File':<34} {'Type':<7} {'Size':>10}  {'Details':<34} {'Status'}"
            lines.append(rhdr)
            lines.append("-" * len(rhdr))
            for rf in ref["files"]:
                status = "PASS" if rf["passed"] else f"FAIL ({len(rf['defects'])})"
                lines.append(
                    f"{rf['file']:<34} {rf['ext']:<7} {_fmt_size(rf['size_bytes']):>10}  "
                    f"{rf['details']:<34} {status}"
                )

        ak = ref.get("answer_key")
        if ak is not None and ak["tests"]:
            lines.append(f"\n    Answer-Key Tests ({ak['file']}):")
            for test_name, tinfo in ak["tests"].items():
                c = tinfo["distribution"]["counts"]
                t_status = "PASS" if tinfo["passed"] else f"FAIL ({len(tinfo['defects'])})"
                lines.append(
                    f"      {test_name:<8}: {tinfo['question_count']:3d}/200 Qs | "
                    f"P2-D={tinfo['part2_d_count']} | "
                    f"A={c['A']:2d} B={c['B']:2d} C={c['C']:2d} D={c['D']:2d} | {t_status}"
                )

        xc = ref["part56_crosscheck"]
        if not xc["pdftotext_available"]:
            lines.append("\n    Part 5-6 PDF Cross-Check: SKIPPED (pdftotext not found on PATH)")
        elif xc["checks"]:
            tools_used = "pdftotext + pdftohtml" if xc["pdftohtml_available"] else "pdftotext"
            lines.append(f"\n    Part 5-6 PDF Cross-Check ({tools_used}):")
            for chk in xc["checks"]:
                extra = (
                    f" (unkeyed in PDF: {', '.join(chk['unkeyed_in_pdf'])})"
                    if chk["unkeyed_in_pdf"]
                    else ""
                )
                c_status = "PASS" if chk["passed"] else f"FAIL ({len(chk['defects'])})"
                lines.append(
                    f"      {chk['test']} ({chk['pdf_file']}): "
                    f"{chk['matched_count']}/{chk['extracted_count']} matched "
                    f"(of {chk['total_questions']}), {len(chk['mismatches'])} mismatch(es)"
                    f"{extra} | {c_status}"
                )

    # 5. Defects list & verdict
    if report["defects"]:
        lines.append(f"\nDEFECTS FOUND ({report['total_defects']}):")
        for idx, defect in enumerate(report["defects"], start=1):
            lines.append(f"  {idx:2d}. {defect}")

    lines.append("\n" + "=" * 96)
    verdict = "PASS (0 defects)" if report["overall_passed"] else f"FAIL ({report['total_defects']} defect(s))"
    lines.append(f"OVERALL RESULT: {verdict}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Read-only QA audit tool for the TOEIC study library."
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit structured JSON report instead of text summary table.",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=DEFAULT_ROOT,
        help="Directory to audit (defaults to directory containing qa_audit.py).",
    )
    args = parser.parse_args(argv)

    report = run_audit(args.root.resolve())
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(format_text_report(report))

    return 0 if report["overall_passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
