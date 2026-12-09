# p3u7-rail-clos

- 논문 대상: 5절과 8절의 스위치 비용 비교(리뷰 M2). rail별 독립 Clos를 rail fat tree, 가장 작은 1:1 RNG와 같은 표에 놓는다
- 토폴로지와 라우팅: [rail별 Clos와 rail fat tree](../topologies/rail-fat-tree.md)(`aifabric.per_rail_clos`, `rail_fat_tree`), [ECMP 최단 경로](../routing/shortest-path.md). RNG는 P3-U1 결과(`results/p3u1-ai-search/20261208T043159Z-55b1f9e`)에서 읽는다
- 트래픽: rail에 맞춘 leaf 순열(plane마다 leaf derangement)과 서버 순열(GPU (k, r) → (σ(k), r)), seed 1–3. GPU 4,096개 × 64포트에서는 패킷 시뮬레이션의 ring all-reduce, MoE all-to-all, 스위치 순열(`htsim_transport._workload`)
- 솔버: HiGHS IPX(허용오차 1e-7), ECMP 유체 부하
- 게이트: [`scripts/gate_units/p3u7.py`](../../scripts/gate_units/p3u7.py)의 C1. 사전 등록: `.audit/p3u7.tsv`
- 보고와 노트: [P3-U7 노트](../../phase3/notes/u7.md)

서버의 NIC r만 모은 rail plane r를 따로 2계층 leaf–spine으로 짓고 plane 사이에는 링크를 두지 않는다. 여섯 크기에서 스위치, 링크, 포트 수를 닫힌 형태(2계층 plane이면 3G/P)와 맞추고, plane 사이 링크가 없는지, 모든 포트를 쓰는지 본다. rail에 맞춘 순열과 패킷 시뮬레이션의 collective가 LP와 ECMP 모두 r ≤ 1인지, rail이 다른 GPU 쌍에는 경로가 없는지(PXN이 필요한지) 확인한다. 스위치 순열 workload는 rail을 건너므로 경로가 있는 수요 비율만 적는다.

<!-- generated:start -->

## 설정

`experiments/p3u7-rail-clos.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u7-rail-clos` |
| `kind` | `rail_clos` |
| `seeds` | `[1, 2, 3]` |
| `lp.solver` | `ipm` |
| `lp.tolerance` | `1e-07` |
| `sizes` | 아래 `sizes` 표, 6행 |
| `rng_search` | `results/p3u1-ai-search/20261208T043159Z-55b1f9e/result.json` |
| `collectives_size.gpus` | `4096` |
| `collectives_size.ports` | `64` |
| `collectives.ring.kind` | `ring` |
| `collectives.ring.size` | `100000000.0` |
| `collectives.all_to_all.kind` | `all_to_all` |
| `collectives.all_to_all.servers_per_group` | `8` |
| `collectives.all_to_all.size` | `16000000.0` |
| `collectives.permutation.kind` | `permutation` |

`sizes`:

| # | `gpus` | `ports` |
| --- | --- | --- |
| 0 | `1024` | `64` |
| 1 | `4096` | `64` |
| 2 | `16384` | `64` |
| 3 | `1024` | `128` |
| 4 | `4096` | `128` |
| 5 | `16384` | `128` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u7-rail-clos.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p3u7.py`](../../scripts/gate_units/p3u7.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261209T024254Z-e672cea` |
| commit | `e672cea` |
| 시작 (UTC) | 2026-12-09T02:42:54+00:00 |
| 걸린 시간 | 2분 35초 (155.021 s) |
| seed | `[1, 2, 3]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u7-rail-clos/20261209T024254Z-e672cea/result.json`](../../results/p3u7-rail-clos/20261209T024254Z-e672cea/result.json), [`run.log`](../../results/p3u7-rail-clos/20261209T024254Z-e672cea/run.log) |

<!-- generated:end -->
