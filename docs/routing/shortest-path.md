# ECMP 최단 경로 라우팅

모든 endpoint t에 대해, t에 한 홉 더 가까운 이웃 전부를 next hop으로 두는 라우팅이다. 어떤 그래프에도 쓸 수 있다. fat tree에서는 최단 경로가 모두 위로 갔다 내려오므로 up-down 라우팅이 되고, RNG 그래프에서는 Spraypoint의 비교군이다.

- 코드: [`src/rnglab/shortest.py`](../../src/rnglab/shortest.py)의 `build`, 결과 모양은 [`src/rnglab/routing.py`](../../src/rnglab/routing.py)의 `Routing`, 도달성·분할은 [`oversub.py`](../../src/rnglab/oversub.py), 장애 실험은 [`rail_failures.py`](../../src/rnglab/experiments/rail_failures.py), 규칙 검사는 [`src/rnglab/verify.py`](../../src/rnglab/verify.py)
- 쓰는 토폴로지: [fat tree](../topologies/fat-tree.md), [all-rail tree와 per-rail Clos](../topologies/rail-fat-tree.md), 비교군으로 [random regular](../topologies/rng-random-regular.md). RNG의 라우팅은 [Spraypoint](spraypoint.md). 목록은 [토폴로지 README](../topologies/README.md)
- 코드 동작을 설명하는 문장의 근거는 위에 링크한 소스 파일이다. 논문, 측정, 추론에는 태그를 단다.

![(a) 임의 그래프에서 한 홉 가까운 이웃 전부를 next hop으로 두는 DAG, (b) fat tree 장애 뒤 valley 경로](figures/shortest-path.svg)

## 규칙

- `level[t, u]`는 u에서 t까지의 홉 거리다. 경로가 없으면 `UNREACHABLE = −1`이다.
- `next_hop[t, u]`는 u의 이웃 중 level이 하나 작은 노드 전부다. 이웃 번호 순서이고 −1로 채운다. 그래서 같은 level 사이 링크는 쓰지 않는다.
- 출발지는 자기 자신에서 시작한다(`first_hop = "next_hop"`). Spraypoint처럼 아무 이웃에나 뿌리지 않는다.
- 부하는 링크마다 나눈다. 병렬 링크 c개 뒤의 이웃은 몫 c를 받는다(`oversub.ecmp`). 링크 상태 프로토콜에서는 링크 하나가 인접 하나이기 때문이다. 이웃마다 나누면 링크 4개 중 1개를 잃은 fat-tree ToR이 그 aggregation에 전과 같은 몫을 보내 남은 3개를 과부하시킨다 (`phase2/PLAN.md` 1절).

## 코드가 만드는 법

| 항목 | 값 |
|---|---|
| 함수 | `shortest.build(topo)`. 인자와 seed가 없다 |
| 거리 | `scipy.sparse.csgraph.shortest_path(adjacency(topo), unweighted=True, indices=endpoint)`. 병렬 링크는 거리를 바꾸지 않는다 |
| `level` | int8[n_dst, n]. 홉 거리가 127을 넘으면 오류 |
| `next_hop` | int32[n_dst, n, k]. k는 가장 많은 closer 이웃 수 |
| `first_hop` | `"next_hop"` |
| `meta` | `{"routing": "shortest_path", "topology": topo.meta}` |
| 검증 | `verify`가 level을 BFS 거리와 다시 맞추고, next hop이 정확히 한 홉 가까운 이웃 전부인지 본다. t에 닿는 경로가 없는 노드는 결함이 아니라 `stats["unreachable_nodes"]`, `stats["unreachable_endpoint_pairs"]`로 센다 |

Phase 1의 `fattree.up_down`이 하던 일을 P2-U0에서 이 함수가 대신했다. Phase 1의 모든 fat tree에서 같은 배열을 낸다 [측정, `phase2/PLAN.md` 1절].

## fat tree에서: up-down

장애가 없는 fat tree에서는 모든 최단 경로가 ToR, agg, [spine, agg,] ToR 순서로 올라갔다 내려온다. 그래서 이 규칙이 up-down 라우팅이다 (`src/rnglab/fattree.py` docstring).

| 노드 | next hop |
|---|---|
| ToR (출발지) | 자기 pod의 aggregation 전부 (논문 트리 16개, 링크 64개) |
| t의 pod 밖 aggregation | 자기 그룹의 spine 전부 (논문 트리 32개) |
| spine | t의 pod 안 aggregation 중 자기와 이어진 것 전부 |
| t의 pod 안 aggregation | t |

- 같은 pod 쌍은 2홉, 다른 pod 쌍은 4홉이다. 테스트가 노드 종류별 next hop 집합과 홉 수를 손으로 센 값과 맞춘다 [측정, `phase1/notes/u6.md` 2절].
- 논문 트리(960 ToR)에서 `next_hop`은 960 × 1760 × 32(216 MB)이고, `verify`는 15초, 무장애 f = 1 LP 한 건은 열 1M, 30초, 2.3 GB다 [측정, `phase2/notes/u0.md` 6절].
- spine–pod 링크가 고른 트리(U6 축소, 축소 C)에서는 ECMP r가 LP r와 같다. 논문 트리는 spine–pod 링크가 3 또는 4라 ECMP가 LP보다 2–15% 높다 [측정, `phase1/notes/u6.md` 2절, `phase2/notes/u0.md` 2절].

## 장애 뒤: valley 경로

장애는 `failures.fail(topo, links=, nodes=)`로 넣고, 라우팅은 결과 그래프에 `shortest.build`를 다시 부른다. 링크 상태 프로토콜이 수렴한 뒤의 상태다 (`src/rnglab/failures.py`).

- 최단 경로에는 정책이 없으므로, 장애 뒤에는 위로 갔다 내려와 다시 오르는 valley 경로가 섞일 수 있다. 그림 (b)는 ToR s의 aggregation 하나로 가는 링크가 모두 끊기고 다른 aggregation의 spine 링크가 모두 끊긴 경우다. s의 최단 경로는 모두 s, A1, x, A2, spine, A3, t꼴의 6홉이다 [추론].
- 실제 fat tree는 valley 경로를 정책으로 막을 수 있다. 그러면 이 라우팅보다 갈 수 있는 경로가 적다 [추론]. P2-U0는 필요하면 비율을 재라고 넘겼고, main에 있는 기록 중 그 비율을 잰 것은 없다 [미확인, `phase2/notes/u0.md` 6절].
- 경로가 아예 없는 노드는 next hop이 없다. `oversub.routable`이 라우팅의 모든 경로가 t에 닿는 쌍을 고르고, 호출자가 나머지를 잃은 수요로 센다. 논문 트리에서 pod 0의 aggregation 16개가 모두 끊기면 그 pod의 ToR 24개가 고립되어 쌍 45,480개가 도달할 수 없다 [측정, `phase2/notes/u0.md` 4절].

## all-rail tree와 per-rail Clos에서

이 저장소의 rail-optimized fat tree를 논문에서는 **all-rail tree**라 부른다. 모든 rail의 leaf가 이어져 있어 rail을 건너는 쌍도 최단 경로가 있다. P3-U2는 collective 수요의 LP와 ECMP를 비교했고, P3-U4·U5는 같은 트리의 최단 경로를 [GraphSwitch](htsim.md)로 내보냈다. 그 사이 P3-U3은 작은 3:1 fat tree로 내보낸 표를 검증했다 [측정, `phase3/notes/u2.md` 1·3절, `phase3/notes/u3.md` 4절, `phase3/notes/u4.md` 2절, `phase3/notes/u5.md` 5절].

**per-rail Clos**는 rail마다 독립된 트리다. 다른 plane의 목적지는 도달 불가여서 next hop이 비고 `oversub.routable`이 그런 쌍을 거른다. P3-U7의 rail 정렬 ring과 MoE all-to-all은 모든 쌍이 도달했지만 rail을 건너는 스위치 순열에서는 수요의 7.8–13.3%만 경로가 있었다 [측정, `phase3/notes/u7.md` 2절]. P3-U8의 계층 경계 비교에서도 per-rail Clos가 나르는 수요는 rail 안으로 한정한다 [측정, `phase3/notes/u8.md` 2절].

P3-U10은 두 트리 모두 장애 뒤 최단 경로를 다시 만들고 살아 있는 **물리 링크마다** 균등 분할했다. per-rail Clos에서 한 spine과 목적지 leaf 사이의 병렬 링크가 4개에서 3개로 줄면 그 spine을 고른 다른 leaf의 몫은 그대로 들어온다. 남은 링크의 혼잡으로 링크 하나 장애의 최악 완료 시간은 무장애의 4/3가 된다. 같은 최단 경로에서 spine으로 보내는 몫까지 조절한 ‘Clos LP’는 32/31이다. 이 값은 WCMP가 회복할 수 있는 범위를 보여 준다 [측정, `phase3/notes/u10.md` 2·4–6절]. [경로 분할](splits.md)

### 5개 pod의 균형 배선과 패킷 시간

최단 경로에 균등하게 분할해도 각 spine에서 목적지 pod로 이어지는 물리 링크 수가 서로 다르면 병목이 생긴다. [P3-U8 §10](../../phase3/notes/u8.md)은 각 leaf가 다음 pod의 대응 leaf로 전량을 보내는 순열로 이를 확인했다. GPU 20,480·81,920개에서 ECMP r는 기존 배선에서 1.0833·1.0400이었고 [균형 배선](../topologies/rail-fat-tree.md)에서는 모두 1이었다 [측정].

정적 r = 1은 선로 용량 기준이다. [P3-U11](../../phase3/notes/u11.md)에서 GPU 81,920개 설계의 MoE all-to-all은 균형 배선 Clos에서도 평균 3.30 ms가 걸렸다. NIC 한계 시간은 2.28 ms였다. [P3-U17](../../phase3/notes/u17.md)에서 같은 최단 경로 후보에 REPS를 적용하면 3.16 ms였다. 패킷 경로를 선택하는 방식을 바꿔도 [완료 시간](htsim.md)은 유체 모델의 하한보다 길었다 [측정, [논문 §6](../../paper/sections/06-capacity.tex)].

## RNG 그래프에서: Figure 12 비교군

논문에는 없는 곡선이다. L random regular(n = 1000, d = 64), seed 3개, 순서쌍 999,000개 전부에서 쌍마다 최단 경로 라우팅 그래프의 링크가 겹치지 않는 경로 수를 쟀다 [측정, `phase2/notes/u0.md` 5절, `experiments/p2u0-figure12-ecmp.yaml`].

| | q1 | 중앙값 | q3 | 평균 | 최대 |
|---|---|---|---|---|---|
| 전체 | 2 | 4 | 5 | 4.63 | 64 |
| 인접 쌍 (64,000) | 1 | 1 | 1 | 1 | 1 |
| 비인접 쌍 (935,000) | 3 | 4 | 5 | 4.88 | 64 |
| Spraypoint p = 4, h = 2, 같은 그래프 | 58 | 59 | 61 | | |

- 인접 쌍은 직결 링크 하나뿐이라 항상 1이다. 2홉 쌍은 공통 이웃 수이고 기댓값 d(d − 1)/(n − 1) = 4.04다 [측정, 추론].
- ECMP 최단 경로는 Spraypoint보다 링크가 겹치지 않는 경로를 약 1/13만 준다 [측정].

## 실험에 쓰인 곳

| 토폴로지 | 쓰인 곳 |
|---|---|
| fat tree 32포트, pod 8 × 24 | U6 Figure 13 축소 (Phase 1 때는 `fattree.up_down`, 같은 배열) |
| fat tree 128포트, pod 40 × 24 | P2-U0 논문 트리 LP·ECMP, P2-U2 상관 장애(장애 뒤 다시 만듦) |
| fat tree 축소 A, B, C | P2-U0 축소 설계 후보 |
| random regular n = 1000, d = 64 | P2-U0 Figure 12 비교군 |
| fat tree 16포트, pod 16 × 6 | P2-U2 smoke |
| all-rail tree | P3-U0·U2 설계와 collective, P3-U4·U5 패킷 비교, P3-U10 장애, [P3-U13 PFC 대조군](../../phase3/notes/u13.md) |
| per-rail Clos | P3-U7 도달성·순열, U8 균형 배선 검증, U10 장애 뒤 ECMP와 LP, U11 균등 분할·U17 REPS 패킷 기준선 |

## 관련 기록

- `phase2/PLAN.md` 1절(`shortest.build`, 링크마다 분할, 도달할 수 없는 쌍), `phase2/notes/u0.md` 4–6절, `phase2/notes/u2.md`
- `phase1/notes/u6.md` 2절(up-down 손 계산, LP = ECMP)
- [P3-U7 per-rail Clos](../../phase3/notes/u7.md), [P3-U8 계층 경계](../../phase3/notes/u8.md), [P3-U10 장애 뒤 ECMP와 LP](../../phase3/notes/u10.md)
