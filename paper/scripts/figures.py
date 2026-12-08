"""Build the paper's figure PDFs in paper/figures/.

Run from the repository root:

    uv run --with cairosvg --with playwright python paper/scripts/figures.py

- Figure 1 is a restack-style SVG (paper/figures/src/fig1-fabrics.svg). Its colours are CSS custom
  properties, so Chromium renders it with the light colour scheme and prints it to PDF.
- Figures 2, 4 and 5 are the matplotlib SVGs of the phase 3 reports, converted with cairosvg.
- Figure 3 is the ring row of phase3/figures/p3u2-collectives.svg. It is redrawn from the stored
  P3-U2 curves with the report's own plotting function, then converted with cairosvg.
"""

import json
from pathlib import Path

import cairosvg
from playwright.sync_api import sync_playwright

from rnglab.experiments import collective_lp

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "paper" / "figures"
P3U2_RUN = ROOT / "results" / "p3u2-collectives" / "20261208T052419Z-eb6b6ec" / "result.json"

CONVERTED = {
    "fig2-switches.pdf": ROOT / "phase3" / "figures" / "p3u1-switches.svg",
    "fig4-transport.pdf": ROOT / "phase3" / "figures" / "p3u4-completion.svg",
    "fig5-weighted.pdf": ROOT / "phase3" / "figures" / "p3u5-completion.svg",
}


def chromium_pdf(svg: Path, pdf: Path) -> None:
    text = svg.read_text()
    head = text[: text.index(">") + 1]
    width = head.split('width="')[1].split('"')[0]
    height = head.split('height="')[1].split('"')[0]
    page_css = f"@page {{ size: {width}px {height}px; margin: 0 }} html, body {{ margin: 0 }} svg {{ display: block }}"
    html = f"<!doctype html><html><head><meta charset='utf-8'><style>{page_css}</style></head><body>{text}</body></html>"
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.emulate_media(color_scheme="light", media="print")
        page.set_content(html)
        page.pdf(path=str(pdf), width=f"{width}px", height=f"{height}px", print_background=True,
                 margin={"top": "0", "right": "0", "bottom": "0", "left": "0"}, page_ranges="1")
        browser.close()


def ring_row(svg: Path) -> None:
    run = json.loads(P3U2_RUN.read_text())
    config = dict(run["config"], collectives=[{"name": "ring"}])
    collective_lp._plot_collectives(run["result"]["curves"], config, svg)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    chromium_pdf(OUT / "src" / "fig1-fabrics.svg", OUT / "fig1-fabrics.pdf")
    ring_svg = OUT / "src" / "fig3-collectives-ring.svg"
    ring_row(ring_svg)
    cairosvg.svg2pdf(url=str(ring_svg), write_to=str(OUT / "fig3-collectives.pdf"))
    for name, svg in CONVERTED.items():
        cairosvg.svg2pdf(url=str(svg), write_to=str(OUT / name))
    for pdf in sorted(OUT.glob("*.pdf")):
        print(pdf.relative_to(ROOT), pdf.stat().st_size)


if __name__ == "__main__":
    main()
