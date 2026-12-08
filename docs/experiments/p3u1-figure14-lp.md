# p3u1-figure14-lp

- 논문 대상: Figure 14의 1:1 막대. Phase 1 §7.4 1:1 설계점이 LP로도 1:1인지, 아니면 고친 절감이 얼마인지 [논문 §9.4, Figure 14 p.12] [브리프 3절 H2]
- 토폴로지와 라우팅: Figure 14의 3계층 fat tree(`rnglab.costs.fat_tree`, 1:1에서 5s/P 스위치, 계층 경계마다 링크 s개. [fat-tree](../topologies/fat-tree.md)) 대 [random regular](../topologies/rng-random-regular.md)와 [Spraypoint](../routing/spraypoint.md). 서버 하나가 ToR 포트 하나
- 트래픽: 스위치 순열. 부하가 같은 ToR끼리 derangement, 모든 ToR이 서버 포트 용량 전부를 다른 ToR 하나로 보낸다. 그래프 seed 3개 × 순열 2개
- 솔버: LP, HiGHS PDLP, KKT 1e-5, 스레드 1, 4개 동시 실행(같은 시각의 `p3u1-ai-search`와 합쳐 8개). 한 건 1시간 제한
- 게이트: [`scripts/gate_units/p3u1.py`](../../scripts/gate_units/p3u1.py). §7.4 설계점마다 모든 라우팅을 6개 LP로 풀었는지, 찾은 가장 작은 1:1 RNG의 확인과 그 아래 후보의 제외, H2 규칙
- 보고와 노트: [U5 노트 5절 1:1 설계점](../../phase1/notes/u5.md#5-11-설계점-phase-3-rq3용), [P3-U1 노트](../../phase3/notes/u1.md)

§7.4 설계점(32포트 서버 2,048·4,096·8,192대, 128포트 131,072대)마다 그 설계를 h = 2의 p_min과 p = d, h = 4의 같은 두 규칙으로 그래프 3개 × 순열 2개에서 푼다. 하나라도 6개 LP가 모두 r ≤ 1 + 1e-4면 그 점은 LP로 1:1이다. 그 뒤 같은 탐색(`p3u1-ai-search`와 같은 코드)으로 가장 작은 1:1 RNG를 찾아 고친 절감을 낸다. 8,192대는 n = 1,171, d = 25의 곱이 홀수라 정규 그래프가 없어 n = 1,172를 쓴다. 131,072대는 LP 한 건이 혼자 511초, 다른 단위와 나눠 쓰는 머신에서 20분이 넘어 §7.4 점 확인(h ∈ {2, 4}, 24개 LP)만 하고 탐색은 하지 않는다. 262,144대와 524,288대는 LP 한 건이 1시간 예산에 가깝거나 넘어 넣지 않았다.

<!-- generated:start -->

## 설정

`experiments/p3u1-figure14-lp.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u1-figure14-lp` |
| `kind` | `nonblocking_search` |
| `seeds` | `[1, 2, 3]` |
| `matrices` | `2` |
| `workers` | `4` |
| `figure14` | 아래 `figure14` 표, 2행 |
| `routing.spraypoint.h_sets` | `[[2, 4], [2]]` |
| `prune_model_above` | `1.1` |
| `search_cap` | `2` |
| `pass_tolerance` | `0.0001` |
| `lp.solver` | `pdlp` |
| `lp.tolerance` | `1e-05` |
| `lp.threads` | `1` |
| `lp.time_limit` | `3600` |

`figure14`:

| # | `servers` | `ports` | `check_only` | `h_sets` |
| --- | --- | --- | --- | --- |
| 0 | `[2048, 4096, 8192]` | `32` |  |  |
| 1 | `[131072]` | `128` | `true` | `[[2, 4]]` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u1-figure14-lp.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p3u1.py`](../../scripts/gate_units/p3u1.py).

## 최근 실행

`results/`에 git이 무시하지 않는 실행 기록이 없다.

<!-- generated:end -->
