"""
scripts/package_release.py
Phase 1 Commercial Packaging Generator for:
  13-Week Cash Flow & Working Capital Model | Institutional Excel Template

Outputs in release/:
  - cover_1280x720.png
  - gallery_01.png .. gallery_05.png
  - Quick_Start_Guide.pdf (exact 2 pages)
  - 13_Week_Cash_Flow_Model_Pack.zip (ONLY workbook .xlsx + Quick_Start_Guide.pdf)

Outputs in docs/images/:
  - Watermarked preview copies of cover_1280x720.png and gallery_01.png .. gallery_05.png

STRICT GUARANTEE: Source workbook output/13_Week_Cash_Flow_Working_Capital_Model.xlsx is READ-ONLY.
"""

from __future__ import annotations

import hashlib
import os
import zipfile
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet

ROOT = Path(__file__).resolve().parent.parent
SRC_WORKBOOK = ROOT / "output" / "13_Week_Cash_Flow_Working_Capital_Model.xlsx"
SRC_SHOTS = ROOT / "output" / "screenshots"
RELEASE_DIR = ROOT / "release"
DOCS_IMG_DIR = ROOT / "docs" / "images"

FONT_DIR = Path(r"C:\Windows\Fonts")

# Institutional Palette
NAVY_DARK = (11, 25, 44)       # #0B192C
NAVY = (27, 54, 93)            # #1B365D
NAVY_MID = (36, 70, 118)       # #244676
SLATE_BG = (238, 243, 248)     # #EEF3F8
SLATE_LIGHT = (244, 247, 250)  # #F4F7FA
BORDER_GRAY = (203, 213, 225)  # #CBD5E1
TEXT_DARK = (20, 33, 54)       # #142136
TEXT_MUTED = (71, 85, 105)     # #475569
EMERALD = (16, 185, 129)       # #10B981
EMERALD_DARK = (6, 95, 70)     # #065F46
EMERALD_BG = (209, 250, 229)   # #D1FAE5
GOLD = (245, 185, 66)          # #F5B942
GOLD_DARK = (180, 120, 20)
BLUE_ACCENT = (37, 99, 235)    # #2563EB
WHITE = (255, 255, 255)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest().upper()


def load_font(filename: str, size: int) -> ImageFont.FreeTypeFont:
    p = FONT_DIR / filename
    if p.exists():
        return ImageFont.truetype(str(p), size)
    return ImageFont.truetype(str(FONT_DIR / "arial.ttf"), size)


def trim_whitespace(img: Image.Image, pad: int = 18, threshold: int = 248) -> Image.Image:
    """Trim outer near-white print margins from Excel PDF exports while keeping crisp padding."""
    rgb = img.convert("RGB")
    bg = Image.new("RGB", rgb.size, (255, 255, 255))
    diff = ImageChops.difference(rgb, bg)
    gray = diff.convert("L")
    mask = gray.point(lambda x: 255 if x > (255 - threshold) else 0)
    bbox = mask.getbbox()
    if not bbox:
        return rgb
    x0 = max(0, bbox[0] - pad)
    y0 = max(0, bbox[1] - pad)
    x1 = min(rgb.width, bbox[2] + pad)
    y1 = min(rgb.height, bbox[3] + pad)
    return rgb.crop((x0, y0, x1, y1))


def make_gradient_bg(width: int, height: int, top_rgb: tuple, bot_rgb: tuple) -> Image.Image:
    img = Image.new("RGB", (width, height), top_rgb)
    draw = ImageDraw.Draw(img)
    for y in range(height):
        t = y / max(1, height - 1)
        r = int(top_rgb[0] * (1 - t) + bot_rgb[0] * t)
        g = int(top_rgb[1] * (1 - t) + bot_rgb[1] * t)
        b = int(top_rgb[2] * (1 - t) + bot_rgb[2] * t)
        draw.line([(0, y), (width, y)], fill=(r, g, b))
    return img


def rounded_rect(draw: ImageDraw.ImageDraw, xy, radius: int, fill=None, outline=None, width: int = 1):
    draw.rounded_rectangle(xy, radius=radius, fill=fill, outline=outline, width=width)


def paste_with_shadow(base: Image.Image, overlay: Image.Image, pos: tuple[int, int], radius: int = 12, shadow_offset=(0, 12), shadow_blur: int = 18, shadow_alpha: int = 90):
    w, h = overlay.size
    # Create rounded mask
    mask = Image.new("L", (w, h), 0)
    mdraw = ImageDraw.Draw(mask)
    mdraw.rounded_rectangle((0, 0, w - 1, h - 1), radius=radius, fill=255)

    # Shadow layer
    pad = shadow_blur * 2 + max(abs(shadow_offset[0]), abs(shadow_offset[1])) + 10
    sh = Image.new("RGBA", (w + pad * 2, h + pad * 2), (0, 0, 0, 0))
    sh_draw = ImageDraw.Draw(sh)
    sx0 = pad + shadow_offset[0]
    sy0 = pad + shadow_offset[1]
    sh_draw.rounded_rectangle((sx0, sy0, sx0 + w - 1, sy0 + h - 1), radius=radius, fill=(5, 12, 24, shadow_alpha))
    sh = sh.filter(ImageFilter.GaussianBlur(shadow_blur))

    base_rgba = base.convert("RGBA")
    base_rgba.alpha_composite(sh, (pos[0] - pad, pos[1] - pad))

    ov_rgba = overlay.convert("RGBA")
    ov_rgba.putalpha(mask)
    base_rgba.alpha_composite(ov_rgba, pos)
    return base_rgba.convert("RGB")


def add_preview_watermark(img: Image.Image) -> Image.Image:
    """Add a crisp, tasteful institutional preview badge for public GitHub Pages images."""
    out = img.convert("RGBA")
    overlay = Image.new("RGBA", out.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    font = load_font("segoeuib.ttf", 13)
    text = "TEMPLATE PREVIEW  •  APEX SAMPLE"
    bbox = draw.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    px, py = 14, 7
    bw, bh = tw + px * 2, th + py * 2
    x0 = out.width - bw - 18
    y0 = out.height - bh - 14
    draw.rounded_rectangle((x0, y0, x0 + bw, y0 + bh), radius=6, fill=(11, 25, 44, 185), outline=(245, 185, 66, 210), width=1)
    draw.text((x0 + px, y0 + py - 1), text, font=font, fill=(255, 255, 255, 230))
    return Image.alpha_composite(out, overlay).convert("RGB")


def build_cover_image(out_path: Path, preview_path: Path):
    W, H = 1280, 720
    bg = make_gradient_bg(W, H, (10, 23, 42), (24, 52, 92))
    draw = ImageDraw.Draw(bg)

    # Subtle architectural grid pattern
    for gx in range(0, W, 48):
        draw.line([(gx, 0), (gx, H)], fill=(255, 255, 255) if False else (20, 42, 74), width=1)
    for gy in range(0, H, 48):
        draw.line([(0, gy), (W, gy)], fill=(20, 42, 74), width=1)

    # Top gold accent bar
    draw.rectangle((0, 0, W, 6), fill=GOLD)

    # Left panel typography
    x_left = 54
    f_eyebrow = load_font("segoeuib.ttf", 14)
    f_title = load_font("segoeuib.ttf", 46)
    f_sub = load_font("segoeuib.ttf", 21)
    f_bullet = load_font("segoeui.ttf", 16)
    f_bullet_b = load_font("segoeuib.ttf", 16)
    f_foot = load_font("segoeuib.ttf", 14)

    # Eyebrow pill
    eyebrow = "INSTITUTIONAL EXCEL TEMPLATE  •  PURE .XLSX"
    eb = draw.textbbox((0, 0), eyebrow, font=f_eyebrow)
    ew = eb[2] - eb[0] + 28
    rounded_rect(draw, (x_left, 48, x_left + ew, 80), radius=16, fill=(22, 50, 88), outline=GOLD, width=1)
    draw.text((x_left + 14, 55), eyebrow, font=f_eyebrow, fill=GOLD)

    # Main Title
    y = 104
    for line in ["13-Week Cash Flow", "& Working Capital", "Model"]:
        draw.text((x_left, y), line, font=f_title, fill=WHITE)
        y += 56

    # Subtitle accent line
    y += 10
    draw.rectangle((x_left, y, x_left + 72, y + 4), fill=EMERALD)
    y += 18
    draw.text((x_left, y), "Institutional Excel Template", font=f_sub, fill=(186, 214, 247))
    draw.text((x_left, y + 30), "Direct Liquidity Forecast  |  Auto-Revolver  |  DSO/DIO/DPO CCC", font=load_font("segoeui.ttf", 15), fill=(154, 184, 218))

    # Feature bullets
    y += 82
    bullets = [
        ("7 Unlocked Tabs", " — Zero VBA, Zero Passwords"),
        ("0 Formula Errors", " — 3,879 Cells Audited in Excel 2024"),
        ("Auto-Revolver Engine", " — Zero Circularity & Breach Alerts"),
        ("Standard + Countback CCC", " — + Cash Unlock Simulator"),
    ]
    for bold_part, rest_part in bullets:
        # Emerald dot
        draw.ellipse((x_left, y + 6, x_left + 12, y + 18), fill=EMERALD)
        draw.text((x_left + 22, y), bold_part, font=f_bullet_b, fill=WHITE)
        bw = draw.textbbox((0, 0), bold_part, font=f_bullet_b)[2]
        draw.text((x_left + 22 + bw, y), rest_part, font=f_bullet, fill=(203, 218, 236))
        y += 40

    # Bottom trust bar on left
    rounded_rect(draw, (x_left, 622, 535, 672), radius=10, fill=(15, 35, 63), outline=(48, 86, 138), width=1)
    draw.text((x_left + 18, 637), "Windows & Mac (Excel 2016–2024+)  •  + 2-Page Quick Start PDF", font=f_foot, fill=(220, 234, 250))

    # Right side: Elevated Dashboard Preview Card
    dash = trim_whitespace(Image.open(SRC_SHOTS / "01_Executive_Dashboard.png"), pad=16)
    card_w = 668
    header_h = 34
    inner_pad = 12
    avail_w = card_w - inner_pad * 2
    scale = avail_w / dash.width
    img_w = avail_w
    img_h = int(dash.height * scale)
    max_img_h = 510
    if img_h > max_img_h:
        scale = max_img_h / dash.height
        img_h = max_img_h
        img_w = int(dash.width * scale)

    dash_resized = dash.resize((img_w, img_h), Image.Resampling.LANCZOS)
    card_h = header_h + img_h + inner_pad * 2
    card = Image.new("RGB", (card_w, card_h), WHITE)
    cdraw = ImageDraw.Draw(card)
    # Window chrome top bar
    cdraw.rectangle((0, 0, card_w, header_h), fill=(241, 245, 249))
    cdraw.line([(0, header_h - 1), (card_w, header_h - 1)], fill=BORDER_GRAY, width=1)
    # Traffic dots
    for idx, col in enumerate([(239, 68, 68), (245, 158, 11), (16, 185, 129)]):
        cx = 16 + idx * 18
        cdraw.ellipse((cx, 11, cx + 10, 21), fill=col)
    cdraw.text((76, 8), "13_Week_Cash_Flow_Working_Capital_Model.xlsx  —  1_Executive_Dashboard", font=load_font("segoeuib.ttf", 12), fill=TEXT_MUTED)
    paste_x = (card_w - img_w) // 2
    card.paste(dash_resized, (paste_x, header_h + inner_pad))
    # Subtle outer frame border
    cdraw.rectangle((0, 0, card_w - 1, card_h - 1), outline=(148, 163, 184), width=1)

    card_x = 568
    card_y = (H - card_h) // 2 - 14
    bg = paste_with_shadow(bg, card, (card_x, card_y), radius=12, shadow_offset=(0, 14), shadow_blur=20, shadow_alpha=120)

    # Floating Audit Proof Pill under right card
    draw = ImageDraw.Draw(bg)
    badge_y = card_y + card_h + 18
    badge_h = 52
    rounded_rect(draw, (card_x, badge_y, card_x + card_w, badge_y + badge_h), radius=10, fill=(14, 38, 66), outline=EMERALD, width=2)
    stats = [
        ("0 ERRORS", "3,879 Cells Audited"),
        ("0 CIRCULAR", "BoP Act/52 Revolver"),
        ("43/43 PASS", "0.00 Integrity Proof"),
        ("$360K UNLOCK", "10-Day CCC Simulator"),
    ]
    col_w = card_w // len(stats)
    for i, (big, small) in enumerate(stats):
        sx = card_x + i * col_w
        if i > 0:
            draw.line([(sx, badge_y + 10), (sx, badge_y + badge_h - 10)], fill=(45, 82, 126), width=1)
        f_big = load_font("segoeuib.ttf", 14)
        f_sm = load_font("segoeui.ttf", 11)
        bw = draw.textbbox((0, 0), big, font=f_big)[2]
        sw = draw.textbbox((0, 0), small, font=f_sm)[2]
        draw.text((sx + (col_w - bw) // 2, badge_y + 8), big, font=f_big, fill=EMERALD if i < 3 else GOLD)
        draw.text((sx + (col_w - sw) // 2, badge_y + 29), small, font=f_sm, fill=(203, 218, 236))

    bg.save(out_path, format="PNG", optimize=True)
    add_preview_watermark(bg).save(preview_path, format="PNG", optimize=True)


SLIDE_SPECS = [
    {
        "out": "gallery_01.png",
        "src": "01_Executive_Dashboard.png",
        "num": "01 / 05",
        "title": "Executive Liquidity & Working Capital Dashboard",
        "subtitle": "Board- & lender-ready 1-page summary with 6 dynamic KPI cards, 3 native Excel charts & 13W Cash Bridge",
        "badge": "TAB 1  •  CFO & BOARD VIEW",
        "callouts": [
            ("6 Dynamic KPI Cards", "Tracks Opening Cash, 13W Ending Cash, Min Cash Trough, Peak Revolver, CCC & Status"),
            ("3 Native Excel Charts", "Ending Cash vs. Min Buffer, Weekly Inflows vs. Outflows & Standard vs. Countback CCC"),
            ("Reconciled Cash Bridge", "Full 13-week roll-forward proof (0.00 max error) formatted for 1-page landscape PDF"),
        ],
    },
    {
        "out": "gallery_02.png",
        "src": "02_13W_Cash_Flow.png",
        "num": "02 / 05",
        "title": "13-Week Direct Cash Flow & Auto-Revolver Engine",
        "subtitle": "Granular weekly operating receipts, disbursements, CapEx, debt service & zero-circularity credit line",
        "badge": "TAB 3  •  TREASURY ENGINE",
        "callouts": [
            ("Automated Credit Sweep", "Draws automatically below Min Buffer & sweeps excess cash to repay Revolver principal"),
            ("Zero Circular References", "Revolver interest strictly uses Beginning-of-Week balance (Act/52) — no iterative calc"),
            ("Live Covenant Flags", "Automated OK / BREACH liquidity alerts & 0.00 Integrity Check across all 13 weeks"),
        ],
    },
    {
        "out": "gallery_03.png",
        "src": "03_Working_Capital_CCC.png",
        "num": "03 / 05",
        "title": "Working Capital (DSO / DIO / DPO / CCC) & Cash Unlock",
        "subtitle": "4-quarter Net Working Capital bridge reconciling Standard & Countback CCC with USD cash unlock levers",
        "badge": "TAB 6  •  WORKING CAPITAL",
        "callouts": [
            ("Standard + Countback CCC", "Reconciles Standard (50.1d) vs. monthly cohort exhaustion Countback (49.3d) side by side"),
            ("13-Week Linked Q4 Actuals", "Q4 AR, Inventory & AP pull dynamically from supporting schedules with TTM rollups"),
            ("USD Cash Unlock Simulator", "Quantifies exact liquidity released: $180K (5d), $360K (10d) & $541K (15d) targets"),
        ],
    },
    {
        "out": "gallery_04.png",
        "src": "04_Assumptions_Scenarios.png",
        "num": "04 / 05",
        "title": "3-Scenario Stress Tests & Institutional Driver Panel",
        "subtitle": "1-click Base / Upside / Downside toggle controlling Weeks 3–13 with strict Blue-Input color conventions",
        "badge": "TAB 2  •  SCENARIO CONTROL",
        "callouts": [
            ("1-Click Scenario Toggle", "Switch 1=Base, 2=Upside, 3=Downside to stress-test cash troughs & revolver peaks"),
            ("5-State Crunch Verified", "Stress-tested to $25K opening cash crunch — triggers exact W10–W13 BREACH alerts"),
            ("Blue-Input Architecture", "Every editable assumption highlighted in Blue with clear units & economic rationale"),
        ],
    },
    {
        "out": "gallery_05.png",
        "src": "05_AR_AP_Debt_Schedules.png",
        "num": "05 / 05",
        "title": "AR/AP Waterfalls, Debt Schedules & Audit Proof (0 Errors)",
        "subtitle": "Supporting weekly aging runoff, Term Loan & Revolver roll-forward — verified 0 errors across 3,879 cells",
        "badge": "TAB 5  •  0 ERRORS / 3,879 CELLS",
        "callouts": [
            ("AR & AP Aging Waterfalls", "Models opening balance runoff plus Net 0/30/60/90 collections & Net 15/30 payables"),
            ("Debt & Facility Tracking", "Full Term Loan amortization + Revolver draw/repayment & utilization % roll-forward"),
            ("Excel 2024 Audit Proof", "3,879 cells scanned • 0 formula errors • 0 circular refs • 43/43 checks = 0.00"),
        ],
    },
]


def build_gallery_slide(spec: dict, out_path: Path, preview_path: Path):
    W, H = 1280, 720
    canvas = Image.new("RGB", (W, H), SLATE_BG)
    draw = ImageDraw.Draw(canvas)

    # Top Navy Header Bar
    header_h = 84
    draw.rectangle((0, 0, W, header_h), fill=NAVY_DARK)
    draw.rectangle((0, 0, W, 5), fill=GOLD)
    draw.line([(0, header_h), (W, header_h)], fill=NAVY_MID, width=2)

    # Slide Number Pill
    f_num = load_font("segoeuib.ttf", 14)
    rounded_rect(draw, (28, 22, 108, 52), radius=8, fill=NAVY_MID, outline=GOLD, width=1)
    nb = draw.textbbox((0, 0), spec["num"], font=f_num)
    draw.text((28 + (80 - (nb[2] - nb[0])) // 2, 28), spec["num"], font=f_num, fill=GOLD)

    # Title & Subtitle
    draw.text((126, 15), spec["title"], font=load_font("segoeuib.ttf", 24), fill=WHITE)
    draw.text((126, 49), spec["subtitle"], font=load_font("segoeui.ttf", 14), fill=(186, 210, 236))

    # Top-right Badge
    f_badge = load_font("segoeuib.ttf", 13)
    bb = draw.textbbox((0, 0), spec["badge"], font=f_badge)
    bw = (bb[2] - bb[0]) + 26
    bx0 = W - bw - 28
    rounded_rect(draw, (bx0, 23, bx0 + bw, 53), radius=15, fill=(14, 62, 54), outline=EMERALD, width=1)
    draw.text((bx0 + 13, 29), spec["badge"], font=f_badge, fill=EMERALD_BG)

    # Middle screenshot area
    bottom_bar_h = 98
    area_top = header_h + 14
    area_bot = H - bottom_bar_h - 12
    area_h = area_bot - area_top
    area_w = W - 56

    src_img = trim_whitespace(Image.open(SRC_SHOTS / spec["src"]), pad=14)
    pad_frame = 8
    max_iw = area_w - pad_frame * 2
    max_ih = area_h - pad_frame * 2
    scale = min(max_iw / src_img.width, max_ih / src_img.height)
    iw = int(src_img.width * scale)
    ih = int(src_img.height * scale)
    resized = src_img.resize((iw, ih), Image.Resampling.LANCZOS)

    frame_w = iw + pad_frame * 2
    frame_h = ih + pad_frame * 2
    frame = Image.new("RGB", (frame_w, frame_h), WHITE)
    frame.paste(resized, (pad_frame, pad_frame))
    fdraw = ImageDraw.Draw(frame)
    fdraw.rectangle((0, 0, frame_w - 1, frame_h - 1), outline=BORDER_GRAY, width=1)

    fx = (W - frame_w) // 2
    fy = area_top + (area_h - frame_h) // 2
    canvas = paste_with_shadow(canvas, frame, (fx, fy), radius=8, shadow_offset=(0, 6), shadow_blur=12, shadow_alpha=55)

    # Bottom 3 Callout Cards
    draw = ImageDraw.Draw(canvas)
    y_bot = H - bottom_bar_h
    draw.rectangle((0, y_bot, W, H), fill=(228, 236, 245))
    draw.line([(0, y_bot), (W, y_bot)], fill=BORDER_GRAY, width=1)

    margin_x = 28
    gap = 18
    card_w = (W - margin_x * 2 - gap * 2) // 3
    card_h = 74
    cy0 = y_bot + 12

    accent_colors = [NAVY, BLUE_ACCENT, EMERALD_DARK]
    f_ctitle = load_font("segoeuib.ttf", 14)
    f_cdesc = load_font("segoeui.ttf", 12)

    for idx, (ctitle, cdesc) in enumerate(spec["callouts"]):
        cx0 = margin_x + idx * (card_w + gap)
        rounded_rect(draw, (cx0, cy0, cx0 + card_w, cy0 + card_h), radius=8, fill=WHITE, outline=BORDER_GRAY, width=1)
        # Left color bar
        draw.rounded_rectangle((cx0, cy0, cx0 + 6, cy0 + card_h), radius=3, fill=accent_colors[idx])
        draw.text((cx0 + 16, cy0 + 9), ctitle, font=f_ctitle, fill=NAVY_DARK)
        # Simple 2-line wrap for description
        words = cdesc.split()
        lines = []
        cur = ""
        max_tw = card_w - 28
        for w in words:
            test = (cur + " " + w).strip()
            if draw.textbbox((0, 0), test, font=f_cdesc)[2] <= max_tw:
                cur = test
            else:
                lines.append(cur)
                cur = w
        if cur:
            lines.append(cur)
        for li, line in enumerate(lines[:2]):
            draw.text((cx0 + 16, cy0 + 30 + li * 17), line, font=f_cdesc, fill=TEXT_MUTED)

    canvas.save(out_path, format="PNG", optimize=True)
    add_preview_watermark(canvas).save(preview_path, format="PNG", optimize=True)


def build_quick_start_pdf(out_path: Path):
    """Build a crisp, institutional 2-page Quick Start Guide PDF with zero overflow/clipping."""
    # Register Calibri family for clean typography (including bold/italic mapping)
    pdfmetrics.registerFont(TTFont("Cal", str(FONT_DIR / "calibri.ttf")))
    pdfmetrics.registerFont(TTFont("CalB", str(FONT_DIR / "calibrib.ttf")))
    pdfmetrics.registerFont(TTFont("CalI", str(FONT_DIR / "calibrii.ttf")))
    pdfmetrics.registerFont(TTFont("CalBI", str(FONT_DIR / "calibriz.ttf")))
    pdfmetrics.registerFontFamily("Cal", normal="Cal", bold="CalB", italic="CalI", boldItalic="CalBI")

    c_navy = colors.HexColor("#1B365D")
    c_navy_dark = colors.HexColor("#0F233F")
    c_slate = colors.HexColor("#E8EEF5")
    c_accent = colors.HexColor("#F4F7FA")
    c_border = colors.HexColor("#CBD5E1")
    c_text = colors.HexColor("#1E293B")
    c_muted = colors.HexColor("#475569")
    c_blue = colors.HexColor("#0000FF")
    c_green = colors.HexColor("#008000")
    c_ok_bg = colors.HexColor("#D1FAE5")
    c_ok_txt = colors.HexColor("#065F46")
    c_amber_bg = colors.HexColor("#FFF4CC")
    c_input_bg = colors.HexColor("#FFFDF2")
    c_gold = colors.HexColor("#D99B26")

    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=letter,
        leftMargin=0.5 * inch,
        rightMargin=0.5 * inch,
        topMargin=0.45 * inch,
        bottomMargin=0.45 * inch,
        title="13-Week Cash Flow & Working Capital Model — Quick Start Guide",
        author="Institutional Finance Templates",
    )
    W = letter[0] - 1.0 * inch  # 7.5 in

    styles = getSampleStyleSheet()
    s_title = ParagraphStyle("T", fontName="CalB", fontSize=16, leading=20, textColor=colors.white)
    s_sub = ParagraphStyle("S", fontName="Cal", fontSize=9.5, leading=13, textColor=colors.HexColor("#CBDCEB"))
    s_sec = ParagraphStyle("Sec", fontName="CalB", fontSize=10.5, leading=14, textColor=colors.white)
    s_body = ParagraphStyle("B", fontName="Cal", fontSize=8.6, leading=11.4, textColor=c_text)
    s_body_b = ParagraphStyle("BB", fontName="CalB", fontSize=8.6, leading=11.4, textColor=c_navy_dark)
    s_small = ParagraphStyle("Sm", fontName="Cal", fontSize=8.1, leading=10.6, textColor=c_muted)
    s_th = ParagraphStyle("TH", fontName="CalB", fontSize=8.5, leading=11, textColor=c_navy_dark)
    s_kpi_big = ParagraphStyle("KB", fontName="CalB", fontSize=12, leading=14, textColor=c_navy_dark, alignment=1)
    s_kpi_sm = ParagraphStyle("KS", fontName="Cal", fontSize=7.8, leading=10, textColor=c_muted, alignment=1)

    def section_bar(title_text: str):
        t = Table([[Paragraph(title_text, s_sec)]], colWidths=[W])
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), c_navy),
            ("LEFTPADDING", (0, 0), (-1, -1), 9),
            ("RIGHTPADDING", (0, 0), (-1, -1), 9),
            ("TOPPADDING", (0, 0), (-1, -1), 4.5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4.5),
        ]))
        return t

    def draw_footer(canvas_obj, doc_obj):
        canvas_obj.saveState()
        canvas_obj.setStrokeColor(c_border)
        canvas_obj.setLineWidth(0.6)
        canvas_obj.line(0.5 * inch, 0.38 * inch, letter[0] - 0.5 * inch, 0.38 * inch)
        canvas_obj.setFont("Cal", 7.8)
        canvas_obj.setFillColor(c_muted)
        canvas_obj.drawString(0.5 * inch, 0.24 * inch, "13-Week Cash Flow & Working Capital Model (Excel .xlsx)  |  Quick Start Guide")
        canvas_obj.drawRightString(letter[0] - 0.5 * inch, 0.24 * inch, f"Page {doc_obj.page} of 2")
        canvas_obj.restoreState()

    story = []

    # ==================== PAGE 1 ====================
    # Hero Banner
    banner = Table(
        [
            [Paragraph("13-WEEK CASH FLOW & WORKING CAPITAL MODEL", s_title)],
            [Paragraph("Quick Start & User Architecture Guide  |  Institutional Excel Template (7 Unlocked Tabs • Zero VBA • Zero Circularity)", s_sub)],
        ],
        colWidths=[W],
    )
    banner.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), c_navy_dark),
        ("LINEABOVE", (0, 0), (-1, 0), 3, c_gold),
        ("LEFTPADDING", (0, 0), (-1, -1), 12),
        ("RIGHTPADDING", (0, 0), (-1, -1), 12),
        ("TOPPADDING", (0, 0), (-1, 0), 10),
        ("BOTTOMPADDING", (0, 0), (-1, 0), 2),
        ("TOPPADDING", (0, 1), (-1, 1), 1),
        ("BOTTOMPADDING", (0, 1), (-1, 1), 10),
    ]))
    story.append(banner)
    story.append(Spacer(1, 8))

    # 4 Audit Proof Metric Cards
    kpi_data = [[
        [Paragraph("7 Unlocked Tabs", s_kpi_big), Paragraph("100% Editable • Zero Passwords", s_kpi_sm)],
        [Paragraph("0 Formula Errors", s_kpi_big), Paragraph("3,879 Cells Audited (Excel 2024)", s_kpi_sm)],
        [Paragraph("0 Circular Refs", s_kpi_big), Paragraph("BoP Act/52 Revolver Engine", s_kpi_sm)],
        [Paragraph("43 / 43 Checks = 0.00", s_kpi_big), Paragraph("Verified Across 5 Stress States", s_kpi_sm)],
    ]]
    kpi_tbl = Table(kpi_data, colWidths=[W / 4] * 4)
    kpi_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), c_accent),
        ("BOX", (0, 0), (-1, -1), 0.75, c_border),
        ("INNERGRID", (0, 0), (-1, -1), 0.75, c_border),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    story.append(kpi_tbl)
    story.append(Spacer(1, 10))

    # Section 1: 7-Tab Workbook Architecture
    story.append(section_bar("1. WORKBOOK ARCHITECTURE — 7 UNLOCKED TABS"))
    story.append(Spacer(1, 4))

    tab_rows = [
        [Paragraph("Worksheet Tab", s_th), Paragraph("Owner", s_th), Paragraph("Core Functionality & Linked Outputs", s_th)],
        [Paragraph("0_Guide", s_body_b), Paragraph("All Users", s_body), Paragraph("Color-coding legend, 5-step setup checklist, 7-tab architecture map, and technical treasury FAQ.", s_body)],
        [Paragraph("1_Executive_Dashboard", s_body_b), Paragraph("CFO / Board", s_body), Paragraph("6 dynamic KPI cards, Liquidity Status badge (HEALTHY/BREACH), 3 native charts, and reconciled 13W Cash Bridge (1-page PDF ready).", s_body)],
        [Paragraph("2_Assumptions_Scenarios", s_body_b), Paragraph("CFO / FP&amp;A", s_body), Paragraph("Central control panel: 1-click Scenario Selector (1/2/3), entity/date setup, cash buffer, credit limit, AR/AP timing splits, OpEx, CapEx &amp; Debt.", s_body)],
        [Paragraph("3_13W_Cash_Flow", s_body_b), Paragraph("Controller", s_body), Paragraph("Direct weekly receipts &amp; disbursements model, zero-circularity Automated Revolver draw/cash-sweep block, liquidity cushion &amp; 0.00 proof row.", s_body)],
        [Paragraph("4_Actual_vs_Forecast", s_body_b), Paragraph("FP&amp;A / Treasury", s_body), Paragraph("Live Actual/Forecast vs. Baseline Plan ($ and % variances) across Weeks 1–13 plus SUMIFS completed-week performance scorecards.", s_body)],
        [Paragraph("5_AR_AP_Debt_Schedules", s_body_b), Paragraph("AR / AP / Debt", s_body), Paragraph("Weekly Accounts Receivable collections waterfall, Accounts Payable aging disbursements, Term Loan amortization &amp; Revolver roll-forward.", s_body)],
        [Paragraph("6_Working_Capital_CCC", s_body_b), Paragraph("CFO / Ops", s_body), Paragraph("4-quarter Net Working Capital table, Standard vs. Countback DSO/DIO/DPO/CCC reconciliation, and 5/10/15-day USD Cash Unlock Simulator.", s_body)],
    ]
    tab_tbl = Table(tab_rows, colWidths=[1.65 * inch, 1.05 * inch, W - 2.70 * inch])
    tab_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), c_slate),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, c_accent]),
        ("GRID", (0, 0), (-1, -1), 0.5, c_border),
        ("LINEBELOW", (0, 0), (-1, 0), 1.0, c_navy),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 4.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4.5),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    story.append(tab_tbl)
    story.append(Spacer(1, 10))

    # Section 2: Institutional Blue-Input Color Convention
    story.append(section_bar("2. INSTITUTIONAL COLOR-CODING & BLUE-INPUT CONVENTION"))
    story.append(Spacer(1, 4))
    story.append(Paragraph(
        "This workbook follows Wall Street & corporate treasury modeling standards so finance teams can customize assumptions rapidly without risking formula integrity. <b>Only edit Blue-font cells</b> (hardcoded inputs and actuals); leave Black and Green formula cells intact.",
        s_body,
    ))
    story.append(Spacer(1, 5))

    s_blue = ParagraphStyle("BlueS", fontName="CalB", fontSize=8.8, leading=11, textColor=c_blue, alignment=1)
    s_blk = ParagraphStyle("BlkS", fontName="CalB", fontSize=8.8, leading=11, textColor=colors.black, alignment=1)
    s_grn = ParagraphStyle("GrnS", fontName="CalB", fontSize=8.8, leading=11, textColor=c_green, alignment=1)
    s_ok = ParagraphStyle("OkS", fontName="CalB", fontSize=8.5, leading=11, textColor=c_ok_txt, alignment=1)

    col_rows = [
        [Paragraph("Visual Style", s_th), Paragraph("Convention", s_th), Paragraph("Meaning Across Workbook", s_th), Paragraph("User Action", s_th)],
        [Paragraph("$185,000", s_blue), Paragraph("Blue Font on Cream", s_body_b), Paragraph("Hardcoded user assumptions, entity settings, aging runoff & weekly actuals.", s_body), Paragraph("Safe to edit", s_body_b)],
        [Paragraph("1 (Base Case)", s_blue), Paragraph("Blue Bold on Amber", s_body_b), Paragraph("Active Scenario Selector on Tab 2 (1=Base, 2=Upside, 3=Downside).", s_body), Paragraph("Toggle 1, 2, or 3", s_body_b)],
        [Paragraph("$121,450", s_blk), Paragraph("Black Font on White", s_body_b), Paragraph("Same-sheet standard Excel formulas, subtotals & roll-forward math.", s_body), Paragraph("Do not overwrite", s_small)],
        [Paragraph("$102,850", s_grn), Paragraph("Green Font on White", s_body_b), Paragraph("Cross-sheet formula links pulling data from supporting schedules.", s_body), Paragraph("Do not overwrite", s_small)],
        [Paragraph("HEALTHY / BREACH", s_ok), Paragraph("Conditional Fill", s_body_b), Paragraph("Automated liquidity buffer & revolver credit ceiling alert badges.", s_body), Paragraph("Auto-calculated", s_small)],
    ]
    col_tbl = Table(col_rows, colWidths=[1.2 * inch, 1.35 * inch, 3.65 * inch, 1.3 * inch])
    col_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), c_slate),
        ("BACKGROUND", (0, 1), (0, 1), c_input_bg),
        ("BACKGROUND", (0, 2), (0, 2), c_amber_bg),
        ("BACKGROUND", (0, 5), (0, 5), c_ok_bg),
        ("GRID", (0, 0), (-1, -1), 0.5, c_border),
        ("LINEBELOW", (0, 0), (-1, 0), 1.0, c_navy),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 4.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4.5),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    story.append(col_tbl)
    story.append(Spacer(1, 10))

    # Section 3: Compatibility & Pre-Loaded Case Study
    story.append(section_bar("3. UNIVERSAL COMPATIBILITY & PRE-LOADED SAMPLE DATA"))
    story.append(Spacer(1, 5))
    story.append(Paragraph(
        "<b>Pre-Loaded Benchmark:</b> The workbook opens populated with <b>Apex Industrial Supply, LLC</b> (~$6.2M annual revenue B2B wholesale distributor) in Base Case ($185,000 opening cash, $150,000 minimum buffer, $275,000 credit limit) so you can inspect every formula, chart, and integrity check immediately. Save a backup copy before replacing blue cells with your company figures.",
        s_body,
    ))
    story.append(Spacer(1, 4))
    story.append(Paragraph(
        "<b>Zero-Macro Universal Engine:</b> Built strictly with standard Excel functions (SUM, SUMIFS, IF, MIN, MAX, INDEX, MATCH, CHOOSE, AVERAGE, ROUND, ABS) — zero XLOOKUP/LET/LAMBDA spill dependencies and zero VBA. Opens cleanly in Excel 2016, 2019, 2021, 2024, and Microsoft 365 across Windows and macOS.",
        s_body,
    ))

    # ==================== PAGE 2 ====================
    story.append(PageBreak())

    # Compact Page 2 Running Header
    p2_hdr = Table(
        [[Paragraph("13-WEEK CASH FLOW & WORKING CAPITAL MODEL  —  OPERATING WORKFLOW & STRESS TESTING", s_sec)]],
        colWidths=[W],
    )
    p2_hdr.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), c_navy_dark),
        ("LINEABOVE", (0, 0), (-1, 0), 2.5, c_gold),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(p2_hdr)
    story.append(Spacer(1, 6))

    # Section 4: 5-Step Initial Setup
    story.append(section_bar("4. FIRST-TIME SETUP CHECKLIST (~20 MINUTES)"))
    story.append(Spacer(1, 3))

    setup_rows = [
        [Paragraph("Step", s_th), Paragraph("Target Tab", s_th), Paragraph("Action Required (Blue Cells Only)", s_th)],
        [Paragraph("1. Entity &amp; Horizon", s_body_b), Paragraph("2_Assumptions_Scenarios", s_body), Paragraph("Enter Company Name (C8), Currency Label (C9), Week 1 Monday Start Date (C10), Opening Cash (C20), and Minimum Cash Buffer (C21).", s_body)],
        [Paragraph("2. Credit Facility", s_body_b), Paragraph("2_Assumptions_Scenarios", s_body), Paragraph("Configure Revolving Credit Limit (C22), Opening Drawn Balance (C23), Annual Rate (C24), and Term Loan balance/schedule (C45:C48).", s_body)],
        [Paragraph("3. AR/AP &amp; Sales", s_body_b), Paragraph("5_AR_AP_Debt_Schedules", s_body), Paragraph("Enter weekly Gross Sales profile (Row 8), Opening AR collection runoff (Row 12), and Opening AP payment schedule (Row 24).", s_body)],
        [Paragraph("4. OpEx &amp; CapEx", s_body_b), Paragraph("2_Assumptions_Scenarios", s_body), Paragraph("Update Bi-Weekly Payroll, Monthly Rent, Marketing, G&amp;A, Quarterly Taxes, CapEx milestones, and Owner Distributions (Rows 39–49).", s_body)],
        [Paragraph("5. Audit Integrity", s_body_b), Paragraph("3_13W_Cash_Flow &amp; Tab 1", s_body), Paragraph("Confirm Integrity Check rows on Tab 3 (Row 48), Tab 5 (Row 50), and Tab 1 Cash Bridge (P36) all equal exactly 0.00.", s_body)],
    ]
    setup_tbl = Table(setup_rows, colWidths=[1.25 * inch, 1.55 * inch, W - 2.80 * inch])
    setup_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), c_slate),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, c_accent]),
        ("GRID", (0, 0), (-1, -1), 0.5, c_border),
        ("LINEBELOW", (0, 0), (-1, 0), 1.0, c_navy),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    story.append(setup_tbl)
    story.append(Spacer(1, 6))

    # Section 5: Weekly Roll-Forward Workflow
    story.append(section_bar("5. WEEKLY ROLL-FORWARD WORKFLOW (MONDAY TREASURY ROUTINE)"))
    story.append(Spacer(1, 3.5))

    wf_steps = [
        "<b>1. Advance Actual Cut-Off:</b> On <b>2_Assumptions_Scenarios (Cell C11)</b>, increment <i>Last Completed Actual Week #</i> (e.g., from 2 to 3). All columns &lt;= C11 automatically relabel as <b>Actual</b> while future weeks remain <b>Forecast</b>.",
        "<b>2. Post Realized Cash Flows:</b> Overwrite the completed week's blue input cells on Tab 5 (actual weekly collections/payables) and Tab 3 (if one-off receipts/disbursements occurred) with bank-reconciled figures.",
        "<b>3. Review Actual vs. Baseline Plan:</b> Open <b>4_Actual_vs_Forecast</b> to inspect week-by-week $ and % variances for Receipts, Disbursements, and Net Cash Flow. The completed-week SUMIFS scorecard updates automatically.",
        "<b>4. Start a New 13-Week Quarter:</b> At quarter-end, save an archived snapshot, update Week 1 Monday Start Date (Tab 2, C10), set Opening Cash &amp; Drawn Revolver to prior Week 13 ending balances, and reset C11 to 0.",
    ]
    for line in wf_steps:
        story.append(Paragraph(line, s_body))
        story.append(Spacer(1, 2.2))
    story.append(Spacer(1, 4))

    # Section 6: Scenario Switching & Stress-Testing
    story.append(section_bar("6. SCENARIO SWITCHING, AUTO-REVOLVER &amp; CASH UNLOCK SIMULATOR"))
    story.append(Spacer(1, 3))
    story.append(Paragraph(
        "Change <b>Cell C6 on 2_Assumptions_Scenarios</b> to <b>1 (Base)</b>, <b>2 (Upside)</b>, or <b>3 (Downside)</b>. Multipliers apply dynamically to Forecast Weeks 3–13 via CHOOSE formulas while keeping historical Actual weeks locked:",
        s_body,
    ))
    story.append(Spacer(1, 3))

    scen_rows = [
        [Paragraph("Scenario (Tab 2, C6)", s_th), Paragraph("Sales / AR Realization / Inv / OpEx", s_th), Paragraph("Sample 13W End Cash", s_th), Paragraph("Peak Revolver", s_th), Paragraph("Std / CB CCC", s_th), Paragraph("Status", s_th)],
        [Paragraph("1 — Base Case", s_body_b), Paragraph("100% / 100% / 100% / 100%", s_body), Paragraph("$151,896", s_body), Paragraph("$37,285", s_body), Paragraph("50.1d / 49.3d", s_body), Paragraph("HEALTHY", s_ok)],
        [Paragraph("2 — Upside Case", s_body_b), Paragraph("115% / 105% / 110% / 108%", s_body), Paragraph("$288,918", s_body), Paragraph("$37,285", s_body), Paragraph("46.7d / 45.3d", s_body), Paragraph("HEALTHY", s_ok)],
        [Paragraph("3 — Downside Case", s_body_b), Paragraph("82% / 88% / 90% / 95%", s_body), Paragraph("$150,000", s_body), Paragraph("$235,522", s_body), Paragraph("59.1d / 59.9d", s_body), Paragraph("HEALTHY", s_ok)],
        [Paragraph("Stress: $25K Open + Downside", s_body_b), Paragraph("Opening Cash lowered to $25K", s_body), Paragraph("$26,608", s_body), Paragraph("$275,000 (Max)", s_body), Paragraph("59.1d / 59.9d", s_body), Paragraph("BREACH W10–13", ParagraphStyle("Br", fontName="CalB", fontSize=8.0, textColor=colors.HexColor("#991B1B"), alignment=1))],
    ]
    scen_tbl = Table(scen_rows, colWidths=[1.55 * inch, 1.85 * inch, 1.05 * inch, 1.0 * inch, 1.0 * inch, 1.05 * inch])
    scen_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), c_slate),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, c_accent]),
        ("BACKGROUND", (5, 1), (5, 3), c_ok_bg),
        ("BACKGROUND", (5, 4), (5, 4), colors.HexColor("#FEE2E2")),
        ("GRID", (0, 0), (-1, -1), 0.5, c_border),
        ("LINEBELOW", (0, 0), (-1, 0), 1.0, c_navy),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 2.8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2.8),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    story.append(scen_tbl)
    story.append(Spacer(1, 4))
    story.append(Paragraph(
        "<b>Automated Revolver &amp; Breach Logic:</b> Whenever Pre-Revolver Cash falls below your Minimum Operating Cash Buffer, the facility draws automatically up to remaining headroom. Excess cash above buffer sweeps automatically to repay drawn principal. If the credit line maxes out and cash dips below buffer, Tab 3 and Tab 1 immediately flag <b>BREACH</b>.",
        s_body,
    ))
    story.append(Spacer(1, 2.5))
    story.append(Paragraph(
        "<b>Cash Unlock Simulator (Tab 6):</b> Displays the exact USD cash freed by improving DSO, DIO, and DPO by 5, 10, or 15 days (e.g., $180,229 at 5 days; $360,457 at 10 days; $540,686 at 15 days in the Base sample) alongside Standard vs. Countback cohort exhaustion.",
        s_body,
    ))
    story.append(Spacer(1, 6))

    # Section 7: Technical Quick Reference
    story.append(section_bar("7. TECHNICAL QUICK REFERENCE &amp; PRINT EXPORT"))
    story.append(Spacer(1, 3))
    ref_rows = [
        [Paragraph("Topic", s_th), Paragraph("Guidance", s_th)],
        [Paragraph("Zero Circularity", s_body_b), Paragraph("Revolver interest calculates strictly on Beginning-of-Week balance (Annual Rate / 52). Keep Excel Iterative Calculation OFF.", s_body)],
        [Paragraph("Board PDF Export", s_body_b), Paragraph("All 7 tabs have pre-configured Landscape print areas (Fit-to-1-Page-Wide). Use File → Export → Create PDF for crisp board/lender packets.", s_body)],
        [Paragraph("Customization", s_body_b), Paragraph("All 7 sheets are 100% unlocked. Insert rows inside SUM ranges (never below the last summed row) so totals update automatically.", s_body)],
    ]
    ref_tbl = Table(ref_rows, colWidths=[1.35 * inch, W - 1.35 * inch])
    ref_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), c_slate),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, c_accent]),
        ("GRID", (0, 0), (-1, -1), 0.5, c_border),
        ("LINEBELOW", (0, 0), (-1, 0), 1.0, c_navy),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    story.append(ref_tbl)

    doc.build(story, onFirstPage=draw_footer, onLaterPages=draw_footer)


def build_zip_pack(out_zip: Path, pdf_path: Path):
    """Bundle ONLY 13_Week_Cash_Flow_Working_Capital_Model.xlsx + Quick_Start_Guide.pdf."""
    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        zf.write(SRC_WORKBOOK, arcname="13_Week_Cash_Flow_Working_Capital_Model.xlsx")
        zf.write(pdf_path, arcname="Quick_Start_Guide.pdf")


def main():
    RELEASE_DIR.mkdir(parents=True, exist_ok=True)
    DOCS_IMG_DIR.mkdir(parents=True, exist_ok=True)

    hash_before = sha256_file(SRC_WORKBOOK)
    print(f"[INFO] Source workbook SHA-256 (before): {hash_before}")

    print("[1/4] Generating cover_1280x720.png (+ watermarked preview)...")
    build_cover_image(RELEASE_DIR / "cover_1280x720.png", DOCS_IMG_DIR / "cover_1280x720.png")

    print("[2/4] Generating gallery_01.png .. gallery_05.png (+ watermarked previews)...")
    for spec in SLIDE_SPECS:
        build_gallery_slide(spec, RELEASE_DIR / spec["out"], DOCS_IMG_DIR / spec["out"])

    print("[3/4] Generating Quick_Start_Guide.pdf...")
    pdf_path = RELEASE_DIR / "Quick_Start_Guide.pdf"
    build_quick_start_pdf(pdf_path)

    print("[4/4] Building 13_Week_Cash_Flow_Model_Pack.zip...")
    zip_path = RELEASE_DIR / "13_Week_Cash_Flow_Model_Pack.zip"
    build_zip_pack(zip_path, pdf_path)

    hash_after = sha256_file(SRC_WORKBOOK)
    assert hash_before == hash_after, f"SOURCE WORKBOOK HASH CHANGED: {hash_before} != {hash_after}"
    print(f"[OK] Source workbook SHA-256 (after) : {hash_after} (UNCHANGED)")
    print("[DONE] Phase 1 commercial assets generated successfully.")


if __name__ == "__main__":
    main()
