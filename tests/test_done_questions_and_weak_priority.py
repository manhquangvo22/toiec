"""Tests for Phase 1: done-question exclusion, canonical weak-topic priority, done list & retry drills.

Pure Python 3.12 standard library. Uses isolated temporary history/error/vocab files
so production study_history.json and error_log.json are never touched.
"""

from __future__ import annotations

import json
import shutil
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from toeic_web import analytics, backup, parser
from toeic_web.server import create_server

_REPO_ROOT = Path(__file__).resolve().parent.parent
_REAL_ERROR_LOG = parser.PLAN_DIR / "error_log.json"
_REAL_HISTORY_PATH = _REPO_ROOT / "toeic_web" / "study_history.json"
_REAL_VOCAB_PATH = _REPO_ROOT / "toeic_web" / "vocab_data.json"

_FORBIDDEN_DRILL_KEYS = frozenset(
    {
        "correct",
        "correct_answer",
        "answer_letter",
        "explanation",
        "explanation_html",
        "explanation_md",
        "dang_cau",
        "topic_key",
        "topic_label",
    }
)


def _wrong_letter(correct: str, part: str) -> str:
    choices = ("A", "B", "C") if part == "Part 2" else ("A", "B", "C", "D")
    for ch in choices:
        if ch != correct:
            return ch
    return "A"


class TestCanonicalTopicsAndPersistence(unittest.TestCase):
    """Unit tests for canonical topic classification, history backfill, and backup merge."""

    def test_canonical_topic_classifier_coverage_and_grouping(self) -> None:
        meta = analytics._collect_question_bank_meta(parser.PLAN_DIR)
        self.assertGreaterEqual(len(meta), 5000)

        general_cnt = sum(
            1
            for m in meta.values()
            if m["topic_key"].endswith("_general") or m["topic_key"] == "other"
        )
        specific_ratio = 1.0 - (general_cnt / len(meta))
        self.assertGreaterEqual(
            specific_ratio,
            0.98,
            f"Expected >= 98% specific topic coverage, got {specific_ratio:.4f}",
        )

        # Free-form custom markdown labels must collapse to the same canonical key as ETS labels
        self.assertEqual(
            analytics.classify_topic("Part 5", "Thì & Bị động")[0],
            analytics.classify_topic("Part 5", "Thì động từ & Thể chủ động/bị động")[0],
        )
        self.assertEqual(
            analytics.classify_topic("Part 2", "Câu hỏi đuôi (Tag Question)")[0],
            analytics.classify_topic("Part 2", "Câu hỏi đuôi (Part 2)")[0],
        )
        self.assertEqual(
            analytics.classify_topic(
                "Part 7",
                "Part 7 — Suy luận (Inference) loại hình doanh nghiệp từ danh mục hàng hóa.",
            )[0],
            analytics.classify_topic("Part 7", "Suy luận (Part 7)")[0],
        )
        self.assertEqual(
            analytics.classify_topic(
                "Part 7", "Đối chiếu liên đoạn (*Cross-Reference Doc 1 + Doc 2*)"
            )[0],
            analytics.classify_topic("Part 7", "Liên kết thông tin (Part 7)")[0],
        )

    def test_persistent_question_history_backfill_and_survives_200_session_cap(self) -> None:
        with tempfile.TemporaryDirectory(prefix="toeic_qh_cap_") as tmp:
            hist_path = Path(tmp) / "study_history.json"

            # 1. Legacy schema without question_history must backfill automatically on load
            legacy = {
                "version": 1,
                "pack_status": {},
                "sessions": [
                    {
                        "session_id": "ses_legacy_1",
                        "timestamp": "2026-12-01T10:00:00+00:00",
                        "session_type": "quick_drill",
                        "source_id": "quick_part5_2q",
                        "title": "Legacy",
                        "total": 2,
                        "answered": 1,
                        "correct_count": 0,
                        "wrong_count": 1,
                        "items": [
                            {
                                "qid": "LEGACY_Q1",
                                "source_pack": "week1",
                                "part": "Part 5",
                                "dang_cau": "Thì & Bị động",
                                "chosen": "A",
                                "correct": "B",
                                "is_correct": False,
                                "seconds": 15.0,
                            },
                            {
                                "qid": "LEGACY_UNANSWERED",
                                "source_pack": "week1",
                                "part": "Part 5",
                                "dang_cau": "Giới từ",
                                "chosen": "",
                                "correct": "C",
                                "is_correct": False,
                                "seconds": None,
                            },
                        ],
                    }
                ],
            }
            hist_path.write_text(json.dumps(legacy), encoding="utf-8")

            loaded = analytics.load_history(hist_path)
            qh = loaded["question_history"]
            self.assertIn("LEGACY_Q1", qh)
            self.assertNotIn("LEGACY_UNANSWERED", qh)
            self.assertEqual(qh["LEGACY_Q1"]["topic_key"], "p5_tense_verb")
            self.assertFalse(qh["LEGACY_Q1"]["last_is_correct"])
            self.assertTrue(qh["LEGACY_Q1"]["ever_wrong"])

            # 2. Recording 205 new sessions truncates sessions to 200 but NEVER drops LEGACY_Q1
            for i in range(205):
                analytics.record_session(
                    hist_path,
                    session_type="quick_drill",
                    source_id="quick_part5_1q",
                    title=f"Session {i}",
                    grade_result={
                        "total": 1,
                        "results": [
                            {
                                "qid": f"BULK_Q_{i:03d}",
                                "source_pack": "week1",
                                "part": "Part 5",
                                "dang_cau": "Giới từ",
                                "chosen": "A",
                                "correct": "A",
                                "is_correct": True,
                                "seconds": 10.0,
                            }
                        ],
                    },
                )

            final_data = analytics.load_history(hist_path)
            self.assertEqual(len(final_data["sessions"]), 200)
            self.assertEqual(len(final_data["question_history"]), 206)
            self.assertIn("LEGACY_Q1", final_data["question_history"])
            self.assertIn("BULK_Q_000", final_data["question_history"])
            self.assertIn("BULK_Q_204", final_data["question_history"])

    def test_backup_validate_and_idempotent_merge_with_legacy_compat(self) -> None:
        with tempfile.TemporaryDirectory(prefix="toeic_qh_backup_") as tmp:
            root = Path(tmp)
            dev_a_hist = root / "a_hist.json"
            dev_b_hist = root / "b_hist.json"
            err_path = root / "error_log.json"
            shutil.copy2(_REAL_ERROR_LOG, err_path)

            # Device A answered Q_SHARED wrong at T1 and Q_PRUNED earlier (already pruned from sessions)
            dev_a_hist.write_text(
                json.dumps(
                    {
                        "version": 1,
                        "pack_status": {},
                        "sessions": [
                            {
                                "session_id": "ses_a1",
                                "timestamp": "2026-12-20T08:00:00+00:00",
                                "session_type": "quick_drill",
                                "source_id": "quick_part5_1q",
                                "title": "A1",
                                "total": 1,
                                "answered": 1,
                                "items": [
                                    {
                                        "qid": "Q_SHARED",
                                        "source_pack": "week1",
                                        "part": "Part 5",
                                        "dang_cau": "Thì & Bị động",
                                        "chosen": "A",
                                        "correct": "B",
                                        "is_correct": False,
                                        "seconds": 20.0,
                                    }
                                ],
                            }
                        ],
                        "question_history": {
                            "Q_PRUNED": {
                                "qid": "Q_PRUNED",
                                "source_pack": "week2",
                                "part": "Part 5",
                                "dang_cau": "Giới từ",
                                "attempts": 1,
                                "correct_count": 1,
                                "wrong_count": 0,
                                "last_chosen": "C",
                                "correct": "C",
                                "last_is_correct": True,
                                "ever_wrong": False,
                                "first_done_at": "2026-10-01T08:00:00+00:00",
                                "last_done_at": "2026-10-01T08:00:00+00:00",
                                "last_seconds": 12.0,
                            },
                            "Q_SHARED": {
                                "qid": "Q_SHARED",
                                "source_pack": "week1",
                                "part": "Part 5",
                                "dang_cau": "Thì & Bị động",
                                "attempts": 1,
                                "correct_count": 0,
                                "wrong_count": 1,
                                "last_chosen": "A",
                                "correct": "B",
                                "last_is_correct": False,
                                "ever_wrong": True,
                                "first_done_at": "2026-12-20T08:00:00+00:00",
                                "last_done_at": "2026-12-20T08:00:00+00:00",
                                "last_seconds": 20.0,
                            },
                        },
                    }
                ),
                encoding="utf-8",
            )

            # Device B answered Q_SHARED right at T2 and Q_ONLY_B in a legacy bundle without question_history
            legacy_b_history = {
                "version": 1,
                "pack_status": {},
                "sessions": [
                    {
                        "session_id": "ses_b1",
                        "timestamp": "2026-12-21T09:00:00+00:00",
                        "session_type": "quick_drill",
                        "source_id": "quick_part5_2q",
                        "title": "B1",
                        "total": 2,
                        "answered": 2,
                        "items": [
                            {
                                "qid": "Q_SHARED",
                                "source_pack": "week1",
                                "part": "Part 5",
                                "dang_cau": "Thì & Bị động",
                                "chosen": "B",
                                "correct": "B",
                                "is_correct": True,
                                "seconds": 14.0,
                            },
                            {
                                "qid": "Q_ONLY_B",
                                "source_pack": "week1",
                                "part": "Part 5",
                                "dang_cau": "Liên từ",
                                "chosen": "D",
                                "correct": "A",
                                "is_correct": False,
                                "seconds": 19.0,
                            },
                        ],
                    }
                ],
            }
            legacy_bundle = {
                "bundle_version": backup.BUNDLE_VERSION,
                "app": "TOEIC Study",
                "exported_at": "2026-12-21T10:00:00+00:00",
                "checksums": {"study_history": backup._canonical_sha256(legacy_b_history)},
                "study_history": legacy_b_history,
            }

            # Merge legacy bundle into Device A
            res = backup.import_backup(
                legacy_bundle,
                history_path=dev_a_hist,
                error_log_path=err_path,
                mode="merge",
                dry_run=False,
            )
            self.assertTrue(res["applied"])
            self.assertEqual(res["resulting"]["done_questions"], 3)

            merged_a = analytics.load_history(dev_a_hist)
            qh = merged_a["question_history"]
            self.assertEqual(set(qh.keys()), {"Q_PRUNED", "Q_SHARED", "Q_ONLY_B"})
            self.assertEqual(qh["Q_SHARED"]["attempts"], 2)
            self.assertEqual(qh["Q_SHARED"]["correct_count"], 1)
            self.assertEqual(qh["Q_SHARED"]["wrong_count"], 1)
            self.assertTrue(qh["Q_SHARED"]["last_is_correct"])
            self.assertTrue(qh["Q_SHARED"]["ever_wrong"])
            self.assertEqual(qh["Q_SHARED"]["first_done_at"], "2026-12-20T08:00:00+00:00")
            self.assertEqual(qh["Q_SHARED"]["last_done_at"], "2026-12-21T09:00:00+00:00")

            # Export Device A -> merge into Device B -> re-merge into Device A => identical checksum (idempotent)
            bundle_a, _ = backup.export_backup(history_path=dev_a_hist, error_log_path=err_path)
            dev_b_hist.write_text(json.dumps(legacy_b_history), encoding="utf-8")
            backup.import_backup(
                bundle_a,
                history_path=dev_b_hist,
                error_log_path=err_path,
                mode="merge",
                dry_run=False,
            )
            bundle_b, _ = backup.export_backup(history_path=dev_b_hist, error_log_path=err_path)
            self.assertEqual(
                bundle_a["checksums"]["study_history"],
                bundle_b["checksums"]["study_history"],
            )


class TestDoneQuestionsAndWeakPriorityAPI(unittest.TestCase):
    """End-to-end HTTP API tests against an isolated server instance."""

    tmp_dir: tempfile.TemporaryDirectory[str]
    tmp_error_log: Path
    tmp_history: Path
    tmp_vocab: Path
    httpd: Any
    server_thread: threading.Thread
    base_url: str
    opener: urllib.request.OpenerDirector
    real_history_before: bytes | None
    real_error_before: bytes

    def setUp(self) -> None:
        self.real_error_before = _REAL_ERROR_LOG.read_bytes()
        self.real_history_before = (
            _REAL_HISTORY_PATH.read_bytes() if _REAL_HISTORY_PATH.is_file() else None
        )
        self.tmp_dir = tempfile.TemporaryDirectory(prefix="toeic_done_api_")
        self.tmp_error_log = Path(self.tmp_dir.name) / "error_log.json"
        self.tmp_history = Path(self.tmp_dir.name) / "study_history.json"
        self.tmp_vocab = Path(self.tmp_dir.name) / "vocab_data.json"
        shutil.copy2(_REAL_ERROR_LOG, self.tmp_error_log)

        self.httpd = create_server(
            host="127.0.0.1",
            port=0,
            plan_dir=parser.PLAN_DIR,
            error_log_path=self.tmp_error_log,
            history_path=self.tmp_history,
            vocab_path=self.tmp_vocab,
        )
        host, port = self.httpd.server_address[:2]
        self.base_url = f"http://{host}:{port}"
        self.server_thread = threading.Thread(
            target=self.httpd.serve_forever,
            kwargs={"poll_interval": 0.05},
            daemon=True,
        )
        self.server_thread.start()
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def tearDown(self) -> None:
        try:
            self.httpd.shutdown()
            self.httpd.server_close()
            self.server_thread.join(timeout=5.0)
        finally:
            self.tmp_dir.cleanup()

        self.assertEqual(_REAL_ERROR_LOG.read_bytes(), self.real_error_before)
        if self.real_history_before is not None:
            self.assertEqual(_REAL_HISTORY_PATH.read_bytes(), self.real_history_before)

    def _request(
        self,
        path: str,
        *,
        method: str = "GET",
        json_body: dict[str, Any] | None = None,
    ) -> tuple[int, dict[str, Any] | None]:
        data: bytes | None = None
        headers: dict[str, str] = {}
        if json_body is not None:
            data = json.dumps(json_body, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json; charset=utf-8"
        req = urllib.request.Request(
            f"{self.base_url}{path}", data=data, headers=headers, method=method
        )
        try:
            with self.opener.open(req, timeout=20.0) as resp:
                raw = resp.read()
                return resp.status, (json.loads(raw.decode("utf-8")) if raw else None)
        except urllib.error.HTTPError as exc:
            raw = exc.read()
            exc.close()
            return exc.code, (json.loads(raw.decode("utf-8")) if raw else None)

    def test_done_exclusion_and_weak_topic_unseen_priority(self) -> None:
        bank_meta = analytics._collect_question_bank_meta(parser.PLAN_DIR)
        ex_w1, ans_w1 = parser._load_pack_source("week1", parser.PLAN_DIR)
        self.assertIsNotNone(ans_w1)

        # Pick 2 questions of p5_tense_verb (wrong), 1 of p5_preposition (wrong), 2 of p5_word_form (correct)
        tense_qs = [
            q for q in ex_w1.questions if bank_meta[q.qid]["topic_key"] == "p5_tense_verb"
        ][:2]
        prep_qs = [
            q for q in ex_w1.questions if bank_meta[q.qid]["topic_key"] == "p5_preposition"
        ][:1]
        wf_qs = [
            q for q in ex_w1.questions if bank_meta[q.qid]["topic_key"] == "p5_word_form"
        ][:2]
        self.assertGreaterEqual(len(tense_qs), 2)
        self.assertGreaterEqual(len(prep_qs), 1)
        self.assertGreaterEqual(len(wf_qs), 2)

        answers: dict[str, str] = {}
        for q in tense_qs + prep_qs:
            corr = ans_w1.details[q.qid].letter
            answers[q.qid] = _wrong_letter(corr, q.part)
        for q in wf_qs:
            answers[q.qid] = ans_w1.details[q.qid].letter

        done_pack_qids = set(answers.keys())
        st_g, graded = self._request(
            "/api/packs/week1/grade",
            method="POST",
            json_body={"answers": answers, "timings": {qid: 18 for qid in answers}},
        )
        self.assertEqual(st_g, 200, graded)
        self.assertEqual(graded["wrong_count"], 3)
        self.assertEqual(graded["correct_count"], 2)

        # Verify catalog reflects done/unseen/wrong counts and weak topics
        st_cat, cat = self._request("/api/quick-drill/catalog")
        self.assertEqual(st_cat, 200, cat)
        p5_cat = cat["by_part"]["Part 5"]
        self.assertEqual(p5_cat["done_questions"], 5)
        self.assertEqual(p5_cat["wrong_questions"], 3)
        self.assertEqual(p5_cat["unseen_questions"], p5_cat["total_questions"] - 5)
        self.assertEqual(cat["history_done_questions"], 5)
        self.assertEqual(cat["history_wrong_questions"], 3)
        self.assertIn("p5_tense_verb", {t["topic_key"] for t in p5_cat["weak_topics"]})
        self.assertIn("p5_preposition", {t["topic_key"] for t in p5_cat["weak_topics"]})

        # Next Part 5 drill (WITHOUT exclude_qids): must exclude ALL 5 done questions (wrong & correct)
        # AND pick fresh unseen questions matching BOTH weak topics (p5_tense_verb & p5_preposition)
        st_d1, drill1 = self._request(
            "/api/quick-drill",
            method="POST",
            json_body={"mode": "part", "part": "Part 5", "count": 10, "seed": 42},
        )
        self.assertEqual(st_d1, 200, drill1)
        self.assertFalse(drill1["pool_reset"])
        self.assertTrue(drill1["exclude_done"])
        self.assertEqual(drill1["done_excluded_count"], 5)
        self.assertEqual(drill1["question_count"], 10)

        drill1_qids = {q["qid"] for q in drill1["questions"]}
        self.assertEqual(
            drill1_qids & done_pack_qids,
            set(),
            "Previously answered questions (wrong OR correct) must never repeat in normal drills",
        )

        # Verify zero leakage of answers or internal topic fields on returned questions
        for q in drill1["questions"]:
            for forbidden in _FORBIDDEN_DRILL_KEYS:
                self.assertNotIn(forbidden, q)

        # Verify prioritized weak topics drove fresh unseen selection proportionally across BOTH weak topics
        drill1_topics = [bank_meta[q["qid"]]["topic_key"] for q in drill1["questions"]]
        tense_hits = drill1_topics.count("p5_tense_verb")
        prep_hits = drill1_topics.count("p5_preposition")
        self.assertGreaterEqual(tense_hits, 3, f"Expected >=3 unseen p5_tense_verb, got {drill1_topics}")
        self.assertGreaterEqual(prep_hits, 1, f"Expected >=1 unseen p5_preposition, got {drill1_topics}")
        self.assertGreaterEqual(tense_hits, prep_hits)

        prio_keys = {t["topic_key"] for t in drill1["prioritized_weak_topics"]}
        self.assertIn("p5_tense_verb", prio_keys)
        self.assertIn("p5_preposition", prio_keys)
        self.assertIn("Ưu tiên câu mới", drill1["selection_reason"])

        # Multi-part weakness mode also excludes done questions and has zero leakage
        st_w, drill_w = self._request(
            "/api/quick-drill",
            method="POST",
            json_body={"duration_minutes": 5, "mode": "weakness", "seed": 9},
        )
        self.assertEqual(st_w, 200, drill_w)
        drill_w_qids = {q["qid"] for q in drill_w["questions"]}
        self.assertEqual(drill_w_qids & done_pack_qids, set())

        # Validation: non-boolean exclude_done -> 400
        st_bad, _ = self._request(
            "/api/quick-drill",
            method="POST",
            json_body={"mode": "part", "part": "Part 5", "count": 5, "exclude_done": "yes"},
        )
        self.assertEqual(st_bad, 400)

    def test_done_questions_list_retry_drill_part3_audio_and_status_transition(self) -> None:
        # Empty state returns empty items on GET and 400 on POST /drill
        st_empty, empty_data = self._request("/api/done-questions")
        self.assertEqual(st_empty, 200, empty_data)
        self.assertEqual(empty_data["summary"]["total_done"], 0)
        self.assertEqual(empty_data["items"], [])

        st_head, _ = self._request("/api/done-questions", method="HEAD")
        self.assertEqual(st_head, 200)

        st_empty_drill, _ = self._request(
            "/api/done-questions/drill",
            method="POST",
            json_body={"status": "wrong"},
        )
        self.assertEqual(st_empty_drill, 400)

        # Pick 1 Part 2 Q (correct), 1 mid-triplet Part 3 Q (wrong — tests member ETS MP3 lookup!),
        # 1 Part 5 Q (wrong), and 1 Part 7 passage Q (wrong)
        ex_l, ans_l = parser._load_pack_source("ets2023_t01_listening", parser.PLAN_DIR)
        ex_r, ans_r = parser._load_pack_source("ets2023_t01_reading", parser.PLAN_DIR)
        p2_q = next(q for q in ex_l.questions if q.part == "Part 2")
        p3_qs = [q for q in ex_l.questions if q.part == "Part 3"]
        p3_mid_q = p3_qs[1]  # 2nd question of the first triplet (e.g. Q33, NOT Q32!)
        p5_q = next(q for q in ex_r.questions if q.part == "Part 5")
        p7_q = next(q for q in ex_r.questions if q.part == "Part 7" and q.context)

        items = [
            {"qid": p2_q.qid, "source_pack": "ets2023_t01_listening"},
            {"qid": p3_mid_q.qid, "source_pack": "ets2023_t01_listening"},
            {"qid": p5_q.qid, "source_pack": "ets2023_t01_reading"},
            {"qid": p7_q.qid, "source_pack": "ets2023_t01_reading"},
        ]
        answers = {
            p2_q.qid: ans_l.details[p2_q.qid].letter,  # correct
            p3_mid_q.qid: _wrong_letter(ans_l.details[p3_mid_q.qid].letter, "Part 3"),  # wrong
            p5_q.qid: _wrong_letter(ans_r.details[p5_q.qid].letter, "Part 5"),  # wrong
            p7_q.qid: _wrong_letter(ans_r.details[p7_q.qid].letter, "Part 7"),  # wrong
        }
        st_g, graded = self._request(
            "/api/quick-drill/grade",
            method="POST",
            json_body={
                "items": items,
                "answers": answers,
                "timings": {qid: 15 for qid in answers},
                "title": "Seed Mixed Session",
                "duration_minutes": 5,
                "mode": "balanced",
            },
        )
        self.assertEqual(st_g, 200, graded)

        # 1. GET /api/done-questions filters
        st_all, d_all = self._request("/api/done-questions?status=all")
        self.assertEqual(st_all, 200, d_all)
        self.assertEqual(d_all["summary"]["total_done"], 4)
        self.assertEqual(d_all["summary"]["current_wrong"], 3)
        self.assertEqual(d_all["summary"]["ever_wrong"], 3)
        self.assertEqual(d_all["summary"]["current_correct"], 1)
        self.assertEqual(d_all["total_matched"], 4)

        st_wrong, d_wrong = self._request("/api/done-questions?status=wrong")
        self.assertEqual(st_wrong, 200)
        self.assertEqual(
            {it["qid"] for it in d_wrong["items"]},
            {p3_mid_q.qid, p5_q.qid, p7_q.qid},
        )

        st_ok, d_ok = self._request("/api/done-questions?status=correct")
        self.assertEqual(st_ok, 200)
        self.assertEqual([it["qid"] for it in d_ok["items"]], [p2_q.qid])

        st_p5, d_p5 = self._request("/api/done-questions?part=Part%205")
        self.assertEqual(st_p5, 200)
        self.assertEqual([it["qid"] for it in d_p5["items"]], [p5_q.qid])

        st_q, d_q = self._request(f"/api/done-questions?q={p7_q.qid}")
        self.assertEqual(st_q, 200)
        self.assertEqual([it["qid"] for it in d_q["items"]], [p7_q.qid])

        # 2. POST /api/done-questions/drill for status="correct" (user can redo correct questions too!)
        st_ok_dr, ok_drill = self._request(
            "/api/done-questions/drill",
            method="POST",
            json_body={"status": "correct", "count": 5},
        )
        self.assertEqual(st_ok_dr, 200, ok_drill)
        self.assertEqual(ok_drill["mode"], "done_review")
        self.assertEqual([q["qid"] for q in ok_drill["questions"]], [p2_q.qid])

        # 3. POST /api/done-questions/drill with custom qids: mid-triplet Part 3 + Part 7 passage
        st_cust, cust_drill = self._request(
            "/api/done-questions/drill",
            method="POST",
            json_body={"qids": [p3_mid_q.qid, p7_q.qid]},
        )
        self.assertEqual(st_cust, 200, cust_drill)
        self.assertEqual(cust_drill["mode"], "done_review")
        self.assertEqual(cust_drill["question_count"], 2)

        by_qid_dr = {q["qid"]: q for q in cust_drill["questions"]}
        # Zero answer/topic leakage
        for q in cust_drill["questions"]:
            for forbidden in _FORBIDDEN_DRILL_KEYS:
                self.assertNotIn(forbidden, q)
        # Part 7 keeps its passage context_html
        self.assertTrue(str(by_qid_dr[p7_q.qid].get("context_html") or "").strip())
        # Mid-triplet Part 3 Q still receives original ETS MP3 audio if MP3 exists locally
        has_local_mp3 = (parser.PLAN_DIR / "ets_audio" / "ets2023_t01.mp3").is_file()
        if has_local_mp3:
            self.assertEqual(by_qid_dr[p3_mid_q.qid]["audio"]["mode"], "mp3_segment")
            self.assertIn("full_audio", cust_drill)
            self.assertEqual(cust_drill["full_audio"]["mode"], "mp3_continuous")

        # 4. Grade the retry drill fixing p5_q -> moves from wrong to correct, keeps ever_wrong=True
        st_retry_dr, retry_p5 = self._request(
            "/api/done-questions/drill",
            method="POST",
            json_body={"status": "wrong", "part": "Part 5", "count": 5},
        )
        self.assertEqual(st_retry_dr, 200, retry_p5)
        self.assertEqual([q["qid"] for q in retry_p5["questions"]], [p5_q.qid])

        st_fix, fixed = self._request(
            "/api/quick-drill/grade",
            method="POST",
            json_body={
                "items": [{"qid": p5_q.qid, "source_pack": "ets2023_t01_reading"}],
                "answers": {p5_q.qid: ans_r.details[p5_q.qid].letter},
                "timings": {p5_q.qid: 12},
                "title": retry_p5["title"],
                "duration_minutes": retry_p5["duration_minutes"],
                "mode": "done_review",
                "part": "Part 5",
            },
        )
        self.assertEqual(st_fix, 200, fixed)
        self.assertEqual(fixed["correct_count"], 1)

        st_after_wrong, after_wrong = self._request("/api/done-questions?status=wrong")
        self.assertEqual(st_after_wrong, 200)
        self.assertNotIn(p5_q.qid, {it["qid"] for it in after_wrong["items"]})
        self.assertEqual(after_wrong["summary"]["current_wrong"], 2)
        self.assertEqual(after_wrong["summary"]["current_correct"], 2)
        self.assertEqual(after_wrong["summary"]["ever_wrong"], 3)

        st_after_ew, after_ew = self._request("/api/done-questions?status=ever_wrong")
        self.assertEqual(st_after_ew, 200)
        p5_entry = next(it for it in after_ew["items"] if it["qid"] == p5_q.qid)
        self.assertTrue(p5_entry["last_is_correct"])
        self.assertTrue(p5_entry["ever_wrong"])
        self.assertEqual(p5_entry["attempts"], 2)
        self.assertEqual(p5_entry["correct_count"], 1)
        self.assertEqual(p5_entry["wrong_count"], 1)

        # 5. Strict 400 validation checks
        bad_gets = [
            "/api/done-questions?status=unknown",
            "/api/done-questions?part=Part%209",
            "/api/done-questions?sort=bogus",
            "/api/done-questions?limit=0",
            "/api/done-questions?limit=abc",
            "/api/done-questions?offset=-1",
        ]
        for url in bad_gets:
            with self.subTest(bad_get=url):
                st, _ = self._request(url)
                self.assertEqual(st, 400)

        bad_posts = [
            {"status": "bogus"},
            {"status": "wrong", "part": "Part 9"},
            {"status": "wrong", "count": True},
            {"status": "wrong", "count": 0},
            {"status": "wrong", "count": 101},
            {"status": "wrong", "order": "invalid"},
            {"qids": []},
            {"qids": ["NON_EXISTENT_QID"]},
        ]
        for payload in bad_posts:
            with self.subTest(bad_post=payload):
                st, _ = self._request("/api/done-questions/drill", method="POST", json_body=payload)
                self.assertEqual(st, 400)

    def test_frontend_done_questions_ui_and_weak_topic_contracts(self) -> None:
        index_html = (_REPO_ROOT / "toeic_web" / "static" / "index.html").read_text(encoding="utf-8")
        app_js = (_REPO_ROOT / "toeic_web" / "static" / "app.js").read_text(encoding="utf-8")
        style_css = (_REPO_ROOT / "toeic_web" / "static" / "style.css").read_text(encoding="utf-8")

        for dom_id in (
            'id="tab-done"',
            'id="tab-done-badge"',
            'id="view-done"',
            'id="btn-home-open-done"',
            'id="home-weak-topics-strip"',
            'id="analytics-weak-topics-strip"',
            'id="done-summary-cards"',
            'id="done-weak-topics-list"',
            'id="done-status-tabs"',
            'id="done-part-filter"',
            'id="done-topic-filter"',
            'id="done-sort-select"',
            'id="done-search-input"',
            'id="btn-done-retry-wrong"',
            'id="btn-done-retry-filtered"',
            'id="btn-done-retry-selected"',
            'id="done-questions-list"',
        ):
            self.assertIn(dom_id, index_html)

        for js_symbol in (
            "/api/done-questions",
            "/api/done-questions/drill",
            "loadDoneQuestions",
            "renderDoneQuestionsView",
            "startDoneDrill",
            "renderWeakTopicsStrip",
            "updateDoneTabBadge",
            "prioritized_weak_topics",
            "done_review",
        ):
            self.assertIn(js_symbol, app_js)

        for css_sel in (
            ".nav-tab-count",
            ".weak-topics-strip",
            ".done-weak-topic-row",
            ".done-item-card",
            ".done-retry-bar",
            ".passage-blank-marker.is-inactive-blank",
            ".passage-box.has-partial-blanks .passage-blank-marker.is-active-blank",
        ):
            self.assertIn(css_sel, style_css)

    def test_part6_preserves_original_local_num_in_done_drill_quick_drill_and_grade(self) -> None:
        # Grade a single Part 6 blank (ETS23_T04_Q132, local_num=132) wrong so it enters Done Questions
        ex_r, ans_r = parser._load_pack_source("ets2023_t04_reading", parser.PLAN_DIR)
        p6_q132 = next(q for q in ex_r.questions if q.qid == "ETS23_T04_Q132")
        self.assertEqual(p6_q132.local_num, 132)

        st_seed, _ = self._request(
            "/api/quick-drill/grade",
            method="POST",
            json_body={
                "items": [{"qid": "ETS23_T04_Q132", "source_pack": "ets2023_t04_reading"}],
                "answers": {
                    "ETS23_T04_Q132": _wrong_letter(
                        ans_r.details["ETS23_T04_Q132"].letter, "Part 6"
                    )
                },
                "timings": {"ETS23_T04_Q132": 13},
                "title": "Seed Part 6",
                "duration_minutes": 5,
                "mode": "part",
                "part": "Part 6",
            },
        )
        self.assertEqual(st_seed, 200)

        # 1. Done-questions retry drill for ETS23_T04_Q132 must keep local_num == 132 (NOT 1!)
        st_dr, dr = self._request(
            "/api/done-questions/drill",
            method="POST",
            json_body={"qids": ["ETS23_T04_Q132"]},
        )
        self.assertEqual(st_dr, 200, dr)
        self.assertEqual(dr["question_count"], 1)
        q_out = dr["questions"][0]
        self.assertEqual(q_out["qid"], "ETS23_T04_Q132")
        self.assertEqual(q_out["global_num"], 1)
        self.assertEqual(q_out["local_num"], 132)

        # 2. Grading that retry drill also preserves local_num == 132 on the result row
        st_gr, gr = self._request(
            "/api/quick-drill/grade",
            method="POST",
            json_body={
                "items": [{"qid": "ETS23_T04_Q132", "source_pack": "ets2023_t04_reading"}],
                "answers": {"ETS23_T04_Q132": ans_r.details["ETS23_T04_Q132"].letter},
                "timings": {"ETS23_T04_Q132": 10},
                "title": dr["title"],
                "duration_minutes": dr["duration_minutes"],
                "mode": "done_review",
                "part": "Part 6",
            },
        )
        self.assertEqual(st_gr, 200, gr)
        self.assertEqual(gr["results"][0]["local_num"], 132)
        self.assertEqual(gr["results"][0]["global_num"], 1)

        # 3. Quick Drill Part 6 preserves each question's original blank number (local_num matches QID/pack)
        st_qd, qd = self._request(
            "/api/quick-drill",
            method="POST",
            json_body={"mode": "part", "part": "Part 6", "count": 1, "unit": "groups", "seed": 5},
        )
        self.assertEqual(st_qd, 200, qd)
        self.assertGreaterEqual(len(qd["questions"]), 4)
        src_pack = qd["questions"][0]["source_pack"]
        src_ex, _ = parser._load_pack_source(src_pack, parser.PLAN_DIR)
        orig_local = {q.qid: q.local_num for q in src_ex.questions}
        for idx, q in enumerate(qd["questions"], start=1):
            self.assertEqual(q["global_num"], idx)
            self.assertEqual(q["local_num"], orig_local[q["qid"]])


if __name__ == "__main__":
    unittest.main()
