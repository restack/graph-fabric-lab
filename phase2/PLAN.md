# Phase 2 계획: 장애와 증설

- 작성일: 2026-12-08
- 근거: `docs/research-brief.md` 4절 Phase 2, 3절 H5, `phase1/README.md`, `phase0/talk-and-press.md`(장애 슬라이드 판독과 "ideal" 후보 셋), `phase0/paper-unknowns.md` 6절(Figure 15–18, 장애 단위)
- 목표: 랜덤 링크 장애에서 RNG의 oversubscription 저하가 fat-tree보다 작다는 발표 주장을 재현하고, 노드·ShuffleBox·패널·방 단위 상관 장애로 넓혀 H5를 판정한다. 증설 중 uplink 매칭과 oversubscription(Figure 15–18)을 재현한다.
- 완료 기준(브리프): 장애 모델별로 fat-tree와 RNG의 r 분포(평균, 최소, 최대) 표와 그림.

## 1. 데이터 구조 변경

Phase 1의 `Topology`는 모든 arc의 용량이 1이고 병렬 링크를 받지 않는다. Phase 2에는 이것이 두 곳에서 걸린다.

- 논문 Figure 13의 fat-tree와 맞는 구성은 pod당 ToR 24개이고, ToR–aggregation 사이에 병렬 링크 4개가 필요하다(`phase1/notes/u6.md`). 이 구성이 없으면 fat-tree 장애 실험을 논문 설정에서 할 수 없다.
- 링크 장애는 병렬 링크 묶음의 용량을 일부만 줄인다. ShuffleBox 그래프도 같은 두 ToR 사이의 두 번째 경로를 지금은 버린다.

그래서 `Topology`에 arc 용량을 넣는다. 처음부터 있었어야 할 필드로 다룬다.

P2-U0에서 고정한 모양(2026-12-08). 처음 초안과 다른 곳은 이유를 함께 적는다.

```python
@dataclass(frozen=True)
class Topology:
    ...
    arc_capacity: np.ndarray    # int32[A]. 그 arc의 간선에 놓인 병렬 링크 수. 1 이상, 양방향 같음
    # link_degree: int64[n], 노드마다 링크 수(병렬 링크를 센다). 단순 그래프에서는 degree와 같다
```

- **정수 링크 수다.** 초안은 float64였다. 장애는 링크를 통째로 없애고, scipy max flow는 정수 용량만 받으며, 반쪽 링크는 없다. LP는 이 값을 실수로 바꿔 쓴다.
- **arc 하나가 병렬 링크 묶음 전체다.** `from_edges`는 중복 간선을 거부하지 않고 그 arc의 용량에 1을 더한다. `capacity` 기본값은 `link_degree`다. 용량이 0이 된 arc는 없앤다. 그래서 `fail()` 뒤에는 arc 번호가 바뀐다. arc별 값은 원래 topology 기준으로 다룬다.
- **ECMP와 스프레이는 링크마다 나눈다.** 병렬 링크 c개 뒤의 이웃은 몫 c를 받는다(`oversub.ecmp`, `paths.path_length_pmf`). 링크 상태 프로토콜에서는 링크 하나가 인접 하나다. 이웃마다 나누면 링크 4개 중 1개를 잃은 fat-tree ToR이 그 aggregation에 전과 같은 몫을 보내 남은 3개를 과부하시킨다. 단순 그래프에서는 두 규칙이 같고, ECMP 부하는 비트 단위로 같다.
- **LP·ECMP 결과는 `utilization`(부하/용량)을 낸다.** r는 그 최댓값이다. `LPResult.r_feasible`이 실험마다 있던 복사본을 대신한다.
- **전달할 수 없는 쌍은 거부한다.** 초안에는 없었다. 장애로 경로가 끊긴 쌍이 있으면 `lp()`와 `ecmp()`가 ValueError를 낸다. 전에는 LP가 r = inf를, ECMP가 걸린 트래픽을 조용히 버린 r를 냈다. `oversub.routable(topo, routing, traffic) -> bool[m]`이 라우팅의 모든 경로가 t에 닿는 쌍을 고른다. 호출자가 나머지를 빼고 잃은 수요로 센다.
- **ECMP 최단 경로 `Routing`은 `shortest.build(topo)`다.** 모든 endpoint t에 대해 t에 한 홉 더 가까운 이웃 전부가 next hop이고, level은 홉 거리, 경로가 없으면 -1이다. `fattree.up_down`을 대신한다. Phase 1의 모든 fat-tree에서 같은 배열을 낸다.
- **`verify`는 t에 닿는 경로가 아예 없는 노드를 라우팅 결함으로 세지 않는다.** 그래프가 나뉜 것은 topology 사실이라 `stats["unreachable_nodes"]`, `stats["unreachable_endpoint_pairs"]`로 센다. 최단 경로 행은 BFS 거리와 다시 맞춘다.
- **장애는 `failures.fail(topo, *, links=(), nodes=()) -> Topology`다.** 초안의 "arcs or edges or nodes"를 둘로 줄였다. `links`는 물리 링크 하나에 arc 번호 하나이고(양방향 어느 arc로 불러도 같다), 같은 arc를 c번 주면 병렬 링크 c개가 끊긴다. arc 집합이나 간선 목록은 모두 이 꼴로 바뀐다. `failures.physical_links(topo)`가 링크마다 한 번씩 나열하므로 여기서 균등 표본을 뽑으면 랜덤 링크 장애다. 끊긴 노드는 번호를 유지하고 링크 0, `endpoint` False, `capacity` 0이 된다. 링크만 모두 잃은 노드는 endpoint로 남고 `routable`이 그 쌍을 거른다. 살아 있는 ToR의 `capacity`(서버 수요)는 장애로 줄지 않는다. 결과의 `meta`는 `{"generator": "fail", "base": 원래 meta, "failed_links", "failed_nodes"}`다.
- **ShuffleBox**: `trace`와 `generate`가 `keep_parallel`(기본 False, Phase 1과 같음)을 받는다. True면 두 라우터 사이의 두 번째 FP 경로가 PARALLEL로 쉬지 않고 LINK가 되어 용량에 1을 더한다. `lost_arcs`(bool[A])는 `lost_links(topo, ports=, boxes=, panels=)`로 바뀌었다. 포트·박스·패널 장애가 없애는 링크를 `fail(links=)` 꼴로 돌려준다. arc는 min(용량, 끊기지 않은 경로 수)를 남긴다. 방 장애는 그 패널의 링크와 방의 라우터(노드)다. `lost_links`는 `trace`가 만든 topology에서 부르고, 여러 장애는 `fail()` 한 번에 합친다.
- **fat-tree**: `fattree.topology(ports, oversub, pods, *, tors_per_pod=None)`. pod당 ToR a개면 aggregation a(r+1)/2r개와 ToR–aggregation 쌍마다 같은 수의 병렬 링크다. spine 그룹은 그룹 안 aggregation의 uplink를 spine에 차례로 나눠 준다. 모든 spine이 모든 pod에 닿지 않는 배치는 거부한다. 128포트 3:1, 24-ToR pod 40개는 960 + 640 + 160이고 링크 4개씩이다. 128/40이 정수가 아니라 spine 하나가 pod마다 링크 3개 또는 4개로 닿는다(`meta["spine_pod_links"]`). 그래도 무장애 matchings LP는 `pod_cut_bound`와 같고, ECMP는 그보다 높다(`phase2/notes/u0.md`).
- `paths.pointing_hop_pmf(topo, routing)`은 링크 수를 보려고 topology를 받는다.

## 2. 단위와 통과 기준

| 단위 | 만드는 것 | 통과 기준 |
|---|---|---|
| P2-U0 | `arc_capacity`, `fail()`, 병렬 링크 fat-tree 빌더, 임의 그래프용 ECMP 최단 경로 `Routing`, Figure 12 ECMP 비교군 | Phase 1 통과 기준 결과가 하나도 바뀌지 않음. 24-ToR pod fat-tree(포트 128, 3:1)가 스위치 960+640+160이고 무장애 matchings LP가 `pod_cut_bound`와 같음. 손으로 셀 수 있는 병렬 링크 그래프에서 LP·min cut 값. Figure 12에 ECMP 최단 경로 min cut 분포 추가 |
| P2-U1 | 랜덤 링크 장애, 발표 그래프 재현 | 장애 비율 0–0.3(슬라이드 격자), 시행 여러 번, 평균·최소·최대. "ideal" 정규화 세 후보(`phase0/talk-and-press.md`)를 모두 계산하고 RNG 30%에서 약 1.07, fat-tree 평균 약 1.16에 가까운 쪽을 고른다. 방향: fat-tree 띠가 RNG보다 넓고 평균이 높다 |
| P2-U2 | 상관 장애: ToR, ShuffleBox, 패널, 방. fat-tree는 aggregation, spine, pod | 장애 모델별 r 분포 표와 그림, 장애 뒤 쌍별 min cut 분포. H5 판정: 같은 잃은 용량에서 상관 장애가 독립 장애보다 RNG를 더 해치는지 |
| P2-U3 | 증설, Figure 15–18 | 방 10개 × ToR 100개. Figure 15 uplink 매칭 비율(방 2 개방 뒤 최저점 > 0.9), Figure 16 oversubscription(두 단계 유무), Figure 18 β*(α). 재배치 때 끊기는 링크 수와 그동안의 r 변화 |

## 3. 규모

- matchings는 논문 Figure 13 설정(ToR 960, 61.4K 서버, 3:1)에서 LP로 푼다. RNG는 n=960, d=64, p=13, h=2, fat-tree는 24-ToR pod다. 장애가 없는 LP 한 건은 단독으로 약 150초다.
- clique와 hubs는 n=960에서 RNG LP 열이 약 5,900만 개라 풀 수 없다. 병렬 링크 fat-tree로 pod 수를 충분히 둔 축소 설계를 고른다. Phase 1의 192 ToR·pod 8개 설계는 fat-tree에 유리하게 치우쳤으므로 쓰지 않는다.
- 랜덤 요소(그래프, 장애 집합, 수요 행렬)는 seed를 나눠 기록하고 평균·최소·최대를 보고한다.
- LP 한 건 예산은 1시간이다. 동시 실행 수는 메모리 대역폭을 보고 정한다. Phase 1에서 16개 동시 실행은 한 건을 최대 5배 느리게 했다.

## 4. 순서와 병렬화

- **막는 단계**: P2-U0. `Topology`와 LP를 바꾸므로 한 작업자가 맡고, Phase 1 회귀를 먼저 확인한다.
- **독립 작업**: U0 뒤 U1, U2, U3은 서로 다른 파일을 쓴다. U1과 U2는 장애 적용과 LP를 공유하지만 읽기만 한다.
- **공유 상태**: U0 뒤에는 `Topology`, `oversub`, `fattree`, `shufflebox`를 읽기 전용으로 둔다.
- **CPU**: U1과 U2는 LP를 많이 쓴다. 둘을 동시에 돌리면 코어를 나눠 준다.

## 5. 범위 밖

- 장애 뒤 수렴 시간과 패킷 손실. 정적 r과 min cut만 잰다.
- 오배선(1.5% 미만). 필요하면 U2의 한 장애 모델로 넣는다.
