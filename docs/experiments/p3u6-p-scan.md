# p3u6-p-scan

- 논문 대상: 없음. P3-U5의 가중 분할 결론이 Spraypoint p = d에 기댄 것인지 보는 P3-U6의 설계 선택이다
- 토폴로지와 라우팅: P3-U5의 RNG. 64포트, GPU 4,096개, rail 배치, ToR 232개(NIC 17–18개), [random regular](../topologies/rng-random-regular.md) d=46, [Spraypoint](../routing/spraypoint.md) h=4에서 p를 1부터 46까지 바꾼다
- 트래픽: P3-U1의 1:1 판정 행렬. 그래프 seed마다 스위치 순열 2개(NIC 수가 같은 스위치끼리 derangement, traffic seed (seed, 1)과 (seed, 1, 1))
- 솔버: HiGHS PDLP(허용오차 1e-5), P3-U1과 같은 LP 작업(`nonblocking_search._job`)
- 게이트: [`scripts/gate_units/p3u6.py`](../../scripts/gate_units/p3u6.py)의 P0. 가중 분할 실행의 p가 이 탐색이 찾은 가장 작은 1:1 p이고 p − 1은 1:1이 아니다
- 보고와 노트: [P3-U6 노트](../../phase3/notes/u6.md)

P3-U1은 이 크기에서 p ∈ {p_lo, d}만 풀었고, Model 7.3이 어떤 p에서도 1을 넘어 p_lo가 없었으므로 p = d = 46 하나만 남았다. 이 실험은 p마다 P3-U1의 판정(6개 LP의 최악 r_feasible ≤ 1 + 1e-4)을 그대로 적용해 가장 작은 1:1 p를 찾는다.

<!-- generated:start -->

## 설정

`experiments/p3u6-p-scan.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u6-p-scan` |
| `kind` | `p_scan` |
| `seeds` | `[1, 2, 3]` |
| `matrices` | `2` |
| `workers` | `12` |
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
| `p` | `[1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46]` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u6-p-scan.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p3u6.py`](../../scripts/gate_units/p3u6.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261208T190259Z-25156b6` |
| commit | `25156b6` |
| 시작 (UTC) | 2026-12-08T19:02:59+00:00 |
| 걸린 시간 | 5분 11초 (311.096 s) |
| seed | `[1, 2, 3]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u6-p-scan/20261208T190259Z-25156b6/result.json`](../../results/p3u6-p-scan/20261208T190259Z-25156b6/result.json), [`run.log`](../../results/p3u6-p-scan/20261208T190259Z-25156b6/run.log) |

<!-- generated:end -->
