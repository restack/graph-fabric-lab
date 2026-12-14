# p3u9-sensitivity

- 논문 대상: 없음. 외부 리뷰 M5의 요청(400G, 메시지 크기, 큐 크기에 대한 민감도)으로 P3-U5의 순서와 판정이 버티는지 본다(P3-U9 B부)
- 토폴로지와 라우팅: P3-U5와 같은 RNG(64포트, GPU 4,096개, rail 배치, ToR 232개, [random regular](../topologies/rng-random-regular.md) d=46, [Spraypoint](../routing/spraypoint.md) p=46, h=4)와 3계층 [rail fat-tree](../topologies/rail-fat-tree.md)
- 트래픽: P3-U5와 같은 ring all-reduce, MoE all-to-all, 끝나지 않는 permutation. 메시지 크기 변형은 ring과 all-to-all만 반·두 배로 바꾼다(permutation은 크기가 없다). 예산 때문에 permutation은 400G 변형에서만 돌리고, 나머지 변형의 판정은 기준의 permutation 칸을 쓴다
- 솔버: 가중 선택을 더한 `htsim_graph`, UEC NSCC. 변형은 `-linkspeed_gbps 400`(NIC도 같이, 큐는 1 BDP 그대로라 4배가 된다), `-q_bdp 0.5`와 `2`(ECN 문턱은 BDP의 20%/80% 그대로)다. RNG 모드는 oblivious, REPS, oracle 가중, A부에서 가장 나은 스위치 로컬 가중치(hose), 트리는 REPS 하나
- 게이트: [`scripts/gate_units/p3u9.py`](../../scripts/gate_units/p3u9.py). G1–G3과 실행 전에 `.audit/p3u9.tsv`에 고정한 B부 규칙(H1 판정 단어, H2 A부 단어, H3 기준 차이 0.10 넘는 모드 순서)
- 보고와 노트: [P3-U9 노트](../../phase3/notes/u9.md)

두 실험은 체크포인트 디렉터리를 공유한다. 정적 부하를 저장할 때 요청 가중치의 이름과 매개변수를 키에 넣어 실행 순서와 무관하게 재사용한다. 게이트는 두 실험의 로컬 가중치 부하 34개를 캐시 없이 다시 계산한다.

예산 때문에 seed 1만 돌린다. 기준 열은 다시 돌리지 않고 [`p3u5-weighted`](p3u5-weighted.md)의 seed 1 실행(oblivious, REPS, oracle, 트리 REPS)과 [`p3u9-distributed`](p3u9-distributed.md)의 seed 1 hose 실행을 같은 그래프에서 짝지어 읽는다. 회귀 게이트 R이 이 코드와 바이너리가 P3-U5 실행을 재현함을 보인다.

<!-- generated:start -->

## 설정

`experiments/p3u9-sensitivity.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u9-sensitivity` |
| `kind` | `htsim_weighted` |
| `seeds` | `[1]` |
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
| `weightings.hose.kind` | `hose` |
| `modes.oblivious.lb` | `oblivious` |
| `modes.oblivious.paths` | `32768` |
| `modes.oblivious.fabrics` | `[rng]` |
| `modes.reps.lb` | `reps` |
| `modes.reps.paths` | `256` |
| `modes.oracle.lb` | `oblivious` |
| `modes.oracle.paths` | `32768` |
| `modes.oracle.weights` | `oracle` |
| `modes.oracle.fabrics` | `[rng]` |
| `modes.hose.lb` | `oblivious` |
| `modes.hose.paths` | `32768` |
| `modes.hose.weights` | `hose` |
| `modes.hose.fabrics` | `[rng]` |
| `variants.link-400g.extra` | `[-linkspeed_gbps, 400]` |
| `variants.size-half.size_scale` | `0.5` |
| `variants.size-half.workloads` | `[ring, all_to_all]` |
| `variants.size-double.size_scale` | `2.0` |
| `variants.size-double.workloads` | `[ring, all_to_all]` |
| `variants.queue-half.extra` | `[-q_bdp, 0.5]` |
| `variants.queue-half.workloads` | `[ring, all_to_all]` |
| `variants.queue-double.extra` | `[-q_bdp, 2.0]` |
| `variants.queue-double.workloads` | `[ring, all_to_all]` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u9-sensitivity.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p3u9.py`](../../scripts/gate_units/p3u9.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261209T035406Z-3fdf5f6` |
| commit | `3fdf5f6` |
| 시작 (UTC) | 2026-12-09T03:54:06+00:00 |
| 걸린 시간 | 2시간 48분 (10132.184 s) |
| seed | `[1]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u9-sensitivity/20261209T035406Z-3fdf5f6/result.json`](../../results/p3u9-sensitivity/20261209T035406Z-3fdf5f6/result.json), [`run.log`](../../results/p3u9-sensitivity/20261209T035406Z-3fdf5f6/run.log) |

<!-- generated:end -->
