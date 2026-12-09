# p3u9-distributed

- 논문 대상: 없음. 외부 리뷰 M4의 질문(중앙 제어 없이 거리 인지 spray로 RNG의 LP 용량 격차가 줄어드는가)을 P3-U5 설계에서 시험한다(P3-U9 A부)
- 토폴로지와 라우팅: P3-U5와 같은 RNG(64포트, GPU 4,096개, rail 배치, ToR 232개, [random regular](../topologies/rng-random-regular.md) d=46), [Spraypoint](../routing/spraypoint.md) p=46, h=4. 비교하는 oblivious, REPS, oracle, agnostic과 3계층 [rail fat-tree](../topologies/rail-fat-tree.md)는 [`p3u5-weighted`](p3u5-weighted.md)의 저장된 실행이다
- 트래픽: P3-U5와 같다. ring all-reduce(100 MB), MoE all-to-all(GPU당 16 MB), P3-U1의 스위치 순열을 GPU로 올린 끝나지 않는 연결
- 솔버: 가중 선택을 더한 `htsim_graph`, UEC NSCC, 패킷 spray(엔트로피 32768개). 가중치는 `src/rnglab/local_weights.py`가 토폴로지만으로 만든다. LP 기준값은 HiGHS PDLP(허용오차 1e-5)
- 게이트: [`scripts/gate_units/p3u9.py`](../../scripts/gate_units/p3u9.py). R 회귀(모든 가중치가 같으면 P3-U5 실행 재현), G1–G3, 실행 전에 `.audit/p3u9.tsv`에 고정한 A부 규칙
- 보고와 노트: [P3-U9 노트](../../phase3/notes/u9.md)

가중치 두 가지는 스위치가 토폴로지와 자기 NIC 수만 알고 계산한다. `shortest`는 목적지까지 Spraypoint 거리가 가장 짧은 이웃에만 spray하고(거리 인지 spray의 base 0 극한, 리뷰 M4의 shortest-path ECMP), `hose`는 가까운 이웃부터 채우되 출발 링크 하나가 쌍 수요의 1/NIC 용량을 넘지 않게 한다(어떤 hose 행렬도 출발 링크를 넘치게 하지 못한다). pointing next hop은 모두 목적지까지 거리가 같아 균등으로 둔다. `equal`은 base 1(균등)을 모든 줄에 써서 가중 선택 경로로 P3-U5 oblivious 실행을 재현하는 회귀 모드다.

<!-- generated:start -->

## 설정

`experiments/p3u9-distributed.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u9-distributed` |
| `kind` | `htsim_weighted` |
| `seeds` | `[1, 2, 3]` |
| `workers` | `8` |
| `lp_workers` | `8` |
| `heavy_workers` | `1` |
| `checkpoint` | `results/p3u9-checkpoint` |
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
| `weightings.shortest.kind` | `distance` |
| `weightings.shortest.base` | `0.0` |
| `weightings.hose.kind` | `hose` |
| `weightings.equal.kind` | `distance` |
| `weightings.equal.base` | `1.0` |
| `weightings.equal.every_row` | `true` |
| `modes.shortest.lb` | `oblivious` |
| `modes.shortest.paths` | `32768` |
| `modes.shortest.weights` | `shortest` |
| `modes.shortest.fabrics` | `[rng]` |
| `modes.hose.lb` | `oblivious` |
| `modes.hose.paths` | `32768` |
| `modes.hose.weights` | `hose` |
| `modes.hose.fabrics` | `[rng]` |
| `modes.equal.lb` | `oblivious` |
| `modes.equal.paths` | `32768` |
| `modes.equal.weights` | `equal` |
| `modes.equal.fabrics` | `[rng]` |
| `modes.equal.workloads` | `[ring, permutation]` |
| `modes.equal.seeds` | `[1]` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u9-distributed.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p3u9.py`](../../scripts/gate_units/p3u9.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261209T024450Z-b7d7dee` |
| commit | `b7d7dee` |
| 시작 (UTC) | 2026-12-09T02:44:50+00:00 |
| 걸린 시간 | 1시간 9분 (4146.221 s) |
| seed | `[1, 2, 3]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u9-distributed/20261209T024450Z-b7d7dee/result.json`](../../results/p3u9-distributed/20261209T024450Z-b7d7dee/result.json), [`run.log`](../../results/p3u9-distributed/20261209T024450Z-b7d7dee/run.log) |

<!-- generated:end -->
