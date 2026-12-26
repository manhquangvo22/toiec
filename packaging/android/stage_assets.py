#!/usr/bin/env python3
"""Stage TOEIC Study Python sources, offline bundle zip, and launcher PNG icons for Android APK.

Pure Python 3.12 standard library (uses Pillow for sharper icons when available, with pure-stdlib
fallback). Consumes ``toeic_web.bundle_manifest`` so Windows and Android stay 100% in sync.

Usage:
    python3 packaging/android/stage_assets.py --variant lite
    python3 packaging/android/stage_assets.py --variant full
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import shutil
import sys
import zipfile
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from toeic_web.bundle_manifest import collect_bundle_entries, normalize_variant


def _load_ico_fallback_renderer():
    ico_path = REPO_ROOT / "packaging" / "windows" / "generate_ico.py"
    spec = importlib.util.spec_from_file_location("_toeic_generate_ico", ico_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Unable to load icon generator from {ico_path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod._render_rgba_fallback

ANDROID_DIR = Path(__file__).resolve().parent
_FIXED_ZIP_TIME = (2026, 1, 1, 0, 0, 0)

ANDROID_ICON_DENSITIES: tuple[tuple[str, int], ...] = (
    ("mipmap-mdpi", 48),
    ("mipmap-hdpi", 72),
    ("mipmap-xhdpi", 96),
    ("mipmap-xxhdpi", 144),
    ("mipmap-xxxhdpi", 192),
)


def _render_icon_png(size: int) -> bytes:
    """Render a crisp TOEIC Study launcher PNG at the requested pixel size."""
    try:
        from io import BytesIO
        from PIL import Image, ImageDraw, ImageFont

        base = 512
        img = Image.new("RGBA", (base, base), (0, 0, 0, 0))
        grad = Image.new("RGBA", (base, base), (0, 0, 0, 0))
        g_px = grad.load()
        for y in range(base):
            for x in range(base):
                t = (x + y) / (2.0 * (base - 1))
                r = int(37 + (29 - 37) * t)
                g = int(99 + (78 - 99) * t)
                b = int(235 + (216 - 235) * t)
                g_px[x, y] = (r, g, b, 255)

        mask = Image.new("L", (base, base), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, base - 1, base - 1), radius=112, fill=255)
        img.paste(grad, (0, 0), mask)

        overlay = Image.new("RGBA", (base, base), (0, 0, 0, 0))
        od = ImageDraw.Draw(overlay)
        od.rounded_rectangle(
            (72, 88, base - 72, base - 88),
            radius=56,
            fill=(255, 255, 255, 36),
            outline=(255, 255, 255, 76),
            width=8,
        )
        od.rounded_rectangle((132, 304, base - 132, 378), radius=36, fill=(34, 197, 94, 255))
        img = Image.alpha_composite(img, overlay)
        draw = ImageDraw.Draw(img)

        font_candidates = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        ]
        font_path = next((p for p in font_candidates if Path(p).is_file()), None)
        if font_path:
            title_font = ImageFont.truetype(font_path, 110)
            sub_font = ImageFont.truetype(font_path, 42)
        else:
            title_font = ImageFont.load_default()
            sub_font = ImageFont.load_default()

        draw.text((base / 2, 214), "TOEIC", fill=(255, 255, 255, 255), font=title_font, anchor="mm")
        draw.text((base / 2, 342), "7 PARTS", fill=(255, 255, 255, 255), font=sub_font, anchor="mm")

        resized = img.resize((size, size), Image.Resampling.LANCZOS)
        buf = BytesIO()
        resized.save(buf, format="PNG", optimize=True)
        return buf.getvalue()
    except ImportError:
        render_fallback = _load_ico_fallback_renderer()
        return render_fallback(size)


def stage_android_project(
    repo_root: Path = REPO_ROOT,
    android_root: Path = ANDROID_DIR,
    *,
    variant: str = "lite",
) -> dict[str, Any]:
    """Stage Python sources, deterministic ``toeic_bundle.zip``, fingerprint, and launcher icons."""
    root = Path(repo_root).resolve()
    android = Path(android_root).resolve()
    norm_variant = normalize_variant(variant)

    main_dir = android / "app" / "src" / "main"
    assets_dir = main_dir / "assets"
    py_dest_dir = main_dir / "python"
    res_dir = main_dir / "res"

    assets_dir.mkdir(parents=True, exist_ok=True)
    py_dest_dir.mkdir(parents=True, exist_ok=True)

    # 1. Stage Python runtime modules (toeic_web/*.py + toeic_android_boot.py)
    py_pkg_dest = py_dest_dir / "toeic_web"
    if py_pkg_dest.exists():
        shutil.rmtree(py_pkg_dest)
    py_pkg_dest.mkdir(parents=True, exist_ok=True)

    py_files_copied = 0
    for py_src in sorted((root / "toeic_web").glob("*.py")):
        if py_src.is_file():
            shutil.copy2(py_src, py_pkg_dest / py_src.name)
            py_files_copied += 1

    boot_src = ANDROID_DIR / "python" / "toeic_android_boot.py"
    if not boot_src.is_file():
        raise FileNotFoundError(f"Missing Android boot module: {boot_src}")
    shutil.copy2(boot_src, py_dest_dir / "toeic_android_boot.py")
    py_files_copied += 1

    ota_loader_src = root / "toeic_ota_loader.py"
    if not ota_loader_src.is_file():
        raise FileNotFoundError(f"Missing OTA bootstrap loader: {ota_loader_src}")
    shutil.copy2(ota_loader_src, py_dest_dir / "toeic_ota_loader.py")
    py_files_copied += 1

    # 2. Build deterministic toeic_bundle.zip from shared bundle_manifest
    entries = collect_bundle_entries(root, variant=norm_variant)
    bundle_zip = assets_dir / "toeic_bundle.zip"
    tmp_zip = assets_dir / ".toeic_bundle.zip.tmp"

    raw_bytes = 0
    with zipfile.ZipFile(tmp_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for src, dest_posix in entries:
            arcname = f"{dest_posix}/{src.name}"
            info = zipfile.ZipInfo(filename=arcname, date_time=_FIXED_ZIP_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            data = src.read_bytes()
            raw_bytes += len(data)
            zf.writestr(info, data)

    tmp_zip.replace(bundle_zip)

    zip_bytes = bundle_zip.read_bytes()
    digest = hashlib.sha256(zip_bytes).hexdigest()[:16]
    fingerprint = f"{norm_variant}:{digest}"
    (assets_dir / "bundle_fingerprint.txt").write_text(fingerprint + "\n", encoding="utf-8")

    # 3. Generate multi-density Android PNG launcher icons
    icons_written = 0
    for density_dir, px in ANDROID_ICON_DENSITIES:
        out_dir = res_dir / density_dir
        out_dir.mkdir(parents=True, exist_ok=True)
        png_bytes = _render_icon_png(px)
        (out_dir / "ic_launcher.png").write_bytes(png_bytes)
        (out_dir / "ic_launcher_round.png").write_bytes(png_bytes)
        icons_written += 2

    return {
        "variant": norm_variant,
        "fingerprint": fingerprint,
        "bundle_zip": str(bundle_zip),
        "bundle_files": len(entries),
        "raw_bytes": raw_bytes,
        "zip_bytes": len(zip_bytes),
        "python_files": py_files_copied,
        "icons_written": icons_written,
    }


def main(argv: list[str] | None = None) -> int:
    arg_parser = argparse.ArgumentParser(
        prog="stage_assets.py",
        description="Stage TOEIC Study assets and Python modules for Android APK build.",
    )
    arg_parser.add_argument(
        "--variant",
        choices=("lite", "full"),
        default="lite",
        help="Asset bundle variant: lite (~40 MB APK, default) or full (~80 MB with source PDFs)",
    )
    arg_parser.add_argument(
        "--android-root",
        type=Path,
        default=ANDROID_DIR,
        help="Target Android project directory (default: packaging/android)",
    )
    args = arg_parser.parse_args(argv)
    summary = stage_android_project(
        repo_root=REPO_ROOT,
        android_root=args.android_root,
        variant=args.variant,
    )
    print(
        f"Staged Android assets ({summary['variant']}): "
        f"{summary['bundle_files']} files, "
        f"raw={summary['raw_bytes'] / (1024 * 1024):.2f} MB, "
        f"zip={summary['zip_bytes'] / (1024 * 1024):.2f} MB, "
        f"fingerprint={summary['fingerprint']}, "
        f"python={summary['python_files']} files, "
        f"icons={summary['icons_written']} PNGs",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
