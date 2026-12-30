"""
scripts/verify_gate1.py
Verification Gate 1 assertions:
  1. Source workbook SHA-256 matches locked hash.
  2. ZIP opens cleanly, testzip() is None, contains EXACTLY 2 files:
     - 13_Week_Cash_Flow_Working_Capital_Model.xlsx (SHA-256 == source)
     - Quick_Start_Guide.pdf
  3. All release PNGs (cover + gallery_01..05) and docs/images PNGs are 1280x720 and non-blank.
  4. Quick_Start_Guide.pdf renders EXACTLY 2 pages via pypdfium2; export preview PNGs to scratch dir.
"""

from __future__ import annotations

import hashlib
import json
import sys
import zipfile
from pathlib import Path

from PIL import Image, ImageStat
import pypdfium2 as pdfium

ROOT = Path(__file__).resolve().parent.parent
SRC_WORKBOOK = ROOT / "output" / "13_Week_Cash_Flow_Working_Capital_Model.xlsx"
RELEASE_DIR = ROOT / "release"
DOCS_IMG_DIR = ROOT / "docs" / "images"
SCRATCH_DIR = Path(r"C:\Users\PC\.gemini\antigravity\brain\a7796c3a-e812-481c-b81a-8d530729bfa9\scratch")

EXPECTED_SHA256 = "26491E6E3D953244545E4454CC497F451A94C8B10FAADCC2349CAC16F211B8D5"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def main():
    SCRATCH_DIR.mkdir(parents=True, exist_ok=True)
    failures = []

    # 1. Source workbook SHA-256
    src_hash = sha256_file(SRC_WORKBOOK)
    if src_hash != EXPECTED_SHA256:
        failures.append(f"Source workbook SHA-256 mismatch: {src_hash} != {EXPECTED_SHA256}")
    else:
        print(f"[PASS] Source workbook SHA-256 verified: {src_hash}")

    # 2. ZIP verification
    zip_path = RELEASE_DIR / "13_Week_Cash_Flow_Model_Pack.zip"
    if not zip_path.exists():
        failures.append("ZIP file missing")
    else:
        with zipfile.ZipFile(zip_path, "r") as zf:
            bad = zf.testzip()
            if bad is not None:
                failures.append(f"ZIP CRC error in member: {bad}")
            names = sorted(zf.namelist())
            expected_names = sorted([
                "13_Week_Cash_Flow_Working_Capital_Model.xlsx",
                "Quick_Start_Guide.pdf",
            ])
            if names != expected_names:
                failures.append(f"ZIP contents mismatch: {names} != {expected_names}")
            else:
                wb_bytes = zf.read("13_Week_Cash_Flow_Working_Capital_Model.xlsx")
                zip_wb_hash = sha256_bytes(wb_bytes)
                if zip_wb_hash != EXPECTED_SHA256:
                    failures.append(f"ZIP workbook SHA-256 mismatch: {zip_wb_hash}")
                else:
                    print(f"[PASS] ZIP verified cleanly ({zip_path.stat().st_size:,} bytes): exact 2 files, workbook SHA-256 matches 100%")

    # 3. PNG checks (release + docs/images)
    png_names = [
        "cover_1280x720.png",
        "gallery_01.png",
        "gallery_02.png",
        "gallery_03.png",
        "gallery_04.png",
        "gallery_05.png",
    ]
    for folder_label, folder in [("release", RELEASE_DIR), ("docs/images", DOCS_IMG_DIR)]:
        for name in png_names:
            p = folder / name
            if not p.exists():
                failures.append(f"Missing PNG: {folder_label}/{name}")
                continue
            with Image.open(p) as im:
                w, h = im.size
                stat = ImageStat.Stat(im.convert("L"))
                std = stat.stddev[0]
                if (w, h) != (1280, 720):
                    failures.append(f"{folder_label}/{name} wrong size: {w}x{h}")
                elif std < 15.0:
                    failures.append(f"{folder_label}/{name} appears blank/low contrast (std={std:.2f})")
                else:
                    print(f"[PASS] {folder_label}/{name}: {w}x{h}, std={std:.1f}, {p.stat().st_size:,} bytes")

    # 4. PDF 2-page verification + render for visual QA
    pdf_path = RELEASE_DIR / "Quick_Start_Guide.pdf"
    if not pdf_path.exists():
        failures.append("Quick_Start_Guide.pdf missing")
    else:
        pdf = pdfium.PdfDocument(str(pdf_path))
        n_pages = len(pdf)
        if n_pages != 2:
            failures.append(f"Quick_Start_Guide.pdf page count is {n_pages}, expected 2")
        else:
            print(f"[PASS] Quick_Start_Guide.pdf: exact 2 pages ({pdf_path.stat().st_size:,} bytes)")
        for idx in range(n_pages):
            page = pdf[idx]
            pil_img = page.render(scale=2.0).to_pil()
            out_png = SCRATCH_DIR / f"quick_start_page_{idx + 1}.png"
            pil_img.save(out_png)
            stat = ImageStat.Stat(pil_img.convert("L"))
            print(f"[PASS] Rendered PDF page {idx + 1} -> {out_png} ({pil_img.size[0]}x{pil_img.size[1]}, std={stat.stddev[0]:.1f})")
        pdf.close()

    # 5. Listing copy JSON syntax & pricing check
    lc_path = RELEASE_DIR / "listing_copy.json"
    lc = json.loads(lc_path.read_text(encoding="utf-8"))
    assert lc["price_cents"] == lc["price_usd"] * 100
    print(f"[PASS] listing_copy.json valid: price=${lc['price_usd']} USD ({lc['price_cents']} cents), {len(lc['tags'])} tags")

    if failures:
        print("\n[FAIL] VERIFICATION GATE 1 FAILED:")
        for f in failures:
            print("  -", f)
        sys.exit(1)
    print("\n[ALL PASS] VERIFICATION GATE 1 PASSED!")


if __name__ == "__main__":
    main()
