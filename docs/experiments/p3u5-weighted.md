# p3u5-weighted

- 논문 대상: 없음. RNG가 AI 패브릭으로 LP 용량에 닿으려면 무엇이 필요한지(가중 multipath, 부하 반응 분할, 또는 어느 것도 아님) 가르는 실험이다 ([Phase 3 계획 7절](../../phase3/PLAN.md#7-추가-단위-가중-분할-2026-12-08-운영자-결정) P3-U5)
- 토폴로지와 라우팅: P3-U1이 찾은 가장 싼 1:1 RNG. 64포트, GPU 4,096개, rail 배치, ToR 232개(NIC 17–18개), [random regular](../topologies/rng-random-regular.md) d=46과 [Spraypoint](../routing/spraypoint.md) p=46, h=4. 비교 대상은 같은 GPU 수의 3계층 [rail fat-tree](../topologies/rail-fat-tree.md)(스위치 320개)와 [ECMP 최단 경로](../routing/shortest-path.md). seed는 그래프, Spraypoint 해시, 트래픽, 스위치 salt를 함께 바꾼다
- 트래픽: P3-U4의 ring all-reduce(100 MB)와 MoE all-to-all(GPU당 16 MB, dispatch와 combine), 그리고 P3-U1의 스위치 순열(NIC 수가 같은 스위치끼리, traffic seed (seed, 1))을 GPU로 올린 끝나지 않는 연결
- 솔버: 가중 선택을 더한 `htsim_graph`, UEC NSCC, 링크 100 Gbps, MTU 4096. RNG 모드는 oblivious spray, REPS, oracle 가중 spray(시뮬레이션하는 행렬의 LP), 행렬 무관 가중 spray(균등 all-to-all LP), 단일 경로 QP 16개. 트리 모드는 oblivious, REPS. LP는 HiGHS PDLP(허용오차 1e-5)
- 게이트: [`scripts/gate_units/p3u5.py`](../../scripts/gate_units/p3u5.py). G1 규칙 위반 전달 0, G2 단일 엔트로피 연결의 다중 경로 0, G3 실행이 모두 있고 collective가 모두 끝남, 그리고 실행 전에 `.audit/p3u5.tsv`에 고정한 판정 규칙
- 보고와 노트: [P3-U5 노트](../../phase3/notes/u5.md)

LP 해를 스위치 가중치로 옮긴다. 출발 스위치는 (출발, 목적지) 쌍마다 이웃에 LP의 spray 비율로, 다른 스위치는 목적지마다 next hop에 LP의 arc 흐름 비율로 패킷을 나눈다. 패킷마다 엔트로피를 바꾸는 spray라서 그 비율이 패킷 단위로 실현된다. 숫자마다 LP 한계, ECMP 균등 분할, 모드가 쓰는 분할의 유체 r, 실행이 지난 경로 위 max-min 유체 완료 시간을 옆에 둔다.

<!-- generated:start -->

## 설정

`experiments/p3u5-weighted.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u5-weighted` |
| `kind` | `htsim_weighted` |
| `seeds` | `[1, 2, 3]` |
| `workers` | `12` |
| `lp_workers` | `9` |
| `heavy_workers` | `1` |
| `checkpoint` | `results/p3u5-checkpoint` |
| `sim.end_us` | `100000` |
| `lp.solver` | `pdlp` |
| `lp.tolerance` | `1e-05` |
| `lp.threads` | `1` |
| `lp.time_limit` | `3600` |
| `design.gpus` | `4096` |
| `design.ports` | `64` |
| `design.placement` | `rail` |
| `design.tors` | `232` |
| `design.p` | `46` |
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
| `modes.reps.lb` | `reps` |
| `modes.reps.paths` | `256` |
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
uv run rnglab run experiments/p3u5-weighted.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p3u5.py`](../../scripts/gate_units/p3u5.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261208T130616Z-dcb2f25` |
| commit | `dcb2f25` |
| 시작 (UTC) | 2026-12-08T13:06:16+00:00 |
| 걸린 시간 | 1시간 27분 (5229.487 s) |
| seed | `[1, 2, 3]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u5-weighted/20261208T130616Z-dcb2f25/result.json`](../../results/p3u5-weighted/20261208T130616Z-dcb2f25/result.json), [`run.log`](../../results/p3u5-weighted/20261208T130616Z-dcb2f25/run.log) |

<!-- generated:end -->
