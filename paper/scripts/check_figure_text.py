"""Print the smallest text size of each figure in paper/main.pdf and fail below 7 pt.

Run from the repository root after building the paper:

    uv run --with pymupdf python paper/scripts/check_figure_text.py

Sizes are read from the page, so they include the scaling of \\includegraphics. Figure text is any
span whose font is not one of the paper's own fonts (Libertine, Biolinum, the TeX math fonts and
Inconsolata). Each figure sits on its own page here, so the figure is named by its caption.
"""

import re
import sys
from pathlib import Path

import pymupdf

PDF = Path(__file__).resolve().parents[1] / "main.pdf"
PAPER_FONTS = ("LinLibertine", "LinBiolinum", "LibertineMath", "MinLib", "tx", "Inconsolata")
MIN_PT = 7.0


def main() -> int:
    failed = False
    for page in pymupdf.open(PDF):
        spans = [s for b in page.get_text("dict")["blocks"] for line in b.get("lines", []) for s in line["spans"]
                 if s["text"].strip()]
        sizes = [s["size"] for s in spans if not s["font"].startswith(PAPER_FONTS)]
        if not sizes:
            continue
        captions = sorted({m.group(1) for s in spans for m in [re.match(r"Figure (\d+):", s["text"])] if m})
        smallest = min(sizes)
        failed |= smallest < MIN_PT
        print(f"page {page.number + 1}, figure {', '.join(captions) or '?'}: smallest text {smallest:.2f} pt"
              + ("  BELOW 7 pt" if smallest < MIN_PT else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
