"""Turn the paper into page images for the website (site/paper/), after rebuilding molue.pdf.

    python paper/make_pages.py      # needs: pip install pymupdf

Images show on every phone; many phone browsers do not display a PDF inside a page.
"""
from pathlib import Path

import pymupdf

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "site" / "paper"

OUT.mkdir(parents=True, exist_ok=True)
for old in OUT.glob("page-*.png"):
    old.unlink()
doc = pymupdf.open(HERE / "molue.pdf")
for i, page in enumerate(doc, 1):
    page.get_pixmap(dpi=150).save(OUT / f"page-{i}.png")
print(f"{doc.page_count} pages to {OUT}")
