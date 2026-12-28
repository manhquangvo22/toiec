"""Unit and integration tests for toeic_web.markdown_render and toeic_web.parser.

Pure Python 3.12 standard library (zero external dependencies).
Read-only against toeic_plan/; never mutates any source files.
"""

from __future__ import annotations

import re
import tempfile
import unittest
from pathlib import Path
from typing import Any

from toeic_web.markdown_render import render_inline, render_markdown
from toeic_web.parser import (
    ETS_TARGETS,
    PLAN_DIR,
    grade_pack,
    list_docs,
    list_packs,
    list_sources,
    load_doc,
    load_pack,
    load_source_markdown,
)

_FORBIDDEN_QUESTION_KEYS = frozenset(
    {
        "correct",
        "correct_answer",
        "answer_letter",
        "explanation",
        "explanation_html",
        "explanation_md",
    }
)
_JS_HREF_RE = re.compile(r"""href\s*=\s*["']\s*(?:javascript|vbscript):""", re.IGNORECASE)
_TABLE_WRAP_RE = re.compile(
    r"""<div[^>]*\bclass=["'][^"']*\btable-wrap\b[^"']*["'][^>]*>.*?<table\b.*?</table>.*?</div>""",
    re.DOTALL | re.IGNORECASE,
)


def _extract_questions(loaded_pack: dict[str, Any]) -> list[dict[str, Any]]:
    """Extract all question dicts from load_pack() output and validate consistency."""
    top_questions = loaded_pack.get("questions")
    sections = loaded_pack.get("sections")

    section_questions: list[dict[str, Any]] | None = None
    if isinstance(sections, list) and any(
        isinstance(sec, dict) and isinstance(sec.get("questions"), list) for sec in sections
    ):
        section_questions = []
        for sec in sections:
            if isinstance(sec, dict) and isinstance(sec.get("questions"), list):
                section_questions.extend(sec["questions"])

    if isinstance(top_questions, list) and section_questions is not None:
        if len(top_questions) != len(section_questions):
            raise AssertionError(
                f"Pack question count mismatch: top-level={len(top_questions)} "
                f"vs sections={len(section_questions)}"
            )
        return top_questions
    if isinstance(top_questions, list):
        return top_questions
    if section_questions is not None:
        return section_questions
    raise AssertionError(
        f"Loaded pack has no questions list; keys={sorted(loaded_pack.keys())}"
    )


def _extract_graded_items(grade_result: dict[str, Any]) -> list[dict[str, Any]]:
    """Extract per-question graded items from grade_pack() result."""
    for key in ("results", "items"):
        val = grade_result.get(key)
        if isinstance(val, list):
            return val
    raise AssertionError(
        f"grade_pack result missing 'results'/'items' list; keys={sorted(grade_result.keys())}"
    )


def _item_correct_letter(item: dict[str, Any]) -> str:
    for key in ("correct", "correct_answer", "answer"):
        val = item.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip().upper()
    return ""


class TestMarkdownRender(unittest.TestCase):
    """Tests for toeic_web.markdown_render.render_markdown and render_inline."""

    def test_headings_and_unique_toc_ids(self) -> None:
        md = "\n".join(
            [
                "# TOEIC Study Plan",
                "## Overview",
                "Intro paragraph.",
                "### Part 5 Grammar",
                "## Overview",
                "## Phần 1 — Ngữ pháp",
                "## Phần 1 — Ngữ pháp",
            ]
        )
        html, toc = render_markdown(md)

        self.assertIsInstance(html, str)
        self.assertIsInstance(toc, list)
        self.assertGreaterEqual(len(toc), 5)

        ids: list[str] = []
        for entry in toc:
            self.assertIsInstance(entry, dict)
            entry_id = entry.get("id", "")
            self.assertIsInstance(entry_id, str)
            self.assertTrue(entry_id.strip(), f"Empty TOC id in {entry!r}")
            self.assertIsInstance(entry.get("level"), int)
            label = entry.get("text") or entry.get("title") or ""
            self.assertTrue(isinstance(label, str) and label.strip(), f"Empty TOC label in {entry!r}")
            ids.append(entry_id)

        self.assertEqual(
            len(ids),
            len(set(ids)),
            f"Duplicate TOC IDs detected: {ids}",
        )
        for entry_id in ids:
            self.assertIn(f'id="{entry_id}"', html)
        self.assertIn("<h1", html)
        self.assertIn("<h2", html)
        self.assertIn("<h3", html)

    def test_gfm_table_wrapped_in_table_wrap(self) -> None:
        md = "\n".join(
            [
                "| Part | Target | Focus |",
                "|---|---:|---|",
                "| Part 5 | 25s | **Grammar** |",
                "| Part 7 | 60s | `Passages` |",
            ]
        )
        html, _ = render_markdown(md)

        self.assertRegex(
            html,
            _TABLE_WRAP_RE,
            "GFM table must be wrapped inside a .table-wrap container",
        )
        self.assertIn("<thead>", html)
        self.assertIn("<th>", html)
        self.assertIn("<tbody>", html)
        self.assertIn("<td>", html)
        self.assertIn("<strong>Grammar</strong>", html)
        self.assertIn("<code>Passages</code>", html)

    def test_blockquote(self) -> None:
        md = "> **Rule:** Always read the four options first.\n> Keep pace under 25 seconds."
        html, _ = render_markdown(md)

        self.assertRegex(html, r"<blockquote\b")
        self.assertIn("</blockquote>", html)
        self.assertIn("<strong>Rule:</strong>", html)
        self.assertIn("Keep pace under 25 seconds.", html)

    def test_nested_list(self) -> None:
        md = "\n".join(
            [
                "- Parent item 1",
                "  - Child item 1a",
                "  - Child item 1b",
                "- Parent item 2",
                "  1. Ordered child 2a",
                "  2. Ordered child 2b",
            ]
        )
        html, _ = render_markdown(md)

        self.assertIn("<ul>", html)
        self.assertIn("<li>", html)
        self.assertGreaterEqual(
            html.count("<ul>") + html.count("<ol>"),
            2,
            f"Expected nested list tags in rendered HTML: {html}",
        )
        for expected in (
            "Parent item 1",
            "Child item 1a",
            "Child item 1b",
            "Parent item 2",
            "Ordered child 2a",
            "Ordered child 2b",
        ):
            self.assertIn(expected, html)

    def test_inline_bold_italic_code(self) -> None:
        rendered = render_inline("Focus on **word forms**, *collocations*, and `W1_D1_Q01`.")

        self.assertIn("<strong>word forms</strong>", rendered)
        self.assertIn("<em>collocations</em>", rendered)
        self.assertIn("<code>W1_D1_Q01</code>", rendered)

        html, _ = render_markdown("Use **bold**, *italic*, and `inline_code` daily.")
        self.assertIn("<strong>bold</strong>", html)
        self.assertIn("<em>italic</em>", html)
        self.assertIn("<code>inline_code</code>", html)

    def test_xss_script_and_html_tags_escaped(self) -> None:
        payload = '<script>alert(1)</script> <img src=x onerror=alert(1)>'

        inline_out = render_inline(payload)
        self.assertNotIn("<script", inline_out.lower())
        self.assertNotIn("</script", inline_out.lower())
        self.assertNotIn("<img", inline_out.lower())
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", inline_out)

        md_out, _ = render_markdown(f"Paragraph {payload}\n\n`<script>alert(2)</script>`")
        self.assertNotIn("<script", md_out.lower())
        self.assertNotIn("</script", md_out.lower())
        self.assertNotIn("<img", md_out.lower())
        self.assertIn("&lt;script&gt;", md_out)

    def test_xss_javascript_links_neutralized(self) -> None:
        samples = [
            "[Click](javascript:alert(1))",
            "[Click](JAVASCRIPT:alert(1))",
            "[Click](  javascript:alert(1)  )",
            "[Click](vbscript:msgbox(1))",
        ]
        for sample in samples:
            with self.subTest(sample=sample):
                inline_out = render_inline(sample)
                self.assertNotRegex(inline_out, _JS_HREF_RE)
                self.assertNotRegex(inline_out, r"<a\b")

                md_out, _ = render_markdown(sample)
                self.assertNotRegex(md_out, _JS_HREF_RE)
                self.assertNotRegex(md_out, r"<a\b")

        safe_out = render_inline("[Plan](https://example.com/plan) and [Top](#overview)")
        self.assertIn('href="https://example.com/plan"', safe_out)
        self.assertIn('href="#overview"', safe_out)


class TestPackAndDocParser(unittest.TestCase):
    """Tests for toeic_web.parser on the real toeic_plan/ workspace."""

    def test_plan_dir_and_ets_targets(self) -> None:
        self.assertTrue(PLAN_DIR.is_dir(), f"PLAN_DIR does not exist: {PLAN_DIR}")
        self.assertIsInstance(ETS_TARGETS, dict)
        for part_num in range(1, 8):
            key = f"Part {part_num}"
            self.assertIn(key, ETS_TARGETS)
            self.assertGreater(ETS_TARGETS[key], 0)

    def test_list_packs_real_plan_dir(self) -> None:
        packs = list_packs(PLAN_DIR)
        self.assertIsInstance(packs, list)
        self.assertGreater(len(packs), 0, "Expected at least one exercise pack in PLAN_DIR")

        pack_ids: set[str] = set()
        for pack in packs:
            self.assertIsInstance(pack, dict)
            pack_id = pack.get("id")
            self.assertIsInstance(pack_id, str)
            self.assertTrue(pack_id.strip(), f"Empty pack id: {pack!r}")
            self.assertNotIn(pack_id, pack_ids, f"Duplicate pack id: {pack_id}")
            pack_ids.add(pack_id)

            self.assertGreater(
                pack["question_count"],
                0,
                f"Pack '{pack_id}' has question_count <= 0",
            )
            self.assertGreater(
                pack["section_count"],
                0,
                f"Pack '{pack_id}' has section_count <= 0",
            )
            self.assertIsInstance(pack.get("has_answers"), bool)

        self.assertIn("week1", pack_ids)
        self.assertIn("phase2_part4_part6", pack_ids)

        by_id = {p["id"]: p for p in packs}
        self.assertEqual(by_id["week1"]["question_count"], 83)
        self.assertTrue(by_id["week1"]["has_answers"])
        self.assertEqual(by_id["phase2_part4_part6"]["question_count"], 16)
        self.assertTrue(by_id["phase2_part4_part6"]["has_answers"])

    def test_load_pack_all_packs_valid_and_zero_answer_leaks(self) -> None:
        packs = list_packs(PLAN_DIR)
        self.assertGreater(len(packs), 0)

        for pack_meta in packs:
            pack_id = pack_meta["id"]
            with self.subTest(pack_id=pack_id):
                loaded = load_pack(pack_id, PLAN_DIR)
                self.assertIsInstance(loaded, dict)

                sections = loaded.get("sections")
                self.assertIsInstance(sections, list)
                self.assertEqual(len(sections), pack_meta["section_count"])

                questions = _extract_questions(loaded)
                self.assertEqual(
                    len(questions),
                    pack_meta["question_count"],
                    f"Pack '{pack_id}' loaded {len(questions)} questions != {pack_meta['question_count']}",
                )

                seen_qids: set[str] = set()
                for q in questions:
                    qid = q.get("qid")
                    self.assertIsInstance(qid, str)
                    self.assertTrue(qid.strip(), f"Empty qid in pack '{pack_id}'")
                    self.assertNotIn(qid, seen_qids, f"Duplicate qid '{qid}' in pack '{pack_id}'")
                    seen_qids.add(qid)

                    options = q.get("options")
                    self.assertIsInstance(options, list, f"{pack_id}/{qid}: options must be list")
                    self.assertGreaterEqual(
                        len(options),
                        3,
                        f"{pack_id}/{qid}: expected >= 3 options, got {options!r}",
                    )
                    opt_keys: list[str] = []
                    for opt in options:
                        self.assertIsInstance(opt, dict, f"{pack_id}/{qid}: option must be dict")
                        opt_key = opt.get("key")
                        opt_val = opt.get("text")
                        opt_html = opt.get("html")
                        self.assertIsInstance(opt_key, str)
                        self.assertIsInstance(opt_val, str)
                        self.assertIsInstance(opt_html, str)
                        self.assertTrue(
                            opt_val.strip(),
                            f"{pack_id}/{qid}: empty option ({opt_key})",
                        )
                        self.assertNotIn(
                            "đáp án đúng:",
                            opt_val.lower(),
                            f"Answer key leaked into option ({opt_key}) of {pack_id}/{qid}",
                        )
                        opt_keys.append(opt_key)
                    self.assertIn(
                        set(opt_keys),
                        ({"A", "B", "C"}, {"A", "B", "C", "D"}),
                        f"{pack_id}/{qid}: unexpected option letters {sorted(opt_keys)}",
                    )

                    for leaked_key in _FORBIDDEN_QUESTION_KEYS:
                        self.assertNotIn(
                            leaked_key,
                            q,
                            f"Sensitive key '{leaked_key}' leaked in load_pack('{pack_id}')/{qid}",
                        )

                    for text_field in ("stem", "stem_html", "context", "context_html"):
                        val = q.get(text_field)
                        if isinstance(val, str):
                            self.assertNotIn(
                                "đáp án đúng:",
                                val.lower(),
                                f"Answer key leaked into '{text_field}' of {pack_id}/{qid}",
                            )

    def test_grade_pack_100_percent_coverage_for_all_answered_packs(self) -> None:
        packs = list_packs(PLAN_DIR)
        answered_packs = [p for p in packs if p.get("has_answers")]
        self.assertGreater(len(answered_packs), 0, "Expected answered packs in PLAN_DIR")

        answered_ids = {p["id"] for p in answered_packs}
        self.assertIn("week1", answered_ids)
        self.assertIn("phase2_part4_part6", answered_ids)

        for pack_meta in answered_packs:
            pack_id = pack_meta["id"]
            expected_count = pack_meta["question_count"]
            with self.subTest(pack_id=pack_id):
                loaded = load_pack(pack_id, PLAN_DIR)
                questions = _extract_questions(loaded)
                self.assertEqual(len(questions), expected_count)

                # Verify 100% answer coverage reported by answer_count == question_count
                answer_count = pack_meta.get("answer_count")
                if answer_count is None:
                    answer_count = loaded.get("answer_count")
                self.assertIsNotNone(
                    answer_count,
                    f"Pack '{pack_id}' does not expose 'answer_count'",
                )
                self.assertEqual(
                    answer_count,
                    expected_count,
                    f"Pack '{pack_id}' incomplete answer coverage: {answer_count}/{expected_count}",
                )

                # Submit an answer for every question and verify every single one grades cleanly
                submitted = {q["qid"]: "A" for q in questions}
                graded = grade_pack(pack_id, submitted, plan_dir=PLAN_DIR)
                self.assertIsInstance(graded, dict)

                items = _extract_graded_items(graded)
                self.assertEqual(
                    len(items),
                    expected_count,
                    f"grade_pack('{pack_id}') returned {len(items)} items != {expected_count}",
                )
                self.assertEqual(
                    graded["correct_count"] + graded["wrong_count"],
                    expected_count,
                    f"grade_pack('{pack_id}') counts do not sum to {expected_count}: "
                    f"correct={graded['correct_count']}, wrong={graded['wrong_count']}",
                )
                expected_acc = round((graded["correct_count"] / expected_count) * 100.0, 1)
                self.assertAlmostEqual(
                    float(graded["accuracy_pct"]),
                    expected_acc,
                    places=1,
                )

                for item in items:
                    letter = _item_correct_letter(item)
                    self.assertIn(
                        letter,
                        {"A", "B", "C", "D"},
                        f"Missing/invalid correct letter for {pack_id}/{item.get('qid')}: {item!r}",
                    )
                    self.assertIsInstance(item.get("is_correct"), bool)
                    self.assertEqual(item["is_correct"], letter == "A")

    def test_grade_pack_exact_score_week1_and_phase2_part4_part6(self) -> None:
        # Week 1 Section 1 official key:
        # 1.B 2.A 3.C 4.D 5.A 6.C 7.B 8.D 9.B 10.A 11.D 12.C
        # Submit 9 correct + 3 intentionally wrong (Q02, Q04, Q07) -> 75.0% exact
        week1_sec1_answers = {
            "W1_D1_Q01": "B",  # correct (B)
            "W1_D1_Q02": "D",  # wrong (A)
            "W1_D1_Q03": "C",  # correct (C)
            "W1_D1_Q04": "A",  # wrong (D)
            "W1_D1_Q05": "A",  # correct (A)
            "W1_D1_Q06": "C",  # correct (C)
            "W1_D1_Q07": "D",  # wrong (B)
            "W1_D1_Q08": "D",  # correct (D)
            "W1_D1_Q09": "B",  # correct (B)
            "W1_D1_Q10": "A",  # correct (A)
            "W1_D1_Q11": "D",  # correct (D)
            "W1_D1_Q12": "C",  # correct (C)
        }
        timings = {"W1_D1_Q01": 18.0, "W1_D1_Q02": 32.5}

        res = grade_pack(
            "week1",
            week1_sec1_answers,
            section_index=1,
            timings=timings,
            plan_dir=PLAN_DIR,
        )
        self.assertEqual(res["correct_count"], 9)
        self.assertEqual(res["wrong_count"], 3)
        self.assertAlmostEqual(float(res["accuracy_pct"]), 75.0, places=1)

        items = _extract_graded_items(res)
        by_qid = {item["qid"]: item for item in items}
        self.assertEqual(len(by_qid), 12)
        self.assertTrue(by_qid["W1_D1_Q01"]["is_correct"])
        self.assertFalse(by_qid["W1_D1_Q02"]["is_correct"])
        self.assertFalse(by_qid["W1_D1_Q04"]["is_correct"])
        self.assertFalse(by_qid["W1_D1_Q07"]["is_correct"])
        for qid, item in by_qid.items():
            expl = item.get("explanation_html", "")
            self.assertIsInstance(expl, str)
            self.assertTrue(
                expl.strip(),
                f"Expected non-empty explanation_html for week1/{qid}",
            )

        # Verify phase2_part4_part6 (Reading Part 6 after Part 4 AI-TTS removal) grades with explanations
        p6_loaded = load_pack("phase2_part4_part6", PLAN_DIR)
        p6_questions = _extract_questions(p6_loaded)
        self.assertEqual(len(p6_questions), 16)
        self.assertTrue(all(q.get("part") == "Part 6" for q in p6_questions))
        p6_answers = {q["qid"]: "A" for q in p6_questions}
        p6_res = grade_pack("phase2_part4_part6", p6_answers, plan_dir=PLAN_DIR)
        p6_items = {item["qid"]: item for item in _extract_graded_items(p6_res)}
        self.assertEqual(len(p6_items), 16)
        for qid in ("P2_P6_Q01", "P2_P6_Q02", "P2_P6_Q03"):
            expl = p6_items[qid].get("explanation_html", "")
            self.assertTrue(
                isinstance(expl, str) and expl.strip(),
                f"Expected non-empty explanation_html for phase2_part4_part6/{qid}",
            )

    def test_list_docs_and_load_doc(self) -> None:
        docs = list_docs(PLAN_DIR)
        self.assertIsInstance(docs, list)
        self.assertGreater(len(docs), 0)

        doc_ids = {d["id"] for d in docs}
        for required_id in ("study_plan", "personal_cheat_sheet", "weakness_report"):
            self.assertIn(required_id, doc_ids, f"Missing required doc '{required_id}'")
            with self.subTest(doc_id=required_id):
                doc = load_doc(required_id, PLAN_DIR)
                self.assertIsInstance(doc, dict)
                html = doc.get("html", "")
                toc = doc.get("toc")
                self.assertIsInstance(html, str)
                self.assertGreater(len(html.strip()), 100)
                self.assertIsInstance(toc, list)
                self.assertGreater(len(toc), 0)
                self.assertNotIn("<script", html.lower())

    def test_no_ai_voice_audio_players_or_part1_images_remain(self) -> None:
        self.assertFalse((PLAN_DIR / "audio_players").exists())
        self.assertFalse((PLAN_DIR.parent / "toeic_web" / "static" / "part1_images").exists())
        pack_ids = {p["id"] for p in list_packs(PLAN_DIR)}
        for removed_id in (
            "part1_diagnostic",
            "part2_traps_bootcamp",
            "phase2_part3",
            "part3_advanced",
            "part4_telephone_bootcamp",
            "ets2020_t03_part2",
            "ets2020_t10_part2",
        ):
            self.assertNotIn(removed_id, pack_ids)

    def test_path_traversal_rejected(self) -> None:
        for bad_pack_id in ("../study_plan", "../../etc/passwd", "subdir/week1"):
            with self.subTest(bad_pack_id=bad_pack_id):
                with self.assertRaises(FileNotFoundError):
                    load_pack(bad_pack_id, PLAN_DIR)

        with self.assertRaises(FileNotFoundError):
            load_pack("../study_plan")

        for bad_doc_id in ("../error_log", "../../etc/passwd", "audio_players/week1_part2_day5_player"):
            with self.subTest(bad_doc_id=bad_doc_id):
                with self.assertRaises(FileNotFoundError):
                    load_doc(bad_doc_id, PLAN_DIR)

        with self.assertRaises(FileNotFoundError):
            load_doc("../error_log")

    def test_list_sources_real_plan_dir(self) -> None:
        sources = list_sources(PLAN_DIR)
        self.assertIsInstance(sources, list)
        self.assertEqual(len(sources), 15)

        expected_groups = [
            "Bộ đề",
            "Khóa đáp án 5 đề",
            "Bản OCR Markdown có thể chỉnh sửa",
            "Đáp án và giải thích Part 5–6",
            "Đáp án Part 7",
        ]
        group_ranks = {group: idx for idx, group in enumerate(expected_groups)}
        for src in sources:
            self.assertIn(
                src["group"],
                group_ranks,
                f"Unexpected source group in {src!r}",
            )
        actual_ranks = [group_ranks[s["group"]] for s in sources]
        self.assertEqual(
            actual_ranks,
            sorted(actual_ranks),
            f"Sources not sorted by expected group order: {[s['group'] for s in sources]}",
        )
        self.assertEqual(
            list(dict.fromkeys(s["group"] for s in sources)),
            expected_groups,
        )

        # Primary Zenlish 5-test PDF must be first and unique
        first = sources[0]
        self.assertEqual(first["filename"], "Zenlish-5-de-TOEIC-2020.pdf")
        self.assertEqual(first["group"], "Bộ đề")
        self.assertEqual(first["kind"], "pdf")
        self.assertTrue(first["primary"])
        self.assertEqual(sum(1 for s in sources if s["primary"]), 1)

        # Answer Key must be included in its expected group
        by_filename = {s["filename"]: s for s in sources}
        self.assertEqual(len(by_filename), 15)
        self.assertIn("Zenlish-2020-Answer-Key.md", by_filename)
        self.assertEqual(by_filename["Zenlish-2020-Answer-Key.md"]["group"], "Khóa đáp án 5 đề")
        self.assertEqual(sources[1]["filename"], "Zenlish-2020-Answer-Key.md")

        required_fields = {
            "id",
            "filename",
            "title",
            "description",
            "group",
            "kind",
            "primary",
            "size_bytes",
            "url",
            "preview_api_url",
        }
        md_count = 0
        pdf_count = 0
        sources_dir = PLAN_DIR / "sources"
        for src in sources:
            self.assertIsInstance(src, dict)
            self.assertTrue(
                required_fields.issubset(src.keys()),
                f"Missing required keys in {src!r}: {required_fields - set(src.keys())}",
            )
            filename = src["filename"]
            self.assertIsInstance(src["id"], str)
            self.assertEqual(src["id"], filename)
            self.assertIsInstance(filename, str)
            self.assertTrue(filename.strip())
            self.assertTrue((sources_dir / filename).is_file())
            self.assertFalse((sources_dir / filename).is_symlink())
            self.assertIsInstance(src["title"], str)
            self.assertTrue(src["title"].strip())
            self.assertIsInstance(src["description"], str)
            self.assertTrue(src["description"].strip())
            self.assertIsInstance(src["group"], str)
            self.assertTrue(src["group"].strip())
            self.assertIn(src["kind"], {"md", "pdf"})
            self.assertIsInstance(src["primary"], bool)
            self.assertIsInstance(src["size_bytes"], int)
            self.assertGreater(src["size_bytes"], 0)
            self.assertEqual(src["url"], f"/source/{filename}")

            if src["kind"] == "md":
                md_count += 1
                self.assertTrue(filename.lower().endswith(".md"))
                self.assertEqual(src["preview_api_url"], f"/api/sources/{filename}")
            else:
                pdf_count += 1
                self.assertTrue(filename.lower().endswith(".pdf"))
                self.assertIsNone(src["preview_api_url"])

        self.assertGreater(md_count, 0)
        self.assertGreater(pdf_count, 0)

    def test_load_source_markdown_real_answer_key(self) -> None:
        doc = load_source_markdown("Zenlish-2020-Answer-Key.md", PLAN_DIR)
        self.assertIsInstance(doc, dict)
        self.assertEqual(doc["id"], "Zenlish-2020-Answer-Key.md")
        self.assertEqual(doc["filename"], "Zenlish-2020-Answer-Key.md")
        self.assertIsInstance(doc["title"], str)
        self.assertEqual(doc["title"], "Zenlish 2020 — Khóa đáp án 5 đề")
        self.assertEqual(doc["url"], "/source/Zenlish-2020-Answer-Key.md")
        self.assertIsInstance(doc["size_bytes"], int)
        self.assertGreater(doc["size_bytes"], 0)

        rendered_html = doc.get("html", "")
        self.assertIsInstance(rendered_html, str)
        self.assertGreater(len(rendered_html.strip()), 100)
        self.assertNotIn("<script", rendered_html.lower())

        toc = doc.get("toc")
        self.assertIsInstance(toc, list)
        toc_texts = [entry.get("text", "") for entry in toc if isinstance(entry, dict)]
        for test_num in range(1, 6):
            self.assertIn(f"Test {test_num:02d}", toc_texts)
        for entry in toc:
            entry_id = entry.get("id", "")
            self.assertTrue(isinstance(entry_id, str) and entry_id.strip())
            self.assertIn(f'id="{entry_id}"', rendered_html)

    def test_sources_security_symlinks_and_disallowed_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_plan = Path(tmpdir)
            sources_dir = tmp_plan / "sources"
            sources_dir.mkdir()

            (tmp_plan / "x.md").write_text("# Outside\n\nShould never be readable.\n", encoding="utf-8")
            (sources_dir / "valid.md").write_text("# Valid Source\n\n## Section 1\nBody.\n", encoding="utf-8")
            (sources_dir / "valid.pdf").write_bytes(b"%PDF-1.4\n% test\n")
            (sources_dir / "secret.html").write_text("<html><body>secret</body></html>", encoding="utf-8")

            (sources_dir / "evil.pdf").symlink_to("secret.html")
            (sources_dir / "evil.md").symlink_to("secret.html")
            (sources_dir / "escape.md").symlink_to(Path("/etc/passwd"))

            listed = list_sources(tmp_plan)
            self.assertEqual(len(listed), 2)
            self.assertEqual(
                {item["filename"] for item in listed},
                {"valid.md", "valid.pdf"},
            )
            by_name = {item["filename"]: item for item in listed}
            self.assertEqual(by_name["valid.md"]["preview_api_url"], "/api/sources/valid.md")
            self.assertIsNone(by_name["valid.pdf"]["preview_api_url"])

            loaded_valid = load_source_markdown("valid.md", tmp_plan)
            self.assertEqual(loaded_valid["title"], "Valid Source")
            self.assertEqual(loaded_valid["url"], "/source/valid.md")
            self.assertIn("Body.", loaded_valid["html"])

            rejected_inputs = [
                "evil.md",
                "escape.md",
                "evil.pdf",
                "valid.pdf",
                "secret.html",
                "../x.md",
                "../../etc/passwd",
                "subdir/valid.md",
                "..\\x.md",
            ]
            for bad_name in rejected_inputs:
                with self.subTest(bad_name=bad_name):
                    with self.assertRaises(ValueError):
                        load_source_markdown(bad_name, tmp_plan)

            with self.assertRaises(FileNotFoundError):
                load_source_markdown("missing.md", tmp_plan)

    def test_cross_pack_qid_uniqueness_and_ets_only_listening_audio(self) -> None:
        import re
        from toeic_web import analytics, audio_bank

        packs = list_packs(PLAN_DIR)
        global_qids: dict[str, str] = {}
        for pack_meta in packs:
            if not pack_meta.get("has_answers"):
                continue
            pack = load_pack(pack_meta["id"], PLAN_DIR)
            is_json_pack = str(pack_meta.get("filename") or "").startswith("packs/")
            for q in _extract_questions(pack):
                qid = q["qid"]
                self.assertNotIn(
                    qid,
                    global_qids,
                    f"Duplicate qid '{qid}' across packs '{global_qids.get(qid)}' and '{pack_meta['id']}'",
                )
                global_qids[qid] = pack_meta["id"]
                if not is_json_pack:
                    self.assertNotIn(
                        q.get("part"),
                        {"Part 1", "Part 2", "Part 3", "Part 4"},
                        f"Markdown pack '{pack_meta['id']}' must not contain AI-voice Listening Q '{qid}'",
                    )

        vi_leak_re = re.compile(
            r"đáp\s+án\s+đúng|bản\s+dịch|dịch\s+nghĩa|giải\s+thích|"
            r"[ăâđêôơưàáảãạằắẳẵặầấẩẫậèẻẽẹềếểễệìíỉĩịòóỏõọồốổỗộờớởỡợùúủũụừứửữựỳýỷỹỵ]",
            re.IGNORECASE,
        )
        loanword_norm = (
            ("café", "cafe"),
            ("Café", "Cafe"),
            ("cafés", "cafes"),
            ("résumé", "resume"),
            ("résumés", "resumes"),
            ("entrée", "entree"),
            ("entrées", "entrees"),
            ("décor", "decor"),
            ("fiancé", "fiance"),
            ("fiancée", "fiancee"),
            ("cliché", "cliche"),
            ("sauté", "saute"),
            ("naïve", "naive"),
            ("crème", "creme"),
            ("façade", "facade"),
            ("attaché", "attache"),
            ("protégé", "protege"),
            ("touché", "touche"),
            ("soirée", "soiree"),
            ("matinée", "matinee"),
            ("détour", "detour"),
            ("exposé", "expose"),
            ("passé", "passe"),
            ("château", "chateau"),
            ("bistro", "bistro"),
        )

        groups = analytics._collect_question_groups(PLAN_DIR)
        self.assertEqual(len(groups["Part 1"]), 0, "Part 1 AI-TTS questions must be removed")

        expected_group_counts = {"Part 2": 614, "Part 3": 308, "Part 4": 218}
        has_local_ets_mp3 = (PLAN_DIR / "ets_audio" / "ets2023_t01.mp3").is_file()

        for part_name, expected_g in expected_group_counts.items():
            gs = groups[part_name]
            self.assertEqual(len(gs), expected_g, f"Unexpected ETS group count for {part_name}")
            for grp in gs:
                qs = [dict(q) for q in grp]
                self.assertTrue(
                    str(qs[0].get("source_pack") or "").startswith(("ets2021_", "ets2022_", "ets2023_")),
                    f"Non-ETS listening pack leaked into {part_name}: {qs[0].get('source_pack')}",
                )
                audio_bank.attach_audio_to_questions(qs, PLAN_DIR)
                aud = qs[0].get("audio")
                self.assertIsInstance(aud, dict, f"Missing audio on {part_name} {qs[0]['qid']}")
                mode = str(aud.get("mode") or "")
                self.assertNotIn(
                    mode,
                    {"tts_segments", "mp3_sequence"},
                    f"AI voice mode '{mode}' disallowed on {part_name} {qs[0]['qid']}",
                )
                self.assertNotIn("segments", aud, f"TTS segments disallowed on {qs[0]['qid']}")
                if has_local_ets_mp3:
                    self.assertEqual(
                        mode,
                        "mp3_segment",
                        f"Expected real ETS mp3_segment on {part_name} {qs[0]['qid']}, got {mode!r}",
                    )
                    self.assertTrue(str(aud.get("mp3_url") or "").startswith("/api/audio/ets/"))
                    self.assertGreater(float(aud.get("end_sec") or 0), float(aud.get("start_sec") or 0))
                else:
                    self.assertEqual(mode, "ets_audio_missing")

                if part_name in {"Part 3", "Part 4"}:
                    script_lines = aud.get("script_lines") or []
                    self.assertGreater(len(script_lines), 0, f"Empty script_lines on {part_name} {qs[0]['qid']}")
                    for line in script_lines:
                        txt = str(line.get("text") or "")
                        for src_w, dst_w in loanword_norm:
                            txt = txt.replace(src_w, dst_w)
                        self.assertIsNone(
                            vi_leak_re.search(txt),
                            f"Vietnamese/answer leak in {part_name} {qs[0]['qid']}: {txt[:120]!r}",
                        )

    def test_json_pack_loading_grading_zero_leak_and_security(self) -> None:
        import json
        from toeic_web import analytics, audio_bank

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_plan = Path(tmpdir)
            packs_dir = tmp_plan / "packs"
            packs_dir.mkdir()

            sample_pack = {
                "schema_version": 1,
                "id": "ets2023_test01_sample",
                "title": "ETS 2023 — Test 01 Sample",
                "category": "Kho đề ETS 2023",
                "intro_md": "Sample JSON pack.",
                "sections": [
                    {
                        "title": "Part 2 — Question-Response",
                        "part_hint": "Part 2",
                        "questions": [
                            {
                                "local_num": 7,
                                "qid": "ETS23_T01_Q007",
                                "part": "Part 2",
                                "stem": "Where is the nearest post office?",
                                "options": {
                                    "A": "Right across from the bank.",
                                    "B": "Yes, I mailed it yesterday.",
                                    "C": "At three o'clock.",
                                },
                                "context_md": "",
                                "correct": "A",
                                "answer_text": "Right across from the bank.",
                                "dang_cau": "Câu hỏi Where",
                                "explanation_md": "- **Dịch nghĩa:** Bưu điện gần nhất ở đâu?\n- **Giải thích:** Đáp án (A) chỉ vị trí chính xác.",
                                "transcript_md": "",
                            }
                        ],
                    },
                    {
                        "title": "Part 5 — Incomplete Sentences",
                        "part_hint": "Part 5",
                        "questions": [
                            {
                                "local_num": 101,
                                "qid": "ETS23_T01_Q101",
                                "part": "Part 5",
                                "stem": "The team _____ the report before noon.",
                                "options": {
                                    "A": "submitting",
                                    "B": "submitted",
                                    "C": "submission",
                                    "D": "submits",
                                },
                                "context_md": "",
                                "correct": "B",
                                "answer_text": "submitted",
                                "dang_cau": "Thì quá khứ đơn",
                                "explanation_md": "- **Giải thích:** Cần động từ chia quá khứ đơn.",
                                "transcript_md": "",
                            }
                        ],
                    },
                ],
            }
            (packs_dir / "ets2023_test01_sample.json").write_text(
                json.dumps(sample_pack, ensure_ascii=False), encoding="utf-8"
            )
            # Symlink must be ignored and rejected
            outside = tmp_plan / "outside.json"
            outside.write_text(json.dumps(sample_pack), encoding="utf-8")
            (packs_dir / "evil_link.json").symlink_to(outside)

            listed = list_packs(tmp_plan)
            self.assertEqual([p["id"] for p in listed], ["ets2023_test01_sample"])
            self.assertEqual(listed[0]["question_count"], 2)
            self.assertEqual(listed[0]["answer_count"], 2)
            self.assertEqual(listed[0]["category"], "Kho đề ETS 2023")

            with self.assertRaises(FileNotFoundError):
                load_pack("evil_link", tmp_plan)

            loaded = load_pack("ets2023_test01_sample", tmp_plan)
            qs = _extract_questions(loaded)
            self.assertEqual(len(qs), 2)
            for q in qs:
                for forbidden in _FORBIDDEN_QUESTION_KEYS:
                    self.assertNotIn(forbidden, q)

            audio_bank.attach_audio_to_pack(loaded, tmp_plan)
            p2_q = loaded["sections"][0]["questions"][0]
            self.assertEqual(p2_q["audio"]["mode"], "ets_audio_missing")
            self.assertNotIn("segments", p2_q["audio"])

            graded = grade_pack(
                "ets2023_test01_sample",
                {"ETS23_T01_Q007": "A", "ETS23_T01_Q101": "C"},
                plan_dir=tmp_plan,
            )
            self.assertEqual(graded["correct_count"], 1)
            self.assertEqual(graded["wrong_count"], 1)
            self.assertAlmostEqual(float(graded["accuracy_pct"]), 50.0, places=1)

            cat = analytics.build_quick_drill_catalog(tmp_plan)
            self.assertEqual(cat["total_questions"], 2)
            self.assertEqual(cat["by_part"]["Part 2"]["total_questions"], 1)
            self.assertEqual(cat["by_part"]["Part 5"]["total_questions"], 1)

    def test_email_and_memo_headers_preserve_line_breaks(self) -> None:
        raw_email = (
            "To: rwiest@lupinecityhall.com\n"
            "From: dbryant@arcospartners.com\n"
            "Date: April 12\n"
            "Subject: RE: Site Survey\n"
            "Attachment: [Survey]"
        )
        html_out, _ = render_markdown(raw_email)
        self.assertEqual(
            html_out,
            "<p>To: rwiest@lupinecityhall.com<br>"
            "From: dbryant@arcospartners.com<br>"
            "Date: April 12<br>"
            "Subject: RE: Site Survey<br>"
            "Attachment: [Survey]</p>",
        )

        bold_email = (
            "**To:** amal.abboud@bunzifoundation.org\n"
            "**From:** maria@myemail.com\n"
            "**Subject:** Re: Project Coordinator"
        )
        bold_html, _ = render_markdown(bold_email)
        self.assertIn("<strong>To:</strong> amal.abboud@bunzifoundation.org<br>", bold_html)
        self.assertIn("<strong>From:</strong> maria@myemail.com<br>", bold_html)
        self.assertIn("<strong>Subject:</strong> Re: Project Coordinator", bold_html)

        inline_header = "> Subject: Application Attachment: Résumé"
        inline_html, _ = render_markdown(inline_header)
        self.assertIn("Subject: Application<br>Attachment: Résumé", inline_html)

        # Verify actual ETS pack email passage breaks To/From/Date/Subject/Attachment onto separate lines
        ets_pack = load_pack("ets2021_t01_reading", PLAN_DIR)
        rwiest_html = ""
        for sec in ets_pack["sections"]:
            for q in sec["questions"]:
                if "rwiest@lupinecityhall.com" in (q.get("context_html") or ""):
                    rwiest_html = q["context_html"]
                    break
            if rwiest_html:
                break
        self.assertIn(
            "To: rwiest@lupinecityhall.com<br>From: dbryant@arcospartners.com<br>"
            "Date: April 12<br>Subject: Site Survey<br>Attachment: [Survey]",
            rwiest_html,
        )

    def test_grade_pack_ignores_unanswered_questions(self) -> None:
        # Partial submit: 2 answered (1 correct, 1 wrong), 10 unanswered in week1 section 1
        partial = grade_pack(
            "week1",
            {"W1_D1_Q01": "B", "W1_D1_Q02": "D"},
            section_index=1,
            timings={"W1_D1_Q01": 15.0, "W1_D1_Q02": 25.0, "W1_D1_Q03": 99.0},
            plan_dir=PLAN_DIR,
        )
        self.assertEqual(partial["total"], 12)
        self.assertEqual(partial["answered"], 2)
        self.assertEqual(partial["unanswered_count"], 10)
        self.assertEqual(partial["correct_count"], 1)
        self.assertEqual(partial["wrong_count"], 1)
        self.assertAlmostEqual(float(partial["accuracy_pct"]), 50.0, places=1)
        # Unanswered item timing must be excluded
        self.assertAlmostEqual(float(partial["total_seconds"]), 40.0, places=1)
        self.assertAlmostEqual(float(partial["avg_seconds"]), 20.0, places=1)
        by_qid = {row["qid"]: row for row in partial["results"]}
        self.assertTrue(by_qid["W1_D1_Q01"]["is_answered"])
        self.assertTrue(by_qid["W1_D1_Q02"]["is_answered"])
        self.assertFalse(by_qid["W1_D1_Q03"]["is_answered"])
        self.assertIsNone(by_qid["W1_D1_Q03"]["seconds"])

        # Zero-answer submit: accuracy_pct is None and wrong_count is 0
        empty = grade_pack("week1", {}, section_index=1, plan_dir=PLAN_DIR)
        self.assertEqual(empty["total"], 12)
        self.assertEqual(empty["answered"], 0)
        self.assertEqual(empty["unanswered_count"], 12)
        self.assertEqual(empty["correct_count"], 0)
        self.assertEqual(empty["wrong_count"], 0)
        self.assertIsNone(empty["accuracy_pct"])
        self.assertEqual(empty["total_seconds"], 0.0)


if __name__ == "__main__":
    unittest.main()
