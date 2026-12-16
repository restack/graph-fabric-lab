# RNG: random regular 그래프

모든 ToR이 무작위로 고른 다른 ToR d개와 링크 하나씩으로 이어진 단순 d-정규 그래프다. Phase 1의 기본 그래프다. 실험 설정에 `graph:` 키가 없으면 이 생성기가 쓰인다.

- 코드: [`src/rnglab/topology.py`](../../src/rnglab/topology.py)의 `random_regular`, AI 설계 탐색은 [`nonblocking_search.py`](../../src/rnglab/experiments/nonblocking_search.py)와 [`aifabric.py`](../../src/rnglab/aifabric.py), rail별 크기 비교는 [`tier_crossover.py`](../../src/rnglab/experiments/tier_crossover.py), 이름표는 [`src/rnglab/graphs.py`](../../src/rnglab/graphs.py)
- 라우팅: [Spraypoint](../routing/spraypoint.md), 비교군으로 [ECMP 최단 경로](../routing/shortest-path.md). Phase 3 비용 비교 상대는 [all-rail tree와 per-rail Clos](rail-fat-tree.md)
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
| Phase 3 1:1 (AI) | 64–1024 | 48–120 | 64, 128 | Spraypoint p = p_min, d, h = 2 | P3-U0 (`experiments/p3u0-designs.yaml`). GPU 1K, 4K, 16K, ToR마다 NIC 8–32개. 아래 "AI 패브릭 설계" |

Figure 13의 두 설계는 §7.4 설계 절차(`model.design`)가 고른 값이다. n = 192, d = 16은 32포트에서 fat-tree 스위치 수가 정수가 되는 유일한 서버 수 3072에서 나오고, n = 960, d = 64, p = 13은 61,440 서버와 128포트에서 나온다 [측정, `phase1/notes/u6.md` 1절, `phase1/notes/u6b.md` 1절].

## AI 패브릭 설계 (Phase 3)

P3-U0은 `aifabric.rng(gpus, ports, nics, *, placement, seed)`로 GPU 수에 맞는 RNG 후보를 짓는다. ToR은 포트 P를 NIC `nics`개와 메시 링크 d = P − nics로 나누고(d ≥ nics), ToR n = G / nics개를 random d-정규 그래프로 잇는다. NIC 배치는 [`Attachment`](rail-fat-tree.md#attachment와-스위치-수요)로 정한다. `per_rack`은 서버의 NIC 8개를 한 ToR에, `rail`은 ToR 8개 그룹에서 서버마다 NIC i를 ToR i에 붙인다. 그래프는 seed로만 정해지므로 두 배치가 같은 그래프를 쓴다.

- **크기 고르기**: `aifabric.rng_sizes`가 서버를 쪼개지 않고(nics가 8의 배수이고 G를 나눔) 단순 그래프가 되는(d ≤ n − 1, n·d 짝수, n이 8의 배수) nics를 모두 내고, 각각 Model 7.3의 종단 비율 (nics/d)·ratio(n, d, p, h)가 1 이하인 p를 붙인다. `rng_size`는 그런 p가 있는 가장 적은 ToR을 고른다. §7.4 절차(`model.design`)를 서버 단위와 단순 그래프로 제한한 것이다. `model.design`은 64포트 GPU 1,024개에서 n = 32, d = 32를 고르는데 그런 단순 그래프는 없다 [측정].
- **p와 h**: h = 2(논문 기본값)이고 p는 Model 7.3이 허용하는 가장 작은 p(`p_min`)와 p = d 둘 다 LP로 푼다. 각 표본 스위치 순열에서 LP r ≤ 1인지 확인한다 [측정, `phase3/notes/u0.md` 3–4절].
- **조밀한 그래프**: d > (n − 1)/2면 networkx의 짝짓기가 멈춘다(n = 128, d = 120에서 2분 넘게 끝나지 않음). 그래서 random (n − 1 − d)-정규 그래프의 여그래프를 쓴다. 여그래프는 균등 분포를 균등 분포로 옮긴다 [측정, 추론]. `meta["graph"]["generator"]`에 남는다.
- **조밀하면 p가 무의미하다.** WP0이 d개이고 남은 노드가 n − 1 − d개뿐이라 p = 1에서도 WP1이 나머지를 모두 덮는다. 포인팅 후보는 p와 무관하므로 p_min과 p = d가 같은 테이블을 만든다(64포트 GPU 1K, 128포트 4K에서 LP r가 같다) [측정, `experiments/p3u0-designs.yaml`].

| 포트 | GPU | nics | n | d | p_min | 메시 링크 | 쓰인 곳 |
|---|---|---|---|---|---|---|---|
| 64 | 1,024 | 16 | 64 | 48 | 1 | 1,536 | P3-U0 |
| 64 | 4,096 | 16 | 256 | 48 | 4 | 6,144 | P3-U0 |
| 64 | 16,384 | 16 | 1,024 | 48 | 20 | 24,576 | P3-U0 |
| 128 | 1,024 | 8 | 128 | 120 | 1 | 7,680 | P3-U0. 단순 그래프가 되는 유일한 크기 |
| 128 | 4,096 | 32 | 128 | 96 | 1 | 6,144 | P3-U0 |
| 128 | 16,384 | 32 | 512 | 96 | 4 | 24,576 | P3-U0 |

스위치 순열 LP r는 64포트 16K에서만 1을 넘는다(1.003–1.009, seed 3개). 나머지는 0.14–0.92다. r는 (nics/d) × 평균 Spraypoint 경로 길이를 1–3% 아래에서 따른다. 스프레이 첫 홉 때문에 n ≫ d에서 경로가 3홉에 가까워지므로 1:1에는 d ≥ 약 3·nics가 필요하다 [측정, 추론, `phase3/notes/u0.md` 3절].

### P3-U1 탐색과 패킷 실험의 설계

P3-U1은 NIC 수가 조금씩 다른 ToR도 후보에 넣었다. 서버 S대를 rail로 붙일 때 ToR n개를 8개씩 묶고, 그룹 k에 서버 s_k대를 배정한다. s_k는 8S/n을 내림하거나 올린 값이다. 그룹 안의 각 ToR은 자기 rail의 NIC s_k개를 받는다. 가장 많이 붙은 ToR의 NIC 수를 c_max라 하면 초기 d는 min(P − c_max, n − 1)이다. `aifabric.regular`로 **전체 ToR을 잇는 d-정규 그래프 하나**를 만든다. 부하가 작은 ToR은 남는 포트를 비운다. 무작위 순열 LP를 통과한 크기에서는 d를 더 줄일 수 있는지도 검사했다 [측정, `phase3/notes/u1.md` 2–4절].

| 실험·배치 | GPU | 포트 P | ToR n | NIC/ToR | d | p, h | 근거 |
|---|---:|---:|---:|---:|---:|---|---|
| P3-U1 rail, U5·U6 패킷 | 4,096 | 64 | 232 | 17–18 | 46 | 46, 4 (U6은 4, 4) | [측정, `phase3/notes/u1.md` 4절, `phase3/notes/u6.md` 2절] |
| P3-U1 rail | 16,384 | 64 | 1,016 | 16–17 | 47 | 47, 4 | [측정, `phase3/notes/u1.md` 4절] |
| P3-U1 rail | 16,384 | 128 | 464 | 35–36 | 92 | 92, 4 | [측정, `phase3/notes/u1.md` 4절] |
| P3-U4 sparse, per_rack | 1,024 | 32 | 128 | 8 | 24 | 4, 2 | [측정, `phase3/notes/u4.md` 2절] |

표의 232대 설계로 [다른 작업 배치의 가중치 재사용](../experiments/p3u15-placement-transfer.md)과 [현재 배치의 가중치 반올림](../experiments/p3u16-weight-precision.md)을 비교했다. 128대 설계에서는 [GPU 랙에 전용 경로를 예약](../experiments/p3u14-gpu-slice.md)했다. [후속 실험](../experiments/p3u18-unrestricted-flow.md)은 이 중 GPU 랙 16개에 대해 배경 트래픽의 경로 제약을 풀었다 [측정].

P3-U7은 64포트 GPU 4,096개에서 더 작은 후보 216·224 ToR도 확인했다. h = 4에서 p = 1–45 중 어느 값도 탐색용 순열 LP를 통과하지 못했다. 224 ToR에서 h = 8로 늘린 탐침도 실패했다 [측정, `phase3/notes/u7.md` 6절].

표의 P3-U1 설계들은 탐색에 쓰지 않은 무작위 순열에서도 통과했지만, 공통 이웃이 적은 쌍을 고르면 더 많은 트래픽이 먼 길로 돌아간다. 이 순열에서 필요한 링크 용량만 세어도 232·1,016·464 ToR은 부족하다. 같은 순서로 ToR을 늘려 세 그래프 seed 모두에서 하한 r_count ≤ 1을 처음 만족한 크기는 **248·1,024·488**이다. 이는 필요조건이며 이 크기에서 최악 순열의 LP가 통과하는지는 측정하지 않았다 [측정, `phase3/notes/u7.md` 3–6절].

### all-rail RNG와 per-rail RNG

논문의 **all-rail RNG**는 모든 rail이 하나의 그래프를 공유해 다른 rail에도 도달한다. **per-rail RNG**는 각 rail을 별도 정규 그래프로 만들어 [per-rail Clos](rail-fat-tree.md)와 같은 rail 안 수요만 나른다. NIC를 rail별로 꽂았다는 사실만으로 그래프까지 나뉘지는 않는다 [이 저장소 논문 §5] [측정, `phase3/notes/u8.md` 2절].

GPU E개를 rail 배치로 붙인 RNG와 GPU 8E개짜리 per-rail RNG의 **한 rail은 같은 LP**다. 같은 ToR 후보에서는 NIC 부하, 부하가 같은 ToR들의 묶음, 그 안의 순열이 일치한다. 따라서 64포트 GPU 4,096개의 232-ToR LP는 GPU 32,768개의 per-rail 설계에도 쓰인다. 전체 스위치 수는 8 × 232 = 1,856개다. 같은 크기에서 all-rail RNG로 풀어 통과한 설계는 2,176개, per-rail Clos는 2,560개다 [측정, `phase3/notes/u8.md` 2·5–6절].

### 레일별 설계와 전체 레일 설계의 검증 범위

| 전체 GPU | 그래프 하나가 연결하는 NIC | 그래프 하나의 ToR n, 차수 d | Spraypoint p, h | 확인한 것 |
|---:|---:|---:|---:|---|
| 20,480 | 2,560 | 147, 46 | 3, 4 | [레일 하나의 패킷 시간](../experiments/p3u11-packets-20480.md) |
| 81,920 | 10,240 | 291, 92 | 3, 4 | [레일 하나의 패킷 시간](../experiments/p3u11-packets-81920.md) |
| 131,072 | 131,072 | 4,176, 96 | 96, 4 | [무작위 표본 LP](../experiments/p3u8-resume-131072.md)와 [적대적 순열](../experiments/p3u12-adversarial-131072.md) |

앞의 두 행은 독립 그래프 8개로 구성한다. 총 스위치 수는 n의 8배다. [P3-U17](../../phase3/notes/u17.md)은 이 두 행의 RNG 기록을 그대로 쓰고 [레일별 Clos](rail-fat-tree.md)에 REPS를 적용했다. 세 번째 행은 그래프 하나에 모든 레일을 연결한다. 128포트 중 96개를 그래프에 쓰고 ToR 1,616대에는 NIC 32개씩, 나머지 2,560대에는 31개씩 붙인다. 이상적인 레일별 Clos 5,120대보다 944대(18.44%) 적다 [측정, [P3-U8 §11](../../phase3/notes/u8.md), NIC 배치는 [P3-U12 설정](../experiments/p3u12-adversarial-131072.md)의 `expect`].

131,072 GPU의 첫 후보 4,048대는 선별 검사에서 탈락했다. 다음 후보 4,176대에서는 중복을 뺀 LP 7개가 최적해를 냈고, 확인 순열 6개의 최대 r_feasible은 0.964598이었다. 같은 그래프와 라우팅을 쓴 [P3-U12](../../phase3/notes/u12.md)에서 적대적 순열 9개 중 7개가 통과했고 2개는 최적성을 확인하지 못했다. 따라서 이 설계가 모든 순열을 수용하는지는 미결이다 [측정].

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
- [P3-U1 크기 탐색](../../phase3/notes/u1.md), [P3-U4 sparse 설계](../../phase3/notes/u4.md), [P3-U7 순열과 하한](../../phase3/notes/u7.md), [P3-U8 교차점](../../phase3/notes/u8.md)
- [논문 §5 비용 비교](../../paper/sections/05-cost.tex), [설계 수치의 근거](../../paper/CLAIMS.md)
