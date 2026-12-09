# p3u7-permutations-1016

- 논문 대상: 5절의 "가장 작은 1:1 RNG"가 정말 1:1인가(리뷰 M1). GPU 16K rail 답 1016 ToR을 탐색에 쓰지 않은 순열과 적대적 순열로 다시 판정한다
- 토폴로지와 라우팅: 64포트, GPU 16,384개, rail 배치, ToR 1,016개(NIC 16–17개), [random regular](../topologies/rng-random-regular.md) d=47, [Spraypoint](../routing/spraypoint.md) h=4, p=47(P3-U1이 확인한 라우팅)
- 트래픽: 스위치 순열. 탐색 그래프(seed 1–3)의 탐색에 안 쓴 행렬 21개(행렬 2–8), 이웃이 아닌 짝만 고른 클래스 안 순열 6개, counting adversary 3개. 그래프 seed 1에서 모든 순서쌍의 Spraypoint min cut
- 솔버: HiGHS PDLP(허용오차 1e-5, P3-U1과 같다). r_split과 r_count를 같이 적는다
- 게이트: [`scripts/gate_units/p3u7.py`](../../scripts/gate_units/p3u7.py)의 C2. 사전 등록: `.audit/p3u7.tsv`(예산이 허락하면 돌리는 설계)
- 보고와 노트: [P3-U7 노트](../../phase3/notes/u7.md)

[p3u7-permutations-232](p3u7-permutations-232.md)를 더 큰 설계에 줄여 적용한다. LP 하나가 수 분 걸려 탐색 행렬은 다시 풀지 않고, 클래스를 무시한 순열은 뺐다.

<!-- generated:start -->

## 설정

`experiments/p3u7-permutations-1016.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u7-permutations-1016` |
| `kind` | `permutation_audit` |
| `seeds` | `[1, 2, 3]` |
| `workers` | `5` |
| `pass_tolerance` | `0.0001` |
| `lp.solver` | `pdlp` |
| `lp.tolerance` | `1e-05` |
| `lp.threads` | `1` |
| `lp.time_limit` | `3600` |
| `design.gpus` | `16384` |
| `design.ports` | `64` |
| `design.placement` | `rail` |
| `design.tors` | `1016` |
| `design.h` | `4` |
| `p` | `[47]` |
| `search` | `false` |
| `held_out_matrices` | `[2, 8]` |
| `adversarial.nonadjacent` | `2` |
| `adversarial.counting` | `1` |
| `min_cut_seeds` | `[1]` |
| `cut_chunks` | `16` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u7-permutations-1016.yaml
```

이 실험의 `result.json`을 읽는 게이트: 없음.

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261209T032721Z-724c0ca` |
| commit | `724c0ca` |
| 시작 (UTC) | 2026-12-09T03:27:21+00:00 |
| 걸린 시간 | 24분 5초 (1444.703 s) |
| seed | `[1, 2, 3]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u7-permutations-1016/20261209T032721Z-724c0ca/result.json`](../../results/p3u7-permutations-1016/20261209T032721Z-724c0ca/result.json), [`run.log`](../../results/p3u7-permutations-1016/20261209T032721Z-724c0ca/run.log) |

<!-- generated:end -->
