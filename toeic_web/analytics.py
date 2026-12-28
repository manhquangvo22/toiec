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
_VALID_DONE_STATUSES: frozenset[str] = frozenset({"all", "wrong", "ever_wrong", "correct"})
_VALID_DONE_SORTS: frozenset[str] = frozenset({"recent", "most_wrong", "oldest"})
_VALID_DONE_DRILL_ORDERS: frozenset[str] = frozenset({"wrong_first", "recent", "oldest", "random"})
MAX_QUICK_DRILL_COUNT: int = 50
MAX_DONE_DRILL_COUNT: int = 100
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
_RE_MD_STRIP = re.compile(r"[`*_#>\[\]]+")
_RE_WS_COLLAPSE = re.compile(r"\s+")

# Canonical TOEIC question-type classifier rules per Part (ordered by specificity)
_TOPIC_RULES_P2: tuple[tuple[re.Pattern[str], str, str], ...] = (
    (re.compile(r"đuôi|\btag\b"), "p2_tag", "Câu hỏi đuôi (Tag)"),
    (re.compile(r"lựa chọn|choice|alternative|\ba or b\b"), "p2_choice", "Câu hỏi lựa chọn"),
    (re.compile(r"phủ định|negative"), "p2_negative", "Câu hỏi phủ định"),
    (
        re.compile(
            r"yêu cầu|đề nghị|đề xuất|lời mời|mời|nhờ vả|gợi ý|why don|would you like|could you|request|suggest|offer|mệnh lệnh"
        ),
        "p2_request_offer",
        "Câu yêu cầu / Đề nghị / Lời mời",
    ),
    (re.compile(r"trần thuật|statement|nhắc nhở"), "p2_statement", "Câu trần thuật"),
    (re.compile(r"yes\s*/?\s*no|trợ động từ|xác nhận"), "p2_yesno", "Câu hỏi Yes/No"),
    (re.compile(r"\bwho\b|\bwhose\b"), "p2_who", "Câu hỏi Who"),
    (re.compile(r"\bwhen\b|what time"), "p2_when", "Câu hỏi When / Thời gian"),
    (re.compile(r"\bwhere\b"), "p2_where", "Câu hỏi Where"),
    (re.compile(r"\bwhy\b"), "p2_why", "Câu hỏi Why"),
    (re.compile(r"\bhow\b"), "p2_how", "Câu hỏi How"),
    (re.compile(r"\bwhat\b|\bwhich\b"), "p2_what_which", "Câu hỏi What / Which"),
    (
        re.compile(r"gián tiếp|bẫy|đa nghĩa|đồng âm|indirect|hàm ý"),
        "p2_indirect",
        "Phản hồi gián tiếp / Bẫy",
    ),
)

_TOPIC_RULES_P34: tuple[tuple[re.Pattern[str], str, str], ...] = (
    (
        re.compile(
            r"biểu đồ|bảng biểu|hình ảnh|sơ đồ|bản đồ|graphic|chart|table|visual|map|lịch trình|kết hợp bảng|kết hợp hình"
        ),
        "graphic",
        "Kết hợp bảng / Biểu đồ",
    ),
    (
        re.compile(r"hàm ý|ngụ ý|ý ngầm|hỏi ý câu|ý nghĩa câu|implied|mean when|ý định câu"),
        "implied",
        "Hàm ý câu nói",
    ),
    (
        re.compile(
            r"hành động tiếp|hành động tương lai|kế hoạch|sắp tới|dự định tương lai|kỳ vọng tương lai|nội dung tiếp theo|làm gì tiếp|\bnext\b|đề xuất|gợi ý|lời khuyên|khuyên|khuyến nghị|nhắc nhở|yêu cầu|đề nghị|hướng dẫn|giải pháp|nhờ|hành động|suggestion|request"
        ),
        "next_action",
        "Hành động tiếp theo / Đề nghị",
    ),
    (
        re.compile(
            r"vấn đề|sự cố|khó khăn|mối lo ngại|ngăn cản|problem|nguyên nhân|lý do|\bwhy\b|tại sao|phàn nàn|reason"
        ),
        "problem_reason",
        "Vấn đề / Nguyên nhân",
    ),
    (
        re.compile(
            r"mục đích|chủ đề|ý chính|nội dung chính|cuộc gọi|sự kiện|purpose|topic|main idea|bài nói|thông báo"
        ),
        "purpose_topic",
        "Mục đích / Chủ đề chính",
    ),
    (
        re.compile(r"địa điểm|nơi làm việc|nơi chốn|bối cảnh|ngữ cảnh|\bwhere\b|location|place|diễn ra"),
        "location",
        "Địa điểm / Bối cảnh",
    ),
    (
        re.compile(
            r"nghề nghiệp|danh tính|người nói|người nghe|đối tượng|vai trò|nhân vật|lĩnh vực|ngành nghề|doanh nghiệp|công ty|phòng ban|bộ phận|\bwho\b|speaker|audience|listener|profession"
        ),
        "speaker",
        "Danh tính / Nghề nghiệp / Người nghe",
    ),
    (
        re.compile(
            r"chi tiết|detail|thông tin|sản phẩm|thời gian|thời điểm|suy luận|inference|quá khứ|sự việc|giá|chi phí|vật phẩm|điểm nổi bật|tính năng"
        ),
        "detail",
        "Chi tiết cụ thể",
    ),
)

_TOPIC_RULES_P56: tuple[tuple[re.Pattern[str], str, str], ...] = (
    (
        re.compile(r"trạng từ liên kết|từ nối|chuyển ý|conjunctive adverb"),
        "conj_adv",
        "Trạng từ liên kết / Từ nối",
    ),
    (
        re.compile(r"mệnh đề quan hệ|đại từ quan hệ|trạng từ quan hệ|rút gọn mệnh đề|relative"),
        "relative",
        "Mệnh đề quan hệ",
    ),
    (
        re.compile(
            r"thì|bị động|chủ động|chia động từ|dạng động từ|hòa hợp chủ|subject-verb|tense|passive|câu điều kiện|điều kiện|giả định|subjunctive|động từ nguyên mẫu|to-v|gerund|danh động từ|v-ing|cấu trúc động từ|khuyết thiếu|modal|sai khiến|causative|đảo ngữ|mệnh đề danh ngữ|cấu trúc song song"
        ),
        "tense_verb",
        "Thì & Chia động từ / Bị động",
    ),
    (re.compile(r"so sánh|comparative|superlative"), "comparison", "Cấu trúc so sánh"),
    (
        re.compile(
            r"đại từ|sở hữu|phản thân|pronoun|possessive|reflexive|lượng từ|từ hạn định|quantifier|determiner"
        ),
        "pronoun_det",
        "Đại từ & Từ hạn định",
    ),
    (
        re.compile(
            r"giới từ\s*/\s*liên từ|liên từ\s*/\s*giới từ|liên từ.*cụm giới từ|giới từ.*liên từ"
        ),
        "prep_conj",
        "Phân biệt Giới từ & Liên từ",
    ),
    (
        re.compile(r"liên từ|conjunction|nhượng bộ|tương quan|mệnh đề trạng ngữ"),
        "conjunction",
        "Liên từ",
    ),
    (re.compile(r"giới từ|preposition"), "preposition", "Giới từ"),
    (
        re.compile(
            r"từ loại|word form|hậu tố|phân từ|participle|động từ liên kết|mạo từ|cấu trúc make"
        ),
        "word_form",
        "Từ loại (Word Form)",
    ),
)

_RE_P6_SENTENCE_INSERT = re.compile(
    r"điền câu|chèn câu|sentence insertion|câu hoàn chỉnh|câu phù hợp"
)
_RE_P56_VOCAB = re.compile(
    r"từ vựng|collocation|cặp từ|dễ nhầm|nghĩa|vocab|phrasal|cụm động từ|cụm từ cố định|idiom"
)
_RE_P56_POS_START = re.compile(r"^(?:part\s*[56]\s*[—–\-:]?\s*)?(?:danh từ|động từ|tính từ|trạng từ)\b")

_TOPIC_RULES_P7: tuple[tuple[re.Pattern[str], str, str], ...] = (
    (
        re.compile(r"\bnot\b|\btrue\b|không đúng|ngoại trừ|\bexcept\b|không được đề cập|sai sự thật"),
        "p7_not_true",
        "Câu hỏi NOT / TRUE",
    ),
    (re.compile(r"chèn câu|điền câu|insert|\[1\]"), "p7_insert", "Chèn câu vào đoạn văn"),
    (
        re.compile(
            r"đồng nghĩa|synonym|closest in meaning|từ vựng.*ngữ cảnh|từ vựng.*cảnh|vocabulary"
        ),
        "p7_synonym",
        "Từ đồng nghĩa trong ngữ cảnh",
    ),
    (
        re.compile(r"hàm ý|ngụ ý|ý nghĩa câu nói|implied|mean when|ý định câu nói"),
        "p7_implied",
        "Hàm ý câu nói",
    ),
    (
        re.compile(
            r"liên kết|đa đoạn|liên văn bản|nhiều văn bản|kết hợp.*văn bản|đôi văn bản|đoạn đôi|đoạn ba|double|triple|cross-text|cross-reference|đối chiếu|liên đoạn|hai đoạn|ba đoạn|2 văn bản|3 văn bản"
        ),
        "p7_cross_doc",
        "Liên kết thông tin đa đoạn",
    ),
    (re.compile(r"suy luận|inference|\binfer\b|suy ra"), "p7_inference", "Suy luận (Inference)"),
    (
        re.compile(r"mục đích|ý chính|chủ đề|purpose|main idea|written for|đối tượng|tác giả"),
        "p7_purpose",
        "Mục đích / Ý chính",
    ),
    (
        re.compile(
            r"chi tiết|detail|tra cứu|paraphrase|thông tin|nguyên nhân|lý do|thời gian|yêu cầu|sự kiện|specific|fact|sản phẩm|giá|chi phí|lịch"
        ),
        "p7_detail",
        "Chi tiết cụ thể",
    ),
)


def classify_topic(part: str, dang_cau: str | None) -> tuple[str, str]:
    """Normalize free-form ``dang_cau`` text into a canonical ``(topic_key, topic_label)`` pair."""
    part_norm = str(part or "").strip()
    if part_norm not in ALL_PARTS:
        try:
            part_norm = sr_bridge.normalize_part(part_norm)
        except Exception:
            part_norm = "Part 5"
    text = str(dang_cau or "").strip().lower()

    if part_norm == "Part 1":
        return ("p1_photo", "Mô tả hình ảnh")

    if part_norm == "Part 2":
        for pat, key, label in _TOPIC_RULES_P2:
            if pat.search(text):
                return (key, label)
        return ("p2_general", "Hỏi – Đáp tổng hợp")

    if part_norm in {"Part 3", "Part 4"}:
        pfx = "p3" if part_norm == "Part 3" else "p4"
        for pat, suffix, label in _TOPIC_RULES_P34:
            if pat.search(text):
                return (f"{pfx}_{suffix}", label)
        return (f"{pfx}_general", "Nghe hiểu tổng hợp")

    if part_norm in {"Part 5", "Part 6"}:
        pfx = "p5" if part_norm == "Part 5" else "p6"
        if part_norm == "Part 6" and _RE_P6_SENTENCE_INSERT.search(text):
            return ("p6_sentence_insert", "Điền câu vào đoạn văn")
        for pat, suffix, label in _TOPIC_RULES_P56:
            if pat.search(text):
                return (f"{pfx}_{suffix}", label)
        if _RE_P56_VOCAB.search(text):
            if re.search(r"danh từ|\bnoun\b", text):
                return (f"{pfx}_vocab_noun", "Từ vựng — Danh từ")
            if re.search(r"động từ|\bverb\b", text):
                return (f"{pfx}_vocab_verb", "Từ vựng — Động từ")
            if re.search(r"tính từ|\badj\b", text):
                return (f"{pfx}_vocab_adj", "Từ vựng — Tính từ")
            if re.search(r"trạng từ|\badv\b", text):
                return (f"{pfx}_vocab_adv", "Từ vựng — Trạng từ")
            return (f"{pfx}_vocab", "Từ vựng & Collocation")
        if _RE_P56_POS_START.search(text):
            return (f"{pfx}_word_form", "Từ loại (Word Form)")
        return (f"{pfx}_general", "Ngữ pháp & Từ vựng tổng hợp")

    if part_norm == "Part 7":
        for pat, key, label in _TOPIC_RULES_P7:
            if pat.search(text):
                return (key, label)
        return ("p7_general", "Đọc hiểu tổng hợp")

    return ("other", "Tổng hợp")


def _clean_stem_preview(stem: str, max_len: int = 160) -> str:
    """Convert raw Markdown question stem into a concise single-line plain preview."""
    if not stem:
        return ""
    text = _RE_MD_STRIP.sub("", str(stem))
    text = _RE_WS_COLLAPSE.sub(" ", text).strip()
    if len(text) <= max_len:
        return text
    return text[: max_len - 1].rstrip() + "…"


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _empty_history() -> dict[str, Any]:
    return {"version": 1, "sessions": [], "pack_status": {}, "question_history": {}}


def _normalize_question_history_entry(qid: str, raw: dict[str, Any]) -> dict[str, Any]:
    """Return a strictly normalized canonical question_history entry."""
    clean_qid = str(qid or raw.get("qid") or "").strip()
    part_raw = str(raw.get("part") or "Part 5").strip()
    if part_raw not in ALL_PARTS:
        try:
            part = sr_bridge.normalize_part(part_raw)
        except Exception:
            part = "Part 5"
    else:
        part = part_raw

    dang_cau = str(raw.get("dang_cau") or "").strip()
    topic_key, topic_label = classify_topic(part, dang_cau)
    source_pack = str(raw.get("source_pack") or "").strip()
    last_chosen = str(raw.get("last_chosen") or raw.get("chosen") or "").strip()
    correct_ans = str(raw.get("correct") or "").strip()
    last_is_correct = bool(raw.get("last_is_correct"))

    raw_attempts = raw.get("attempts")
    raw_correct = raw.get("correct_count")
    raw_wrong = raw.get("wrong_count")
    c_cnt = max(0, int(raw_correct)) if isinstance(raw_correct, int) and not isinstance(raw_correct, bool) else (1 if last_is_correct else 0)
    w_cnt = max(0, int(raw_wrong)) if isinstance(raw_wrong, int) and not isinstance(raw_wrong, bool) else (0 if last_is_correct else 1)
    attempts = (
        max(1, int(raw_attempts))
        if isinstance(raw_attempts, int) and not isinstance(raw_attempts, bool)
        else max(1, c_cnt + w_cnt)
    )
    if c_cnt + w_cnt != attempts:
        if c_cnt + w_cnt > attempts:
            attempts = c_cnt + w_cnt
        else:
            diff = attempts - (c_cnt + w_cnt)
            if last_is_correct:
                c_cnt += diff
            else:
                w_cnt += diff

    ever_wrong = bool(raw.get("ever_wrong")) or w_cnt > 0 or not last_is_correct
    last_done_at = str(raw.get("last_done_at") or raw.get("timestamp") or "").strip()
    first_done_at = str(raw.get("first_done_at") or last_done_at).strip()
    if first_done_at and last_done_at and first_done_at > last_done_at:
        first_done_at = last_done_at

    sec = raw.get("last_seconds")
    if sec is None:
        sec = raw.get("seconds")
    last_seconds = (
        round(float(sec), 2)
        if isinstance(sec, (int, float)) and not isinstance(sec, bool) and float(sec) >= 0.0
        else None
    )

    return {
        "qid": clean_qid,
        "source_pack": source_pack,
        "part": part,
        "dang_cau": dang_cau,
        "topic_key": topic_key,
        "topic_label": topic_label,
        "attempts": attempts,
        "correct_count": c_cnt,
        "wrong_count": w_cnt,
        "last_chosen": last_chosen,
        "correct": correct_ans,
        "last_is_correct": last_is_correct,
        "ever_wrong": ever_wrong,
        "first_done_at": first_done_at,
        "last_done_at": last_done_at,
        "last_seconds": last_seconds,
    }


def _apply_answered_item_to_qh(
    qh: dict[str, dict[str, Any]],
    item: dict[str, Any],
    *,
    timestamp: str,
    fallback_source: str = "",
) -> None:
    """Fold a single answered item into an in-memory question_history dict."""
    if not isinstance(item, dict) or not _is_answered_item(item):
        return
    qid = str(item.get("qid") or "").strip()
    if not qid:
        return
    part_raw = str(item.get("part") or "Part 5").strip()
    if part_raw not in ALL_PARTS:
        try:
            part = sr_bridge.normalize_part(part_raw)
        except Exception:
            part = "Part 5"
    else:
        part = part_raw

    src_pack = str(item.get("source_pack") or fallback_source or "").strip()
    if "#" in src_pack:
        src_pack = src_pack.split("#", 1)[0].strip()
    dang_cau = str(item.get("dang_cau") or "").strip()
    chosen = str(item.get("chosen") or "").strip()
    correct_ans = str(item.get("correct") or "").strip()
    is_correct = bool(item.get("is_correct"))
    sec = item.get("seconds")
    sec_val = (
        round(float(sec), 2)
        if isinstance(sec, (int, float)) and not isinstance(sec, bool) and float(sec) >= 0.0
        else None
    )
    ts = str(timestamp or "").strip()
    topic_key, topic_label = classify_topic(part, dang_cau)

    existing = qh.get(qid)
    if existing is None:
        qh[qid] = {
            "qid": qid,
            "source_pack": src_pack,
            "part": part,
            "dang_cau": dang_cau,
            "topic_key": topic_key,
            "topic_label": topic_label,
            "attempts": 1,
            "correct_count": 1 if is_correct else 0,
            "wrong_count": 0 if is_correct else 1,
            "last_chosen": chosen,
            "correct": correct_ans,
            "last_is_correct": is_correct,
            "ever_wrong": not is_correct,
            "first_done_at": ts,
            "last_done_at": ts,
            "last_seconds": sec_val,
        }
        return

    existing["attempts"] += 1
    if is_correct:
        existing["correct_count"] += 1
    else:
        existing["wrong_count"] += 1
        existing["ever_wrong"] = True

    if src_pack:
        existing["source_pack"] = src_pack
    if part:
        existing["part"] = part
    if dang_cau:
        existing["dang_cau"] = dang_cau
    existing["topic_key"], existing["topic_label"] = classify_topic(
        existing["part"], existing["dang_cau"]
    )
    if correct_ans:
        existing["correct"] = correct_ans

    if ts and (not existing["first_done_at"] or ts < existing["first_done_at"]):
        existing["first_done_at"] = ts
    if not existing["last_done_at"] or not ts or ts >= existing["last_done_at"]:
        existing["last_done_at"] = ts or existing["last_done_at"]
        existing["last_chosen"] = chosen
        existing["last_is_correct"] = is_correct
        existing["last_seconds"] = sec_val


def _build_question_history_from_sessions(
    sessions: list[dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    """Derive canonical question_history from a list of recorded sessions."""
    indexed: list[tuple[str, int, dict[str, Any]]] = [
        (str(s.get("timestamp") or ""), idx, s)
        for idx, s in enumerate(sessions)
        if isinstance(s, dict)
    ]
    indexed.sort(key=lambda t: (t[0], t[1]))
    qh: dict[str, dict[str, Any]] = {}
    for ts, _, ses in indexed:
        fallback_src = str(ses.get("source_id") or "").strip()
        for item in ses.get("items") or []:
            _apply_answered_item_to_qh(qh, item, timestamp=ts, fallback_source=fallback_src)
    return qh


def merge_question_history_dicts(
    cur_qh: dict[str, Any] | None,
    inc_qh: dict[str, Any] | None,
    merged_sessions: list[dict[str, Any]] | None = None,
) -> dict[str, dict[str, Any]]:
    """Commutative, associative, idempotent merge of question_history dicts + sessions."""
    ses_qh = _build_question_history_from_sessions(merged_sessions or [])
    cur_map = cur_qh if isinstance(cur_qh, dict) else {}
    inc_map = inc_qh if isinstance(inc_qh, dict) else {}

    all_qids = sorted(set(cur_map.keys()) | set(inc_map.keys()) | set(ses_qh.keys()))
    out: dict[str, dict[str, Any]] = {}

    for raw_qid in all_qids:
        if not isinstance(raw_qid, str) or not raw_qid.strip():
            continue
        qid = raw_qid.strip()
        cands: list[dict[str, Any]] = []
        for src_map in (cur_map, inc_map, ses_qh):
            raw_entry = src_map.get(qid)
            if isinstance(raw_entry, dict):
                cands.append(_normalize_question_history_entry(qid, raw_entry))
        if not cands:
            continue

        latest = max(
            cands,
            key=lambda e: (
                e["last_done_at"],
                e["attempts"],
                e["correct_count"],
                e["wrong_count"],
                e["last_chosen"],
            ),
        )
        most_counts = max(
            cands,
            key=lambda e: (
                e["attempts"],
                e["last_done_at"],
                e["correct_count"],
                e["wrong_count"],
            ),
        )
        first_candidates = [e["first_done_at"] for e in cands if e["first_done_at"]]
        first_done_at = min(first_candidates) if first_candidates else latest["last_done_at"]
        ever_wrong = (
            any(e["ever_wrong"] for e in cands)
            or most_counts["wrong_count"] > 0
            or not latest["last_is_correct"]
        )
        dang_cau = latest["dang_cau"] or most_counts["dang_cau"]
        source_pack = latest["source_pack"] or most_counts["source_pack"]
        part = latest["part"] or most_counts["part"]
        correct_ans = latest["correct"] or most_counts["correct"]
        topic_key, topic_label = classify_topic(part, dang_cau)

        out[qid] = {
            "qid": qid,
            "source_pack": source_pack,
            "part": part,
            "dang_cau": dang_cau,
            "topic_key": topic_key,
            "topic_label": topic_label,
            "attempts": most_counts["attempts"],
            "correct_count": most_counts["correct_count"],
            "wrong_count": most_counts["wrong_count"],
            "last_chosen": latest["last_chosen"],
            "correct": correct_ans,
            "last_is_correct": latest["last_is_correct"],
            "ever_wrong": ever_wrong,
            "first_done_at": first_done_at,
            "last_done_at": latest["last_done_at"],
            "last_seconds": latest["last_seconds"],
        }

    return out


def _ensure_history_schema(data: dict[str, Any]) -> dict[str, Any]:
    """Ensure ``pack_status`` and backfilled ``question_history`` exist in a history dict."""
    if not isinstance(data, dict) or not isinstance(data.get("sessions"), list):
        return _empty_history()
    if not isinstance(data.get("pack_status"), dict):
        data["pack_status"] = {}
    raw_qh = data.get("question_history")
    data["question_history"] = merge_question_history_dicts(
        raw_qh if isinstance(raw_qh, dict) else {},
        {},
        data["sessions"],
    )
    data["version"] = 1
    return data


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
    return _ensure_history_schema(data)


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
            data = _ensure_history_schema(data)
        else:
            data = _empty_history()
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
            data = _ensure_history_schema(data)
        else:
            data = _empty_history()
        # Update persistent question_history BEFORE rolling session truncation so done items never disappear
        qh = data["question_history"]
        for item in items_compact:
            _apply_answered_item_to_qh(
                qh,
                item,
                timestamp=session["timestamp"],
                fallback_source=source_id,
            )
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

    # Collect bank metadata for canonical topic enrichment & unseen counts (server-internal only)
    bank_meta = _collect_question_bank_meta(plan_dir)
    qh = history.get("question_history") or {}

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

    # Canonical topic breakdown from persistent question_history + recent sessions
    weak_profile = _compute_weak_topic_profile(history, bank_meta)
    all_topic_rows = weak_profile["all_topics"]
    weak_topics = [
        {
            "part": t["part"],
            "topic_key": t["topic_key"],
            "topic": t["topic_label"],
            "total": t["total_attempts"],
            "correct": t["total_correct"],
            "wrong": t["total_wrong"],
            "current_wrong": t["current_wrong"],
            "ever_wrong": t["ever_wrong"],
            "done_count": t["done_count"],
            "unseen_available": t["unseen_available"],
            "priority_score": t["priority_score"],
            "accuracy_pct": t["accuracy_pct"],
            "error_rate_pct": t["error_rate_pct"],
        }
        for t in weak_profile["weak_topics"][:8]
    ]
    strong_topics = [
        {
            "part": t["part"],
            "topic_key": t["topic_key"],
            "topic": t["topic_label"],
            "total": t["total_attempts"],
            "correct": t["total_correct"],
            "wrong": t["total_wrong"],
            "current_wrong": t["current_wrong"],
            "done_count": t["done_count"],
            "unseen_available": t["unseen_available"],
            "accuracy_pct": t["accuracy_pct"],
            "error_rate_pct": t["error_rate_pct"],
        }
        for t in sorted(
            [row for row in all_topic_rows if row["total_attempts"] >= 2 and row["accuracy_pct"] >= 80.0],
            key=lambda x: (-x["accuracy_pct"], -x["total_attempts"], x["part"]),
        )[:6]
    ]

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

    mastered_qids = sum(1 for rec in qh.values() if rec.get("last_is_correct") is True)
    current_wrong_qids = sum(1 for rec in qh.values() if rec.get("last_is_correct") is False)
    ever_wrong_qids = sum(1 for rec in qh.values() if rec.get("ever_wrong") is True)
    unique_done_qids = len(qh)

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
            "need_review_web_qids": current_wrong_qids,
            "unique_done_questions": unique_done_qids,
            "current_wrong_questions": current_wrong_qids,
            "ever_wrong_questions": ever_wrong_qids,
            "current_correct_questions": mastered_qids,
        },
        "top_weak_parts": top_weak_parts,
        "by_part": by_part_rows,
        "weak_topics": weak_topics,
        "strong_topics": strong_topics,
        "recent_sessions": recent_sessions,
        "recommendations": recommendations,
        "bank_stats": build_quick_drill_catalog(
            plan_dir,
            history_path=history_path,
            _history=history,
            _bank_meta=bank_meta,
        )["by_part"],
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


def _collect_question_bank_meta(plan_dir: Path) -> dict[str, dict[str, Any]]:
    """Collect server-internal question metadata (dang_cau, canonical topic, stem preview).

    NEVER attach returned metadata fields onto ungraded quiz question payloads.
    """
    meta_by_qid: dict[str, dict[str, Any]] = {}
    packs = parser.list_packs(plan_dir)
    for pack_meta in packs:
        if not pack_meta.get("has_answers"):
            continue
        pack_id = str(pack_meta["id"])
        ex_pack, ans_pack = parser._load_pack_source(pack_id, plan_dir)
        for q in ex_pack.questions:
            dang_cau = ""
            if ans_pack is not None:
                detail = ans_pack.details.get(q.qid)
                if detail is not None and detail.dang_cau:
                    dang_cau = detail.dang_cau
                elif q.qid in ans_pack.quick_dang_cau:
                    dang_cau = ans_pack.quick_dang_cau[q.qid]
            topic_key, topic_label = classify_topic(q.part, dang_cau)
            meta_by_qid[q.qid] = {
                "qid": q.qid,
                "source_pack": pack_id,
                "source_title": ex_pack.title,
                "part": q.part,
                "dang_cau": dang_cau,
                "topic_key": topic_key,
                "topic_label": topic_label,
                "stem_preview": _clean_stem_preview(q.stem),
            }
    return meta_by_qid


def _compute_weak_topic_profile(
    history: dict[str, Any],
    bank_meta: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Summarize canonical topics and rank weak patterns with recent-mistake recency boost."""
    qh: dict[str, dict[str, Any]] = history.get("question_history") or {}
    done_qids: set[str] = set(qh.keys())

    # Count unseen bank questions available per (part, topic_key)
    unseen_by_topic: Counter[tuple[str, str]] = Counter()
    for qid, meta in bank_meta.items():
        if qid not in done_qids:
            unseen_by_topic[(meta["part"], meta["topic_key"])] += 1

    # Compute recency boost from the 3 most recent non-empty sessions
    recent_wrong_weight: dict[tuple[str, str], float] = defaultdict(float)
    non_empty_sessions = [
        ses
        for ses in (history.get("sessions") or [])
        if isinstance(ses, dict)
        and any(isinstance(it, dict) and _is_answered_item(it) for it in (ses.get("items") or []))
    ]
    recency_weights = (3.0, 2.0, 1.2)
    for rec_idx, ses in enumerate(reversed(non_empty_sessions[-3:])):
        w = recency_weights[rec_idx] if rec_idx < len(recency_weights) else 1.0
        for it in ses.get("items") or []:
            if not isinstance(it, dict) or not _is_answered_item(it):
                continue
            if bool(it.get("is_correct")):
                continue
            qid = str(it.get("qid") or "").strip()
            meta = bank_meta.get(qid)
            part = str(it.get("part") or (meta["part"] if meta else "Part 5")).strip()
            dc = str(it.get("dang_cau") or (meta["dang_cau"] if meta else "")).strip()
            tk, _ = classify_topic(part, dc)
            recent_wrong_weight[(part, tk)] += w

    # Aggregate across persistent question_history
    topic_slots: dict[tuple[str, str], dict[str, Any]] = {}
    for qid, rec in qh.items():
        meta = bank_meta.get(qid)
        part = str(rec.get("part") or (meta["part"] if meta else "Part 5"))
        dc = str(rec.get("dang_cau") or (meta["dang_cau"] if meta else "")).strip()
        tk, tlabel = classify_topic(part, dc)
        key = (part, tk)
        slot = topic_slots.setdefault(
            key,
            {
                "part": part,
                "topic_key": tk,
                "topic_label": tlabel,
                "done_count": 0,
                "current_wrong": 0,
                "ever_wrong": 0,
                "total_attempts": 0,
                "total_correct": 0,
                "total_wrong": 0,
                "last_wrong_at": "",
            },
        )
        slot["done_count"] += 1
        if rec.get("last_is_correct") is False:
            slot["current_wrong"] += 1
        if rec.get("ever_wrong") is True:
            slot["ever_wrong"] += 1
        slot["total_attempts"] += int(rec.get("attempts") or 1)
        slot["total_correct"] += int(rec.get("correct_count") or 0)
        slot["total_wrong"] += int(rec.get("wrong_count") or 0)
        if int(rec.get("wrong_count") or 0) > 0:
            ts = str(rec.get("last_done_at") or "")
            if ts > slot["last_wrong_at"]:
                slot["last_wrong_at"] = ts

    all_topics: list[dict[str, Any]] = []
    weak_scores: dict[tuple[str, str], float] = {}

    for key, slot in topic_slots.items():
        att = max(1, slot["total_attempts"])
        acc = round(slot["total_correct"] / att * 100.0, 1)
        err = round(slot["total_wrong"] / att * 100.0, 1)
        rec_w = float(recent_wrong_weight.get(key, 0.0))
        is_active_weak = (
            slot["current_wrong"] > 0
            or (slot["ever_wrong"] > 0 and acc < 75.0)
            or (rec_w > 0.0 and slot["total_wrong"] > 0 and acc < 80.0)
        )
        if is_active_weak:
            score = (
                slot["current_wrong"] * 4.0
                + rec_w * 3.0
                + (slot["total_wrong"] / att) * 2.5
                + min(slot["ever_wrong"], 5) * 0.5
            )
        else:
            score = 0.0

        row = {
            **slot,
            "accuracy_pct": acc,
            "error_rate_pct": err,
            "recent_wrong_weight": round(rec_w, 2),
            "unseen_available": int(unseen_by_topic.get(key, 0)),
            "priority_score": round(score, 2),
        }
        all_topics.append(row)
        if score > 0.0:
            weak_scores[key] = score

    weak_topics = sorted(
        [t for t in all_topics if t["priority_score"] > 0.0],
        key=lambda x: (-x["priority_score"], -x["current_wrong"], -x["total_wrong"], x["part"], x["topic_key"]),
    )
    weak_by_part: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in weak_topics:
        weak_by_part[row["part"]].append(row)

    return {
        "all_topics": all_topics,
        "weak_topics": weak_topics,
        "weak_by_part": dict(weak_by_part),
        "weak_scores": weak_scores,
        "unseen_by_topic": unseen_by_topic,
    }


def build_quick_drill_catalog(
    plan_dir: Path = parser.PLAN_DIR,
    *,
    history_path: Path | None = None,
    fallback_plan_dir: Path | None = None,
    _history: dict[str, Any] | None = None,
    _bank_meta: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Return fast per-Part question bank inventory, unseen progress, and weak-topic summaries."""
    groups_by_part = _collect_question_groups(plan_dir)
    ets_cov = audio_bank.get_ets_mp3_coverage(plan_dir, fallback_plan_dir=fallback_plan_dir)
    ets_p2_qids: set[str] = ets_cov["part2_qids"]
    ets_group_keys: set[str] = ets_cov["group_keys"]

    history = (
        _history
        if _history is not None
        else (load_history(history_path) if history_path is not None else _empty_history())
    )
    qh: dict[str, dict[str, Any]] = history.get("question_history") or {}
    done_qids: set[str] = set(qh.keys())
    bank_meta = _bank_meta if _bank_meta is not None else _collect_question_bank_meta(plan_dir)
    weak_profile = _compute_weak_topic_profile(history, bank_meta)

    by_part: dict[str, dict[str, Any]] = {}
    total_questions = 0
    total_groups = 0
    total_done_q = 0
    total_unseen_q = 0
    total_wrong_q = 0
    total_ever_wrong_q = 0

    for part in ALL_PARTS:
        spec = PART_DRILL_SPECS[part]
        groups = groups_by_part.get(part, [])
        q_count = sum(len(g) for g in groups)
        g_count = len(groups)
        total_questions += q_count
        total_groups += g_count

        part_done_q = 0
        part_wrong_q = 0
        part_ever_wrong_q = 0
        unseen_groups = 0
        for g in groups:
            g_has_done = False
            for q in g:
                rec = qh.get(q["qid"])
                if rec is not None:
                    g_has_done = True
                    part_done_q += 1
                    if rec.get("last_is_correct") is False:
                        part_wrong_q += 1
                    if rec.get("ever_wrong") is True:
                        part_ever_wrong_q += 1
            if not g_has_done:
                unseen_groups += 1
        part_unseen_q = max(0, q_count - part_done_q)
        total_done_q += part_done_q
        total_unseen_q += part_unseen_q
        total_wrong_q += part_wrong_q
        total_ever_wrong_q += part_ever_wrong_q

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

        part_weak_topics = [
            {
                "topic_key": t["topic_key"],
                "topic_label": t["topic_label"],
                "current_wrong": t["current_wrong"],
                "total_wrong": t["total_wrong"],
                "unseen_available": t["unseen_available"],
                "priority_score": t["priority_score"],
            }
            for t in (weak_profile["weak_by_part"].get(part) or [])[:4]
        ]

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
            "done_questions": part_done_q,
            "unseen_questions": part_unseen_q,
            "unseen_groups": unseen_groups,
            "wrong_questions": part_wrong_q,
            "ever_wrong_questions": part_ever_wrong_q,
            "weak_topics": part_weak_topics,
            "single_groups": single_groups if part == "Part 7" else 0,
            "multi_groups": multi_groups if part == "Part 7" else 0,
            "ets_target_sec": ets_sec,
            "audio_supported": spec["skill"] == "listening" and q_count > 0,
            "ets_mp3_questions": ets_mp3_count,
            "presets": presets_out,
        }

    prioritized_weak_topics = [
        {
            "part": t["part"],
            "topic_key": t["topic_key"],
            "topic_label": t["topic_label"],
            "current_wrong": t["current_wrong"],
            "total_wrong": t["total_wrong"],
            "unseen_available": t["unseen_available"],
            "priority_score": t["priority_score"],
        }
        for t in weak_profile["weak_topics"][:6]
    ]

    history_done_q = len(qh)
    history_wrong_q = sum(1 for rec in qh.values() if rec.get("last_is_correct") is False)
    history_ever_wrong_q = sum(1 for rec in qh.values() if rec.get("ever_wrong") is True)

    return {
        "total_questions": total_questions,
        "total_groups": total_groups,
        "done_questions": total_done_q,
        "unseen_questions": total_unseen_q,
        "wrong_questions": total_wrong_q,
        "ever_wrong_questions": total_ever_wrong_q,
        "history_done_questions": history_done_q,
        "history_wrong_questions": history_wrong_q,
        "history_ever_wrong_questions": history_ever_wrong_q,
        "prioritized_weak_topics": prioritized_weak_topics,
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


def _group_weak_topic_info(
    group: list[dict[str, Any]],
    bank_meta: dict[str, dict[str, Any]],
    weak_scores: dict[tuple[str, str], float],
) -> tuple[float, str | None, list[tuple[str, str]]]:
    """Score an intact group by how strongly its questions match the user's weak topics."""
    matched: list[tuple[float, str, str]] = []
    for q in group:
        meta = bank_meta.get(q["qid"])
        if meta is None:
            continue
        key = (meta["part"], meta["topic_key"])
        sc = weak_scores.get(key, 0.0)
        if sc > 0.0:
            matched.append((sc, meta["part"], meta["topic_key"]))
    if not matched:
        return (0.0, None, [])
    matched.sort(key=lambda x: -x[0])
    max_sc = matched[0][0]
    avg_sc = sum(x[0] for x in matched) / max(1, len(group))
    group_score = max_sc * 0.7 + avg_sc * 0.3
    return (group_score, matched[0][2], [(p, tk) for _, p, tk in matched])


def _select_groups_with_weak_priority(
    pool: list[list[dict[str, Any]]],
    *,
    part_name: str,
    target_limit: int,
    unit: str,
    bank_meta: dict[str, dict[str, Any]],
    weak_scores: dict[tuple[str, str], float],
    weak_ratio: float,
    used_qids: set[str],
    rng: random.Random,
    prefer_passage_size: int | None = None,
) -> tuple[list[list[dict[str, Any]]], Counter[tuple[str, str]]]:
    """Select groups prioritizing unseen questions matching weak topics via Webster allocation."""
    if not pool or target_limit <= 0:
        return ([], Counter())

    by_weak_topic: dict[str, list[tuple[float, int, list[dict[str, Any]]]]] = defaultdict(list)
    topic_weights: dict[str, float] = {}
    neutral_groups: list[tuple[int, float, list[dict[str, Any]]]] = []

    for grp in pool:
        if any(q["qid"] in used_qids for q in grp):
            continue
        size_pen = (
            abs(len(grp) - prefer_passage_size)
            if prefer_passage_size is not None and part_name in {"Part 6", "Part 7"}
            else 0
        )
        g_score, primary_tk, _ = _group_weak_topic_info(grp, bank_meta, weak_scores)
        if g_score > 0.0 and primary_tk is not None:
            by_weak_topic[primary_tk].append((g_score + rng.random() * 0.35, -size_pen, grp))
            topic_weights[primary_tk] = max(
                topic_weights.get(primary_tk, 0.0),
                weak_scores.get((part_name, primary_tk), g_score),
            )
        else:
            neutral_groups.append((size_pen, rng.random(), grp))

    for tk in by_weak_topic:
        by_weak_topic[tk].sort(key=lambda item: (-item[0], -item[1]))
    neutral_groups.sort(key=lambda item: (item[0], item[1]))

    picked: list[list[dict[str, Any]]] = []
    topic_hits: Counter[tuple[str, str]] = Counter()
    picked_units = 0

    def _can_take(grp: list[dict[str, Any]], current_units: int, limit: int) -> bool:
        if current_units >= limit:
            return False
        if any(q["qid"] in used_qids for q in grp):
            return False
        if (
            unit == "questions"
            and current_units > 0
            and part_name in {"Part 3", "Part 4", "Part 6", "Part 7"}
            and current_units + len(grp) > limit + 2
        ):
            return False
        return True

    def _take(grp: list[dict[str, Any]]) -> int:
        nonlocal picked_units
        picked.append(grp)
        for q in grp:
            used_qids.add(q["qid"])
            meta = bank_meta.get(q["qid"])
            if meta is not None and weak_scores.get((meta["part"], meta["topic_key"]), 0.0) > 0.0:
                topic_hits[(meta["part"], meta["topic_key"])] += 1
        delta = 1 if unit == "groups" else len(grp)
        picked_units += delta
        return delta

    weak_target = 0
    if by_weak_topic:
        if weak_ratio >= 1.0:
            weak_target = target_limit
        else:
            weak_target = min(target_limit, max(1, int(round(target_limit * weak_ratio))))

    # Stage 1: Distribute weak_target across weak topics proportionally (Webster / Sainte-Lague)
    topic_picked_units: dict[str, int] = {tk: 0 for tk in by_weak_topic}
    topic_cursors: dict[str, int] = {tk: 0 for tk in by_weak_topic}

    while picked_units < weak_target:
        best_tk: str | None = None
        best_ratio = float("inf")
        best_grp: list[dict[str, Any]] | None = None
        best_next_cursor = 0

        for tk, entries in by_weak_topic.items():
            cur = topic_cursors[tk]
            found_grp: list[dict[str, Any]] | None = None
            found_idx = cur
            while found_idx < len(entries):
                cand = entries[found_idx][2]
                if _can_take(cand, picked_units, target_limit):
                    found_grp = cand
                    break
                found_idx += 1
            topic_cursors[tk] = found_idx
            if found_grp is None:
                continue
            weight = max(topic_weights.get(tk, 1.0), 0.01)
            ratio = (topic_picked_units[tk] + 0.5) / weight
            if ratio < best_ratio or (
                ratio == best_ratio and best_tk is not None and weight > topic_weights.get(best_tk, 0.0)
            ):
                best_ratio = ratio
                best_tk = tk
                best_grp = found_grp
                best_next_cursor = found_idx + 1

        if best_tk is None or best_grp is None:
            break
        topic_cursors[best_tk] = best_next_cursor
        delta = _take(best_grp)
        topic_picked_units[best_tk] += delta

    # Stage 2: Fill remaining slots from fresh non-weak unseen groups for variety
    for _, _, grp in neutral_groups:
        if picked_units >= target_limit:
            break
        if _can_take(grp, picked_units, target_limit):
            _take(grp)

    # Stage 3: If still short (e.g. neutral pool small), top up from remaining weak-topic unseen groups
    if picked_units < target_limit and by_weak_topic:
        leftovers: list[tuple[float, int, list[dict[str, Any]]]] = []
        for tk, entries in by_weak_topic.items():
            leftovers.extend(entries[topic_cursors[tk] :])
        leftovers.sort(key=lambda item: (-item[0], -item[1]))
        for _, _, grp in leftovers:
            if picked_units >= target_limit:
                break
            if _can_take(grp, picked_units, target_limit):
                _take(grp)

    return (picked, topic_hits)


def _score_recycled_group(
    group: list[dict[str, Any]],
    last_wrong_qids: set[str],
    last_correct_qids: set[str],
    rng: random.Random,
) -> float:
    """Fallback scorer used only when all unseen questions in a pool are exhausted."""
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
    exclude_done: bool = True,
    plan_dir: Path = parser.PLAN_DIR,
    fallback_plan_dir: Path | None = None,
    history_path: Path = DEFAULT_HISTORY_PATH,
    error_log_path: Path = sr_bridge.DEFAULT_ERROR_LOG,
    seed: int | None = None,
) -> dict[str, Any]:
    """Generate a ready-to-play 5/10/15-min or single-Part bite-sized Quick Drill.

    By default (``exclude_done=True``), every question previously answered in any session
    (correct or wrong) is excluded from normal drills, and fresh unseen questions belonging
    to the learner's weak question types are prioritized first.
    """
    mode_norm = (mode or "balanced").strip().lower()
    if mode_norm not in _VALID_MODES:
        raise ValueError(f"Invalid mode '{mode}'; expected one of {sorted(_VALID_MODES)}")

    if not isinstance(exclude_done, bool):
        raise ValueError("Field 'exclude_done' must be a boolean")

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

    # Only pay build_analytics() SR cost when weakness mode needs Part rankings
    analytics_data: dict[str, Any] = {}
    if mode_norm == "weakness" and not clean_parts:
        analytics_data = build_analytics(
            plan_dir=plan_dir,
            history_path=history_path,
            error_log_path=error_log_path,
        )

    history = load_history(history_path)
    qh: dict[str, dict[str, Any]] = history.get("question_history") or {}
    done_qids: set[str] = set(qh.keys())
    last_wrong_qids = {qid for qid, rec in qh.items() if rec.get("last_is_correct") is False}
    last_correct_qids = {qid for qid, rec in qh.items() if rec.get("last_is_correct") is True}

    effective_excluded = set(excluded_set)
    if exclude_done:
        effective_excluded |= done_qids

    bank_meta = _collect_question_bank_meta(plan_dir)
    weak_profile = _compute_weak_topic_profile(history, bank_meta)
    weak_scores: dict[tuple[str, str], float] = weak_profile["weak_scores"]
    weak_info_by_key: dict[tuple[str, str], dict[str, Any]] = {
        (t["part"], t["topic_key"]): t for t in weak_profile["weak_topics"]
    }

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
    done_excluded_count = 0
    unseen_before_count = 0
    topic_hit_totals: Counter[tuple[str, str]] = Counter()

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

        done_excluded_count = (
            sum(1 for g in candidates for q in g if q["qid"] in done_qids)
            if exclude_done
            else 0
        )
        fresh_candidates = [
            g for g in candidates if not any(q["qid"] in effective_excluded for q in g)
        ]
        recycled_candidates = [
            g for g in candidates if any(q["qid"] in effective_excluded for q in g)
        ]
        unseen_before_count = sum(len(g) for g in fresh_candidates)

        picked_fresh, hits = _select_groups_with_weak_priority(
            fresh_candidates,
            part_name=target_part,
            target_limit=requested_count,
            unit=effective_unit,
            bank_meta=bank_meta,
            weak_scores=weak_scores,
            weak_ratio=0.7,
            used_qids=used_qids,
            rng=rng,
        )
        topic_hit_totals.update(hits)
        for grp in picked_fresh:
            for q in grp:
                selected_questions.append(dict(q))
            selected_groups_count += 1

        need_more = (
            selected_groups_count < requested_count
            if effective_unit == "groups"
            else len(selected_questions) < requested_count
        )
        if need_more and recycled_candidates:
            pool_reset = True
            recycled_candidates.sort(
                key=lambda g: -_score_recycled_group(g, last_wrong_qids, last_correct_qids, rng)
            )
            for grp in recycled_candidates:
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
    else:
        # Multi-Part 5/10/15-min modes (backward compatible + done exclusion + weak-topic boost)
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

        weak_ratio = 1.0 if mode_norm == "weakness" else 0.7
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

            if exclude_done:
                done_excluded_count += sum(
                    1 for g in candidates for q in g if q["qid"] in done_qids
                )
            fresh_candidates = [
                g for g in candidates if not any(q["qid"] in effective_excluded for q in g)
            ]
            recycled_candidates = [
                g for g in candidates if any(q["qid"] in effective_excluded for q in g)
            ]
            unseen_before_count += sum(len(g) for g in fresh_candidates)

            picked_fresh, hits = _select_groups_with_weak_priority(
                fresh_candidates,
                part_name=p_name,
                target_limit=target_n,
                unit="questions",
                bank_meta=bank_meta,
                weak_scores=weak_scores,
                weak_ratio=weak_ratio,
                used_qids=used_qids,
                rng=rng,
                prefer_passage_size=min(target_n, 4),
            )
            topic_hit_totals.update(hits)
            picked_for_part = 0
            for grp in picked_fresh:
                for q in grp:
                    selected_questions.append(dict(q))
                picked_for_part += len(grp)
                selected_groups_count += 1

            if picked_for_part < target_n and recycled_candidates:
                pool_reset = True
                recycled_candidates.sort(
                    key=lambda g: (
                        -_score_recycled_group(g, last_wrong_qids, last_correct_qids, rng),
                        abs(len(g) - min(target_n, 4)) if p_name in {"Part 6", "Part 7"} else 0,
                    )
                )
                for grp in recycled_candidates:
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

    # Assign sequential global_num; preserve original local_num for Part 6 so passage blanks match 1-to-1
    part_counts: Counter[str] = Counter()
    for idx, q in enumerate(selected_questions, start=1):
        q["global_num"] = idx
        if q.get("part") == "Part 6" and isinstance(q.get("local_num"), int) and q["local_num"] > 0:
            pass
        else:
            q["local_num"] = idx
        if q.get("context_id"):
            q["context_id"] = f"{q['source_pack']}::{q['context_id']}"
        if q.get("context_html"):
            q["context_html"] = _clean_quick_drill_context_html(str(q["context_html"]))
        part_counts[q["part"]] += 1

    # Attach original ETS MP3 audio metadata for Part 2-4 questions + continuous Full Audio timeline
    audio_bank.attach_audio_to_questions(
        selected_questions,
        plan_dir,
        fallback_plan_dir=fallback_plan_dir,
    )
    quick_full_audio = audio_bank.build_full_audio_payload(
        selected_questions,
        plan_dir,
        title="",
        fallback_plan_dir=fallback_plan_dir,
        is_quick_drill=True,
    )

    prioritized_weak_topics: list[dict[str, Any]] = []
    for (p_name, tk), sel_cnt in sorted(
        topic_hit_totals.items(),
        key=lambda kv: (-weak_scores.get(kv[0], 0.0), -kv[1], kv[0][0], kv[0][1]),
    ):
        w_info = weak_info_by_key.get((p_name, tk))
        if w_info is None:
            continue
        prioritized_weak_topics.append(
            {
                "part": p_name,
                "topic_key": tk,
                "topic_label": w_info["topic_label"],
                "current_wrong": w_info["current_wrong"],
                "total_wrong": w_info["total_wrong"],
                "selected_count": int(sel_cnt),
            }
        )

    weak_labels_str = ", ".join(
        dict.fromkeys(t["topic_label"] for t in prioritized_weak_topics[:3])
    )
    fresh_selected_count = sum(1 for q in selected_questions if q["qid"] not in effective_excluded)
    unseen_remaining_questions = max(0, unseen_before_count - fresh_selected_count)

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
            " Đã làm hết câu mới trong kho hiện tại nên hệ thống tự bổ sung từ câu cũ."
            if pool_reset
            else (
                f" Đã loại {done_excluded_count} câu từng làm để không lặp lại."
                if exclude_done and done_excluded_count > 0
                else ""
            )
        )
        weak_note = (
            f" Ưu tiên câu mới thuộc các dạng hay sai: {weak_labels_str}."
            if weak_labels_str
            else " Ưu tiên câu chưa làm và giữ nguyên đoạn văn/hội thoại."
        )
        reason = f"Tập trung riêng {target_part} ({size_label}{ptype_suffix}).{weak_note}{reset_note}"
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
        weak_note = (
            f" Ưu tiên câu mới thuộc các dạng hay sai: {weak_labels_str}."
            if weak_labels_str
            else ""
        )
        reset_note = (
            " Đã hết câu mới ở một số phần nên tự bổ sung câu cũ."
            if pool_reset
            else (
                f" Không lặp lại {done_excluded_count} câu đã làm."
                if exclude_done and done_excluded_count > 0
                else ""
            )
        )
        if mode_norm == "weakness":
            reason = (
                f"Tập trung củng cố {', '.join(weak_top[:3])} bằng các câu mới chưa làm.{weak_note}{reset_note}"
            )
        else:
            reason = (
                f"Chọn lọc {len(selected_questions)} câu mới trải đều {len(part_counts)} Part "
                f"({', '.join(sorted(part_counts.keys()))}) vừa khung {duration_minutes} phút.{weak_note}{reset_note}"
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
        "exclude_done": exclude_done,
        "done_excluded_count": done_excluded_count,
        "unseen_remaining_questions": unseen_remaining_questions,
        "prioritized_weak_topics": prioritized_weak_topics,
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


def _matches_done_status(rec: dict[str, Any], status: str) -> bool:
    if status == "all":
        return True
    if status == "wrong":
        return rec.get("last_is_correct") is False
    if status == "ever_wrong":
        return rec.get("ever_wrong") is True
    if status == "correct":
        return rec.get("last_is_correct") is True
    return False


def list_done_questions(
    *,
    status: str = "all",
    part: str | None = None,
    topic_key: str | None = None,
    query: str = "",
    sort: str = "recent",
    limit: int = 500,
    offset: int = 0,
    plan_dir: Path = parser.PLAN_DIR,
    history_path: Path = DEFAULT_HISTORY_PATH,
) -> dict[str, Any]:
    """Return the persistent Done Questions list (wrong & correct) with filters and weak-topic summary."""
    status_norm = str(status or "all").strip().lower()
    if status_norm not in _VALID_DONE_STATUSES:
        raise ValueError(
            f"Invalid status '{status}'; expected one of {sorted(_VALID_DONE_STATUSES)}"
        )

    part_norm: str | None = None
    if part is not None and str(part).strip():
        part_norm = sr_bridge.normalize_part(str(part))

    topic_norm = str(topic_key or "").strip() or None
    sort_norm = str(sort or "recent").strip().lower()
    if sort_norm not in _VALID_DONE_SORTS:
        raise ValueError(f"Invalid sort '{sort}'; expected one of {sorted(_VALID_DONE_SORTS)}")

    if isinstance(limit, bool) or not isinstance(limit, int) or not (1 <= limit <= 1000):
        raise ValueError("Parameter 'limit' must be an integer between 1 and 1000")
    if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
        raise ValueError("Parameter 'offset' must be an integer >= 0")

    history = load_history(history_path)
    qh: dict[str, dict[str, Any]] = history.get("question_history") or {}
    bank_meta = _collect_question_bank_meta(plan_dir)
    weak_profile = _compute_weak_topic_profile(history, bank_meta)

    by_part_summary: dict[str, dict[str, int]] = {
        p: {"done": 0, "wrong": 0, "ever_wrong": 0, "correct": 0} for p in ALL_PARTS
    }
    total_done = 0
    current_wrong = 0
    ever_wrong = 0
    current_correct = 0

    enriched_all: list[dict[str, Any]] = []
    for qid, rec in qh.items():
        meta = bank_meta.get(qid)
        p_name = str(rec.get("part") or (meta["part"] if meta else "Part 5"))
        dc = str(rec.get("dang_cau") or (meta["dang_cau"] if meta else "")).strip()
        tk, tlabel = classify_topic(p_name, dc)
        is_last_ok = rec.get("last_is_correct") is True
        was_ever_wrong = rec.get("ever_wrong") is True

        total_done += 1
        if is_last_ok:
            current_correct += 1
        else:
            current_wrong += 1
        if was_ever_wrong:
            ever_wrong += 1

        if p_name in by_part_summary:
            slot = by_part_summary[p_name]
            slot["done"] += 1
            if is_last_ok:
                slot["correct"] += 1
            else:
                slot["wrong"] += 1
            if was_ever_wrong:
                slot["ever_wrong"] += 1

        enriched_all.append(
            {
                "qid": qid,
                "source_pack": str(rec.get("source_pack") or (meta["source_pack"] if meta else "")),
                "source_title": str(meta["source_title"]) if meta else str(rec.get("source_pack") or ""),
                "part": p_name,
                "topic_key": tk,
                "topic_label": tlabel,
                "dang_cau": dc,
                "stem_preview": str(meta["stem_preview"]) if meta else "",
                "attempts": int(rec.get("attempts") or 1),
                "correct_count": int(rec.get("correct_count") or 0),
                "wrong_count": int(rec.get("wrong_count") or 0),
                "last_chosen": str(rec.get("last_chosen") or ""),
                "correct": str(rec.get("correct") or ""),
                "last_is_correct": is_last_ok,
                "ever_wrong": was_ever_wrong,
                "first_done_at": str(rec.get("first_done_at") or ""),
                "last_done_at": str(rec.get("last_done_at") or ""),
                "last_seconds": rec.get("last_seconds"),
                "available_in_bank": meta is not None,
            }
        )

    q_lower = str(query or "").strip().lower()
    filtered: list[dict[str, Any]] = []
    for row in enriched_all:
        if not _matches_done_status(row, status_norm):
            continue
        if part_norm is not None and row["part"] != part_norm:
            continue
        if topic_norm is not None and row["topic_key"] != topic_norm:
            continue
        if q_lower:
            haystack = " ".join(
                (
                    row["qid"],
                    row["part"],
                    row["topic_label"],
                    row["dang_cau"],
                    row["source_pack"],
                    row["source_title"],
                    row["stem_preview"],
                )
            ).lower()
            if q_lower not in haystack:
                continue
        filtered.append(row)

    if sort_norm == "most_wrong":
        filtered.sort(key=lambda r: (r["last_done_at"], r["qid"]), reverse=True)
        filtered.sort(key=lambda r: (1 if r["last_is_correct"] else 0, -r["wrong_count"]))
    elif sort_norm == "oldest":
        filtered.sort(key=lambda r: (r["last_done_at"], r["qid"]))
    else:
        filtered.sort(key=lambda r: (r["last_done_at"], r["qid"]), reverse=True)

    total_matched = len(filtered)
    page_items = filtered[offset : offset + limit]

    topics_summary = sorted(
        weak_profile["all_topics"],
        key=lambda t: (-t["current_wrong"], -t["total_wrong"], -t["done_count"], t["part"], t["topic_key"]),
    )

    return {
        "summary": {
            "total_done": total_done,
            "current_wrong": current_wrong,
            "ever_wrong": ever_wrong,
            "current_correct": current_correct,
            "by_part": by_part_summary,
            "topics": topics_summary,
            "prioritized_weak_topics": weak_profile["weak_topics"][:8],
        },
        "filters": {
            "status": status_norm,
            "part": part_norm,
            "topic_key": topic_norm,
            "q": str(query or "").strip(),
            "sort": sort_norm,
            "limit": limit,
            "offset": offset,
        },
        "total_matched": total_matched,
        "items": page_items,
    }


def _collect_bank_questions_by_qid(
    plan_dir: Path,
) -> dict[str, dict[str, Any]]:
    """Build a lookup of clean (answer-free) question payloads keyed by ``qid``."""
    by_qid: dict[str, dict[str, Any]] = {}
    groups_by_part = _collect_question_groups(plan_dir)
    for groups in groups_by_part.values():
        for grp in groups:
            grp_first_qid = grp[0]["qid"] if grp else ""
            for pos_in_grp, q in enumerate(grp):
                item = dict(q)
                item["_group_anchor"] = f"{item.get('source_pack', '')}::{item.get('context_id') or grp_first_qid}"
                item["_group_pos"] = pos_in_grp
                by_qid[item["qid"]] = item
    return by_qid


def generate_done_drill(
    *,
    status: str = "wrong",
    part: str | None = None,
    topic_key: str | None = None,
    qids: list[str] | None = None,
    count: int | None = None,
    order: str = "wrong_first",
    plan_dir: Path = parser.PLAN_DIR,
    fallback_plan_dir: Path | None = None,
    history_path: Path = DEFAULT_HISTORY_PATH,
    seed: int | None = None,
) -> dict[str, Any]:
    """Build a retry drill strictly from the user's Done Questions list (wrong, correct, or custom QIDs)."""
    status_norm = str(status or "wrong").strip().lower()
    if status_norm not in _VALID_DONE_STATUSES:
        raise ValueError(
            f"Invalid status '{status}'; expected one of {sorted(_VALID_DONE_STATUSES)}"
        )

    part_norm: str | None = None
    if part is not None and str(part).strip():
        part_norm = sr_bridge.normalize_part(str(part))

    topic_norm = str(topic_key or "").strip() or None
    order_norm = str(order or "wrong_first").strip().lower()
    if order_norm not in _VALID_DONE_DRILL_ORDERS:
        raise ValueError(
            f"Invalid order '{order}'; expected one of {sorted(_VALID_DONE_DRILL_ORDERS)}"
        )

    if count is not None:
        if (
            isinstance(count, bool)
            or not isinstance(count, int)
            or not (1 <= count <= MAX_DONE_DRILL_COUNT)
        ):
            raise ValueError(
                f"Field 'count' must be an integer between 1 and {MAX_DONE_DRILL_COUNT}"
            )

    clean_qids: list[str] | None = None
    if qids is not None:
        if not isinstance(qids, list) or not qids:
            raise ValueError("Field 'qids' must be a non-empty list of QID strings or null")
        if len(qids) > MAX_DONE_DRILL_COUNT:
            raise ValueError(f"Field 'qids' cannot exceed {MAX_DONE_DRILL_COUNT} items")
        seen_req: set[str] = set()
        clean_qids = []
        for raw_qid in qids:
            if not isinstance(raw_qid, str) or not raw_qid.strip():
                raise ValueError("Every entry in 'qids' must be a non-empty string")
            cq = raw_qid.strip()
            if cq not in seen_req:
                seen_req.add(cq)
                clean_qids.append(cq)

    history = load_history(history_path)
    qh: dict[str, dict[str, Any]] = history.get("question_history") or {}
    if not qh:
        raise ValueError("Danh sách câu đã làm đang trống — hãy hoàn thành ít nhất 1 câu trước.")

    bank_qs = _collect_bank_questions_by_qid(plan_dir)
    bank_meta = _collect_question_bank_meta(plan_dir)

    selected_records: list[dict[str, Any]] = []
    if clean_qids is not None:
        for qid in clean_qids:
            rec = qh.get(qid)
            if rec is not None and qid in bank_qs:
                selected_records.append(rec)
        if not selected_records:
            raise ValueError("Không tìm thấy câu nào hợp lệ trong danh sách đã làm để ôn lại.")
        if count is not None:
            selected_records = selected_records[:count]
    else:
        for qid, rec in qh.items():
            if qid not in bank_qs:
                continue
            if not _matches_done_status(rec, status_norm):
                continue
            meta = bank_meta.get(qid)
            p_name = str(rec.get("part") or (meta["part"] if meta else "Part 5"))
            if part_norm is not None and p_name != part_norm:
                continue
            dc = str(rec.get("dang_cau") or (meta["dang_cau"] if meta else "")).strip()
            tk, _ = classify_topic(p_name, dc)
            if topic_norm is not None and tk != topic_norm:
                continue
            selected_records.append(rec)

        if not selected_records:
            raise ValueError("Không có câu đã làm nào khớp bộ lọc hiện tại để làm lại.")

        rng = random.Random(seed)
        if order_norm == "random":
            rng.shuffle(selected_records)
        elif order_norm == "recent":
            selected_records.sort(key=lambda r: (str(r.get("last_done_at") or ""), r["qid"]), reverse=True)
        elif order_norm == "oldest":
            selected_records.sort(key=lambda r: (str(r.get("last_done_at") or ""), r["qid"]))
        else:
            # wrong_first: currently wrong first, then highest wrong_count, then most recent
            selected_records.sort(key=lambda r: (str(r.get("last_done_at") or ""), r["qid"]), reverse=True)
            selected_records.sort(
                key=lambda r: (
                    0 if r.get("last_is_correct") is False else 1,
                    -int(r.get("wrong_count") or 0),
                )
            )

        effective_limit = count if count is not None else min(len(selected_records), 10)
        selected_records = selected_records[:effective_limit]

    # Group questions belonging to the same passage/audio group consecutively so context renders once
    grouped_buckets: dict[str, list[dict[str, Any]]] = {}
    anchor_order: list[str] = []
    for rec in selected_records:
        raw_q = bank_qs[rec["qid"]]
        anchor = str(raw_q.get("_group_anchor") or rec["qid"])
        if anchor not in grouped_buckets:
            grouped_buckets[anchor] = []
            anchor_order.append(anchor)
        grouped_buckets[anchor].append(raw_q)

    selected_questions: list[dict[str, Any]] = []
    for anchor in anchor_order:
        bucket = grouped_buckets[anchor]
        bucket.sort(key=lambda q: int(q.get("_group_pos") or 0))
        for raw_q in bucket:
            clean_q = {k: v for k, v in raw_q.items() if not k.startswith("_")}
            selected_questions.append(clean_q)

    part_counts: Counter[str] = Counter()
    for idx, q in enumerate(selected_questions, start=1):
        q["global_num"] = idx
        if q.get("part") == "Part 6" and isinstance(q.get("local_num"), int) and q["local_num"] > 0:
            pass
        else:
            q["local_num"] = idx
        if q.get("context_id"):
            q["context_id"] = f"{q['source_pack']}::{q['context_id']}"
        if q.get("context_html"):
            q["context_html"] = _clean_quick_drill_context_html(str(q["context_html"]))
        part_counts[q["part"]] += 1

    audio_bank.attach_audio_to_questions(
        selected_questions,
        plan_dir,
        fallback_plan_dir=fallback_plan_dir,
    )
    review_full_audio = audio_bank.build_full_audio_payload(
        selected_questions,
        plan_dir,
        title="",
        fallback_plan_dir=fallback_plan_dir,
        is_quick_drill=True,
    )

    countdown_seconds = sum(parser.ETS_TARGETS.get(q["part"], 30) for q in selected_questions)
    est_minutes = estimate_minutes_from_parts(dict(part_counts))
    status_labels = {
        "wrong": "Câu đang sai",
        "ever_wrong": "Câu từng sai",
        "correct": "Câu đã đúng",
        "all": "Tất cả câu đã làm",
    }
    scope_desc = (
        "Các câu tự chọn"
        if clean_qids is not None
        else status_labels.get(status_norm, "Câu đã làm")
    )
    part_suffix = f" · {part_norm}" if part_norm else ""
    title = f"Làm lại danh sách đã làm — {scope_desc}{part_suffix} ({len(selected_questions)} câu)"
    reason = (
        f"Ôn tập lại {len(selected_questions)} câu từ danh sách đã làm ({scope_desc}{part_suffix}). "
        "Kết quả làm lại sẽ tự cập nhật trạng thái mới nhất cho từng câu."
    )

    payload: dict[str, Any] = {
        "drill_id": f"dr_{uuid.uuid4().hex[:10]}",
        "title": title,
        "duration_minutes": est_minutes,
        "countdown_seconds": countdown_seconds,
        "mode": "done_review",
        "review_status": "custom" if clean_qids is not None else status_norm,
        "part": part_norm,
        "requested_count": count if count is not None else len(selected_questions),
        "unit": "questions",
        "passage_type": "all",
        "group_count": len(anchor_order),
        "pool_reset": False,
        "exclude_done": False,
        "done_excluded_count": 0,
        "focus_parts": sorted(part_counts.keys()),
        "part_breakdown": dict(sorted(part_counts.items())),
        "selection_reason": reason,
        "question_count": len(selected_questions),
        "questions": selected_questions,
    }
    if review_full_audio is not None:
        review_full_audio["title"] = f"Full Audio · {title}"
        payload["full_audio"] = review_full_audio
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
        if (
            row_copy.get("part") == "Part 6"
            and isinstance(row_copy.get("local_num"), int)
            and row_copy["local_num"] > 0
        ):
            pass
        else:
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
        else f"done_review_{part_slug}_{total}q"
        if mode == "done_review" and part_slug
        else f"done_review_{total}q"
        if mode == "done_review"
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
