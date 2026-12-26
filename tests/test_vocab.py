"""Unit & integration tests for toeic_web.vocab (6 study modes, 6-level SRS,
CSV/JSON/text import/export, built-in TOEIC roadmap corpus, concurrency, and
auto-add/auto-extract while practicing TOEIC).

Pure Python 3.12 stdlib; uses TemporaryDirectory so production vocab_data.json
is never mutated.
"""

from __future__ import annotations

import datetime as dt
import json
import tempfile
import threading
import unittest
from pathlib import Path

from toeic_web import vocab
from toeic_web.parser import PLAN_DIR


class TestVocabEngine(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory(prefix="toeic_vocab_test_")
        self.vocab_path = Path(self.tmp_dir.name) / "vocab_data.json"

    def tearDown(self) -> None:
        self.tmp_dir.cleanup()

    def test_set_and_word_crud_and_dedup(self) -> None:
        created = vocab.create_set(
            title="Bộ test 1",
            description="Mô tả",
            emoji="📝",
            vocab_path=self.vocab_path,
        )
        sid = created["id"]
        self.assertEqual(created["total_words"], 0)

        w1 = vocab.add_word(
            set_id=sid,
            word="wrap up",
            meaning="hoàn thành, kết thúc",
            phonetic="/ræp ʌp/",
            pos="phrasal verb",
            example="Let's wrap up this meeting before lunch.",
            vocab_path=self.vocab_path,
        )
        self.assertEqual(w1["status"], "added")
        wid = w1["word"]["id"]

        # Duplicate with different casing/whitespace merges cleanly
        w1_dup = vocab.add_word(
            set_id=sid,
            word="  WRAP   UP ",
            meaning="kết thúc",
            note="Ghi chú mới",
            pos="phrasal verb",
            vocab_path=self.vocab_path,
        )
        self.assertEqual(w1_dup["status"], "duplicate_merged")
        self.assertEqual(w1_dup["word"]["id"], wid)
        self.assertEqual(w1_dup["word"]["note"], "Ghi chú mới")

        updated = vocab.update_word(wid, {"mastered": True, "srs_level": 3}, vocab_path=self.vocab_path)
        self.assertTrue(updated["mastered"])
        self.assertEqual(updated["srs_level"], 3)

        ov = vocab.get_overview(self.vocab_path)
        self.assertEqual(ov["stats"]["total_sets"], 1)
        self.assertEqual(ov["stats"]["total_words"], 1)
        self.assertEqual(ov["stats"]["mastered_words"], 1)
        self.assertNotIn("coins", ov["profile"])

        deleted_w = vocab.delete_word(wid, vocab_path=self.vocab_path)
        self.assertEqual(deleted_w["deleted_word_id"], wid)
        deleted_s = vocab.delete_set(sid, vocab_path=self.vocab_path)
        self.assertEqual(deleted_s["deleted_set_id"], sid)

    def test_import_export_csv_text_json(self) -> None:
        csv_content = (
            "Từ vựng,Phiên âm,Nghĩa,Loại từ,Ví dụ,Ghi chú\n"
            "wrap up,/ræp ʌp/,\"hoàn thành, kết thúc\",phrasal verb,Let's wrap up this meeting.,\n"
            "unforeseen,/ˌʌn.fɔːˈsiːn/,không lường trước được,adjective,Due to unforeseen circumstances.,\n"
            "drastically,/ˈdræs.tɪ.kəl.i/,một cách triệt để,adverb,Costs dropped drastically.,\n"
            "souvenir,/ˌsuːvəˈnɪə(r)/,quà lưu niệm,noun,She bought a souvenir.,\n"
        )
        res = vocab.import_vocab(
            fmt="csv",
            content=csv_content,
            new_set_title="CSV Import",
            vocab_path=self.vocab_path,
        )
        self.assertEqual(res["added"], 4)
        sid = res["set"]["id"]

        # Quick text import into same set (1 duplicate + 1 new)
        res_txt = vocab.import_vocab(
            fmt="text",
            content="wrap up - kết thúc\nallocate - phân bổ\n",
            set_id=sid,
            vocab_path=self.vocab_path,
        )
        self.assertEqual(res_txt["added"], 1)
        self.assertEqual(res_txt["merged_duplicates"], 1)

        csv_bytes, ctype_csv, fname_csv = vocab.export_vocab(fmt="csv", set_id=sid, vocab_path=self.vocab_path)
        self.assertIn("text/csv", ctype_csv)
        self.assertTrue(fname_csv.endswith(".csv"))
        csv_text = csv_bytes.decode("utf-8-sig")
        self.assertIn("wrap up", csv_text)
        self.assertIn("allocate", csv_text)

        json_bytes, ctype_json, _ = vocab.export_vocab(fmt="json", set_id=sid, vocab_path=self.vocab_path)
        self.assertIn("application/json", ctype_json)
        exported = json.loads(json_bytes.decode("utf-8"))
        self.assertEqual(exported["total"], 5)

    def test_six_modes_and_srs_transitions(self) -> None:
        base_now = dt.datetime(2026, 12, 25, 10, 0, tzinfo=dt.timezone.utc)
        res = vocab.import_vocab(
            fmt="items",
            new_set_title="Practice Deck",
            items=[
                {"word": "expedite", "meaning": "đẩy nhanh tiến độ", "pos": "verb", "example": "We need to expedite the shipment."},
                {"word": "backorder", "meaning": "tạm hết hàng chờ nhập", "pos": "noun", "example": "The scanner is currently on backorder."},
                {"word": "invoice", "meaning": "hóa đơn", "pos": "noun", "example": "Please check the invoice carefully."},
                {"word": "eligible", "meaning": "đủ điều kiện", "pos": "adjective", "example": "Staff are eligible for benefits."},
                {"word": "mandatory", "meaning": "bắt buộc", "pos": "adjective", "example": "Orientation is mandatory for interns."},
            ],
            vocab_path=self.vocab_path,
            now=base_now,
        )
        sid = res["set"]["id"]

        # Verify all 6 modes + SRS generate valid sessions
        for mode, extra in [
            ("flashcard", {}),
            ("quiz", {"quiz_submode": "en_to_vi"}),
            ("quiz", {"quiz_submode": "context"}),
            ("quiz", {"quiz_submode": "vi_to_en"}),
            ("matching", {}),
            ("typing", {}),
            ("dictation", {}),
            ("special", {"special_submode": "mixed"}),
            ("special", {"special_submode": "meteor"}),
            ("srs", {}),
        ]:
            sess = vocab.start_session(
                mode=mode,
                set_id=sid,
                status_filter="all",
                count=5,
                seed=42,
                vocab_path=self.vocab_path,
                now=base_now,
                **extra,
            )
            self.assertEqual(sess["total"], 5, f"Mode {mode} {extra}")
            if mode == "quiz":
                for c in sess["cards"]:
                    self.assertEqual(len(c["options"]), 4)
                    self.assertEqual(sum(1 for o in c["options"] if o["is_correct"]), 1)

        # Submit SRS session: 1st word correct Lv0->Lv1 (due +1d), 2nd word wrong Lv0->Lv0 (due now)
        sess = vocab.start_session(
            mode="srs",
            set_id=sid,
            count=2,
            order="original",
            vocab_path=self.vocab_path,
            now=base_now,
        )
        w_ok = sess["cards"][0]["word_id"]
        w_bad = sess["cards"][1]["word_id"]
        submitted = vocab.submit_session(
            mode="srs",
            set_id=sid,
            duration_seconds=25,
            results=[
                {"word_id": w_ok, "is_correct": True},
                {"word_id": w_bad, "is_correct": False},
            ],
            vocab_path=self.vocab_path,
            now=base_now,
        )
        self.assertEqual(submitted["session"]["correct_count"], 1)
        self.assertEqual(submitted["session"]["wrong_count"], 1)
        self.assertEqual(submitted["profile"]["streak_days"], 1)

        by_id = {it["word_id"]: it for it in submitted["items"]}
        self.assertEqual((by_id[w_ok]["prev_level"], by_id[w_ok]["new_level"]), (0, 1))
        self.assertEqual(by_id[w_ok]["due_at"], "2026-12-26T10:00:00Z")
        self.assertEqual((by_id[w_bad]["prev_level"], by_id[w_bad]["new_level"]), (0, 0))

        # Advance w_ok to Lv3 -> becomes due in 7d and SRS card locks dictation & hints_disabled
        vocab.update_word(w_ok, {"srs_level": 3}, vocab_path=self.vocab_path, now=base_now)
        srs_lv3 = vocab.start_session(
            mode="srs",
            word_ids=[w_ok],
            vocab_path=self.vocab_path,
            now=base_now + dt.timedelta(days=8),
        )
        self.assertEqual(srs_lv3["cards"][0]["exercise_type"], "dictation")
        self.assertTrue(srs_lv3["cards"][0]["hints_disabled"])

    def test_auto_add_quick_add_and_auto_extract_from_graded(self) -> None:
        # 1. Quick-add while practicing creates auto_practice set automatically and enriches from roadmap
        res_q = vocab.quick_add_word(
            word="reach a final decision",
            example="The board will reach a final decision tomorrow.",
            vocab_path=self.vocab_path,
            plan_dir=PLAN_DIR,
        )
        self.assertEqual(res_q["status"], "added")
        self.assertEqual(res_q["word"]["set_id"], vocab.AUTO_PRACTICE_SET_ID)
        self.assertIn("quyết định", res_q["word"]["meaning"].lower())
        self.assertFalse(res_q["word"]["mastered"])

        # 2. Auto-extract from graded wrong TOEIC items
        graded_items = [
            {
                "qid": "P2_V1_Q03",
                "is_correct": False,
                "correct": "A",
                "stem_html": "<p>The X40 scanner is currently on ______ until May 12.</p>",
                "explanation_html": (
                    "<p><strong>Cụm Collocation trọng tâm:</strong> <strong>be on backorder</strong> "
                    "(<em>tạm hết hàng chờ nhập</em>)</p>"
                    "<ul><li><strong>(A) backorder (ĐÚNG):</strong> trạng thái tạm hết hàng chờ nhập</li></ul>"
                ),
            },
            {
                "qid": "W1_D1_Q01",
                "is_correct": True,
                "correct": "B",
                "stem_html": "<p>Correct item should be skipped.</p>",
                "explanation_html": "<p>Cụm Collocation trọng tâm: ignore me (bỏ qua)</p>",
            },
        ]
        extracted = vocab.auto_extract_from_graded(
            items=graded_items,
            auto_save=True,
            include_correct=False,
            vocab_path=self.vocab_path,
            plan_dir=PLAN_DIR,
        )
        self.assertTrue(extracted["auto_saved"])
        added_words = [w["word"].lower() for w in extracted["added"]]
        self.assertIn("be on backorder", added_words)
        self.assertNotIn("ignore me", added_words)

        # Second call skips already-saved words
        extracted_again = vocab.auto_extract_from_graded(
            items=graded_items,
            auto_save=True,
            vocab_path=self.vocab_path,
            plan_dir=PLAN_DIR,
        )
        self.assertEqual(extracted_again["added"], [])
        self.assertGreaterEqual(len(extracted_again["skipped_existing"]), 1)

    def test_corrupt_json_recovery_and_roadmap_adoption(self) -> None:
        self.vocab_path.write_text("{corrupt json!!!", encoding="utf-8")
        ov = vocab.get_overview(self.vocab_path)
        self.assertTrue(ov.get("recovered_from_corrupt"))
        self.assertEqual(ov["stats"]["total_words"], 0)
        backups = list(self.vocab_path.parent.glob("vocab_data.corrupt.*.json"))
        self.assertEqual(len(backups), 1)

        roadmaps = vocab.list_roadmap_sets(PLAN_DIR)
        self.assertGreaterEqual(len(roadmaps), 3)
        adopted = vocab.adopt_roadmap_set(
            roadmaps[0]["id"],
            plan_dir=PLAN_DIR,
            vocab_path=self.vocab_path,
        )
        self.assertGreater(adopted["added"], 50)

    def test_concurrent_writes_thread_safety(self) -> None:
        sid = vocab.create_set(title="Concurrent", vocab_path=self.vocab_path)["id"]
        errors: list[Exception] = []

        def worker(idx: int) -> None:
            try:
                vocab.add_word(
                    set_id=sid,
                    word=f"term_{idx}",
                    meaning=f"nghĩa {idx}",
                    vocab_path=self.vocab_path,
                )
            except Exception as exc:  # pragma: no cover
                errors.append(exc)

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(12)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        self.assertEqual(errors, [])
        listed = vocab.list_words(set_id=sid, vocab_path=self.vocab_path)
        self.assertEqual(listed["total"], 12)


if __name__ == "__main__":
    unittest.main()
