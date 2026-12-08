# u6-figure13

- 논문 대상: Figure 13, 축소 규모. 활성 비율 f에 따른 패턴별 oversubscription이다 [논문 §9.3 p.11, Figure 13 p.12]
- 토폴로지와 라우팅: [random regular](../topologies/rng-random-regular.md)(n=192, d=16)와 [Spraypoint](../routing/spraypoint.md)(p=10, h=2) 대 [fat-tree](../topologies/fat-tree.md)(32포트, pod 8개)와 [up-down ECMP 최단 경로](../routing/shortest-path.md)
- 트래픽: clique, hubs, matchings를 f 19점에서. 그래프 seed s의 traffic seed는 (s, 패턴 코드, round(1000 f), k)이고 두 패브릭이 같은 행렬을 쓴다
- 솔버: LP(해석 B), HiGHS PDLP, KKT 1e-5, 스레드 1. ECMP 균등 분할도 계산한다
- 게이트: [`scripts/gate_units/u6.py`](../../scripts/gate_units/u6.py). f=1 matchings가 두 패브릭 모두 3 ±0.2, fat-tree f=1 clique·hubs가 3(T − a)/(T − 1), 패턴별 방향과 교차 한 번
- 보고와 노트: [U6 노트 1절 규모](../../phase1/notes/u6.md#1-규모), [3절 게이트](../../phase1/notes/u6.md#3-게이트), [4절 matchings 역전의 원인](../../phase1/notes/u6.md#4-matchings-역전의-원인), [Phase 1 보고, 남은 차이](../../phase1/README.md#남은-차이)

32포트에서 두 패브릭의 스위치 수가 정수가 되는 서버 수는 3072뿐이라 ToR 192개 규모를 쓴다 [추론]. clique와 hubs는 방향이 맞고 교차는 0.351, 0.205로 논문 판독 0.171, 0.123보다 늦다 [측정]. matchings는 이 규모에서 방향이 뒤집혀 FAIL이다. fat-tree pod가 8개뿐이고 RNG가 p/d = 0.63을 써야 해서다 [측정]. matchings는 `u6b-matchings-paper`가 논문 규모에서 다시 돈다.

![Figure 13 축소 규모, LP와 ECMP](../../phase1/figures/u6-figure13.svg)

<!-- generated:start -->

## 설정

`experiments/u6-figure13.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `u6-figure13` |
| `kind` | `figure13` |
| `seeds` | `[1, 2, 3]` |
| `matrices` | `5` |
| `workers` | `16` |
| `fat_tree.ports` | `32` |
| `fat_tree.oversub` | `3` |
| `fat_tree.pods` | `8` |
| `rng.n` | `192` |
| `rng.d` | `16` |
| `rng.p` | `10` |
| `rng.h` | `2` |
| `rng.graph` | `random_regular` |
| `patterns` | `[clique, hubs, matchings]` |
| `f` | `[0.02, 0.05, 0.075, 0.1, 0.125, 0.15, 0.175, 0.2, 0.25, 0.3, 0.35, 0.4, 0.45, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0]` |
| `lp.solver` | `pdlp` |
| `lp.tolerance` | `1e-05` |
| `lp.threads` | `1` |
| `figure` | `phase1/figures/u6-figure13.svg` |

## 다시 돌리기

```bash
uv run rnglab run experiments/u6-figure13.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/u6.py`](../../scripts/gate_units/u6.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261207T094445Z-f655a6d` |
| commit | `f655a6d` |
| 시작 (UTC) | 2026-12-07T09:44:45+00:00 |
| 걸린 시간 | 54분 4초 (3244.134 s) |
| seed | `[1, 2, 3]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/u6-figure13/20261207T094445Z-f655a6d/result.json`](../../results/u6-figure13/20261207T094445Z-f655a6d/result.json), [`run.log`](../../results/u6-figure13/20261207T094445Z-f655a6d/run.log) |

<!-- generated:end -->
