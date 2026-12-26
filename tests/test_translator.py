"""Unit and HTTP integration tests for toeic_web.translator and POST /api/vocab/translate.

Pure Python 3.12 stdlib; mocks all external HTTP calls and uses TemporaryDirectory
so tests are 100% deterministic offline and never mutate production data.
"""

from __future__ import annotations

import datetime as dt
import io
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

from toeic_web import parser, translator, vocab
from toeic_web.server import create_server

_REPO_ROOT = Path(__file__).resolve().parent.parent


class _FakeHTTPResponse:
    def __init__(self, payload: object, status: int = 200) -> None:
        self._raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.status = status
        self._buf = io.BytesIO(self._raw)

    def read(self, n: int = -1) -> bytes:
        return self._buf.read(n)

    def __enter__(self) -> _FakeHTTPResponse:
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        self._buf.close()


class TestTranslatorEngine(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory(prefix="toeic_translator_test_")
        self.root = Path(self.tmp_dir.name)
        self.vocab_path = self.root / "vocab_data.json"
        self.cache_path = self.root / translator.CACHE_FILENAME

    def tearDown(self) -> None:
        self.tmp_dir.cleanup()

    def test_local_deck_and_roadmap_hits_skip_network(self) -> None:
        created = vocab.create_set(title="My Deck", vocab_path=self.vocab_path)
        vocab.add_word(
            set_id=created["id"],
            word="expedite",
            meaning="đẩy nhanh tiến độ",
            phonetic="/ˈɛk.spə.daɪt/",
            pos="verb",
            example="We must expedite the shipment.",
            vocab_path=self.vocab_path,
        )

        with mock.patch.object(
            urllib.request,
            "urlopen",
            side_effect=AssertionError("Network must not be called for local hits"),
        ):
            # 1. Exact user deck hit
            res_deck = translator.translate_text(
                "  Expedite  ",
                vocab_path=self.vocab_path,
                plan_dir=parser.PLAN_DIR,
                cache_path=self.cache_path,
            )
            self.assertTrue(res_deck["translated"])
            self.assertFalse(res_deck["offline"])
            self.assertTrue(res_deck["cached"])
            self.assertEqual(res_deck["source"], "deck")
            self.assertEqual(res_deck["translation"], "đẩy nhanh tiến độ")
            self.assertEqual(res_deck["phonetic"], "/ˈɛk.spə.daɪt/")
            self.assertEqual(res_deck["pos"], "verb")
            self.assertTrue(res_deck["found_in_deck"])

            # 2. Exact TOEIC roadmap hit
            res_road = translator.translate_text(
                "reach a final decision",
                vocab_path=self.vocab_path,
                plan_dir=parser.PLAN_DIR,
                cache_path=self.cache_path,
            )
            self.assertTrue(res_road["translated"])
            self.assertEqual(res_road["source"], "roadmap")
            self.assertIn("quyết định", res_road["translation"].lower())
            self.assertFalse(res_road["found_in_deck"])

    def test_placeholder_deck_meaning_falls_through_to_online(self) -> None:
        # Word saved with placeholder meaning should still fetch real translation online
        qa = vocab.quick_add_word(
            word="serendipity",
            vocab_path=self.vocab_path,
            plan_dir=parser.PLAN_DIR,
        )
        self.assertEqual(qa["word"]["meaning"], translator._PLACEHOLDER_MEANING)

        def _fake_urlopen(req: urllib.request.Request, **kwargs: object) -> _FakeHTTPResponse:
            url = req.full_url
            if "translate.googleapis.com" in url:
                return _FakeHTTPResponse(
                    [
                        [["sự tình cờ may mắn", "serendipity", None, None, 10]],
                        [["noun", ["sự tình cờ may mắn", "duyên may"]]],
                        "en",
                    ]
                )
            if "api.dictionaryapi.dev" in url:
                return _FakeHTTPResponse(
                    [
                        {
                            "word": "serendipity",
                            "phonetics": [{"text": "/ˌsɛr.ənˈdɪp.ɪ.ti/", "audio": "https://cdn/serendipity-us.mp3"}],
                            "meanings": [
                                {
                                    "partOfSpeech": "noun",
                                    "definitions": [
                                        {
                                            "definition": "A fortunate coincidence.",
                                            "example": "Finding that book was pure serendipity.",
                                        }
                                    ],
                                }
                            ],
                        }
                    ]
                )
            raise AssertionError(f"Unexpected URL: {url}")

        with mock.patch.object(urllib.request, "urlopen", side_effect=_fake_urlopen):
            res = translator.translate_text(
                "serendipity",
                vocab_path=self.vocab_path,
                plan_dir=parser.PLAN_DIR,
                cache_path=self.cache_path,
            )

        self.assertTrue(res["translated"])
        self.assertTrue(res["found_in_deck"])
        self.assertEqual(res["source"], "online")
        self.assertEqual(res["translation"], "sự tình cờ may mắn")
        self.assertEqual(res["phonetic"], "/ˌsɛr.ənˈdɪp.ɪ.ti/")

    def test_online_google_plus_ipa_then_offline_cache_and_force_online(self) -> None:
        calls: list[str] = []

        def _fake_urlopen(req: urllib.request.Request, **kwargs: object) -> _FakeHTTPResponse:
            url = req.full_url
            calls.append(url)
            if "translate.googleapis.com" in url:
                return _FakeHTTPResponse(
                    [
                        [["bắt buộc", "mandatory", None, None, 10]],
                        [["adjective", ["bắt buộc", "có tính bắt buộc", "bắt buộc"]]],
                        "en",
                    ]
                )
            if "api.dictionaryapi.dev" in url:
                return _FakeHTTPResponse(
                    [
                        {
                            "word": "mandatory",
                            "phonetics": [
                                {"text": "/ˈmæn.də.tɔː.ri/", "audio": "https://cdn/mandatory-uk.mp3"},
                                {"text": "/ˈmæn.də.tɔːr.i/", "audio": "https://cdn/mandatory-us.mp3"},
                            ],
                            "meanings": [
                                {
                                    "partOfSpeech": "adjective",
                                    "definitions": [
                                        {
                                            "definition": "Required by law or mandate.",
                                            "example": "Attendance is mandatory for all staff.",
                                        }
                                    ],
                                }
                            ],
                        }
                    ]
                )
            raise AssertionError(f"Unexpected URL: {url}")

        with mock.patch.object(urllib.request, "urlopen", side_effect=_fake_urlopen):
            first = translator.translate_text(
                "mandatory",
                vocab_path=self.vocab_path,
                plan_dir=parser.PLAN_DIR,
                cache_path=self.cache_path,
            )

        self.assertTrue(first["translated"])
        self.assertEqual(first["source"], "online")
        self.assertEqual(first["provider"], "google_translate")
        self.assertEqual(first["translation"], "bắt buộc")
        self.assertEqual(first["phonetic"], "/ˈmæn.də.tɔːr.i/")
        self.assertEqual(first["pos"], "adjective")
        self.assertEqual(first["definitions"], [{"pos": "adjective", "meanings": ["bắt buộc", "có tính bắt buộc"]}])
        self.assertEqual(len(first["english_definitions"]), 1)
        self.assertEqual(first["example"], "Attendance is mandatory for all staff.")
        self.assertTrue(self.cache_path.is_file())

        # Second call MUST serve from persistent cache offline without hitting network
        with mock.patch.object(
            urllib.request,
            "urlopen",
            side_effect=AssertionError("Should be served from translation_cache.json"),
        ):
            second = translator.translate_text(
                "MANDATORY",
                allow_online=False,
                vocab_path=self.vocab_path,
                plan_dir=parser.PLAN_DIR,
                cache_path=self.cache_path,
            )

        self.assertTrue(second["translated"])
        self.assertTrue(second["cached"])
        self.assertEqual(second["source"], "cache")
        self.assertEqual(second["translation"], "bắt buộc")
        self.assertEqual(second["phonetic"], "/ˈmæn.də.tɔːr.i/")

        # Third call with force_online=True bypasses cache
        calls.clear()
        with mock.patch.object(urllib.request, "urlopen", side_effect=_fake_urlopen):
            third = translator.translate_text(
                "mandatory",
                force_online=True,
                vocab_path=self.vocab_path,
                plan_dir=parser.PLAN_DIR,
                cache_path=self.cache_path,
            )
        self.assertEqual(third["source"], "online")
        self.assertGreaterEqual(len(calls), 2)

    def test_google_error_falls_back_to_mymemory(self) -> None:
        def _fake_urlopen(req: urllib.request.Request, **kwargs: object) -> _FakeHTTPResponse:
            url = req.full_url
            if "translate.googleapis.com" in url:
                raise urllib.error.HTTPError(url, 429, "Too Many Requests", hdrs=None, fp=None)
            if "api.mymemory.translated.net" in url:
                return _FakeHTTPResponse(
                    {
                        "responseStatus": 200,
                        "responseData": {"translatedText": "kế hoạch dự phòng"},
                        "matches": [
                            {"translation": "kế hoạch dự phòng", "match": 1.0},
                            {"translation": "phương án dự phòng", "match": 0.85},
                            {"translation": "rác điểm thấp", "match": 0.3},
                        ],
                    }
                )
            raise AssertionError(f"Unexpected URL: {url}")

        with mock.patch.object(urllib.request, "urlopen", side_effect=_fake_urlopen):
            res = translator.translate_text(
                "contingency plan",
                vocab_path=self.vocab_path,
                plan_dir=parser.PLAN_DIR,
                cache_path=self.cache_path,
            )

        self.assertTrue(res["translated"])
        self.assertEqual(res["provider"], "mymemory")
        self.assertEqual(res["source"], "online")
        self.assertEqual(res["translation"], "kế hoạch dự phòng")
        self.assertEqual(res["definitions"][0]["meanings"], ["kế hoạch dự phòng", "phương án dự phòng"])

    def test_vietnamese_auto_direction_and_long_sentence_support(self) -> None:
        seen_urls: list[str] = []

        def _fake_urlopen(req: urllib.request.Request, **kwargs: object) -> _FakeHTTPResponse:
            seen_urls.append(req.full_url)
            if "sl=vi&tl=en" in req.full_url:
                return _FakeHTTPResponse([[["expedite the shipment", "đẩy nhanh lô hàng", None, None, 10]], None, "vi"])
            if "sl=en&tl=vi" in req.full_url:
                return _FakeHTTPResponse([[["Tất cả nhân viên phải hoàn thành khóa đào tạo.", "long", None, None, 10]], None, "en"])
            raise AssertionError(f"Unexpected URL: {req.full_url}")

        with mock.patch.object(urllib.request, "urlopen", side_effect=_fake_urlopen):
            vi_res = translator.translate_text(
                "đẩy nhanh lô hàng",
                vocab_path=self.vocab_path,
                plan_dir=parser.PLAN_DIR,
                cache_path=self.cache_path,
            )
            self.assertEqual(vi_res["source_lang"], "vi")
            self.assertEqual(vi_res["target_lang"], "en")
            self.assertEqual(vi_res["translation"], "expedite the shipment")
            self.assertFalse(any("dictionaryapi.dev" in u for u in seen_urls))

            long_en = "All employees who have worked at the company for at least six months are eligible to apply for the annual professional development stipend before Friday afternoon."
            self.assertGreater(len(long_en), 140)
            self.assertLessEqual(len(long_en), translator.MAX_TEXT_LEN)
            en_res = translator.translate_text(
                long_en,
                vocab_path=self.vocab_path,
                plan_dir=parser.PLAN_DIR,
                cache_path=self.cache_path,
            )
            self.assertTrue(en_res["translated"])
            self.assertFalse(en_res["found_in_deck"])

    def test_offline_graceful_fallback_corrupt_cache_and_eviction(self) -> None:
        # Corrupt cache file must recover silently without crashing
        self.cache_path.write_text("{corrupt json", encoding="utf-8")

        with mock.patch.object(
            urllib.request,
            "urlopen",
            side_effect=urllib.error.URLError("Name or service not known"),
        ):
            res = translator.translate_text(
                "unprecedented",
                vocab_path=self.vocab_path,
                plan_dir=parser.PLAN_DIR,
                cache_path=self.cache_path,
            )

        self.assertFalse(res["translated"])
        self.assertTrue(res["offline"])
        self.assertEqual(res["source"], "offline")
        self.assertEqual(res["provider"], "none")
        self.assertTrue(bool(res["error"]))

        # Verify cache eviction cap
        base = dt.datetime(2026, 12, 26, 10, 0, tzinfo=dt.timezone.utc)
        with mock.patch.object(translator, "MAX_CACHE_ENTRIES", 2):
            for idx, word in enumerate(("alpha", "beta", "gamma")):
                translator._save_cache_entry(
                    self.cache_path,
                    f"en:vi:{word}",
                    {"translation": f"nghĩa {word}", "cached_at": translator._utc_now_iso(base + dt.timedelta(seconds=idx))},
                    now=base + dt.timedelta(seconds=idx),
                )
        saved = json.loads(self.cache_path.read_text(encoding="utf-8"))
        self.assertEqual(len(saved["entries"]), 2)
        self.assertNotIn("en:vi:alpha", saved["entries"])
        self.assertIn("en:vi:beta", saved["entries"])
        self.assertIn("en:vi:gamma", saved["entries"])


class TestTranslatorHttpEndpoint(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory(prefix="toeic_tr_http_")
        root = Path(self.tmp_dir.name)
        self.vocab_path = root / "vocab_data.json"
        self.history_path = root / "study_history.json"
        self.error_log_path = root / "error_log.json"
        self.httpd = create_server(
            host="127.0.0.1",
            port=0,
            plan_dir=parser.PLAN_DIR,
            error_log_path=self.error_log_path,
            history_path=self.history_path,
            vocab_path=self.vocab_path,
        )
        host, port = self.httpd.server_address[:2]
        self.base_url = f"http://{host}:{port}"
        self.thread = threading.Thread(
            target=self.httpd.serve_forever,
            kwargs={"poll_interval": 0.05},
            daemon=True,
        )
        self.thread.start()
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def tearDown(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=5.0)
        self.tmp_dir.cleanup()

    def _post(self, path: str, payload: dict[str, object]) -> tuple[int, dict[str, object]]:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            f"{self.base_url}{path}",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with self.opener.open(req, timeout=5) as resp:
                return int(resp.status), json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return int(exc.code), json.loads(exc.read().decode("utf-8"))

    def test_translate_endpoint_methods_validation_and_packaging(self) -> None:
        # GET is rejected with 405
        req_get = urllib.request.Request(f"{self.base_url}/api/vocab/translate", method="GET")
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.opener.open(req_get, timeout=5)
        self.assertEqual(ctx.exception.code, 405)
        self.assertEqual(ctx.exception.headers.get("Allow"), "POST")

        # Validation errors -> 400
        for bad_payload in (
            {"text": ""},
            {"text": "   "},
            {"text": "a" * (translator.MAX_TEXT_LEN + 1)},
            {"text": 123},
            {"text": "hello", "source_lang": "fr"},
            {"text": "hello", "source_lang": "en", "target_lang": "en"},
            {"text": "hello", "allow_online": "yes"},
            {"text": "hello", "force_online": 1},
        ):
            status, body = self._post("/api/vocab/translate", bad_payload)
            self.assertEqual(status, 400, f"Expected 400 for {bad_payload!r}, got {status}: {body}")

        # Valid roadmap lookup offline -> 200
        status_ok, data_ok = self._post(
            "/api/vocab/translate",
            {"text": "meet a deadline", "allow_online": False},
        )
        self.assertEqual(status_ok, 200)
        self.assertTrue(data_ok["translated"])
        self.assertEqual(data_ok["source"], "roadmap")

        # Valid online mocked lookup -> 200 + persists cache in temp dir (not repo)
        def _fake_online(*args: object, **kwargs: object) -> dict[str, object]:
            return {
                "provider": "google_translate",
                "translation": "phân bổ nguồn lực",
                "phonetic": "",
                "pos": "verb",
                "example": "",
                "definitions": [{"pos": "verb", "meanings": ["phân bổ nguồn lực"]}],
                "english_definitions": [],
            }

        with mock.patch.object(translator, "_lookup_online", side_effect=_fake_online):
            st_on, data_on = self._post("/api/vocab/translate", {"text": "allocate resources"})
        self.assertEqual(st_on, 200)
        self.assertTrue(data_on["translated"])
        self.assertEqual(data_on["translation"], "phân bổ nguồn lực")
        self.assertTrue((self.vocab_path.parent / translator.CACHE_FILENAME).is_file())

        # Windows PyInstaller spec must include toeic_web.translator
        spec_text = (_REPO_ROOT / "packaging" / "windows" / "toeic_study.spec").read_text(encoding="utf-8")
        self.assertIn('"toeic_web.translator"', spec_text)


if __name__ == "__main__":
    unittest.main()
