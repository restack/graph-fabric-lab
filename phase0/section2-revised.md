# Phase 0. 브리프 2절 수정본

- 작성일: 2026-12-07
- 대상: `docs/research-brief.md` 2절(2.1–2.7). 브리프 원문은 고치지 않았다. 이 파일이 브리프 4절 Phase 0 완료 기준의 "2절의 수정본"이다.
- 근거 파일은 넷이다. `phase0/paper-crosscheck.md`, `phase0/paper-unknowns.md`, `phase0/talk-and-press.md`, `phase0/related-work.md`. 이 파일의 서술은 모두 이 넷 중 하나에서 왔고, 새로 조사한 것은 없다.
- 미확인 항목별 결과는 `phase0/unknowns.md`에 있다. 관련 연구 표와 Phase 3 의견은 `phase0/related-work.md` 1–2절에 있다.

## 읽는 법

바뀐 문장 끝에 표지를 단다. 표지가 없는 문장은 브리프와 같고, 원문 대조에서 일치 판정을 받았다.

| 표지 | 뜻 |
|---|---|
| `(수정: 파일 위치)` | 브리프 문장이 틀렸거나, 판단을 바꾸는 사실이 빠졌거나, 태그가 바뀌었다 |
| `(추가: 파일 위치)` | 브리프에 없던 항목이다 |
| `(충돌: 파일 위치)` | 자료끼리 서술이 다르다. 양쪽을 태그와 함께 적고 하나를 고르지 않는다 |

- 파일 위치의 C·E 번호는 `paper-crosscheck.md` 0절과 8절의 번호다. S 번호는 `paper-unknowns.md` 1.3절의 구현 선택지다.
- 태그는 브리프 0절을 따른다. [논문]에는 절·그림·부록과 PDF 쪽을 붙인다. "판독"은 그림을 픽셀 좌표로 읽은 값이다.
- [발표]는 이제 NANOG 98(Miami, 2026년 10월)의 Ratul Mahajan 발표 영상을 가리킨다. YouTube NANOG 채널 https://www.youtube.com/watch?v=AVKZmklWsAQ, 업로드 2026-10-30, 길이 35:05다. 본 발표는 01:03–27:10, Q&A는 27:20–34:56이다. 시각은 영상 기준 mm:ss다. [발표] (수정: talk-and-press 1)
- 자막의 "Anog"는 사회자가 말한 "NANOG"를 자동 자막이 잘못 받아 적은 것이다(00:19). [발표] (수정: talk-and-press 1)

## Phase 1 검증 기준의 변경 제안 (운영자 결정 대기, README D1)

브리프 Phase 1 완료 기준의 "F.3 표와의 차이 ±0.05"를 단측 기준으로 바꾸기를 제안한다. 근거는 둘이다. F.3 표는 시뮬레이션 값이 아니라 Lemma F.7의 한계식(bound)으로 계산한 모델 값이다. 논문 자신의 시뮬레이션도 이 기준을 통과하지 못한다. Figure 12의 Spraypoint 중앙값은 약 0.92d이고 표는 0.86d다. [논문 부록 F.2–F.3, p.23–24; Figure 12, p.11] (수정: paper-crosscheck C7, paper-unknowns 11절 1)

F.3 표는 모델 구현의 비교용으로 남기고, 시뮬레이션 값이 표보다 높게 나올 것을 예상한다. [추론] (수정: paper-unknowns 11절 1) 시뮬레이션 값이 한계식보다 높게 나오므로 F.3 값은 하한으로 읽는다. [추론] 제안하는 기준은 F.3 각 칸에서 재현 중앙값 ≥ 표 값 − 0.05이고, (p=0, h=2) 칸은 Figure 12 중앙값 약 0.92d와도 비교한다. 아래 2.5절 재현 대상 표의 Figure 12 행과 F.3 절은 이 제안을 적은 것이고, 확정은 운영자가 한다.

## 2. 배경: RNG에 대해 확인된 것

### 2.1 개요

- RNG는 Resilient Network Graphs의 약자다. [발표 07:47–07:52] 슬라이드 제목은 "RNG: ~~Random~~ Resilient network graphs"다. [발표] 논문 v3는 약어를 풀어 쓰지 않는다. [논문, 본문 검색 "Resilient" 0건] (수정: paper-crosscheck C3, talk-and-press 5)
- ToR끼리 직접 연결하는 flat, quasi-random 토폴로지이고 aggregation·spine 계층이 없다. [논문 초록 p.1, §4 p.3, §6 p.6][발표 32:02]
- 연결은 논리적으로 ToR–ToR이다. 물리적으로 라우터는 ShuffleBox에만 연결되고 라우터끼리 직접 연결되지 않는다. [논문 §6, p.6] (추가: paper-crosscheck 1절)
- 블로그 원문은 "By April 2026, quasi-random wiring became the default architecture for most new AWS data centers globally"다. "4월부터"보다 "4월까지 기본값이 됐다"가 원문에 가깝다. [블로그] (수정: talk-and-press 5)
- Network World는 "since April", InfoQ는 "the default in April 2026"으로 쓴다. [기사] 발표는 "starting earlier this year"(01:13)라고 말하고 슬라이드는 "Default for new fabrics"(21:23)다. [발표] (추가: talk-and-press 5)
- 논문은 "RNG is now the default datacenter network for most workloads at Amazon"이라고 쓴다. 시점과 non-GPU 한정은 논문에 없다. [논문 초록, p.1] (추가: paper-crosscheck 1절)
- 대상이 non-GPU 빌드라는 서술은 InfoQ에만 있다. InfoQ는 "the default for most new non-GPU AWS data center builds globally"라고 쓰고, GPU 클러스터에는 UltraServer 구조를 계속 쓴다고 쓴다. 근거 출처는 밝히지 않는다. [기사] (수정: talk-and-press 4, 5)
- 블로그, Network World, 발표, Amazon News 영상에는 non-GPU 한정이 없다. [블로그][기사][발표] 블로그는 고객 이점으로 "machine learning training job"을 든다. [블로그] 발표는 "most workloads"의 기본값이라고 말한다. [발표] (추가: talk-and-press 4)
- 배치 이력은 자료마다 다르다. (충돌: talk-and-press 5, paper-crosscheck C8)
  - 발표: 2022년 연구 시작. 2024년 더블린 실험 패브릭 2개(ShuffleBox 대신 패치 패널). 철거. 2025년 프로덕션 패브릭 2개(스페인 1, 독일 1). 이후 신규 패브릭의 기본값. [발표 21:23–22:22]
  - 블로그: 더블린의 첫 패브릭이 "at the end of 2024"에 "real production traffic"을 실었고, 이어 "two additional deployments"가 있었다. [블로그]
  - InfoQ: 아일랜드·독일·스페인의 "three deployments". [기사]
  - 논문: ShuffleBox를 패치 패널과 커스텀 ShuffleBack으로 에뮬레이션한 패브릭 2개(server mesh, edge mesh)가 프로덕션 워크로드를 나른다고 쓴다. 장소와 연도는 논문에 없다. [논문 §8, Figure 8, p.9]
  - 발표는 더블린 패브릭을 실험용이라 부르고 철거했다고 말한다. 블로그는 같은 시기 더블린 패브릭이 프로덕션 트래픽을 실었다고 쓴다. [발표][블로그] 네 파일로는 어느 쪽이 맞는지 정할 수 없다.
- 발표에만 있는 배경. (추가: talk-and-press 3)
  - 출발점은 Penrose tiling 구조였고, 물리 환경에 맞지 않아 접었다. [발표 06:08–06:49]
  - tree의 약점을 피하는 둘째 길로 OCS 같은 재구성 토폴로지를 검토했다. 상용이 아닌 하드웨어와 중앙 제어 평면이 필요해서 택하지 않았다. [발표 05:01–05:26]
  - 작은 패브릭에서도 이득이 있다. spine이 없어 최소 설치 규모가 작다. [발표 31:52–32:22]

### 2.2 헤드라인 수치

| 수치 | 내용 | 출처 | 주의 |
|---|---|---|---|
| 69% | 스위치 수 감소 | [발표][블로그][기사] | 발표는 "switches", 블로그는 "routers"다. 비교 대상은 발표가 "our older design"이라고만 말하고, 블로그·InfoQ·Network World는 쓰지 않는다. 구성은 다섯 자료(발표, 블로그, InfoQ, Network World, Amazon News 영상) 모두 밝히지 않는다. 논문에는 없다 [논문, 검색 "69%" 0건] (수정: talk-and-press 4·5, paper-crosscheck 2절) |
| 40% | 전력 감소 | [발표][블로그][기사] | 발표는 달성한 것("We are using 40% less power in the data center")으로, 블로그는 "network equipment electricity consumption"의 전망치("projects")로 쓴다. Network World 제목은 전력 소비를 "energy costs"로 바꿔 쓴다. 논문에는 없다 [논문, 검색 "40%", "power", "energy"] (수정: talk-and-press 4·5, paper-crosscheck 2절) |
| 27% | 비용 감소 | [발표] | 발표(01:57, 26:55, 슬라이드)에만 있다. 블로그, InfoQ, Network World, 논문에는 없다. 어떤 비용인지 발표도 말하지 않는다 (수정: talk-and-press 4) |
| 9–45% | 같은 oversubscription의 3-tier fat-tree 대비 스위치 수 감소 | [논문 §1 p.2, §9.4 p.12] | 9%는 1:1이고 서버 수가 non-blocking fat-tree 최대치일 때다(32포트 8192대 8.5%, 128포트 524K대 8.6%). 45%는 3:1이고 서버 수가 최대치의 25%·50%일 때다 [논문 Figure 14, p.12, 판독 ±0.5%p] (수정: paper-crosscheck C4). §1의 "규모·포트 수와 무관" 주장은 같은 논문 Figure 14와 어긋난다. 최대 규모에서 1:1은 20→8.5%, 2:1은 38→27%, 3:1은 45→42%로 떨어지고, 규모 무관은 7:1과 15:1에서만 성립한다 (수정: paper-crosscheck C5). 비용 척도는 스위치 수 비율이다. 트랜시버는 스위치 수에 비례한다고 보고 포함하고, 케이블·패치 패널은 제외한다 [논문 §9.4, p.12] (추가: paper-crosscheck 2절). 이 범위는 발표·블로그·Network World에 없고 InfoQ만 인용한다 (추가: talk-and-press 4) |
| 45% | Figure 13 설정에서의 스위치 감소 | [논문 §9.3 p.11, Figure 13 캡션 p.12][발표 24:23–24:35] | 61.4K 서버, 960 ToR, worst-case 3:1. 발표도 같은 수치와 3:1 조건을 말한다 (추가: talk-and-press 4) |
| 최대 30% | clique·hub 패턴에서 RNG 우위 | [논문 §9.3, p.11] | 논문은 "30%"가 어떤 척도인지 쓰지 않는다. 그림 판독으로는 r 차이가 더 크다. clique f=0.9에서 RNG 1.82 대 fat-tree 2.92(r 38% 낮음), hubs f=0.5에서 1.50 대 2.52(40% 낮음) [논문 Figure 13, p.12, 판독 ±0.05] (수정: paper-crosscheck 2절). 발표는 "up to a third, like for hubs"(24:35–24:42), 블로그와 InfoQ는 "up to 33% better throughput", Network World는 "up to"를 뺀 "33% better throughput"이다 [발표][블로그][기사]. 30%와 33%가 같은 격차인지는 어느 자료에도 없다 (충돌: talk-and-press 4, paper-crosscheck 2절) |

Figure 14 막대 판독값. 3-tier fat-tree 대비 스위치 감소율(%)이다. [논문 Figure 14, p.12, 판독 ±0.5%p] (추가: paper-unknowns 5.1)

| 포트 | 서버 | 1:1 | 2:1 | 3:1 | 7:1 | 15:1 |
|---|---|---|---|---|---|---|
| 32 | 2048 | 20.0 | 38.2 | 45.4 | 39.1 | 36.1 |
| 32 | 4096 | 20.0 | 33.2 | 45.4 | 39.1 | 36.1 |
| 32 | 8192 | 8.5 | 27.2 | 41.7 | 39.1 | 36.1 |
| 128 | 131K | 20.0 | 37.1 | 45.4 | 39.1 | 36.1 |
| 128 | 262K | 20.0 | 37.2 | 45.4 | 39.1 | 36.1 |
| 128 | 524K | 8.6 | 30.4 | 40.7 | 39.1 | 36.1 |

- 서버 수의 최대치는 non-blocking 3-tier fat-tree의 한계 k³/4(8192, 524,288)이고, 나머지 두 값은 그 50%와 25%다. [논문 §9.4, p.12] (추가: paper-unknowns 5.1)
- 2:1은 32·128포트로 정확히 만들 수 없어서 포트를 3분할한다고 가정한다. [논문 §9.4, p.12] (추가: paper-unknowns 5.1)
- 두 토폴로지 모두 ToR은 oversubscribe하지 않는다. [논문 §9.4, p.12] (추가: paper-crosscheck 5절)
- 논문은 1:1 감소가 낮은 이유로 non-blocking fat-tree가 용량을 버리지 않는다는 점을 든다. 1:1의 감소분은 주로 RNG의 짧은 경로에서 나온다고 쓴다. [논문 §9.4, p.12] (추가: paper-unknowns 5.1)
- Figure 14는 LP 결과가 아니라 Model 7.3과 스위치 수 산술로 보인다. fat-tree는 FT(s, P, r) = (s/P)·(3 + 2/r)로 세고, RNG는 d를 P/2부터 올리면서 Model 7.3 조건을 처음 만족하는 d를 쓰면 30개 막대가 모두 0.1%p 안에서 맞는다. 이 해석은 h=2 고정, ECMP 메모리 무시, regime 제약 미적용을 가정한다. [추론, 스크래치 계산] (추가: paper-unknowns 5.2)

### 2.3 ShuffleBox

- 전원이 없는 수동 광학 장치다. [논문 초록 p.1, §6 p.6][발표 10:17–10:23] (수정: 논문 근거 추가, paper-crosscheck 3절)
- 내부 배선은 결정적이다. [발표 30:28–30:34] 논문은 ShuffleBox 설정을 하나만 쓰므로 모든 박스가 같다고 본다. "모든 박스 동일"이라는 문장은 논문에 없다. [논문 §6, p.6][추론] (수정: paper-crosscheck 3절)
- 포트는 두 종류다. r-port는 ToR 쪽, c-port는 다른 ShuffleBox 쪽이다. 제약은 d_r × f_r = d_c × f_c이고 채택값은 d_r=32, f_r=4, d_c=4, f_c=32, 내부는 full bipartite shuffle이다. [논문 §6, Figure 4, p.5–6]
- f_r=4는 400G 포트의 breakout lane 수다. 라우터 uplink 하나가 lane 하나이고 FP 하나다. [논문 §4 p.3, §6 p.6] (추가: paper-crosscheck 3절)
- 무작위성은 두 곳에서만 나온다. ToR uplink와 r-port의 연결, 그리고 c-port끼리의 연결이다. [논문 §6 p.6, 부록 A p.15][발표 30:55–31:34]
- 같은 §6의 "Resulting graphs" 문단은 "deterministic router-to-ShuffleBox connections"라고 써서 무작위 r-port 배정과 충돌한다. [논문 §6, p.7] Phase 1 생성기는 무작위 r-port 배정을 따른다. [추론] (추가: paper-crosscheck 3절, E9)
- ShuffleBack은 자료마다 다르게 설명된다. (충돌: paper-crosscheck C2, talk-and-press 5)
  - 논문: 두 종류다. c-port ShuffleBack은 같은 ShuffleBox(같은 방)의 r-port FP 쌍을 잇는다. r-port ShuffleBack은 c-port FP 쌍을 잇고, 다른 방 패널을 거쳐 들어온 두 ToR을 연결한다. 이 두 ToR은 다른 방일 수도 같은 방일 수도 있다. [논문 §6, Figure 6, p.6]
  - 발표: 남는 포트의 fiber pair를 되돌려 같은 방의 ToR끼리 연결한다. [발표 12:15–12:42]
  - 브리프 문장은 발표와 맞고 논문과는 맞지 않는다. talk-and-press는 발표 기준으로 일치, paper-crosscheck는 논문 기준으로 수정 판정을 냈다.
- 패널마다 c-port 약 (R−1)·C·d_c/R개를 다른 패널에 연결하고, 나머지는 c-port ShuffleBack으로 쓴다. [논문 §6, p.6] (추가: paper-crosscheck 3절)
- 커넥터 7개를 넘는 경로는 비활성화한다. [논문 §6, p.6] 커넥터를 세는 규칙은 논문에 없다. [논문] (추가: paper-crosscheck 3절)
- spectral gap은 제약 없는 랜덤 그래프와 같다고 주장한다. 수치나 그림은 없다. [논문 §6, p.7] (수정: paper-crosscheck 3절)
- 증설은 방 단위로 패널을 추가하고, c-port 연결 일부를 재배치하고, 새 랙 uplink를 임의의 r-port에 연결하는 방식이다. [논문 §6 p.6, 부록 A p.15] 발표도 증설 때 c-port 사이 연결을 바꾼다고 말한다. [발표 32:38–33:00]
- 블로그는 증설을 다르게 쓴다. "When a new rack arrives, a technician plugs its router into an available port on the local ShuffleBox. No rewiring elsewhere." [블로그] 블로그 문장은 랙 추가만 설명하고 방 단위 증설의 재배치를 뺀 것으로 읽힌다. [추론] Phase 2의 재배치 측정은 논문과 발표를 근거로 삼는다. (충돌: talk-and-press 6)
- 증설의 약점: 초기에는 uplink 일부가 유효한 인접을 만들지 못한다. 재배치는 트래픽이 흐르는 논리 링크를 끊어 drain한다. [논문 부록 A, p.15]
- 방 2를 연 직후 매칭 비율이 내려가지만 최저점은 90% 이상이고, 방 3부터는 영향이 미미하다. [논문 부록 A.1, Figure 15, p.15] throughput 저하는 방 1에서만 보인다. [논문 Figure 16, p.16] 재배치 한 번의 영향 단위는 r-port 4링크, c-port 32링크다. [논문 부록 A, p.15] (추가: paper-crosscheck 3절)
- 배치 시 오배선은 1.5% 미만이었다. [논문 §8, p.9] 자기 루프 확률은 무시할 만하다. [논문 각주 6, p.6] (추가: paper-unknowns 6.2)
- InfoQ는 ShuffleBox가 "add no latency, consume no power, and introduce no failure mode"라고 쓴다. [기사] 다른 자료에는 없는 주장이다. 광섬유 경로가 길어지는 만큼 전파 지연은 생긴다. [추론] (추가: talk-and-press 6)

### 2.4 Spraypoint

- 목적지 t를 기준으로 나머지 노드를 레벨로 나눈다. [논문 §5, p.4]
  - WP0(t): t의 모든 이웃
  - WP_l(t): WP_{l-1}의 각 노드에서 이웃 p개를 무작위로 고른 집합 (l = 1..ℓ). 앞 waypoint 레벨의 노드와 t 자신은 후보에서 빠진다. [논문 §5, p.4] (수정: paper-crosscheck 4절)
  - IR(t): WP_ℓ의 이웃 중 앞 레벨에 없는 노드 (inner ring)
  - OR(t): 나머지 전부 (outer ring)
- ℓ = max(1, ⌈log_p(n / 2d²)⌉)이다. 이 ℓ이면 |WP_ℓ ∪ IR| ≥ n/2다. [논문 §5 p.5, 부록 E.1 p.20] (추가: paper-crosscheck 4절)
- §7의 regime (ii)는 p ≥ (n/d²)^{1/ℓ}이고 "§5에서 이 기준으로 ℓ을 정했다"고 쓰지만 두 식은 2배 다르다. ℓ=1 영역에서는 영향이 없다. [논문 §5 p.5, §7 p.7] (추가: paper-crosscheck E5)
- 현실적인 규모에서는 ℓ=1이다. 논문은 "ℓ=1 suffices for n=10K and typical values of d and p"라고 쓴다. [논문 §7, p.7] 발표는 레벨 수를 직접 말하지 않고 "You are not going to need an outer outer ring"이라고 말한다. [발표 15:06–15:17] (수정: 논문 근거 추가, paper-crosscheck 4절, talk-and-press 5)
- n=1000, d=64에서는 p ≥ 1이면 ℓ=1이다. d=64, p=4에서 ℓ=2가 되려면 n > 2d²p = 32,768이어야 한다. 브리프 6절의 S, M, L 규모는 모두 ℓ=1이다. [추론] (추가: paper-unknowns 1.1)
- Spray 단계: 출발 ToR이 목적지와 무관하게 이웃 d개 전부를 후보로 두고 ECMP 해싱으로 하나를 고른다. s와 t가 이웃이어도 스프레이한다. [논문 §5, p.4] (수정: 논문 근거 추가, paper-crosscheck 4절)
- 서버 쪽 VRF가 모든 패브릭 인터페이스로 스프레이한다. 같은 라우터의 서버로 가는 트래픽만 예외다. [논문 §5, p.5] (추가: paper-crosscheck 4절)
- 해싱 단위는 자료마다 표현이 다르다.
  - 발표: flow 단위 5-tuple 해싱이고 패킷 복제나 패킷 단위 분산이 아니다. [발표 15:51–16:07]
  - 논문: 단일 경로 TCP는 ECMP로 경로 하나를 고른다. multipath 프로토콜은 ECMP가 쓰는 헤더를 바꿔 여러 경로를 쓴다. [논문 §5, p.5] production transport는 flowlet hash로 경로를 고른다. [논문 §8, p.9] "5-tuple"이라는 단어는 논문에 없다. [논문] (수정: paper-crosscheck 4절)
  - InfoQ가 인용한 Reddit 댓글은 스프레이를 패킷 복제("packet copies")로 설명한다. [기사] 발표는 복제가 아니라고 말한다. [발표 15:51] (충돌: talk-and-press 6)
- 스프레이는 VLB와 비슷하지만 이웃만 쓰고, 목적은 source fan-out이다. [논문 각주 4, p.4] (추가: paper-unknowns 9)
- Point 단계: 스프레이 뒤 모든 노드 u는 아래 규칙을 따른다. [논문 §5, p.4] (수정: 브리프의 [미확인] 해소, paper-crosscheck 4절, paper-unknowns 1.1)
  1. u ∈ WP0(t): t로 보낸다.
  2. u ∈ WP_l(t), l ≥ 1: WP_{l−1}(t)에서 무작위로 고른 이웃 h개 중 하나로 ECMP. 후보는 u를 고른 WP_{l−1} 노드 하나가 아니라 u의 WP_{l−1} 이웃 전부다. h개를 고를 수 없으면 가능한 만큼 고른다. [논문 부록 F, Definition F.1, p.22]
  3. u ∈ IR(t): WP_ℓ(t)에서 무작위로 고른 이웃 h개 중 하나로.
  4. u ∈ OR(t): IR(t) 노드까지 최단 경로를 가진 이웃 중 무작위로 고른 h개 중 하나로.
- 스프레이 뒤에는 ring 구조를 거스를 수 없다. Figure 3의 o1은 WP0 노드 v2와 이웃이지만 r6, w5, v3를 거친다. [논문 Figure 3, p.4][발표 16:25–16:36] (수정: 논문 근거 추가, paper-crosscheck 4절)
- h는 스프레이 뒤 각 노드의 eligible next hop 수다. [논문 §5, p.4] 포워딩 규칙은 위 네 규칙으로 정해진다. 논문만으로 정해지지 않는 구현 선택지 S1–S6이 남는다. 목록과 기본값은 `phase0/unknowns.md` 끝에 있다. (수정: paper-crosscheck 4절, paper-unknowns 1.3)
- 스프레이된 패킷이 출발지로 돌아오면 출발지도 포인팅 규칙을 따른다. 패브릭 쪽 VRF 덕분에 출발지 재방문은 최대 한 번이다. [논문 §5, p.4–5] (추가: paper-unknowns 1.1)
- waypoint는 공유 키의 결정적 해시로 고른다. 그래서 모든 노드가 같은 레벨을 계산하고 포인팅 그래프에는 루프가 없다. [논문 §5, p.5] (추가: paper-unknowns 1.1)
- 구현은 완전 분산 link-state 프로토콜이다. VRF 2개를 쓴다(서버 쪽 인터페이스는 spray, 패브릭 쪽 포트는 point 규칙). LPM 테이블과 ECMP 그룹 테이블만 쓰고 터널이나 소스 기반 포워딩은 필요 없다. [논문 §5, p.5]
- ECMP 메모리는 목적지별 그룹이면 O(nh), d^h개 그룹을 미리 정의하면 O(h·d^h)다. 128포트에서 d≈64면 h=2가 항상 가능하다(h·d^h ≈ 8K). 계산량은 O(n²d)다. [논문 §5, p.5] (추가: paper-crosscheck 4절)
- k-shortest-paths를 못 쓰는 이유: n=10K, k=8, 4-라우터 경로 기준으로 라우터당 평균 약 320K 엔트리가 필요한데, 현재 스위치는 4–16K를 지원한다. k-shortest-paths는 터널이나 소스 기반 포워딩도 필요하다. [논문 §3, p.3]
- 부족 배수는 자료마다 다르다. 논문과 블로그는 20–80배("20 to 80 times")다. [논문 §3, p.3][블로그] 발표는 "about 20 to 100x"라고 말한다. [발표 14:02–14:09] (수정: 블로그 추가, talk-and-press 3)
- 경로 길이는 자료마다 다르게 설명된다. (충돌: paper-crosscheck 4절, talk-and-press 5)
  - 발표: ToR 쌍 사이 경로가 길이 3과 4로 섞인다. 최악 길이는 대략 log_d n이고, n이 2만 근처까지 가야 5가 나온다. [발표 28:41–30:04]
  - 논문: 길이는 스프레이된 이웃의 레벨로 정해진다. t면 1, WP_i면 i+2, IR이면 ℓ+3, OR이면 ℓ+4다. [논문 부록 E.2, Theorem E.4, p.21] ℓ=1이면 최대 길이는 5이고, 5홉은 무시할 만하다(n=1K, d=64, p=2에서 0.0003). [논문 §7.2, p.7]
  - "log_d n"과 "2만"은 논문에 없다. 논문 식으로는 최대 길이가 ℓ+4이고, d=64, p=4에서 ℓ은 n > 32,768일 때 2가 된다. [추론]
- h는 경로 길이에 영향이 없다. [논문 §7.2, p.8] (추가: paper-crosscheck 5절)
- 평균 홉 수는 tree보다 random graph에서 낮다. [발표 28:02–28:06] (추가: talk-and-press 3)
- 길이 차이의 영향: 2홉 차이는 최대 약 4.4µs이고 패킷 6개 정도의 큐잉이면 묻힌다. 가정은 300m DC, 100G, 9KB 패킷 0.7µs, 홉당 전파 1.5µs다. [논문 §5, p.5] (수정: "최대" 차이임을 명시, paper-crosscheck 4절)
- 단일 경로 transport는 경로 하나만 쓰므로 길이 차이를 겪지 않는다. [논문 §5, p.5][발표 29:03–29:15]

### 2.5 모델과 평가 방법

- 설계 변수는 n(ToR 수), d(uplink 수), p, h다. Figure 11의 기본값은 n=1000, d=64, p=4, h=2다. [논문 Figure 2 p.4, §9.1 p.10] 발표는 n, d, p 셋만 언급한다. [발표 19:02–19:19]
- 논문은 이 기본값이 100G uplink로 서버 64K대, oversubscription 3.25라고 쓴다. [논문 §9.1, p.10] Figure 11의 RNG 기본값 점은 네 패널 모두 약 3.31–3.34다. [논문 Figure 11, p.11, 판독] (추가: paper-crosscheck 5절, E6)
- oversubscription ratio r은 multi-commodity flow LP로 계산한다. 각 flow의 트래픽은 Spraypoint 경로들에 퍼지고, LP는 링크 용량 제약 아래에서 r을 최소화한다. 논문 설정에서는 LP 한 건에 수 시간이 걸린다. [논문 §9.1, p.10]
- 행렬 하나의 r은 모든 송신자가 자기 최대 속도의 1/r 이상을 링크 혼잡 없이 보낼 수 있는 값이다. 가장 막힌 flow가 r을 정하므로 maximum concurrent flow다. [논문 §9.1, p.10] (추가: paper-unknowns 2.1)
- 논문은 LP가 Spraypoint 경로 사이의 분할을 고른다고 쓰지 않는다. [논문] (수정: paper-unknowns 2.2)
- 분할을 LP 변수로 본다. 분할이 ECMP 균등으로 고정되면 최소화할 변수가 없고 r이 링크 부하 최댓값에서 바로 나와 수 시간이 걸릴 이유가 없다. 모델도 최적 흐름을 가정한다(Lemma G.2의 "optimal flow"). [논문 Lemma G.2, p.24][추론] (수정: paper-unknowns 2.2)
- 그러면 논문의 r은 Spraypoint 경로 집합 안에서 최적 분할을 가정한 낙관값이다. ECMP 균등 분할의 부하는 논문 어디에도 없다. 브리프 3절의 보조 관찰은 논문에 없는 새 측정이다. [추론] (추가: paper-unknowns 2.2, 11절 4)
- r의 정의는 unit-capacity arc와 doubly stochastic demand matrix 기준이다. 간선마다 방향별 arc 2개를 두고 각 용량은 1이다. 최악의 경우는 permutation matrix다(Namyar et al. Theorem 2.1 인용). [논문 부록 G, Definition G.1, p.24; 부록 G.1, p.24; §9.1, p.10]
- 모델은 무작위 permutation의 평균을 분석한다. 모든 permutation에 union bound를 걸 수 있을 것이라고 논증하지만 증명하지는 않는다("could union bound"). [논문 부록 G.1, p.24–25] (추가: paper-unknowns 2.4)
- 경로 집합이 쌍마다 고정된 제한 라우팅에서도 permutation이 worst다. doubly stochastic 행렬은 permutation의 볼록 결합(Birkhoff–von Neumann)이기 때문이다. 그래서 Spraypoint로 제한한 LP에도 Namyar의 결론을 쓸 수 있다. [추론] (추가: paper-unknowns 2.4)
- 닫힌 형태 모델은 configuration model의 랜덤 d-정규 그래프를 가정한다. [논문 §7 p.7, 부록 D p.19] 경로 길이 모델은 일반 ℓ을, edge-disjoint path와 oversubscription 모델은 ℓ=1만 다룬다. [논문 §7 p.7, 부록 F p.22, 부록 G.1 p.24] (수정: 위치 보충, paper-crosscheck 5절)
- 유효 구간은 2(ln n + 5) ≤ d ≪ n, p ≥ (n/d²)^{1/ℓ}, h ≪ d다. [논문 §7 p.7, 부록 C p.18] n=1K에서 d=20은 유효 구간 밖이고, 구간 밖에서는 완만하게 나빠진다고 주장한다. [논문 §9.1, p.10] (수정: 위치 보충, paper-crosscheck 5절)
- 부록 G.2의 μ5 식은 σ4를 쓰는데 오타다. §7.3의 σ5가 맞다. 기본값에서 §7.3 식은 3.271로 Figure 11 모델 곡선과 맞고, 부록 식은 2.84로 어느 곡선과도 맞지 않는다. [논문 §7.3 p.8, 부록 G.2 p.27][추론, 스크래치 계산] (추가: paper-crosscheck E1)
- Figure 11 n 패널의 모델 곡선은 §7.3 식과 n=500에서 +0.14, n=4000에서 −0.08 어긋난다. d, p, h 패널은 ±0.03 안에서 맞는다. 원인은 논문에 없다. [논문 Figure 11, p.11][추론, 스크래치 계산] (추가: paper-crosscheck E8)
- Model 7.3의 r은 mesh 계층 값이다. 서버 간 값은 ToR 계층 비율 (P−d)/d를 곱한다. [논문 §7.3–7.4, p.8] (추가: paper-unknowns 3.2)
- 모델 검증에 EC2 530 processor-years를 썼다. [블로그] 이 수치는 논문에 없다. [논문, 검색 "processor", "years", "EC2" 0건] (수정: paper-crosscheck 5절)
- 트래픽 모델의 노드는 서버가 아니라 ToR이다. ToR이 패브릭에 더 큰 부하를 준다고 Namyar를 인용한다. [논문 §9.3, p.11]
  - random matching: 각 노드가 상대 하나에게 최대 속도로 전송. 설정당 100개를 만들고 가장 나쁜 값으로 oversubscription을 추정한다고 쓴다. [논문 §9.1, p.10] 같은 쪽의 Figure 11 설명은 "선은 r의 최솟값, 그림자는 최댓값"이라고 써서 앞 문장과 어긋난다. 분산이 거의 0이라 판독에는 영향이 없다. (추가: paper-crosscheck 5절, E11)
  - clique(f): 비율 f의 노드가 서로 교환
  - hubs(f): 비율 f의 노드가 나머지 전부와 송수신
  - matchings(f): 비율 f의 노드가 matching에 참여
  - 패턴과 f마다 랜덤 행렬 100개
  - 각 행렬의 flow 크기는 모두 같고 행·열 합은 노드의 로컬 용량이다. 그래서 non-blocking에서는 모든 행렬을 라우팅할 수 있다. r은 행렬별로 구하고 worst-case가 아니다. [논문 §9.3, p.11] (추가: paper-crosscheck 5절)
  - Figure 13의 fat-tree는 최단 경로 라우팅을 쓴다. [논문 §9.3, p.11] (추가: paper-unknowns 2.3)
- edge-disjoint path 수는 종단 쌍 사이의 min cut으로 잰다(Menger 인용). [논문 §9.2, p.10]
- 블로그는 Spraypoint가 "standard shortest-path routing techniques"보다 "nearly twice as many independent paths"를 준다고 쓴다. [블로그] 발표 그래프로는 64-shortest의 약 2배, 8-shortest의 10배 이상이다. [발표 17:02–17:54, 판독] 블로그의 "standard shortest-path"가 무엇인지는 쓰여 있지 않다. (추가: talk-and-press 6)

재현 대상:

| 대상 | 내용 | 설정 |
|---|---|---|
| Figure 7 | 경로 길이 분포, 모델 대 시뮬레이션 | n=1K, d=64, p=2와 16 [논문 §7.2, Figure 7, p.7] (수정: p 값 명시, paper-crosscheck 5절). 그래프 인스턴스 수와 목적지 전수 여부는 논문에 없다 (추가: paper-unknowns 8) |
| Figure 11 | 토폴로지 변수별 oversubscription | 기본값에서 변수 하나씩 변화. 판독 범위는 n 500–4000(250 간격 15점), d ∈ {20, 24, 28, 32, 40, 48, 56, 64, 72, 80, 88, 96}, p ∈ {1, 2, 4, 8, 16, 32}, h ∈ {1, 2, 4, 8, 16} [논문 Figure 11, p.11, 판독] (추가: paper-unknowns 8). 모델 구현 검증은 d, p, h 패널로 한다 (추가: paper-unknowns 11절 7). 발표 20:41–21:18의 그래프는 논문 Figure 11의 n 패널과 같은 그림이다. 눈금 표시는 1000–4000이지만 첫 점은 n=500이고 그 점의 RNG 값이 약 3.06이다. talk-and-press와 paper-unknowns의 판독은 서로 맞는다 [발표 21:00 프레임][논문 Figure 11, p.11] (판정: 운영자 세션에서 [발표 21:00](https://www.youtube.com/watch?v=AVKZmklWsAQ&t=1260s)의 캡처 `sources/talk/slides/2100-models-predictable-design.png`(로컬, 미배포)와 PDF p.11을 대조) |
| Figure 12 | edge-disjoint path 수의 CDF | n=1000, d=64, p=4, h=2. RNG 대 k-shortest-paths(k=8, 64). k=64는 자원을 8배 쓴다. 상한은 d=64. 대응 oversubscription은 8-shortest 21.3, 64-shortest 4.7, Spraypoint 3.25 [논문 §9.2, p.10–11] (추가: paper-crosscheck 5절). 본문의 "절반의 쌍에서 60개 넘게"와 달리 판독 중앙값은 약 58.6이다 (추가: paper-crosscheck E7). Phase 1 경로 다양성 검증의 기준이다. 목표값은 아래 표 (수정: paper-unknowns 11절 1) |
| Figure 13 | 트래픽 패턴과 활성 비율 f별 oversubscription | 61.4K 서버, 960 ToR, worst-case 3:1 [논문 §9.3, p.11]. 논문은 Figure 13 fat-tree의 계층 수를 쓰지 않는다. 브리프의 "3-tier"는 Figure 14 설정에서 옮겨 온 것이다 (수정: paper-crosscheck C6). 스위치 수가 45%와 맞는 구성은 128포트 3-tier이고 aggregation에서 3:1이다(FT-A, 960 + 640 + 160 = 1760대) [추론] (추가: paper-unknowns 4.2). RNG의 p, h는 논문에 없다. n=960, d=64, h=2에서 worst-case 3:1을 맞추려면 p ≥ 14가 필요하다. 기본값 p=4로 돌리면 worst-case가 약 3.26이 된다 [추론, 스크래치 계산] (추가: paper-unknowns 4.2, 11절 6) |
| Figure 14 | 3-tier fat-tree 대비 스위치 감소 | 수준 1:1, 2:1, 3:1, 7:1, 15:1. 포트 32와 128. 서버 수는 32포트 2048/4096/8192, 128포트 131K/262K/524K [논문 §9.4, Figure 14, p.12] (수정: paper-crosscheck 5절). 값은 2.2절 표. Model 7.3과 스위치 수 산술로 재현되므로 LP가 필요 없다 [추론] (추가: paper-unknowns 11절 2) |
| Figure 15–18 | 증설 중 uplink 매칭 비율과 oversubscription | 방 10개 × ToR 100개 [논문 부록 A.1, p.15]. Figure 16·17은 같은 시뮬레이션이고 Figure 18은 Theorem A.1의 해석 곡선이다 [논문 p.16–17] (수정: paper-crosscheck 5절). d, 방당 ShuffleBox 수 C, 시드 수, Figure 16의 r 계산 방법(LP 또는 모델), p, h는 논문에 없다 (추가: paper-unknowns 6.1) |
| 발표 그래프 | 랜덤 링크 장애 뒤의 oversubscription 분포 | NANOG 98 발표 24:55–25:57, 슬라이드 "Failures degrade performance gracefully in RNG". 패널 둘(clique/hubs, matchings). x축 "Fraction failed links" 0.0–0.3, y축 "Oversub. ratio / ideal" 1.0–1.3. 토폴로지 크기, 설계 oversubscription, 시행 수, 음영 통계량, 라우팅 방식, "ideal"의 정의는 슬라이드와 발언에 없다 [발표] (수정: talk-and-press 2.1). 직전 슬라이드가 Figure 13과 같은 그림이므로 같은 설정(61.4K 서버, 960 ToR, 3:1)과 f=1로 추정한다 [추론] (추가: talk-and-press 2.4). 논문 v3에는 없다. 그림 20개를 전부 확인했다 [논문] (수정: paper-crosscheck 5절) |

Figure 12 재현 목표. [논문 Figure 12, p.11, 판독 ±0.5 path] (추가: paper-unknowns 10)

| 곡선 | 최소 | CDF 0.25 | 중앙값 | CDF 0.75 | 최대 | 본문 |
|---|---|---|---|---|---|---|
| 8-shortest | 3 | 4.4 | 4.9 | 5.5 | 약 7 | 중앙값 5 |
| 64-shortest | 29 | 33.0 | 34.4 | 35.9 | 약 40 | 중앙값 35 |
| Spraypoint | 49 | 57.4 | 58.6 | 59.8 | 63 | 거의 전부 > 50, 절반 > 60 |

- Spraypoint 추가 점은 CDF(55) ≈ 0.07, CDF(58) ≈ 0.38, CDF(60) ≈ 0.76, CDF(61) ≈ 0.91이다. [논문 Figure 12, p.11, 판독] (추가: paper-unknowns 10)
- 발표의 같은 그래프(ToR 1000개, 상한 64)는 8-shortest 약 5, 64-shortest 약 30–35, Spraypoint 대부분 55–62로 읽힌다. [발표 17:02–17:54, 판독] (추가: talk-and-press 3)
- 허용 오차는 네 파일 어디에도 정하지 않았다. Phase 1 시작 전에 정한다.
- 그래프 종류, 쌍 수, k-shortest 알고리즘, min cut의 방향성은 논문에 없다. paper-unknowns 8절의 기본값은 랜덤 d-정규 단순 그래프, Yen의 loopless k-shortest paths, 방향 arc 용량 1의 s–t 최대 흐름이다. [추론] (추가: paper-unknowns 8)
- Figure 7, 11, 13의 판독 목표값은 `phase0/paper-unknowns.md` 10절에 있다.

모델 비교용 수치(부록 F.3, s-t min cut이 d에서 차지하는 비율). 숫자는 원문과 일치한다. (수정: 용도 변경, paper-crosscheck C7)

| p \ h | 1 | 2 | 4 |
|---|---|---|---|
| 0 | 0.63 | 0.86 | 0.98 |
| d/4 | 0.53 | 0.75 | 0.75 |
| d/3 | 0.49 | 0.66 | 0.66 |
| d/2 | 0.39 | 0.50 | 0.50 |

- 출처는 [논문 부록 F.3, p.24]다. p=0 행은 "대부분의 s", 곧 s가 t의 이웃이 아닌 경우의 d(1−e^{−h})다. p>0 행은 s ∈ Nbr(t)일 때의 식 min[αd, d(1−e^{−αh})], α = 1−p/d다. [논문 부록 F.3, p.24] (추가: paper-crosscheck 5절)
- 식으로 다시 계산해도 소수 둘째 자리까지 같다. [추론, 스크래치 계산] (추가: paper-crosscheck 5절)
- 이 값은 시뮬레이션이 아니라 Lemma F.7의 상한식 d(1−e^{−h})를 그대로 쓴 모델 값이다. 논문은 이 식이 h=1에서만 tight하고 h가 크면 상한이라고 쓴다. Frieze–Melsted의 정확한 극한은 h=2에서 0.838, h=4에서 0.979다. [논문 부록 F.2, p.23–24] (수정: paper-crosscheck C7)
- Theorem F.6은 min cut이 "적어도" μ(·)라고 쓴다. [논문 부록 F.2, p.23] 그래서 이 표는 시뮬레이션 min cut의 상한도 하한도 보장하지 않는다. Figure 12 시뮬레이션(p=4, h=2)의 중앙값 약 0.92는 표의 0.86보다 높다. [논문 Figure 12, p.11] (수정: paper-crosscheck C7)
- 부록 F.2의 Frieze–Melsted 방정식은 좌변이 항상 양수라 해가 없다. 오타다. 논문이 준 수치를 쓰고, 원식은 Frieze–Melsted Theorem 3에서 확인해야 한다. [논문 부록 F.2, p.23][추론] (추가: paper-crosscheck E2)

### 2.6 알려진 약점

- fat-tree가 이기는 구간이 있다. 논문 본문은 clique·hub가 f<0.1에서 5–10%, matching이 f<0.4라고 쓴다. 저자들은 랙의 모든 서버가 동시에 움직일 때만 생기는 경우라 수용 가능하다고 본다. [논문 §9.3, p.11] 발표자는 f가 클수록 더 많은 노드가 통신하므로 현실적인 패턴이라고 본다. [발표 24:16–24:22]
- Figure 13 판독의 교차점은 clique 약 0.19, hubs 약 0.11, matchings 약 0.4다. f 격자는 논문에 없다. [논문 Figure 13, p.12, 판독] (추가: paper-unknowns 10)
- matchings의 저-f 격차는 본문 서술보다 훨씬 크다. f=0.05–0.2에서 RNG r ≈ 1.42–1.51, fat-tree 1.0이다. [논문 Figure 13, p.12, 판독 ±0.05] 논문 본문은 이 격차의 크기도 원인도 쓰지 않는다. [논문] (추가: paper-crosscheck 6절, paper-unknowns 4.3)
- 이 격차는 점대점 전송이 소수일 때 RNG가 약 30% 처리량을 잃는다는 뜻이다. AI 학습의 점대점 단계(파이프라인 병렬, 작은 잡)와 가장 가까운 패턴이라 H1·H3의 출발점이다. [추론] (추가: paper-unknowns 11절 5)
- clique·hubs에 대한 논문의 설명: fat-tree의 최단 경로 라우팅은 ToR 차수만큼의 edge-disjoint path를 찾고, RNG는 h=2에서 그 수가 10% 적다. 송신자가 적을 때는 edge-disjoint path 수가 가장 중요하다. [논문 §9.3, p.11] (추가: paper-unknowns 4.3)
- Figure 12의 Spraypoint 중앙값 58.5/64에서 1/0.914 ≈ 1.09가 나오고, Figure 13 clique·hubs의 저-f RNG 값 1.08–1.11과 맞는다. matchings의 1.42–1.51은 이 min cut 한계보다 훨씬 나쁘다. [추론] (추가: paper-unknowns 4.3)
- 지연: 기본 RNG의 one-way median은 8.4µs로 fat-tree의 7.1µs보다 15% 높다(홉 수는 4 대 6으로 더 적다). [논문 부록 B, p.17] 비교한 fat-tree는 4-tier(ToR, 2단 aggregation pod, spine)이고 설정은 300m, ToR 4K개, 방 10개, 100G다. [논문 부록 B, p.17] (추가: paper-crosscheck 6절)
- waypoint 편향 선택으로 0.3µs, 편향 배선으로 1µs를 더 줄여 비슷한 수준이 된다. 논문은 이 두 수정이 성능을 해치지 않는다고 쓴다. 성능을 깎는 것은 그다음 단계의 수정이다. 스프레이 대상을 가까운 이웃으로 제한하고, h개 next hop을 거리 기준으로 고르면 edge-disjoint path 수와 throughput이 줄어든다. [논문 부록 B, p.18] (수정: paper-crosscheck C1)
- 편향 배선은 패널 간 c-port 연결을 α × (1/R) × C × d_c로 줄이고 α=0.5를 쓴다. [논문 부록 B, p.18] 부록 A.3의 α(평균 차수 하한 비율)와는 다른 변수다. [논문 p.17–18] (추가: paper-crosscheck 6절, paper-unknowns 6.1)
- 발표는 "Latency is very similar to trees"라고 말하고 수치는 주지 않는다. [발표 29:18–29:26] (추가: talk-and-press 3)
- 장애 주입 실험은 논문에 없다. 그림 20개를 전부 확인했다. 장애 뒤 수렴 시간이 기존 프로토콜과 비슷하다는 언급만 있고 수치는 없다. [논문 §8, p.9] (수정: paper-unknowns 6.2)
- 논문의 그 밖의 장애 서술은 정성적이다. expander는 장애 영향 범위가 작아 fault tolerant하다. [논문 §1, p.1] Figure 1a fat-tree에서는 spine 하나의 장애가 대부분 ToR 쌍의 가용 용량을 절반으로 만들고, Figure 1b에는 그런 특별한 라우터가 없다. [논문 §2, p.2–3] (추가: paper-unknowns 6.2)
- 발표에는 랜덤 링크 장애 그래프가 있다. 판독값은 아래 표다. [발표 24:55–25:57, 판독] (수정: talk-and-press 2.2)

| 링크 장애 비율 | clique/hubs: fat-tree 평균 (음영) | clique/hubs: RNG | matchings: fat-tree 평균 (음영) | matchings: RNG |
|---|---|---|---|---|
| 0.01 | 1.02 (1.00–1.04) | 1.00 | 1.02 (1.00–1.04) | 1.00 |
| 0.05 | 1.05 (1.02–1.10) | 1.005 | 1.05 (1.02–1.11) | 1.005 |
| 0.10 | 1.07 (1.04–1.12) | 1.01 | 1.07 (1.03–1.12) | 1.01 |
| 0.20 | 1.11 (1.065–1.19) | 1.03 | 1.10 (1.045–1.19) | 1.03 |
| 0.30 | 1.16 (1.08–1.28) | 1.07 | 1.15 (1.065–1.28) | 1.06 |

- 판독 표본점은 0, 0.01, 0.02, 0.05, 0.10, 0.15, 0.20, 0.25, 0.30이다. 전체 표는 talk-and-press 2.2절에 있다. [발표, 판독][추론] (추가: talk-and-press 2.2)
- fat-tree 평균은 링크 1%가 끊겨도 약 2% 오르고, 30%에서 음영 폭은 약 0.2다. RNG는 30%에서 약 6–7% 오르고 곡선에 꺾임이 없다. 30%에서 RNG 평균은 fat-tree 음영 하한과 비슷하다. [발표, 판독] (추가: talk-and-press 2.2)
- 발표자는 음영 폭이 어느 링크가 끊기느냐에 달렸다고 말하고, RNG는 "no privileged tier"라서 매끄럽다고 말한다. [발표 25:25–25:55] (추가: talk-and-press 2.3)
- 장애 단위는 자료마다 다르다. 블로그는 "loss of 1% of routers results in a roughly 1% capacity loss"라고 라우터 장애를 쓰고, InfoQ와 Network World가 같은 문장을 옮긴다. [블로그][기사] 발표 슬라이드는 링크 장애다. [발표] 라우터 장애 그래프는 어느 자료에도 없다. (충돌: talk-and-press 6)
- Phase 2 상관 장애 모델에 쓸 구조 정보: ShuffleBox 하나는 128 FP(r-port 32 × 4)이고, c-port 연결 하나는 32 FP를 묶는다. c-port 사이 연결 하나는 여러 라우터 쌍의 간선을 한 다발로 묶는다. [논문 §6, p.6–7] (추가: paper-unknowns 6.2)
- 그래프가 랜덤이라 운영 소프트웨어가 더 필요하다. [발표 32:28–32:36] 논문도 같은 점을 쓴다. 장비 이름부터 유지보수 중복 관리까지 계층 가정이 박힌 도구를 고쳤고, 이웃 ToR을 동시에 많이 업그레이드할 수 없고, 경로 확인 도구를 새로 만들었다. [논문 §8, p.9] (수정: 논문 근거 추가, paper-crosscheck 6절)

### 2.7 AI 워크로드와의 접점

- 논문은 대규모 AI 학습을 향후 과제로 둔다. 그런 워크로드는 rail-optimized fat-tree 같은 전용 토폴로지를 요구할 수 있다고 적는다. 논문의 대상은 다양한 워크로드가 섞인 멀티테넌트 데이터센터다. [논문 §2, p.3]
- AI 워크로드가 aggregation 계층 같은 "local capacity island"를 원할 수 있고 flat random 토폴로지에는 그것이 없다고 쓴다. 각주 1은 RNG에도 랙 수준 island는 있다고 쓴다. [논문 §2, p.3] (추가: paper-crosscheck 7절)
- 프로덕션 벤치마크는 multipath transport 기준이다. 송신 측이 데이터를 수십 개 flowlet으로 나눠 flowlet hash로 서로 다른 경로로 보낸다. 수신 측이 재조립·정렬하고, 송신 측은 latency를 flowlet 선택 신호의 하나로 쓴다. [논문 §8, p.9] (수정: 세부 추가, paper-crosscheck 7절)
- 벤치마크 내용: 무작위 서버 쌍 127개 flow(무한 수요)의 처리량 분포가 fat-tree와 같다(Figure 9). 64B PPS와 스토리지 읽기 IOPS도 같다(Figure 10). 비교 fat-tree는 oversubscription과 서버 사양이 같은 production 패브릭이다. [논문 §8, p.9–10] (추가: paper-unknowns 9)
- 프로토콜 이름은 논문, 블로그, InfoQ, Network World, 발표 어디에도 없다. [논문][블로그][기사][발표] (수정: talk-and-press 4)
- 논문은 multipath transport의 예로 [42] Shalev et al., "A Cloud-Optimized Transport Protocol for Elastic and Scalable HPC"(IEEE Micro 2020), [44] Falcon, [57] MPTCP를 인용한다. [논문 §5 p.5, §8 p.9, 참고문헌 p.14] [42]는 AWS의 SRD 논문이다. [추론] 프로덕션 벤치마크가 [42]를 썼다고 논문이 말하지는 않는다. [논문] (수정: paper-crosscheck 7절)
- 발표 28:54의 해당 단어는 YouTube 자동 자막과 Whisper small.en이 둘 다 "RRD"로 받아 적었다. [발표] 그래서 "RRD"를 SRD로 보는 것은 여전히 [추론]이다. (수정: talk-and-press 4)
- non-blocking RNG는 이미 있다. edge mesh는 non-blocking이고 server mesh는 최신 fat-tree와 같은 oversubscription이다. 목표가 달라서 별도 패브릭으로 짓는다. [논문 §8, p.9]
- edge mesh는 server mesh와 원격 DC를 잇는 transit 패브릭이다. 서버를 직접 붙이는 non-blocking RNG는 논문에 없다. 수준과 규모는 기밀로 생략했다. [논문 §8, p.9] (수정: paper-crosscheck 7절)
- 슬라이싱: 경로 우선순위 질문에 대한 답에서 나왔다. 링크 일부를 예약하는 소프트웨어 격리가 가능하고, random graph는 안에 여러 random graph를 품고 있어 워크로드마다 oversubscription을 다르게 줄 수 있다고 말한다. "we've looked at it", "we haven't built anything super serious", "It's not something we've done so far"라고 말한다. [발표 Q&A 33:37–34:43] 논문에는 없다. [논문, 검색 "slic", "isolat", "partition"] (수정: talk-and-press 3·5, paper-crosscheck 7절)
- 과잉 구축: tree의 약점을 피하는 첫째 길로 "overbuild the fabric"을 들고, "a path we might take for some very very serious high performance workloads, but it's very expensive"라고 말한다. [발표 04:33–04:49] "fat-tree"라는 단어는 없다. tree의 약점을 다루는 문맥이라 fat tree를 가리킨다고 읽을 수는 있다. [추론] 논문에는 없고, non-blocking fat-tree가 규모에서 지나치게 비싸다고만 쓴다. [논문 §1, p.1] (수정: talk-and-press 5, paper-crosscheck 7절)
- 논문은 clique 패턴의 예로 "all-reduce 같은 collective communication"을 든다. [논문 §9.3, p.11] (추가: paper-crosscheck 7절)
- 논문은 Meta의 RDMA 학습 패브릭[16]과 Alibaba HPN[40]을 oversubscription 위험의 근거로, [40]을 ToR oversubscription 관리의 근거로 인용한다. [논문 §1 p.1, §7.4 p.8] (추가: paper-crosscheck 7절)
- GPU, RDMA·RoCE(인용 제목 제외), PFC, lossless, deadlock, QP, 패킷 단위 분산 transport는 논문 본문에 없다. [논문, 검색] (추가: paper-crosscheck 7절, paper-unknowns 9)
