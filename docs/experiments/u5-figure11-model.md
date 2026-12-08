# u5-figure11-model

- 논문 대상: Figure 11의 Model 곡선 [논문 §7.3, Figure 11 p.11]
- 토폴로지와 라우팅: 그래프 없음. Model 7.3은 [Spraypoint](../routing/spraypoint.md)의 닫힌 형태 모델이다
- 트래픽: 없음. 모델은 worst-case permutation의 r를 바로 낸다
- 솔버: 없음. 닫힌 형태 계산(`rnglab.model`). seed는 실행 기록 형식 때문에만 있다
- 게이트: [`scripts/gate_units/u5.py`](../../scripts/gate_units/u5.py). 기본점 3.27 ±0.01, d·p·h 패널이 판독값 ±0.03. n 패널은 보고만 한다
- 보고와 노트: [U5 노트 2절 n 패널](../../phase1/notes/u5.md#2-e8-해소-figure-11-n-패널은-각주-7의-근사다), [3절 통과 기준](../../phase1/notes/u5.md#3-통과-기준), [Phase 1 보고, 재현 표](../../phase1/README.md#재현-표)

기본점 Model 7.3은 3.2711이다. d·p·h 패널의 최대 차는 0.004/0.008/0.014다 [측정]. 그림의 n 패널은 각주 7의 근사식과 0.008 안에서 맞고 Model 7.3과는 최대 0.136 어긋난다. 그래서 n 패널은 근사식으로 그린 것으로 본다 [추론].

![Figure 11 모델 곡선과 각주 7 근사식](../../phase1/figures/u5-figure11-model.svg)

<!-- generated:start -->

## 설정

`experiments/u5-figure11-model.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `u5-figure11-model` |
| `kind` | `model_oversub` |
| `seeds` | `[1]` |
| `default.n` | `1000` |
| `default.d` | `64` |
| `default.p` | `4` |
| `default.h` | `2` |
| `panels.n` | `[500, 750, 1000, 1250, 1500, 1750, 2000, 2250, 2500, 2750, 3000, 3250, 3500, 3750, 4000]` |
| `panels.d` | `[20, 24, 28, 32, 40, 48, 56, 64, 72, 80, 88, 96]` |
| `panels.p` | `[1, 2, 4, 8, 16, 32]` |
| `panels.h` | `[1, 2, 4, 8, 16]` |
| `figure` | `phase1/figures/u5-figure11-model.svg` |

## 다시 돌리기

```bash
uv run rnglab run experiments/u5-figure11-model.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/u5.py`](../../scripts/gate_units/u5.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261207T074157Z-c8a0539` |
| commit | `c8a0539` |
| 시작 (UTC) | 2026-12-07T07:41:57+00:00 |
| 걸린 시간 | 0.1초 (0.105 s) |
| seed | `[1]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/u5-figure11-model/20261207T074157Z-c8a0539/result.json`](../../results/u5-figure11-model/20261207T074157Z-c8a0539/result.json), [`run.log`](../../results/u5-figure11-model/20261207T074157Z-c8a0539/run.log) |

<!-- generated:end -->
