"""Draw docs/topologies/figures/degree-histogram.svg from the generators themselves.

Distinct-neighbour degree per ToR at the L scale (n=1000, d=64), seeds 1-3 pooled, for the three
generators whose graphs fall below d: configuration_model, and ShuffleBox with xor and transpose
box wiring (both merge parallel fiber paths, the default). random_regular is 64 everywhere.

    uv run python scripts/topology_degree_figure.py
"""

from pathlib import Path

import numpy as np

from rnglab import shufflebox, topology

N, D, SEEDS = 1000, 64, (1, 2, 3)
OUT = Path(__file__).resolve().parent.parent / "docs/topologies/figures/degree-histogram.svg"
SERIES = [
    ("configuration_model", lambda s: topology.configuration_model(N, D, s), "s1"),
    ("ShuffleBox xor", lambda s: shufflebox.generate(N, D, s, wiring="xor"), "s2"),
    ("ShuffleBox transpose", lambda s: shufflebox.generate(N, D, s, wiring="transpose"), "s3"),
]

STYLE = """  <style>
    svg {
      --bg: #101218; --ink: #e6e8ef; --ink-muted: #9fa6b8; --line: #303545; --edge: #626a80;
      --s1: #b2e879; --s2: #70c5d0; --s3: #e1ad7d;
    }
    @media (prefers-color-scheme: light) {
      svg {
        --bg: #f6f7fa; --ink: #15171f; --ink-muted: #5a6175; --line: #d9dce5; --edge: #7b8296;
        --s1: #257a0c; --s2: #2b7f8a; --s3: #a86224;
      }
    }
    text { font-family: 'DM Sans', Pretendard, 'Noto Sans CJK KR', 'Noto Sans KR', Arial, sans-serif; }
    .bg { fill: var(--bg); }
    .grid { stroke: var(--line); stroke-width: 1; }
    .axis { stroke: var(--edge); stroke-width: 1; }
    .tick { fill: var(--ink-muted); font-size: 15px; text-anchor: middle; }
    .tick-end { fill: var(--ink-muted); font-size: 15px; text-anchor: end; }
    .label { fill: var(--ink); font-size: 15px; }
    .mono { font-family: 'IBM Plex Mono', 'Courier New', monospace; }
    .s1 { fill: var(--s1); } .s2 { fill: var(--s2); } .s3 { fill: var(--s3); }
  </style>"""


def degrees(make) -> np.ndarray:
    return np.concatenate([make(s).degree for s in SEEDS])


def main() -> None:
    data = [(name, degrees(make), cls) for name, make, cls in SERIES]
    lo = int(min(deg.min() for _, deg, _ in data))
    bins = np.arange(lo, D + 1)
    frac = [np.bincount(deg - lo, minlength=bins.size) / deg.size for _, deg, _ in data]
    top = 0.05 * np.ceil(max(f.max() for f in frac) / 0.05)

    W, H = 960, 380
    x0, x1, y0, y1 = 70, 940, 300, 110  # plot box: left, right, bottom, top
    step = (x1 - x0) / bins.size
    bar = (step - 8) / len(data)
    ys = lambda v: y0 - (y0 - y1) * v / top
    body = [f'<rect class="bg" width="{W}" height="{H}"/>']
    for k in range(int(round(top / 0.05)) + 1):
        v = 0.05 * k
        body.append(f'<line class="grid" x1="{x0}" y1="{ys(v):.1f}" x2="{x1}" y2="{ys(v):.1f}"/>')
        body.append(f'<text class="tick-end mono" x="{x0 - 8}" y="{ys(v) + 5:.1f}">{round(100 * v)}%</text>')
    body.append(f'<line class="axis" x1="{x0}" y1="{y0}" x2="{x1}" y2="{y0}"/>')
    for i, b in enumerate(bins):
        cx = x0 + step * (i + 0.5)
        for j, f in enumerate(frac):
            x = x0 + step * i + 4 + bar * j
            body.append(f'<rect class="{data[j][2]}" x="{x:.1f}" y="{ys(f[i]):.1f}" width="{bar - 1:.1f}" '
                        f'height="{y0 - ys(f[i]):.1f}"/>')
        body.append(f'<text class="tick mono" x="{cx:.1f}" y="{y0 + 22}">{b}</text>')
    body.append(f'<text class="tick" x="{(x0 + x1) / 2:.0f}" y="{y0 + 50}">서로 다른 이웃 수 (d = 64)</text>')
    for j, (name, deg, cls) in enumerate(data):
        x = 80 + 300 * j
        body.append(f'<rect class="{cls}" x="{x}" y="22" width="14" height="14" rx="3"/>')
        body.append(f'<text class="label" x="{x + 22}" y="34">{name}</text>')
        body.append(f'<text class="tick-end mono" x="{x + 22}" y="60" style="text-anchor:start">'
                    f'평균 {deg.mean():.2f}, 최소 {deg.min()}</text>')
    body.append(f'<text class="tick-end" x="{x1}" y="92">n = 1000, seed 1–3, ToR 3000개의 비율</text>')

    desc = ("Distinct-neighbour degree of every ToR at n=1000, d=64, seeds 1-3 pooled. "
            + "; ".join(f"{name}: mean {deg.mean():.2f}, minimum {deg.min()}" for name, deg, _ in data)
            + ". random_regular gives 64 everywhere.")
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" '
           f'aria-labelledby="title desc">\n  <title id="title">Degree below d</title>\n'
           f'  <desc id="desc">{desc}</desc>\n{STYLE}\n' + "\n".join("  " + b for b in body) + "\n</svg>\n")
    OUT.write_text(svg)
    for name, deg, _ in data:
        print(f"{name}: mean {deg.mean():.3f} min {deg.min()} max {deg.max()}")
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
