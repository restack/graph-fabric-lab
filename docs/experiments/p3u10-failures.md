# p3u10-failures

- 논문 대상: 장애 시 collective 완료 시간(phase3/PLAN.md 8절 P3-U10). 동기식 학습에서 가장 느린 채널이 시간을 정할 때 rail별 Clos와 비용을 아끼는 RNG 중 어느 쪽이 장애에 덜 느려지는가
- 토폴로지와 라우팅: [rail별 Clos와 rail fat tree](../topologies/rail-fat-tree.md)(`aifabric.per_rail_clos` 192개, `rail_fat_tree` 3계층 320개, [ECMP 최단 경로](../routing/shortest-path.md)), [RNG random regular](../topologies/rng-random-regular.md)(ToR 232, d 46, NIC 17·18, [spraypoint](../routing/spraypoint.md) p 46, h 4). 64포트, GPU 4,096개, rail 배치. 장애 뒤 라우팅은 같은 빌더로 다시 짓는다
- 트래픽: P3-U4·U5의 rail 정렬 ring all-reduce(100 MB)와 MoE all-to-all(GPU당 16 MB, dispatch와 combine), 스위치 순열(Clos와 트리는 rail leaf 순열, RNG는 P3-U1의 클래스 순열 matrix 0). seed 1–3
- 장애: spine, aggregation, leaf 또는 ToR 하나(역할마다 4개), 링크 하나(4개), 패브릭 자신의 스위치 간 링크 1%, 5%, 10%(포개진 시행 3개). leaf와 ToR 장애가 고립시킨 NIC은 세 가지로 다룬다: drop(흐름을 빼고 따로 셈), pxn1(같은 서버의 다음 rail NIC으로 NVLink 전달), pxn7(나머지 NIC 7개에 고르게)
- 솔버: HiGHS LP(Clos IPX 1e-7, RNG PDLP 1e-5), ECMP 균등 분할 유체 부하, max-min 유체(`htsim_collectives.fluid_finish`)
- 게이트: [`scripts/gate_units/p3u10.py`](../../scripts/gate_units/p3u10.py). 사전 등록: `.audit/p3u10.tsv`
- 보고와 노트: [P3-U10 노트](../../phase3/notes/u10.md)

완료 시간은 같은 workload와 seed의 무장애 NIC 한계를 1로 둔 단위다. 정적 값은 LP 분할(RNG oracle 가중치)과 균등 분할(트리의 ECMP, RNG의 균등 spray)에서 단계마다 가장 바쁜 NIC의 바이트 × max(1, r)의 합이고, 유체 값은 같은 분할 위에서 연결이 링크를 max-min으로 나눌 때의 마지막 완료 시각이다. 같은 패브릭의 무장애 값으로 나눈 S와 Clos ECMP의 무장애 값으로 나눈 A를 낸다. 게이트는 모든 상태의 `verify`, PXN에서 잃은 수요 0, LP 상태, 고립 NIC 수, 유체가 자기 분할의 한계 아래로 내려가지 않는지, 무장애 r가 P3-U5·U7 저장값과 같은지 보고, 사전 등록한 규칙을 적용한다.

<!-- generated:start -->

## 설정

`experiments/p3u10-failures.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u10-failures` |
| `kind` | `rail_failures` |
| `seeds` | `[1, 2, 3]` |
| `workers` | `6` |
| `heavy_workers` | `6` |
| `checkpoint` | `results/p3u10-checkpoint` |
| `design.gpus` | `4096` |
| `design.ports` | `64` |
| `design.rng.tors` | `232` |
| `design.rng.p` | `46` |
| `design.rng.h` | `4` |
| `fabrics` | `[clos, tree, rng]` |
| `workloads.ring.kind` | `ring` |
| `workloads.ring.size` | `100000000.0` |
| `workloads.all_to_all.kind` | `all_to_all` |
| `workloads.all_to_all.servers_per_group` | `8` |
| `workloads.all_to_all.size` | `16000000.0` |
| `workloads.permutation.kind` | `permutation` |
| `switch_roles.clos` | `[spine, leaf]` |
| `switch_roles.tree` | `[spine, aggregation, leaf]` |
| `switch_roles.rng` | `[tor]` |
| `instances` | `4` |
| `levels` | `[0.01, 0.05, 0.1]` |
| `trials` | `3` |
| `lp.clos.solver` | `ipm` |
| `lp.clos.tolerance` | `1e-07` |
| `lp.clos.threads` | `1` |
| `lp.rng.solver` | `pdlp` |
| `lp.rng.tolerance` | `1e-05` |
| `lp.rng.threads` | `1` |
| `lp.rng.time_limit` | `3600` |
| `fluid.clos` | `[even]` |
| `fluid.tree` | `[even]` |
| `fluid.rng` | `[even, lp]` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u10-failures.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p3u10.py`](../../scripts/gate_units/p3u10.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261209T063817Z-70b27af` |
| commit | `70b27af` |
| 시작 (UTC) | 2026-12-09T06:38:17+00:00 |
| 걸린 시간 | 49분 46초 (2986.122 s) |
| seed | `[1, 2, 3]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u10-failures/20261209T063817Z-70b27af/result.json`](../../results/p3u10-failures/20261209T063817Z-70b27af/result.json), [`run.log`](../../results/p3u10-failures/20261209T063817Z-70b27af/run.log) |

<!-- generated:end -->
