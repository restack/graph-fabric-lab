# 외부 저장소 검토: spraypoint-flow-bypass

- 작성일: 2026-12-07
- 대상: github.com/VincentNguyenDuc/spraypoint-flow-bypass. UW CSE 561(2026 가을) 과제이고 C++와 ns-3로 썼다. 사본은 `sources/ext/spraypoint-flow-bypass`(로컬, 라이선스가 없어 미배포)이고 HEAD는 `bccd3f9`(2026-12-06)다. 빌드하거나 실행하지 않았다. 코드, 보고서 PDF, git 이력만 읽었다.
- 목적: Phase 1(Figure 7, 11, 12, 13, 14 재현)의 교차 확인 대상이 될 측정값을 찾는다. 우리 선택과 다른 곳을 적는다.
- 태그: [외부 코드 경로:줄]은 HEAD의 파일이고 경로는 사본 루트 기준이다. [외부 보고서 §n, p.n]은 `report/report.pdf`(4쪽, 2026-12-07 06:03 KST 빌드)다. [외부 기록 커밋:경로]는 HEAD에서 지워졌지만 git 이력에 남은 파일이다. 우리 쪽 태그는 브리프 0절을 따른다. [추론, 스크래치 계산]은 이 검토에서 저장소 밖 스크립트로 직접 계산한 값이다. 스크립트는 Phase 1에서 다시 만든다.
- 이 저장소의 "f"는 두 가지 뜻으로 쓰였다. 11월 기록에서 f는 작은 flow의 바이트 비율이었고 12-06에 S로 이름을 바꿨다 [외부 기록 7671f73]. 이 문서는 바이트 비율을 S, 활성 비율을 f로 쓴다.

## 0. 요약

- 보고서는 미완성 초안이다. 결과 그림 3개와 표 1개가 자리표시자이고 Findings 대부분이 빨간 [TBD]다 [외부 보고서 §5, p.2–4]. 결과 파일은 커밋하지 않는다 [외부 코드 experiments/results/.gitignore:1-5; README.md:61]. 쓸 수 있는 수치는 HEAD의 보고서 §4.2와 표 하나, 그리고 git 이력의 세 파일에서 나온다. `VERIFICATION.md`(e65e736), `ANALYSIS.md`(d9f0eb7), 이전 보고서의 results.tex와 표(5e8c858)다.
- 교차 확인 대상은 n=1000, d=64, p=4, h=2, seed 561에서 잰 값이다. 경로 길이 1/2/3/4홉 0.1/6.3/25.6/68.0%. edge-disjoint path 중앙값은 비인접 59, 인접 58이다. 60 초과 비율은 비인접 27%다. LP r는 matching 10개 중 최악이 [3.12, 3.30] 구간이다. ECMP 균등 분할 r는 10–12다 [외부 기록 e65e736:VERIFICATION.md].
- LP는 HiGHS가 아니라 Garg–Könemann 근사로 풀고, 결과를 하한과 상한의 구간으로 낸다. 경로 집합과 분할 자유도는 우리 해석 A/B와 같다. ECMP 균등 분할 부하(우리 해석 C)는 이미 쟀다. 값은 LP의 약 3.4배다. 우리 프로토타입도 같은 값(10.75–12.0)을 냈다 [추론, 스크래치 계산].
- Phase 1 계획을 바꿀 것이 셋 있다(7절). 첫째, 그래프 생성기 기본값 "configuration model + 거부 표본추출"은 d=64에서 불가능하다. 둘째, ECMP 부하의 최댓값은 인접 쌍에서 출발지로 되돌아오는 트래픽이 만든다. 셋째, 작은 규모는 n=256, d=16이 논문의 비율을 지킨다.

## 1. 검증기가 논문과 비교하는 것

검증기는 `test/spraypoint-verifier/`다. 종료 코드는 구조 위반에만 1을 낸다 [외부 코드 test/spraypoint-verifier/main.cc:299]. 수치 비교에는 허용 오차도 판정도 없고 출력만 한다. CTest의 quick 라벨은 `--matchings=0`으로 LP를 건너뛴다 [외부 코드 test/spraypoint-verifier/CMakeLists.txt:13-18]. 기본 인자는 n=1000, d=64, p=4, h=2, seed 561, 표본 쌍 2000개, matching 10개, ε=0.05, 구간 목표 1%다 [외부 코드 test/spraypoint-verifier/main.cc:23-36].

보고된 결과는 HEAD의 보고서에 없다. `VERIFICATION.md`가 2026-11-08에 커밋 f6f823e의 검증기로 한 번 돌린 결과를 적었고, 11-20에 지워졌다 [외부 기록 e65e736:VERIFICATION.md]. f6f823e 이후 `spraypoint.cc`는 바뀌지 않았다. `oversubscription.cc`는 바이패스 기능이 더해졌지만 바이패스 없는 ECMP와 LP 경로의 논리는 같다(diff 확인). 그래서 이 결과는 HEAD 코드에도 해당한다 [추론].

| # | 검사 | 논문 근거 | 구현 | 판정 | 보고된 결과 (n=1000, d=64) | 우리 Phase 1 게이트 |
|---|---|---|---|---|---|---|
| V1 | 단순·대칭·d-정규 그래프 | 부록 D의 랜덤 정규 그래프 가정 [논문 p.19] | [외부 코드 test/spraypoint-verifier/checks.cc:78-98] | 위반 시 exit 1 | 위반 0 | 없음 |
| V2 | 레벨: WP0 = N(t), WP_l은 WP_{l−1}의 이웃, IR은 WP_ℓ의 이웃, OR은 WP_ℓ와 이웃이 아님, \|WP_l\| ≤ p\|WP_{l−1}\| | §5 [논문 p.4] | [외부 코드 test/spraypoint-verifier/checks.cc:117-161] | 위반 시 exit 1 | 위반 0. 평균 크기 WP0 = 64, WP1 = 256, IR = 679, OR = 0 | 없음. \|WP1\|이 정확히 p·d = 256이므로 S1(a) 순차·비중복과 같은 해석이다. (b)라면 겹침으로 약 230이 된다 [추론, 계산] |
| V3 | 포인팅: next hop 수 = min(h, 후보 수), 중복 없음, 후보 집합 안. IR → WP_ℓ(S2(a)). OR → IR이고, IR 이웃이 없는 OR은 IR까지 BFS 거리가 줄어드는 이웃(S3(a) 뒤 (b)) | §5 규칙 1–4 [논문 p.4], Definition F.1 [논문 p.22] | [외부 코드 test/spraypoint-verifier/checks.cc:192-253], 대체 규칙 [같은 파일:216-226] | 위반 시 exit 1 | 위반 0 | 없음. S1–S3 기본값이 우리와 같다. IR 이웃 없는 OR 노드 수를 세는 계수기(`deepOuterNodes`)는 우리 S3 계획의 "(b) 사용 횟수"와 같다 |
| V4 | 포인팅 루프 없음. 레벨 l 노드는 정확히 l+1 포인팅 홉(OR 제외) | 루프 없음 [논문 §5, p.5], 길이 Theorem E.4 [논문 p.21] | [외부 코드 test/spraypoint-verifier/checks.cc:255-275] | 위반 시 exit 1 | 최장 경로 4홉(논문 상한 ℓ+4 = 5) | 없음 |
| V5 | 경로 길이 분포. 모든 (s, t)와 스프레이 선택을 정확히 센다(표본 아님). 대상 Model 7.2 | §7.2, Figure 7 [논문 p.7] | DP [외부 코드 test/spraypoint-verifier/checks.cc:280-353], 모델 [외부 코드 test/spraypoint-verifier/paper-models.h:26-43] | 출력만 | 1/2/3/4홉 = 0.1/6.3/25.6/68.0%, 모델 0.1/6.4/25.6/67.9% | Figure 7 게이트와 설정이 다르다(논문은 p=2, 16, 검증기 기본값은 p=4). p=4 값은 우리 구현의 단위 검사로 쓴다 |
| V6 | edge-disjoint path. 무작위 2000쌍, 스프레이 arc와 포인팅 arc의 합집합에서 단위 용량 Dinic 최대 흐름. 인접·비인접을 나눠 본다. 대상 §9.2 문장과 Model 7.1 | §9.2 [논문 p.10], Definition F.2 [논문 p.22] | [외부 코드 src/spraypoint/spraypoint.cc:105-121; test/spraypoint-verifier/checks.cc:355-396; test/spraypoint-verifier/main.cc:220-242] | 출력만. 모델은 "a bound, not a fit"라고 찍는다 [외부 코드 test/spraypoint-verifier/main.cc:241-242] | 50 초과 100%. 60 초과는 비인접 27%, 인접 9%. 중앙값은 비인접 59, 인접 58 | D1 (p=0, h=2) 칸과 Figure 12. 아래 1.1 |
| V7 | oversubscription. 무작위 permutation 10개, 각 ToR이 전속 d. LP 구간과 ECMP 값. 대상 §9.1의 3.25와 Model 7.3 | §9.1 [논문 p.10], Figure 11 기본값 점 | [외부 코드 test/spraypoint-verifier/main.cc:244-298; test/spraypoint-verifier/oversubscription.cc:486-585] | 출력만. 구간 폭 1%가 목표이고 판정은 없다 | LP 최악 [3.12, 3.30], 모델 3.27. ECMP 최악 10–12 | Figure 11의 기본값 한 점. 아래 1.2 |

같은 기록의 n=256, d=16 결과(검증기 같은 커밋, seed 561)는 위반 0, 최장 5홉, 경로 길이 0.4/5.9/25.1/67.9/0.7%(모델 0.4/6.3/25.0/66.5/1.8%)다. edge-disjoint path 평균은 비인접 13.9, 인접 12.3이다(모델 13.8, 12.0). LP 최악은 [3.32, 3.48]이다(모델 3.30) [외부 기록 e65e736:VERIFICATION.md].

### 1.1 V6와 D1

- F.3 표의 p > 0 행은 인접 쌍(s ∈ WP0(t)) 식이고 p = 0 행이 비인접 식이다. min(d−p, d(1−e^{−(1−p/d)h}))에 p = d/4, h=2를 넣으면 0.75가 나와 표와 맞는다 [추론]. 그래서 V6의 인접·비인접 분리가 F.3의 구조와 맞는다.
- 비인접 중앙값 59/64 = 0.922는 F.3 (p=0, h=2) 0.865보다 0.057 높다. 인접 중앙값 58/64 = 0.906은 p=4의 인접 모델값 0.847보다 0.059 높다 [추론, 계산]. 단측 기준(중앙값 ≥ 표 값 − 0.05)은 둘 다 통과하고 양측 ±0.05는 둘 다 실패한다. D1 제안의 근거를 독립 구현이 다시 확인한 셈이다.
- Figure 12 판독값(중앙값 58.6, CDF(60) ≈ 0.76이라 60 초과 약 24%)과도 맞는다(`paper-unknowns.md` 10절). 외부 저장소는 60 초과 27%를 "논문은 절반"이라며 불일치로 적었다. 그 "절반"은 논문 본문 문장이고 그림과 어긋난다(`paper-crosscheck.md` E7). 외부 측정은 그림 쪽과 맞는다.
- n=256, d=16에서는 평균이 모델과 거의 같다(13.9/16 = 0.869 대 0.865). d=64에서는 중앙값이 모델보다 0.057 높다. 모델 대비 여유가 d와 함께 커질 수 있다 [추론, 평균과 중앙값을 섞은 비교라 약한 근거].
- 다루지 않는 것: k-shortest(k=8, 64) 비교곡선, F.3의 다른 칸(p = d/4, d/3, d/2, h = 1, 4).

### 1.2 V7과 Figure 11

- LP 구간 [3.12, 3.30]은 본문 3.25를 포함한다. 그림의 기본값 점(3.31–3.33)보다는 상한이 0.01–0.03 낮다. 판독 정밀도(±0.03) 안이다. matching 10개 대 논문 100개 차이도 있다. 최악값은 표본이 많을수록 커진다.
- 구간 폭이 약 5%라 3.25와 3.32를 가르지 못한다 [외부 기록 e65e736:VERIFICATION.md]. HiGHS 정확해는 이 구간 안에 떨어져야 한다. 그래프 인스턴스는 다르므로 seed 변동만큼의 여유를 둔다.
- Figure 11의 나머지 25점(n, d, p, h 변화), Figure 13 패턴의 LP, Figure 14는 검증기에 없다.

### 1.3 검증기 밖에서 잰 교차 확인 값

- 그래프 거리 분포(n=1000, d=64): 1/2/3홉 쌍 6.4/92.3/1.2%, 평균 1.95. 모델은 P(L ≤ k) = 1 − e^{−d^k/n}로 6.2/92.1/1.7%다 [외부 코드 report/tables/bypass-distances.tex:5-9; test/bypass-model/main.cc:346-349]. 1홉 비율은 d/(n−1) = 6.41%로 정확히 정해진다 [추론].
- Spraypoint 평균 경로 3.61홉이다 [외부 보고서 §4.2, p.2]. Model 7.2(p=4)의 평균 3.613과 맞는다 [추론, 계산].
- 최단 경로 edge-disjoint path 수 c: 인접 쌍은 1. 2홉 쌍은 공통 이웃 수로 Poisson(d²/n = 4.1)을 c ≥ 1로 조건 지운 분포. 전체 쌍의 약 12%가 c = 1이다 [외부 보고서 §4.2, p.2; 외부 코드 test/bypass-model/main.cc:363-379]. 브리프 Phase 1-3의 "ECMP shortest path" 기준선의 교차 확인 값이다.

## 2. oversubscription 계산 방식

### 2.1 LP

- 정식화: Spraypoint 경로로 제한한 maximum concurrent flow다. 경로는 출발지 이웃 d개 중 아무 데로 한 번 스프레이한 뒤 목적지의 포인팅 DAG를 따른다. 스프레이 분할과 포인팅 분할이 모두 자유 변수다 [외부 코드 test/spraypoint-verifier/oversubscription.h:51-55; test/spraypoint-verifier/oversubscription.cc:33-75]. 경로 위에서 출발지를 다시 지나면 출발지의 포인팅 arc를 쓴다. 이는 논문 규칙과 같다 [외부 코드 test/spraypoint-verifier/oversubscription.cc:120-138].
- 풀이: Garg–Könemann이다 [외부 코드 test/spraypoint-verifier/oversubscription.cc:486-585]. 매 phase 뒤 두 경계를 계산한다. 하한 쪽 λ는 흐름을 최대 링크 부하로 나눈 실행 가능해다 [같은 파일:557-564]. 상한 쪽 λ는 LP 쌍대 D(l)/α(l)이다 [같은 파일:566-575]. 둘 다 검증 가능한 경계라 r는 인증된 구간 [lower, upper]로 나온다. ε=0.05, 구간 목표 1%, phase 상한 10000이다. 실제 구간 폭은 약 5%였다 [외부 기록 e65e736:VERIFICATION.md].
- 비용: n=1000 실행 하나(matching 10개 × S 13개 = GK 130회와 ECMP)가 16코어에서 약 20분 걸린다 [외부 코드 experiments/01-bypass-model.sh:7]. GK 한 번에 약 2.5 코어·분이다 [추론, 계산]. 논문은 LP 한 건에 수 시간이라고 쓴다 [논문 §9.1, p.10].
- 수요: 고정점 없는 순열(derangement)이다. 섞은 뒤 고정점을 다음 칸과 바꿔 없앤다 [외부 코드 src/spraypoint/matching.cc:20-33]. 각 ToR은 d(전속)를 보낸다. 우리 D = d·M과 같다. 논문의 "perfect unidirectional matching"과 같다 [논문 §9.1, p.10]. matching 시드는 seed+1000+k다 [외부 코드 test/spraypoint-verifier/main.cc:257].
- doubly stochastic 행렬은 LP에 넣지 않는다. 패턴 행렬(clique, hubs, matchings)은 ECMP로만 잰다 [외부 코드 experiments/02-pattern-model.sh:1-7, 21].

### 2.2 ECMP 균등 분할

- 스프레이는 이웃마다 1/d, 포인팅 노드는 next hop마다 1/|next_hops|로 고정한다. 유체 흐름을 DAG 위상 순서로 흘려 r = 최대 링크 부하로 정한다 [외부 코드 test/spraypoint-verifier/oversubscription.cc:325-342, 344-419]. 우리 해석 C와 같다.
- 임의 ToR 수준 행렬은 목적지별로 모아 DAG를 한 번만 지난다. 분할이 선형이라 가능하다 [외부 코드 test/spraypoint-verifier/oversubscription.cc:421-475]. f=1 matchings와 permutation 경로가 1e-9 안에서 같은 값을 내는지 실행 때마다 확인한다 [외부 코드 test/bypass-model/main.cc:596-607].
- 결과: n=1000, d=64에서 10–12 [외부 기록 e65e736:VERIFICATION.md]. n=256, d=16에서 9.9 [외부 기록 5e8c858:report/tables/permutation-saturation.tex]. n=128, d=20에서 약 8.3이다. 스크립트 주석의 "포화 부하 (20/6)/r ≈ 0.4"에서 역산했다 [외부 코드 experiments/03-permutation.sh:12-14] [추론, 계산]. LP와의 비는 각각 약 3.4, 2.9, 2.8이다(LP 대신 n=128은 Model 7.3 값 2.97을 썼다) [추론, 계산].

### 2.3 우리 계획과의 비교

| 항목 | 외부 저장소 | 우리 계획 (`paper-unknowns.md` 2절) |
|---|---|---|
| LP 경로 집합과 분할 | 스프레이 + 포인팅, 분할 자유 | 해석 A/B. 같다. 외부 보고서는 "the paper's LP picks the split"라고 논문이 정한 것처럼 쓴다 [외부 보고서 §4.1, p.2]. 논문에 그런 문장은 없다(우리는 [추론]으로 둔다) |
| 풀이 | GK 근사, 구간 폭 약 5% | HiGHS 정확해 |
| 정식화 단위 | 경로 기반(DAG 최단 경로 탐색) | 목적지별 arc 기반(해석 B). 같은 최적값 |
| 수요 | derangement, ToR당 d | 같음 |
| matching 수 | 10 | 논문을 따라 100 |
| Model 7.3 | μ5에 σ5를 쓴다(E1 수정과 같음). max(·, 0)는 없다 [외부 코드 test/spraypoint-verifier/paper-models.h:47-67] | 같은 식. 기본값 3.271이 외부 보고서의 3.27과 맞는다 [외부 보고서 §4.2, p.2] |
| ECMP 부하 | 해석 C와 같다. 보조 측정이 아니라 바이패스 비용 계산의 주 지표다 | 브리프 3절 보조 관찰, H3 |
| fat-tree | 없다 | Figure 13, 14용으로 구현 |
| 패턴 행렬의 r | ECMP만 | Figure 13은 LP, ECMP는 보조 |

### 2.4 ECMP 10–12의 독립 확인과 원인

우리 해석(S1(a), S2(a), S3(a))으로 따로 구현해 같은 값을 냈다 [추론, 스크래치 계산]. 그래프는 `networkx.random_regular_graph(64, 1000)`, seed 561과 562, derangement 5개, 균등 분할이다.

| 항목 | 값 |
|---|---|
| ECMP r (최대 arc 부하) | 11.00, 11.25, 10.75 (seed 561), 11.00, 12.00 (seed 562) |
| 평균 arc 부하 | 3.616–3.619. 평균 Spraypoint 경로 길이와 같다(모든 ToR이 d를 보내므로) |
| arc 부하 99.9 백분위 | 8.00–8.25 |
| 인접 쌍(순열당 60–61개)에서 출발지로 되돌아와 s→t arc로 나가는 포인팅 트래픽 | 평균 4.8–5.0, 최대 8.25–8.5 (공정 몫 1) |
| 비인접 쌍에서 가장 붐비는 WP0→t arc의 포인팅 트래픽 | 평균 3.1, 99 백분위 4.75–5.25, 최대 6–7 |

- 뜨거운 arc는 모두 어떤 목적지의 마지막 홉(WP0 → t)이다. 그 목적지 하나에서 7–9.5단위가 오고, 다른 목적지 4–13개에서 2단위 남짓이 더해진다.
- 원인은 둘이다. 첫째, 목적지마다 64단위가 WP0 64개로 고르게 나뉘지 않는다. 둘째, s가 t의 이웃이면 s도 WP0(t)에 있다. s의 WP1 이웃들이 h=2 next hop 중 하나로 s를 고르므로, s가 뿌린 트래픽 중 약 5단위가 s로 돌아와 s→t 링크 하나로 나간다. 직접 스프레이분 1을 더하면 그 링크는 공정 몫의 약 6배를 진다. 논문은 s와 t가 이웃이어도 스프레이한다 [논문 §5, p.4]. LP는 s로 돌아오지 않는 스프레이 이웃을 골라 이 집중을 피한다 [추론].
- 이 값은 무한히 많은 flow를 가정한 유체 균등 분할이다. flow 수가 적은 실제 해싱은 더 나쁘다. 외부 ns-3 실행에서도 비용이 유체 포화점보다 조금 일찍 나타났다 [외부 기록 5e8c858:report/sections/results.tex].

## 3. 트래픽 패턴 생성기와 논문 §9.3

논문 정의: 노드는 ToR이다. 패턴마다 활성 비율 f가 있다. 행렬 안의 flow는 모두 같은 크기이고 행과 열의 합이 노드의 로컬 용량과 같다. f마다 행렬 100개를 만든다 [논문 §9.3, p.11].

| 패턴 | 논문 | 외부 구현 | 차이 |
|---|---|---|---|
| clique | 무작위로 고른 f 비율 노드끼리 주고받는다 | 활성 k개가 서로에게 1/(k−1)씩 보낸다. 활성 노드의 행과 열 합이 1이다 [외부 코드 src/spraypoint/router-traffic.cc:119-131] | 없음 |
| hubs | f 비율 노드가 hub이고 다른 모든 노드와 주고받는다 | hub가 끼는 모든 순서쌍(hub끼리 포함)에 1/(n−1). hub의 행과 열 합은 1, 비hub는 k/(n−1)이다 [외부 코드 src/spraypoint/router-traffic.cc:132-145] | 논문 문장대로 모든 행과 열을 용량에 맞추는 것은 flow 크기가 모두 같으면 불가능하다. 외부 구현은 가장 바쁜 노드(hub)를 용량에 맞춘다. 합리적인 해석이고 우리도 같은 해석을 쓴다 [추론] |
| matchings | 노드가 다른 한 노드에 모든 트래픽을 보낸다. f=0.2면 노드 20%가 matching에 참여한다 | 활성 k개 안의 derangement, 수요 1 [외부 코드 src/spraypoint/router-traffic.cc:88-97, 146-151] | 없음. 받는 쪽도 활성 집합 안이다. "unidirectional"(순열)이고 양방향 짝(involution)이 아니다 |
| 활성 집합 | 무작위 | 행렬 시드로 섞은 순서의 앞 round(f·n)개, 최소 2(hubs는 1) [외부 코드 src/spraypoint/router-traffic.cc:63-76] | 없음 |
| f 격자 | 논문에 없음(판독 약 0.05 간격) | 0.05, 0.1, 0.15, 0.2, 0.3, …, 1 [외부 코드 experiments/02-pattern-model.sh:12] | 0.2 위는 0.1 간격 |
| 행렬 수 | 100 | 100 [외부 코드 experiments/02-pattern-model.sh:21] | 없음 |
| r | 행렬별 LP r | ECMP만 | 외부 결과는 Figure 13과 직접 비교할 수 없다 |
| 토폴로지 | n=960, d=64, worst 3:1(우리 추론 p ≥ 14) | n=1000, d=64, p=4와 n=128, d=20 | 같은 그림의 조건이 아니다 |

결론: 생성기 의미는 우리 해석과 같다. 결과는 커밋되지 않았고 ECMP만 쓰므로 Figure 13의 교차 확인 수치는 없다.

## 4. 우리 연구 질문과 닿는 발견

아래 ns-3 수치는 지금의 네트워크(n=128, d=20)가 아니라 이전 네트워크에서 나왔다. n=256, d=16, 라우터당 호스트 4개, 링크 100 Gbps, 500 ns 지연이다. 라우터 큐는 drop-tail 100패킷이고 ECN은 없다. flow마다 새 TCP 연결을 열고 최소 RTO는 1 ms다. 작은 flow는 10 KB, 큰 flow는 1 MB이고 큰 flow가 10%다. 시드는 3개다 [외부 기록 d9f0eb7:ANALYSIS.md; 5e8c858:report/sections/results.tex]. 현재 HEAD의 03, 04 실험 결과는 공개되지 않았다.

### 4.1 RQ4·H3: ECMP 균등 분할과 LP의 차이

- worst-case permutation에서 ECMP r는 LP의 약 3배다(2.2절). 규모 세 곳에서 2.8–3.4배다 [추론, 계산].
- 이 차이는 포화 부하로 바로 나타난다. n=256, d=16, 호스트 4개에서 ECMP r = 9.9라 permutation이 호스트 부하 L* = (d/4)/r = 0.40에서 가장 붐비는 링크를 채운다 [외부 기록 5e8c858:report/tables/permutation-saturation.tex]. 같은 행렬을 LP 분할로 보내면 r ≈ 3.4라 L* ≈ 1.18이 되어 호스트 전속에서도 막히지 않는다 [추론, 계산]. ToR이 4:1로 여유가 있는 패브릭도 flow 해싱만으로 40% 부하에서 막힌다.
- ns-3의 실제 해싱은 유체 ECMP보다 조금 나쁘다. 바이패스 실험에서 큰 flow의 손실은 유체 포화점보다 조금 앞서 시작했다 [외부 기록 5e8c858:report/sections/results.tex].
- 균일 트래픽(호스트 무작위 쌍, 부하 0.5)에서 목적지로 들어오는 트래픽 중 가장 붐비는 이웃의 몫은 0.12다. d=16이라 균등하면 0.0625다. 가장 붐비는 링크는 평균 링크의 1.95배다 [외부 기록 d9f0eb7:ANALYSIS.md]. 2.4절의 마지막 홉 불균형이 패킷 시뮬레이션에서도 보인다 [추론].

### 4.2 RQ4: 작은 flow와 큰 flow

외부 연구의 주제는 작은 flow를 최단 경로로 보내는 바이패스다. 한 쌍의 트래픽 일부를 단일 경로에 고정할 때의 비용을 잰 결과로 읽을 수 있다.

| S (바이트 비율) | 1% | 5% | 10% | 20% | 30% |
|---|---|---|---|---|---|
| n=1000, d=64, ECMP 유지율(checker) | 96% | 81% | 68% | 50% | 38% |
| n=1000, d=64, LP 분할 유지율(checker) | 100% | 98% | 49% | 24% | 16% |
| n=256, d=16, ECMP 유지율 | 99% | 96% | 92% | 82% | 71% |
| n=256, d=16, LP 분할 유지율 | 100% | 101% | 101% | 56% | 37% |

출처: [외부 기록 5e8c858:report/tables/model-throughput.tex]. 유지율은 바이패스 없을 때 r ÷ 바이패스 있을 때 r이고, 10개 permutation과 3 seed의 평균이다.

- LP 분할에서는 S ≲ 5%까지 공짜다. 그 위는 r ≈ S·d/c로 커진다. c = 1인 쌍(인접 쌍과 공통 이웃이 하나인 2홉 쌍)이 병목이다 [외부 보고서 §4.2, p.2].
- ns-3 permutation(n=256, d=16, 부하 0.3–0.4)에서 가장 느린 1% 큰 flow의 goodput 손실은 S=8.3%에서 6–7%, 20%에서 17–35%, 30%에서 39–76%다 [외부 기록 5e8c858:report/sections/results.tex]. 인접 쌍의 작은 flow 타임아웃은 S=30%, 부하 0.4에서 1.5%에서 9.5%로 늘었다. S=8.3%, 부하 0.4에서도 1.8%에서 3.9%로 늘었다. 그때 가장 느린 큰 flow의 손실은 7%뿐이었다 [같은 곳].
- 균일 트래픽에서는 비용이 없었다. 큰 flow 평균 goodput이 오히려 2.0–17.6% 올랐다 [같은 곳].
- 해석 [추론]: AI 학습의 점대점 단계(파이프라인 병렬)는 permutation에 가깝다. 쌍의 트래픽을 최단 경로에 고정하는 라우팅은 그 패턴에서 비싸다. MoX의 min-hop 결과(`related-work.md`)와 같은 방향이다.

### 4.3 RQ4: ns-3 위 TCP와 Spraypoint

- 구현: 라우터별 IPv4 라우팅 프로토콜이다. 입력 포트로 VRF를 고른다(호스트에서 오면 스프레이, 패브릭에서 오면 포인팅). 매 홉 5-tuple 해시로 next hop을 고르므로 한 flow는 경로 하나만 쓰고 재정렬이 없다 [외부 코드 src/tcp/spraypoint-routing.h:15-19]. 해시 키에 현재 라우터와 목적지 라우터가 들어가 홉 사이 해시 편향(polarization)이 없다 [외부 코드 src/spraypoint/spraypoint.cc:80-96]. 실제 스위치는 다를 수 있다.
- TCP 설정: MSS 1448, 지연 ACK 없음, 최소 RTO 1 ms, 연결 타임아웃 10 ms다 [외부 코드 src/tcp/tcp-experiment.cc:30, 165-171]. 혼잡 제어 알고리즘은 따로 지정하지 않아 ns-3 기본값이다. ECN, PFC, DCTCP, RoCE는 없다.
- 기준선 수치(균일, 부하 0.5, 호스트 4개): 작은 flow 패브릭 홉은 인접 3.30, 그 외 3.64다. 중앙 FCT는 16.9 µs와 18.1 µs, 타임아웃 비율은 1.32%와 1.38%다. 큰 flow 평균 goodput은 20.0 Gbps이고 가장 느린 1%는 5.56 Gbps다. 큐가 한 번이라도 찬 링크는 44%, 실행당 큐 드롭은 124,000개다 [외부 기록 d9f0eb7:ANALYSIS.md].
- 호스트를 6, 8개로 늘려 패브릭을 더 채우면(같은 부하 0.5) 평균 링크 이용률은 0.65, 0.77이다. 드롭은 564k, 1,539k로 늘고 큰 flow 평균 goodput은 13.1, 8.0 Gbps로 떨어진다 [외부 기록 5e8c858:report/tables/uniform-hosts.tex].
- 한계: 1 MB flow는 100 Gbps에서 slow start 안에 끝나므로 큰 flow goodput은 경로 용량보다 TCP 시작 단계를 잰다 [추론]. drop-tail과 새 연결 때문에 꼬리는 큐잉보다 손실이 정한다. 외부 저자도 같은 한계를 적었다 [외부 기록 d9f0eb7:ANALYSIS.md]. RoCE·PFC 기반 collective 완료 시간(RQ4)과는 거리가 있다.

## 5. 오류와 의문스러운 선택

| # | 내용 | 위치 | 영향 |
|---|---|---|---|
| X1 | 검증기의 수치 비교(경로 길이, edge-disjoint path, oversubscription)에 허용 오차와 판정이 없다. 종료 코드는 구조 위반만 본다. quick 테스트는 LP를 건너뛴다 | [외부 코드 test/spraypoint-verifier/main.cc:299; test/spraypoint-verifier/CMakeLists.txt:13-18] | "검증 통과"는 구조 규칙만 뜻한다 |
| X2 | edge-disjoint path의 "60 초과 절반" 불일치를 ShuffleBox 토폴로지 탓으로 돌린다. 실제로는 논문 본문과 그림이 어긋나는 것이고 측정은 그림과 맞는다 | [외부 기록 e65e736:VERIFICATION.md] | 원인 추정이 틀렸다. 측정값은 쓸 만하다 |
| X3 | 그래프 생성기는 서로 겹치지 않는 완전 matching d개의 합집합이다. 각 matching은 무작위 시작점부터 첫 비이웃을 고르는 탐욕 방식이다. 균등 랜덤 정규 그래프가 아닌데 `VERIFICATION.md`는 "uniform random regular graph"라고 부른다 | [외부 코드 src/spraypoint/spraypoint.cc:126-184] | 확장성 성질은 비슷할 것이다 [추론]. 분포는 우리 생성기와 다르다 |
| X4 | n이 홀수이고 d가 짝수면 생성자 가드(n·d 짝수)를 통과한다. 그런데 완전 matching이 불가능해 마지막 노드에서 `rng() % 0`, 즉 0으로 나누기(정의되지 않은 동작)가 된다 | [외부 코드 src/spraypoint/spraypoint.cc:31, 146-147] | 논문 그림의 n(250 간격, 960)은 짝수라 걸리지 않는다 |
| X5 | GK를 ε=0.05로 돌리면 구간 1% 목표에 닿기 전에 종료 조건(volume ≥ 1 또는 phase 상한)에 걸린다. 두 경계가 인증되므로 결과는 틀리지 않고, 구간이 약 5%로 남을 뿐이다 | [외부 코드 test/spraypoint-verifier/oversubscription.cc:521, 532-543, 577] | 3.25와 3.32를 가르지 못한다. 그림 스크립트는 구간 중점을 쓴다 [외부 코드 experiments/analysis/report_figures.py:223] |
| X6 | bypass-model의 `model_ecmp`는 O_ecmp 자리에 평균 Spraypoint 경로 길이(3.61, 주석대로 하한)를 넣는다. 보고서 식은 O_ecmp를 가장 붐비는 링크로 정의하고 그 값은 10–12다. 그래서 summary.txt와 CSV의 `model_ecmp`는 S=0에서 약 3배 낮다. 보고서 그림은 측정한 `ecmp_r`로 다시 계산해 맞는다 | [외부 코드 test/bypass-model/main.cc:298-307, 456; experiments/analysis/report_figures.py:229-230; 외부 보고서 §4.2, p.2] | 우리가 그 CSV를 볼 일은 없다. 평균 경로가 ECMP r를 대신할 수 없다는 증거로는 쓸 만하다 |
| X7 | n=128, d=20을 "모델 구간 안"이라 부른다. 실제로 맞는 것은 조건 (i) d ≥ 2(ln n + 5) = 19.7 하나다. pd/n = 0.625(논문 0.256), d ≫ ln²n(20 대 23.5)은 어긋난다. 3홉 경로가 62.5%(논문 규모 25.6%), Model 7.3은 2.97(논문 규모 3.27)이다. 이전 네트워크 n=256, d=16은 조건 (i)을 어기지만 d/n과 pd/n이 논문과 거의 같았다(0.0625 대 0.064, 0.25 대 0.256) | [외부 코드 README.md:52; 외부 보고서 §4.1, p.1] [추론, 계산] | 현재 ns-3 결과는 논문 규모와 다른 구조에서 나온다 |
| X8 | 보고서 본문은 거리 분포를 6.4/92.2/1.4%로 쓰고 표는 6.4/92.3/1.2%로 쓴다 | [외부 보고서 §4.2, p.2; 외부 코드 report/tables/bypass-distances.tex:5-7] | 작다 |
| X9 | matching 10개(논문 100), 검증 seed 하나 | [외부 코드 test/spraypoint-verifier/main.cc:31; 외부 기록 e65e736:VERIFICATION.md] | 최악값이 낮게 나올 수 있다 |
| X10 | 검증기는 Figure 7을 p=4에서만, Figure 12를 Spraypoint만, Figure 11을 기본값 한 점에서만 본다. Figure 13, 14와 fat-tree가 없다 | 1절 표 | 우리 재현 범위의 일부만 덮는다 |
| X11 | 보고서가 미완성이다(Findings 자리표시자, 그림 3개 없음). 공개된 결과 수치는 HEAD에 없다 | [외부 보고서 §5–6, p.2–4] | 인용할 수치는 git 이력의 지워진 파일에서 온다. 그 결과를 낸 코드와 네트워크는 HEAD와 다르다 |

## 6. 라이선스와 다시 구현할 아이디어

LICENSE 파일이 없다. 저작권자가 권리를 모두 가진 것으로 본다 [추론]. 읽고 인용할 수는 있지만 코드를 복사하지 않는다. 아래는 아이디어만 가져와 Python으로 새로 쓴다.

1. 구조 검증기 [외부 코드 test/spraypoint-verifier/checks.cc:59-278]. 목적지마다 레벨 소속, next hop 후보, 개수 = min(h, 후보 수), 중복 없음, 루프 없음, 레벨 l의 포인팅 홉 = l+1을 본다. IR 이웃 없는 OR 노드를 센다(S3 사용 횟수). 우리는 판정과 허용 오차를 붙인다.
2. 경로 길이 분포를 표본 없이 정확히 구하는 DP [외부 코드 test/spraypoint-verifier/checks.cc:280-353]. 목적지마다 포인팅 DAG에서 "k홉에 도착할 확률"을 위상 순서로 계산한다. 스프레이 대상 x의 가중치를 d − [x ∈ N(t)]로 둔다.
3. edge-disjoint path = 스프레이 arc ∪ 포인팅 arc 위 단위 용량 최대 흐름. 인접·비인접으로 나눠 보고한다. F.3의 행 구조와 맞는다.
4. 목적지별로 모은 ECMP 유체 부하 [외부 코드 test/spraypoint-verifier/oversubscription.cc:421-475]. 목적지 하나에 DAG를 한 번 지나 임의 행렬을 O(n·(n + |P_t|))에 처리한다. permutation 경로와 행렬 경로가 같은 값을 내는지 확인하는 테스트도 함께 쓴다 [외부 코드 test/bypass-model/main.cc:596-607].
5. LP 결과의 인증. HiGHS 해가 나오면 쌍대 경계 D(l)/α(l)로 검산할 수 있다. HiGHS가 n=4000(Figure 11 n 패널 끝)에서 느리면 GK 구간을 대체 수단으로 쓴다.
6. 최단 경로 c의 지름길. 거리 ≤ 2면 next hop 수가 곧 c다 [외부 코드 test/spraypoint-verifier/oversubscription.cc:257-277].
7. 홉마다 현재 라우터 id를 해시 키에 넣어 polarization을 피하는 방식. Phase 3 시뮬레이터에서 polarization을 켜고 끄는 축으로 쓸 수 있다 [추론].
8. 출발지 스프레이의 load-aware 물 채우기(water-filling) [외부 코드 test/spraypoint-verifier/oversubscription.cc:295-323]. ECMP와 LP 사이의 중간 지점으로 RQ4에서 쓸 수 있다 [추론].

## 7. Phase 1 계획에 주는 변경

1. **그래프 생성기.** `paper-unknowns.md` 8절의 기본값 "configuration model + 거부 표본추출"은 d=64에서 불가능하다. 단순 그래프일 확률이 약 exp(−(d²−1)/4) ≈ e^{−1024}이다 [추론, 계산]. 외부 코드도 같은 이유로 다른 생성기를 썼다 [외부 코드 src/spraypoint/spraypoint.cc:126-130]. `networkx.random_regular_graph`(Steger–Wormald, Kim–Vu 계열)로 바꾼다. 이 생성기의 점근 균등성은 d = O(n^{1/3−ε})에서만 보장된다(networkx 3.7 문서). n=1000, d=64는 그 밖이므로 그렇게 적는다. 2.4절 계산에서 n=1000, d=64를 문제없이 만들었다.
2. **D1.** 외부 측정(비인접 중앙값 0.922d, 인접 0.906d)이 F.3/Lemma F.7 값보다 0.057–0.059 높다. 단측 기준 제안을 지지한다. 양측 ±0.05였다면 독립 구현도 떨어진다.
3. **ECMP 보조 측정의 예상값.** 기본값에서 r_ECMP ≈ 10.75–12, LP의 약 3.4배다. 쌍 종류(인접, 비인접)와 arc 종류(스프레이, 마지막 홉, 중간)별로 나눠 보고한다. 최댓값은 인접 쌍의 되돌아오는 트래픽과 마지막 홉 불균형이 만든다(2.4절). H3의 "transport가 메울 몫"은 유체 수준에서 이미 3배다.
4. **Figure 11 기본값 교차 확인.** HiGHS의 matching 10개 최악값은 외부 구간 [3.12, 3.30] 근처여야 한다. 벗어나면 LP 정식화나 그래프를 의심한다. matching 100개 값은 그림 판독 3.31–3.33과 비교한다.
5. **작은 규모 선택.** 브리프의 S(n=128, d=16)는 p=4에서 pd/n = 0.5라 3홉 경로가 50%다. 논문 규모(25.6%)와 경로 구성이 다르다 [추론, 계산]. n=256, d=16은 d/n과 pd/n이 논문과 거의 같고(0.0625, 0.25) 외부 수치가 있다. 경로 길이 0.4/5.9/25.1/67.9/0.7%, edge-disjoint path 평균 13.9/12.3, LP [3.32, 3.48], ECMP 9.9다. 작은 규모 교차 확인용으로 n=256, d=16을 추가하기를 제안한다. 조건 (i)은 어기므로(필요 d ≥ 21.1) 모델 오차 분석에는 쓰지 않는다.
6. **단위 검사 값.** n=1000, d=64, p=4에서 경로 길이 0.1/6.3/25.6/68.0%, 평균 3.61. 레벨 크기 64/256/679/0. 그래프 거리 6.4/92.3/1.2%. c = 1인 쌍 약 12%. 우리 구현이 이 값들에서 크게 벗어나면 구현을 먼저 의심한다.
