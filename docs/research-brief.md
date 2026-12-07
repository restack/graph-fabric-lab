# graph-fabric-lab 연구 브리프

- 작성일: 2026-12-07
- 대상: 이 문서만 읽고 연구를 시작할 사람 또는 에이전트
- 한 줄 요약: AWS RNG(quasi-random flat fabric)의 핵심 결과를 독립적으로 재현하고, 같은 설계가 AI 학습 패브릭 조건에서도 성립하는지 검증한다.

## 0. 읽는 법

출처 태그를 문장 끝에 붙인다.

| 태그 | 뜻 |
|---|---|
| [논문] | arXiv 2604.15261v3 "RNG: Flat Datacenter Networks at Scale" |
| [발표] | Ratul Mahajan 발표 자막 (NANOG로 추정, 자막 표기는 "Anog") |
| [블로그] | Amazon Science "How flat is replacing fat in AWS data center networks" |
| [기사] | 2차 보도 (InfoQ 등) |
| [추론] | 이 브리프 작성 과정에서 나온 해석. 검증 대상 |
| [미확인] | 찾아봤지만 확인하지 못함 |

주의: [논문] 수치는 arXiv HTML을 구간별 요약 질의로 읽어 얻었다. PDF 원문과 직접 대조한 적이 없으므로 Phase 0에서 전부 대조한다.

## 1. 목표와 연구 질문

RNG는 일반 워크로드용 데이터센터 패브릭으로 설계·배치됐고, AI 학습 적용은 논문이 향후 과제로 남겼다. 이 프로젝트는 재현으로 도구를 만든 뒤 그 빈 부분을 다룬다.

- **RQ1 (재현)**: 공개된 설명만으로 그래프 생성, Spraypoint, oversubscription 계산을 재구성했을 때 논문 Figure 7, 11, 12, 13, 14가 재현되는가?
- **RQ2 (장애·증설)**: 랜덤 링크 장애에서 RNG의 oversubscription 분산이 fat-tree보다 작다는 발표 주장이 재현되는가? 노드 장애와 ShuffleBox 단위 상관 장애에서도 유지되는가?
- **RQ3 (AI 정적 분석)**: 1:1 non-blocking 조건에서 RNG의 스위치 절감은 얼마인가? 잡 크기 비율에 따라 rail-optimized fat-tree 대비 우열이 어디서 갈리는가?
- **RQ4 (AI transport)**: flow 단위 해싱인 Spraypoint 위에서 단일 경로 RoCE flow가 정적 용량 우위를 collective 완료 시간으로 바꿀 수 있는가? QP 수, flowlet multipath, packet spray에 따라 어떻게 달라지는가?
- **RQ5 (슬라이스)**: 하나의 RNG 안에 GPU 랙용 1:1 슬라이스를 구성할 수 있는가? 나머지 패브릭이 치르는 비용은 얼마인가?

## 2. 배경: RNG에 대해 확인된 것

### 2.1 개요

- RNG는 Resilient Network Graphs의 약자다. ToR끼리 직접 연결하는 flat, quasi-random 토폴로지이고 aggregation·spine 계층이 없다. [논문][발표]
- 2026년 4월부터 AWS 신규 데이터센터 대부분의 기본 설계다. [블로그] 대상은 non-GPU 빌드다. [기사]
- 배치 이력: 2024년 더블린 실험 패브릭 2개(ShuffleBox는 패치 패널로 에뮬레이션), 이후 스페인·독일 프로덕션 패브릭. [발표]

### 2.2 헤드라인 수치

| 수치 | 내용 | 출처 | 주의 |
|---|---|---|---|
| 69% | 스위치 수 감소 | [발표][블로그] | 비교 대상은 "이전 설계". 구성은 미공개 |
| 40% | 전력 감소 | [발표][블로그] | 발표는 달성한 것으로, 블로그는 전망치로 서술 |
| 27% | 비용 감소 | [발표] | 논문·블로그에서는 못 찾음 |
| 9–45% | 같은 oversubscription의 fat-tree 대비 절감(스위치 수 기준) | [논문 §1] | oversubscription에 따라 달라지고 규모·포트 수와는 무관하다고 주장. 어느 쪽이 9%인지 [미확인] |
| 45% | Figure 13 설정에서의 스위치 감소 | [논문] | 61.4K 서버, 960 ToR, worst-case 3:1 |
| 최대 30% | clique·hub 패턴에서 RNG 우위 | [논문] | 발표는 "최대 1/3", 블로그는 "최대 33% throughput" |

### 2.3 ShuffleBox

- 전원이 없는 수동 광학 장치다. 내부 배선은 결정적이고 모든 박스가 동일하다. [발표]
- 포트는 두 종류다. r-port는 ToR 쪽, c-port는 다른 ShuffleBox 쪽이다. 제약은 d_r × f_r = d_c × f_c이고 채택값은 d_r=32, f_r=4, d_c=4, f_c=32, 내부는 full bipartite shuffle이다. [논문]
- 무작위성은 두 곳에서만 나온다. ToR uplink와 r-port의 연결, 그리고 c-port끼리의 연결이다. [논문][발표]
- ShuffleBack은 남는 포트의 fiber pair를 되돌려 같은 방의 ToR끼리 연결한다. [논문][발표]
- 커넥터 7개를 넘는 경로는 비활성화한다. spectral gap은 제약 없는 랜덤 그래프와 같다고 주장한다. [논문]
- 증설은 방 단위로 패널을 추가하고, c-port 연결 일부를 재배치하고, 새 랙 uplink를 임의의 r-port에 연결하는 방식이다. [논문]
- 증설의 약점: 초기에는 uplink 일부가 유효한 인접을 만들지 못한다. 재배치는 트래픽이 흐르는 논리 링크를 끊는다. [논문 부록 A]
- 배치 시 오배선은 1.5% 미만이었다. [논문]

### 2.4 Spraypoint

- 목적지 t를 기준으로 나머지 노드를 레벨로 나눈다. [논문]
  - WP0(t): t의 모든 이웃
  - WP_l(t): WP_{l-1}의 각 노드에서 이웃 p개를 무작위로 고른 집합 (l = 1..ℓ)
  - IR(t): WP_ℓ의 이웃 중 앞 레벨에 없는 노드 (inner ring)
  - OR(t): 나머지 전부 (outer ring)
- ℓ = max(1, ⌈log_p(n / 2d²)⌉)이다. [논문] 현실적인 규모에서는 ℓ=1이다. [발표]
- Spray 단계: 출발 ToR이 목적지와 무관하게 이웃 하나를 ECMP 해싱으로 고른다. flow 단위 5-tuple 해싱이고, 패킷 복제나 패킷 단위 분산이 아니다. [발표] 논문은 "ECMP 해싱"이라고만 쓴다. [논문]
- Point 단계: OR → IR → WP1 → WP0 → t 순서로 전달한다. 스프레이 뒤에는 ring 구조를 거스를 수 없다. [발표]
- h는 스프레이 뒤에 무작위로 고르는 next hop 수다. [논문] 정확한 포워딩 규칙은 [미확인].
- 구현은 완전 분산 link-state 프로토콜이다. VRF 2개를 쓴다(서버 쪽 인터페이스는 spray, 패브릭 쪽 포트는 point 규칙). LPM 테이블과 ECMP 그룹 테이블만 쓰고 터널이나 소스 기반 포워딩은 필요 없다. [논문]
- k-shortest-paths를 못 쓰는 이유: n=10K, k=8, 4-라우터 경로 기준으로 라우터당 평균 약 320K 엔트리가 필요한데, 현재 스위치는 4–16K를 지원한다(20–80배 부족). [논문] 발표는 20–100배라고 말한다. [발표]
- 경로 길이: ToR 쌍 사이 경로가 길이 3과 4로 섞인다. 최악 길이는 대략 log_d n이고, n이 2만 근처까지 가야 5가 나온다. [발표]
- 길이 차이의 영향: 2홉 차이는 약 4.4µs이고 패킷 6개 정도의 큐잉이면 묻힌다. [논문] 단일 경로 transport는 경로 하나만 쓰므로 길이 차이를 겪지 않는다. [논문][발표]

### 2.5 모델과 평가 방법

- 설계 변수는 n(ToR 수), d(uplink 수), p, h다. Figure 11의 기본값은 n=1000, d=64, p=4, h=2다. [논문] 발표는 n, d, p 셋만 언급한다. [발표]
- oversubscription ratio r은 multi-commodity flow LP로 계산한다. 트래픽을 Spraypoint 경로 위로 분산시키고 링크 용량 제약 아래에서 r을 최소화한다. 논문 설정에서는 LP 한 건에 수 시간이 걸린다. [논문]
- r의 정의는 unit-capacity arc와 doubly stochastic demand matrix 기준이다. 최악의 경우는 permutation matrix다(Namyar et al. 인용). [논문 부록 G]
- 닫힌 형태 모델은 진짜 랜덤 그래프를 가정한다. ℓ=1 구간만 다루고, n=1K에서 d=20은 유효 구간 밖이다. 구간 밖에서는 완만하게 나빠진다고 주장한다. [논문 §7, 부록 C]
- 모델 검증에 EC2 530 processor-years를 썼다. [블로그]
- 트래픽 모델의 노드는 서버가 아니라 ToR이다. [논문]
  - random matching: 각 노드가 상대 하나에게 최대 속도로 전송. 설정당 100개
  - clique(f): 비율 f의 노드가 서로 교환
  - hubs(f): 비율 f의 노드가 나머지 전부와 송수신
  - matchings(f): 비율 f의 노드가 matching에 참여
  - 패턴과 f마다 랜덤 행렬 100개
- edge-disjoint path 수는 종단 쌍 사이의 min cut으로 잰다. [논문]

재현 대상:

| 대상 | 내용 | 설정 |
|---|---|---|
| Figure 7 | 경로 길이 분포, 모델 대 시뮬레이션 | n=1K, d=64, p 두 값 |
| Figure 11 | 토폴로지 변수별 oversubscription | 기본값에서 변수 하나씩 변화 |
| Figure 12 | edge-disjoint path 수의 CDF | RNG 대 k-shortest-paths(k=8, 64). 상한은 d=64 |
| Figure 13 | 트래픽 패턴과 활성 비율 f별 oversubscription | 61.4K 서버, 960 ToR, worst-case 3:1, 3-tier fat-tree 대비 |
| Figure 14 | 3-tier fat-tree 대비 스위치 감소 | oversubscription 수준별, 포트 수 2종(32와 128 언급) |
| Figure 15–18 | 증설 중 uplink 매칭 비율과 oversubscription | 방 10개 × ToR 100개 |
| 발표 그래프 | 랜덤 링크 장애 뒤의 oversubscription 분포 | 설정 [미확인]. 논문 v3에서는 못 찾음 |

구현 검증용 수치(부록 F.3, s-t min cut이 d에서 차지하는 비율). 원문 대조 필요:

| p \ h | 1 | 2 | 4 |
|---|---|---|---|
| 0 | 0.63 | 0.86 | 0.98 |
| d/4 | 0.53 | 0.75 | 0.75 |
| d/3 | 0.49 | 0.66 | 0.66 |
| d/2 | 0.39 | 0.50 | 0.50 |

### 2.6 알려진 약점

- fat-tree가 이기는 구간이 있다. clique·hub는 f<0.1에서 5–10%, matching은 f<0.4다. 저자들은 랙의 모든 서버가 동시에 움직일 때만 생기는 경우라 수용 가능하다고 본다. [논문] 발표자는 f가 클수록 현실적인 패턴이라고 본다. [발표]
- 지연: 기본 RNG의 one-way median은 8.4µs로 fat-tree의 7.1µs보다 15% 높다(홉 수는 4 대 6으로 더 적다). waypoint 편향 선택으로 0.3µs, 편향 배선으로 1µs를 더 줄여 비슷한 수준이 된다. 대가로 edge-disjoint path 수와 throughput이 줄어든다. [논문 부록 B]
- 장애 주입 실험은 논문에 없다. 장애 뒤 수렴 시간이 기존 프로토콜과 비슷하다는 언급만 있다. [논문] 발표에는 랜덤 링크 장애 그래프가 있다. [발표]
- 그래프가 랜덤이라 운영 소프트웨어가 더 필요하다. [발표 Q&A]

### 2.7 AI 워크로드와의 접점

- 논문은 대규모 AI 학습을 향후 과제로 둔다. 그런 워크로드는 rail-optimized fat-tree 같은 전용 토폴로지를 요구할 수 있다고 적는다. 논문의 대상은 다양한 워크로드가 섞인 멀티테넌트 데이터센터다. [논문 §2]
- 프로덕션 벤치마크는 multipath transport 기준이다. 송신 측이 데이터를 수십 개 flowlet으로 나눠 서로 다른 경로로 보낸다. [논문 §8] 프로토콜 이름은 논문에 없다. 자막의 "RRD"는 SRD로 추정한다. [추론]
- non-blocking RNG는 이미 있다. edge mesh는 non-blocking이고 server mesh는 최신 fat-tree와 같은 oversubscription이다. 목표가 달라서 별도 패브릭으로 짓는다. [논문]
- 슬라이싱: 랜덤 그래프는 내부에 다른 랜덤 그래프를 품고 있어 워크로드별로 oversubscription을 다르게 줄 수 있다. 아직 해 보지 않았다고 한다. [발표 Q&A]
- 고성능 워크로드에는 fat-tree를 과잉 구축하는 길도 있다고 언급한다. [발표]

## 3. 가설

전부 [추론]이고 검증 대상이다.

- **H1**: 저-f 열세 구간은 "거의 빈 공유 패브릭 위의 작은 잡"에 해당한다. 전용 AI 패브릭(f→1)은 RNG 우세 구간이다. 잡 크기 비율을 축으로 두면 교차점이 있다.
- **H2**: 1:1에서의 스위치 절감은 3:1의 45%보다 작다. Figure 14 재현으로 판정한다.
- **H3**: flow 단위 해싱과 단일 경로 RoCE 조합에서는 GPU 쌍당 flow 수가 적어 정적 용량 우위가 collective 완료 시간으로 이어지지 않는다. QP 수를 늘리거나 flowlet·packet spray를 쓰면 회복된다.
- **H4**: Spraypoint 경로 집합의 buffer dependency graph에 사이클이 있다. 있다면 PFC 기반 lossless 운용은 deadlock 대책이 필요하다. 정적 그래프 분석으로 판정할 수 있다.
- **H5**: 독립 랜덤 링크 장애에서는 RNG가 강하지만 ShuffleBox·패널 단위 상관 장애에서는 우위가 줄어든다.

보조 관찰: LP가 구하는 r은 Spraypoint 경로 위의 최적 분할이다. ECMP 균등 분할로 계산한 링크 부하는 LP 없이 바로 나온다. 두 값의 차이는 transport가 메워야 하는 몫이고 H3과 직접 연결된다. [추론]

## 4. 단계별 작업

### Phase 0. 원문 대조와 조사 (코드 없음)

1. 논문 PDF를 정독하고 2절의 [논문] 항목을 전부 대조한다. 틀린 항목은 고쳐서 보고한다.
2. 10절의 미확인 항목을 해소한다. 특히 Spraypoint 포워딩 규칙(h 포함), LP가 최적화하는 자유도, Figure 13의 fat-tree 구성, Figure 14의 1:1 지점.
3. 관련 연구를 조사한다. 질문은 "expander 또는 random graph 토폴로지를 AI 학습 패브릭에서 평가한 공개 연구가 있는가"다. 출발점은 11절.
4. 발표 영상에서 장애 그래프 슬라이드를 직접 보고 축과 설정을 기록한다.

완료 기준: 2절의 수정본, 미확인 항목별 결과(해소 / 여전히 미확인), 관련 연구 표, Phase 3 방향에 대한 한 단락 의견. 여기서 멈추고 확인받는다.

### Phase 1. 재현

1. **그래프 생성기**: (a) random regular graph, (b) ShuffleBox 제약을 넣은 quasi-random 그래프(방, 패널, r-port/c-port, ShuffleBack). 두 그래프의 spectral gap, 지름, 평균 경로 길이를 비교한다.
2. **Spraypoint**: 목적지별 레벨 분할과 포워딩 규칙을 구현한다. 경로 길이 분포를 구해 Figure 7과 비교한다.
3. **경로 다양성**: 종단 쌍별 min cut을 구해 Figure 12를 재현한다. 비교 대상은 ECMP shortest path, k-shortest-paths(k=8, 64). 2.5절의 F.3 표로 구현을 검증한다.
4. **포워딩 테이블 규모**: k-shortest-paths와 Spraypoint의 라우터당 엔트리 수를 세고 4–16K 한계와 비교한다.
5. **oversubscription**: (a) multi-commodity flow LP, (b) ECMP 균등 분할 부하. 둘 다 구현하고 Figure 11, 13, 14를 재현한다. fat-tree 비교 구현을 포함한다.
6. **닫힌 형태 모델**: 부록 G의 식을 구현하고 LP 결과와의 오차를 변수별로 분석한다.

완료 기준: Figure 7, 12가 논문과 같은 모양으로 나오고 F.3 표와의 차이가 ±0.05 이내다. Figure 13은 축소 규모에서 패턴별 우열 방향(고-f에서 RNG 우세, 저-f에서 fat-tree 우세)이 재현된다.

### Phase 2. 장애와 증설

1. 랜덤 링크 장애 비율별 oversubscription 분포를 구해 발표 그래프를 재현한다(fat-tree 대 RNG).
2. 장애 모델을 넓힌다: 노드 장애, ShuffleBox 단위, 패널 단위, 방 단위.
3. 장애 뒤 종단 쌍별 min cut 분포의 변화를 본다.
4. 증설: Figure 15–18을 재현한다. 재배치 때 끊기는 링크 수와 그 사이의 oversubscription 변화를 추가로 잰다.

완료 기준: 장애 모델별로 fat-tree와 RNG의 r 분포(평균, 최소, 최대) 표와 그림.

### Phase 3. AI 패브릭

시작 전에 Phase 0–2 결과를 놓고 범위를 다시 확인받는다.

1. **1:1 비용 비교**: non-blocking RNG와 rail-optimized fat-tree의 스위치·링크 수를 같은 GPU 수 기준으로 비교한다. GPU NIC을 ToR에 붙이는 방식(랙당 ToR 하나 / rail별 분산)을 변수로 둔다.
2. **collective 트래픽 행렬**: ring all-reduce, all-to-all, parameter-server형 패턴을 ToR 수준과 GPU 수준 행렬로 만든다. 잡 크기 비율 f를 sweep한다. clique/hub/matching 대응은 근사이므로 실제 행렬로 다시 잰다.
3. **transport 축**: 같은 토폴로지에서 (a) 단일 경로 flow, QP 수 1/4/16, (b) flowlet multipath, (c) packet spray를 비교한다. 지표는 collective 완료 시간과 링크 부하 불균형.
4. **lossless 분석**: Spraypoint 경로 집합에서 buffer dependency graph를 만들고 사이클을 탐지한다.
5. **슬라이스**: GPU 랙 부분집합에 링크를 예약해 1:1 슬라이스를 만들 때 필요한 uplink 분할과 나머지 패브릭의 r 변화를 잰다.

시뮬레이터: 정적 분석(1, 2, 4, 5)은 Phase 1 코드로 한다. 3번은 ASTRA-sim을 후보로 둔다. analytical, ns-3, htsim 백엔드가 있다. 임의 그래프와 커스텀 라우팅을 어디까지 지원하는지는 [미확인]이라 선택 전에 확인받는다.

## 5. 비교 기준과 지표

| 구분 | 내용 |
|---|---|
| 토폴로지 기준 | 3-tier fat-tree(논문 기준), rail-optimized fat-tree(AI 기준), random regular graph(ShuffleBox 제약 없는 이상형) |
| 라우팅 기준 | ECMP shortest path, k-shortest-paths(k=8, 64), Spraypoint |
| 정적 지표 | oversubscription ratio r(낮을수록 좋음, throughput은 1/r에 비례), min cut 분포, 경로 길이 분포, 라우터당 포워딩 엔트리, 스위치·링크 수 |
| 동적 지표 | collective 완료 시간, 링크 부하 불균형 |

규칙:

- 비교는 같은 서버(GPU) 수와 같은 worst-case oversubscription에서 한다. 논문과 같은 방식이다.
- 랜덤 요소가 있는 실험은 seed를 여러 개 쓰고 평균과 최소·최대를 함께 보고한다.
- 논문 수치와 비교할 때는 그림·절 번호를 붙인다.

## 6. 규모와 계산 예산

아래 값은 작성자가 임의로 정했다. 바꿔도 된다.

| 단계 | n | d | 용도 |
|---|---|---|---|
| S | 128 | 16 | 구현 검증, 전체 sweep |
| M | 512 | 32 | 경향 확인 |
| L | 1000 | 64 | 논문 설정. 표본 수를 줄여서 실행 |

- log_d n을 논문 설정(약 1.7)과 비슷하게 맞춘 조합이다.
- S, M은 닫힌 형태 모델의 유효 구간 밖일 가능성이 크다. S, M에서는 LP·시뮬레이션끼리 비교하고, 모델 오차 분석은 L에서 한다.
- Figure 13 전체는 LP 수천 건이다(패턴 3 × f 값 × 행렬 100 × 토폴로지 2). L에서는 점당 행렬 5–10개로 줄인다.
- LP 한 건의 예산은 단일 머신 1시간으로 둔다. 넘으면 7절에 따라 보고한다.
- 구현은 Python으로 시작한다. LP solver는 오픈소스(HiGHS 등)를 먼저 쓴다.

## 7. 멈추고 확인받을 조건

- Phase 0 완료 시.
- expander·random graph를 AI 학습 패브릭에서 이미 평가한 공개 연구를 찾은 경우. Phase 3 방향이 바뀔 수 있다.
- 논문만으로 Spraypoint 포워딩 규칙을 확정할 수 없는 경우. 해석안을 2개 이상 정리해 보고한다.
- 재현 결과가 논문과 방향부터 다른 경우. 원인 분석을 붙여 보고한다.
- LP 한 건이 예산을 넘는 경우. 규모 축소안이나 근사안을 제시한다.
- 유료 solver 라이선스나 클라우드 비용이 필요한 경우.
- Phase 3 시작 전, 그리고 패킷 수준 시뮬레이터 선택 전.

## 8. 산출물과 보고 형식

- `report.md`: 1절의 연구 질문에 대한 답을 맨 위에 두고 근거 표와 그림을 뒤에 붙인다.
- 재현 표: 그림별로 논문 값, 재현 값, 차이, 설정 차이.
- 코드: 그래프 생성, 라우팅, 분석, 실험을 각각 한 줄 명령으로 재실행할 수 있게 한다. 설정 파일, seed, 로그를 함께 남긴다.
- 모든 서술에서 직접 확인한 것과 추론한 것을 구분한다. "찾아봤지만 없었다"와 "찾아보지 않았다"도 구분한다.
- 논문 문장을 길게 옮기지 않는다. 수치와 절·그림 번호로 인용한다.

## 9. 범위 밖

- 실제 스위치, 광학 장치, 배선 구현
- 실제 RDMA 스택 실험 (rdma-fabric-lab의 범위)
- 라우팅 프로토콜 구현체(FRR 등) 수정
- 운영 도구(배선 검증, 유지보수 스케줄링)
- 비용의 금액 환산. 스위치·링크 수까지만 센다.
- Dragonfly, Slim Fly, Torus 등 다른 토폴로지. 프레임워크가 서면 이후에 추가한다.

## 10. 미확인 항목

찾아봤지만 확인하지 못한 것:

- 9–45% 절감 범위에서 어느 oversubscription이 9%이고 어느 쪽이 45%인지. 1:1에서의 절감 폭.
- 발표의 랜덤 링크 장애 그래프의 설정. arXiv v3에서는 이 그림을 찾지 못했다.
- h의 정확한 포워딩 의미와 point 단계의 세부 규칙.
- LP가 최적화하는 자유도(스프레이 분할까지 포함하는지).
- Figure 13 fat-tree의 구체 구성(포트 수, 어느 계층에서 oversubscribe하는지)과 저-f에서 fat-tree가 이기는 메커니즘.
- 69%, 40%, 27%의 비교 대상인 "이전 설계"의 구성.
- 논문의 코드·아티팩트 공개 여부. arXiv v3 본문과 부록에서는 언급을 찾지 못했다.
- Amazon의 multipath transport가 SRD인지. 논문은 이름을 밝히지 않는다.

찾아보지 않은 것:

- MoSE, ACOS의 본문. 검색 스니펫만 봤다.
- ASTRA-sim 각 백엔드의 임의 토폴로지·커스텀 라우팅 지원 범위.
- 발표 영상의 슬라이드. 자막만 봤다.
- UEC 계열 packet spray transport의 공개 시뮬레이터 현황.

## 11. 참고 자료

1차 자료:

- RNG: Flat Datacenter Networks at Scale (Bernardi, Mahajan, Seshadhri 외), arXiv 2604.15261v3, 2026-05-21. https://arxiv.org/abs/2604.15261
- How flat is replacing fat in AWS data center networks, Amazon Science. https://www.amazon.science/blog/how-flat-is-replacing-fat-in-aws-data-center-networks
- Ratul Mahajan 발표 "RNG: Flat Datacenter Networks at Scale". 자막 파일로 확인.

2차 보도:

- InfoQ. https://infoq.com/news/2026/06/aws-random-graph-data-center/
- Network World. https://www.networkworld.com/article/4181879/new-data-center-routing-design-cuts-aws-networking-energy-costs-by-40-amazon-claims.html

관련 연구 조사의 출발점(이번 검색에서 나온 것, 본문은 읽지 않음):

- MoSE: Mode-Switching Expander for Mixed LLM Training and Inference, arXiv 2609.39138. 학습 위주 모드에 random regular expander를 쓴다.
- ACOS: Arrays of Cheap Optical Switches, arXiv 2602.17449. OCS 재구성 대상에 random expander가 있다.
- Expander Datacenters: From Theory to Practice, arXiv 1811.00212.
- RDMA over Ethernet for Distributed Training at Meta Scale, SIGCOMM 2024. https://engineering.fb.com/wp-content/uploads/2024/08/sigcomm24-final246.pdf
- ASTRA-sim 문서. https://astra-sim.github.io/astra-sim-docs/
- IETF draft, AI fabric training benchmark. https://www.ietf.org/archive/id/draft-calabria-bmwg-ai-fabric-training-bench-01.html

작성자 기억에 의존한 것(이번에 열어보지 않음, 서지 확인 필요):

- Jellyfish (Singla et al., NSDI 2012)
- Xpander (Valadarsky et al., CoNEXT 2016)
- Beyond fat-trees without antennae, mirrors, and disco-balls (Kassing et al., SIGCOMM 2017)
- Namyar et al., 데이터센터 토폴로지의 throughput 분석 (SIGCOMM 2021). 논문이 worst-case 트래픽 행렬의 근거로 인용한다.
