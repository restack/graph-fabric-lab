# p2u0-reduced-design

- 논문 대상: Figure 13 clique·hubs의 축소 규모 후보. Phase 2 U1이 쓸 설계를 고른다 [논문 §9.3, p.11]
- 토폴로지와 라우팅: [fat-tree](../topologies/fat-tree.md)와 [ECMP 최단 경로](../routing/shortest-path.md) 대 [random regular](../topologies/rng-random-regular.md)와 [Spraypoint](../routing/spraypoint.md). 후보 A, B, C마다 한 쌍이다
- 트래픽: f=1 clique, 행렬 하나. hubs(1)은 같은 행렬이다
- 솔버: LP, HiGHS PDLP, KKT 1e-5, 스레드 1, 6개 동시 실행
- 게이트: [`scripts/gate_units/p2u0.py`](../../scripts/gate_units/p2u0.py). 모든 LP가 Optimal이고 1시간 안, `verify` 통과
- 보고와 노트: [Phase 2 계획 3절 규모](../../phase2/PLAN.md#3-규모), [P2-U0 노트 3절 축소 설계](../../phase2/notes/u0.md#3-u1에-줄-축소-설계clique-hubs)

n=960의 RNG clique(1) LP는 열이 약 5,900만 개라 풀 수 없다. 세 후보 모두 24-ToR pod, 3:1, Phase 1보다 많은 pod를 쓰고, RNG는 같은 ToR에 Model 7.3 r ≤ 3인 가장 작은 p를 쓴다. 노트는 C(64포트, pod 16개, ToR 384)를 권한다. fat-tree f=1 clique r가 2.82로 논문 2.92에 가장 가깝고 LP가 1.5분 안이다 [측정].

<!-- generated:start -->

## 설정

`experiments/p2u0-reduced-design.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p2u0-reduced-design` |
| `kind` | `fabric_lp` |
| `seeds` | `[1]` |
| `workers` | `6` |
| `lp.solver` | `pdlp` |
| `lp.tolerance` | `1e-05` |
| `lp.threads` | `1` |
| `fabrics.A-ft.fat_tree.ports` | `32` |
| `fabrics.A-ft.fat_tree.oversub` | `3` |
| `fabrics.A-ft.fat_tree.pods` | `12` |
| `fabrics.A-ft.fat_tree.tors_per_pod` | `24` |
| `fabrics.A-rng.rng.n` | `288` |
| `fabrics.A-rng.rng.d` | `16` |
| `fabrics.A-rng.rng.p` | `16` |
| `fabrics.A-rng.rng.h` | `2` |
| `fabrics.A-rng.rng.graph` | `random_regular` |
| `fabrics.B-ft.fat_tree.ports` | `64` |
| `fabrics.B-ft.fat_tree.oversub` | `3` |
| `fabrics.B-ft.fat_tree.pods` | `12` |
| `fabrics.B-ft.fat_tree.tors_per_pod` | `24` |
| `fabrics.B-rng.rng.n` | `288` |
| `fabrics.B-rng.rng.d` | `32` |
| `fabrics.B-rng.rng.p` | `6` |
| `fabrics.B-rng.rng.h` | `2` |
| `fabrics.B-rng.rng.graph` | `random_regular` |
| `fabrics.C-ft.fat_tree.ports` | `64` |
| `fabrics.C-ft.fat_tree.oversub` | `3` |
| `fabrics.C-ft.fat_tree.pods` | `16` |
| `fabrics.C-ft.fat_tree.tors_per_pod` | `24` |
| `fabrics.C-rng.rng.n` | `384` |
| `fabrics.C-rng.rng.d` | `32` |
| `fabrics.C-rng.rng.p` | `10` |
| `fabrics.C-rng.rng.h` | `2` |
| `fabrics.C-rng.rng.graph` | `random_regular` |
| `runs` | 아래 `runs` 표, 6행 |

`runs`:

| # | `fabric` | `pattern` | `f` | `matrices` |
| --- | --- | --- | --- | --- |
| 0 | `A-ft` | `clique` | `[1.0]` | `1` |
| 1 | `A-rng` | `clique` | `[1.0]` | `1` |
| 2 | `B-ft` | `clique` | `[1.0]` | `1` |
| 3 | `B-rng` | `clique` | `[1.0]` | `1` |
| 4 | `C-ft` | `clique` | `[1.0]` | `1` |
| 5 | `C-rng` | `clique` | `[1.0]` | `1` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p2u0-reduced-design.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p2u0.py`](../../scripts/gate_units/p2u0.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261207T193725Z-31cd53b` |
| commit | `31cd53b` (dirty) |
| 시작 (UTC) | 2026-12-07T19:37:25+00:00 |
| 걸린 시간 | 1분 36초 (96.413 s) |
| seed | `[1]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p2u0-reduced-design/20261207T193725Z-31cd53b/result.json`](../../results/p2u0-reduced-design/20261207T193725Z-31cd53b/result.json), [`run.log`](../../results/p2u0-reduced-design/20261207T193725Z-31cd53b/run.log) |

<!-- generated:end -->
