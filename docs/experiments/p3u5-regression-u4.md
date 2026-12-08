# p3u5-regression-u4

- 논문 대상: 없음. 가중 선택을 더한 GraphSwitch가 가중치 1일 때 P3-U4 결과를 그대로 내는지 보는 회귀 점검이다 (P3-U5)
- 토폴로지와 라우팅: [p3u4-transport](p3u4-transport.md)의 dense와 sparse 설계. [random regular](../topologies/rng-random-regular.md) RNG와 [Spraypoint](../routing/spraypoint.md), [rail fat-tree](../topologies/rail-fat-tree.md)와 [ECMP 최단 경로](../routing/shortest-path.md)
- 트래픽: p3u4-transport의 실행 222개 중 가장 싼 32개. seed 1, ring all-reduce와 끝나지 않는 permutation, `single-1`, `flowlet`, `oblivious`, `reps`
- 솔버: 가중 선택을 더한 `htsim_graph`, 가중치 파일 없음(모든 가중치 1). 체크포인트는 따로 쓴다
- 게이트: [`scripts/gate_units/p3u5.py`](../../scripts/gate_units/p3u5.py)가 32개 기록을 저장된 P3-U4 실행(`results/p3u4-transport/20261208T052445Z-c4f3b90`)과 비교한다. 실행 시간과 체크포인트 키 외에는 모두 같아야 한다
- 보고와 노트: [P3-U5 노트](../../phase3/notes/u5.md)

<!-- generated:start -->

## 설정

`experiments/p3u5-regression-u4.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u5-regression-u4` |
| `kind` | `htsim_transport` |
| `seeds` | `[1]` |
| `workers` | `8` |
| `checkpoint` | `results/p3u5-regression-checkpoint` |
| `sim.end_us` | `100000` |
| `designs.dense.gpus` | `1024` |
| `designs.dense.ports` | `64` |
| `designs.dense.nics` | `16` |
| `designs.dense.p` | `1` |
| `designs.dense.h` | `2` |
| `designs.sparse.gpus` | `1024` |
| `designs.sparse.ports` | `32` |
| `designs.sparse.nics` | `8` |
| `designs.sparse.p` | `4` |
| `designs.sparse.h` | `2` |
| `workloads.ring.kind` | `ring` |
| `workloads.ring.size` | `100000000.0` |
| `workloads.permutation.kind` | `permutation` |
| `workloads.permutation.end_us` | `2000` |
| `workloads.permutation.window_us` | `[1000, 2000]` |
| `modes.single-1.lb` | `single` |
| `modes.single-1.connections` | `1` |
| `modes.flowlet.lb` | `flowlet` |
| `modes.flowlet.connections` | `1` |
| `modes.flowlet.extra` | `[-flowlet_gap_us, 10]` |
| `modes.oblivious.lb` | `oblivious` |
| `modes.oblivious.paths` | `32768` |
| `modes.reps.lb` | `reps` |
| `modes.reps.paths` | `256` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u5-regression-u4.yaml
```

이 실험의 `result.json`을 읽는 게이트: 없음.

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261208T125114Z-7d1c5da` |
| commit | `7d1c5da` |
| 시작 (UTC) | 2026-12-08T12:51:14+00:00 |
| 걸린 시간 | 6분 49초 (408.907 s) |
| seed | `[1]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u5-regression-u4/20261208T125114Z-7d1c5da/result.json`](../../results/p3u5-regression-u4/20261208T125114Z-7d1c5da/result.json), [`run.log`](../../results/p3u5-regression-u4/20261208T125114Z-7d1c5da/run.log) |

<!-- generated:end -->
