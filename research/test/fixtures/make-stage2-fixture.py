"""Writes a two-page text PDF for the cache-fix stage 2 checks (Claude, 2026-11-23). Standard library only."""
import sys
lines = [["Table 2 Commodity carry fixture", "Commodity carry mean 0.111 Sharpe 0.74"],
         ["Page two crude oil row fixture"]]
objs = ["<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [%s] /Count %d >>" % (" ".join(f"{4 + 2 * i} 0 R" for i in range(len(lines))), len(lines)),
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
for i, page in enumerate(lines):
    body = "BT /F1 12 Tf 72 720 Td " + " 0 -16 Td ".join(f"({t}) Tj" for t in page) + " ET"
    objs.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R >> >> /Contents {5 + 2 * i} 0 R >>")
    objs.append(f"<< /Length {len(body)} >>\nstream\n{body}\nendstream")
out = b"%PDF-1.4\n"; offsets = []
for n, o in enumerate(objs, 1):
    offsets.append(len(out)); out += f"{n} 0 obj\n{o}\nendobj\n".encode("latin-1")
x = len(out)
out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode() + b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{x}\n%%EOF\n".encode()
open(sys.argv[1], "wb").write(out)
