# p3u7-p-scan-224

- 논문 대상: 5절 "가장 작은 1:1 RNG"의 탐색 최적성(리뷰 M3). GPU 4,096개 × 64포트 rail 답 232 ToR의 바로 아래 후보가 어떤 p에서도 1:1이 아닌지 본다
- 토폴로지와 라우팅: 64포트, GPU 4,096개, rail 배치, ToR 224개(NIC 18–19개), [random regular](../topologies/rng-random-regular.md) d=45, [Spraypoint](../routing/spraypoint.md) h=4에서 p를 1부터 45까지 바꾼다
- 트래픽: P3-U1의 1:1 판정 행렬. 그래프 seed마다 스위치 순열 2개(NIC 수가 같은 스위치끼리 derangement, traffic seed (seed, 1)과 (seed, 1, 1))
- 솔버: HiGHS PDLP(허용오차 1e-5), P3-U1과 같은 LP 작업(`nonblocking_search._job`)
- 게이트: [`scripts/gate_units/p3u7.py`](../../scripts/gate_units/p3u7.py)의 C4. 사전 등록: `.audit/p3u7.tsv`
- 보고와 노트: [P3-U7 노트](../../phase3/notes/u7.md)

P3-U1은 이 크기를 p = d = 45 하나로만 screen했다(r 1.0375). P3-U1의 이분 탐색은 n이 늘면 r가 준다고 가정했고 p ∈ {p_lo, d}만 풀었다. 이 실험은 p마다 P3-U1의 판정(6개 LP의 최악 r_feasible ≤ 1 + 1e-4)을 그대로 적용한다. 어떤 p도 1:1이 아니면 232는 P3-U1 탐색 공간(h ≤ 4) 안에서 모든 p에 대해 가장 작은 답이다.

<!-- generated:start -->

## 설정

`experiments/p3u7-p-scan-224.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u7-p-scan-224` |
| `kind` | `p_scan` |
| `seeds` | `[1, 2, 3]` |
| `matrices` | `2` |
| `workers` | `4` |
| `pass_tolerance` | `0.0001` |
| `lp.solver` | `pdlp` |
| `lp.tolerance` | `1e-05` |
| `lp.threads` | `1` |
| `lp.time_limit` | `3600` |
| `design.gpus` | `4096` |
| `design.ports` | `64` |
| `design.placement` | `rail` |
| `design.tors` | `224` |
| `design.h` | `4` |
| `p` | `[1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45]` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u7-p-scan-224.yaml
```

이 실험의 `result.json`을 읽는 게이트: 없음.

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261209T023823Z-537eedd` |
| commit | `537eedd` |
| 시작 (UTC) | 2026-12-09T02:38:23+00:00 |
| 걸린 시간 | 11분 34초 (694.172 s) |
| seed | `[1, 2, 3]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u7-p-scan-224/20261209T023823Z-537eedd/result.json`](../../results/p3u7-p-scan-224/20261209T023823Z-537eedd/result.json), [`run.log`](../../results/p3u7-p-scan-224/20261209T023823Z-537eedd/run.log) |

<!-- generated:end -->
