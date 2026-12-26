"""In-process bridge to the vendored TOEIC Spaced Repetition engine (toeic_web.sr_engine).

Runs all error_log.json read/write operations directly in-process under a shared
reentrant lock so the app works identically on Linux, macOS, Windows, and inside
PyInstaller frozen executables without spawning external Python subprocesses.
"""

from __future__ import annotations

import json
import math
import os
import re
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any

from . import runtime_paths, sr_engine

DEFAULT_ERROR_LOG: Path = runtime_paths.get_default_plan_dir() / "error_log.json"
DEFAULT_SR_ENGINE: Path = Path(__file__).resolve().parent / "sr_engine.py"

DEFAULT_SUBPROCESS_TIMEOUT_SEC: float = 30.0

_PART_RE = re.compile(r"^(?:part\s*|p)?([1-7])$", re.IGNORECASE)
_VALID_RESULTS: frozenset[str] = frozenset({"correct", "wrong"})

# Shared reentrant lock coordinating all SR reads, writes, and backup imports
# across ThreadingHTTPServer threads (prevents Windows os.replace PermissionError).
_SR_WRITE_LOCK = threading.RLock()


class SREngineError(RuntimeError):
    """Raised when invoking sr_engine fails unexpectedly."""

    def __init__(
        self,
        message: str,
        *,
        returncode: int | None = None,
        stderr: str = "",
    ) -> None:
        super().__init__(message)
        self.returncode = returncode
        self.stderr = stderr


class SRValidationError(ValueError):
    """Raised when caller input fails validation or is rejected by sr_engine."""


def normalize_part(part: str) -> str:
    """Validate and canonicalize TOEIC part strings ('Part 5', 'P5', '5' -> 'Part 5')."""
    if not isinstance(part, str):
        raise SRValidationError("Field 'part' must be a string ('Part 1'..'Part 7')")
    raw = part.strip()
    match = _PART_RE.match(raw)
    if not match:
        raise SRValidationError(
            f"Invalid TOEIC part '{part}'; expected 'Part 1'..'Part 7'"
        )
    return f"Part {match.group(1)}"


def _infer_default_cause(dang_cau: str | None, part: str | None = None) -> str:
    """Infer a Vietnamese root-cause tag when logging a wrong answer without cause."""
    low = f"{dang_cau or ''} {part or ''}".lower()
    if "bẫy" in low or "part 2" in low or "hàm ý" in low:
        return "bẫy"
    if (
        "từ vựng" in low
        or "collocation" in low
        or "đồng nghĩa" in low
        or "vocab" in low
    ):
        return "thiếu từ vựng"
    if (
        "suy luận" in low
        or "chi tiết" in low
        or "part 7" in low
        or "part 3" in low
        or "part 4" in low
    ):
        return "đọc/nghe sót chi tiết"
    return "hổng ngữ pháp"


def _append_opt(cmd: list[str], flag: str, value: str) -> None:
    """Append a CLI option safely, preventing leading-hyphen flag confusion."""
    if value.startswith("-"):
        cmd.append(f"{flag}={value}")
    else:
        cmd.extend([flag, value])


def _resolve_sr_engine_path(sr_engine_path: Path | None = None) -> Path:
    path = Path(sr_engine_path) if sr_engine_path is not None else DEFAULT_SR_ENGINE
    if not path.is_file():
        raise SREngineError(f"sr_engine.py not found at {path}")
    return path


def _classify_engine_error(returncode: int, stderr: str, stdout: str) -> Exception:
    detail = (stderr or stdout).strip()
    cleaned = detail[6:].strip() if detail.startswith("Error:") else detail

    lowered = cleaned.lower()
    if "error log not found" in lowered or "no such file" in lowered:
        return FileNotFoundError(cleaned)
    if returncode == 1 and detail.startswith("Error:") and any(
        hint in lowered
        for hint in (
            "requires --part",
            "not found in error log",
            "invalid ",
            "cannot be empty",
            "must be > 0",
        )
    ):
        return SRValidationError(cleaned)
    return SREngineError(
        f"sr_engine.py failed with exit code {returncode}: {cleaned or 'no error output'}",
        returncode=returncode,
        stderr=stderr,
    )


def _run_sr_engine_json(
    args: list[str],
    *,
    sr_engine_path: Path = DEFAULT_SR_ENGINE,
    timeout: float = DEFAULT_SUBPROCESS_TIMEOUT_SEC,
) -> dict[str, Any]:
    """Legacy subprocess helper (UTF-8 safe on Windows; unused by in-process API calls)."""
    engine = _resolve_sr_engine_path(sr_engine_path)
    cmd = [sys.executable, str(engine), *args]
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        raise SREngineError(
            f"sr_engine.py timed out after {timeout:.1f}s",
            returncode=None,
            stderr=str(exc),
        ) from exc

    if proc.returncode != 0:
        raise _classify_engine_error(proc.returncode, proc.stderr, proc.stdout)

    try:
        payload = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise SREngineError(
            f"sr_engine.py returned invalid JSON: {exc}",
            returncode=proc.returncode,
            stderr=proc.stderr,
        ) from exc

    if not isinstance(payload, dict):
        raise SREngineError(
            f"sr_engine.py returned unexpected JSON type: {type(payload).__name__}",
            returncode=proc.returncode,
            stderr=proc.stderr,
        )
    return payload


def _translate_inprocess_error(exc: Exception) -> Exception:
    if isinstance(exc, (FileNotFoundError, SRValidationError, SREngineError)):
        return exc
    if isinstance(exc, (ValueError, KeyError)):
        msg = str(exc)
        lowered = msg.lower()
        if any(
            hint in lowered
            for hint in (
                "requires --part",
                "not found in error log",
                "invalid ",
                "cannot be empty",
                "must be > 0",
            )
        ):
            return SRValidationError(msg)
        return SREngineError(f"sr_engine error: {msg}")
    return SREngineError(f"sr_engine unexpected failure: {exc}")


def get_sr_status(
    error_log_path: Path = DEFAULT_ERROR_LOG,
    weekly_minutes: float = 270.0,
) -> dict[str, Any]:
    """Return combined SR summary and 7-Part dynamic weights in-process."""
    if (
        isinstance(weekly_minutes, bool)
        or not isinstance(weekly_minutes, (int, float))
        or not math.isfinite(float(weekly_minutes))
        or float(weekly_minutes) <= 0.0
    ):
        raise SRValidationError("weekly_minutes must be a finite number > 0")

    log_path = Path(error_log_path)
    try:
        with _SR_WRITE_LOCK:
            data = sr_engine.load_error_log(log_path)
            summary = sr_engine.compute_summary(data=data, as_of_date=None)
            weights = sr_engine.compute_part_weights(
                data=data, weekly_minutes=float(weekly_minutes)
            )
    except Exception as exc:
        raise _translate_inprocess_error(exc) from exc

    return {"summary": summary, "weights": weights}


def get_sr_due(
    error_log_path: Path = DEFAULT_ERROR_LOG,
    limit: int = 20,
    part: str | None = None,
) -> dict[str, Any]:
    """Return prioritized due spaced-repetition items in-process."""
    if isinstance(limit, bool) or not isinstance(limit, int) or limit < 0:
        raise SRValidationError("limit must be an integer >= 0")

    norm_part: str | None = None
    if part is not None:
        if not isinstance(part, str):
            raise SRValidationError("part must be a string ('Part 1'..'Part 7')")
        if part.strip():
            norm_part = normalize_part(part)

    log_path = Path(error_log_path)
    try:
        with _SR_WRITE_LOCK:
            data = sr_engine.load_error_log(log_path)
            return sr_engine.get_due_items(
                data=data,
                as_of_date=None,
                limit=limit,
                part_filter=norm_part,
            )
    except Exception as exc:
        raise _translate_inprocess_error(exc) from exc


def log_sr_result(
    error_log_path: Path,
    item_id: str,
    result: str,
    part: str | None = None,
    chosen: str | None = None,
    answer: str | None = None,
    dang_cau: str | None = None,
    de_bai: str | None = None,
    cause: str | None = None,
    sister: bool = False,
) -> dict[str, Any]:
    """Log a single practice or review outcome into error_log.json in-process."""
    if not isinstance(item_id, str) or not item_id.strip():
        raise SRValidationError("item_id must be a non-empty string")
    clean_id = item_id.strip()

    if not isinstance(result, str):
        raise SRValidationError("result must be 'correct' or 'wrong'")
    result_norm = result.strip().lower()
    if result_norm not in _VALID_RESULTS:
        raise SRValidationError(
            f"Invalid result '{result}'; expected 'correct' or 'wrong'"
        )

    if not isinstance(sister, bool):
        raise SRValidationError("sister must be a boolean")

    for field_name, field_val in (
        ("part", part),
        ("chosen", chosen),
        ("answer", answer),
        ("dang_cau", dang_cau),
        ("de_bai", de_bai),
        ("cause", cause),
    ):
        if field_val is not None and not isinstance(field_val, str):
            raise SRValidationError(f"Field '{field_name}' must be a string or null")

    norm_part: str | None = None
    if part is not None and part.strip():
        norm_part = normalize_part(part)

    clean_chosen = chosen.strip() if chosen is not None and chosen.strip() else None
    clean_answer = answer.strip() if answer is not None and answer.strip() else None
    clean_dang_cau = dang_cau.strip() if dang_cau is not None and dang_cau.strip() else None
    clean_de_bai = de_bai.strip() if de_bai is not None and de_bai.strip() else None

    clean_cause = cause.strip() if cause is not None else ""
    effective_cause: str | None
    if result_norm == "wrong":
        effective_cause = clean_cause or _infer_default_cause(dang_cau, norm_part)
    elif clean_cause:
        effective_cause = clean_cause
    else:
        effective_cause = None

    log_path = Path(error_log_path)
    try:
        with _SR_WRITE_LOCK:
            data = sr_engine.load_error_log(log_path)
            outcome = sr_engine.log_attempt(
                data=data,
                item_id=clean_id,
                result=result_norm,
                log_date=None,
                part=norm_part,
                dang_cau=clean_dang_cau,
                de_bai=clean_de_bai,
                chosen=clean_chosen,
                answer=clean_answer,
                cause=effective_cause,
                sister=sister,
            )
            sr_engine.save_error_log(data, log_path)
            return outcome
    except Exception as exc:
        raise _translate_inprocess_error(exc) from exc
