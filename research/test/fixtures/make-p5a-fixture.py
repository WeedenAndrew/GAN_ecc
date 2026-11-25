"""Writes a 32-page text PDF for the cache-fix 5A checks (Claude, 2026-11-23). Standard library only.
The phrase "Crude oil carry row" appears once, on page 30, past character 100,000 of the extracted text."""
import sys
pages = []
for p in range(1, 33):
    rows = [f"Filler page {p} line {r:02d} commodity currency bond equity carry text abcdefghij" for r in range(50)]
    if p == 30:
        rows[20] = "Table 2 Crude oil carry row mean 0.217 Sharpe 0.41"
    pages.append(rows)
objs = ["<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [%s] /Count %d >>" % (" ".join(f"{4 + 2 * i} 0 R" for i in range(len(pages))), len(pages)),
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
for i, page in enumerate(pages):
    body = "BT /F1 8 Tf 36 760 Td " + " 0 -14 Td ".join(f"({t}) Tj" for t in page) + " ET"
    objs.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R >> >> /Contents {5 + 2 * i} 0 R >>")
    objs.append(f"<< /Length {len(body)} >>\nstream\n{body}\nendstream")
out = b"%PDF-1.4\n"; offsets = []
for n, o in enumerate(objs, 1):
    offsets.append(len(out)); out += f"{n} 0 obj\n{o}\nendobj\n".encode("latin-1")
x = len(out)
out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode() + b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{x}\n%%EOF\n".encode()
open(sys.argv[1], "wb").write(out)
