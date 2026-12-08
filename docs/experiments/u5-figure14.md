# u5-figure14

- 논문 대상: Figure 14, RNG의 스위치 절감률. Phase 3 RQ3의 1:1 설계점도 낸다 [논문 §9.4, Figure 14 p.12]
- 토폴로지와 라우팅: 그래프 없음. fat-tree 스위치 수(`rnglab.costs.fat_tree`)와 [Spraypoint](../routing/spraypoint.md)의 Model 7.3으로 RNG를 설계한다(`rnglab.model.design`)
- 트래픽: 없음
- 솔버: 없음. 닫힌 형태 계산
- 게이트: [`scripts/gate_units/u5.py`](../../scripts/gate_units/u5.py). 막대 30개가 판독값 ±0.5점 안
- 보고와 노트: [U5 노트 4절 Figure 14 계산](../../phase1/notes/u5.md#4-figure-14-계산), [5절 1:1 설계점](../../phase1/notes/u5.md#5-11-설계점-phase-3-rq3용)

32포트 막대 15개의 최대 차는 0.08점, 128포트 15개는 0.13점이다 [측정]. 30개 중 18개(1:1–3:1)가 Model 7.3에 의존한다. 1:1 설계점 여섯 개 중 네 개는 논문이 모델을 LP로 확인한 Figure 11 범위 밖이다 [측정]. 그래서 RQ3의 1:1 절감은 LP로 다시 확인해야 한다.

![Figure 14 막대와 논문 판독값](../../phase1/figures/u5-figure14.svg)

<!-- generated:start -->

## 설정

`experiments/u5-figure14.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `u5-figure14` |
| `kind` | `figure14` |
| `seeds` | `[1]` |
| `h` | `2` |
| `regime_factor` | `10` |
| `figure11_range.n` | `[500, 4000]` |
| `figure11_range.d` | `[20, 96]` |
| `figure11_range.p` | `[1, 32]` |
| `figure` | `phase1/figures/u5-figure14.svg` |

## 다시 돌리기

```bash
uv run rnglab run experiments/u5-figure14.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/u5.py`](../../scripts/gate_units/u5.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261207T074158Z-c8a0539` |
| commit | `c8a0539` |
| 시작 (UTC) | 2026-12-07T07:41:58+00:00 |
| 걸린 시간 | 0.1초 (0.096 s) |
| seed | `[1]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/u5-figure14/20261207T074158Z-c8a0539/result.json`](../../results/u5-figure14/20261207T074158Z-c8a0539/result.json), [`run.log`](../../results/u5-figure14/20261207T074158Z-c8a0539/run.log) |

<!-- generated:end -->
