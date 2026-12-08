# p2u3-curves

- 논문 대상: 부록 A의 Figure 15, 17, 18. 증설 중 매칭된 uplink 비율과 단계 비율 β*(α)다 [논문 부록 A, p.15–17]
- 토폴로지와 라우팅: [ShuffleBox](../topologies/rng-shufflebox.md) plant를 증설 사건마다 다시 trace한다(방 10개 × ToR 100개 중 방 1–5). Model 7.3은 [Spraypoint](../routing/spraypoint.md) p=4, h=2로 계산한다
- 트래픽: 없음. 추적만 하고 LP는 없다
- 솔버: 없음
- 게이트: [`scripts/gate_units/p2u3.py`](../../scripts/gate_units/p2u3.py). Figure 15 방 1 선형, 방 2 개방 뒤 최저점 > 0.9, 방 3부터 ≥ 0.95, Figure 18 β*(0.8)와 1단계 비율, 곡선 = 격자 탐색
- 보고와 노트: [Phase 2 계획 2절](../../phase2/PLAN.md#2-단위와-통과-기준), [P2-U3 노트 1절 증설 절차](../../phase2/notes/u3.md#1-증설-절차), [3절 transpose와 lane_pair](../../phase2/notes/u3.md#3-왜-transpose와-lane_pair인가), [4절 게이트](../../phase2/notes/u3.md#4-게이트), [5절 Figure 15와 17](../../phase2/notes/u3.md#5-figure-15와-17-매칭된-uplink)

곡선은 두 가지다. 단계 없이 증설하는 곡선과, 방 1을 30% 첫 단계로 나누는 곡선이다. variant 네 개는 박스 배선 × c-port 선택 규칙이고 첫 번째가 본 결과, 나머지는 민감도다. Figure 15 방 2 최저점은 시드 5개 중 하나가 0.894라 FAIL이다. 시드 평균은 0.903이고 논문 그림은 약 0.91이다 [측정]. Figure 18은 β*(0.8) 0.2445로 PASS다 [측정].

![Figure 15와 17, 매칭된 uplink 비율](../../phase2/figures/p2u3-figure15.svg)

![Figure 18, 단계 비율 β*(α)](../../phase2/figures/p2u3-figure18.svg)

<!-- generated:start -->

## 설정

`experiments/p2u3-curves.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p2u3-curves` |
| `kind` | `expansion_curves` |
| `seeds` | `[1, 2, 3, 4, 5]` |
| `workers` | `6` |
| `rooms` | `5` |
| `tors_per_room` | `100` |
| `d` | `64` |
| `p` | `4` |
| `h` | `2` |
| `curves.without` |  |
| `curves.with` | `0.3` |
| `variants` | 아래 `variants` 표, 4행 |
| `figure18.alphas` | `[0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.75, 0.8, 0.85, 0.9, 0.95, 0.99]` |
| `figures.figure15` | `phase2/figures/p2u3-figure15.svg` |
| `figures.figure18` | `phase2/figures/p2u3-figure18.svg` |

`variants`:

| # | `wiring` | `picker` |
| --- | --- | --- |
| 0 | `transpose` | `lane_pair` |
| 1 | `transpose` | `port` |
| 2 | `xor` | `lane_pair` |
| 3 | `xor` | `port` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p2u3-curves.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p2u3.py`](../../scripts/gate_units/p2u3.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261207T201415Z-461995b` |
| commit | `461995b` |
| 시작 (UTC) | 2026-12-07T20:14:15+00:00 |
| 걸린 시간 | 2분 31초 (151.349 s) |
| seed | `[1, 2, 3, 4, 5]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p2u3-curves/20261207T201415Z-461995b/result.json`](../../results/p2u3-curves/20261207T201415Z-461995b/result.json), [`run.log`](../../results/p2u3-curves/20261207T201415Z-461995b/run.log) |

<!-- generated:end -->
