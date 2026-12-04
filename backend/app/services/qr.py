"""Shop QR codes. The QR always encodes the shop's permanent public link, so it never changes on its own.
segno is pure Python (no compiled parts). Pillow builds the branded card; the PDF draws the QR as vector squares."""
import io
import re
import segno
from PIL import Image, ImageDraw, ImageFont

from ..config import settings
from .pdf import SimplePDF

SLUG_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{1,58}[a-z0-9])$")
TAGLINE = "Scan to Place Your Printing Order"


def shop_url(slug: str) -> str:
    return f"{settings.PUBLIC_BASE_URL}/shop/{slug}"


def qr_target(slug: str) -> str:
    return shop_url(slug) + "?src=qr"   # src=qr only labels the visit; the shop is identified by the slug


def _qr(slug: str):
    return segno.make(qr_target(slug), error="q", micro=False)  # 'Q' = 25% damage tolerance, good for print


def png(slug: str, size_px: int = 2000) -> bytes:
    q = _qr(slug)
    w = q.symbol_size(scale=1, border=4)[0]
    buf = io.BytesIO()
    q.save(buf, kind="png", scale=max(4, size_px // w), border=4, dark="#000000", light="#ffffff")
    return buf.getvalue()


def _font(size: int, bold=False):
    for name in (["DejaVuSans-Bold.ttf", "arialbd.ttf"] if bold else ["DejaVuSans.ttf", "arial.ttf"]):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def branded_png(name: str, slug: str) -> bytes:
    """Printable card: shop initial badge, name, tagline, QR (with a clean quiet zone) and the URL."""
    W, H = 1200, 1650
    img = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 260], fill=(67, 56, 202))
    d.ellipse([W // 2 - 70, 40, W // 2 + 70, 180], fill="white")
    initial = (name.strip()[:1] or "P").upper()
    f = _font(90, True)
    tw = d.textlength(initial, font=f)
    d.text((W // 2 - tw / 2, 55), initial, fill=(67, 56, 202), font=f)
    for text, y, size, bold, color in ((name[:40], 320, 64, True, (15, 23, 42)), (TAGLINE, 410, 44, False, (71, 85, 105))):
        ft = _font(size, bold)
        while d.textlength(text, font=ft) > W - 100 and size > 24:
            size -= 4; ft = _font(size, bold)
        d.text(((W - d.textlength(text, font=ft)) / 2, y), text, fill=color, font=ft)
    qr_img = Image.open(io.BytesIO(png(slug, 900))).convert("RGB").resize((900, 900), Image.NEAREST)
    img.paste(qr_img, ((W - 900) // 2, 500))  # nothing is drawn over the QR or its white border
    url = shop_url(slug).replace("https://", "").replace("http://", "")
    fu = _font(34)
    d.text(((W - d.textlength(url, font=fu)) / 2, 1430), url, fill=(67, 56, 202), font=fu)
    fp = _font(26)
    foot = "Order online · Powered by PrintFlow AI"
    d.text(((W - d.textlength(foot, font=fp)) / 2, 1520), foot, fill=(148, 163, 184), font=fp)
    buf = io.BytesIO()
    img.save(buf, "PNG", dpi=(300, 300))
    return buf.getvalue()


def poster_pdf(name: str, slug: str) -> bytes:
    """A4 poster. The QR is drawn module by module as vector squares, so it is sharp at any print size."""
    q = _qr(slug)
    matrix = [list(row) for row in q.matrix]
    n = len(matrix)
    pdf = SimplePDF()
    W, H = pdf.W, pdf.H
    pdf.rect(0, H - 120, W, 120, fill=(0.26, 0.22, 0.79))
    pdf.text(W / 2 - len(name[:40]) * 7.2, H - 75, name[:40], 26, True, (1, 1, 1))
    pdf.text(W / 2 - len(TAGLINE) * 4.6, H - 165, TAGLINE, 18, False, (0.28, 0.33, 0.41))
    size = 340.0
    quiet = size * 4 / (n + 8)
    cell = (size - 2 * quiet) / n
    x0, y0 = (W - size) / 2, H - 200 - size
    pdf.rect(x0, y0, size, size, fill=(1, 1, 1))
    for r, row in enumerate(matrix):
        c = 0
        while c < n:  # merge horizontal runs of dark modules into one rectangle
            if row[c]:
                start = c
                while c < n and row[c]:
                    c += 1
                pdf.rect(x0 + quiet + start * cell, y0 + size - quiet - (r + 1) * cell, (c - start) * cell + 0.01, cell + 0.01, fill=(0, 0, 0))
            else:
                c += 1
    url = shop_url(slug).replace("https://", "").replace("http://", "")
    pdf.text(W / 2 - len(url) * 3.6, y0 - 30, url, 13, True, (0.26, 0.22, 0.79))
    steps = ["1. Open your phone camera and point it at the code", "2. Tap the link that appears",
             "3. Tell us what you need - get an estimate in minutes"]
    for i, st in enumerate(steps):
        pdf.text(W / 2 - 170, y0 - 75 - i * 22, st, 12, False, (0.2, 0.2, 0.25))
    pdf.text(W / 2 - 95, 40, "Powered by PrintFlow AI", 9, False, (0.55, 0.55, 0.6))
    return pdf.output()
