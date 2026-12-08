# u5-path-models

- 논문 대상: Figure 7 모델 선과 Figure 12 참조값. Model 7.2와 7.1이다 [논문 §7.1–7.2, p.7]
- 토폴로지와 라우팅: 그래프 없음. [Spraypoint](../routing/spraypoint.md)의 닫힌 형태 모델이다
- 트래픽: 없음
- 솔버: 없음. 닫힌 형태 계산
- 게이트: [`scripts/gate_units/u5.py`](../../scripts/gate_units/u5.py). Model 7.2가 `u2-path-length` 측정값과 p=2, p=4에서 ±0.01. p=16은 보고만 한다
- 보고와 노트: [U5 노트 3절 통과 기준](../../phase1/notes/u5.md#3-통과-기준)

p=4에서 Model 7.2는 0.1/6.40/25.60/67.90%이고 U2 측정은 0.1/6.31/25.63/67.97%다 [측정]. p=16은 pd/n = 1.024라 모델이 맞지 않는 구간이다 [논문 §7.2, p.7]. Model 7.1은 비인접 55.3, 인접 54.2로 Figure 12의 Spraypoint 중앙값 판독 58.6보다 낮다 [측정].

<!-- generated:start -->

## 설정

`experiments/u5-path-models.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `u5-path-models` |
| `kind` | `model_paths` |
| `seeds` | `[1]` |
| `cases` | 아래 `cases` 표, 3행 |

`cases`:

| # | `name` | `n` | `d` | `p` | `h` |
| --- | --- | --- | --- | --- | --- |
| 0 | `L-p2` | `1000` | `64` | `2` | `2` |
| 1 | `L-p4` | `1000` | `64` | `4` | `2` |
| 2 | `L-p16` | `1000` | `64` | `16` | `2` |

## 다시 돌리기

```bash
uv run rnglab run experiments/u5-path-models.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/u5.py`](../../scripts/gate_units/u5.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261207T074156Z-c8a0539` |
| commit | `c8a0539` |
| 시작 (UTC) | 2026-12-07T07:41:56+00:00 |
| 걸린 시간 | 0.0초 (0.0 s) |
| seed | `[1]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/u5-path-models/20261207T074156Z-c8a0539/result.json`](../../results/u5-path-models/20261207T074156Z-c8a0539/result.json), [`run.log`](../../results/u5-path-models/20261207T074156Z-c8a0539/run.log) |

<!-- generated:end -->
