# p3u7-p-scan-224-h8

- 논문 대상: 5절 탐색 최적성(리뷰 M3)의 민감도. P3-U1 탐색 공간(h ∈ {2, 4}) 밖인 h = 8에서 224 ToR이 1:1이 되는지 본다
- 토폴로지와 라우팅: 64포트, GPU 4,096개, rail 배치, ToR 224개(NIC 18–19개), [random regular](../topologies/rng-random-regular.md) d=45, [Spraypoint](../routing/spraypoint.md) h=8, p ∈ {4, 8, 16, 45}
- 트래픽: P3-U1의 1:1 판정 행렬(그래프 seed마다 스위치 순열 2개)
- 솔버: HiGHS PDLP(허용오차 1e-5), P3-U1과 같은 LP 작업(`nonblocking_search._job`)
- 게이트: [`scripts/gate_units/p3u7.py`](../../scripts/gate_units/p3u7.py)의 C4 민감도 행(판정에 넣지 않는다). 사전 등록: `.audit/p3u7.tsv`
- 보고와 노트: [P3-U7 노트](../../phase3/notes/u7.md)

노드마다 다음 홉이 h개까지다. h = 2에서 4로 올리면 64포트 GPU 16K의 같은 그래프에서 r가 1.0034에서 0.9676으로 내려갔다(P3-U1 노트 6절). h = 8이 224 ToR을 1:1로 만들면 232라는 답은 h ≤ 4에 기댄 것이다.

<!-- generated:start -->

## 설정

`experiments/p3u7-p-scan-224-h8.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u7-p-scan-224-h8` |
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
| `design.h` | `8` |
| `p` | `[4, 8, 16, 45]` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u7-p-scan-224-h8.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p3u7.py`](../../scripts/gate_units/p3u7.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261209T030345Z-9cfc923` |
| commit | `9cfc923` |
| 시작 (UTC) | 2026-12-09T03:03:45+00:00 |
| 걸린 시간 | 13초 (12.722 s) |
| seed | `[1, 2, 3]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u7-p-scan-224-h8/20261209T030345Z-9cfc923/result.json`](../../results/p3u7-p-scan-224-h8/20261209T030345Z-9cfc923/result.json), [`run.log`](../../results/p3u7-p-scan-224-h8/20261209T030345Z-9cfc923/run.log) |

<!-- generated:end -->
