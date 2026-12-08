# p3u1-ai-search

- 논문 대상: RQ3과 H2. 1:1에서 RNG가 같은 GPU 수의 rail-optimized fat tree보다 스위치·링크를 얼마나 아끼는가, 그 절감이 3:1의 45%보다 작은가 [브리프 1절 RQ3, 3절 H2]
- 토폴로지와 라우팅: [rail-optimized fat-tree](../topologies/rail-fat-tree.md)(P3-U0 그대로) 대 [random regular](../topologies/rng-random-regular.md)와 [Spraypoint](../routing/spraypoint.md). GPU 1K, 4K, 16K × 64·128포트, 서버당 GPU 8개, 400G NIC 하나가 400G 포트 하나. NIC 배치는 `per_rack`과 `rail` 둘 다
- 트래픽: 스위치 순열. 부하가 같은 ToR끼리 derangement를 돌려 모든 ToR이 NIC 용량 전부를 다른 ToR 하나로 보내고 같은 양을 받는다. 부하가 고르면 P3-U0의 `collectives.switch_permutation`과 같은 행렬이다. 그래프 seed 3개 × 순열 2개
- 솔버: LP, HiGHS PDLP, KKT 1e-5, 스레드 1, 4개 동시 실행(같은 시각의 `p3u1-figure14-lp`와 합쳐 8개). 한 건 1시간 제한. ECMP r도 낸다
- 게이트: [`scripts/gate_units/p3u1.py`](../../scripts/gate_units/p3u1.py). 모든 LP Optimal과 1시간 안, 답은 6개 LP 모두 r ≤ 1 + 1e-4, 바로 아래 후보는 LP r > 1이거나 용량 한계로 제외, P3-U0 트리 수와 LP r 재현, H2 규칙
- 보고와 노트: [Phase 3 계획 3절](../../phase3/PLAN.md#3-단위와-통과-기준), [P3-U1 노트](../../phase3/notes/u1.md), 사전 등록한 H2 규칙은 `.audit/p3u1.tsv`

같은 GPU 수에서 LP로 1:1인 가장 작은 RNG를 찾는다. 후보는 ToR 수 n이다. 서버를 ToR에 가능한 한 고르게 나눈다(`per_rack`은 ToR마다 서버 m 또는 m + 1대, `rail`은 스위치 8개 묶음마다 서버 s 또는 s + 1대). 모든 ToR은 d = min(P − 가장 큰 NIC 수, n − 1)개의 메시 링크를 갖는 random d-regular 그래프 하나에 붙는다. NIC이 적은 ToR은 남는 포트를 쓰지 않는다. Spraypoint는 h ∈ {2, 4}와 h = 2만 두 묶음으로, p는 Model 7.3이 1:1이라고 하는 가장 작은 p와 p = d 둘 다 푼다.

탐색은 후보마다 LP를 다 풀지 않는다. 용량 한계(2E − n > n·d면 어떤 라우팅으로도 r > 1)와 Model 7.3 > 1.1로 걸러낸 뒤, 모델이 1이라고 보는 n에서 시작해 지수 탐색과 이분 탐색으로 첫 통과를 찾는다. 각 후보는 첫 그래프와 첫 순열에서 모든 라우팅을 풀어 거르고, 통과한 n은 6개 LP 전부로 확인한다. 찾은 n에서 d를 줄여 링크가 가장 적은 설계도 찾는다. 자세한 규칙은 [`nonblocking_search.py`](../../src/rnglab/experiments/nonblocking_search.py) 머리말이다.

3계층 rail fat tree 크기(GPU 4K·16K × 64포트, 16K × 128포트)에서 가장 작은 1:1 RNG는 스위치를 19.4–27.5%, 링크를 16.3–23.3% 아낀다. 2계층 크기(GPU 1K, 4K × 128포트)에서는 스위치를 7.3–100% 더 쓴다. 가장 큰 절감 27.5%가 45% 아래라 사전 등록한 규칙으로 H2가 성립한다. 답의 ECMP r는 3계층 크기에서 3.2–9.7이라 이 1:1은 LP 분할에서만 성립한다 [측정]. 표와 원인은 [P3-U1 노트](../../phase3/notes/u1.md) 4·6절이다.

![가장 작은 1:1 RNG의 스위치 수를 rail fat tree로 나눈 값](../../phase3/figures/p3u1-switches.svg)

<!-- generated:start -->

## 설정

`experiments/p3u1-ai-search.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u1-ai-search` |
| `kind` | `nonblocking_search` |
| `seeds` | `[1, 2, 3]` |
| `matrices` | `2` |
| `workers` | `4` |
| `ai.gpus` | `[1024, 4096, 16384]` |
| `ai.ports` | `[64, 128]` |
| `ai.placements` | `[per_rack, rail]` |
| `routing.spraypoint.h_sets` | `[[2, 4], [2]]` |
| `prune_model_above` | `1.1` |
| `search_cap` | `4` |
| `pass_tolerance` | `0.0001` |
| `lp.solver` | `pdlp` |
| `lp.tolerance` | `1e-05` |
| `lp.threads` | `1` |
| `lp.time_limit` | `3600` |
| `figure` | `phase3/figures/p3u1-switches.svg` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u1-ai-search.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p3u1.py`](../../scripts/gate_units/p3u1.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261208T043159Z-55b1f9e` |
| commit | `55b1f9e` |
| 시작 (UTC) | 2026-12-08T04:31:59+00:00 |
| 걸린 시간 | 2시간 13분 (8032.667 s) |
| seed | `[1, 2, 3]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u1-ai-search/20261208T043159Z-55b1f9e/result.json`](../../results/p3u1-ai-search/20261208T043159Z-55b1f9e/result.json), [`run.log`](../../results/p3u1-ai-search/20261208T043159Z-55b1f9e/run.log) |

<!-- generated:end -->
