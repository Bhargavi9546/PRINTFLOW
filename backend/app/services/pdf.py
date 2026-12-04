"""Tiny dependency-free PDF writer (text, lines, filled boxes) used for invoices.
Pure Python on purpose: no compiled libraries that Windows Application Control could block."""


def _esc(t: str) -> str:
    t = str(t).replace("₹", "Rs. ").replace("–", "-").replace("—", "-").replace("×", "x")
    t = t.encode("latin-1", "replace").decode("latin-1")
    return t.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


class SimplePDF:
    W, H = 595.28, 841.89  # A4 in points

    def __init__(self):
        self.pages: list[list[str]] = []
        self.add_page()

    def add_page(self):
        self.pages.append([])
        self.y = self.H - 50

    @property
    def ops(self):
        return self.pages[-1]

    def text(self, x, y, s, size=10, bold=False, color=(0.1, 0.1, 0.15), align="left"):
        if align == "right":  # Helvetica average width estimate, good enough for numbers/labels
            x -= len(str(s)) * size * (0.56 if bold else 0.52)
        self.ops.append(f"BT {color[0]} {color[1]} {color[2]} rg /{'F2' if bold else 'F1'} {size} Tf {x:.2f} {y:.2f} Td ({_esc(s)}) Tj ET")

    def line(self, x1, y1, x2, y2, w=0.6, gray=0.8):
        self.ops.append(f"{gray} G {w} w {x1:.2f} {y1:.2f} m {x2:.2f} {y2:.2f} l S")

    def rect(self, x, y, w, h, fill=(0.95, 0.95, 0.98)):
        self.ops.append(f"{fill[0]} {fill[1]} {fill[2]} rg {x:.2f} {y:.2f} {w:.2f} {h:.2f} re f")

    def output(self) -> bytes:
        objs = ["<< /Type /Catalog /Pages 2 0 R >>", None,
                "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
                "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>"]
        kids = []
        for ops in self.pages:
            stream = "\n".join(ops).encode("latin-1", "replace")
            objs.append(f"<< /Length {len(stream)} >>\nstream\n" + stream.decode("latin-1") + "\nendstream")
            content_id = len(objs)
            objs.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {self.W} {self.H}] "
                        f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents {content_id} 0 R >>")
            kids.append(f"{len(objs)} 0 R")
        objs[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(kids)} >>"
        out, offsets = bytearray(b"%PDF-1.4\n"), []
        for i, o in enumerate(objs, 1):
            offsets.append(len(out))
            out += f"{i} 0 obj\n{o}\nendobj\n".encode("latin-1")
        xref = len(out)
        out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
        out += "".join(f"{o:010d} 00000 n \n" for o in offsets).encode()
        out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF".encode()
        return bytes(out)
