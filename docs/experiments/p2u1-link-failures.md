# p2u1-link-failures

- 논문 대상: NANOG 98 발표 슬라이드 "Failures degrade performance gracefully in RNG"(영상 24:55–25:57). 논문 v3에는 장애 실험이 없다 [발표]. RQ2의 독립 링크 장애 쪽이다
- 토폴로지와 라우팅: matchings 패널은 [random regular](../topologies/rng-random-regular.md)(n=960, d=64)와 [Spraypoint](../routing/spraypoint.md)(p=13, h=2) 대 [fat-tree](../topologies/fat-tree.md)(128포트, 3:1, 24-ToR pod 40개, 960+640+160). clique/hubs 패널은 축소 설계 C다. RNG n=384, d=32, p=10, fat-tree 64포트, 24-ToR pod 16개다. fat-tree는 장애 뒤 [ECMP 최단 경로](../routing/shortest-path.md)로 다시 만든다
- 트래픽: f=1. matchings는 U6b의 seed 1 행렬, clique/hubs는 all-to-all(f=1에서 두 패턴은 같다)
- 장애: 스위치 사이 링크만 균등하게 뽑는다. 서버 링크는 뺀다. 장애 비율 0–0.3의 9점, 점마다 장애 표본 5개. 장애 뒤 라우팅을 다시 만든다
- 솔버: LP(HiGHS PDLP, KKT 1e-5)와 ECMP. 정규화는 "ideal" 후보 (a) r0/(1−x), (b) 같은 수의 링크를 가진 무장애 그래프, (c) r0를 모두 계산하고, 실행 전에 정한 규칙으로 (a)를 골랐다
- 게이트: [`scripts/gate_units/p2u1.py`](../../scripts/gate_units/p2u1.py). 방향(x=0.3에서 fat-tree 띠가 넓고 평균이 높음), 슬라이드 값 ±0.04, LP 상태와 시간
- 보고와 노트: [P2-U1 노트 1절 설정](../../phase2/notes/u1.md#1-설정), [5절 원인](../../phase2/notes/u1.md#5-원인-무엇이-r를-정하나), [6절 ECMP](../../phase2/notes/u1.md#6-ecmp-phase-3용)

방향 게이트가 두 패널 모두 FAIL이다. x=0.3에서 fat-tree 띠는 RNG보다 8.5–15배 넓지만 평균은 RNG보다 낮다(matchings 1.060 대 1.067, clique/hubs 1.064 대 1.112). RNG matchings는 슬라이드와 0.009 안에서 맞는다 [측정]. LP 기준 fat-tree의 r는 가장 나쁜 pod에 남은 aggregation–spine uplink가 정한다. 상태 164개 모두에서 그렇다 [측정]. pod 하나가 uplink 512개를 묶어서 무작위 장애가 고르게 퍼진다. 슬라이드의 fat-tree는 병목 묶음이 약 130–200개인 구조로 보인다 [추론]. pod 크기 민감도는 P2-U1b가 잰다.

![P2-U1 랜덤 링크 장애와 발표 슬라이드](../../phase2/figures/p2u1-link-failures.svg)

<!-- generated:start -->

## 설정

`experiments/p2u1-link-failures.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p2u1-link-failures` |
| `kind` | `link_failures` |
| `seeds` | `[1]` |
| `workers` | `8` |
| `trials` | `5` |
| `fractions` | `[0, 0.01, 0.02, 0.05, 0.1, 0.15, 0.2, 0.25, 0.3]` |
| `lp.solver` | `pdlp` |
| `lp.tolerance` | `1e-05` |
| `lp.threads` | `1` |
| `panels.clique_hubs.pattern` | `clique` |
| `panels.clique_hubs.f` | `1.0` |
| `panels.clique_hubs.fat_tree.fat_tree.ports` | `64` |
| `panels.clique_hubs.fat_tree.fat_tree.oversub` | `3` |
| `panels.clique_hubs.fat_tree.fat_tree.pods` | `16` |
| `panels.clique_hubs.fat_tree.fat_tree.tors_per_pod` | `24` |
| `panels.clique_hubs.rng.rng.n` | `384` |
| `panels.clique_hubs.rng.rng.d` | `32` |
| `panels.clique_hubs.rng.rng.p` | `10` |
| `panels.clique_hubs.rng.rng.h` | `2` |
| `panels.clique_hubs.rng.rng.graph` | `random_regular` |
| `panels.matchings.pattern` | `matchings` |
| `panels.matchings.f` | `1.0` |
| `panels.matchings.fat_tree.fat_tree.ports` | `128` |
| `panels.matchings.fat_tree.fat_tree.oversub` | `3` |
| `panels.matchings.fat_tree.fat_tree.pods` | `40` |
| `panels.matchings.fat_tree.fat_tree.tors_per_pod` | `24` |
| `panels.matchings.rng.rng.n` | `960` |
| `panels.matchings.rng.rng.d` | `64` |
| `panels.matchings.rng.rng.p` | `13` |
| `panels.matchings.rng.rng.h` | `2` |
| `panels.matchings.rng.rng.graph` | `random_regular` |
| `figure` | `phase2/figures/p2u1-link-failures.svg` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p2u1-link-failures.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p2u1.py`](../../scripts/gate_units/p2u1.py), [`scripts/gate_units/p2u1b.py`](../../scripts/gate_units/p2u1b.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261207T202621Z-b36a6a5` |
| commit | `b36a6a5` |
| 시작 (UTC) | 2026-12-07T20:26:21+00:00 |
| 걸린 시간 | 4시간 13분 (15219.125 s) |
| seed | `[1]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p2u1-link-failures/20261207T202621Z-b36a6a5/result.json`](../../results/p2u1-link-failures/20261207T202621Z-b36a6a5/result.json), [`run.log`](../../results/p2u1-link-failures/20261207T202621Z-b36a6a5/run.log) |

<!-- generated:end -->
