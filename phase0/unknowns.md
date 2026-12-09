# Phase 0. 미확인 항목별 결과

- 작성일: 2026-12-07
- 대상: 브리프 10절의 두 목록(찾아봤지만 확인하지 못한 것 8건, 찾아보지 않은 것 4건)과 Phase 0 작업자가 새로 올린 미확인 항목 37건. 브리프 4절 Phase 0 완료 기준의 "미확인 항목별 결과"다.
- 근거 파일은 넷이다. `phase0/paper-crosscheck.md`, `phase0/paper-unknowns.md`, `phase0/talk-and-press.md`, `phase0/related-work.md`. 새로 조사한 것은 없다. 근거 칸은 파일 이름과 절 번호다.
- 수정된 2절은 `phase0/section2-revised.md`에 있다.

상태는 넷이다.

| 상태 | 뜻 |
|---|---|
| 해소 | 네 파일의 근거로 질문에 답했다 |
| 일부 해소 | 질문의 일부에 답했거나, 답이 [추론]에 기댄다 |
| 미확인 | 찾아봤지만 확인하지 못했다 |
| 미조사 | 찾아보지 않았다 |

## 집계

| 묶음 | 해소 | 일부 해소 | 미확인 | 미조사 | 합계 |
|---|---|---|---|---|---|
| 브리프 10절, 찾아봤지만 확인하지 못한 것 | 1 | 4 | 3 | 0 | 8 |
| 브리프 10절, 찾아보지 않은 것 | 4 | 0 | 0 | 0 | 4 |
| Phase 0에서 새로 나온 항목 | 0 | 1 | 22 | 14 | 37 |
| 합계 | 5 | 5 | 25 | 14 | 49 |

## 1. 브리프 10절: 찾아봤지만 확인하지 못한 것

| 항목 | 상태 | 결과 한 줄 | 근거 |
|---|---|---|---|
| B1. 9–45% 범위에서 어느 oversubscription이 9%이고 어느 쪽이 45%인지. 1:1에서의 절감 폭 | 해소 | 9%는 1:1, 최대 규모(32포트 8192대 8.5%, 128포트 524K대 8.6%)다. 45%는 3:1, 최대치의 25%·50% 규모다. 1:1 절감은 작은 두 규모에서 20%, 최대 규모에서 약 8.5%다 [논문 Figure 14, §9.4, p.12] | paper-crosscheck C4·C5, paper-unknowns 5.1 |
| B2. 발표의 랜덤 링크 장애 그래프의 설정 | 일부 해소 | 슬라이드(24:55–25:57)를 찾아 축, 패널, 계열, 판독값을 기록했다. 토폴로지 크기, 설계 oversubscription, fat-tree 구성, 시행 수, 음영 통계량, "ideal"의 정의, 장애 대상 링크 범위, 활성 비율 f는 슬라이드와 발언에 없다. Figure 13 설정과 f=1이라는 추정은 [추론]이다 | talk-and-press 2.1–2.4, 7 |
| B3. h의 정확한 포워딩 의미와 point 단계의 세부 규칙 | 일부 해소 | h는 스프레이 뒤 eligible next hop 수이고, 포인팅 규칙 네 개와 부모 정의가 논문에 있다 [논문 §5 p.4, Definition F.1 p.22]. 논문만으로 정해지지 않는 구현 선택지 S1–S6이 남는다(아래 목록). 브리프 7절의 멈춤 조건 "포워딩 규칙을 확정할 수 없는 경우"에 해당하고, 선택지마다 해석 둘을 정리했다 | paper-crosscheck 4절, paper-unknowns 1.1–1.3 |
| B4. LP가 최적화하는 자유도(스프레이 분할까지 포함하는지) | 일부 해소 | LP의 목적(maximum concurrent flow)과 r의 정의는 논문에 있다. 분할이 LP 변수라는 말은 논문에 없고, 변수로 본 것은 [추론]이다. ECMP 균등 분할 부하는 논문 어디에도 없다 | paper-unknowns 2.1–2.3, 11절 4 |
| B5. Figure 13 fat-tree의 구체 구성과 저-f에서 fat-tree가 이기는 메커니즘 | 일부 해소 | 논문은 서버·ToR 수만 주고 계층 수도 쓰지 않는다. 128포트 3-tier, aggregation 3:1 구성(FT-A)이 45%와 맞는다 [추론]. clique·hubs의 메커니즘은 논문에 있다(RNG의 edge-disjoint path가 h=2에서 10% 적음). matchings의 큰 격차는 설명이 없다 | paper-crosscheck C6, paper-unknowns 4.1–4.3 |
| B6. 69%, 40%, 27%의 비교 대상인 "이전 설계"의 구성 | 미확인 | 발표는 "our older design"이라고만 말한다. 블로그, InfoQ, Network World, Amazon News 영상, 논문 모두 설명하지 않는다. 같은 3:1의 감소가 45%인데 69%는 그보다 크므로 Figure 13의 fat-tree와 다른 구성일 수 있다 [추론] | talk-and-press 4, 7; paper-crosscheck 2절 |
| B7. 논문의 코드·아티팩트 공개 여부 | 미확인 | 논문 v3 본문·부록·참고문헌을 다시 검색했고 공개 언급이 없다. arXiv 초록 페이지와 저자 페이지는 보지 않았다(N20) | paper-unknowns 7 |
| B8. Amazon의 multipath transport가 SRD인지 | 미확인 | 이름은 어느 자료에도 없다. 논문은 multipath transport의 예로 SRD 논문(Shalev et al. 2020, 참고문헌 [42])을 인용한다. 발표 28:54는 두 음성 인식 모두 "RRD"다. SRD는 [추론]으로 남는다 | paper-crosscheck 7절, talk-and-press 4, paper-unknowns 9 |

## 2. 브리프 10절: 찾아보지 않은 것

| 항목 | 상태 | 결과 한 줄 | 근거 |
|---|---|---|---|
| B9. MoSE, ACOS의 본문 | 해소 | 둘 다 읽었다. MoSE는 그룹 1024개를 degree 4 random regular graph로 잇는 flow 수준 모델이고 flow마다 최단 경로 하나를 쓰며 transport가 없다. ACOS는 GPU 16–64개 수준의 splittable random expander를 ASTRA-sim analytical 백엔드로 쟀다. ACOS는 스위치 없는 direct-connect다. MoSE의 노드는 랙이나 GPU 섬 같은 그룹이고 OCS로 잇는다. RNG의 ToR 수준과 가장 가깝다 (README 리뷰에서 정정) | related-work 1.1, 2.1(R2, R4), 3 |
| B10. ASTRA-sim 각 백엔드의 임의 토폴로지·커스텀 라우팅 지원 범위 | 해소 | 임의 그래프와 Spraypoint를 함께 받는 백엔드는 없다. analytical은 Ring, FullyConnected, Switch만 받는다. ns-3는 임의 그래프를 받지만 BFS 최단 경로 next hop을 쓰고 ingress 포트를 next-hop 함수에 넘기지 않는다. htsim 프런트엔드는 fat-tree만 받는다 | related-work 4.2 |
| B11. 발표 영상의 슬라이드 | 해소 | NANOG 98 영상을 받아 장애 슬라이드와 주요 슬라이드를 캡처했다(로컬 `sources/talk/slides/`, 미배포. 영상 https://www.youtube.com/watch?v=AVKZmklWsAQ). 논문에 없는 발표 내용은 talk-and-press 3절 표에 있다 | talk-and-press 1, 2, 3 |
| B12. UEC 계열 packet spray transport의 공개 시뮬레이터 현황 | 해소 | uet-htsim에 oblivious, bitmap, REPS, mixed spray와 RoCE·DCQCN·PFC가 있고 스위치 next-hop 함수가 ingress 포트를 받는다. related-work는 Phase 3 시뮬레이터로 uet-htsim에 새 GraphSwitch를 쓰는 안을 권한다 [추론]. 결정은 운영자 몫이다 | related-work 4.3–4.5 |

## 3. Phase 0에서 새로 나온 항목

| 항목 | 상태 | 결과 한 줄 | 근거 |
|---|---|---|---|
| N1. Figure 13 RNG의 p, h와 f 격자 | 미확인 | 논문에 없다. n=960, d=64, h=2에서 worst-case 3:1을 맞추려면 p ≥ 14이고, f=1 matchings 값 2.94와 맞는다 [추론, 스크래치 계산]. f 격자는 약 0.05 간격으로 보인다 [추론] | paper-unknowns 4.2, 10, 11절 6 |
| N2. Figure 13 fat-tree의 pod 크기 | 미확인 | 논문에 없다. f=1 값 2.92–2.93에서 pod당 ToR 약 24–30개로 추정했고 근거는 약하다 [추론]. Phase 1에서 변수로 둔다 | paper-unknowns 4.2 |
| N3. 저-f matchings 격차의 원인 | 미확인 | f=0.05–0.2에서 RNG r ≈ 1.42–1.51, fat-tree 1.0이다. min cut 한계 1.09보다 훨씬 나쁘다. 논문은 크기도 원인도 쓰지 않는다 | paper-crosscheck 6절, paper-unknowns 4.3, 11절 5 |
| N4. Figure 14의 계산 절차 | 일부 해소 | Model 7.3과 스위치 수 산술(h=2 고정, ECMP 메모리 무시, regime 제약 미적용)로 30개 막대가 0.1%p 안에서 맞는다. 논문이 이 절차를 밝히지는 않는다 [추론, 스크래치 계산] | paper-unknowns 5.2 |
| N5. 1:1 운용점에서 Model 7.3의 정확도 | 미확인 | 1:1 운용점(예: d=96, n=4096, p ≥ 약 43)은 Figure 11의 LP 검증 범위(n ≤ 4000, p ≤ 32) 밖이다. 논문에 근거가 없다 | paper-unknowns 5.2, 11절 3 |
| N6. Figure 15–18의 세부 설정 | 미확인 | d, 방당 ShuffleBox 수 C, 시드 수, Figure 16의 r 계산 방법(LP 또는 모델), p, h, 행렬 수가 논문에 없다 | paper-unknowns 6.1 |
| N7. Figure 7, 11, 12의 시뮬레이션 설정 | 미확인 | 그래프 종류(랜덤 정규 또는 ShuffleBox 구성), 인스턴스 수, 표본 쌍 수, k-shortest 알고리즘, min cut 방향성이 논문에 없다. 기본값은 랜덤 d-정규 그래프, Yen, 방향 arc 최대 흐름이다 [추론] | paper-unknowns 8 |
| N8. Frieze–Melsted 원식(부록 F.2 오타의 바른 형태) | 미조사 | 부록 방정식은 해가 없는 오타다. 원식을 Frieze–Melsted Theorem 3에서 확인하지 않았다. 논문의 수치 0.838, 0.979를 쓴다 | paper-crosscheck E2 |
| N9. Figure 11 n 패널 모델 곡선이 §7.3 식과 어긋나는 원인 | 미확인 | n=500에서 +0.14, n=4000에서 −0.08 어긋난다. d, p, h 패널은 ±0.03 안이다. 원인은 논문에 없다 | paper-crosscheck E8, paper-unknowns 10 |
| N10. ShuffleBox 경로의 커넥터를 세는 규칙 | 미확인 | "7개 초과 경로 비활성화"만 있고 세는 규칙은 논문에 없다 | paper-crosscheck 3절 |
| N11. 라우터와 ShuffleBox의 연결이 무작위인지 결정적인지 | 미확인 | §6이 같은 절에서 "randomly selected r-ports"와 "deterministic router-to-ShuffleBox connections"를 함께 쓴다. Phase 1은 무작위 배정을 따른다 [추론] | paper-crosscheck 3절, E9 |
| N12. §7.4 설계 절차에 넣을 ECMP 메모리 크기 값 | 미확인 | 논문의 수치는 "4–16K"와 "h·d^h ≈ 8K"뿐이다. 절차에 넣을 값은 없다 | paper-unknowns 3.3 |
| N13. 논문 "최대 30%"의 척도와 발표 "1/3", 블로그 "33%"의 관계 | 미확인 | 논문은 척도를 쓰지 않는다. Figure 13 판독의 최대 r 차이는 38–40%다. 블로그의 33% 계산 방법은 어느 자료에도 없다 | paper-crosscheck 2절, talk-and-press 4 |
| N14. 27%가 어떤 비용인지 | 미확인 | 발표에만 있고 장비, 광학 부품, 설치 중 무엇인지 말하지 않는다 | talk-and-press 4, 7 |
| N15. non-GPU 범위의 1차 출처 | 미확인 | InfoQ만 쓰고 근거 출처가 없다. 블로그, Network World, 발표, Amazon News 영상, 논문에는 없다 | talk-and-press 4, 7 |
| N16. 더블린 패브릭이 실험용이었는지 프로덕션 트래픽을 실었는지 | 미확인 | 발표는 실험용이고 철거했다고 말한다. 블로그는 2024년 말 프로덕션 트래픽을 실었다고 쓴다. 논문은 장소 없이 에뮬레이션 패브릭 2개가 프로덕션 워크로드를 나른다고 쓴다. InfoQ는 배치 세 곳이라고 쓴다 | talk-and-press 5, paper-crosscheck C8 |
| N17. 라우터 장애 실험 | 미확인 | 블로그의 "1% of routers, roughly 1% capacity loss"에 대응하는 그래프가 발표, 논문, 기사 어디에도 없다. 발표 슬라이드는 링크 장애다 | talk-and-press 6 |
| N18. Q&A에서 말한 경로 길이와 응용 성능 그래프 | 미확인 | 발표자가 길이 차이가 응용 성능에 영향이 없음을 그래프로 보였다고 말하지만(28:41–29:15) 영상에 슬라이드가 나오지 않는다. 논문 Figure 9–10일 수 있다 [추론] | talk-and-press 3, 7 |
| N19. 발표 날짜(일)와 슬라이드 PDF 공개 여부 | 미확인 | nanog.org 일정 페이지가 자동 요청을 402와 403으로 막았다 | talk-and-press 1, 7 |
| N20. arXiv 초록 페이지와 저자 페이지의 코드 공개 | 미조사 | 열어 보지 않았다 | paper-unknowns 0, 7 |
| N21. InfoQ가 인용한 Reddit 토론 원문 | 미조사 | 열어 보지 않았다 | talk-and-press 7 |
| N22. James Hamilton의 Perspectives 글과 Fierce Network 기사 | 미조사 | 검색 결과에만 보였고 열지 않았다 | talk-and-press 7 |
| N23. 같은 내용의 다른 학회 발표 | 미조사 | 찾아보지 않았다 | talk-and-press 7 |
| N24. TopoOpt expander 비교군의 라우팅 규칙과 결과를 낸 시뮬레이터 | 미확인 | 본문에서 라우팅 규칙을 찾지 못했다. 결과가 flow 수준 FlexNet과 htsim 기반 FlexNetPacket 중 어디서 나왔는지 확인하지 못했다 | related-work 1.1, 2.1(R1) |
| N25. ACOS의 multi-hop 라우팅 규칙과 확장 analytical 백엔드의 코드 공개 | 미확인 | 경로 규칙은 명시되지 않았다. ASTRA-sim analytical 확장 코드의 공개 여부를 확인하지 못했다 | related-work 2.1(R2), 4.2 |
| N26. OMNeT++/INET의 데이터센터 ECMP·spray 모델 | 미확인 | 웹 검색으로는 fat-tree 전용 모델만 찾았다. 저장소는 받지 않았다 | related-work 4.4 |
| N27. netbench가 ToR 1000개 × 다수 GPU 규모를 감당하는지 | 미확인 | 확인하지 못했다. 2018년 이후 유지되지 않고 RoCE가 없어 권고에서 뺐다 | related-work 4.4, 4.5 |
| N28. Xpander(CoNEXT 2016) 본문 | 미조사 | Crossref 메타데이터만 확인했다 | related-work 1.3, 2.2(R6) |
| N29. Matryoshka(NSDI 2026) 본문 | 미조사 | 검색 요약만 봤다 | related-work 1.3 |
| N30. RNG arXiv v2(2026-05-07)의 제목 | 미조사 | v1 제목 "Expanding into Reality: Random Graphs for Datacenter Networks"는 확인했고 v2는 보지 않았다 | related-work 3 |
| N31. 관련 연구 서지의 남은 부분 | 미확인 | R8의 학회 게재는 찾지 못했다. R12의 IPDPS 2022 게재는 검색 요약으로만 봤다. R15 본문은 ACM 페이지가 403이었다. R17 UEC 1.0 사양은 2차 자료와 개요 논문 초록만 봤다 | related-work 1.3, 2.2–2.3 |
| N32. ACM DL·IEEE Xplore 본문 검색, Google Scholar | 미조사 | 찾아보지 않았다 | related-work 1.3 |
| N33. SC·IPDPS·HPCA·ISCA 프로시딩 전수 | 미조사 | HPC 쪽은 SpectralFly 한 편만 확인했다 | related-work 1.3 |
| N34. MLSys, NSDI 2025, SIGCOMM 2025 프로그램 페이지 직접 열람 | 미조사 | 웹 검색으로만 훑었다 | related-work 1.3 |
| N35. 중국어권 학회와 특허 | 미조사 | 찾아보지 않았다 | related-work 1.3 |
| N36. AWS가 GPU 클러스터에 RNG를 검토했는지 | 미조사 | 2차 보도 요약만 봤다. InfoQ는 GPU 클러스터에 UltraServer 구조를 유지한다고 쓴다 [기사]. N15와 연결된다 | related-work 1.3 |
| N37. ASTRA-sim이 고정한 csg-htsim 커밋 67cbbbb | 미조사 | 읽지 않았다. 읽은 것은 Broadcom/csg-htsim 841d9e7이다 | related-work 4.6 |

## 4. Spraypoint 구현 선택지 S1–S6

논문만으로 정해지지 않는 곳이다. paper-unknowns 1.3절은 Phase 1이 기본 해석을 쓰고 다른 해석과의 차이를 한 번 재기를 제안한다. 기본값은 모두 [추론]이다.

- **S1. 서로 다른 WP_{l−1} 노드가 같은 후보를 고를 수 있는가.** 해석은 (a) 순차·비중복, (b) 독립 선택 뒤 합집합이다. 기본값은 (a)다. 증명이 |WP_{i+1}| = p|WP_i|를 쓰고 Figure 3 예도 겹침이 없다 [논문 부록 E.1.1 p.20, Figure 3 p.4].
- **S2. ℓ > 1에서 IR의 next hop 후보.** 해석은 (a) WP_ℓ의 이웃만 [§5 규칙 3, p.4], (b) t와 Nbr(t)를 뺀 모든 waypoint 이웃 [Definition F.1, p.22]이다. 기본값은 (a)다. ℓ=1이면 둘이 같다.
- **S3. IR 이웃이 없는 OR 노드.** 해석은 (a) IR 이웃 중 h개 [Definition F.1, p.22], (b) IR까지 최단 경로 위의 이웃 [§5 규칙 4, p.4]이다. 기본값은 (a)를 쓰고 IR 이웃이 없을 때만 (b)로 넘어가는 것이다. S 규모에서 (b)가 실제로 쓰이는 횟수를 센다.
- **S4. 해시 키와 시드.** 논문은 "공유 키의 결정적 해시"라고만 쓴다 [p.5]. 기본값은 waypoint를 hash(K, t, v, w), next hop을 hash(K, t, u, w)로 고르고 K를 실험 설정의 seed로 두는 것이다.
- **S5. h개 선택의 복원 여부.** 구현은 서로 다른 이웃 h개(ECMP 그룹)이고, 모델(Definition F.5)은 분석을 위해 복원 추출을 쓴다 [p.23]. 기본값은 비복원이다.
- **S6. 비정규 그래프의 d.** ℓ 식은 d 하나를 가정하고, 논문은 차수가 다른 라우터를 지원한다고만 쓴다 [각주 3, p.3]. 기본값은 증설 중 그래프(Phase 2)에서 평균 차수를 쓰는 것이다.

paper-unknowns 0절 요약표는 "구현 선택지 5개가 남는다"고 쓰지만 같은 파일 1.3절 표에는 S1–S6 여섯 개가 있다. 여기서는 표를 따랐다.
