"""Single source of truth for bundling read-only TOEIC Study assets across platforms.

Pure Python 3.12 standard library. Consumed by:
- Windows PyInstaller spec (`packaging/windows/toeic_study.spec`)
- Automated packaging & frozen-bundle tests (`tests/test_windows_packaging.py`)
- Android APK asset staging (Phase 3)

Build variants:
- ``full``: includes all study assets plus reference PDFs in ``toeic_plan/sources/*.pdf``.
- ``lite``: includes 100% of interactive packs (Markdown + all JSON ETS packs),
  Part 1 images, embedded MP3 audio players, Markdown sources, docs, and seed metadata,
  excluding only large reference PDFs (``sources/*.pdf``).
"""

from __future__ import annotations

import shutil
from pathlib import Path

VALID_VARIANTS: frozenset[str] = frozenset({"full", "lite"})
EXCLUDED_PLAN_ROOT_FILES: frozenset[str] = frozenset(
    {
        "qa_audit.py",
        "quick_study.py",
        "normalized_errors.csv",
    }
)


def normalize_variant(variant: str) -> str:
    norm = (variant or "full").strip().lower()
    if norm not in VALID_VARIANTS:
        raise ValueError(
            f"Unsupported build variant '{variant}'; expected one of {sorted(VALID_VARIANTS)}"
        )
    return norm


def collect_bundle_entries(
    repo_root: Path,
    *,
    variant: str = "full",
) -> list[tuple[Path, str]]:
    """Return sorted ``(source_file, dest_dir_posix)`` pairs for the requested variant."""
    root = Path(repo_root).resolve()
    norm_variant = normalize_variant(variant)
    include_pdfs = norm_variant != "lite"

    entries: list[tuple[Path, str]] = []

    # 1. Static web UI assets (HTML/CSS/JS/icons + part1_images/*)
    static_dir = root / "toeic_web" / "static"
    if not static_dir.is_dir():
        raise FileNotFoundError(f"Missing static assets directory: {static_dir}")
    for path in sorted(static_dir.rglob("*")):
        if path.is_file():
            rel_parent = path.relative_to(root).parent.as_posix()
            entries.append((path, rel_parent))

    # 2. Bundled TOEIC curriculum, exercises, answers, JSON packs, audio players & sources
    plan_dir = root / "toeic_plan"
    if not plan_dir.is_dir():
        raise FileNotFoundError(f"Missing study plan directory: {plan_dir}")

    for path in sorted(plan_dir.iterdir()):
        if path.name == "__pycache__" or path.name in EXCLUDED_PLAN_ROOT_FILES:
            continue
        if path.is_file():
            entries.append((path, "toeic_plan"))

    packs_dir = plan_dir / "packs"
    if packs_dir.is_dir():
        for path in sorted(packs_dir.glob("*.json")):
            if path.is_file():
                entries.append((path, "toeic_plan/packs"))

    audio_dir = plan_dir / "audio_players"
    if audio_dir.is_dir():
        for path in sorted(audio_dir.glob("*.html")):
            if path.is_file():
                entries.append((path, "toeic_plan/audio_players"))

    sources_dir = plan_dir / "sources"
    if sources_dir.is_dir():
        for path in sorted(sources_dir.iterdir()):
            if not path.is_file():
                continue
            suf = path.suffix.lower()
            if suf == ".md" or (suf == ".pdf" and include_pdfs):
                entries.append((path, "toeic_plan/sources"))

    # 3. Built-in seed vocabulary data for first run
    vocab_seed = root / "toeic_web" / "vocab_data.json"
    if vocab_seed.is_file():
        entries.append((vocab_seed, "toeic_web"))

    return entries


def collect_pyinstaller_datas(
    repo_root: Path,
    *,
    variant: str = "full",
) -> list[tuple[str, str]]:
    """Return PyInstaller ``datas`` tuples with OS-native destination directory strings."""
    return [
        (str(src), str(Path(dest_posix)))
        for src, dest_posix in collect_bundle_entries(repo_root, variant=variant)
    ]


def materialize_bundle(
    repo_root: Path,
    dest_root: Path,
    *,
    variant: str = "full",
) -> dict[str, int]:
    """Copy all manifest assets into ``dest_root`` preserving relative bundle layout."""
    out_root = Path(dest_root).resolve()
    out_root.mkdir(parents=True, exist_ok=True)
    entries = collect_bundle_entries(repo_root, variant=variant)

    total_bytes = 0
    for src, dest_posix in entries:
        target_dir = out_root / Path(dest_posix)
        target_dir.mkdir(parents=True, exist_ok=True)
        target_file = target_dir / src.name
        shutil.copy2(src, target_file)
        total_bytes += src.stat().st_size

    return {"files": len(entries), "bytes": total_bytes}
