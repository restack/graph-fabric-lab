"""Write docs/experiments/: one settings page per experiments/*.yaml and an index.

Usage:
    uv run python scripts/docs_experiments.py           # rewrite generated blocks, the index, missing pages
    uv run python scripts/docs_experiments.py --check   # exit 1 on a missing page, placeholder or stale block

A page is hand-written Korean text, then a block between GENERATED_START and GENERATED_END that this
script owns: the config as settings tables, the rerun command, the gate files that read the
experiment, and the newest run's record. The hand-written part must contain a line starting with
TARGET_PREFIX (the paper figure or RQ, copied to the index) and link every topology, routing and
figure page the config implies. The newest run is the last results/<experiment>/<run>/result.json
by name that git does not ignore, the same order scripts/gates.py reads.
"""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[1]
DOCS = REPO / "docs" / "experiments"
GENERATED_START = "<!-- generated:start -->"
GENERATED_END = "<!-- generated:end -->"
PLACEHOLDER = "(작성 필요)"
TARGET_PREFIX = "- 논문 대상:"

TOPOLOGY_PAGES = {
    "random_regular": "../topologies/rng-random-regular.md",
    "configuration_model": "../topologies/rng-configuration-model.md",
    "shufflebox": "../topologies/rng-shufflebox.md",
    "fat_tree": "../topologies/fat-tree.md",
    "rail_fat_tree": "../topologies/rail-fat-tree.md",
}
SPRAYPOINT_PAGE = "../routing/spraypoint.md"
SHORTEST_PAGE = "../routing/shortest-path.md"
TOPOLOGY_NAMES = {"random_regular": "random regular", "configuration_model": "configuration model",
                  "shufflebox": "ShuffleBox", "fat_tree": "fat-tree", "rail_fat_tree": "rail-optimized fat-tree"}
# These studies inherit the Spraypoint paths from the pinned H wiring.
H_STUDIES = ("first_hop", "neighbor_cap", "equal_slots", "slot_packets", "sparse_pointing")
# Kinds whose graph is not named by an {n, d, graph} mapping in the config.
KIND_TOPOLOGIES = {
    "empty": [], "model_oversub": [], "model_paths": [], "figure14": [],
    "expansion_curves": ["shufflebox"], "expansion_lp": ["shufflebox"],
    "failure_units": ["shufflebox", "fat_tree"],
    "shufflebox_compare": ["random_regular", "shufflebox"],
    "ai_fabrics": ["random_regular", "rail_fat_tree"],
    "collective_lp": ["random_regular", "rail_fat_tree"],
    "tier_crossover": ["random_regular", "rail_fat_tree"],
    "crossover_audit": ["random_regular", "rail_fat_tree"],
    **{kind: ["shufflebox"] for kind in H_STUDIES},
    "physical_screen": ["shufflebox"],
    "physical_crossover": ["shufflebox", "rail_fat_tree"],
    "fixed_confirmation": ["shufflebox", "rail_fat_tree"],
    "physical_breakout": ["random_regular", "shufflebox", "rail_fat_tree"],
    "breakout_packets": ["random_regular", "shufflebox", "rail_fat_tree"],
    "shared_links": ["shufflebox"],
    "tier_crossover_figure": [],
}


def walk(value):
    """Yield every mapping inside a config, depth first."""
    if isinstance(value, dict):
        yield value
        for v in value.values():
            yield from walk(v)
    elif isinstance(value, list):
        for v in value:
            yield from walk(v)


def topologies(config: dict) -> list[str]:
    if config["kind"] == "pfc_dependencies":
        return [{"rng": "random_regular", "fat_tree": "rail_fat_tree"}[f] for f in config["fabrics"]]
    if config["kind"] in KIND_TOPOLOGIES:
        return KIND_TOPOLOGIES[config["kind"]]
    found = set()
    for m in walk(config):
        if "n" in m and "d" in m:
            found.add(m.get("graph", "random_regular"))
        if "fat_tree" in m:
            found.add("fat_tree")
    return [t for t in TOPOLOGY_PAGES if t in found]


def routings(config: dict) -> list[str]:
    spray = config["kind"] in H_STUDIES or any(m.get("spraypoint") or "p" in m or "ps" in m for m in walk(config))
    trees = {"fat_tree", "rail_fat_tree"} & set(topologies(config))
    shortest = bool(trees) or any("shortest_path" in m for m in walk(config))
    return [page for page, used in ((SPRAYPOINT_PAGE, spray), (SHORTEST_PAGE, shortest)) if used]


def figures(config: dict) -> list[str]:
    """Repo-relative figure paths the config writes, as links from a page."""
    paths = [config.get("figure")] + list((config.get("figures") or {}).values())
    return [f"../../{p}" for p in paths if isinstance(p, str) and not p.startswith("/")]


def tor_counts(config: dict) -> list[int]:
    counts = []
    for m in walk(config):
        for key in ("n", "tors"):
            v = m.get(key)
            counts += [v] if isinstance(v, int) else [x for x in v if isinstance(x, int)] if isinstance(v, list) else []
        if isinstance(m.get("pods"), int) and isinstance(m.get("tors_per_pod"), int):
            counts.append(m["pods"] * m["tors_per_pod"])
        if isinstance(m.get("rooms"), int) and isinstance(m.get("tors_per_room"), int):
            counts.append(m["rooms"] * m["tors_per_room"])
    return counts


def scale(config: dict) -> str:
    """ToR counts, or the explicit GPU selection for H studies that import their ToRs."""
    counts = [] if config["kind"] == "figure14" else tor_counts(config)
    if not counts and config["kind"] in H_STUDIES and "gpus" in config:
        gpus = config["gpus"]
        return "GPU " + " · ".join(f"{n:,}" for n in (gpus if isinstance(gpus, list) else [gpus]))
    if not counts:
        return "-"
    lo, hi = min(counts), max(counts)
    return f"ToR {lo}" if lo == hi else f"ToR {lo}–{hi}"


def unit(name: str) -> str:
    m = re.match(r"(?:p(\d+))?u(\d+[a-z]?)-", name)
    if not m:
        return "-"
    phase, u = m.groups()
    return f"Phase {phase} P{phase}-U{u}" if phase else f"Phase 1 U{u}"


def gate_files(name: str) -> list[str]:
    files = [REPO / "scripts" / "gates.py"] + sorted((REPO / "scripts" / "gate_units").glob("*.py"))
    pattern = re.compile(rf'"{re.escape(name)}(\.yaml)?"')
    return [str(f.relative_to(REPO)) for f in files if pattern.search(f.read_text())]


def newest_run(name: str) -> tuple[Path, dict] | None:
    runs = sorted((REPO / "results" / name).glob("*/result.json"))
    if not runs:
        return None
    rel = "\n".join(str(p.relative_to(REPO)) for p in runs)
    result = subprocess.run(["git", "check-ignore", "--stdin"], cwd=REPO, input=rel, capture_output=True,
                            text=True, check=False)
    if result.returncode not in (0, 1):  # 1 means no ignored results
        result.check_returncode()
    ignored = set(result.stdout.splitlines())
    kept = [p for p in runs if str(p.relative_to(REPO)) not in ignored]
    return (kept[-1], json.loads(kept[-1].read_text())) if kept else None


def elapsed(seconds: float) -> str:
    s = round(seconds)
    if s < 60:
        return f"{seconds:.1f}초" if seconds < 10 else f"{s}초"
    h, rem = divmod(s, 3600)
    return f"{h}시간 {rem // 60}분" if h else f"{rem // 60}분 {rem % 60}초"


def inline(value) -> str:
    if isinstance(value, dict):
        return "{" + ", ".join(f"{k}: {inline(v)}" for k, v in value.items()) + "}"
    if isinstance(value, list):
        return "[" + ", ".join(inline(v) for v in value) + "]"
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def cell(value) -> str:
    return "" if value is None else f"`{inline(value)}`"


def settings_tables(config: dict) -> list[str]:
    """Scalars and nested mappings as dotted keys; every list of mappings as its own table."""
    rows, tables = [], []

    def flatten(prefix: str, value) -> None:
        if isinstance(value, dict) and value:
            for k, v in value.items():
                flatten(f"{prefix}.{k}" if prefix else str(k), v)
        elif isinstance(value, list) and value and all(isinstance(v, dict) for v in value):
            tables.append((prefix, value))
            rows.append(f"| `{prefix}` | 아래 `{prefix}` 표, {len(value)}행 |")
        else:
            rows.append(f"| `{prefix}` | {cell(value)} |")

    flatten("", config)
    out = ["| 키 | 값 |", "| --- | --- |", *rows]
    for prefix, items in tables:
        columns = list(dict.fromkeys(k for item in items for k in item))
        out += ["", f"`{prefix}`:", "", "| # | " + " | ".join(f"`{c}`" for c in columns) + " |",
                "| --- |" + " --- |" * len(columns)]
        out += [f"| {i} | " + " | ".join(cell(item.get(c)) for c in columns) + " |" for i, item in enumerate(items)]
    return out


def generated(name: str, config: dict) -> str:
    out = [GENERATED_START, "", "## 설정", "",
           f"`experiments/{name}.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.", ""]
    out += settings_tables(config)
    out += ["", "## 다시 돌리기", "", "```bash", f"uv run rnglab run experiments/{name}.yaml", "```", ""]
    gates = gate_files(name)
    out += ["이 실험의 `result.json`을 읽는 게이트: "
            + (", ".join(f"[`{g}`](../../{g})" for g in gates) if gates else "없음") + ".", ""]
    out += ["## 최근 실행", ""]
    found = newest_run(name)
    if found is None:
        out += ["`results/`에 git이 무시하지 않는 실행 기록이 없다.", ""]
    else:
        path, record = found
        run_dir = path.parent.relative_to(REPO)
        git = record["git"]
        same = json.loads(json.dumps(record["config"])) == json.loads(json.dumps(config))
        env = record["environment"]
        out += ["| 항목 | 값 |", "| --- | --- |",
                f"| 실행 | `{record['run']}` |",
                f"| commit | `{git['commit'][:7]}`" + (" (dirty)" if git["dirty"] else "") + " |",
                f"| 시작 (UTC) | {record['started_utc']} |",
                f"| 걸린 시간 | {elapsed(record['elapsed_s'])} ({record['elapsed_s']} s) |",
                f"| seed | `{inline(record['seeds'])}` |",
                "| 환경 | " + ", ".join(f"{k} {v}" for k, v in env.items()) + ". 기계 정보는 기록하지 않는다 |",
                "| 실행 config | " + ("현재 yaml과 같다" if same else "현재 yaml과 다르다. 다시 돌려야 이 표와 맞는다") + " |",
                (f"| 결과 | [`{run_dir}/result.json`](../../{run_dir}/result.json), "
                 f"[`run.log`](../../{run_dir}/run.log) |"), ""]
    out.append(GENERATED_END)
    return "\n".join(out) + "\n"


def skeleton(name: str, config: dict) -> str:
    links = [f"[{TOPOLOGY_NAMES[t]}]({TOPOLOGY_PAGES[t]})" for t in topologies(config)]
    links += [f"[{Path(p).stem}]({p})" for p in routings(config)]
    figs = [f"![{name}]({p})" for p in figures(config)]
    return "\n".join([
        f"# {name}", "",
        f"{TARGET_PREFIX} {PLACEHOLDER}",
        f"- 토폴로지와 라우팅: {', '.join(links) or '없음'}",
        f"- 트래픽: {PLACEHOLDER}",
        f"- 솔버: {PLACEHOLDER}",
        f"- 보고와 노트: {PLACEHOLDER}", "",
        f"{PLACEHOLDER} 무엇을 재는지, 어떤 게이트가 무엇을 확인하는지 쓴다.", "",
        *([*figs, ""] if figs else []),
    ])


def hand_part(text: str) -> str:
    return text.split(GENERATED_START)[0]


def target(text: str) -> str:
    """The TARGET_PREFIX line's first sentence, source tags dropped, for the index."""
    for line in hand_part(text).splitlines():
        if line.startswith(TARGET_PREFIX):
            plain = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", line[len(TARGET_PREFIX):])
            first = plain.split(". ")[0]
            return re.sub(r"\s*\[[^\]]*\]", "", first).strip().rstrip(".")
    return ""


def index(entries: list[tuple[str, dict, str]]) -> str:
    out = ["# 실험 설정", "",
           ("`experiments/*.yaml` 하나마다 설정 페이지가 하나 있다. 이 파일과 각 페이지의 생성 블록은 "
            "`uv run python scripts/docs_experiments.py`가 쓴다. 손으로 고치지 않는다."), "",
           "| 실험 | 단계·단위 | 논문 대상 | 토폴로지 | 규모 | 최근 실행 시간 | 페이지 |",
           "| --- | --- | --- | --- | --- | --- | --- |"]
    for name, config, text in entries:
        topo = ", ".join(TOPOLOGY_NAMES[t] for t in topologies(config)) or "-"
        run = newest_run(name)
        took = elapsed(run[1]["elapsed_s"]) if run else "-"
        out.append(f"| `{name}` | {unit(name)} | {target(text) or '-'} | {topo} | {scale(config)} | {took} "
                   f"| [{name}.md]({name}.md) |")
    return "\n".join(out) + "\n"


def render(name: str, config: dict, current: str | None) -> str:
    if current is None:
        current = skeleton(name, config)
    return hand_part(current).rstrip("\n") + "\n\n" + generated(name, config)


def problems(name: str, config: dict, text: str) -> list[str]:
    hand = hand_part(text)
    found = []
    if PLACEHOLDER in hand:
        found.append(f"{name}.md: placeholder {PLACEHOLDER} remains")
    if not target(text):
        found.append(f"{name}.md: no '{TARGET_PREFIX}' line")
    needed = [TOPOLOGY_PAGES[t] for t in topologies(config)] + routings(config) + figures(config)
    found += [f"{name}.md: no link to {link}" for link in needed if f"]({link})" not in hand]
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="report drift instead of writing")
    args = parser.parse_args(argv)

    entries, errors = [], []
    for path in sorted((REPO / "experiments").glob("*.yaml")):
        config = yaml.safe_load(path.read_text())
        name = path.stem
        page = DOCS / f"{name}.md"
        current = page.read_text() if page.exists() else None
        want = render(name, config, current)
        if args.check:
            if current is None:
                errors.append(f"{name}.md: missing")
            elif current != want:
                errors.append(f"{name}.md: generated block is stale")
        elif current != want:
            DOCS.mkdir(parents=True, exist_ok=True)
            page.write_text(want)
            print(f"wrote {page.relative_to(REPO)}")
        errors += problems(name, config, want)
        entries.append((name, config, want))

    readme = DOCS / "README.md"
    want = index(entries)
    if args.check:
        if not readme.exists() or readme.read_text() != want:
            errors.append("README.md: index is stale")
    elif not readme.exists() or readme.read_text() != want:
        readme.write_text(want)
        print(f"wrote {readme.relative_to(REPO)}")

    for line in errors:
        print(line, file=sys.stderr)
    if args.check and errors:
        print("run: uv run python scripts/docs_experiments.py", file=sys.stderr)
    return 1 if args.check and errors else 0


if __name__ == "__main__":
    sys.exit(main())
