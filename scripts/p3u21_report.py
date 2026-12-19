"""Generate P3-U21 tables and figures from the verified full workloads.

    uv run --frozen python scripts/p3u21_report.py [--check]
"""

import argparse
import io
import math
from pathlib import Path
from statistics import fmean

import matplotlib as mpl
from matplotlib.figure import Figure

import p3u21_verify as inputs

ROOT = Path(__file__).resolve().parents[1]
NOTES = ROOT / "phase3/notes/u21-data.md"
FIGURES = ROOT / "phase3/figures"
H, REG, TREE = inputs.FABRICS
COLLECTIVES = inputs.NAMES[:2]
TITLES = dict(ring="Ring", all_to_all="MoE", reassigned="H 재배정")
POLICY = dict(oblivious="균등", oracle="oracle", reps="REPS", single="단일 경로")
FABRIC = {H: "H", REG: "논리 RNG", TREE: "Clos"}
NAVY, TEAL, GRAY, RUST = "#17324D", "#087D72", "#536C82", "#A94B19"


def selected(rows, work, fabric, mode, field):
    by_seed = {r["seed"]: r[field] for r in rows
               if (r["workload"], r["fabric"], r["mode"]) == (work, fabric, mode)}
    return [by_seed[i] for i in (1, 2, 3)]


def fmt(x, digits=3):
    return f"{fmean(x):.{digits}f} [{min(x):.{digits}f}, {max(x):.{digits}f}]"


def comparisons():
    for mode in ("oblivious", "oracle", "reps"):
        yield mode, TREE, "reps" if mode == "reps" else "oblivious"
    for mode in ("oblivious", "oracle"):
        yield mode, TREE, "reps"
    for mode in ("oblivious", "oracle", "reps"):
        yield mode, REG, mode


def appendix(all_rows):
    lines = [
        "# P3-U21 · 시드별 패킷 비교와 부하",
        "",
        "[측정 조건과 해석](u21.md) · [20,480개 설정](../../docs/experiments/p3u21-packets-20480.md) · "
        "[81,920개 설정](../../docs/experiments/p3u21-packets-81920.md)",
        "",
        "표의 값은 시드 1–3의 산술평균 [최소, 최대]다. 비율은 같은 시드끼리 나눈 뒤 평균했다. "
        "H는 4×100G로 배선한 물리 RNG이며, 세 패브릭 모두 NIC는 400 Gb/s다. [측정]",
        "",
        "모든 작업 완료 시간은 연결별 완료 시각에서 다시 구했다. `uv run --frozen python scripts/p3u21_verify.py --tsv`로 "
        "시드별 원표를 출력하고 `uv run --frozen python scripts/p3u21_report.py`로 이 문서와 그림을 다시 만든다.",
        "",
    ]
    for gpus, rows in all_rows.items():
        lines.extend([
            f"## GPU {gpus:,}개",
            "",
            "### 같은 입력에서 나눈 완료 시간",
            "",
            "분자가 H다. Ring과 MoE 각각의 처음 세 행이 주 비교다. H 재배정은 1.15 기준에서 제외했다. [측정]",
            "",
            "| 작업 | H 방식 | 분모 | 시드 1 | 시드 2 | 시드 3 | 평균 [최소, 최대] |",
            "|---|---|---|---:|---:|---:|---:|",
        ])
        for work in inputs.NAMES:
            pairs = comparisons() if work in COLLECTIVES else [(mode, TREE, "oblivious") for mode in POLICY]
            for mode, fabric, other in pairs:
                nums = inputs.ratios(rows, work, (H, mode), (fabric, other))
                values = " | ".join(f"{x:.4f}" for x in nums)
                lines.append(f"| {TITLES[work]} | {POLICY[mode]} | {FABRIC[fabric]} {POLICY[other]} "
                             f"| {values} | {fmt(nums, 4)} |")
        lines.extend([
            "",
            "### 절대 시간과 전송률",
            "",
            "T는 마지막 송신 완료 시각이다. 유효 전송률은 전체 페이로드를 레일의 NIC 수와 T로 나눈 "
            "NIC당 평균이다. MoE는 두 단계를 합산했다. Tₙᵢ꜀은 U11과 호환되는 MTU 환산 시간이며, Tₛ는 헤더와 짧은 마지막 패킷을 반영한 직렬화 하한이다. [측정]",
            "",
            "| 작업 | 패브릭 | 방식 | T (μs) | T / Tₙᵢ꜀ | T / Tₛ | NIC당 유효 Gb/s |",
            "|---|---|---|---:|---:|---:|---:|",
        ])
        for work in inputs.NAMES:
            for fabric in inputs.FABRICS:
                for mode in POLICY:
                    group = [r for r in rows if (r["workload"], r["fabric"], r["mode"]) == (work, fabric, mode)]
                    if not group:
                        continue
                    t = [r["t_ps"] / 1e6 for r in group]
                    ratios = [r["over_nic"] for r in group]
                    serial = [r["over_serial"] for r in group]
                    goodput = [r["payload_gbps"] for r in group]
                    lines.append(f"| {TITLES[work]} | {FABRIC[fabric]} | {POLICY[mode]} "
                                 f"| {fmt(t, 1)} | {fmt(ratios)} | {fmt(serial)} | {fmt(goodput, 1)} |")
        lines.extend([
            "",
            "### 같은 랙에서 끝난 연결",
            "",
            "통신 상대와 데이터 양은 같지만 스위치에 붙은 NIC 수가 다르다. H와 논리 RNG는 같은 랙 배치를 쓴다. "
            "패브릭을 지나지 않은 연결의 비율을 입력별로 구했다. MoE는 두 단계의 연결을 모두 센다. "
            "재배정은 논리 RNG를 실행하지 않아 첫 비율은 H에서만 측정했다. [측정]",
            "",
            "| 작업 | 시드당 전체 연결 수 | H와 논리 RNG (%) | Clos (%) |",
            "|---|---:|---:|---:|",
        ])
        for work in inputs.NAMES:
            n, = {r["connections"] for r in rows if r["workload"] == work}
            values = [fmt([100 * x / n for x in selected(rows, work, fabric, "oblivious", "local")], 3)
                      for fabric in (H, TREE)]
            lines.append(f"| {TITLES[work]} | {n:,} | {values[0]} | {values[1]} |")
        lines.extend([
            "",
            "### ToR가 다른 H 연결의 전송률",
            "",
            "시작 시각이 0이고 NIC마다 연결이 하나인 두 부하에서만 비교했다. "
            "페이로드를 각 연결의 송신 완료 시각으로 나눈 값이다. 같은 ToR 안의 연결은 패브릭을 지나지 않아 제외했다. "
            "100 Gb/s 초과 연결 수는 세 시드를 합산했다. 나머지 열은 시드별 최솟값·중앙값·최댓값 각각의 평균과 범위다. [측정]",
            "",
            "| 작업 | 방식 | 100 Gb/s 초과 / 전체 | 최저 (Gb/s) | 중앙 (Gb/s) | 최고 (Gb/s) |",
            "|---|---|---:|---:|---:|---:|",
        ])
        for work in ("ring", "reassigned"):
            for mode in POLICY:
                subset = [r for r in rows if (r["workload"], r["fabric"], r["mode"]) == (work, H, mode)]
                if subset:
                    over = sum(r["above_100g"] for r in subset)
                    count = sum(r["remote_flows"] for r in subset)
                    stat = [fmt([r[k] for r in subset], 1) for k in ("remote_min", "remote_median", "remote_max")]
                    lines.append(f"| {TITLES[work]} | {POLICY[mode]} | {over:,} / {count:,} | "
                                 + " | ".join(stat) + " |")
        lines.extend([
            "",
            "### 링크별 최대 부하와 가중치",
            "",
            "수요를 NIC 속도로 주입한 유체 모형의 최대 방향별 부하를 링크 용량으로 나눴다. "
            "LP 해, 그 해에서 추출한 분할, 시뮬레이터에 넣은 정수 표의 재생을 따로 표시한다. "
            "Clos에 대해서는 가중치 파일을 생성하지 않았다. [측정]",
            "",
            "| 작업 | 패브릭 | 균등 | LP | 연속 분할 | 정수 표 |",
            "|---|---|---:|---:|---:|---:|",
        ])
        for work in inputs.NAMES:
            for fabric in [H, REG] if work in COLLECTIVES else [H]:
                nums = [fmt(selected(rows, work, fabric, "oracle", f), 5) for f in ("even", "lp", "split", "rounded")]
                lines.append(f"| {TITLES[work]} | {FABRIC[fabric]} | " + " | ".join(nums) + " |")
            baseline = [fmt(selected(rows, work, TREE, "oblivious", f), 5) for f in ("even", "lp", "split")]
            lines.append(f"| {TITLES[work]} | Clos | " + " | ".join(baseline) + " | — |")
        lines.extend([
            "",
            "### H의 패킷 경로",
            "",
            "송신 ToR로 되돌아온 패킷이 다시 나간 레인도 포함한다. 송신 ToR에서 사용한 서로 다른 출력 레인 수는 "
            "같은 ToR 내 연결을 제외하고 연결별로 평균했다. 홉 수는 연결별 패브릭 통과 횟수를 NIC 송신 패킷 수로 나눠 "
            "평균했다. 헤더만 도착한 비율은 목적지 스위치에서 헤더만 남은 패킷 수를 NIC 송신 패킷 수로 나눈 값이다. "
            "목적지의 NIC 출력 큐에서 발생한 잘림은 포함하지 않는다. 재방문 연결 수는 송신 ToR 출력 패킷 수가 "
            "해당 연결의 NIC 송신 패킷 수보다 많았던 경우만 세어 구한 하한이다. [측정]",
            "",
            "| 작업 | 방식 | 송신 ToR 출력 레인 | 재방문 연결 수 | 패브릭 홉 | 헤더만 도착 (%) |",
            "|---|---|---:|---:|---:|---:|",
        ])
        for work in inputs.NAMES:
            for mode in POLICY:
                group = [r for r in rows if (r["workload"], r["fabric"], r["mode"]) == (work, H, mode)]
                if group:
                    data = [fmt([r[k] for r in group], 2) for k in ("first_lanes", "revisits", "hops")]
                    data.append(fmt([100 * r["trimmed"] / r["packets"] for r in group], 4))
                    lines.append(f"| {TITLES[work]} | {POLICY[mode]} | " + " | ".join(data) + " |")
        lines.extend([
            "",
            "### H에서 가장 바쁜 레인의 전송량",
            "",
            "각 실행에서 두 최댓값을 따로 구했다. 앞 열은 헤더만 남은 패킷도 한 개로 세어 MTU 크기로 "
            "환산한 값이다. 뒤 열은 실제 통과한 바이트로, 제어 패킷과 재전송도 포함한다. 두 열 모두 레인 하나가 "
            "Tₙᵢ꜀ 동안 보낼 수 있는 바이트로 나눴다. 두 최댓값이 서로 다른 레인에 있을 수 있다. [측정]",
            "",
            "| 작업 | 방식 | 데이터 시도 횟수의 MTU 환산 | 실제 바이트 |",
            "|---|---|---:|---:|",
        ])
        for work in inputs.NAMES:
            for mode in POLICY:
                group = [r for r in rows if (r["workload"], r["fabric"], r["mode"]) == (work, H, mode)]
                if group:
                    stats = [fmt([r[k] for r in group]) for k in ("peak_attempt", "peak_wire")]
                    lines.append(f"| {TITLES[work]} | {POLICY[mode]} | " + " | ".join(stats) + " |")
        lines.append("")
        affected = [r for r in rows if r["rts_packets"]]
        if affected:
            lines.extend(["### 누적 ACK 재검산", "",
                          "송신 로그와 동일 추적을 확보한 경우에만 RTS를 제어 패킷으로 분리했다. "
                          "[검산 절차](u21.md)와 각 실행의 `ack-replay/`를 참조한다. [측정]", "",
                          "| 작업 | 패브릭 | 방식 | 시드 | RTS 수 |", "|---|---|---|---:|---:|"])
            for r in affected:
                lines.append(f"| {TITLES[r['workload']]} | {FABRIC[r['fabric']]} | {POLICY[r['mode']]} "
                             f"| {r['seed']} | {r['rts_packets']} |")
            lines.append("")
    return "\n".join(lines)


def write_svg(fig, name):
    output = io.StringIO()
    with mpl.rc_context({"svg.hashsalt": name, "svg.fonttype": "none"}):
        fig.savefig(output, format="svg", metadata={"Date": None})
    svg = "\n".join(line.rstrip() for line in output.getvalue().splitlines()) + "\n"
    return FIGURES / f"{name}.svg", svg


def comparison_plot(all_rows):
    """Paired means as dots, ranges as bars and each individual observation as a short tick."""
    fig = Figure(figsize=(11.5, 5.65), facecolor="white")
    fig.text(.037, .921, "Packet completion on the 4×100G fabric", size=17, weight="bold", color=NAVY)
    fig.text(.037, .866, "Physical RNG / Clos at 400G per NIC. Lower is faster. Dots show paired means, bars span three seeds.",
             size=10.7, color=GRAY)
    fig.subplots_adjust(left=.189, right=.954, top=.716, bottom=.212, wspace=.23)
    comparisons = []
    for rows in all_rows.values():
        groups = [inputs.ratios(rows, work, (H, mode), (TREE, base))
                  for work in COLLECTIVES for mode, base in
                  (("oblivious", "oblivious"), ("oracle", "oblivious"), ("reps", "reps"))]
        comparisons.append(groups)
    lo = min(min(g) for scale in comparisons for g in scale)
    hi = max(1.15, max(max(g) for scale in comparisons for g in scale))
    left, right = max(0., min(lo, 1) - .16), hi + .24 * (hi - min(lo, 1)) + .10
    step = .25 if right - left <= 2.4 else .50
    labels = ["Ring · even", "Ring · oracle", "Ring · REPS", "MoE · even", "MoE · oracle", "MoE · REPS"]
    for i, ((gpus, _), groups) in enumerate(zip(all_rows.items(), comparisons, strict=True)):
        ax = fig.add_subplot(1, 2, i + 1)
        ax.set_title(f"{gpus:,} GPUs", color=NAVY, loc="left", pad=14, size=12, weight="bold")
        ax.set_xlim(left, right)
        ax.set_ylim(-.6, 6.)
        for y in (5.4, 4.4, 3.4, 2., 1., 0.):
            ax.axhline(y, xmin=0, xmax=.83, color="#ECF1F5", lw=.75, zorder=0)
        ax.axvline(1., color=NAVY, lw=.9)
        ax.axvline(1.15, color="#B63D32", ls="--", lw=1.2)
        ax.axhline(2.7, color="#DBE4EB", lw=1.)
        ticks = [j * step for j in range(math.ceil(left / step), math.floor((hi + .07) / step) + 1)]
        pos = [5.4, 4.4, 3.4, 2., 1., 0.]
        ax.set_xticks(ticks, [f"{x:g}×" for x in ticks])
        ax.set_yticks(pos, labels if not i else [])
        ax.tick_params(length=0, colors=NAVY, pad=7, labelsize=10.4)
        ax.tick_params(axis="x", labelsize=9.3)
        ax.spines[:].set_visible(False)
        for j, (y, values) in enumerate(zip(pos, groups, strict=True)):
            shade = [NAVY, TEAL, RUST][j % 3]
            ax.plot([min(values), max(values)], [y, y], color=shade, lw=2.4, solid_capstyle="round")
            ax.scatter(values, [y] * len(values), marker="|", s=67, linewidth=1.2, color=shade)
            ax.scatter([fmean(values)], [y], s=59, color=shade, ec="white", linewidth=.85, zorder=3)
            ax.text(.991, y, f"{fmean(values):.3f}", transform=ax.get_yaxis_transform(), color=shade,
                    va="center", ha="right", fontsize=10, weight="bold")
    fig.text(.037, .085, "Dashed line  1.15×", color="#B63D32", weight="bold", size=10)
    fig.text(.205, .085, "Even and oracle use even Clos. REPS uses REPS Clos. Oracle weights require advance knowledge of demand.",
             size=9.7, color=GRAY)
    return write_svg(fig, "p3u21-completion")


def payload_plot(all_rows):
    """Absolute rates for the H permutations, separated from the collective decision."""
    fig = Figure(figsize=(11.5, 5.35), facecolor="white")
    fig.text(.037, .919, "Job goodput on the reassigned permutations", size=17, weight="bold", color=NAVY)
    fig.text(.037, .861, "One 16 MB flow per 400G NIC. Divide 16 MB by the last completion time, then average across seeds.",
             size=10.7, color=GRAY)
    fig.subplots_adjust(left=.192, right=.967, top=.70, bottom=.224, wspace=.18)
    groups = [(H, "single"), (H, "oblivious"), (H, "reps"), (H, "oracle"), (TREE, "oblivious")]
    labels = ("H · single path", "H · even", "H · REPS", "H · oracle", "Clos · even")
    palette = ("#71628F", NAVY, RUST, TEAL, GRAY)
    for i, (gpus, rows) in enumerate(all_rows.items()):
        ax = fig.add_subplot(1, 2, i + 1)
        ax.set_title(f"{gpus:,} GPUs", color=NAVY, loc="left", pad=13, size=12, weight="bold")
        ax.set_xlim(0, 435)
        ax.set_ylim(-.6, 4.6)
        ax.set_xticks([0, 100, 200, 300, 400])
        ax.set_yticks([4, 3, 2, 1, 0], labels if not i else [])
        ax.tick_params(length=0, colors=NAVY, pad=7, labelsize=10.2)
        ax.spines[:].set_visible(False)
        for x in [0, 200, 300, 400]:
            ax.axvline(x, color="#DFE6ED", lw=.9, zorder=0)
        ax.axvline(100, color="#B63D32", lw=1.25, ls="--", zorder=0)
        for y, ((fabric, mode), color) in enumerate(zip(groups, palette, strict=True)):
            values = selected(rows, "reassigned", fabric, mode, "payload_gbps")
            lo, hi, mean = min(values), max(values), fmean(values)
            ax.barh(4-y, mean, height=.48, color=color, alpha=.92)
            ax.plot([lo, hi], [4-y, 4-y], color="#142735", lw=3, solid_capstyle="round")
            ax.plot([lo, hi], [4-y, 4-y], color="white", lw=1.4, solid_capstyle="round")
            ax.text(hi + 10, 4-y, f"{mean:.1f}", color=color, size=10, va="center", weight="bold",
                    bbox={"facecolor": "white", "edgecolor": "none", "pad": .2})
    fig.text(.037, .088, "Gb/s per NIC", weight="bold", color=NAVY, size=10.2)
    fig.text(.192, .088, "H uses four 100G lanes per fabric port. Dashes mark one lane’s rate. Whiskers span three seeds.",
             color=GRAY, size=9.7)
    return write_svg(fig, "p3u21-payload")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="check the generated tables and figures")
    args = parser.parse_args()
    groups = {n: inputs.verify(inputs.latest(f"p3u21-packets-{n}"), n) for n in inputs.JOB}
    for path, expected in [(NOTES, appendix(groups)), comparison_plot(groups), payload_plot(groups)]:
        if args.check:
            if not path.is_file() or path.read_text() != expected:
                raise SystemExit(f"{path} needs regeneration")
        else:
            path.write_text(expected)


if __name__ == "__main__":
    main()
