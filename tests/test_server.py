"""End-to-end HTTP API, security, and DOM contract tests for toeic_web.server.

Pure Python 3.12 standard library (zero external dependencies).
Copies toeic_plan/error_log.json into a TemporaryDirectory so production data
is never mutated.
"""

from __future__ import annotations

import http.client
import json
import re
import shutil
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

from toeic_web.parser import PLAN_DIR
from toeic_web.server import create_server

_REPO_ROOT = Path(__file__).resolve().parent.parent
_STATIC_DIR = _REPO_ROOT / "toeic_web" / "static"
_REAL_ERROR_LOG = PLAN_DIR / "error_log.json"
_REAL_HISTORY_PATH = _REPO_ROOT / "toeic_web" / "study_history.json"
_REAL_VOCAB_PATH = _REPO_ROOT / "toeic_web" / "vocab_data.json"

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

# Matches JS comments OR JS string literals so comments can be stripped without
# altering strings that contain '//' or '/*'.
_JS_COMMENT_OR_STRING_RE = re.compile(
    r"""
    (?P<str>
        "(?:\\.|[^"\\])*"
        | '(?:\\.|[^'\\])*'
        | `(?:\\.|[^`\\])*`
    )
    | (?P<comment>
        //[^\n]*
        | /\*[\s\S]*?\*/
    )
    """,
    re.VERBOSE,
)

_GET_ELEMENT_BY_ID_RE = re.compile(
    r"""\bgetElementById\s*\(\s*(["'])([^"'\\]+)\1\s*\)"""
)


class _HtmlIdCollector(HTMLParser):
    """Collect every HTML element id attribute from index.html."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.ids: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        for attr_name, attr_val in attrs:
            if attr_name == "id" and attr_val is not None:
                self.ids.append(attr_val)


def _strip_js_comments(js_source: str) -> str:
    """Remove // and /* */ comments from JS while preserving string literals."""
    return _JS_COMMENT_OR_STRING_RE.sub(
        lambda m: m.group("str") if m.group("str") is not None else " ",
        js_source,
    )


def _extract_questions(pack_data: dict[str, Any]) -> list[dict[str, Any]]:
    top_questions = pack_data.get("questions")
    sections = pack_data.get("sections")

    section_questions: list[dict[str, Any]] | None = None
    if isinstance(sections, list) and any(
        isinstance(sec, dict) and isinstance(sec.get("questions"), list) for sec in sections
    ):
        section_questions = []
        for sec in sections:
            if isinstance(sec, dict) and isinstance(sec.get("questions"), list):
                section_questions.extend(sec["questions"])

    if isinstance(top_questions, list):
        return top_questions
    if section_questions is not None:
        return section_questions
    raise AssertionError(f"No questions found in pack response; keys={sorted(pack_data.keys())}")


def _extract_graded_items(grade_data: dict[str, Any]) -> list[dict[str, Any]]:
    for key in ("results", "items"):
        val = grade_data.get(key)
        if isinstance(val, list):
            return val
    raise AssertionError(
        f"Grade response missing 'results'/'items'; keys={sorted(grade_data.keys())}"
    )


def _get_header(headers: dict[str, str], name: str) -> str | None:
    target = name.lower()
    for key, value in headers.items():
        if key.lower() == target:
            return value
    return None


class TestStaticDomContract(unittest.TestCase):
    """Static contract verification between index.html and app.js."""

    def test_all_js_getelementbyid_exist_in_index_html(self) -> None:
        index_path = _STATIC_DIR / "index.html"
        app_js_path = _STATIC_DIR / "app.js"

        self.assertTrue(index_path.is_file(), f"Missing {index_path}")
        self.assertTrue(app_js_path.is_file(), f"Missing {app_js_path}")

        collector = _HtmlIdCollector()
        collector.feed(index_path.read_text(encoding="utf-8"))
        collector.close()

        html_id_list = collector.ids
        html_ids = set(html_id_list)
        self.assertGreater(len(html_ids), 0, "index.html contains no element id attributes")
        self.assertEqual(
            len(html_id_list),
            len(html_ids),
            f"Duplicate id attributes in index.html: "
            f"{sorted(x for x in html_ids if html_id_list.count(x) > 1)}",
        )

        js_files = sorted(_STATIC_DIR.glob("*.js"))
        self.assertGreater(len(js_files), 0, "Expected JS files under toeic_web/static")
        js_ids: set[str] = set()
        for js_path in js_files:
            js_clean = _strip_js_comments(js_path.read_text(encoding="utf-8"))
            js_ids.update(m.group(2) for m in _GET_ELEMENT_BY_ID_RE.finditer(js_clean))
        self.assertGreater(
            len(js_ids),
            0,
            "Expected static JS files to reference DOM IDs via getElementById(...)",
        )

        missing = sorted(js_ids - html_ids)
        self.assertEqual(
            missing,
            [],
            f"DOM ID contract violation — static JS references IDs missing from index.html: {missing}",
        )


class TestToeicServer(unittest.TestCase):
    """Live HTTP integration tests against create_server() on an ephemeral port."""

    tmp_dir: tempfile.TemporaryDirectory[str]
    tmp_error_log: Path
    tmp_history: Path
    tmp_vocab: Path
    httpd: Any
    server_thread: threading.Thread
    base_url: str
    opener: urllib.request.OpenerDirector
    real_log_mtime_before: int
    real_log_bytes_before: bytes
    real_history_existed_before: bool
    real_history_bytes_before: bytes | None
    real_vocab_existed_before: bool
    real_vocab_bytes_before: bytes | None

    @classmethod
    def setUpClass(cls) -> None:
        if not _REAL_ERROR_LOG.is_file():
            raise FileNotFoundError(f"Expected production error_log.json at {_REAL_ERROR_LOG}")

        cls.real_log_mtime_before = _REAL_ERROR_LOG.stat().st_mtime_ns
        cls.real_log_bytes_before = _REAL_ERROR_LOG.read_bytes()
        cls.real_history_existed_before = _REAL_HISTORY_PATH.is_file()
        cls.real_history_bytes_before = (
            _REAL_HISTORY_PATH.read_bytes() if cls.real_history_existed_before else None
        )
        cls.real_vocab_existed_before = _REAL_VOCAB_PATH.is_file()
        cls.real_vocab_bytes_before = (
            _REAL_VOCAB_PATH.read_bytes() if cls.real_vocab_existed_before else None
        )

        cls.tmp_dir = tempfile.TemporaryDirectory(prefix="toeic_web_test_")
        cls.tmp_error_log = Path(cls.tmp_dir.name) / "error_log.json"
        cls.tmp_history = Path(cls.tmp_dir.name) / "study_history.json"
        cls.tmp_vocab = Path(cls.tmp_dir.name) / "vocab_data.json"
        shutil.copy2(_REAL_ERROR_LOG, cls.tmp_error_log)

        cls.httpd = create_server(
            host="127.0.0.1",
            port=0,
            plan_dir=PLAN_DIR,
            error_log_path=cls.tmp_error_log,
            history_path=cls.tmp_history,
            vocab_path=cls.tmp_vocab,
        )
        host, port = cls.httpd.server_address[:2]
        cls.base_url = f"http://{host}:{port}"

        cls.server_thread = threading.Thread(
            target=cls.httpd.serve_forever,
            kwargs={"poll_interval": 0.05},
            daemon=True,
        )
        cls.server_thread.start()

        # Bypass any ambient HTTP_PROXY variables for loopback test requests
        cls.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    @classmethod
    def tearDownClass(cls) -> None:
        try:
            cls.httpd.shutdown()
            cls.httpd.server_close()
            cls.server_thread.join(timeout=5.0)
        finally:
            cls.tmp_dir.cleanup()

        # Final guard: production error_log.json and study_history.json must remain untouched
        assert _REAL_ERROR_LOG.stat().st_mtime_ns == cls.real_log_mtime_before, (
            "Production error_log.json mtime changed during test run!"
        )
        assert _REAL_ERROR_LOG.read_bytes() == cls.real_log_bytes_before, (
            "Production error_log.json bytes changed during test run!"
        )
        if cls.real_history_existed_before:
            assert _REAL_HISTORY_PATH.read_bytes() == cls.real_history_bytes_before, (
                "Production study_history.json changed during test run!"
            )
        else:
            assert not _REAL_HISTORY_PATH.exists(), (
                "Production study_history.json was created during test run!"
            )
        if cls.real_vocab_existed_before:
            assert _REAL_VOCAB_PATH.read_bytes() == cls.real_vocab_bytes_before, (
                "Production vocab_data.json changed during test run!"
            )
        else:
            assert not _REAL_VOCAB_PATH.exists(), (
                "Production vocab_data.json was created during test run!"
            )

    def _request(
        self,
        path: str,
        *,
        method: str = "GET",
        json_body: dict[str, Any] | None = None,
        extra_headers: dict[str, str] | None = None,
        base_url: str | None = None,
    ) -> tuple[int, dict[str, str], bytes]:
        url = f"{base_url or self.base_url}{path}"
        data: bytes | None = None
        headers: dict[str, str] = {}
        if json_body is not None:
            data = json.dumps(json_body, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json; charset=utf-8"
        if extra_headers:
            headers.update(extra_headers)

        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with self.opener.open(req, timeout=15.0) as resp:
                return resp.status, dict(resp.headers.items()), resp.read()
        except urllib.error.HTTPError as exc:
            body = exc.read()
            exc_headers = dict(exc.headers.items()) if exc.headers else {}
            exc.close()
            return exc.code, exc_headers, body

    def _get_json(self, path: str) -> tuple[int, dict[str, Any]]:
        status, _, body = self._request(path, method="GET")
        return status, json.loads(body.decode("utf-8"))

    def _post_json(self, path: str, payload: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        status, _, body = self._request(path, method="POST", json_body=payload)
        return status, json.loads(body.decode("utf-8"))

    def test_static_assets(self) -> None:
        status, headers, body = self._request("/")
        self.assertEqual(status, 200)
        self.assertIn("text/html", headers.get("Content-Type", "").lower())
        html = body.decode("utf-8")
        self.assertIn("TOEIC", html)

        status_css, headers_css, body_css = self._request("/static/style.css")
        self.assertEqual(status_css, 200)
        self.assertIn("text/css", headers_css.get("Content-Type", "").lower())
        self.assertGreater(len(body_css.strip()), 0)

        status_js, headers_js, body_js = self._request("/static/app.js")
        self.assertEqual(status_js, 200)
        self.assertIn("javascript", headers_js.get("Content-Type", "").lower())
        self.assertGreater(len(body_js.strip()), 0)

        status_vjs, headers_vjs, body_vjs = self._request("/static/vocab.js")
        self.assertEqual(status_vjs, 200)
        self.assertIn("javascript", headers_vjs.get("Content-Type", "").lower())
        self.assertGreater(len(body_vjs.strip()), 0)

    def test_health_endpoint(self) -> None:
        status, data = self._get_json("/api/health")
        self.assertEqual(status, 200)
        self.assertEqual(data, {"ok": True})

    def test_packs_list_and_week1_detail(self) -> None:
        status, data = self._get_json("/api/packs")
        self.assertEqual(status, 200)
        packs = data.get("packs")
        self.assertIsInstance(packs, list)
        self.assertGreater(len(packs), 0)
        self.assertIn("week1", {p["id"] for p in packs})

        status_w1, week1 = self._get_json("/api/packs/week1")
        self.assertEqual(status_w1, 200)
        questions = _extract_questions(week1)
        self.assertEqual(len(questions), 83)
        self.assertTrue(all(q.get("part") == "Part 5" for q in questions))

        for q in questions:
            for leaked_key in _FORBIDDEN_QUESTION_KEYS:
                self.assertNotIn(leaked_key, q)
            for field in ("stem", "stem_html", "context", "context_html"):
                val = q.get(field)
                if isinstance(val, str):
                    self.assertNotIn("đáp án đúng:", val.lower())

    def test_grade_week1_endpoint(self) -> None:
        status, data = self._post_json(
            "/api/packs/week1/grade",
            {
                "answers": {"W1_D1_Q01": "B", "W1_D1_Q02": "D"},
                "section_index": 1,
            },
        )
        self.assertEqual(status, 200)

        items = _extract_graded_items(data)
        by_qid = {item["qid"]: item for item in items}
        self.assertIn("W1_D1_Q01", by_qid)
        self.assertIn("W1_D1_Q02", by_qid)

        self.assertTrue(by_qid["W1_D1_Q01"]["is_correct"])
        self.assertFalse(by_qid["W1_D1_Q02"]["is_correct"])

        for qid in ("W1_D1_Q01", "W1_D1_Q02"):
            expl = by_qid[qid].get("explanation_html", "")
            self.assertIsInstance(expl, str)
            self.assertTrue(expl.strip(), f"Missing explanation_html for {qid}")

    def test_docs_list_and_study_plan(self) -> None:
        status, data = self._get_json("/api/docs")
        self.assertEqual(status, 200)
        docs = data.get("docs")
        self.assertIsInstance(docs, list)
        self.assertIn("study_plan", {d["id"] for d in docs})

        status_doc, doc = self._get_json("/api/docs/study_plan")
        self.assertEqual(status_doc, 200)
        self.assertIsInstance(doc.get("html"), str)
        self.assertGreater(len(doc["html"].strip()), 100)
        self.assertIsInstance(doc.get("toc"), list)
        self.assertGreater(len(doc["toc"]), 0)

    def test_removed_ai_audio_and_part1_routes_rejected(self) -> None:
        for removed_path, expected_statuses in (
            ("/api/audio", (404,)),
            ("/audio/week1_part2_day5_player.html", (404,)),
            ("/api/audio/clip/week1_part2_day5_player/W1_D5_Q01_prompt.mp3", (404,)),
            ("/static/part1_images/P1_Q01.svg", (400, 404)),
            ("/api/packs/part1_diagnostic", (404,)),
            ("/api/packs/ets2020_t03_part2", (404,)),
        ):
            with self.subTest(path=removed_path):
                status, _, _ = self._request(removed_path)
                self.assertIn(
                    status,
                    expected_statuses,
                    f"Unexpected HTTP {status} for removed AI-voice path {removed_path!r}",
                )

    def test_security_path_traversal_and_not_found(self) -> None:
        rejected_paths = [
            "/audio/../../etc/passwd",
            "/audio/%2e%2e/%2e%2e/etc/passwd",
            "/static/../server.py",
            "/static/%2e%2e/server.py",
            "/api/packs/does_not_exist",
            "/api/docs/does_not_exist",
        ]
        for path in rejected_paths:
            with self.subTest(path=path):
                status, _, _ = self._request(path)
                self.assertIn(
                    status,
                    (400, 404),
                    f"Expected 400 or 404 for {path!r}, got {status}",
                )

    def test_sr_status_endpoint(self) -> None:
        status, data = self._get_json("/api/sr/status")
        self.assertEqual(status, 200)
        self.assertIn("summary", data)
        self.assertIn("weights", data)
        self.assertIsInstance(data["summary"], dict)
        self.assertIsInstance(data["weights"], dict)

    def test_sr_due_endpoint(self) -> None:
        status, data = self._get_json("/api/sr/due?limit=5")
        self.assertEqual(status, 200)
        self.assertIn("items", data)
        self.assertIsInstance(data["items"], list)
        self.assertLessEqual(len(data["items"]), 5)

    def test_sr_log_writes_only_to_temporary_log(self) -> None:
        real_mtime_pre = _REAL_ERROR_LOG.stat().st_mtime_ns
        real_bytes_pre = _REAL_ERROR_LOG.read_bytes()

        test_item_id = "WEB_TEST_SR_LOG_Q01"
        status, data = self._post_json(
            "/api/sr/log",
            {
                "items": [
                    {
                        "id": test_item_id,
                        "result": "wrong",
                        "part": "Part 5",
                        "chosen": "D",
                        "answer": "A",
                        "dang_cau": "Từ loại: Tính từ vs Danh từ",
                        "de_bai": "Temporary test log item for automated verification.",
                        "cause": "hổng ngữ pháp",
                    }
                ]
            },
        )
        self.assertEqual(status, 200, f"Unexpected status {status}: {data}")
        self.assertEqual(data.get("logged"), 1)
        self.assertIsInstance(data.get("outcomes"), list)
        self.assertEqual(len(data["outcomes"]), 1)

        # Verify temporary error_log.json recorded the new item
        tmp_data = json.loads(self.tmp_error_log.read_text(encoding="utf-8"))
        self.assertIn(test_item_id, tmp_data.get("items", {}))

        # Verify production error_log.json was NOT touched
        self.assertEqual(_REAL_ERROR_LOG.stat().st_mtime_ns, real_mtime_pre)
        self.assertEqual(_REAL_ERROR_LOG.read_bytes(), real_bytes_pre)

    def test_pack_completion_auto_and_manual_toggle(self) -> None:
        sample_pack = "part5_grammar_mastery"
        st_load, loaded_pack = self._get_json(f"/api/packs/{sample_pack}")
        self.assertEqual(st_load, 200)
        first_qid = _extract_questions(loaded_pack)[0]["qid"]

        # 1. Manual mark completed -> persisted and exposed via /api/packs
        st_on, data_on = self._post_json(
            f"/api/packs/{sample_pack}/status", {"completed": True}
        )
        self.assertEqual(st_on, 200, f"Unexpected {st_on}: {data_on}")
        self.assertEqual(data_on["pack_id"], sample_pack)
        self.assertTrue(data_on["completed"])

        st_list, packs_data = self._get_json("/api/packs")
        self.assertEqual(st_list, 200)
        by_id = {p["id"]: p for p in packs_data["packs"]}
        self.assertTrue(by_id[sample_pack]["completed"])

        # 2. Manual unmark -> flips back to False
        st_off, data_off = self._post_json(
            f"/api/packs/{sample_pack}/status", {"completed": False}
        )
        self.assertEqual(st_off, 200)
        self.assertFalse(data_off["completed"])

        # 3. Grading the pack automatically marks it completed=True again with score
        st_grade, graded = self._post_json(
            f"/api/packs/{sample_pack}/grade",
            {"answers": {first_qid: "B"}},
        )
        self.assertEqual(st_grade, 200, f"Unexpected {st_grade}: {graded}")
        self.assertIsInstance(graded.get("pack_completion"), dict)
        self.assertTrue(graded["pack_completion"]["completed"])
        self.assertGreaterEqual(graded["pack_completion"]["attempts"], 1)

        st_list2, packs_data2 = self._get_json("/api/packs")
        self.assertEqual(st_list2, 200)
        by_id2 = {p["id"]: p for p in packs_data2["packs"]}
        self.assertTrue(by_id2[sample_pack]["completed"])
        self.assertGreaterEqual(by_id2[sample_pack]["attempts"], 1)
        self.assertIsNotNone(by_id2[sample_pack]["last_accuracy_pct"])

        # 4. Unmarking a graded pack clears completed while retaining historical attempts
        st_unmark, data_unmark = self._post_json(
            f"/api/packs/{sample_pack}/status", {"completed": False}
        )
        self.assertEqual(st_unmark, 200)
        self.assertFalse(data_unmark["completed"])
        self.assertGreaterEqual(data_unmark["attempts"], 1)

        # 5. Validation & error handling (400 / 404 / 405)
        for bad_body in ({"completed": "yes"}, {"completed": 1}, {}):
            bad_st, _ = self._post_json(f"/api/packs/{sample_pack}/status", bad_body)
            self.assertEqual(bad_st, 400)

        missing_st, _ = self._post_json("/api/packs/does_not_exist/status", {"completed": True})
        self.assertEqual(missing_st, 404)

        get_st, _, _ = self._request(f"/api/packs/{sample_pack}/status", method="GET")
        self.assertEqual(get_st, 405)

    def test_analytics_endpoint(self) -> None:
        status, data = self._get_json("/api/analytics")
        self.assertEqual(status, 200)
        for key in (
            "overview",
            "top_weak_parts",
            "by_part",
            "weak_topics",
            "strong_topics",
            "recent_sessions",
            "recommendations",
        ):
            self.assertIn(key, data)
        self.assertEqual(len(data["by_part"]), 7)
        self.assertGreaterEqual(len(data["recommendations"]), 2)

    def test_quick_drill_generate_and_validation(self) -> None:
        status, drill = self._post_json(
            "/api/quick-drill",
            {"duration_minutes": 5, "mode": "weakness", "seed": 7},
        )
        self.assertEqual(status, 200, f"Unexpected status {status}: {drill}")
        self.assertEqual(drill["duration_minutes"], 5)
        self.assertEqual(drill["countdown_seconds"], 300)
        self.assertEqual(drill["mode"], "weakness")
        questions = drill.get("questions", [])
        self.assertGreater(len(questions), 0)
        self.assertEqual(drill["question_count"], len(questions))
        for q in questions:
            self.assertTrue(q.get("source_pack"))
            for leaked_key in _FORBIDDEN_QUESTION_KEYS:
                self.assertNotIn(leaked_key, q)

        bad_dur_status, _ = self._post_json(
            "/api/quick-drill", {"duration_minutes": 7, "mode": "balanced"}
        )
        self.assertEqual(bad_dur_status, 400)

        bad_mode_status, _ = self._post_json(
            "/api/quick-drill", {"duration_minutes": 5, "mode": "invalid"}
        )
        self.assertEqual(bad_mode_status, 400)

    def test_quick_drill_grade_records_temp_history(self) -> None:
        status_gen, drill = self._post_json(
            "/api/quick-drill",
            {"duration_minutes": 5, "mode": "balanced", "seed": 11},
        )
        self.assertEqual(status_gen, 200)
        questions = drill["questions"]
        items = [{"qid": q["qid"], "source_pack": q["source_pack"]} for q in questions]
        answers = {questions[0]["qid"]: "A"}
        timings = {questions[0]["qid"]: 12}

        status_grade, graded = self._post_json(
            "/api/quick-drill/grade",
            {
                "items": items,
                "answers": answers,
                "timings": timings,
                "title": drill["title"],
                "duration_minutes": 5,
                "mode": "balanced",
            },
        )
        self.assertEqual(status_grade, 200, f"Unexpected status {status_grade}: {graded}")
        self.assertEqual(graded["total"], len(questions))
        self.assertEqual(len(graded["results"]), len(questions))
        self.assertTrue(graded["results"][0].get("explanation_html", "").strip())
        self.assertIn("session", graded)
        self.assertIn("session_id", graded["session"])
        self.assertIsInstance(graded.get("next_recommendations"), list)
        self.assertGreater(len(graded["next_recommendations"]), 0)

        history_data = json.loads(self.tmp_history.read_text(encoding="utf-8"))
        self.assertTrue(
            any(s.get("session_type") == "quick_drill" for s in history_data.get("sessions", []))
        )

        status_ana, ana = self._get_json("/api/analytics")
        self.assertEqual(status_ana, 200)
        self.assertGreaterEqual(ana["overview"]["sessions_completed"], 1)
        self.assertIn("bank_stats", ana)
        self.assertEqual(len(ana["bank_stats"]), 7)

    def test_quick_drill_catalog_and_ets_parts(self) -> None:
        status_packs, packs_resp = self._get_json("/api/packs")
        self.assertEqual(status_packs, 200)
        expected_total = sum(
            p["question_count"] for p in packs_resp["packs"] if p.get("has_answers")
        )
        status_cat, cat = self._get_json("/api/quick-drill/catalog")
        self.assertEqual(status_cat, 200)
        self.assertGreaterEqual(cat["total_questions"], 4000)
        self.assertEqual(cat["total_questions"], expected_total)
        self.assertEqual(len(cat["by_part"]), 7)
        self.assertEqual(cat["by_part"]["Part 1"]["total_questions"], 0)
        self.assertFalse(cat["by_part"]["Part 1"]["audio_supported"])
        self.assertEqual(cat["by_part"]["Part 2"]["total_questions"], 614)
        self.assertEqual(cat["by_part"]["Part 3"]["total_questions"], 924)
        self.assertEqual(cat["by_part"]["Part 4"]["total_questions"], 654)
        self.assertGreaterEqual(cat["by_part"]["Part 7"]["single_groups"], 31)
        self.assertGreaterEqual(cat["by_part"]["Part 7"]["multi_groups"], 16)
        has_local_ets_mp3 = (PLAN_DIR / "ets_audio" / "ets2023_t01.mp3").is_file()
        if has_local_ets_mp3:
            self.assertEqual(cat["by_part"]["Part 2"]["ets_mp3_questions"], 614)
            self.assertEqual(cat["by_part"]["Part 3"]["ets_mp3_questions"], 924)
            self.assertEqual(cat["by_part"]["Part 4"]["ets_mp3_questions"], 654)

        head_status, _, head_body = self._request("/api/quick-drill/catalog", method="HEAD")
        self.assertEqual(head_status, 200)
        self.assertEqual(head_body, b"")

        cases = [
            ("Part 2", 10, "questions", "all", 10, 10, True),
            ("Part 3", 2, "groups", "all", 6, 2, True),
            ("Part 4", 2, "groups", "all", 6, 2, True),
            ("Part 5", 10, "questions", "all", 10, 10, False),
            ("Part 6", 2, "groups", "all", 8, 2, False),
            ("Part 7", 2, "groups", "single", None, 2, False),
            ("Part 7", 1, "groups", "multi", 5, 1, False),
        ]
        for part_name, cnt, unit, ptype, expected_q, expected_g, expect_audio in cases:
            with self.subTest(part=part_name, count=cnt, unit=unit, passage_type=ptype):
                status, drill = self._post_json(
                    "/api/quick-drill",
                    {
                        "mode": "part",
                        "part": part_name,
                        "count": cnt,
                        "unit": unit,
                        "passage_type": ptype,
                        "seed": 19,
                    },
                )
                self.assertEqual(status, 200, f"Unexpected {status}: {drill}")
                self.assertEqual(drill["mode"], "part")
                self.assertEqual(drill["part"], part_name)
                self.assertEqual(drill["group_count"], expected_g)
                qs = drill["questions"]
                self.assertEqual(drill["question_count"], len(qs))
                if expected_q is not None:
                    self.assertEqual(len(qs), expected_q)
                else:
                    self.assertGreaterEqual(len(qs), 4)
                    self.assertLessEqual(len(qs), 8)

                for q in qs:
                    self.assertEqual(q["part"], part_name)
                    for leaked_key in _FORBIDDEN_QUESTION_KEYS:
                        self.assertNotIn(leaked_key, q)
                    ctx_html = str(q.get("context_html") or "")
                    self.assertFalse(
                        ctx_html.lstrip().startswith("<p><em>Bấm giờ:"),
                        f"Stale timing banner leaked into {part_name} {q['qid']}",
                    )

                audio_items = [q for q in qs if q.get("audio")]
                if expect_audio:
                    expected_audio_nodes = expected_g if part_name in {"Part 3", "Part 4"} else len(qs)
                    self.assertEqual(len(audio_items), expected_audio_nodes)
                    for aq in audio_items:
                        mode = str(aq["audio"].get("mode") or "")
                        self.assertNotIn(mode, {"tts_segments", "mp3_sequence"})
                        if has_local_ets_mp3:
                            self.assertEqual(mode, "mp3_segment")
                else:
                    self.assertEqual(len(audio_items), 0)

    def test_per_part_no_repeat_pool_reset_and_validation(self) -> None:
        # Part 5: 10 questions followed by 10 distinct questions via exclude_qids
        st1, d1 = self._post_json(
            "/api/quick-drill",
            {"mode": "part", "part": "Part 5", "count": 10, "unit": "questions", "seed": 1},
        )
        self.assertEqual(st1, 200)
        qids1 = [q["qid"] for q in d1["questions"]]
        self.assertEqual(len(qids1), 10)
        self.assertFalse(d1["pool_reset"])

        st2, d2 = self._post_json(
            "/api/quick-drill",
            {
                "mode": "part",
                "part": "Part 5",
                "count": 10,
                "unit": "questions",
                "exclude_qids": qids1,
                "seed": 1,
            },
        )
        self.assertEqual(st2, 200)
        qids2 = [q["qid"] for q in d2["questions"]]
        self.assertEqual(len(qids2), 10)
        self.assertEqual(set(qids1) & set(qids2), set())
        self.assertFalse(d2["pool_reset"])

        # Grade the Part 5 mini-drill and verify descriptive source_id persisted
        st_g, graded = self._post_json(
            "/api/quick-drill/grade",
            {
                "items": [{"qid": q["qid"], "source_pack": q["source_pack"]} for q in d1["questions"]],
                "answers": {qids1[0]: "A"},
                "timings": {qids1[0]: 18},
                "title": d1["title"],
                "duration_minutes": d1["duration_minutes"],
                "mode": "part",
                "part": "Part 5",
            },
        )
        self.assertEqual(st_g, 200)
        self.assertEqual(graded["total"], 10)
        history_data = json.loads(self.tmp_history.read_text(encoding="utf-8"))
        self.assertTrue(
            any(s.get("source_id") == "quick_part5_10q" for s in history_data.get("sessions", []))
        )

        # Part 2 pool exhaustion triggers graceful pool_reset instead of error
        from toeic_web import analytics as _analytics

        all_p2_qids = [
            q["qid"] for grp in _analytics._collect_question_groups(PLAN_DIR)["Part 2"] for q in grp
        ]
        self.assertEqual(len(all_p2_qids), 614)
        st_p2_reset, d_p2_reset = self._post_json(
            "/api/quick-drill",
            {
                "mode": "part",
                "part": "Part 2",
                "count": 6,
                "unit": "questions",
                "exclude_qids": all_p2_qids,
                "seed": 3,
            },
        )
        self.assertEqual(st_p2_reset, 200)
        self.assertTrue(d_p2_reset["pool_reset"])
        self.assertEqual(d_p2_reset["question_count"], 6)

        # Strict 400 validation checks
        bad_payloads = [
            {"mode": "part", "part": "Part 8", "count": 5},
            {"mode": "part", "part": "Part 5", "count": True},
            {"mode": "part", "part": "Part 5", "count": 0},
            {"mode": "part", "part": "Part 5", "count": 51},
            {"mode": "part", "part": "Part 5", "count": 10, "unit": "passages"},
            {"mode": "part", "part": "Part 7", "count": 1, "passage_type": "quad"},
            {"mode": "part", "part": "Part 5", "parts": ["Part 6"], "count": 5},
            {"mode": "part", "part": "Part 5", "count": 5, "exclude_qids": ["Q"] * 2001},
            {"mode": "balanced", "duration_minutes": 20, "count": 5},
            {"mode": "weakness", "duration_minutes": 999999, "count": 1},
        ]
        for payload in bad_payloads:
            with self.subTest(bad_payload=payload):
                bad_st, _ = self._post_json("/api/quick-drill", payload)
                self.assertEqual(bad_st, 400)

        bad_grade_payloads = [
            {
                "items": [{"qid": "W1_P5_Q01", "source_pack": "../etc/passwd"}],
                "answers": {"W1_P5_Q01": "A"},
            },
            {
                "items": [
                    {"qid": qids1[0], "source_pack": d1["questions"][0]["source_pack"]},
                    {"qid": qids1[0], "source_pack": d1["questions"][0]["source_pack"]},
                ],
                "answers": {qids1[0]: "A"},
            },
            {
                "items": [{"qid": f"Q{i}", "source_pack": "week1"} for i in range(251)],
                "answers": {},
            },
        ]
        for bad_gp in bad_grade_payloads:
            with self.subTest(bad_grade_items=len(bad_gp["items"])):
                bad_src_st, _ = self._post_json("/api/quick-drill/grade", bad_gp)
                self.assertEqual(bad_src_st, 400)

    def test_ets_audio_endpoint_range_206_security_and_segment_attachment(self) -> None:
        from toeic_web import audio_bank

        real_mp3_path = PLAN_DIR / "ets_audio" / "ets2023_t01.mp3"
        if real_mp3_path.is_file():
            ets_url = "/api/audio/ets/ets2023_t01.mp3"
            # HEAD check (no 43 MB download needed)
            st_head, hdr_head, body_head = self._request(ets_url, method="HEAD")
            self.assertEqual(st_head, 200)
            self.assertEqual(_get_header(hdr_head, "Content-Type"), "audio/mpeg")
            self.assertEqual(_get_header(hdr_head, "Accept-Ranges"), "bytes")
            self.assertEqual(_get_header(hdr_head, "X-Content-Type-Options"), "nosniff")
            self.assertEqual(body_head, b"")
            total_len = int(_get_header(hdr_head, "Content-Length") or "0")
            self.assertGreater(total_len, 10_000_000)
            etag = _get_header(hdr_head, "ETag")
            self.assertTrue(etag)

            # Conditional 304
            st_304, _, body_304 = self._request(ets_url, extra_headers={"If-None-Match": etag})
            self.assertEqual(st_304, 304)
            self.assertEqual(body_304, b"")

            # HTTP 206 Partial Content seek slices (start + mid-file)
            st_206, hdr_206, body_206 = self._request(ets_url, extra_headers={"Range": "bytes=0-1023"})
            self.assertEqual(st_206, 206)
            self.assertEqual(len(body_206), 1024)
            self.assertEqual(_get_header(hdr_206, "Content-Range"), f"bytes 0-1023/{total_len}")

            mid = 5_000_000
            st_mid, hdr_mid, body_mid = self._request(
                ets_url, extra_headers={"Range": f"bytes={mid}-{mid + 511}"}
            )
            self.assertEqual(st_mid, 206)
            self.assertEqual(len(body_mid), 512)
            self.assertEqual(
                _get_header(hdr_mid, "Content-Range"), f"bytes {mid}-{mid + 511}/{total_len}"
            )

            # Unsatisfiable range -> 416
            st_416, _, _ = self._request(ets_url, extra_headers={"Range": f"bytes={total_len + 10}-"})
            self.assertEqual(st_416, 416)

            # Pack detail attaches mp3_segment on ETS 2023 Listening (zero TTS segments)
            st_p, p_data = self._get_json("/api/packs/ets2023_t01_listening")
            self.assertEqual(st_p, 200)
            p2_q = p_data["sections"][0]["questions"][0]
            p2_aud = p2_q.get("audio") or {}
            self.assertEqual(p2_aud.get("mode"), "mp3_segment")
            self.assertEqual(p2_aud.get("mp3_url"), "/api/audio/ets/ets2023_t01.mp3")
            self.assertGreater(p2_aud["end_sec"], p2_aud["start_sec"])
            self.assertNotIn("segments", p2_aud)

            p3_q = p_data["sections"][1]["questions"][0]
            p3_aud = p3_q.get("audio") or {}
            self.assertEqual(p3_aud.get("mode"), "mp3_segment")
            self.assertGreater(p3_aud["end_sec"], p3_aud["start_sec"])
            self.assertIn("dialogue_start_sec", p3_aud)
            self.assertNotIn("segments", p3_aud)
            self.assertGreater(len(p3_aud.get("script_lines") or []), 0)

            # ETS21 T01 Part 3-4 has mismatched Q92-100 removed and 100% real ETS mp3_segment audio
            st_21, p21_data = self._get_json("/api/packs/ets2021_t01_part34")
            self.assertEqual(st_21, 200)
            p21_qs = _extract_questions(p21_data)
            self.assertEqual(len(p21_qs), 51)
            self.assertFalse(any(q["qid"] == "ETS21_T01_Q092" for q in p21_qs))
            p21_auds = [q["audio"] for q in p21_qs if q.get("audio")]
            self.assertEqual(len(p21_auds), 17)
            for aud in p21_auds:
                self.assertEqual(aud.get("mode"), "mp3_segment")
        else:
            # CI / repo without large local MP3s: exercise identical HTTP Range 206/304/416 & mp3_segment on temp fixture
            with tempfile.TemporaryDirectory(prefix="toeic_ets_ci_") as ci_tmp:
                tmp_plan = Path(ci_tmp)
                (tmp_plan / "packs").mkdir(parents=True)
                (tmp_plan / "ets_audio").mkdir(parents=True)
                shutil.copy2(
                    PLAN_DIR / "packs" / "ets2023_t01_listening.json",
                    tmp_plan / "packs" / "ets2023_t01_listening.json",
                )
                sample_mp3_bytes = b"ID3\x03\x00\x00\x00\x00\x00\x00" + (b"\xff\xfb\x90\x00" * 2048)
                (tmp_plan / "ets_audio" / "ets2023_t01.mp3").write_bytes(sample_mp3_bytes)
                shutil.copy2(
                    PLAN_DIR / "ets_audio" / "timestamps.json",
                    tmp_plan / "ets_audio" / "timestamps.json",
                )
                ci_srv = create_server(host="127.0.0.1", port=0, plan_dir=tmp_plan)
                ci_host, ci_port = ci_srv.server_address[:2]
                ci_th = threading.Thread(target=ci_srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
                ci_th.start()
                try:
                    def _ci_req(path: str, method: str = "GET", extra: dict[str, str] | None = None):
                        conn = http.client.HTTPConnection(ci_host, ci_port, timeout=10)
                        try:
                            conn.request(method, path, headers=extra or {})
                            resp = conn.getresponse()
                            return resp.status, dict(resp.getheaders()), resp.read()
                        finally:
                            conn.close()

                    st_h, hdr_h, body_h = _ci_req("/api/audio/ets/ets2023_t01.mp3", method="HEAD")
                    self.assertEqual(st_h, 200)
                    self.assertEqual(_get_header(hdr_h, "Content-Type"), "audio/mpeg")
                    self.assertEqual(int(_get_header(hdr_h, "Content-Length") or "0"), len(sample_mp3_bytes))
                    self.assertEqual(body_h, b"")
                    etag = _get_header(hdr_h, "ETag")
                    self.assertTrue(etag)

                    st_304, _, _ = _ci_req("/api/audio/ets/ets2023_t01.mp3", extra={"If-None-Match": etag})
                    self.assertEqual(st_304, 304)

                    st_206, hdr_206, body_206 = _ci_req("/api/audio/ets/ets2023_t01.mp3", extra={"Range": "bytes=0-1023"})
                    self.assertEqual(st_206, 206)
                    self.assertEqual(len(body_206), 1024)
                    self.assertEqual(_get_header(hdr_206, "Content-Range"), f"bytes 0-1023/{len(sample_mp3_bytes)}")

                    st_416, _, _ = _ci_req(
                        "/api/audio/ets/ets2023_t01.mp3",
                        extra={"Range": f"bytes={len(sample_mp3_bytes) + 10}-"},
                    )
                    self.assertEqual(st_416, 416)

                    st_pk, _, body_pk = _ci_req("/api/packs/ets2023_t01_listening")
                    self.assertEqual(st_pk, 200)
                    p_data = json.loads(body_pk.decode("utf-8"))
                    p2_aud = p_data["sections"][0]["questions"][0].get("audio") or {}
                    self.assertEqual(p2_aud.get("mode"), "mp3_segment")
                    self.assertEqual(p2_aud.get("mp3_url"), "/api/audio/ets/ets2023_t01.mp3")
                finally:
                    ci_srv.shutdown()
                    ci_srv.server_close()
                    ci_th.join(timeout=5.0)

        # Security: traversal -> 400; missing / non-mp3 -> 404
        st_400, _, _ = self._request("/api/audio/ets/..%2fets2023_t01.mp3")
        self.assertEqual(st_400, 400)
        st_404_miss, _, _ = self._request("/api/audio/ets/no_such_track.mp3")
        self.assertEqual(st_404_miss, 404)
        st_404_ext, _, _ = self._request("/api/audio/ets/timestamps.json")
        self.assertEqual(st_404_ext, 404)

        # Symlink MP3 rejection inside resolve_ets_mp3_path
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_plan = Path(tmpdir)
            ets_dir = tmp_plan / "ets_audio"
            ets_dir.mkdir()
            real_mp3 = tmp_plan / "outside.mp3"
            real_mp3.write_bytes(b"ID3fake")
            (ets_dir / "fake.mp3").symlink_to(real_mp3)
            (ets_dir / "timestamps.json").write_text(
                json.dumps(
                    {
                        "tracks": {"fake": {"file": "fake.mp3", "duration_sec": 10.0}},
                        "by_qid": {},
                        "by_group": {},
                    }
                ),
                encoding="utf-8",
            )
            self.assertIsNone(audio_bank.resolve_ets_mp3_path(tmp_plan, "fake"))

    def test_sources_api_and_markdown_preview(self) -> None:
        status, data = self._get_json("/api/sources")
        self.assertEqual(status, 200)
        sources = data.get("sources")
        self.assertIsInstance(sources, list)
        self.assertEqual(len(sources), 15)

        md_count = 0
        for item in sources:
            filename = item["filename"]
            url = item["url"]
            size_bytes = item["size_bytes"]
            with self.subTest(source=filename):
                self.assertTrue(url.startswith("/source/"), f"Unexpected source url: {url!r}")
                head_status, head_headers, head_body = self._request(url, method="HEAD")
                self.assertEqual(head_status, 200)
                self.assertEqual(_get_header(head_headers, "Content-Length"), str(size_bytes))
                self.assertEqual(head_body, b"")

                if filename.lower().endswith(".md"):
                    md_count += 1
                    preview_url = item.get("preview_api_url")
                    self.assertIsInstance(preview_url, str)
                    assert isinstance(preview_url, str)
                    self.assertTrue(
                        preview_url.startswith("/api/sources/"),
                        f"Unexpected preview_api_url: {preview_url!r}",
                    )
                    preview_status, preview = self._get_json(preview_url)
                    self.assertEqual(preview_status, 200)
                    self.assertIsInstance(preview.get("html"), str)
                    self.assertTrue(preview["html"].strip(), f"Empty html for {filename}")
                    self.assertIsInstance(preview.get("toc"), list)
                    self.assertGreater(len(preview["toc"]), 0, f"Empty toc for {filename}")
                else:
                    self.assertIsNone(item.get("preview_api_url"))

        self.assertGreater(md_count, 0)

        status_ak, headers_ak, body_ak = self._request("/source/Zenlish-2020-Answer-Key.md")
        self.assertEqual(status_ak, 200)
        self.assertEqual(_get_header(headers_ak, "Content-Type"), "text/plain; charset=utf-8")
        self.assertEqual(_get_header(headers_ak, "X-Content-Type-Options"), "nosniff")
        self.assertIn("Test 01", body_ak.decode("utf-8"))

        status_pdf_preview, _ = self._get_json("/api/sources/Zenlish-5-de-TOEIC-2020.pdf")
        self.assertEqual(status_pdf_preview, 400)

        status_missing, _ = self._get_json("/api/sources/does_not_exist.md")
        self.assertEqual(status_missing, 404)

    def test_source_pdf_range_etag_and_head(self) -> None:
        pdf_path = PLAN_DIR / "sources" / "Zenlish-5-de-TOEIC-2020.pdf"
        real_size = pdf_path.stat().st_size

        head_status, head_headers, head_body = self._request(
            "/source/Zenlish-5-de-TOEIC-2020.pdf",
            method="HEAD",
        )
        self.assertEqual(head_status, 200)
        self.assertEqual(_get_header(head_headers, "Content-Type"), "application/pdf")
        self.assertEqual(_get_header(head_headers, "Accept-Ranges"), "bytes")
        self.assertTrue(_get_header(head_headers, "ETag"))
        self.assertTrue(_get_header(head_headers, "Cache-Control"))
        self.assertEqual(_get_header(head_headers, "Content-Length"), str(real_size))
        self.assertEqual(head_body, b"")

        range_status, range_headers, range_body = self._request(
            "/source/Zenlish-5-de-TOEIC-2020.pdf",
            extra_headers={"Range": "bytes=0-4"},
        )
        self.assertEqual(range_status, 206)
        self.assertEqual(range_body, b"%PDF-")
        content_range = _get_header(range_headers, "Content-Range") or ""
        self.assertTrue(
            content_range.startswith("bytes 0-4/"),
            f"Unexpected Content-Range: {content_range!r}",
        )
        self.assertEqual(_get_header(range_headers, "Content-Length"), "5")

        oob_status, oob_headers, _ = self._request(
            "/source/Zenlish-5-de-TOEIC-2020.pdf",
            extra_headers={"Range": "bytes=999999999-"},
        )
        self.assertEqual(oob_status, 416)
        self.assertEqual(_get_header(oob_headers, "Cache-Control"), "no-store")
        oob_range = _get_header(oob_headers, "Content-Range") or ""
        self.assertTrue(
            oob_range.startswith("bytes */"),
            f"Unexpected 416 Content-Range: {oob_range!r}",
        )

        md_status, md_headers, _ = self._request(
            "/source/Zenlish-2020-Answer-Key.md",
            method="HEAD",
        )
        self.assertEqual(md_status, 200)
        md_etag = _get_header(md_headers, "ETag")
        self.assertTrue(md_etag, "Expected ETag header on Answer Key markdown")
        assert md_etag is not None

        not_mod_status, _, not_mod_body = self._request(
            "/source/Zenlish-2020-Answer-Key.md",
            extra_headers={"If-None-Match": md_etag},
        )
        self.assertEqual(not_mod_status, 304)
        self.assertEqual(not_mod_body, b"")

    def test_source_security_traversal_methods_and_no_store_errors(self) -> None:
        status_trav, _, _ = self._request("/source/../../etc/passwd")
        self.assertEqual(status_trav, 400)

        status_enc, _, _ = self._request("/source/%2e%2e/error_log.json")
        self.assertEqual(status_enc, 400)

        status_html, headers_html, _ = self._request("/source/payload.html")
        self.assertEqual(status_html, 400)
        self.assertEqual(_get_header(headers_html, "Cache-Control"), "no-store")

        status_missing, headers_missing, _ = self._request("/source/missing.pdf")
        self.assertEqual(status_missing, 404)
        self.assertEqual(_get_header(headers_missing, "Cache-Control"), "no-store")

        status_post, _, _ = self._request(
            "/source/Zenlish-2020-Answer-Key.md",
            method="POST",
        )
        self.assertEqual(status_post, 405)

    def test_source_symlink_rejected_in_isolated_server(self) -> None:
        with tempfile.TemporaryDirectory(prefix="toeic_source_symlink_test_") as tmp_name:
            tmp_root = Path(tmp_name)
            tmp_plan = tmp_root / "plan"
            tmp_sources = tmp_plan / "sources"
            tmp_sources.mkdir(parents=True)
            tmp_err = tmp_root / "error_log.json"
            tmp_hist = tmp_root / "study_history.json"
            tmp_err.write_text('{"items": {}}\n', encoding="utf-8")

            ok_md = tmp_sources / "ok.md"
            ok_md.write_text("# Valid Source\n\nSafe markdown content.\n", encoding="utf-8")
            secret_html = tmp_sources / "secret.html"
            secret_html.write_text("<html><body>secret</body></html>\n", encoding="utf-8")
            (tmp_sources / "evil.pdf").symlink_to("secret.html")
            (tmp_sources / "evil.md").symlink_to("secret.html")

            iso_httpd = create_server(
                host="127.0.0.1",
                port=0,
                plan_dir=tmp_plan,
                error_log_path=tmp_err,
                history_path=tmp_hist,
            )
            iso_host, iso_port = iso_httpd.server_address[:2]
            iso_base_url = f"http://{iso_host}:{iso_port}"
            iso_thread = threading.Thread(
                target=iso_httpd.serve_forever,
                kwargs={"poll_interval": 0.05},
                daemon=True,
            )
            iso_thread.start()
            try:
                status_ok, _, body_ok = self._request(
                    "/source/ok.md",
                    base_url=iso_base_url,
                )
                self.assertEqual(status_ok, 200)
                self.assertIn("Safe markdown content.", body_ok.decode("utf-8"))

                status_evil_pdf, _, _ = self._request(
                    "/source/evil.pdf",
                    base_url=iso_base_url,
                )
                self.assertEqual(status_evil_pdf, 400)

                status_evil_md, _, _ = self._request(
                    "/source/evil.md",
                    base_url=iso_base_url,
                )
                self.assertEqual(status_evil_md, 400)

                status_evil_api, _, _ = self._request(
                    "/api/sources/evil.md",
                    base_url=iso_base_url,
                )
                self.assertEqual(status_evil_api, 400)

                status_list, _, body_list = self._request(
                    "/api/sources",
                    base_url=iso_base_url,
                )
                self.assertEqual(status_list, 200)
                listing = json.loads(body_list.decode("utf-8"))
                listed_files = [item["filename"] for item in listing.get("sources", [])]
                self.assertEqual(listed_files, ["ok.md"])
            finally:
                iso_httpd.shutdown()
                iso_httpd.server_close()
                iso_thread.join(timeout=5.0)

            # Also verify symlinked sources/ directory itself is rejected
            ext_dir = tmp_root / "outside_dir"
            ext_dir.mkdir()
            (ext_dir / "leak.md").write_text("# Leaked\n", encoding="utf-8")
            sym_plan = tmp_root / "sym_plan"
            sym_plan.mkdir()
            (sym_plan / "sources").symlink_to(ext_dir)
            sym_httpd = create_server(
                host="127.0.0.1",
                port=0,
                plan_dir=sym_plan,
                error_log_path=tmp_err,
                history_path=tmp_hist,
            )
            sym_host, sym_port = sym_httpd.server_address[:2]
            sym_base_url = f"http://{sym_host}:{sym_port}"
            sym_thread = threading.Thread(
                target=sym_httpd.serve_forever,
                kwargs={"poll_interval": 0.05},
                daemon=True,
            )
            sym_thread.start()
            try:
                st_list, _, b_list = self._request("/api/sources", base_url=sym_base_url)
                self.assertEqual(st_list, 200)
                self.assertEqual(json.loads(b_list.decode("utf-8")).get("sources"), [])
                st_raw, _, _ = self._request("/source/leak.md", base_url=sym_base_url)
                self.assertEqual(st_raw, 400)
                st_api, _, _ = self._request("/api/sources/leak.md", base_url=sym_base_url)
                self.assertEqual(st_api, 400)
            finally:
                sym_httpd.shutdown()
                sym_httpd.server_close()
                sym_thread.join(timeout=5.0)

    def test_icon_svg_and_web_app_systemd_lifecycle(self) -> None:
        import os
        import signal
        import socket
        import subprocess
        import sys
        import web_app

        # 1. Verify /static/icon.svg serves cleanly with image/svg+xml
        st_icon, hdr_icon, body_icon = self._request("/static/icon.svg")
        self.assertEqual(st_icon, 200)
        self.assertEqual(_get_header(hdr_icon, "Content-Type"), "image/svg+xml")
        self.assertIn(b"<svg", body_icon)

        # 2. Verify sd_notify returns False when socket_path is empty
        self.assertFalse(web_app.sd_notify("READY=1", socket_path=""))

        # 3. Verify sd_notify sends READY=1 and SIGTERM triggers clean exit 0 + STOPPING=1
        if hasattr(socket, "AF_UNIX"):
            with tempfile.TemporaryDirectory(prefix="toeic_sd_") as sd_tmp:
                sock_path = Path(sd_tmp) / "notify.sock"
                srv_sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
                try:
                    srv_sock.bind(str(sock_path))
                    srv_sock.settimeout(5.0)

                    env = dict(os.environ)
                    env["NOTIFY_SOCKET"] = str(sock_path)
                    proc = subprocess.Popen(
                        [
                            sys.executable,
                            str(_REPO_ROOT / "web_app.py"),
                            "--host",
                            "127.0.0.1",
                            "--port",
                            "0",
                            "--plan-dir",
                            str(PLAN_DIR),
                            "--error-log",
                            str(self.tmp_error_log),
                            "--history-path",
                            str(self.tmp_history),
                        ],
                        cwd=str(_REPO_ROOT),
                        env=env,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                    try:
                        ready_msg = srv_sock.recv(4096).decode("utf-8", errors="replace")
                        self.assertIn("READY=1", ready_msg)

                        proc.send_signal(signal.SIGTERM)
                        exit_code = proc.wait(timeout=5.0)
                        self.assertEqual(exit_code, 0)

                        stopping_msg = srv_sock.recv(4096).decode("utf-8", errors="replace")
                        self.assertIn("STOPPING=1", stopping_msg)
                    finally:
                        if proc.poll() is None:
                            proc.kill()
                            proc.wait(timeout=3.0)
                finally:
                    srv_sock.close()


    def test_vocab_rest_api_end_to_end_isolated(self) -> None:
        st_ov, ov = self._get_json("/api/vocab/overview")
        self.assertEqual(st_ov, 200)
        self.assertIn("stats", ov)
        self.assertNotIn("coins", ov.get("profile", {}))

        # Create set
        st_set, set_res = self._post_json(
            "/api/vocab/sets",
            {"title": "HTTP Test Deck", "emoji": "📕", "description": "Isolated"},
        )
        self.assertEqual(st_set, 201)
        sid = set_res["set"]["id"]

        # Import 4 words via CSV
        st_imp, imp = self._post_json(
            "/api/vocab/import",
            {
                "format": "csv",
                "set_id": sid,
                "content": (
                    "Từ vựng,Phiên âm,Nghĩa,Loại từ,Ví dụ,Ghi chú\n"
                    "wrap up,/ræp ʌp/,kết thúc,phrasal verb,Let's wrap up.,\n"
                    "allocate,/ˈæləkeɪt/,phân bổ,verb,Allocate funds wisely.,\n"
                    "compliance,/kəmˈplaɪəns/,sự tuân thủ,noun,In compliance with rules.,\n"
                    "defective,/dɪˈfektɪv/,bị lỗi,adjective,Return a defective item.,\n"
                ),
            },
        )
        self.assertEqual(st_imp, 200)
        self.assertEqual(imp["added"], 4)

        # Start quiz & submit session
        st_start, sess = self._post_json(
            "/api/vocab/session/start",
            {"mode": "quiz", "set_id": sid, "status_filter": "unmastered", "count": 4},
        )
        self.assertEqual(st_start, 200)
        self.assertEqual(sess["total"], 4)

        st_sub, sub = self._post_json(
            "/api/vocab/session/submit",
            {
                "mode": "quiz",
                "set_id": sid,
                "duration_seconds": 18,
                "results": [
                    {"word_id": sess["cards"][0]["word_id"], "is_correct": True},
                    {"word_id": sess["cards"][1]["word_id"], "is_correct": False},
                ],
            },
        )
        self.assertEqual(st_sub, 200)
        self.assertEqual(sub["session"]["correct_count"], 1)

        # Quick-add & auto-extract during practice
        st_qa, qa = self._post_json(
            "/api/vocab/quick-add",
            {"word": "meet a deadline", "example": "We must meet a deadline."},
        )
        self.assertEqual(st_qa, 201)
        self.assertEqual(qa["word"]["set_id"], "auto_practice")

        st_ae, ae = self._post_json(
            "/api/vocab/auto-extract",
            {
                "auto_save": True,
                "items": [
                    {
                        "qid": "P2_V1_Q04",
                        "is_correct": False,
                        "correct": "C",
                        "stem_html": "<p>Heavy fog delayed the overnight ______.</p>",
                        "explanation_html": "<p><strong>Cụm Collocation trọng tâm:</strong> <strong>overnight shipment</strong> (<em>lô hàng qua đêm</em>)</p>",
                    }
                ],
            },
        )
        self.assertEqual(st_ae, 200)
        self.assertTrue(ae["auto_saved"])
        self.assertTrue(any(w["word"] == "overnight shipment" for w in ae["added"]))

        # Export CSV & verify headers
        st_exp, hdr_exp, body_exp = self._request(f"/api/vocab/export?format=csv&set_id={sid}")
        self.assertEqual(st_exp, 200)
        self.assertIn("text/csv", (_get_header(hdr_exp, "Content-Type") or "").lower())
        self.assertIn("wrap up", body_exp.decode("utf-8-sig"))

        # Roadmap listing & PUT word update + DELETE set
        st_rm, rm = self._get_json("/api/vocab/roadmap")
        self.assertEqual(st_rm, 200)
        self.assertGreaterEqual(len(rm["roadmaps"]), 3)

        wid = sess["cards"][0]["word_id"]
        st_put, _, body_put = self._request(
            f"/api/vocab/words/{wid}",
            method="PUT",
            json_body={"mastered": True, "srs_level": 4},
        )
        self.assertEqual(st_put, 200)
        self.assertTrue(json.loads(body_put.decode("utf-8"))["word"]["mastered"])

        st_del, _, _ = self._request(f"/api/vocab/sets/{sid}", method="DELETE")
        self.assertEqual(st_del, 200)

        # Invalid path segment / XSS-safe error
        st_bad, _, _ = self._request("/api/vocab/words/../etc", method="DELETE")
        self.assertEqual(st_bad, 400)

    def test_keep_alive_consecutive_bodyless_posts_never_corrupt_next_method(self) -> None:
        """Regression test for HTTP/1.1 501 Unsupported method ('{}POST') on Android WebView."""
        from unittest import mock
        from toeic_web import cloud_sync as _cloud_sync
        from toeic_web import ota_updater as _ota_updater

        host, port = self.httpd.server_address[:2]
        headers = {
            "Content-Type": "application/json",
            "Connection": "keep-alive",
        }
        with (
            mock.patch.object(
                _ota_updater,
                "check_update",
                return_value={"ok": True, "has_update": True, "status": {"supported": True}},
            ),
            mock.patch.object(
                _ota_updater,
                "apply_update",
                return_value={"ok": True, "updated": True, "status": {"supported": True}},
            ),
            mock.patch.object(
                _cloud_sync,
                "sync_now",
                return_value={"ok": True, "action": "up_to_date", "local_changed": False, "summary": {}},
            ),
        ):
            conn = http.client.HTTPConnection(host, port, timeout=10)
            try:
                for path in (
                    "/api/update/check",
                    "/api/update/apply",
                    "/api/update/rollback",
                    "/api/sync/now",
                    "/api/sync/now",
                ):
                    conn.request("POST", path, body=b"{}", headers=headers)
                    resp = conn.getresponse()
                    raw = resp.read()
                    self.assertEqual(
                        resp.status,
                        200,
                        f"Expected 200 on keep-alive POST {path}, got {resp.status}: {raw!r}",
                    )
                    self.assertIsNone(
                        resp.getheader("Connection"),
                        f"Expected keep-alive to remain open after drained POST {path}",
                    )
                    self.assertTrue(json.loads(raw.decode("utf-8")).get("ok"))

                # Follow immediately with GET on the exact same TCP socket
                conn.request("GET", "/api/health", headers={"Connection": "keep-alive"})
                h_resp = conn.getresponse()
                h_body = h_resp.read()
                self.assertEqual(h_resp.status, 200, f"Follow-up GET failed: {h_body!r}")
                self.assertTrue(json.loads(h_body.decode("utf-8")).get("ok"))

                # Global safety net: if an endpoint does not consume a non-empty body (e.g. GET with body),
                # server must send Connection: close so unread bytes can never poison a keep-alive socket.
                conn.request("GET", "/api/health", body=b"{}", headers=headers)
                u_resp = conn.getresponse()
                u_resp.read()
                self.assertEqual(u_resp.status, 200)
                self.assertEqual((u_resp.getheader("Connection") or "").lower(), "close")
            finally:
                conn.close()

    def test_unanswered_questions_excluded_from_progress_analytics_and_history(self) -> None:
        from toeic_web import analytics as _analytics

        with tempfile.TemporaryDirectory(prefix="toeic_unanswered_prog_") as tmp_dir:
            tmp_root = Path(tmp_dir)
            hist_path = tmp_root / "study_history.json"
            err_log = self.tmp_error_log

            # 1. Zero-answer submit via HTTP does NOT record history or mark pack completed
            httpd = create_server(
                host="127.0.0.1",
                port=0,
                plan_dir=PLAN_DIR,
                error_log_path=err_log,
                history_path=hist_path,
                vocab_path=tmp_root / "vocab_data.json",
            )
            host, port = httpd.server_address[:2]
            t = threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
            t.start()

            def _post(path: str, payload: dict[str, Any]) -> tuple[int, dict[str, Any]]:
                body = json.dumps(payload).encode("utf-8")
                conn = http.client.HTTPConnection(host, port, timeout=10)
                try:
                    conn.request(
                        "POST",
                        path,
                        body=body,
                        headers={"Content-Type": "application/json", "Content-Length": str(len(body))},
                    )
                    r = conn.getresponse()
                    return r.status, json.loads(r.read().decode("utf-8"))
                finally:
                    conn.close()

            def _get(path: str) -> tuple[int, dict[str, Any]]:
                conn = http.client.HTTPConnection(host, port, timeout=10)
                try:
                    conn.request("GET", path)
                    r = conn.getresponse()
                    return r.status, json.loads(r.read().decode("utf-8"))
                finally:
                    conn.close()

            try:
                st0, res0 = _post("/api/packs/week1/grade", {"answers": {}, "section_index": 1})
                self.assertEqual(st0, 200)
                self.assertEqual(res0["answered"], 0)
                self.assertEqual(res0["unanswered_count"], 12)
                self.assertEqual(res0["wrong_count"], 0)
                self.assertIsNone(res0["accuracy_pct"])
                self.assertFalse(res0["session"]["recorded"])
                self.assertIsNone(res0["session"]["session_id"])
                self.assertIsNone(res0["pack_completion"])

                st_a0, ana0 = _get("/api/analytics")
                self.assertEqual(st_a0, 200)
                self.assertEqual(ana0["overview"]["sessions_completed"], 0)
                self.assertEqual(ana0["overview"]["total_questions_done"], 0)

                # 2. Partial submit (2 of 12 answered: 1 right, 1 wrong) records ONLY the 2 answered items
                st1, res1 = _post(
                    "/api/packs/week1/grade",
                    {
                        "answers": {"W1_D1_Q01": "B", "W1_D1_Q02": "D"},
                        "section_index": 1,
                        "timings": {"W1_D1_Q01": 12, "W1_D1_Q02": 20},
                    },
                )
                self.assertEqual(st1, 200)
                self.assertEqual(res1["answered"], 2)
                self.assertEqual(res1["unanswered_count"], 10)
                self.assertEqual(res1["correct_count"], 1)
                self.assertEqual(res1["wrong_count"], 1)
                self.assertAlmostEqual(float(res1["accuracy_pct"]), 50.0, places=1)
                self.assertTrue(res1["session"]["recorded"])
                self.assertIsNotNone(res1["session"]["session_id"])

                saved_hist = json.loads(hist_path.read_text(encoding="utf-8"))
                self.assertEqual(len(saved_hist["sessions"]), 1)
                self.assertEqual(len(saved_hist["sessions"][0]["items"]), 2)
                self.assertTrue(all(it["chosen"] for it in saved_hist["sessions"][0]["items"]))

                st_a1, ana1 = _get("/api/analytics")
                self.assertEqual(st_a1, 200)
                self.assertEqual(ana1["overview"]["sessions_completed"], 1)
                self.assertEqual(ana1["overview"]["total_questions_done"], 2)
                self.assertEqual(ana1["overview"]["total_correct"], 1)
                self.assertAlmostEqual(float(ana1["overview"]["overall_accuracy_pct"]), 50.0, places=1)
                self.assertEqual(ana1["recent_sessions"][0]["answered"], 2)
                self.assertEqual(ana1["recent_sessions"][0]["total"], 12)
                self.assertEqual(ana1["recent_sessions"][0]["unanswered_count"], 10)
            finally:
                httpd.shutdown()
                httpd.server_close()
                t.join(timeout=5.0)

            # 3. Legacy study_history.json containing unanswered chosen="" items is auto-filtered cleanly
            legacy_hist = {
                "version": 1,
                "sessions": [
                    {
                        "session_id": "ses_legacy_empty",
                        "timestamp": "2026-12-27T10:00:00+00:00",
                        "session_type": "pack",
                        "source_id": "week1",
                        "title": "Week 1 empty",
                        "total": 5,
                        "answered": 0,
                        "correct_count": 0,
                        "wrong_count": 5,
                        "accuracy_pct": 0.0,
                        "total_seconds": 0.0,
                        "avg_seconds": 0.0,
                        "by_part": {},
                        "items": [
                            {"qid": f"W1_D1_Q0{i}", "part": "Part 5", "dang_cau": "Từ loại", "chosen": "", "correct": "A", "is_correct": False, "seconds": None}
                            for i in range(1, 6)
                        ],
                    },
                    {
                        "session_id": "ses_legacy_partial",
                        "timestamp": "2026-12-27T11:00:00+00:00",
                        "session_type": "pack",
                        "source_id": "week1",
                        "title": "Week 1 partial",
                        "total": 10,
                        "answered": 2,
                        "correct_count": 1,
                        "wrong_count": 9,
                        "accuracy_pct": 10.0,
                        "total_seconds": 30.0,
                        "avg_seconds": 15.0,
                        "by_part": {},
                        "items": [
                            {"qid": "W1_D1_Q01", "part": "Part 5", "dang_cau": "Từ loại", "chosen": "B", "correct": "B", "is_correct": True, "seconds": 10.0},
                            {"qid": "W1_D1_Q02", "part": "Part 5", "dang_cau": "Thì động từ", "chosen": "D", "correct": "A", "is_correct": False, "seconds": 20.0},
                        ]
                        + [
                            {"qid": f"W1_D1_Q0{i}", "part": "Part 5", "dang_cau": "Giới từ", "chosen": "", "correct": "C", "is_correct": False, "seconds": None}
                            for i in range(3, 11)
                        ],
                    },
                ],
                "pack_status": {},
            }
            hist_path.write_text(json.dumps(legacy_hist), encoding="utf-8")

            ana_legacy = _analytics.build_analytics(
                plan_dir=PLAN_DIR,
                history_path=hist_path,
                error_log_path=err_log,
            )
            self.assertEqual(ana_legacy["overview"]["sessions_completed"], 1)
            self.assertEqual(ana_legacy["overview"]["total_questions_done"], 2)
            self.assertEqual(ana_legacy["overview"]["total_correct"], 1)
            self.assertAlmostEqual(float(ana_legacy["overview"]["overall_accuracy_pct"]), 50.0, places=1)
            p5_row = next(r for r in ana_legacy["by_part"] if r["part"] == "Part 5")
            self.assertEqual(p5_row["web_answered"], 2)
            self.assertEqual(p5_row["web_wrong"], 1)
            self.assertAlmostEqual(float(p5_row["web_accuracy_pct"]), 50.0, places=1)
            # Unanswered topic ("Giới từ") must not appear in weak_topics
            self.assertNotIn("Giới từ", {t["topic"] for t in ana_legacy["weak_topics"]})
            self.assertEqual(len(ana_legacy["recent_sessions"]), 1)
            self.assertEqual(ana_legacy["recent_sessions"][0]["answered"], 2)
            self.assertAlmostEqual(float(ana_legacy["recent_sessions"][0]["accuracy_pct"]), 50.0, places=1)

            comp = _analytics.get_pack_completion_map(hist_path)
            self.assertEqual(comp["week1"]["attempts"], 1)
            self.assertAlmostEqual(float(comp["week1"]["last_accuracy_pct"]), 50.0, places=1)

    def test_frontend_ui_contracts_audio_translation_part6_and_exit_button(self) -> None:
        st_js, _, body_js = self._request("/static/app.js")
        st_css, _, body_css = self._request("/static/style.css")
        st_vjs, _, body_vjs = self._request("/static/vocab.js")
        self.assertEqual((st_js, st_css, st_vjs), (200, 200, 200))

        app_js = body_js.decode("utf-8")
        style_css = body_css.decode("utf-8")
        vocab_js = body_vjs.decode("utf-8")

        # 1. Part 3/4 inline audio player always rendered (not gated behind isGroupGraded)
        self.assertNotIn("if (isGroupGraded) {\n                groupWrap.appendChild(\n                  buildInlineAudioPlayer", app_js)
        self.assertIn("pairedWithInline: true", app_js)

        # 2. Option text selectable for translation, with selection-safe click guard & clean sentence extraction
        self.assertIn(".option-text {\n  user-select: text;", style_css)
        self.assertIn(".option-key {\n  user-select: none;", style_css)
        self.assertIn(".option-text, .option-label", vocab_js)

        # 3. Part 6 blanks normalized to ---N--- without --(N)--
        self.assertIn("`---${numStr}---`", app_js)
        self.assertNotIn("`--(${numStr})--`", app_js)

        # 4. Submit button switches to exit-to-home after grading
        self.assertIn("← Thoát về màn hình chính", app_js)
        self.assertIn("syncSubmitButtonState()", app_js)


if __name__ == "__main__":
    unittest.main()
