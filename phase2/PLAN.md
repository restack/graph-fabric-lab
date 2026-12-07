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

```python
@dataclass(frozen=True)
class Topology:
    ...
    arc_capacity: np.ndarray    # float64[A]. 병렬 링크 수. 기본 1. 장애는 이 값을 줄이고 0이 되면 arc를 뺀다
```

- `from_edges`는 중복 간선을 받아 `arc_capacity`로 합친다. 단순 그래프 생성기는 지금과 같은 결과를 낸다.
- LP와 ECMP(`oversub`), min cut(`paths`)은 arc 용량을 쓴다. 용량이 1인 그래프에서는 Phase 1 결과가 바뀌지 않아야 한다. 이것이 변경의 회귀 기준이다.
- ShuffleBox `trace`는 병렬 경로를 합치는 대신 용량으로 남기는 옵션을 받는다. 기본값은 Phase 1과 같게 둔다.
- 장애 적용은 순수 함수다. `fail(topo, arcs or edges or nodes) -> Topology`가 용량이 줄어든 새 `Topology`를 돌려준다. 장애 뒤 라우팅은 같은 빌더로 다시 만든다. 링크 상태 프로토콜이 다시 수렴한 상태를 뜻한다.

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
