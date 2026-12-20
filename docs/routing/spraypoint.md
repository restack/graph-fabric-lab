# Spraypoint 라우팅

RNG의 라우팅이다. 출발 ToR은 목적지와 무관하게 이웃 아무 곳으로나 패킷을 뿌리고(spray), 그 뒤 모든 노드는 목적지별 레벨을 따라 목적지 쪽으로 가리킨다(point). 레벨은 공유 키의 해시로 정해지므로 모든 노드가 같은 테이블을 계산한다.

- 코드: [`src/rnglab/spraypoint.py`](../../src/rnglab/spraypoint.py)(`SpraypointConfig`, `num_levels`, `build`, `level_sizes`), 결과 모양은 [`src/rnglab/routing.py`](../../src/rnglab/routing.py)의 `Routing`, 규칙 검사는 [`src/rnglab/verify.py`](../../src/rnglab/verify.py)
- 쓰는 토폴로지: [random regular](../topologies/rng-random-regular.md), [configuration model](../topologies/rng-configuration-model.md), [ShuffleBox](../topologies/rng-shufflebox.md). Phase 3의 rail 배치 RNG도 같은 표를 쓴다. 비교 라우팅은 [ECMP 최단 경로](shortest-path.md). 목록은 [토폴로지 README](../topologies/README.md)
- 코드 동작을 설명하는 문장의 근거는 위에 링크한 소스 파일이다. 논문, 측정, 추론에는 태그를 단다.

![목적지 t를 둘러싼 WP0, WP1, IR, OR 레벨과 스프레이, 포인팅 경로](figures/spraypoint-levels.svg)

## 레벨

목적지 t마다 나머지 노드를 레벨로 나눈다 [논문 §5, p.4].

| 레벨 | 정의 | 코드 값 |
|---|---|---|
| DEST | t 자신 | −1 |
| WP0 | t의 이웃 전부 | 0 |
| WP l (l = 1..ℓ) | WP(l−1)의 각 노드가 아직 레벨이 없는 이웃 중 p개를 고른 것. 앞 레벨과 t는 후보에서 빠진다 | l |
| IR (inner ring) | WPℓ 노드의 이웃 중 레벨이 없는 노드 전부 | −2 |
| OR (outer ring) | 나머지 전부 | −3 |

- ℓ = max(1, ⌈log_p(n / 2d²)⌉)이다. 이 ℓ이면 |WPℓ ∪ IR| ≥ n/2다 [논문 §5 p.5, 부록 E.1 p.20]. `num_levels(n, d, p)`가 계산한다.
- n = 1000, d = 64에서는 p ≥ 1이면 ℓ = 1이다. d = 64, p = 4에서 ℓ = 2가 되려면 n > 2d²p = 32,768이어야 한다 [추론, `phase0/paper-unknowns.md` 1.1절]. 이 저장소의 실험 중 ℓ > 1인 것은 n = 1000, d = 8, p = 2(ℓ = 3) 하나다 [측정, `num_levels`].
- 논문은 "ℓ = 1 suffices for n=10K and typical values of d and p"라고 쓴다 [논문 §7, p.7].

## 스프레이와 포인팅

- **스프레이**: 출발지 s는 목적지와 무관하게 이웃 d개 전부를 후보로 ECMP 해싱한다. s와 t가 이웃이어도 스프레이한다. 같은 라우터의 서버로 가는 트래픽만 예외다 [논문 §5, p.4–5]. 코드에서는 `Routing.first_hop = "all_neighbors"`다.
- **포인팅**: 스프레이 뒤 모든 노드 u는 레벨에 따라 next hop을 최대 h개 갖는다 [논문 §5, p.4].
  1. u ∈ WP0: t로 보낸다.
  2. u ∈ WP l, l ≥ 1: WP(l−1) 이웃 중 h개. 후보는 u를 고른 노드 하나가 아니라 u의 WP(l−1) 이웃 전부다 [논문 부록 F, Definition F.1, p.22].
  3. u ∈ IR: WPℓ 이웃 중 h개.
  4. u ∈ OR: IR 노드까지 최단 경로를 가진 이웃 중 h개.
- 스프레이된 패킷이 출발지로 돌아오면 출발지도 포인팅 규칙을 따른다. 패브릭 쪽 VRF 덕분에 출발지 재방문은 최대 한 번이다 [논문 §5, p.4–5].
- **경로 길이**는 스프레이된 이웃의 레벨이 정한다. t면 1, WP i면 i + 2, IR이면 ℓ + 3, OR이면 ℓ + 4다 [논문 부록 E.2, Theorem E.4, p.21]. h는 길이에 영향이 없다 [논문 §7.2, p.8]. 그림의 굵은 경로는 IR 이웃으로 스프레이한 4홉 경로다.
- 스프레이 뒤에는 레벨 구조를 거스를 수 없다. Figure 3의 o1은 WP0 노드 v2와 이웃이지만 r6, w5, v3를 거친다 [논문 Figure 3, p.4].

## 논문이 열어 둔 선택 S1–S6과 플래그

논문만으로 정해지지 않는 곳이다(`phase0/paper-unknowns.md` 1.3절). 운영자가 Phase 0에서 기본값을 정했다(결정 D6).

| # | 질문 | 구현 | 바꿀 수 있나 |
|---|---|---|---|
| S1 | 서로 다른 WP(l−1) 노드가 같은 후보를 고를 수 있나 | 순차·비중복. 한 부모가 고른 노드는 다음 부모의 후보가 아니다. 그래서 \|WP l\| ≤ p·\|WP(l−1)\| | 고정 (`meta["s1"] = "sequential_disjoint"`) |
| S2 | ℓ > 1에서 IR의 next hop 후보 | `s2="wp_last"`: WPℓ 이웃만(§5 규칙 3, 기본) | `s2="any_waypoint"`: WP1..WPℓ 이웃 아무나(Definition F.1) |
| S3 | IR 이웃이 없는 OR 노드 | `s3_fallback=True`: IR 이웃, 없으면 IR까지 BFS로 한 걸음 가까운 이웃(§5 규칙 4, 기본) | `False`: IR 이웃만. 없으면 next hop이 없고 검증기가 `no_next_hop`으로 잡는다(Definition F.1을 글자대로) |
| S3b | 그 BFS가 지나는 노드 | `s3b_bfs_domain="all_nodes"`(기본, 외부 구현) | `"outer_ring_only"`: IR과 OR 노드만 |
| S4 | 해시 키 | splitmix64(seed, 용도, t, u, w). 용도는 부모 순서, waypoint, next hop 셋 | seed만 바꾼다 |
| S5 | h개 선택의 복원 여부 | 서로 다른 이웃 h개(ECMP 그룹) | 고정. 논문 모델(Definition F.5)은 복원 추출이다 [논문 p.23] |
| S6 | 비정규 그래프의 d | ℓ 식에 평균 차수 `topo.degree.mean()`(서로 다른 이웃 수) | 고정 |
| 부모 순서 | WP(l−1) 노드가 고르는 순서 | `parent_order="random"`: 해시 순서(기본) | `"sorted"`: 노드 번호 순(외부 구현) |

- 설정은 키워드 전용 `SpraypointConfig(p=, h=, seed=, s2=, s3_fallback=, s3b_bfs_domain=, parent_order=)` 하나다. p, h, seed에는 기본값이 없다. 실험은 그래프 seed를 해시 seed로 같이 쓴다 (`phase1/PLAN.md` 1절).
- L 규모에서 플래그는 테이블을 바꾸지 않았다 [측정, `phase1/README.md` 결정 표 D6 행]. ℓ = 1이면 WP1..WPℓ가 WPℓ 하나뿐이라 S2의 두 해석이 같다 [추론]. 플래그 차이를 재려고 넣은 케이스는 S(n = 128, d = 16)와 sparse(n = 1000, d = 8, ℓ = 3)다 (`experiments/u2-path-length.yaml`).

## 코드가 만드는 것

`build(topo, cfg)`는 endpoint마다 한 행인 `Routing`을 돌려준다.

| 필드 | 모양 | 값 |
|---|---|---|
| `level` | int8[n_dst, n] | 위 레벨 코드 |
| `next_hop` | int32[n_dst, n, h] | 포인팅 next hop, −1로 채움 |
| `first_hop` | `"all_neighbors"` | 출발지는 모든 이웃으로 스프레이 |
| `dst_index` | int32[n] | 노드 → 행 번호, endpoint가 아니면 −1 |
| `meta` | dict | `routing`, 설정 전부, `ell`, `d_for_ell`, `s1`, `s4`, `s5`, `s6`, `topology` |

- `level_sizes(routing)`이 목적지마다 레벨 크기를 센다.
- `verify`는 WP0 = N(t), WP l 노드의 WP(l−1) 이웃, \|WP l\| ≤ p·\|WP(l−1)\|, IR과 OR의 정의, 레벨이 허용하는 후보 안의 next hop과 그 개수 min(h, 후보 수), WP l 노드가 t에서 정확히 l + 1 포인팅 홉인지, 포인팅 그래프가 DAG인지를 다시 계산해 본다.
- 병렬 링크가 있는 그래프(ShuffleBox `keep_parallel`)에서 스프레이와 ECMP는 링크마다 나눈다. 링크 c개 뒤의 이웃은 몫 c를 받는다(`paths.path_length_pmf`, `oversub.ecmp`) (`phase2/PLAN.md` 1절).
- 장애 뒤에는 `failures.fail`이 준 그래프에 `build`를 다시 부른다. 링크 상태 프로토콜이 수렴한 뒤의 상태다. `s3_fallback=True`면 t와 이어진 모든 노드가 next hop을 갖는다 [추론, `phase2/notes/u0.md` 4절].

## 실험에 쓰인 설정

| n, d | 그래프 | p | h | 쓰인 곳 |
|---|---|---|---|---|
| 1000, 64 (L) | random regular, configuration model, ShuffleBox | 1, 2, 4, 16 | 2 | U2·U7 경로 길이, Figure 7 |
| 1000, 64 | random regular, configuration model | 4, 16, 21, 32 | 1, 2, 4 | U3 min cut, F.3 표, Figure 12 (p = 4, h = 2) |
| 1000, 64 | random regular, configuration model | 4 | 2 | U4 LP, U8 Figure 11 기본점 |
| 500–4000, 20–96 | random regular | 1–32 | 1–16 | U8 Figure 11 훑기 |
| 256, 16 (S2), 128, 16 (S) | random regular, configuration model, ShuffleBox | 4, 16 | 2 | U2, U3 교차 확인, U4, U7 |
| 1000, 8 | random regular | 2 (ℓ = 3) | 2 | U2 플래그 |
| 8192, 64 | random regular | 4, 16, 21, 32 | 1, 2, 4 | U3 참고값 |
| 10000, 64 | random regular | 4 | 2 | U3 엔트리 수 |
| 192, 16 | random regular | 10 | 2 | U6 Figure 13 축소 |
| 960, 64 | random regular | 13, 64 | 2 | U6b Figure 13 matchings |
| 960, 64 | ShuffleBox `keep_parallel` | 13 | 2 | P2-U2 상관 장애 |
| 288, 16 / 288, 32 / 384, 32 | random regular | 16 / 6 / 10 | 2 | P2-U0 축소 설계 A, B, C |
| 100–500, 64 | ShuffleBox 증설 그래프 | 4 | 2 | P2-U3 Figure 16 LP |
| P3-U0·U1 AI 설계 | rail 또는 per_rack RNG | Model 7.3의 p_min과 d (U1에서 모델을 통과하는 p가 없으면 d) | U0은 2, U1은 2·4 | 스위치 순열 LP [측정, `phase3/notes/u0.md` 4절, `phase3/notes/u1.md` 3–5절] |
| 128, 24 | per_rack RNG, GPU 1,024개 | 4 | 2 | P3-U4 sparse 패킷 비교와 [P3-U13 PFC 큐 관측](../../phase3/notes/u13.md) [측정] |
| 232, 46 | rail 배치 RNG, GPU 4,096개 | 46 | 4 | P3-U1 탐색 설계, U5·U9 가중치, U10 장애, [U15·U16 배치와 정밀도](splits.md) [측정, `phase3/notes/u1.md` 4절, `phase3/notes/u5.md` 5절, `phase3/notes/u9.md` 2절, `phase3/notes/u10.md` 2절] |
| 232, 46 | 같은 그래프 | 1–46 | 4 | P3-U6 순열 LP에서 처음 통과한 p = 4로 패킷 실험. p = 3·4의 최악 r는 1.0074·0.9910 [측정, `phase3/notes/u6.md` 2–5절] |
| 216·224, 45 | rail 배치 RNG, GPU 4,096개 | 1–45 | 4 | P3-U7에서 어느 p도 순열 LP를 통과하지 못함 [측정, `phase3/notes/u7.md` 6절] |
| 224, 45 | 같은 그래프 | 4, 8, 16, 45 | 8 | 포인팅 후보를 늘린 탐침도 최악 r ≥ 1.0448 [측정, `phase3/notes/u7.md` 6절] |
| 147, 46 / 291, 92 | 20,480·81,920 GPU 설계의 한 레일 | 3 | 4 | [P3-U8 배선·순열 검증](../experiments/p3u8-crossover-audit.md) 후 [P3-U11 패킷 비교](../../phase3/notes/u11.md) [측정] |
| 147, 184 / 291, 368 | [ShuffleBox 물리 배선](../topologies/rng-shufflebox.md), d는 ToR당 명목 100G 레인 수 | 3 | 4 | [P3-U20 H 순열 LP](../../phase3/notes/u20h.md)와 같은 배선의 [P3-U21 패킷 비교](../../phase3/notes/u21.md). 병렬 레인을 보존하고 비활성 레인을 제외 [측정] |
| 4,176, 96 | 131,072 GPU 전체 레일 RNG | 96 | 4 | [P3-U8 무작위 순열](../experiments/p3u8-resume-131072.md)과 같은 라우팅 표로 [P3-U12 적대적 순열](../experiments/p3u12-adversarial-131072.md) 검사 [측정] |

232 ToR에서 p = 4와 46은 모두 무작위 순열을 통과한다. 공통 이웃이 적은 쌍을 골라 만든 순열에서는 두 p 모두 최악 r가 1.0741이다 [측정, `phase3/notes/u7.md` 3절].

p = 13은 n = 960, d = 64, 3:1 설계에서 §7.4 절차가 허용하는 가장 작은 p다. p = 64는 가장 큰 p다 [측정, `phase1/notes/u6b.md` 1절].

## 측정한 레벨 크기와 경로

목적지 평균이다. OR은 L 규모에서 비어 있다.

| 그래프 | p | WP0 | WP1 | IR | OR | 근거 |
|---|---|---|---|---|---|---|
| random regular n = 1000, d = 64 | 4 | 64 | 256 | 679 | 0 | [측정, `phase1/notes/u7.md` 5.2절] |
| random regular n = 1000, d = 64 | 16 | 64 | 873.1 | 61.9 | 0 | 같음 |
| ShuffleBox n = 1000, d = 64 | 4 | 62.0 | 247.9 | 689.1 | 0 | 같음 |
| random regular n = 256, d = 16 | 4 | 16 | 64 | 173.3 | 1.7 | 같음 |
| random regular n = 960, d = 64, seed 1 | 13 | 64 | 795.7 | 99.3 | 0 | [측정, 이 페이지 작성 때 `build` 한 번] |

- L, p = 4의 경로 1/2/3/4홉 비율은 0.10/6.31/25.63/67.97%이고 Model 7.2(0.1/6.4/25.6/67.9%)와 외부 구현이 같은 값이다 [측정, `phase1/README.md` 재현 표].
- Figure 12의 Spraypoint min cut 중앙값은 59다(논문 58.6). 같은 그래프의 ECMP 최단 경로는 4다 [측정, `phase2/notes/u0.md` 5절].

## 테이블 크기

- 논문은 k-shortest-paths를 쓰지 못하는 이유로 엔트리 수를 든다. n = 10K, k = 8, 경로당 라우터 4개면 라우터마다 약 320K 엔트리가 필요한데 스위치는 4–16K를 지원한다 [논문 §3, p.3].
- 같은 계산법으로 n = 10,000, d = 64, p = 4, h = 2의 Spraypoint는 라우터당 16,697 [16,693, 16,703] 엔트리다. (목적지, next hop)마다 하나 16,633과 스프레이 그룹 64의 합이다. 측정한 8-shortest 315,712보다 18.9배 적다 [측정, `phase1/notes/u3.md` 6절].
- 16,697은 목적지별 ECMP 그룹을 쓸 때의 수라 n = 10K에서 16K를 넘는다. 논문은 큰 n에서 가능한 d^h개 그룹을 미리 정의하는 방식으로 바꾸고, 그때 메모리는 h·d^h = 8,192로 n과 무관하다 [논문 §5, p.5]. 그 방식은 구현하지 않았다 (`decisions.tsv` 2026-12-07T17:33).

## 4×100G 배선에서 첫 홉을 128개로 제한한다는 뜻

출발지 랙에 400G NIC가 36개 있으면 최대 수요는 100G 레인 144개에 해당한다. [ShuffleBox](../topologies/rng-shufflebox.md) 배선에서는 이웃 하나로 병렬 레인이 여러 개 이어질 수 있다. 같은 128개라는 조건도 무엇을 세는지에 따라 결과가 달라진다. 아래는 81,920 GPU 설계의 레일 하나에서 수요를 알고 분할한 결과다 [측정, 추론].

| 첫 홉 제약 | 결과와 범위 |
|---|---|
| 100G 물리 레인 128개 | 36개 NIC의 수요를 한꺼번에 내보내려면 적어도 144개가 필요하다 [추론]. |
| 이웃을 고르는 동일 확률 슬롯 최대 128개 | [U22c](../../phase3/notes/u22c.md)의 66개 순열에서 슬롯을 같은 이웃에 반복 배정하고 병렬 레인으로 나눌 수 있어도 최적 최대 부하는 9/8이었다 [측정]. |
| 이웃 최대 128개, 가중치 자유 | [U22b](../../phase3/notes/u22b.md)의 재배정 순열 9건에서 첫 홉과 중간 분할을 함께 정하면 모두 용량 안에 들었다. [U22g](../../phase3/notes/u22g.md)의 3건에서는 중간 행을 줄이면서도 출발지마다 220~276개 레인을 썼다 [측정]. |

여기서 이웃 제한은 호스트에서 들어온 패킷에만 적용했다. s→u→s→t로 되돌아올 때 스위치 s는 입력 포트를 보고 [중계용 분할](../../third_party/uet-htsim/overlay/graph_switch.cpp#L150-L169)을 적용한다. 첫 홉에서 선택하지 않은 이웃도 이후 홉에서 거칠 수 있다. [상용 장비 사양 대조](../../phase3/notes/u22-hardware.md)는 이 동작과 가중치 설치 비용을 확인하지 못했다 [추론, 미확인].

## 목적지별 경로와 버퍼 의존 순환

한 목적지로 향하는 포인팅 경로는 DAG다. 여러 목적지의 패킷이 공유하는 입력 버퍼 사이에는 순환이 생길 수 있다. 모든 ToR이 송수신하는 그래프에서 서로 다른 u, v, w가 u–v–w로 연결됐다고 하자. u가 w로 보낼 때 v로 스프레이할 수 있고, v는 w의 WP0이므로 바로 w로 보낸다. 따라서 u→v 채널이 v→w 채널을 기다릴 수 있다. 물리 그래프의 단순 순환을 따라 목적지를 바꿔 가며 이 의존성을 합치면 한 패킷이 같은 경로를 돌지 않아도 의존 순환을 구성할 수 있다 [추론, [P3-U13 §4](../../phase3/notes/u13.md)].

정적 분석은 허용된 경로 전체를 본다. 특정 시드에서 실제로 어떤 채널이 서로를 막았는지는 [PFC 큐 추적](htsim.md)으로 따로 확인한다.

## 허용 경로가 배경 트래픽의 용량을 제한한 사례

[P3-U14](../experiments/p3u14-gpu-slice.md)는 랙 128개 중 GPU 랙 16개에 전용 경로를 예약한 뒤 남은 링크에 Spraypoint를 다시 구성했다. 이 경로 안에서 LP로 분할해도 중계점을 GPU 그룹 밖에 두면 15개 순열 모두, 안에 두면 15개 중 10개에서 최대 링크 부하가 1을 넘었다 [측정].

[P3-U18](../experiments/p3u18-unrestricted-flow.md)은 같은 그래프와 순열에 대해 남은 모든 방향 링크로 흐름을 나눌 수 있게 했다. GPU 랙도 중계에 참여한다. 예약 전과 두 예약 방식을 합친 45건이 모두 통과해, 위 25건의 과부하를 경로 제약으로 설명할 수 있었다. 외부 중계점을 쓰면 [사후 구성](../experiments/p3u18-relay-exact.md)에서 최적 부하가 정확히 1이므로 중계점 링크에 여유가 없다. 표본 밖의 배경 수요에 대한 보장은 열려 있다 [측정, 추론].

## 알려진 주의점

- **LP는 최적 분할을 가정한다.** ECMP 균등 분할로 계산하면 L 기본점에서 r가 11.68로 LP의 3.57배다. 가장 부하가 큰 링크는 매번 어떤 목적지의 마지막 홉이다. 논문 규모 matchings에서는 6.7–12.1배, P2-U2의 ShuffleBox에서는 장애 없이 21.3으로 7.2배다 [측정, `phase1/README.md`, `phase2/notes/u2.md` 5절]. P3-U5는 같은 경로에 트래픽 행렬의 LP 가중치를 실어 패킷으로 확인했다. GPU 4,096개에서 ring과 MoE all-to-all의 완료 시간 / NIC 한계는 균등 spray 1.95·1.75, oracle 1.14·1.01이다. p = 4에서도 결론은 같았다 [측정, `phase3/notes/u5.md` 6절, `phase3/notes/u6.md` 4–5절]. 가중치의 출처는 [경로 분할](splits.md), 패킷마다 링크를 뽑는 방법은 [GraphSwitch](htsim.md)에 있다.
- **p/d가 크면 인접 쌍의 min cut이 줄어든다.** Figure 13 축소 설계(n = 192, d = 16, p = 10, p/d = 0.63)에서 인접 쌍 중앙값이 16 중 10이다 [측정, `phase1/notes/u6.md` 4절].
- **ℓ의 d는 서로 다른 이웃 수의 평균이다.** 병렬 링크를 세지 않는다. ShuffleBox와 configuration model에서는 d보다 작다.

## 관련 기록

- `phase0/paper-unknowns.md` 1절(규칙, 의사코드, S1–S6), `phase0/section2-revised.md` 2.4절
- `phase1/PLAN.md` 1절(`Routing`, 레벨 코드, 설정), `phase1/notes/u3.md`(min cut, 엔트리 수), `phase1/README.md`
- `phase2/notes/u0.md`(링크마다 분할, 장애 뒤 재구성)
- [P3-U1 설계 탐색](../../phase3/notes/u1.md), [P3-U6 p별 순열 LP와 패킷 비교](../../phase3/notes/u6.md), [P3-U7 작은 후보와 적대적 순열](../../phase3/notes/u7.md)
