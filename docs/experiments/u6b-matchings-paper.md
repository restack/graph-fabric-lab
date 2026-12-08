# u6b-matchings-paper

- 논문 대상: Figure 13 matchings, 논문 규모. 서버 61,440, ToR 960이다 [논문 §9.3 p.11, Figure 13 p.12]
- 토폴로지와 라우팅: [random regular](../topologies/rng-random-regular.md)(n=960, d=64)와 [Spraypoint](../routing/spraypoint.md)(p=13과 64, h=2) 대 [fat-tree](../topologies/fat-tree.md)(128포트, 24-ToR pod 40개가 본선, 96-ToR pod 10개가 민감도 선). fat-tree는 [up-down ECMP 최단 경로](../routing/shortest-path.md)의 pod 컷 하한(`fattree.pod_cut_bound`)으로 닫힌 형태로 푼다
- 트래픽: matchings, f 15점(p=64는 7점), (그래프 seed, f)마다 행렬 5개. traffic seed는 `u6-figure13`과 같은 규칙이다
- 솔버: RNG는 LP(HiGHS PDLP, KKT 1e-5)와 ECMP. fat-tree는 `pod_cut_bound`
- 게이트: [`scripts/gate_units/u6b.py`](../../scripts/gate_units/u6b.py). 컷 하한 = LP 테스트, 방향(f ≤ 0.2에서 fat-tree 우세, f ≥ 0.6에서 RNG 우세), 교차 f가 0.39 ±0.05, 본선 두 곡선이 판독값 ±0.15
- 보고와 노트: [U6b 노트 1절 설정](../../phase1/notes/u6b.md#1-설정), [2절 게이트](../../phase1/notes/u6b.md#2-게이트), [Phase 1 보고, 재현 표](../../phase1/README.md#재현-표)

게이트 4개가 모두 PASS다. 교차는 f = 0.343이고 논문 판독은 약 0.39다 [측정]. 기준과 24-ToR pod는 진단 실행의 교차 약 0.37을 본 뒤에 정했다. 96-ToR pod면 RNG가 한 번도 이기지 못한다 [측정]. RNG의 ECMP r는 LP의 6.7–12.1배다 [측정].

![Figure 13 matchings 논문 규모](../../phase1/figures/u6b-matchings-paper.svg)

<!-- generated:start -->

## 설정

`experiments/u6b-matchings-paper.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `u6b-matchings-paper` |
| `kind` | `matchings_paper` |
| `seeds` | `[1, 2, 3]` |
| `matrices` | `5` |
| `workers` | `16` |
| `servers` | `61440` |
| `ports` | `128` |
| `rng.n` | `960` |
| `rng.d` | `64` |
| `rng.p` | `[13, 64]` |
| `rng.h` | `2` |
| `rng.graph` | `random_regular` |
| `rng.f.64` | `[0.05, 0.1, 0.15, 0.2, 0.3, 0.5, 1.0]` |
| `fat_tree.oversub` | `3` |
| `fat_tree.tors_per_pod` | `[24, 96]` |
| `f` | `[0.05, 0.1, 0.15, 0.2, 0.25, 0.3, 0.35, 0.4, 0.45, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0]` |
| `lp.solver` | `pdlp` |
| `lp.tolerance` | `1e-05` |
| `lp.threads` | `1` |
| `figure` | `phase1/figures/u6b-matchings-paper.svg` |

## 다시 돌리기

```bash
uv run rnglab run experiments/u6b-matchings-paper.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/u6b.py`](../../scripts/gate_units/u6b.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261207T151930Z-52ba2d1` |
| commit | `52ba2d1` |
| 시작 (UTC) | 2026-12-07T15:19:30+00:00 |
| 걸린 시간 | 1시간 19분 (4789.582 s) |
| seed | `[1, 2, 3]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/u6b-matchings-paper/20261207T151930Z-52ba2d1/result.json`](../../results/u6b-matchings-paper/20261207T151930Z-52ba2d1/result.json), [`run.log`](../../results/u6b-matchings-paper/20261207T151930Z-52ba2d1/run.log) |

<!-- generated:end -->
