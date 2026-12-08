# p3u4-steady-state

- 논문 대상: 없음. [p3u4-transport](p3u4-transport.md)의 메시지 크기가 정상 상태에 닿는지 보는 크기 점검이다 (P3-U4)
- 토폴로지와 라우팅: p3u4-transport의 sparse 설계(32포트, [random regular](../topologies/rng-random-regular.md) n=128 d=24와 [Spraypoint](../routing/spraypoint.md) p=4 대 3계층 [rail fat-tree](../topologies/rail-fat-tree.md)와 [ECMP 최단 경로](../routing/shortest-path.md)), seed 1
- 트래픽: ring all-reduce 50 MB와 100 MB, all-to-all GPU당 8 MB와 16 MB, `single-4`와 `oblivious`
- 솔버: p3u4-transport와 같다. 체크포인트를 같이 써서 100 MB 실행은 p3u4-transport가 다시 쓴다
- 게이트: [`scripts/gate_units/p3u4.py`](../../scripts/gate_units/p3u4.py)의 크기 점검. 완료 시간 / t_nic이 50 MB와 100 MB 사이에서 10% 넘게 바뀌면 크기를 두 배로 한다(`.audit/p3u4.tsv`에 전체 실행 전에 고정)
- 보고와 노트: [P3-U4 노트](../../phase3/notes/u4.md)

크기를 반으로 줄여도 완료 시간이 t_nic에 비례하면 시작 구간(혼잡 제어가 자리 잡는 몇 RTT)이 결과를 정하지 않는다는 뜻이다.

<!-- generated:start -->

## 설정

`experiments/p3u4-steady-state.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u4-steady-state` |
| `kind` | `htsim_transport` |
| `seeds` | `[1]` |
| `workers` | `8` |
| `checkpoint` | `results/p3u4-checkpoint` |
| `sim.end_us` | `100000` |
| `designs.sparse.gpus` | `1024` |
| `designs.sparse.ports` | `32` |
| `designs.sparse.nics` | `8` |
| `designs.sparse.p` | `4` |
| `designs.sparse.h` | `2` |
| `workloads.ring.kind` | `ring` |
| `workloads.ring.size` | `100000000.0` |
| `workloads.ring-half.kind` | `ring` |
| `workloads.ring-half.size` | `50000000.0` |
| `workloads.all_to_all.kind` | `all_to_all` |
| `workloads.all_to_all.servers_per_group` | `8` |
| `workloads.all_to_all.size` | `16000000.0` |
| `workloads.all_to_all-half.kind` | `all_to_all` |
| `workloads.all_to_all-half.servers_per_group` | `8` |
| `workloads.all_to_all-half.size` | `8000000.0` |
| `modes.single-4.lb` | `single` |
| `modes.single-4.connections` | `4` |
| `modes.oblivious.lb` | `oblivious` |
| `modes.oblivious.paths` | `32768` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u4-steady-state.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p3u4.py`](../../scripts/gate_units/p3u4.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261208T050200Z-3932dec` |
| commit | `3932dec` |
| 시작 (UTC) | 2026-12-08T05:02:00+00:00 |
| 걸린 시간 | 16분 23초 (983.43 s) |
| seed | `[1]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u4-steady-state/20261208T050200Z-3932dec/result.json`](../../results/p3u4-steady-state/20261208T050200Z-3932dec/result.json), [`run.log`](../../results/p3u4-steady-state/20261208T050200Z-3932dec/run.log) |

<!-- generated:end -->
