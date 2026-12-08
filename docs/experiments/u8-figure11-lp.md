# u8-figure11-lp

- 논문 대상: Figure 11의 시뮬레이션("RNG") 곡선. 브리프 Phase 1 6단계의 모델 오차 분석도 맡는다 [논문 Figure 11, p.11]
- 토폴로지와 라우팅: [random regular](../topologies/rng-random-regular.md), [Spraypoint](../routing/spraypoint.md). 기본점 n=1000, d=64, p=4, h=2에서 변수 하나씩 바꾼다
- 트래픽: 무작위 permutation, seed 2개 × 행렬 2개. 가장 큰 네 점(n=3000, 4000, h=8, 16)은 행렬 1개
- 솔버: LP(해석 B), HiGHS PDLP, KKT 1e-5, 스레드 1, LP당 1시간 제한
- 게이트: [`scripts/gate_units/u8.py`](../../scripts/gate_units/u8.py). 패널별 판독값 ±0.1, 패널 방향, 기본점이 `u4-oversub-l`과 같음, 변수별 Model 7.3 오차
- 보고와 노트: [U8 노트 1절 설정](../../phase1/notes/u8.md#1-설정), [2절 게이트](../../phase1/notes/u8.md#2-게이트), [3절 건너뛴 점](../../phase1/notes/u8.md#3-건너뛴-점), [Phase 1 보고, 남은 차이](../../phase1/README.md#남은-차이)

논문은 설정마다 matching 100개를 쓴다 [논문 §9.1, p.10]. 예산 때문에 점마다 행렬 수를 줄였다. 패널별 최대 편차는 n/d/p/h 0.093/0.070/0.056/0.100이다 [측정]. n=3000, 4000, h=16은 LP가 1시간 안에 수렴하지 않아 빠졌다 [측정]. 모델 7.3은 h ≥ 2에서 약 3.19로 평평하고 LP는 h=8에서 3.026까지 내려간다 [측정].

![Figure 11 LP 곡선, 모델, 논문 판독값](../../phase1/figures/u8-figure11.svg)

<!-- generated:start -->

## 설정

`experiments/u8-figure11-lp.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `u8-figure11-lp` |
| `kind` | `figure11_lp` |
| `seeds` | `[1, 2]` |
| `matrices` | `2` |
| `reduced.matrices` | `1` |
| `reduced.at.n` | `[3000, 4000]` |
| `reduced.at.h` | `[8, 16]` |
| `workers` | `8` |
| `lp.solver` | `pdlp` |
| `lp.tolerance` | `1e-05` |
| `lp.threads` | `1` |
| `lp.time_limit` | `3600` |
| `default.n` | `1000` |
| `default.d` | `64` |
| `default.p` | `4` |
| `default.h` | `2` |
| `panels.n` | `[500, 750, 1000, 1500, 2000, 3000, 4000]` |
| `panels.d` | `[20, 24, 32, 48, 64, 80, 96]` |
| `panels.p` | `[1, 2, 4, 8, 16, 32]` |
| `panels.h` | `[1, 2, 4, 8, 16]` |
| `model_grid.n` | `[500, 750, 1000, 1250, 1500, 1750, 2000, 2250, 2500, 2750, 3000, 3250, 3500, 3750, 4000]` |
| `model_grid.d` | `[20, 24, 28, 32, 40, 48, 56, 64, 72, 80, 88, 96]` |
| `model_grid.p` | `[1, 2, 4, 8, 16, 32]` |
| `model_grid.h` | `[1, 2, 4, 8, 16]` |
| `figure` | `phase1/figures/u8-figure11.svg` |

## 다시 돌리기

```bash
uv run rnglab run experiments/u8-figure11-lp.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/u8.py`](../../scripts/gate_units/u8.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261207T151948Z-2c3559f` |
| commit | `2c3559f` |
| 시작 (UTC) | 2026-12-07T15:19:48+00:00 |
| 걸린 시간 | 2시간 3분 (7401.074 s) |
| seed | `[1, 2]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/u8-figure11-lp/20261207T151948Z-2c3559f/result.json`](../../results/u8-figure11-lp/20261207T151948Z-2c3559f/result.json), [`run.log`](../../results/u8-figure11-lp/20261207T151948Z-2c3559f/run.log) |

<!-- generated:end -->
