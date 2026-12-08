# p3u6-weighted

- 논문 대상: 없음. P3-U5의 판정(WEIGHTS NEEDED)이 Spraypoint p = d에 기댄 것인지 보는 선택 효과 점검이다(P3-U6)
- 토폴로지와 라우팅: P3-U5와 같은 RNG(64포트, GPU 4,096개, rail 배치, ToR 232개, [random regular](../topologies/rng-random-regular.md) d=46, h=4)에서 [Spraypoint](../routing/spraypoint.md) p만 46에서 4로 바꿨다. p=4는 [`p3u6-p-scan`](p3u6-p-scan.md)이 찾은 가장 작은 1:1 p다. 3계층 [rail fat-tree](../topologies/rail-fat-tree.md)는 P3-U5 실행([`p3u5-weighted`](p3u5-weighted.md))을 그대로 쓴다. 트리, 행렬, 모드, htsim이 같아서다
- 트래픽: P3-U5와 같다. ring all-reduce(100 MB), MoE all-to-all(GPU당 16 MB), P3-U1의 스위치 순열을 GPU로 올린 끝나지 않는 연결
- 솔버: 가중 선택을 더한 `htsim_graph`, UEC NSCC. RNG 모드는 oblivious spray, REPS, oracle 가중 spray, 행렬 무관 가중 spray, 단일 경로 QP 16개. LP는 HiGHS PDLP(허용오차 1e-5)
- 게이트: [`scripts/gate_units/p3u6.py`](../../scripts/gate_units/p3u6.py). P0 p 선택, P1 P3-U1 LP 재현, T0 P3-U5 트리 실행의 재사용 조건, G1–G3(P3-U5와 같음), P3-U5의 판정 규칙, 그리고 실행 전에 `.audit/p3u6.tsv`에 고정한 p 비교
- 보고와 노트: [P3-U6 노트](../../phase3/notes/u6.md)

설정은 P3-U5와 p 하나만 다르다. 출발 스위치는 p와 상관없이 이웃 46개 모두에 spray하므로, p는 목적지의 이웃이 아닌 노드 중 어느 것이 WP1(목적지 이웃으로 바로 가리킴)이고 어느 것이 IR(WP1을 거쳐 한 홉 더)인지만 바꾼다.

<!-- generated:start -->

## 설정

`experiments/p3u6-weighted.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u6-weighted` |
| `kind` | `htsim_weighted` |
| `seeds` | `[1, 2, 3]` |
| `workers` | `10` |
| `lp_workers` | `9` |
| `heavy_workers` | `2` |
| `checkpoint` | `results/p3u6-checkpoint` |
| `sim.end_us` | `100000` |
| `lp.solver` | `pdlp` |
| `lp.tolerance` | `1e-05` |
| `lp.threads` | `1` |
| `lp.time_limit` | `3600` |
| `design.gpus` | `4096` |
| `design.ports` | `64` |
| `design.placement` | `rail` |
| `design.tors` | `232` |
| `design.p` | `4` |
| `design.h` | `4` |
| `workloads.ring.kind` | `ring` |
| `workloads.ring.size` | `100000000.0` |
| `workloads.all_to_all.kind` | `all_to_all` |
| `workloads.all_to_all.servers_per_group` | `8` |
| `workloads.all_to_all.size` | `16000000.0` |
| `workloads.permutation.kind` | `permutation` |
| `workloads.permutation.end_us` | `2000` |
| `workloads.permutation.window_us` | `[1000, 2000]` |
| `modes.oblivious.lb` | `oblivious` |
| `modes.oblivious.paths` | `32768` |
| `modes.oblivious.fabrics` | `[rng]` |
| `modes.reps.lb` | `reps` |
| `modes.reps.paths` | `256` |
| `modes.reps.fabrics` | `[rng]` |
| `modes.oracle.lb` | `oblivious` |
| `modes.oracle.paths` | `32768` |
| `modes.oracle.weights` | `oracle` |
| `modes.oracle.fabrics` | `[rng]` |
| `modes.agnostic.lb` | `oblivious` |
| `modes.agnostic.paths` | `32768` |
| `modes.agnostic.weights` | `agnostic` |
| `modes.agnostic.fabrics` | `[rng]` |
| `modes.single-16.lb` | `single` |
| `modes.single-16.connections` | `16` |
| `modes.single-16.fabrics` | `[rng]` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u6-weighted.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p3u6.py`](../../scripts/gate_units/p3u6.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261208T191900Z-b023689` |
| commit | `b023689` |
| 시작 (UTC) | 2026-12-08T19:19:00+00:00 |
| 걸린 시간 | 1시간 2분 (3758.667 s) |
| seed | `[1, 2, 3]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u6-weighted/20261208T191900Z-b023689/result.json`](../../results/p3u6-weighted/20261208T191900Z-b023689/result.json), [`run.log`](../../results/p3u6-weighted/20261208T191900Z-b023689/run.log) |

<!-- generated:end -->
