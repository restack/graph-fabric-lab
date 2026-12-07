"""Re-read the RNG p=16 curve of paper Figure 7 at path length 3 from the PDF pixels.

Usage: uv run --with pillow python scripts/read_figure7.py   (needs poppler's pdftoppm)

Renders page 7 at 600 dpi, finds the solid gridlines for y = 0.2..0.8 and x = 1..4,
fits a line to the light blue solid segment between path lengths 3 and 4 (clear of
the dashed model line along y = 1.0), and prints its value at 3 and 4. The value at
4 must come out near 1.0, which checks the fit.
"""

import subprocess
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

PDF = Path(__file__).resolve().parents[1] / "sources" / "rng-2604.15261v3.pdf"
RNG_P16 = np.array([76, 151, 191])  # matplotlib's light blue solid line


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["pdftoppm", "-f", "7", "-l", "7", "-r", "600", "-png", str(PDF), f"{tmp}/p"], check=True)
        page = np.asarray(Image.open(next(Path(tmp).glob("*.png"))).convert("RGB")).astype(int)
    h, w, _ = page.shape
    fig = page[int(h * 0.10) : int(h * 0.22), int(w * 0.52) : int(w * 0.78)]
    gray = (np.abs(fig - 128) < 30).all(axis=2)
    rows = _centres(np.flatnonzero(gray.sum(axis=1) > fig.shape[1] * 0.3))  # y = 0.8, 0.6, 0.4, 0.2
    cols = _centres(np.flatnonzero(gray.sum(axis=0) > fig.shape[0] * 0.3))  # x = 1, 2, 3, 4
    y_of = np.polyfit(rows, [0.8, 0.6, 0.4, 0.2], 1)
    x3, x4 = cols[2], cols[3]
    xs, ys = [], []
    for x in range(int(x3) + 10, int(x4) - 10):
        hit = np.flatnonzero(np.abs(fig[:, x] - RNG_P16).sum(axis=1) < 40)
        hit = hit[(hit > np.polyval(np.polyfit([0.8, 0.6], rows[:2], 1), 1.0) + 8) & (hit < rows[0])]
        if hit.size:
            xs.append(x)
            ys.append(hit.mean())
    line = np.polyfit(xs, ys, 1)
    for x, label in ((x3, 3), (x4, 4)):
        print(f"RNG p=16 CDF({label}) = {np.polyval(y_of, np.polyval(line, x)):.4f}  ({len(xs)} pixel columns)")


def _centres(indices: np.ndarray) -> np.ndarray:
    groups = np.split(indices, np.flatnonzero(np.diff(indices) > 1) + 1)
    return np.array([g.mean() for g in groups])


if __name__ == "__main__":
    main()
