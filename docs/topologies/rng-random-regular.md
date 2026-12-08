# RNG: random regular 그래프

모든 ToR이 무작위로 고른 다른 ToR d개와 링크 하나씩으로 이어진 단순 d-정규 그래프다. Phase 1의 기본 그래프다. 실험 설정에 `graph:` 키가 없으면 이 생성기가 쓰인다.

- 코드: [`src/rnglab/topology.py`](../../src/rnglab/topology.py)의 `random_regular`, 이름표는 [`src/rnglab/graphs.py`](../../src/rnglab/graphs.py)
- 라우팅: [Spraypoint](../routing/spraypoint.md), 비교군으로 [ECMP 최단 경로](../routing/shortest-path.md)
- 같은 자리의 다른 생성기: [configuration model](rng-configuration-model.md), [ShuffleBox](rng-shufflebox.md). 목록은 [README](README.md)
- 코드 동작을 설명하는 문장의 근거는 위에 링크한 소스 파일이다. 논문, 측정, 추론에는 태그를 단다.

![ToR 10개짜리 random 3-정규 그래프와 ToR 하나의 포트 구성](figures/rng-random-regular.svg)

## 구조

- 노드는 모두 ToR이다. RNG 라우터는 서로 연결되고 서버 같은 외부 장치에도 연결된다. 패브릭 쪽 포트는 breakout lane으로 쪼개고 lane 하나가 uplink 하나다 [논문 §4, p.3].
- 이 저장소는 ToR 포트 P개를 메시 링크 d개와 서버 포트 P − d개로 나눈다. §7.4 설계 절차(`model.design`)의 가정이다. 메시 링크는 무작위로 고른 서로 다른 ToR d개에 하나씩 간다.
- 논문의 분석은 그래프를 진짜 랜덤 그래프로 가정한다 [논문 §7, p.7]. 부록 D는 그 그래프를 차수 d의 configuration model로 모델링한다 [논문 부록 D, p.19]. random regular 그래프는 그 모델에서 단순 그래프만 남긴 분포다 [추론].
- 그래프는 단순하다. 병렬 링크와 자기 루프가 없고 모든 arc의 `arc_capacity`가 1이다. 그래서 `link_degree`와 `degree`가 모든 노드에서 d로 같다.
- 모든 노드가 endpoint이고 `capacity`는 `from_edges` 기본값인 링크 수, 곧 d다. ToR 하나가 서버 쪽에서 링크 d개 분량을 보낸다는 뜻이고, 그래서 ToR 비율 (P − d)/d가 1이면 서버 포트도 d개다.

## 코드가 만드는 법

| 항목 | 값 |
|---|---|
| 함수 | `topology.random_regular(n, d, seed)`, 또는 `graphs.make("random_regular", n, d, seed)` |
| 내부 | `networkx.random_regular_graph(d, n, seed=seed)`의 간선을 `from_edges`에 넘긴다 |
| 인자 | n, d, seed. 기본값이 없다. 실험 설정의 `seeds` 목록이 그래프 seed다 |
| `meta` | `{"generator": "networkx.random_regular_graph", "n", "d", "seed"}` |
| 검증 | `topology.is_simple`, `distance_profile`(지름, 평균 거리, 홉 히스토그램), `spectral_gap`(λ, 2√(d̄−1)) |

networkx 생성기는 d = O(n^(1/3 − ε))에서만 점근적으로 균등하다. n = 1000, d = 64는 그 범위 밖이라, 균등 표본이라는 보장이 없다 [추론, `phase0/ext-spraypoint-flow-bypass.md` 7절]. 측정한 그래프 통계는 아래 표처럼 모델과 맞는다.

## 실험에 쓰인 설계

| 이름 | n | d | ToR 포트 | 라우팅 | 쓰인 곳 |
|---|---|---|---|---|---|
| XS, S, S2, M, L | 64, 128, 256, 512, 1000 | 8, 16, 16, 32, 64 | | 없음 | U1 그래프 검증, seed 1–5 (`experiments/u1-topology.yaml`) |
| L | 1000 | 64 | 128 | Spraypoint p = 1, 2, 4, 16 | U2 경로 길이(Figure 7), U3 min cut(Figure 12, F.3), U4 LP, U8 Figure 11 기본점 |
| L, ECMP | 1000 | 64 | | ECMP 최단 경로 | P2-U0 Figure 12 비교군 (`experiments/p2u0-figure12-ecmp.yaml`) |
| Figure 11 훑기 | 500–4000 | 20–96 | | Spraypoint p = 1–32, h = 1–16 | U8 (`experiments/u8-figure11-lp.yaml`) |
| S2 | 256 | 16 | | Spraypoint p = 4, h = 2 | U2, U3 교차 확인, U4. 외부 구현과 대조 |
| S | 128 | 16 | | Spraypoint p = 4 | U2 플래그 차이 |
| sparse | 1000 | 8 | | Spraypoint p = 2 (ℓ = 3) | U2. S2·S3 플래그가 실제로 갈리는 경우 |
| regime | 8192 | 64 | | Spraypoint p = 4–32 | U3 참고값, 목적지 50개 |
| table size | 10000 | 64 | | Spraypoint p = 4, h = 2 | U3 라우터당 엔트리 수 |
| Figure 13 축소 | 192 | 16 | 32 | Spraypoint p = 10, h = 2 | U6 (`experiments/u6-figure13.yaml`). 서버 3072 |
| Figure 13 논문 규모 | 960 | 64 | 128 | Spraypoint p = 13, 64, h = 2 | U6b matchings (`experiments/u6b-matchings-paper.yaml`). 서버 61,440 |
| 축소 설계 A, B, C | 288, 288, 384 | 16, 32, 32 | 32, 64, 64 | p = 16, 6, 10 | P2-U0 후보 (`experiments/p2u0-reduced-design.yaml`). C가 P2-U1 clique·hubs 설계로 정해졌다 (`decisions.tsv` 2026-12-07T19:46) |
| d = 16 탐침 | 100–450 | 16 | | Spraypoint p = 4, h = 2 | P2-U3 Figure 16 평탄 구간 확인 |

Figure 13의 두 설계는 §7.4 설계 절차(`model.design`)가 고른 값이다. n = 192, d = 16은 32포트에서 fat-tree 스위치 수가 정수가 되는 유일한 서버 수 3072에서 나오고, n = 960, d = 64, p = 13은 61,440 서버와 128포트에서 나온다 [측정, `phase1/notes/u6.md` 1절, `phase1/notes/u6b.md` 1절].

## 측정한 성질

L(n = 1000, d = 64), seed 3개의 평균 [최소, 최대]다 [측정, `phase1/notes/u7.md` 5.2절].

| 지표 | 값 |
|---|---|
| 지름 | 3 [3, 3] |
| 평균 거리 | 1.948 [1.948, 1.949] |
| 스펙트럴 갭 | 48.62 [48.49, 48.71] |
| λ / 2√(d − 1) | 0.969 [0.963, 0.977] |
| Spraypoint p = 4 레벨 WP0/WP1/IR/OR | 64 / 256 / 679 / 0 |
| Spraypoint p = 4 경로 1/2/3/4홉 | 0.10 / 6.31 / 25.63 / 67.97% |

U1 게이트는 L에서 1·2·3홉 쌍 비율이 외부 구현의 6.4 / 92.3 / 1.2%와 1%p 안인지 본다 [측정, `experiments/u1-topology.yaml`].

## 알려진 주의점

- **Figure 7 p = 16에서 3홉 이내 비율이 높다.** 0.938로 논문 0.925보다 0.013 높다. 이 값은 (|WP0| + |WP1|)/(n − 1)이라 서로 다른 이웃 수가 정한다. 평균 차수가 약 62인 그래프(configuration model, ShuffleBox)는 0.925를 낸다 [측정, `phase1/README.md` "남은 차이"]. 논문의 시뮬레이션 그래프가 random regular가 아니었을 수 있다 [추론].
- **Figure 12와 LP는 이 그래프 쪽에 가깝다.** Spraypoint min cut 중앙값이 59(논문 58.6)이고 configuration model은 57이다 [측정, `phase1/README.md` 재현 표]. 그래서 Phase 1은 이 그래프를 기본으로 두고 나머지 둘을 민감도 실험으로 썼다.
- **ToR 용량은 장애 뒤에도 d다.** `failures.fail`은 살아 있는 ToR의 `capacity`를 줄이지 않는다. 링크를 잃은 ToR은 남은 링크로 같은 수요를 보낸다 (`src/rnglab/failures.py`).

## 지원하는 장애 단위

| 단위 | 호출 | 쓰인 곳 |
|---|---|---|
| 랜덤 링크 | `failures.physical_links(topo)`에서 비복원 추출해 `failures.fail(topo, links=...)` | P2-U0 프로브: n = 256, 1000에서 링크 10·30·50%, 재구성한 Spraypoint와 최단 경로 라우팅이 모두 `verify` 통과, 도달할 수 없는 쌍 0 [측정, `phase2/notes/u0.md` 4절] |
| ToR | `failures.fail(topo, nodes=...)`. 노드는 번호를 유지하고 링크 0, endpoint 아님, capacity 0이 된다 | |

물리 단위(ShuffleBox, 패널, 방)는 이 그래프에 없다. 그런 장애는 [ShuffleBox](rng-shufflebox.md) 그래프에서만 정의된다.

## 관련 기록

- `phase1/PLAN.md` 1절(데이터 구조), `phase1/notes/u3.md`(min cut, 엔트리 수), `phase1/notes/u6.md`, `phase1/notes/u6b.md`(Figure 13 설계)
- `phase2/notes/u0.md`(arc 용량, 장애 함수, ECMP 비교군)
