# Phase 0. 브리프 [논문] 항목 원문 대조

- 작성일: 2026-12-07
- 대상: `docs/research-brief.md` 2.1–2.7절의 [논문] 항목 전부, 2.5절 F.3 표, 그리고 [발표]·[블로그] 태그 항목 중 논문이 직접 말하거나 반박하는 것.
- 원문: `sources/rng-2604.15261v3.pdf` (27쪽). PDF 쪽 번호와 인쇄 쪽 번호가 같다. 본문은 pdftotext로, 수식·표·그림은 쪽 이미지(130–1200 dpi)로 읽었다.
- 판정: **일치**(브리프와 원문이 같다), **수정**(브리프가 틀렸거나 빠뜨린 것이 판단을 바꾼다), **논문에 없음**(본문·부록·참고문헌을 검색했고 없었다). "확인하지 않음"은 따로 적는다.
- 태그는 브리프 0절을 따른다. [논문] 뒤에는 절·그림·부록과 PDF 쪽을 붙인다. [추론, 스크래치 계산]은 논문 식을 옮겨 직접 계산한 값이다. 계산 스크립트는 저장소 밖 스크래치 공간에 있고 Phase 1에서 다시 만든다.

## 0. 요약: 브리프를 고쳐야 하는 항목

| # | 브리프 위치 | 브리프 서술 | 원문 | 근거 |
|---|---|---|---|---|
| C1 | 2.6 지연 | waypoint 편향 선택과 편향 배선의 대가로 edge-disjoint path 수와 throughput이 줄어든다 | 반대다. 두 수정은 성능을 해치지 않는다고 쓴다. 성능을 깎는 것은 그다음 단계의 수정(스프레이 대상을 가까운 이웃으로 제한, h개 next hop을 거리 기준으로 선택)이다 | [논문 부록 B, p.18] |
| C2 | 2.3 ShuffleBack | 남는 포트의 fiber pair를 되돌려 같은 방의 ToR끼리 연결한다 | ShuffleBack은 두 종류다. c-port ShuffleBack은 같은 ShuffleBox(같은 방)의 r-port FP 쌍을 잇는다. r-port ShuffleBack은 c-port FP 쌍을 잇고, 다른 방 패널을 거쳐 들어온 두 ToR을 연결한다. 이 경우 두 ToR은 다른 방일 수도 같은 방일 수도 있다 | [논문 §6, Figure 6, p.6] |
| C3 | 2.1 첫 문장 | RNG는 Resilient Network Graphs의 약자다 [논문][발표] | 논문 v3는 약어를 풀어 쓰지 않는다. [논문] 태그를 빼고 [발표]만 남긴다 | 본문 검색 "Resilient" 0건 |
| C4 | 2.2 9–45% | 어느 쪽이 9%인지 [미확인] | 해소. 9%는 1:1이고 서버 수가 non-blocking fat-tree 최대치일 때다(32포트 8192대 8.5%, 128포트 524K대 8.6%). 45%는 3:1이고 서버 수가 최대치의 25%·50%일 때다. 1:1은 작은 규모에서 20%다 | [논문 Figure 14, §9.4, p.12] 그림 판독 ±0.5%p |
| C5 | 2.2 9–45% 주석 | 규모·포트 수와는 무관하다고 주장 | 주장은 맞게 옮겼다[논문 §1, p.2]. 그러나 같은 논문의 Figure 14가 이를 반박한다. 최대 규모에서 1:1은 20→8.5%, 2:1은 38→27%, 3:1은 45→42%로 떨어진다. 규모 무관은 7:1과 15:1에서만 성립한다 | [논문 Figure 14, p.12] |
| C6 | 2.5 표 Figure 13 | 3-tier fat-tree 대비 | 논문은 Figure 13의 fat-tree 계층 수를 쓰지 않는다. 3-tier는 Figure 14 설정에서 옮겨 온 것이다. 스위치 수 산술은 3-tier와 맞는다(paper-unknowns.md 4절) | [논문 §9.3, p.11] [추론] |
| C7 | 2.5 F.3 표 용도 | 구현 검증용 수치, Phase 1 완료 기준 ±0.05 | 표의 숫자는 맞다. 그러나 표는 시뮬레이션 값이 아니라 모델의 근사식(Lemma F.7 상한식)이다. 논문 자신의 시뮬레이션(Figure 12, p=4, h=2)은 중앙값 약 58.5–59/64 = 0.92로 표의 0.86보다 0.06 높다. 정확한 재현도 ±0.05 기준에 걸린다 | [논문 부록 F.2–F.3, p.23–24; Figure 12, p.11] |
| C8 | 2.1 배치 이력 | 2024년 더블린 실험 패브릭 2개(패치 패널 에뮬레이션), 이후 스페인·독일 프로덕션 [발표] | 논문은 ShuffleBox를 패치 패널과 커스텀 ShuffleBack으로 에뮬레이션한 두 패브릭(server mesh, edge mesh)을 "프로덕션 워크로드를 나르는" 패브릭이라고 부른다. 장소와 연도는 논문에 없다. 발표와 논문의 "실험/프로덕션" 구분이 다르다 | [논문 §8, Figure 8, p.9] |

## 1. 2.1 개요

| 브리프 항목 | 판정 | 원문과 쪽 | 비고 |
|---|---|---|---|
| RNG = Resilient Network Graphs | 수정 (C3) | 약어 풀이 없음 | |
| ToR끼리 직접 연결하는 flat, quasi-random 토폴로지, aggregation·spine 계층 없음 | 일치 | [논문 초록 p.1, §4 p.3, §6 p.6] | 논리적으로 ToR–ToR이다. 물리적으로 라우터는 ShuffleBox에만 연결되고 서로 직접 연결되지 않는다 [논문 §6, p.6] |
| AWS 신규 DC 대부분의 기본 설계 [블로그] | 논문도 비슷하게 말함 | "RNG is now the default datacenter network for most workloads at Amazon" [논문 초록, p.1] | 2026년 4월이라는 시점과 non-GPU 한정은 논문에 없다 |
| 배치 이력 [발표] | 수정 (C8) | [논문 §8, p.9] | |

## 2. 2.2 헤드라인 수치

| 수치 | 판정 | 원문과 쪽 | 비고 |
|---|---|---|---|
| 69% 스위치 감소 [발표][블로그] | 논문에 없음 | 본문 검색 "69%" 0건 | |
| 40% 전력 감소 [발표][블로그] | 논문에 없음 | 검색 "40%", "power", "energy". "power"는 방 전력 준비 문맥 2건뿐 | |
| 27% 비용 감소 [발표] | 논문에 없음 | 검색 0건 | 브리프 주석과 같다 |
| 9–45% | 일치, 미확인 부분 해소 (C4, C5) | "9–45% cheaper than fat trees with equivalent oversubscription ratio" [논문 §1, p.2]; "between 9 and 45%" [논문 §9.4, p.12]; 초록은 "up to 45% cheaper" [p.1] | 논문의 비용 척도는 스위치 수 비율이다. 트랜시버는 스위치 수에 비례한다고 보고 포함, 케이블·패치 패널은 제외한다 [논문 §9.4, p.12] |
| 45%, Figure 13 설정 | 일치 | 61.4K 서버, 960 ToR, worst-case 3:1, RNG가 45% 적은 스위치 [논문 §9.3, p.11; Figure 13 캡션, p.12] | |
| 최대 30%, clique·hub | 일치 (본문) | "better by as much as 30% across a wide regime for clique and hubs" [논문 §9.3, p.11] | 그림 판독으로는 r 차이가 더 크다. clique f=0.9에서 RNG 1.82 대 fat-tree 2.92(r 기준 38% 낮음), hubs f=0.5에서 1.50 대 2.52(40% 낮음) [논문 Figure 13, p.12] 판독 ±0.05. "30%"가 어떤 척도인지 논문에 없다. 재현 목표는 그림 값으로 잡는다 |

## 3. 2.3 ShuffleBox

| 브리프 항목 | 판정 | 원문과 쪽 | 비고 |
|---|---|---|---|
| 전원 없는 수동 광학 장치 [발표] | 논문도 명시 | "novel passive optical device" [논문 초록 p.1, §6 p.6] | |
| 내부 배선 결정적, 모든 박스 동일 [발표] | 논문도 대체로 명시 | 설정은 하나(f_r=4, d_c=4, f_c=32, d_r=32)이고 내부는 "full bipartite": r-port의 각 FP는 서로 다른 c-port로, c-port의 각 FP는 서로 다른 r-port로 간다 [논문 §6, p.6] | "모든 박스 동일"이라는 문장은 없다. 설정이 하나뿐이라 동일하다고 본다 [추론] |
| r-port/c-port, d_r·f_r = d_c·f_c, 채택값, full bipartite | 일치 | [논문 §6, Figure 4, p.5–6] | f_r=4는 400G 포트의 breakout lane 수다. 라우터 uplink 하나 = lane 하나 = FP 하나 [논문 §4 p.3, §6 p.6] |
| 무작위성은 ToR uplink–r-port, c-port–c-port 두 곳 | 일치, 원문 내부 불일치 있음 | "Router uplinks connect to randomly selected r-ports", "c-ports of panels in different rooms are also randomly connected" [논문 §6, p.6]; 증설 절차도 "random r-ports" [논문 부록 A, p.15] | 같은 §6의 "Resulting graphs" 문단은 "deterministic router-to-ShuffleBox connections"라고 쓴다 [p.7]. 앞 문장과 충돌한다. Phase 1 생성기는 무작위 r-port 배정을 따른다 [추론] |
| ShuffleBack | 수정 (C2) | [논문 §6, Figure 6, p.6] | 패널 간 c-port 연결 수: 패널마다 약 (R−1)·C·d_c/R개를 다른 패널에, 나머지는 c-port ShuffleBack [논문 §6, p.6] |
| 커넥터 7개 초과 경로 비활성화 | 일치 | "We disable paths with over seven connectors" [논문 §6, p.6] | 커넥터를 세는 규칙은 논문에 없다 |
| spectral gap이 제약 없는 랜덤 그래프와 같다 | 일치 | [논문 §6, p.7] | 수치나 그림은 없다 |
| 증설 절차 | 일치 | [논문 §6 p.6, 부록 A p.15] | |
| 증설 약점 두 가지 | 일치 | 초기 uplink 미매칭 [부록 A.1, Figure 15, p.15]; 재배치가 트래픽이 흐르는 논리 링크를 끊어 drain한다 [부록 A, p.15] | 방 2 개방 직후 매칭 비율이 내려가도 최저점은 90% 이상, 방 3부터 영향 미미 [p.15]. throughput 저하는 방 1에서만 [Figure 16, p.16]. 영향 단위: r-port 4링크, c-port 32링크 [부록 A, p.15] |
| 오배선 1.5% 미만 | 일치 | [논문 §8, p.9] | |

## 4. 2.4 Spraypoint

| 브리프 항목 | 판정 | 원문과 쪽 | 비고 |
|---|---|---|---|
| WP0, WP_l, IR, OR 정의 | 일치, 한 줄 보충 | [논문 §5, p.4] | WP_l 선택 때 "앞 waypoint 레벨의 이웃과 t 자신은 후보에서 제외"가 빠졌다 [p.4] |
| ℓ = max(1, ⌈log_p(n/2d²)⌉) | 일치 | [논문 §5 p.5, 부록 E p.20] | 이 ℓ이면 \|WP_ℓ ∪ IR\| ≥ n/2라고 쓴다 [p.5]. §7의 regime (ii)는 p ≥ (n/d²)^{1/ℓ}이고 "§5에서 이 기준으로 ℓ을 정했다"고 쓰지만 두 식은 2배 다르다 [p.7] |
| 현실 규모에서 ℓ=1 [발표] | 논문도 명시 | "ℓ=1 suffices for n=10K and typical values of d and p" [논문 §7, p.7] | |
| Spray: 출발 ToR이 목적지와 무관하게 이웃 하나를 ECMP로 | 일치 | "all neighbors are eligible next hops and one is selected based on ECMP hashing"; "independent of t and happens even if s and t are adjacent" [논문 §5, p.4] | 서버 쪽 VRF가 모든 패브릭 인터페이스로 스프레이하고, 같은 라우터의 서버로 가는 트래픽만 예외다 [p.5] |
| flow 단위 5-tuple 해싱, 패킷 단위 아님 [발표] | 논문은 일부만 말함 | 단일 경로 TCP는 ECMP로 경로 하나를 고른다. multipath 프로토콜은 ECMP가 쓰는 헤더를 바꿔 여러 경로를 쓴다 [논문 §5, p.5]. production transport는 flowlet hash로 경로를 고른다 [논문 §8, p.9] | "5-tuple"이라는 단어는 없다. 해싱 단위가 헤더 기반 flow라는 점은 논문과 맞다 |
| Point 순서 OR → IR → WP1 → WP0 → t, 스프레이 뒤 ring 역행 불가 [발표] | 논문도 명시 | 포인팅 규칙 (1)–(4) [논문 §5, p.4]; Figure 3 예에서 o1은 WP0 노드 v2와 이웃이지만 r6, w5, v3를 거친다 [p.4]; 레벨별 경로 길이 [부록 E.2, Theorem E.4, p.21] | |
| h는 스프레이 뒤 무작위로 고르는 next hop 수 | 일치, 미확인 해소 | "the number of eligible next hops after the spraying step" [논문 §5, p.4]; 노드별 부모 정의 [부록 F, Definition F.1, p.22] | 포워딩 규칙 전체는 paper-unknowns.md 1절 |
| 완전 분산 link-state, VRF 2개, LPM + ECMP 그룹만, 터널·소스 기반 불필요 | 일치 | link-state, 공유 키의 결정적 해시로 모든 노드가 같은 waypoint를 고름, VRF 2개, 패킷은 출발지를 최대 한 번 재방문 [논문 §5, p.5]; LPM과 ECMP 그룹 메모리 [p.5]; k-shortest-paths는 터널이나 소스 기반 포워딩이 필요하다 [논문 §3, p.3] | ECMP 메모리: 목적지별 그룹 O(nh), 또는 d^h개 그룹을 미리 정의해 O(h·d^h). 128포트에서 d≈64면 h=2가 항상 가능(h·d^h≈8K) [p.5]. 계산량 O(n²d) [p.5] |
| k-shortest: n=10K, k=8, 4-라우터 경로, 320K 엔트리, 스위치 4–16K, 20–80배 | 일치 | [논문 §3, p.3] | 발표의 20–100배와는 다르다. 논문 값은 20–80배 |
| 경로 길이 3과 4 혼재, 최악 log_d n, 2만 근처에서 5 [발표] | 일부만 논문과 맞음 | ℓ=1이면 최대 길이 5, 5홉은 무시할 만함(n=1K, d=64, p=2에서 0.0003) [논문 §7.2, p.7]. Model 7.2의 길이 분포 [p.7] | "log_d n"과 "2만"은 논문에 없다. 논문 식으로는 최대 길이가 ℓ+4이고, ℓ은 n > 2d²p일 때 2가 된다(d=64, p=4면 n > 32,768) [추론] |
| 2홉 차이 4.4µs, 패킷 6개 큐잉이면 묻힘 | 일치 | 300m DC, 100G, 9KB 패킷 0.7µs, 홉당 전파 1.5µs [논문 §5, p.5] | "최대" 차이다 |
| 단일 경로 transport는 길이 차이를 겪지 않음 | 일치 | [논문 §5, p.5] | |

## 5. 2.5 모델과 평가 방법

| 브리프 항목 | 판정 | 원문과 쪽 | 비고 |
|---|---|---|---|
| 설계 변수 n, d, p, h; Figure 11 기본값 n=1000, d=64, p=4, h=2 | 일치 | [논문 Figure 2 p.4, §9.1 p.10] | 이 기본값은 100G uplink로 서버 64K대, oversubscription 3.25라고 쓴다 [p.10]. 그림 판독값은 약 3.3이다(재현 목표값 절) |
| r은 multi-commodity flow LP, Spraypoint 경로 위 분산, 링크 용량 제약 아래 r 최소화, LP 한 건 수 시간 | 일치 | [논문 §9.1, p.10] | 분할을 LP가 정하는지는 논문이 명시하지 않는다. paper-unknowns.md 2절 |
| r 정의: unit-capacity arc, doubly stochastic demand, 최악은 permutation(Namyar et al.) [부록 G] | 일치 | Definition G.1 [논문 부록 G, p.24]; Namyar Theorem 2.1 인용 [부록 G.1, p.24; §9.1, p.10] | 간선은 방향별 arc 2개, 각 용량 1 [p.24] |
| 닫힌 형태 모델: 진짜 랜덤 그래프 가정, ℓ=1만, n=1K에서 d=20은 구간 밖, 완만히 나빠짐 [§7, 부록 C] | 일치, 위치 보충 | 랜덤 그래프 가정 [§7, p.7]; ℓ=1 [§7 p.7, 부록 F p.22, 부록 G.1 p.24]; regime [§7 p.7, 부록 C p.18]; d=20 사례와 "degrade gracefully" [§9.1, p.10] | |
| EC2 530 processor-years [블로그] | 논문에 없음 | 검색 "processor", "years", "EC2" 0건 | |
| 트래픽 노드는 ToR | 일치 | ToR이 fabric에 더 큰 부하를 준다고 Namyar를 인용 [논문 §9.3, p.11] | |
| random matching, 설정당 100개 | 일치 | 100개 생성, 가장 나쁜 값으로 oversubscription 추정 [논문 §9.1, p.10] | Figure 11 설명은 "선은 r의 최솟값, 최댓값은 그림자"라고 쓴다 [p.10]. "가장 나쁜 값"과 어긋난다. 분산이 거의 0이라 판독에는 영향이 없다 |
| clique(f), hubs(f), matchings(f), 패턴과 f마다 100개 | 일치 | [논문 §9.3, p.11] | 각 행렬의 flow는 모두 같고 행·열 합은 노드의 로컬 용량이다. 그래서 non-blocking에서는 모두 라우팅 가능하다 [p.11]. 행렬별 r을 구한다. worst-case가 아니다 [p.11] |
| edge-disjoint path 수 = 종단 쌍 min cut | 일치 | [논문 §9.2, p.10] (Menger 인용) | |

재현 대상 표:

| 대상 | 판정 | 원문과 쪽 | 비고 |
|---|---|---|---|
| Figure 7: n=1K, d=64, p 두 값 | 일치 | p=2, 16 [논문 §7.2, Figure 7, p.7] | h는 길이에 영향이 없다고 쓴다 [p.8] |
| Figure 11: 기본값에서 하나씩 변화 | 일치 | [논문 §9.1, Figure 11, p.10–11] | 변화 범위는 그림 판독. paper-unknowns.md 8절 |
| Figure 12: RNG 대 k=8, 64, 상한 d=64 | 일치 | [논문 §9.2, p.10–11] | k=64는 자원 8배 [p.10]. 대응 oversubscription 8-shortest 21.3, 64-shortest 4.7, Spraypoint 3.25 [p.11] |
| Figure 13: 61.4K, 960 ToR, worst 3:1, 3-tier | 일치, 3-tier는 수정 (C6) | [논문 §9.3, p.11] | |
| Figure 14: 3-tier 대비, 포트 2종(32, 128) | 일치, 보충 | 수준 1:1, 2:1, 3:1, 7:1, 15:1. 서버 수 2048/4096/8192(32포트), 131K/262K/524K(128포트). 최대치는 non-blocking fat-tree 최대, 나머지는 그 50%·25%. 2:1은 포트 3분할을 가정 [논문 §9.4, Figure 14, p.12] | 두 토폴로지 모두 ToR은 oversubscribe하지 않는다 [p.12] |
| Figure 15–18: 방 10개 × ToR 100개 | 일치, 보충 | Figure 15 [부록 A.1, p.15]. Figure 16·17은 같은 시뮬레이션 [p.16–17]. Figure 18은 Theorem A.1의 해석 곡선이고 시뮬레이션이 아니다 [p.17] | 세부 설정은 paper-unknowns.md 6절 |
| 발표의 랜덤 링크 장애 그래프, v3에 없음 | 일치 (논문에 없음) | 그림 20개를 전부 확인했고 장애 그림은 없다 | |

### F.3 표

| p \ h | 1 | 2 | 4 | 판정 |
|---|---|---|---|---|
| 0 | 0.63 | 0.86 | 0.98 | 일치 |
| d/4 | 0.53 | 0.75 | 0.75 | 일치 |
| d/3 | 0.49 | 0.66 | 0.66 | 일치 |
| d/2 | 0.39 | 0.50 | 0.50 | 일치 (원문 표기 0.5) |

- 출처는 [논문 부록 F.3, p.24]이다. p=0 행은 "대부분의 s"(s가 t의 이웃이 아닌 경우)이고, p>0 행은 s ∈ Nbr(t)일 때의 하한식 min[αd, d(1−e^{−αh})], α = 1−p/d이다 [p.24].
- 숫자는 식 1−e^{−h}와 min[α, 1−e^{−αh}]로 다시 계산해도 소수 둘째 자리까지 같다 [추론, 스크래치 계산].
- 성격 (C7): 이 값은 Lemma F.7의 상한식 d(1−e^{−h})를 그대로 쓴 근사다. 논문은 h=1에서만 tight하고 h가 크면 상한이라고 쓴다. Frieze–Melsted의 정확한 극한은 h=2에서 0.838, h=4에서 0.979다 [논문 부록 F.2, p.23–24]. 반면 Theorem F.6은 min cut이 "적어도" μ(·)라고 쓴다 [p.23]. 그래서 이 표는 시뮬레이션 min cut의 상한도 하한도 보장하지 않는다. 실제로 Figure 12 시뮬레이션(p=4, h=2)은 표보다 높다 [논문 Figure 12, p.11].

## 6. 2.6 알려진 약점

| 브리프 항목 | 판정 | 원문과 쪽 | 비고 |
|---|---|---|---|
| fat-tree 우세: clique·hub f<0.1에서 5–10%, matching f<0.4 | 일치, 크기 보충 | [논문 §9.3, p.11] | matchings의 저-f 격차는 훨씬 크다. f=0.05–0.2에서 RNG r≈1.42–1.51, fat-tree 1.0 [논문 Figure 13, p.12] 판독 ±0.05. 논문 본문은 matchings 격차의 크기를 쓰지 않는다 |
| 저자: 랙의 모든 서버가 동시에 움직일 때만, 수용 가능 | 일치 | [논문 §9.3, p.11] | |
| 지연: 8.4 대 7.1µs, 15%, 4홉 대 6홉, 0.3µs·1µs 감소, 대가로 EDP·throughput 감소 | 앞부분 일치, 대가 부분 수정 (C1) | [논문 부록 B, p.17–18] | 비교 fat-tree는 4-tier다(ToR + 2단 aggregation pod + spine). 300m, 4K ToR, 방 10개, 100G [p.17]. 편향 배선은 패널 간 c-port 연결을 α × (1/R) × C × d_c로 줄이고 α=0.5를 쓴다 [p.18] |
| 장애 주입 실험은 없고 수렴 시간이 비슷하다는 언급만 있음 | 일치 | "performs similarly ... along key metrics such as convergence time after a failure" [논문 §8, p.9]. 수치 없음 | 장애 관련 서술 전체는 paper-unknowns.md 6절 |
| 운영 소프트웨어가 더 필요 [발표 Q&A] | 논문도 명시 | 장비 이름부터 유지보수 중복 관리까지 계층 가정이 박힌 도구를 고쳤다. 이웃 ToR을 동시에 많이 업그레이드할 수 없다. 경로 확인 도구를 새로 만들었다 [논문 §8, p.9] | |

## 7. 2.7 AI 워크로드와의 접점

| 브리프 항목 | 판정 | 원문과 쪽 | 비고 |
|---|---|---|---|
| AI 학습은 향후 과제, rail-optimized 같은 전용 토폴로지, 대상은 멀티테넌트 | 일치 | [논문 §2, p.3] | 보충: AI 워크로드가 aggregation 계층 같은 "local capacity island"를 원할 수 있고 flat random 토폴로지에는 그것이 없다고 쓴다. 각주 1은 RNG에도 랙 수준 island는 있다고 쓴다 [p.3] |
| production 벤치마크는 multipath transport, 수십 개 flowlet | 일치 | [논문 §8, p.9] | 수신 측이 재조립·정렬하고, 송신 측은 latency를 flowlet 선택 신호로 쓴다 [p.9] |
| 프로토콜 이름은 논문에 없음, "RRD"는 SRD로 추정 [추론] | 일치, 근거 보강 | 이름은 없다. 그러나 multipath transport의 예로 [42] Shalev et al., "A Cloud-Optimized Transport Protocol for Elastic and Scalable HPC", IEEE Micro 2020을 인용한다 [논문 §5 p.5, §8 p.9, 참고문헌 p.14]. 이 논문은 AWS의 SRD 논문이다 [추론] | 함께 인용된 것은 [44] Falcon, [57] MPTCP다. production 벤치마크가 [42]를 썼다고 논문이 말하지는 않는다 |
| non-blocking RNG 존재: edge mesh non-blocking, server mesh는 최신 fat-tree와 같은 oversubscription | 일치, 보충 | [논문 §8, p.9] | edge mesh는 server mesh와 원격 DC를 잇는 transit 패브릭이다. 서버를 직접 붙이는 non-blocking RNG는 논문에 없다. 수준과 규모는 기밀로 생략 [p.9] |
| 슬라이싱 [발표 Q&A] | 논문에 없음 | 검색 "slic", "isolat", "partition"(phase 분할 문맥만) | |
| fat-tree 과잉 구축 [발표] | 논문에 없음 | 검색 "overbuil", "provision". 논문은 non-blocking fat-tree가 규모에서 지나치게 비싸다고만 쓴다 [§1, p.1] | |
| (브리프에 없음) | 보충 | clique 패턴의 예로 "all-reduce 같은 collective communication"을 든다 [논문 §9.3, p.11]. Meta의 RDMA 학습 패브릭[16]과 Alibaba HPN[40]을 oversubscription 위험과 ToR oversubscription 관리의 근거로 인용한다 [§1 p.1, §7.4 p.8] | GPU, RDMA, RoCE, PFC, lossless, deadlock은 본문에 없다(검색) |

## 8. 논문 내부의 오류와 불일치

Phase 1이 그대로 옮기면 틀리는 곳이다.

| # | 위치 | 내용 | 처리 |
|---|---|---|---|
| E1 | 부록 G.2 μ5 [p.27] | μ5 = σ4(1−μ2−2μ3−3μ4)/5로 쓴다. §7.3은 같은 식을 exp(−pd²/n)(…)/5, 즉 σ5로 쓴다 [p.8] | §7.3이 맞다. 기본값에서 §7.3 식은 3.271로 Figure 11 모델 곡선(약 3.27)과 맞고, 부록 식은 2.84로 어느 곡선과도 맞지 않는다 [추론, 스크래치 계산] |
| E2 | 부록 F.2 Frieze–Melsted 식 [p.23] | "(z/h)^{1/(h−1)} + exp(−z) + 1 = 0의 가장 큰 음 아닌 해"는 좌변이 항상 양수라 해가 없다. 오타다 | 논문이 준 수치(h=2: 0.838, h=4: 0.979)를 쓴다. 원식은 Frieze–Melsted [13] Theorem 3에서 확인해야 한다(확인하지 않음) |
| E3 | Lemma G.2 증명 끝 [p.24] | "ω ≥ i Σ δ_i"는 "ω ≥ Σ_i i δ_i"의 오타 | 정리 문장 쪽이 맞다 |
| E4 | §7.4 [p.8] | "d ≥ 2ln(⌈s/(P−d)⌉) + 5)"는 괄호가 맞지 않는다 | regime (i) 2(ln n + 5)로 읽는다. n=10K에서 ≈28이라는 §7 문장과 맞는다 [p.7]. 다만 Figure 14는 이 제약 없이 계산한 것으로 보인다(paper-unknowns.md 5절) |
| E5 | §5와 §7 [p.5, p.7] | ℓ 설정의 n/2d²와 regime (ii)의 n/d² | 2배 차이다. ℓ=1 영역에서는 영향이 없다 |
| E6 | Figure 11 [p.11]와 §9.1 [p.10] | 본문의 기본값 oversubscription 3.25, 그림의 RNG 점은 네 패널 모두 약 3.31–3.34 | 재현 목표는 그림 값으로 잡고 본문 값을 함께 적는다 |
| E7 | Figure 12 [p.11]와 §9.2 [p.10] | 본문은 "절반의 쌍에서 60개 넘게"라고 쓰고, 그림 판독 중앙값은 약 58.5–59다(CDF(60)≈0.76) | 같은 처리 |
| E8 | Figure 11 n 패널 [p.11] | 모델 곡선이 §7.3 식과 n=500에서 +0.14(3.16 대 3.02), n=4000에서 −0.08(3.66 대 3.74) 어긋난다. d, p, h 패널의 모델 곡선은 같은 식과 ±0.03 안에서 맞는다. 기본값 점(n=1000)의 모델 값도 n 패널(약 3.32)과 d 패널(약 3.27)이 서로 다르다 | 원인은 논문에 없다. Phase 1은 d, p, h 패널로 모델 구현을 검증한다 |
| E9 | §6 "Resulting graphs" [p.7] | "deterministic router-to-ShuffleBox connections"가 같은 절의 무작위 r-port 배정과 충돌 | 3절 표 참고 |
| E10 | §1 [p.2]와 Figure 14 [p.12] | "규모·포트 수와 무관" 대 그림 | C5 |
| E11 | §9.1 [p.10] | "가장 나쁜 값으로 추정"과 "선은 최솟값" | 5절 표 참고 |
