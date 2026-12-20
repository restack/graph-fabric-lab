"""Post hoc P3-U22. Revisit all prices without M and count nonuniform point groups.

Run with uv run --frozen python scripts/p3u22_report.py [--check] from a full checkout.
"""

import argparse
import io
import json
import math
from fractions import Fraction

import matplotlib as mpl
from gate_units import p3u22 as gate
from matplotlib.figure import Figure

from rnglab.experiments import adversarial_audit as aa
from rnglab.experiments import first_hop as exp
from rnglab.experiments import first_hop_rows as audit
from rnglab.experiments import reassigned_load as source


def identity(row):
    return row["fabric_sha256"], row["traffic_sha"]


def controls(cfg):
    h = source._read(cfg["source"])
    bounds = {}
    for batch in h["result"]["batches"]:
        for group in [*[block["records"] for block in batch["blocks"]], batch.get("controls", ())]:
            for row in group:
                key = identity(row)
                if key in bounds:
                    raise ValueError("duplicate full control")
                bounds[key] = row["upper"]
    return bounds


def count(draw, row, upper, cfg):
    if row["status"] != "Optimal":
        raise ValueError("incomplete first-hop study")
    model, route, tr = exp.reconstruct(draw)
    g = model.graph
    prices = gate.unpack(row["prices"], g.nbr.size)
    bound, gap, savings = audit.price_rows(g, route, aa.sigma_of(tr), prices, cfg["bound_scale"])
    if bound != Fraction(row["lower"]):
        raise ValueError("direct price replay differs from the visit matrix")
    needed = audit.required(g, gap, savings)
    enough = audit.feasible(g, route, tr, upper)
    if any(x > y for x, y in zip(needed, enough, strict=True)):
        raise ValueError("pointing row bounds inconsistent")
    return needed, enough


ROOT = gate.ROOT
SIZES = (20480, 81920)
TITLES = {"reassigned": "재배정", "counting": "배선별 counting", "search": "무작위",
          "u8_counting": "U8 counting", "a_plant": "A 배선 대조", "a_template": "A 틀 대조"}
NAVY, TEAL, GRAY, RUST = "#17324D", "#087D72", "#536C82", "#A94B19"


def outward(x, up, places=6):
    factor = 10**places
    n = (math.ceil if up else math.floor)(x * factor)
    return f"{n // factor}.{n % factor:0{places}}"


def stats(group, key):
    data = [Fraction(row[key]) for row in group]
    a, b, c = [outward(x, key == "upper") for x in (sum(data) / len(data), min(data), max(data))]
    return f"{a} [{b}, {c}]"


def appendix(rows):
    lines = [
        "# P3-U22 계산표", "",
        ("[분석](u22.md)과 [설정](../../docs/experiments/p3u22-first-hop.md)을 함께 본다. "
        "정수 가격으로 얻은 하한 L은 내리고, 정수 유량으로 얻은 상한 U는 올린다. [측정]"), "",
        "## 1. 입력 종류별 첫 홉 최적 부하의 범위", "",
        ("산술평균 [최소, 최대]를 적었다. 주 표본은 재배정의 부분집합이다. "
        "전체 행은 135개 순열에 같은 비중을 주었고, 한 배선 안의 수요들은 독립 표본이 아니다. [측정]"), "",
        "| GPU | 입력 | 건수 | L | U | L > 1 |",
        "|---:|---|---:|---:|---:|---:|",
    ]
    for size in SIZES:
        scale = [r for r in rows if r["gpus"] == size]
        groups = [("주 표본", [r for r in scale if r["primary"]])]
        groups.extend((title, [r for r in scale if r["kind"] == kind]) for kind, title in TITLES.items())
        for name, group in [*groups, ("전체", scale)]:
            if group:
                n = sum(Fraction(r["lower"]) > 1 for r in group)
                lines.append(f"| {size:,} | {name} | {len(group)} | {stats(group, 'lower')} | "
                             f"{stats(group, 'upper')} | {n} |")
    lines += ["", "## 2. 순열별 첫 홉 부하와 기본 분할을 바꿀 중간 행 수", "",
              ("전체 가중치 U는 U20 H의 정수 유량으로 가능한 부하다. "
              "행 수 구간은 용량 1을 지키기 위해 필요한 수의 하한과 그 유량에서 실제 사용한 수다. "
              "레일 전체의 행 수, 변경하는 스위치 수, 한 스위치에 걸리는 최대 행 수를 각각 센다. "
              "별표는 U21 패킷 실험에 쓴 입력이다. 행 수는 사후 분석이다. [측정, 추론]"), "",
              "| GPU | 시드 | 종류 | 번호 | 수요 ID | 전체 가중치 U | 첫 홉 전용 [L, U] | 중간 행 | 스위치 | 최대 행 |",
              "|---:|---:|---|---:|---|---:|---:|---:|---:|---:|"]
    for r in rows:
        k = TITLES[r["kind"]] + (" ★" if r["primary"] else "")
        gap = f"{outward(Fraction(r['lower']), False)}, {outward(Fraction(r['upper']), True)}"
        limits = " | ".join(f"{l}~{h}" for l, h in zip(r["necessary"], r["sufficient"], strict=True))
        lines.append(f"| {r['gpus']:,} | {r['seed']} | {k} | {r['index']} | {r['traffic_sha']} | "
                     f"{r['full_upper']} | [{gap}] | {limits} |")
    return "\n".join(lines) + "\n"


def chart(rows):
    """Compare two rigorous endpoints on the six paired H inputs."""
    fig = Figure(figsize=(11, 4.8), facecolor="white")
    fig.text(.035, .912, "First-hop weights alone leave all six stress cases above capacity",
             color=NAVY, size=15, weight="bold")
    fig.text(.035, .842, "Full weights  ·  feasible upper bound", size=11, color=TEAL, weight="bold")
    fig.text(.52, .842, "First hop only  ·  proven lower bound", size=11, color=RUST, weight="bold")
    ax = fig.add_axes((.225, .18, .725, .60))
    ax.set_xlim(.94, 1.125)
    ax.set_ylim(-.65, 6.15)
    ax.axvspan(.94, 1, color="#F0F8F6")
    ax.axvline(1, ymax=.91, color=NAVY, linewidth=1.3, linestyle=(0, (3, 3)))
    ax.text(1, 5.72, "capacity", color=NAVY, ha="center", va="bottom", size=9)
    ax.axhline(2.65, color="#D0DDE3", linewidth=1)
    ax.spines[:].set_visible(False)
    ys = [5.3, 4.3, 3.3, 2, 1, 0]
    labels = []
    data = sorted((r for r in rows if r["primary"]), key=lambda r: (r["gpus"], r["seed"]))
    for y, r in zip(ys, data, strict=True):
        hi, lo = Fraction(r["full_upper"]), Fraction(r["lower"])
        if not hi <= 1 < lo:
            raise ValueError("paired headline must be revisited")
        labels.append(f"{r['gpus']:,} GPUs    /    seed {r['seed']}")
        ax.plot([float(hi), float(lo)], [y, y], color="#AABBC9", lw=1.65)
        for value, up, marker, color, offset, align in ((hi, True, "o", TEAL, -10, "right"),
                                                       (lo, False, "D", RUST, 10, "left")):
            ax.plot(float(value), y, color=color, marker=marker, markersize=7)
            ax.annotate(outward(value, up, 4), (float(value), y), xytext=(offset, 0),
                        textcoords="offset points", color=color, va="center", ha=align, weight="bold", size=10)
    ax.set_yticks(ys, labels)
    ax.set_xticks([.95, 1., 1.05, 1.10])
    ax.tick_params(axis="y", colors=NAVY, length=0, pad=11)
    ax.tick_params(axis="x", colors=GRAY, length=0, pad=5)
    ax.set_xlabel("Peak directed link load / capacity   ·   400 Gb/s NICs, 100 Gb/s lanes", color=GRAY, labelpad=10)
    return fig


def svg(fig):
    buf = io.StringIO()
    with mpl.rc_context({"svg.hashsalt": "p3u22", "svg.fonttype": "none"}):
        fig.savefig(buf, format="svg", metadata={"Date": None})
    return "\n".join(line.rstrip() for line in buf.getvalue().splitlines()) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="verify the table and SVG without modifying either")
    args = parser.parse_args()
    path = max((ROOT / "results" / gate.NAME).glob("*/result.json"))
    record = json.loads(path.read_bytes())
    cfg = record["config"]
    pending = {identity(r): r for r in gate.validate(record)}
    full = controls(cfg)
    rows = []
    for group in exp.groups(cfg):
        for draw in group:
            key = identity(draw.identity)
            row = pending.pop(key)
            needed, enough = count(draw, row, full.pop(key), cfg)
            rows.append({**row, "necessary": needed, "sufficient": enough})
    if pending or full:
        raise ValueError("unused sample")
    for path, text in [(ROOT / "phase3/notes/u22-data.md", appendix(rows)),
                       (ROOT / "phase3/figures/p3u22-first-hop.svg", svg(chart(rows)))]:
        if args.check:
            if not path.exists() or path.read_text() != text:
                raise SystemExit(f"{path} needs regeneration")
        else:
            path.write_text(text)
        print(path.relative_to(ROOT))
    print(f"{len(rows)} direct price replays and H flow checks")


if __name__ == "__main__":
    main()
