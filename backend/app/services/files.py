"""Basic design-file inspection with PyMuPDF and Pillow.
Reports what was detected AND what cannot be verified. Never claims 'print-ready'."""
import io
try:
    import pymupdf as fitz  # PyMuPDF
except Exception:  # PyMuPDF missing or blocked on this PC
    fitz = None
from PIL import Image

MM_PER_PT = 25.4 / 72
ALLOWED = {".pdf": b"%PDF", ".png": b"\x89PNG", ".jpg": b"\xff\xd8\xff", ".jpeg": b"\xff\xd8\xff"}
BLEED_MM = 3.0

# Trim sizes in mm
TRIM_SIZES = {
    "3.5 x 2 in (Standard)": (88.9, 50.8), "A4": (210, 297), "A5": (148, 210), "A6": (105, 148),
    "DL": (99, 210), "Letter": (215.9, 279.4),
}

ALWAYS_UNVERIFIED = [
    "Colour profile accuracy (CMYK vs RGB conversion results)",
    "Whether important text sits inside the safe zone",
    "Spelling and content correctness",
    "Overprint / rich-black settings",
]


def validate_type(filename: str, head: bytes) -> str:
    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ALLOWED:
        raise ValueError("Only PDF, JPG and PNG files are allowed")
    if not head.startswith(ALLOWED[ext]):
        raise ValueError("File content does not match its extension")
    return "pdf" if ext == ".pdf" else ext.strip(".").replace("jpeg", "jpg")


def _match_trim(w_mm: float, h_mm: float, trim: tuple | None) -> tuple[str, str]:
    if not trim:
        return "unknown", "Order size not set, so page size could not be compared"
    tw, th = sorted(trim)
    w, h = sorted((w_mm, h_mm))
    if abs(w - tw) < 1 and abs(h - th) < 1:
        return "no_bleed", "Page equals trim size: no bleed area detected (3 mm bleed recommended)"
    if abs(w - (tw + 2 * BLEED_MM)) < 1 and abs(h - (th + 2 * BLEED_MM)) < 1:
        return "bleed_ok", "Page size matches trim + 3 mm bleed on each side"
    return "mismatch", f"Page {w_mm:.1f}×{h_mm:.1f} mm does not match ordered size {trim[0]}×{trim[1]} mm"


SUGGEST = {
    "no_bleed": "Re-export the PDF with 3 mm bleed on every side (e.g. Canva: Share > Download > PDF Print > tick 'Crop marks and bleed').",
    "mismatch": "Set the document size to the ordered trim size (plus 3 mm bleed each side) and export again.",
    "low_res_error": "Use the original high-resolution image or a vector logo; resizing a small image up will not help.",
    "low_res_warning": "If possible, use a 300 DPI image at the final print size for sharp results.",
    "rgb": "Ask your designer for a CMYK export, or expect slight colour differences on paper.",
    "aspect": "Crop or redesign to the ordered proportions so nothing important gets trimmed.",
    "safe_zone": "Move text and logos at least 3 mm inside the trim edge.",
    "pdf_images": "Replace low-resolution pictures inside the PDF with higher-quality versions.",
}


def _check(checks, name, status, detail, fix=None):
    checks.append({"check": name, "status": status, "detail": detail, "fix": fix})


def inspect(data: bytes, ftype: str, size_label: str | None) -> dict:
    """Returns checks with status error | warning | ok | not_checked. Never declares a file print-ready."""
    trim = TRIM_SIZES.get(size_label or "")
    info, checks = {}, []
    _check(checks, "File type", "ok", f"{ftype.upper()} file with valid content")
    if ftype == "pdf" and fitz is None:
        info["note"] = "PDF engine (PyMuPDF) is not available on this server"
        _check(checks, "PDF page size and bleed", "not_checked", "PDF inspection unavailable on this server")
        _check(checks, "Image resolution inside PDF", "not_checked", "PDF inspection unavailable on this server")
    elif ftype == "pdf":
        doc = fitz.open(stream=data, filetype="pdf")
        info["pages"] = doc.page_count
        pages = [{"width_mm": round(p.rect.width * MM_PER_PT, 1), "height_mm": round(p.rect.height * MM_PER_PT, 1)} for p in doc]
        info["page_sizes"] = pages[:10]
        if pages:
            code, msg = _match_trim(pages[0]["width_mm"], pages[0]["height_mm"], trim)
            info["bleed_check"] = msg
            status = {"bleed_ok": "ok", "no_bleed": "warning", "mismatch": "error", "unknown": "not_checked"}[code]
            _check(checks, "Page size and bleed", status, msg, SUGGEST.get(code))
            if trim and code in ("bleed_ok", "no_bleed"):
                # safe zone: text blocks closer than 3 mm to the trim edge
                pg = doc[0]
                off = BLEED_MM / MM_PER_PT if code == "bleed_ok" else 0
                safe = 3 / MM_PER_PT
                x0, y0, x1, y1 = pg.rect.x0 + off, pg.rect.y0 + off, pg.rect.x1 - off, pg.rect.y1 - off
                close = [b for b in pg.get_text("blocks") if b[4].strip() and (b[0] < x0 + safe or b[1] < y0 + safe or b[2] > x1 - safe or b[3] > y1 - safe)]
                if close:
                    _check(checks, "Safe margin (text)", "warning", f"{len(close)} text block(s) within 3 mm of the trim edge", SUGGEST["safe_zone"])
                else:
                    _check(checks, "Safe margin (text)", "ok", "No live text found within 3 mm of the trim edge (outlined text and images are not checked)")
        fonts = {f[3] for p in doc for f in p.get_fonts()}
        info["fonts_found"] = sorted(fonts)[:10]
        low = 0
        for p in doc:
            for img in p.get_images(full=True):
                try:
                    bbox = p.get_image_bbox(img)
                    if bbox.width > 0 and img[2] / (bbox.width / 72) < 250:
                        low += 1
                except Exception:
                    pass
        if low:
            _check(checks, "Image resolution inside PDF", "warning", f"{low} image(s) appear below 250 DPI at placed size", SUGGEST["pdf_images"])
        else:
            _check(checks, "Image resolution inside PDF", "ok", "No low-resolution images detected")
        _check(checks, "Font embedding", "not_checked", f"Fonts listed ({len(fonts)}) but embedding is not fully verified")
        doc.close()
    else:
        im = Image.open(io.BytesIO(data))
        info.update({"width_px": im.width, "height_px": im.height, "mode": im.mode})
        dpi = im.info.get("dpi")
        info["dpi_metadata"] = round(dpi[0]) if dpi else None
        _check(checks, "Colour mode", "ok" if im.mode == "CMYK" else "warning",
               f"Image is {im.mode}" + ("" if im.mode == "CMYK" else ", not CMYK. Colours may shift when printed"),
               None if im.mode == "CMYK" else SUGGEST["rgb"])
        if trim:
            eff = max(im.width, im.height) / (max(trim) / 25.4)
            info["effective_dpi_at_trim"] = round(eff)
            if eff < 150:
                _check(checks, "Resolution at print size", "error", f"~{eff:.0f} DPI at the ordered size (300 recommended, under 150 looks blurry)", SUGGEST["low_res_error"])
            elif eff < 300:
                _check(checks, "Resolution at print size", "warning", f"~{eff:.0f} DPI at the ordered size (300 recommended)", SUGGEST["low_res_warning"])
            else:
                _check(checks, "Resolution at print size", "ok", f"~{eff:.0f} DPI at the ordered size")
            ratio_img = max(im.width, im.height) / min(im.width, im.height)
            ratio_trim = max(trim) / min(trim)
            ok = abs(ratio_img - ratio_trim) <= 0.05
            _check(checks, "Proportions vs ordered size", "ok" if ok else "warning",
                   "Matches the ordered size" if ok else "Image proportions differ from the ordered size; cropping may occur",
                   None if ok else SUGGEST["aspect"])
        else:
            _check(checks, "Resolution at print size", "not_checked", "Order size not set yet")
        _check(checks, "Bleed", "not_checked", "Bleed cannot be reliably detected in flat images")
        _check(checks, "Safe margin", "not_checked", "Text position cannot be detected in flat images")
    for u in ALWAYS_UNVERIFIED:
        _check(checks, u, "not_checked", "Needs a human prepress review")
    errors = [c for c in checks if c["status"] == "error"]
    warnings = [c for c in checks if c["status"] == "warning"]
    verdict = ("Problems found. Please fix them before printing." if errors else
               "Possible issues found. Please review the warnings." if warnings else
               "Basic checks passed. A manual prepress review is still required before printing.")
    return {"info": info, "checks": checks, "errors": len(errors), "warnings": len(warnings),
            # kept for older screens:
            "detected_issues": [c["detail"] for c in errors + warnings],
            "cannot_verify": [c["check"] + ": " + c["detail"] for c in checks if c["status"] == "not_checked"],
            "verdict": verdict, "print_ready_claimed": False}
