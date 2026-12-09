# Phase 3 계획: AI 패브릭

- 작성일: 2026-12-08
- 근거: `docs/research-brief.md` 1절 RQ3·RQ4, 3절 H1·H3, 4절 Phase 3, `phase0/README.md` D2–D4, `phase0/related-work.md` 4절(시뮬레이터), `phase1/README.md`, `phase2/README.md`
- 범위(운영자 결정 2026-12-08): 1:1 비용과 collective LP/ECMP 분석, transport 패킷 시뮬레이션. lossless deadlock(H4)과 1:1 슬라이스(RQ5)는 그 뒤에 한다. 시뮬레이터는 uet-htsim에 GraphSwitch를 더해 쓴다.

## 1. Phase 1·2에서 넘어온 것

- RNG의 모든 우위는 LP 최적 분할에서 나온다. ECMP 균등 분할에서는 RNG r이 LP의 3.6–12배이고, Figure 13과 장애 실험에서 fat-tree보다 나쁘다. fat-tree는 LP와 ECMP가 같다.
- 1:1 설계점(§7.4)은 대부분 LP로 확인한 적이 없다.
- fat-tree 비교는 병목 묶음 크기(pod 크기)에 민감하다. 이번에도 비교 대상의 구성을 명시하고 민감도를 함께 낸다.
- Phase 0 D2 제안을 따른다. RQ4가 중심이다. 트래픽은 ring all-reduce와 MoE all-to-all을 둘 다 쓴다. 1:1은 bisection이 아니라 LP r ≤ 1로 정의한다. D3에 따라 GPU 수준 direct-connect expander는 비교군에 넣지 않는다.

## 2. 데이터 구조

Phase 1·2의 endpoint는 ToR이었다. AI 패브릭에서는 GPU NIC이 endpoint이고 여러 NIC이 한 ToR(또는 rail leaf)에 붙는다. 이 연결을 별도 구조로 둔다.

```python
@dataclass(frozen=True)
class Attachment:
    gpus: int
    server: np.ndarray        # int32[G]. GPU가 속한 서버
    rail: np.ndarray          # int32[G]. 서버 안 NIC 번호(0..7)
    switch: np.ndarray        # int32[G]. NIC이 붙은 스위치 노드
    nic_capacity: float       # NIC 대역폭, 스위치 간 링크 용량 단위
    meta: dict                # 배치 방식: per_rack(서버의 NIC이 모두 같은 ToR) 또는 rail(NIC i가 rail i의 leaf)
```

- GPU 수준 트래픽은 (src GPU, dst GPU, 바이트) 목록이다. LP와 ECMP는 이것을 `Attachment`로 스위치 수준 수요로 모아 쓴다. 같은 스위치 안 트래픽은 패브릭을 지나지 않는다.
- 스위치의 endpoint 용량은 붙은 NIC 용량의 합이다. 1:1은 모든 순열 수요에서 LP r ≤ 1이다.
- htsim 쪽은 Python이 `Topology`, `Routing`, `Attachment`를 파일로 내보내고 C++ GraphSwitch가 읽는다. 형식은 P3-U3이 정하고 테스트로 고정한다.

P3-U0에서 고정한 모양(2026-12-08). 위 초안과 다른 곳은 이유를 함께 적는다. 코드는 `src/rnglab/attachment.py`, `collectives.py`, `aifabric.py`, `traffic.py`의 `GpuTraffic`다.

- **`Attachment`의 필드는 초안 그대로다.** 대신 GPU 번호를 서버 순서로 고정한다. GPU g는 서버 g // 8의 NIC g % 8이고 서버마다 NIC 수가 같다. 생성자가 `gpus`, `server`, `rail`의 일치를 검사한다. 그래서 collective 생성기는 서버 목록만으로 GPU 번호를 만든다. `gpus_per_server`, `servers`, `switch_capacity(n)`을 함께 쓴다. 생성자는 `per_rack(switches, servers_per_switch)`와 `rail(switches, servers_per_group)`이다.
- **GPU 수준 트래픽은 `traffic.GpuTraffic(src, dst, bytes, meta)`다.** 스위치 수준 `Traffic` 옆에 둔다. collective 하나 전체의 바이트다.
- **`attach(topo, att)`가 endpoint와 용량을 정한다.** NIC이 붙은 스위치가 endpoint이고 `capacity`는 NIC 용량의 합이다. 빌더(`aifabric.rail_fat_tree`, `aifabric.rng`)는 `(Topology, Attachment)`를 돌려주고 topology는 이미 attach된 상태다.
- **`switch_traffic(att, flows)`는 같은 서버 안 쌍도 뺀다.** 초안은 같은 스위치 안 쌍만 뺐다. 서버 안 GPU는 NVLink로 이어져 NIC을 쓰지 않는다. 빼지 않으면 rail 배치에서 서버 안 ring 홉이 rail을 바꿔 spine까지 간다. 같은 스위치 안 쌍은 NIC 부하에는 넣고 패브릭 수요에서 뺀다.
- **바이트는 가장 바쁜 NIC이 선로 속도로 돌도록 줄인다.** 송신과 수신 중 큰 쪽이고 NVLink 바이트는 넣지 않는다. 그래서 LP r는 패브릭이 전송을 NIC 한계보다 몇 배 늘리는지다. r ≤ 1이면 시간은 NIC이 정한다. GPU마다 같은 양을 보내는 순열에서는 스위치마다 NIC 용량 전부를 보내므로 `traffic.matchings(1)`과 같은 단위다. `meta["peak_nic_bytes"]`로 바이트와 시간을 되돌린다.
- **NIC 하나는 포트 하나, 링크 1이다.** 400G NIC을 400G 포트에 꽂는 경우다. `nic_capacity`는 필드로 두지만 빌더는 1만 쓴다.
- **1:1 시험 수요는 `collectives.switch_permutation`이다.** 스위치 순열을 GPU 순열로 펼친 것이다. 스위치 u의 j번째 NIC이 짝 스위치의 j번째 NIC으로 보낸다. 같은 rail 그룹의 leaf처럼 두 스위치가 서버를 공유하면 한 칸 돌려 NVLink 쌍을 피한다. 모으면 모든 스위치가 NIC 용량 전부를 다른 스위치 하나로 보낸다. 스위치 수준 수요가 배치와 무관하다.
- **ring all-reduce는 모든 단계를 합친 값이다.** NIC마다 채널 하나, 채널 c는 서버 안에서 NVLink로 GPU c, c+1, …를 돌고 서버 사이에서는 NIC c에서 다음 서버의 NIC c로 간다(PXN을 가정한 rail 정렬 [추론]). 2(N−1) 단계가 모두 같은 쌍과 바이트라 합쳐도 r가 같다. 바이트 합은 2(N−1)·size다.
- **MoE all-to-all은 expert 그룹 단위다.** `all_to_all(groups, size, skew, seed)`의 행 하나가 그룹 하나다. GPU 수만 개 전체를 한 그룹으로 두면 흐름이 N² 개라 메모리를 넘는다. skew = 0은 균등, skew = a는 그룹마다 무작위 순서의 Zipf 가중치 k^−a다. 그룹마다 바이트 합은 (E−1)·size로 skew와 무관하다. combine은 같은 흐름의 역방향이다.
- **parameter server**는 모델을 서버 k개에 고르게 나누고 worker마다 push와 pull을 size/k씩 한다. 합은 2·worker·size다.
- **잡 배치는 서버 단위다.** `place_job(servers, f, how, seed)`는 서버 round(f·S)개를 `contiguous`(0부터) 또는 `random`(seed 표본, 정렬)으로 고른다. GPU를 낱개로 흩지 않는다.
- **RNG 크기는 Model 7.3으로 고르고 LP로 확인한다.** `aifabric.rng_size`는 서버를 쪼개지 않고 단순 그래프가 되는 nics 중 종단 비율 (nics/d)·Model 7.3 ≤ 1인 p가 있는 가장 적은 ToR을 고른다. h = 2이고 p는 그 가장 작은 값과 p = d 둘 다 푼다. `model.design`은 서버 단위와 단순 그래프를 보지 않아 64포트 GPU 1,024개에서 n = 32, d = 32를 고르는데 그런 그래프는 없다. 결과가 1:1인지는 LP가 정하고, LP r ≤ 1인 최소 설계 찾기는 P3-U1이 한다.

## 3. 단위와 통과 기준

| 단위 | 만드는 것 | 통과 기준 |
|---|---|---|
| P3-U0 | `Attachment`, rail-optimized fat-tree 빌더, non-blocking RNG 설계(GPU 수 기준), collective 트래픽 생성기(ring all-reduce, all-to-all, parameter server), GPU→스위치 수요 집계 | 손으로 셀 수 있는 작은 경우의 스위치·링크 수와 수요 행렬. rail fat-tree가 `verify`를 통과하고 순열에서 LP r = 1. 생성한 collective의 바이트 합이 알고리즘 정의와 같음 |
| P3-U1 | 1:1 비용 비교 | 같은 GPU 수에서 RNG(LP r ≤ 1을 만족하는 최소 설계) 대 rail-optimized fat-tree의 스위치·링크 수. NIC 배치 두 가지. Phase 1의 §7.4 1:1 설계점을 LP로 확인(p_min과 p=d 둘 다). H2 판정 |
| P3-U2 | collective LP/ECMP | 같은 비용 또는 같은 GPU 수에서 ring all-reduce, MoE all-to-all, PS의 LP r와 ECMP r. 잡 크기 비율 f sweep(H1 교차점). clique/hubs/matchings 근사와 실제 행렬의 차이 |
| P3-U3 | uet-htsim 통합 | 고정 커밋을 `third_party/`에 받고 빌드. GraphSwitch가 Python이 내보낸 그래프와 Spraypoint 테이블(서버 포트는 spray, 패브릭 포트는 point)을 읽는다. 작은 그래프에서 긴 flow의 처리량이 ECMP 균등 분할 예측과 맞고, spray가 LP 쪽으로 다가가는지 확인 |
| P3-U4 | transport 실험 | 같은 토폴로지에서 (a) 단일 경로 RoCE, GPU 쌍당 QP 1/4/16 (b) flowlet (c) packet spray(oblivious, REPS). collective 완료 시간과 링크 부하 불균형. RNG 대 rail-optimized fat-tree. H3 판정 |

## 4. 규모

- 정적 분석(U1, U2)은 GPU 수천–수만 개, 스위치 수백–천 개. LP 크기는 Phase 1·2의 경험을 따른다(PDLP, 한 건 1시간 예산).
- 패킷 시뮬레이션(U4)은 작게 잡는다. 스위치 64–256개, GPU 수백–2천 개를 출발점으로 하고, U3에서 시뮬레이션 속도를 재서 정한다.
- 랜덤 요소는 seed를 기록하고 평균·최소·최대를 보고한다.

## 5. 순서와 병렬화

- **막는 단계**: P3-U0(정적 분석의 공통 구조)과 P3-U3(htsim 통합)은 서로 다른 파일을 쓰므로 병렬로 시작한다.
- **그 다음**: U1과 U2는 U0 뒤, U4는 U0과 U3 뒤다.
- **공유 상태**: U0 뒤 `Attachment`와 트래픽 생성기는 읽기 전용이다. htsim 내보내기 형식은 U3이 고정한다.
- **멈춤**: 브리프 7절. 결과가 방향부터 다르거나, LP가 예산을 넘거나, htsim이 Spraypoint를 표현하지 못하면 멈추고 보고한다.

## 6. 범위 밖

- deadlock 분석(H4)과 슬라이스(RQ5). 이번 범위 다음에 한다.
- 실제 RDMA 스택, NCCL 구현 세부. collective는 알고리즘 수준의 흐름으로 만든다.
- rail-only(Meta), OCS 재구성 패브릭, GPU 수준 direct-connect expander.

## 7. 추가 단위: 가중 분할 (2026-12-08, 운영자 결정)

| 단위 | 만드는 것 | 통과 기준 |
|---|---|---|
| P3-U5 | GraphSwitch에 가중 next-hop 선택을 더하고, LP 해에서 경로별 가중치(출발지 spray 분할과 목적지별 pointing 분할)를 뽑아 내보낸다. 행렬마다 LP를 푸는 oracle 가중치와, 행렬과 무관한 가중치 하나(예: 균등 all-to-all LP의 해)를 둔다 | 가중치 0/1이면 기존 GraphSwitch와 같은 결과(U3·U4 회귀). 작은 그래프에서 oracle 가중 분할의 링크 부하가 LP 해와 맞음. 비용 절감이 나는 설계(h=4)에서 oblivious, REPS, oracle 가중, 행렬 무관 가중의 완료 시간과 max-min 기준값. 판정 규칙(가중치가 필요한가, 부하 반응 분할로 충분한가)은 실행 전에 기록 |

## 8. 리뷰 뒤 방향 (2026-12-09)

외부 리뷰(`paper/paper-review.md`)의 M2가 맞았다. 패킷 시뮬레이션의 collective는 rail 안 트래픽이고, rail별 2계층 Clos(3G/P 스위치)가 세 규모 모두에서 가장 작은 1:1 RNG보다 싸다. 논문의 축을 비용에서 "쓸 수 있는 용량"으로 옮긴다.

**핵심 메시지**: 경로 다양성은 곧 쓸 수 있는 용량이 아니다. Clos는 단순한 ECMP로 쓸 수 있는 용량을 구조로 보장하고, RNG는 어떤 트래픽에도 쓸 수 있는 용량을 주지만 그것을 쓰려면 트래픽을 보는 경로 분할이 필요하다. 논문은 RNG와 Clos 중 하나를 밀지 않고, 트래픽의 rail 정렬, 스위치 포트 수 대비 규모(tier 경계), 라우팅의 지능, 장애와 증설에 따라 어느 쪽이 맞는지의 지도를 그린다.

**원칙**: RNG에 유리한 조건을 시험하되, 판정 기준을 실행 전에 등록하고 결과를 그대로 싣는다.

| 단위 | 내용 | 순서 |
|---|---|---|
| P3-U7 | 리뷰 검증: rail별 2계층 Clos 빌더와 3자 비용표, 탐색에 안 쓴 순열과 적대적 순열, 쌍별 min cut, 하한 n ≥ 3G/P, 탐색 최적성(한 단계 작은 n의 p 스캔), LP 해 품질 | 먼저 |
| P3-U8 | 규모 교차점: GPU 수와 포트 수에 따라 rail별 Clos가 3계층이 되는 경계(rail당 NIC > P²/2)를 넘으면 RNG가 다시 싸지는가. 닫힌 형태와 모델, 되는 크기는 표본 LP | U7과 병렬 |
| P3-U9 | 분산 가중치(distance-aware spray)와 민감도(링크 속도, 메시지 크기, 큐): 중앙 제어 없이 격차가 줄어드는가 | U7과 병렬 |
| P3-U10 | 장애 시 collective 완료 시간: rail별 Clos 대 RNG, 동기식 학습에서 가장 느린 채널 | U7 뒤 (rail별 Clos 빌더 필요) |
| v2 | 섞인 트래픽(rail을 넘는 스토리지, 체크포인트, 추론 트래픽)과 망 통합 비용 | 미룸 |

