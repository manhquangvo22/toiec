"""Layered offline-first English/Vietnamese translator and IPA dictionary engine.

Pure Python 3.12 standard library (reuses ``cloud_sync._build_ssl_context`` so HTTPS
works reliably across Linux, Windows PyInstaller EXE, and Android Chaquopy APK).

Resolution order:
1. Local deck & TOEIC roadmap exact lookup (0ms, 100% offline).
2. Local persistent translation cache ``translation_cache.json`` (0ms, 100% offline).
3. Online providers (Google Translate public endpoint with MyMemory fallback +
   parallel Free Dictionary API lookup for single-word English IPA/examples),
   persisted back to ``translation_cache.json`` via atomic JSON writes.
4. Graceful offline response (never raises 500 when disconnected).
"""

from __future__ import annotations

import concurrent.futures
import datetime as dt
import json
import re
import ssl
import sys
import threading
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from . import cloud_sync, parser as toeic_parser, runtime_paths, vocab

CACHE_FILENAME: str = "translation_cache.json"
DEFAULT_CACHE_PATH: Path = vocab.DEFAULT_VOCAB_PATH.parent / CACHE_FILENAME

MAX_TEXT_LEN: int = 300
MAX_REMOTE_BYTES: int = 256 * 1024  # 256 KiB per remote response
DEFAULT_TIMEOUT_SECONDS: float = 5.0
MAX_CACHE_ENTRIES: int = 2000

ALLOWED_LANGS: frozenset[str] = frozenset({"auto", "en", "vi"})

GOOGLE_TRANSLATE_URL: str = "https://translate.googleapis.com/translate_a/single"
MYMEMORY_TRANSLATE_URL: str = "https://api.mymemory.translated.net/get"
FREE_DICTIONARY_BASE_URL: str = "https://api.dictionaryapi.dev/api/v2/entries/en"

_PLACEHOLDER_MEANING: str = "Từ mới từ bài luyện TOEIC (bấm sửa để thêm nghĩa)"
_WS_RE = re.compile(r"\s+")
_HEADWORD_RE = re.compile(r"^[A-Za-z]+(?:[-'][A-Za-z]+)*$")
_VI_DIACRITIC_RE = re.compile(
    r"[ăâđêôơưĂÂĐÊÔƠƯ"
    r"àáảãạằắẳẵặầấẩẫậ"
    r"èéẻẽẹềếểễệ"
    r"ìíỉĩị"
    r"òóỏõọồốổỗộờớởỡợ"
    r"ùúủũụừứửữự"
    r"ỳýỷỹỵ"
    r"ÀÁẢÃẠẰẮẲẴẶẦẤẨẪẬ"
    r"ÈÉẺẼẸỀẾỂỄỆ"
    r"ÌÍỈĨỊ"
    r"ÒÓỎÕỌỒỐỔỖỘỜỚỞỠỢ"
    r"ÙÚỦŨỤỪỨỬỮỰ"
    r"ỲÝỶỸỴ]"
)

_CACHE_LOCKS_GUARD = threading.Lock()
_CACHE_LOCKS: dict[Path, threading.Lock] = {}
_CACHE_MEM: dict[Path, tuple[int, int, dict[str, Any]]] = {}


class _ProviderError(Exception):
    """Internal error raised when a remote translation/dictionary provider fails."""


def _get_cache_lock(cache_path: Path) -> threading.Lock:
    resolved = cache_path.resolve()
    with _CACHE_LOCKS_GUARD:
        lock = _CACHE_LOCKS.get(resolved)
        if lock is None:
            lock = threading.Lock()
            _CACHE_LOCKS[resolved] = lock
        return lock


def _utc_now_iso(now: dt.datetime | None = None) -> str:
    stamp = now or dt.datetime.now(dt.timezone.utc)
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=dt.timezone.utc)
    return stamp.astimezone(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def clean_query_text(raw: Any) -> str:
    """Validate and normalize text to translate."""
    if not isinstance(raw, str):
        raise ValueError("Field 'text' must be a string")
    cleaned = _WS_RE.sub(" ", unicodedata.normalize("NFKC", raw)).strip()
    if "\x00" in cleaned:
        raise ValueError("Field 'text' contains invalid control characters")
    if not cleaned:
        raise ValueError("Field 'text' cannot be empty")
    if len(cleaned) > MAX_TEXT_LEN:
        raise ValueError(f"Đoạn văn bản cần dịch tối đa {MAX_TEXT_LEN} ký tự")
    return cleaned


def resolve_language_pair(
    text: str,
    source_lang: Any = "auto",
    target_lang: Any = "auto",
) -> tuple[str, str]:
    """Resolve (source_lang, target_lang) using Vietnamese diacritic detection."""
    if source_lang is not None and not isinstance(source_lang, str):
        raise ValueError("Field 'source_lang' must be a string")
    if target_lang is not None and not isinstance(target_lang, str):
        raise ValueError("Field 'target_lang' must be a string")
    src = (source_lang or "auto").strip().lower()
    tgt = (target_lang or "auto").strip().lower()
    if src not in ALLOWED_LANGS:
        raise ValueError(f"Ngôn ngữ nguồn không hỗ trợ: {source_lang!r}")
    if tgt not in ALLOWED_LANGS:
        raise ValueError(f"Ngôn ngữ đích không hỗ trợ: {target_lang!r}")

    if src == "auto":
        resolved_src = "vi" if _VI_DIACRITIC_RE.search(text) else "en"
    else:
        resolved_src = src

    if tgt == "auto":
        resolved_tgt = "en" if resolved_src == "vi" else "vi"
    else:
        resolved_tgt = tgt

    if resolved_src == resolved_tgt:
        raise ValueError("Ngôn ngữ nguồn và ngôn ngữ đích phải khác nhau")
    return resolved_src, resolved_tgt


def is_english_headword(text: str) -> bool:
    """Return True when text is a single English headword suitable for IPA lookup."""
    return len(text) <= 45 and bool(_HEADWORD_RE.fullmatch(text))


def _cache_key(source_lang: str, target_lang: str, text: str) -> str:
    return f"{source_lang}:{target_lang}:{vocab.normalize_word(text)}"


def _empty_cache(now: dt.datetime | None = None) -> dict[str, Any]:
    return {
        "version": 1,
        "updated_at": _utc_now_iso(now),
        "entries": {},
    }


def _load_cache_unlocked(cache_path: Path) -> dict[str, Any]:
    resolved = cache_path.resolve()
    try:
        st = resolved.stat()
    except OSError:
        _CACHE_MEM.pop(resolved, None)
        return _empty_cache()

    cached_mem = _CACHE_MEM.get(resolved)
    if cached_mem is not None and cached_mem[0] == st.st_mtime_ns and cached_mem[1] == st.st_size:
        return cached_mem[2]

    try:
        raw = json.loads(resolved.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        print(f"[translator] Resetting unreadable cache {resolved}: {exc}", file=sys.stderr)
        _CACHE_MEM.pop(resolved, None)
        return _empty_cache()

    if not isinstance(raw, dict) or not isinstance(raw.get("entries"), dict):
        _CACHE_MEM.pop(resolved, None)
        return _empty_cache()

    clean_entries: dict[str, dict[str, Any]] = {}
    for key, val in raw["entries"].items():
        if isinstance(key, str) and isinstance(val, dict) and isinstance(val.get("translation"), str) and val["translation"].strip():
            clean_entries[key] = val

    store = {
        "version": 1,
        "updated_at": str(raw.get("updated_at") or _utc_now_iso()),
        "entries": clean_entries,
    }
    _CACHE_MEM[resolved] = (st.st_mtime_ns, st.st_size, store)
    return store


def _save_cache_entry(
    cache_path: Path,
    key: str,
    entry: dict[str, Any],
    *,
    now: dt.datetime | None = None,
) -> None:
    resolved = cache_path.resolve()
    with _get_cache_lock(resolved):
        store = _load_cache_unlocked(resolved)
        entries = dict(store["entries"])
        entries[key] = entry
        if len(entries) > MAX_CACHE_ENTRIES:
            ordered = sorted(
                entries.items(),
                key=lambda kv: str(kv[1].get("cached_at") or ""),
                reverse=True,
            )
            entries = dict(ordered[:MAX_CACHE_ENTRIES])
        store = {
            "version": 1,
            "updated_at": _utc_now_iso(now),
            "entries": entries,
        }
        try:
            runtime_paths.atomic_write_json(resolved, store)
            st = resolved.stat()
            _CACHE_MEM[resolved] = (st.st_mtime_ns, st.st_size, store)
        except OSError as exc:
            print(f"[translator] Unable to persist cache {resolved}: {exc}", file=sys.stderr)


def _http_get_json(
    url: str,
    *,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    ssl_context: ssl.SSLContext | None = None,
) -> Any:
    parsed = urllib.parse.urlsplit(url)
    scheme = parsed.scheme.lower()
    if scheme not in {"https", "http"}:
        raise _ProviderError(f"Unsupported URL scheme: {scheme!r}")

    req = urllib.request.Request(
        url,
        headers={
            "Accept": "application/json, text/plain, */*",
            "User-Agent": "TOEIC-Study/1.1",
        },
        method="GET",
    )
    ctx = (ssl_context or cloud_sync._build_ssl_context()) if scheme == "https" else None

    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            raw = resp.read(MAX_REMOTE_BYTES + 1)
            if len(raw) > MAX_REMOTE_BYTES:
                raise _ProviderError("Remote translation response exceeded size cap")
            return json.loads(raw.decode("utf-8"))
    except (
        urllib.error.HTTPError,
        urllib.error.URLError,
        TimeoutError,
        OSError,
        UnicodeDecodeError,
        json.JSONDecodeError,
    ) as exc:
        raise _ProviderError(str(exc)) from exc


def _fetch_google_translate(
    text: str,
    source_lang: str,
    target_lang: str,
    *,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    ssl_context: ssl.SSLContext | None = None,
) -> dict[str, Any]:
    params = urllib.parse.urlencode(
        [
            ("client", "gtx"),
            ("sl", source_lang),
            ("tl", target_lang),
            ("dt", "t"),
            ("dt", "bd"),
            ("dt", "rm"),
            ("q", text),
        ]
    )
    url = f"{GOOGLE_TRANSLATE_URL}?{params}"
    data = _http_get_json(url, timeout=timeout, ssl_context=ssl_context)
    if not isinstance(data, list) or not data or not isinstance(data[0], list):
        raise _ProviderError("Unexpected Google Translate payload")

    segments: list[str] = []
    for seg in data[0]:
        if isinstance(seg, list) and seg and isinstance(seg[0], str):
            segments.append(seg[0])
    translation = _WS_RE.sub(" ", "".join(segments)).strip()
    if not translation:
        raise _ProviderError("Empty translation from Google Translate")

    definitions: list[dict[str, Any]] = []
    if len(data) > 1 and isinstance(data[1], list):
        for group in data[1]:
            if (
                not isinstance(group, list)
                or len(group) < 2
                or not isinstance(group[0], str)
                or not isinstance(group[1], list)
            ):
                continue
            pos = vocab.normalize_pos(group[0])
            meanings: list[str] = []
            seen: set[str] = set()
            for item in group[1]:
                if not isinstance(item, str):
                    continue
                clean_m = _WS_RE.sub(" ", item).strip()
                norm_m = clean_m.casefold()
                if clean_m and norm_m not in seen:
                    seen.add(norm_m)
                    meanings.append(clean_m)
                if len(meanings) >= 6:
                    break
            if meanings:
                definitions.append({"pos": pos, "meanings": meanings})
            if len(definitions) >= 4:
                break

    primary_pos = definitions[0]["pos"] if definitions else ""
    return {
        "provider": "google_translate",
        "translation": translation,
        "pos": primary_pos,
        "definitions": definitions,
    }


def _fetch_mymemory_translate(
    text: str,
    source_lang: str,
    target_lang: str,
    *,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    ssl_context: ssl.SSLContext | None = None,
) -> dict[str, Any]:
    params = urllib.parse.urlencode(
        {
            "q": text,
            "langpair": f"{source_lang}|{target_lang}",
        }
    )
    url = f"{MYMEMORY_TRANSLATE_URL}?{params}"
    data = _http_get_json(url, timeout=timeout, ssl_context=ssl_context)
    if not isinstance(data, dict):
        raise _ProviderError("Unexpected MyMemory payload")

    status = data.get("responseStatus")
    if status not in (200, "200"):
        raise _ProviderError(f"MyMemory returned status {status!r}")

    resp_data = data.get("responseData")
    if not isinstance(resp_data, dict):
        raise _ProviderError("MyMemory missing responseData")

    translation = _WS_RE.sub(" ", str(resp_data.get("translatedText") or "")).strip()
    if not translation or "MYMEMORY WARNING" in translation.upper():
        raise _ProviderError("MyMemory returned empty or rate-limited translation")

    alts: list[str] = [translation]
    seen: set[str] = {translation.casefold()}
    raw_matches = data.get("matches")
    if isinstance(raw_matches, list):
        for match in raw_matches:
            if not isinstance(match, dict):
                continue
            cand = _WS_RE.sub(" ", str(match.get("translation") or "")).strip()
            score = match.get("match")
            if isinstance(score, (int, float)) and score < 0.7:
                continue
            norm_c = cand.casefold()
            if cand and norm_c not in seen and "MYMEMORY WARNING" not in cand.upper():
                seen.add(norm_c)
                alts.append(cand)
            if len(alts) >= 4:
                break

    definitions = [{"pos": "", "meanings": alts}] if len(alts) > 1 else []
    return {
        "provider": "mymemory",
        "translation": translation,
        "pos": "",
        "definitions": definitions,
    }


def _fetch_free_dictionary(
    word: str,
    *,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    ssl_context: ssl.SSLContext | None = None,
) -> dict[str, Any]:
    url = f"{FREE_DICTIONARY_BASE_URL}/{urllib.parse.quote(word.lower(), safe='')}"
    data = _http_get_json(url, timeout=timeout, ssl_context=ssl_context)
    if not isinstance(data, list) or not data:
        raise _ProviderError("Empty Free Dictionary payload")

    phonetic = ""
    fallback_phonetic = ""
    pos = ""
    example = ""
    english_definitions: list[dict[str, str]] = []

    for entry in data:
        if not isinstance(entry, dict):
            continue
        raw_phonetics = entry.get("phonetics")
        if isinstance(raw_phonetics, list):
            for ph in raw_phonetics:
                if not isinstance(ph, dict):
                    continue
                ph_text = str(ph.get("text") or "").strip()
                if not ph_text:
                    continue
                audio_url = str(ph.get("audio") or "").lower()
                if not fallback_phonetic:
                    fallback_phonetic = ph_text
                if "-us." in audio_url or "-us-" in audio_url:
                    phonetic = ph_text
                    break
        if not fallback_phonetic:
            top_ph = str(entry.get("phonetic") or "").strip()
            if top_ph:
                fallback_phonetic = top_ph

        raw_meanings = entry.get("meanings")
        if isinstance(raw_meanings, list):
            for m in raw_meanings:
                if not isinstance(m, dict):
                    continue
                m_pos = vocab.normalize_pos(m.get("partOfSpeech"))
                if m_pos and not pos:
                    pos = m_pos
                raw_defs = m.get("definitions")
                if not isinstance(raw_defs, list):
                    continue
                for d in raw_defs:
                    if not isinstance(d, dict):
                        continue
                    def_text = _WS_RE.sub(" ", str(d.get("definition") or "")).strip()
                    ex_text = _WS_RE.sub(" ", str(d.get("example") or "")).strip()
                    if ex_text and not example:
                        example = ex_text[:260]
                    if def_text and len(english_definitions) < 2:
                        english_definitions.append(
                            {
                                "pos": m_pos,
                                "definition": def_text[:240],
                                "example": ex_text[:240],
                            }
                        )

    return {
        "phonetic": phonetic or fallback_phonetic,
        "pos": pos,
        "example": example,
        "english_definitions": english_definitions,
    }


def _lookup_online(
    text: str,
    source_lang: str,
    target_lang: str,
    *,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    ssl_context: ssl.SSLContext | None = None,
) -> dict[str, Any] | None:
    """Query online translation (+ parallel IPA dictionary for English headwords)."""

    def _run_translate() -> dict[str, Any] | None:
        try:
            return _fetch_google_translate(
                text,
                source_lang,
                target_lang,
                timeout=timeout,
                ssl_context=ssl_context,
            )
        except _ProviderError:
            pass
        try:
            return _fetch_mymemory_translate(
                text,
                source_lang,
                target_lang,
                timeout=timeout,
                ssl_context=ssl_context,
            )
        except _ProviderError:
            return None

    def _run_dict() -> dict[str, Any] | None:
        try:
            return _fetch_free_dictionary(
                text,
                timeout=timeout,
                ssl_context=ssl_context,
            )
        except _ProviderError:
            return None

    want_dict = source_lang == "en" and is_english_headword(text)
    if want_dict:
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            fut_tr = pool.submit(_run_translate)
            fut_dict = pool.submit(_run_dict)
            tr_res = fut_tr.result()
            dict_res = fut_dict.result()
    else:
        tr_res = _run_translate()
        dict_res = None

    if tr_res is None:
        return None

    phonetic = str((dict_res or {}).get("phonetic") or "")
    pos = str(tr_res.get("pos") or (dict_res or {}).get("pos") or "")
    example = str((dict_res or {}).get("example") or "")
    english_definitions = list((dict_res or {}).get("english_definitions") or [])
    definitions = list(tr_res.get("definitions") or [])
    if not definitions and tr_res["translation"]:
        definitions = [{"pos": pos, "meanings": [tr_res["translation"]]}]

    return {
        "provider": tr_res["provider"],
        "translation": tr_res["translation"],
        "phonetic": phonetic,
        "pos": pos,
        "example": example,
        "definitions": definitions,
        "english_definitions": english_definitions,
    }


def _provider_label(provider: str) -> str:
    if provider == "google_translate":
        return "Google Translate"
    if provider == "mymemory":
        return "MyMemory Translate"
    return "Dịch trực tuyến"


def translate_text(
    text: str,
    *,
    source_lang: str = "auto",
    target_lang: str = "auto",
    allow_online: bool = True,
    force_online: bool = False,
    vocab_path: Path = vocab.DEFAULT_VOCAB_PATH,
    plan_dir: Path = toeic_parser.PLAN_DIR,
    cache_path: Path | None = None,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    ssl_context: ssl.SSLContext | None = None,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    """Translate a word, phrase, or short sentence using local-first + online fallback."""
    if not isinstance(allow_online, bool):
        raise ValueError("Field 'allow_online' must be a boolean")
    if not isinstance(force_online, bool):
        raise ValueError("Field 'force_online' must be a boolean")

    clean_text = clean_query_text(text)
    resolved_src, resolved_tgt = resolve_language_pair(clean_text, source_lang, target_lang)
    norm_text = vocab.normalize_word(clean_text)

    # Always inspect local deck / roadmap for short phrases so UI knows deck membership
    hint: dict[str, Any] = {
        "found_in_deck": False,
        "existing_word": None,
        "suggestions": [],
    }
    if len(clean_text) <= 140:
        hint = vocab.lookup_word_hint(clean_text, vocab_path=vocab_path, plan_dir=plan_dir)

    found_in_deck = bool(hint.get("found_in_deck"))
    existing_word = hint.get("existing_word")
    suggestions = list(hint.get("suggestions") or [])

    base_meta: dict[str, Any] = {
        "text": clean_text,
        "source_lang": resolved_src,
        "target_lang": resolved_tgt,
        "found_in_deck": found_in_deck,
        "existing_word": existing_word,
        "suggestions": suggestions,
    }

    # Layer 1A: Exact match in user's vocabulary deck or TOEIC roadmap (EN -> VI)
    if not force_online and resolved_src == "en" and resolved_tgt == "vi":
        if isinstance(existing_word, dict):
            deck_meaning = str(existing_word.get("meaning") or "").strip()
            if deck_meaning and deck_meaning != _PLACEHOLDER_MEANING:
                deck_pos = str(existing_word.get("pos") or "")
                return {
                    **base_meta,
                    "translated": True,
                    "offline": False,
                    "cached": True,
                    "provider": "deck",
                    "source": "deck",
                    "source_label": f"Kho từ: {existing_word.get('set_title') or 'Bộ từ của bạn'}",
                    "translation": deck_meaning,
                    "phonetic": str(existing_word.get("phonetic") or ""),
                    "pos": deck_pos,
                    "example": str(existing_word.get("example") or ""),
                    "definitions": [{"pos": deck_pos, "meanings": [deck_meaning]}],
                    "english_definitions": [],
                    "error": "",
                }

        for sugg in suggestions:
            if not isinstance(sugg, dict):
                continue
            s_word = str(sugg.get("word") or "")
            s_meaning = str(sugg.get("meaning") or "").strip()
            if vocab.normalize_word(s_word) == norm_text and s_meaning and s_meaning != _PLACEHOLDER_MEANING:
                s_pos = str(sugg.get("pos") or "")
                return {
                    **base_meta,
                    "translated": True,
                    "offline": False,
                    "cached": True,
                    "provider": "roadmap",
                    "source": "roadmap",
                    "source_label": str(sugg.get("source") or "Sổ tay TOEIC"),
                    "translation": s_meaning,
                    "phonetic": str(sugg.get("phonetic") or ""),
                    "pos": s_pos,
                    "example": str(sugg.get("example") or ""),
                    "definitions": [{"pos": s_pos, "meanings": [s_meaning]}],
                    "english_definitions": [],
                    "error": "",
                }

    # Layer 1B: Persistent local translation cache
    resolved_cache = (
        Path(cache_path).resolve()
        if cache_path is not None
        else (Path(vocab_path).resolve().parent / CACHE_FILENAME)
    )
    key = _cache_key(resolved_src, resolved_tgt, clean_text)

    if not force_online:
        with _get_cache_lock(resolved_cache):
            cache_store = _load_cache_unlocked(resolved_cache)
            hit = cache_store["entries"].get(key)
        if isinstance(hit, dict) and str(hit.get("translation") or "").strip():
            return {
                **base_meta,
                "translated": True,
                "offline": False,
                "cached": True,
                "provider": str(hit.get("provider") or "cache"),
                "source": "cache",
                "source_label": "Bộ nhớ đệm offline",
                "translation": str(hit.get("translation") or ""),
                "phonetic": str(hit.get("phonetic") or ""),
                "pos": str(hit.get("pos") or ""),
                "example": str(hit.get("example") or ""),
                "definitions": list(hit.get("definitions") or []),
                "english_definitions": list(hit.get("english_definitions") or []),
                "error": "",
            }

    # Layer 2: Online translation + optional IPA enrichment
    if allow_online:
        online = _lookup_online(
            clean_text,
            resolved_src,
            resolved_tgt,
            timeout=timeout,
            ssl_context=ssl_context,
        )
        if online is not None:
            cache_entry = {
                "text": clean_text,
                "source_lang": resolved_src,
                "target_lang": resolved_tgt,
                "translation": online["translation"],
                "phonetic": online["phonetic"],
                "pos": online["pos"],
                "example": online["example"],
                "definitions": online["definitions"],
                "english_definitions": online["english_definitions"],
                "provider": online["provider"],
                "cached_at": _utc_now_iso(now),
            }
            _save_cache_entry(resolved_cache, key, cache_entry, now=now)
            return {
                **base_meta,
                "translated": True,
                "offline": False,
                "cached": False,
                "provider": online["provider"],
                "source": "online",
                "source_label": _provider_label(online["provider"]),
                "translation": online["translation"],
                "phonetic": online["phonetic"],
                "pos": online["pos"],
                "example": online["example"],
                "definitions": online["definitions"],
                "english_definitions": online["english_definitions"],
                "error": "",
            }

    # Layer 3: Graceful offline / unavailable fallback
    return {
        **base_meta,
        "translated": False,
        "offline": True,
        "cached": False,
        "provider": "none",
        "source": "offline",
        "source_label": "Chưa có kết nối mạng" if allow_online else "Chế độ offline",
        "translation": "",
        "phonetic": "",
        "pos": "",
        "example": "",
        "definitions": [],
        "english_definitions": [],
        "error": (
            "Không thể dịch trực tuyến (mất mạng hoặc quá thời gian). "
            "Bạn vẫn có thể bấm '+ Thêm từ mới' để tự nhập nghĩa."
            if allow_online
            else "Chưa có từ này trong kho từ cục bộ hoặc bộ nhớ đệm offline."
        ),
    }
