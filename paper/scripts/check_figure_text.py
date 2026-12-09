"""Check printed label sizes for every captioned figure in paper/main.pdf.

Run from the repository root after building the paper:
    uv run --with pymupdf python paper/scripts/check_figure_text.py
"""

import re
import sys
from pathlib import Path

import pymupdf

PDF = Path(__file__).resolve().parents[1] / "main.pdf"
MIN_PT = 7.0


def main() -> int:
    checked = set()
    failed = False
    with pymupdf.open(PDF) as doc:
        for page in doc:
            captions = [m.group(1) for block in page.get_text("blocks")
                        if (m := re.match(r"Figure\s+(\d+)\s*:", block[4]))]
            if not captions:
                continue
            # Tectonic imports each figure PDF as a Form XObject. Fonts in
            # those forms have a referring xref, unlike the page's TeX fonts.
            figure_fonts = {
                f"Type3 ({xref} 0 R)" if kind == "Type3" else name.split("+")[-1].removesuffix("-Identity-H")
                for xref, _, kind, name, _, _, ref in page.get_fonts(full=True) if ref
            }
            sizes = [s["size"] for block in page.get_text("dict")["blocks"]
                     for line in block.get("lines", []) for s in line["spans"]
                     if s["font"] in figure_fonts and s["text"].strip()]
            if not sizes:
                raise ValueError(f"No figure labels found on page {page.number + 1}")
            smallest = min(sizes)
            failed |= smallest < MIN_PT
            checked.update(captions)
            print(f"page {page.number + 1}, figure {', '.join(captions)}: smallest text {smallest:.2f} pt"
                  + ("  BELOW 7 pt" if smallest < MIN_PT else ""))
    expected = {p.stem.split("-")[0][3:] for p in (PDF.parent / "figures").glob("fig*-*.pdf")}
    if checked != expected:
        raise ValueError(f"Captioned figures {sorted(checked)} differ from figure PDFs {sorted(expected)}")
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
