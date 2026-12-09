# p3u7-permutations-232

- 논문 대상: 5절의 "가장 작은 1:1 RNG"가 정말 1:1인가(리뷰 M1). GPU 4,096개 × 64포트 rail 답 232 ToR을 탐색에 쓰지 않은 순열과 적대적 순열로 다시 판정한다
- 토폴로지와 라우팅: 64포트, GPU 4,096개, rail 배치, ToR 232개(NIC 17–18개), [random regular](../topologies/rng-random-regular.md) d=46, [Spraypoint](../routing/spraypoint.md) h=4, p ∈ {4, 46}
- 트래픽: 스위치 순열. 탐색 행렬(그래프 seed마다 2개), 같은 그래프의 탐색에 안 쓴 행렬 60개(행렬 2–21), 새 그래프 20개(seed 4–23), 이웃이 아닌 짝만 고른 클래스 안 순열 15개, 클래스를 무시한 이웃 아닌 GPU 순열 15개, 링크 수 하한을 가장 크게 만드는 순열(counting adversary) 9개. 그래프 seed 1–3에서 모든 순서쌍의 Spraypoint min cut
- 솔버: HiGHS PDLP(허용오차 1e-5, P3-U1과 같다). LP 해의 분할을 그대로 실현한 부하(r_split)와 [p3u7-capacity-bound](p3u7-capacity-bound.md)의 하한(r_count)을 같이 적는다
- 게이트: [`scripts/gate_units/p3u7.py`](../../scripts/gate_units/p3u7.py)의 C2. 사전 등록: `.audit/p3u7.tsv`
- 보고와 노트: [P3-U7 노트](../../phase3/notes/u7.md)

P3-U1은 그래프 3개 × 순열 2개, 무작위 순열 6개의 최악 LP r로 1:1을 판정했다. 이 실험은 같은 판정(r_feasible ≤ 1 + 1e-4)을 탐색에 쓰지 않은 무작위 순열과 세 가지 적대적 순열에 적용하고, 순서쌍마다 라우팅 그래프의 min cut이 그 쌍이 실어야 할 NIC 수 이상인지 본다. 탐색, held-out, 새 그래프, 클래스 안 이웃 아닌 순열, counting adversary가 모두 통과하고 min cut이 모두 c 이상이어야 1:1이 남는다. 클래스를 무시한 순열은 따로 판정한다.

<!-- generated:start -->

## 설정

`experiments/p3u7-permutations-232.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u7-permutations-232` |
| `kind` | `permutation_audit` |
| `seeds` | `[1, 2, 3]` |
| `workers` | `4` |
| `pass_tolerance` | `0.0001` |
| `lp.solver` | `pdlp` |
| `lp.tolerance` | `1e-05` |
| `lp.threads` | `1` |
| `lp.time_limit` | `3600` |
| `design.gpus` | `4096` |
| `design.ports` | `64` |
| `design.placement` | `rail` |
| `design.tors` | `232` |
| `design.h` | `4` |
| `p` | `[4, 46]` |
| `search` | `true` |
| `held_out_matrices` | `[2, 21]` |
| `new_graph_seeds` | `[4, 23]` |
| `adversarial.nonadjacent` | `5` |
| `adversarial.cross_class` | `5` |
| `adversarial.counting` | `3` |
| `min_cut_seeds` | `[1, 2, 3]` |
| `cut_chunks` | `4` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u7-permutations-232.yaml
```

이 실험의 `result.json`을 읽는 게이트: 없음.

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261209T030400Z-9cfc923` |
| commit | `9cfc923` |
| 시작 (UTC) | 2026-12-09T03:04:00+00:00 |
| 걸린 시간 | 13분 37초 (817.346 s) |
| seed | `[1, 2, 3]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u7-permutations-232/20261209T030400Z-9cfc923/result.json`](../../results/p3u7-permutations-232/20261209T030400Z-9cfc923/result.json), [`run.log`](../../results/p3u7-permutations-232/20261209T030400Z-9cfc923/run.log) |

<!-- generated:end -->
