# p3u7-lp-quality

- 논문 대상: 5절의 1:1 판정에 쓴 LP 해의 정확도(리뷰 M3). P3-U1이 232 ToR 답을 1:1로 판정한 LP 6개를 p = 46과 p = 4에서 다시 푼다
- 토폴로지와 라우팅: 64포트, GPU 4,096개, rail 배치, ToR 232개(NIC 17–18개), [random regular](../topologies/rng-random-regular.md) d=46, [Spraypoint](../routing/spraypoint.md) h=4, p ∈ {46, 4}
- 트래픽: P3-U1의 1:1 판정 행렬. 그래프 seed 1–3마다 스위치 순열 2개
- 솔버: HiGHS PDLP(허용오차 1e-5, P3-U1과 같다)와 IPX(허용오차 1e-9, crossover 없음). LP마다 해를 두 번 구한다. `oversub.lp_split`로 r과 분할을, 같은 설정의 HiGHS 호출로 열 값과 행 쌍대값을 얻고 두 λ가 같은지 본다
- 게이트: [`scripts/gate_units/p3u7.py`](../../scripts/gate_units/p3u7.py)의 C5. 사전 등록: `.audit/p3u7.tsv`
- 보고와 노트: [P3-U7 노트](../../phase3/notes/u7.md)

r_feasible은 LP가 낸 흐름을 용량 안으로 줄인 값이라 흐름 보존 오차는 보지 않는다. 이 실험은 등식 행(흐름 보존과 spray 합)의 잔차를 가장 큰 쌍 수요로 나눈 값, 용량 초과, LP 분할을 그대로 실현한 부하 r_split(최적 r의 상한), 쌍대해를 고쳐 얻은 하한 r_lb를 잰다. 용량 쌍대값의 음수를 0으로 자르고, 흐름 열마다 하나뿐인 용량 행을 그 열의 부족분만큼 올리고, λ 열에 맞춰 나눈다. 최적 r은 솔버 허용오차와 상관없이 [r_lb, r_split] 안에 있다.

<!-- generated:start -->

## 설정

`experiments/p3u7-lp-quality.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u7-lp-quality` |
| `kind` | `lp_quality` |
| `seeds` | `[1, 2, 3]` |
| `matrices` | `2` |
| `workers` | `3` |
| `design.gpus` | `4096` |
| `design.ports` | `64` |
| `design.placement` | `rail` |
| `design.tors` | `232` |
| `design.h` | `4` |
| `p` | `[46, 4]` |
| `solvers.pdlp.solver` | `pdlp` |
| `solvers.pdlp.tolerance` | `1e-05` |
| `solvers.pdlp.threads` | `1` |
| `solvers.pdlp.time_limit` | `3600` |
| `solvers.ipx.solver` | `ipm` |
| `solvers.ipx.tolerance` | `1e-09` |
| `solvers.ipx.threads` | `1` |
| `solvers.ipx.time_limit` | `1800` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u7-lp-quality.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p3u7.py`](../../scripts/gate_units/p3u7.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261209T030836Z-19b1add` |
| commit | `19b1add` |
| 시작 (UTC) | 2026-12-09T03:08:36+00:00 |
| 걸린 시간 | 11분 20초 (680.217 s) |
| seed | `[1, 2, 3]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u7-lp-quality/20261209T030836Z-19b1add/result.json`](../../results/p3u7-lp-quality/20261209T030836Z-19b1add/result.json), [`run.log`](../../results/p3u7-lp-quality/20261209T030836Z-19b1add/run.log) |

<!-- generated:end -->
