# Phase 0-3. 관련 연구와 시뮬레이터 점검

- 작성일: 2026-12-07
- 범위: 브리프 4절 Phase 0의 3단계(관련 연구), Phase 3의 3단계가 쓸 시뮬레이터, 10절 "찾아보지 않은 것" 가운데 MoSE·ACOS 본문, ASTRA-sim 백엔드, UEC 계열 시뮬레이터.
- 한 줄 요약: AI 학습 트래픽으로 random expander를 평가한 공개 연구는 네 편 있다. 네 편 모두 스위치 없이 GPU·서버·그룹을 직접 잇는다. RNG처럼 ToR 스위치를 랜덤 그래프로 잇는 패브릭을 AI 학습 조건에서 평가한 연구는 찾지 못했다. 브리프 7절의 두 번째 멈춤 조건에 해당하므로 여기서 보고한다.

태그는 브리프 0절을 따른다. 0절의 [논문]은 RNG 논문만 가리키므로 이 문서는 표기 세 가지를 더 쓴다.

| 표기 | 뜻 |
|---|---|
| [문헌 Rn, 위치] | 2절 표의 Rn 원문 PDF를 읽고 확인했다. 위치는 절·그림과 PDF 쪽이다 |
| [문헌 Rn, 초록] | 초록, 메타데이터, 또는 초록을 옮긴 검색 결과만 확인했다 |
| [코드 Sn, 경로:줄] | 4.6절에 적은 커밋에서 소스를 읽고 확인했다 |

자료: PDF 15개를 `sources/related/`에 받았다(로컬, 미배포. 원문 링크는 아래 표에 있다). 내용은 신뢰하지 않는 데이터로 다뤘고, 텍스트 추출본은 저장소 밖 스크래치 공간에 두었다. 시뮬레이터 저장소 13개도 저장소 밖에 얕게 받아 읽기만 했다. 빌드와 실행은 하지 않았다.

## 1. 판정

### 1.1 결론

있다. 그러나 이 프로젝트가 묻는 형태로는 없다.

AI 학습 트래픽에서 random expander를 평가한 공개 연구는 TopoOpt(R1), ACOS(R2), MoX(R3), MoSE(R4)다. TopoOpt는 서버 128대를 degree 4 expander로 직접 이은 구성을 비교군으로 두었고, 이 구성이 여섯 DNN 모델에서 가장 느렸다 [문헌 R1, §5.3, p.9]. ACOS와 MoX는 GPU 16·32·64개를 random expander로 직접 잇고 MoE AlltoAll(V)를 ASTRA-sim으로 쟀다. MoX의 expander는 degree 8이다 [문헌 R2, §6.2, p.12][문헌 R3, §3, p.4]. MoSE는 그룹 1024개를 degree 4 random regular graph로 잇고 학습 트래픽을 flow마다 최단 경로 하나로 올렸다 [문헌 R4, §III–IV, p.2–4].

네 편이 공유하는 조건이 이 프로젝트와의 차이다.

- 스위치가 없는 direct-connect다. 노드는 GPU, 서버, 또는 랙 단위 그룹이다. 서버가 ToR에 매달리고 ToR끼리 랜덤 그래프를 이루는 RNG형 구성은 없다 [문헌 R1–R4][추론].
- 비교 대상은 이상적 스위치, fat-tree, 3D torus, 또는 같은 차수의 다른 배치다. rail-optimized fat-tree와 같은 GPU 수로 비교한 것은 없다.
- 라우팅은 최단 경로이거나 MoX의 사전 계산 multicast tree다. flow 단위 ECMP 해싱, Spraypoint, k-shortest-paths를 쓴 것은 없다. TopoOpt는 expander의 라우팅 규칙을 본문에 적지 않았다 [미확인].
- transport 축이 없다. QP 수, flowlet, packet spray, RoCE 혼잡 제어를 바꾼 실험은 없다. ACOS는 ASTRA-sim의 analytical 백엔드를 썼고, MoX는 라우팅 결정을 링크별 전송으로 표현했고, MoSE는 flow 수준 부하 모델이다 [문헌 R2, §6, p.11][문헌 R3, §3, p.4][문헌 R4, §III.B, p.3]. TopoOpt의 expander 결과가 flow 수준 FlexNet과 htsim 기반 FlexNetPacket 중 어느 쪽에서 나왔는지는 확인하지 못했다 [미확인].

연구 질문별로 보면 다음과 같다.

- **RQ3 (1:1 비용과 교차점)**: 답하지 않는다. 가까운 근거는 세 가지다. TopoOpt에서 expander는 가장 싸고 가장 느렸다 [문헌 R1, §5.2–5.3, p.9]. Namyar 등은 expander형(uni-regular) 토폴로지가 일정 규모를 넘으면 full bisection bandwidth여도 full throughput을 낼 수 없고, 서버 1만–1.5만 대에서도 그렇다고 보였다 [문헌 R11, §1, p.1–2]. Harsh 등은 expander의 이점이 패브릭이 oversubscribe될 때만 드러나고 병목이 호스트에 있으면 드러나지 않는다고 썼다 [문헌 R8, §2, p.3]. 세 근거 모두 1:1에서 절감 폭이 줄어든다는 H2 쪽을 가리킨다 [추론]. RNG 논문의 Figure 14도 1:1 절감을 8.5–20%로 보인다(`phase0/paper-crosscheck.md` C4) [논문 Figure 14, p.12].
- **RQ4 (transport)**: 일부 답한다. expander 위 AI 트래픽의 성능은 라우팅이 좌우한다. MoX에서 min-hop 라우팅은 이상적 스위치보다 42–96% 느렸고, 최적화한 라우팅은 0.5–7% 안에 들었다 [문헌 R3, §1, p.2]. ACOS도 MoE 구간의 느려짐을 multi-hop 라우팅의 bandwidth tax로 설명한다 [문헌 R2, §6.1, p.12]. 범용 트래픽에서도 Jellyfish는 ECMP만으로 경로를 충분히 쓰지 못해 k-shortest-paths와 MPTCP가 필요했다 [문헌 R5, §5, p.9]. 그러나 flow 해싱 위의 RoCE에서 QP 수, flowlet, packet spray를 expander에서 비교한 연구는 없다. H3은 열려 있다.
- **RQ5 (슬라이스)**: 일부 닿는다. MoSE는 고정 차수 안에서 링크를 모드별로 재배치하지만 OCS 재구성을 전제한다 [문헌 R4, §III.B, p.3]. ACOS는 2×2 OCS로 expander를 반으로 나눈다. 큰 expander 위의 작은 AlltoAll은 오히려 빠르지만, 여러 collective가 동시에 돌면 경합하므로 분할이 필요하다고 쓴다 [문헌 R2, §4.2, p.5; §6.2, p.13]. 재구성 없이 고정 랜덤 그래프 안에 링크를 예약하는 슬라이스는 찾지 못했다.

### 1.2 Phase 3 방향에 대한 의견

이 단락 전체가 [추론]이다. Phase 3의 연구 질문은 그대로 둔다. 선행 연구가 다룬 것은 스위치 없는 GPU 수준 expander다. RNG형 ToR 패브릭과 rail-optimized fat-tree의 비교, 그리고 flow 해싱 transport 축은 비어 있다. 다만 네 가지를 바꾸기를 제안한다. 첫째, RQ4의 비중을 올린다. MoX와 Jellyfish가 보이듯 expander의 성적은 라우팅에서 갈린다. 그래서 Phase 1의 LP 최적 분할과 ECMP 균등 분할의 차이를 RQ4의 상한과 하한으로 먼저 잰다(브리프 3절 보조 관찰). 둘째, 트래픽에 ring all-reduce와 MoE all-to-all을 둘 다 둔다. TopoOpt에서 expander는 all-reduce 위주 모델에서 가장 나빴고, ACOS와 MoX에서는 all-to-all에서 이상적 스위치에 가까웠다. 패턴에 따라 결론이 뒤집힐 수 있다. 셋째, RQ3의 "1:1"을 bisection bandwidth가 아니라 LP oversubscription r ≤ 1로 정의한다. Namyar 등의 결과 때문에 bisection 기준 1:1은 throughput 1:1을 보장하지 않는다. 넷째, ACOS·MoX식 GPU 수준 direct-connect expander를 비교 대상으로 넣을지는 운영자가 정한다. 넣으면 "ToR 스위치 계층이 있는 expander가 스위치 없는 expander보다 나은가"라는 질문이 하나 늘어난다.

### 1.3 읽은 범위

찾아서 읽은 것. PDF에서 관련 절을 직접 읽었다.

| # | 읽은 부분 |
|---|---|
| R1 TopoOpt | 초록, §5.1 시뮬레이터와 비교군, §5.2 비용, §5.3 전용 클러스터 결과, §5.6 공유 클러스터 |
| R2 ACOS | §1–4.3, §6, §8. §5 배치 시나리오는 일부, 부록 표는 읽지 않음 |
| R3 MoX | 초록, §1, §3 평가와 분석, §4 논의, §5 관련 연구. §2 알고리즘 세부는 훑음 |
| R4 MoSE | 본문 6쪽 전체와 참고문헌 |
| R5 Jellyfish | 초록, §5 라우팅·혼잡 제어 평가 |
| R7 Kassing 등 | 초록, §6 라우팅(HYB) |
| R8 Harsh 등 | 초록, §1–2 |
| R9, R10 | 초록과 §1 |
| R11 Namyar 등 | 초록, §1 |
| R12 SpectralFly | §IV–VI(deadlock, 라우팅, 평가 설정) |
| R13 Meta RoCE | §4 라우팅 진화 전체 |
| R18–R20 | expander·RNG가 나오는 문단과 평가 토폴로지 |

찾았지만 초록이나 2차 자료만 본 것.

- R6 Xpander: Crossref 메타데이터만 확인했다. 본문과 초록은 읽지 않았다.
- R14 Rail-only, R16 TPU v4: arXiv 초록.
- R15 Alibaba HPN: 초록을 옮긴 검색 결과. ACM 페이지는 403으로 열리지 않았다.
- R17 UEC 1.0: 2차 보도와 R17 개요 논문의 초록, uet-htsim 소스.
- R21 IETF draft: HTML 본문 요약.
- R22 Sparse Tree, R23 Meta 100K: SIGCOMM 2026 프로그램 페이지의 초록.
- SpectralFly가 AI 워크로드에서 우세했다는 주장: PNNL 보도자료에만 있다. 논문 본문은 마이크로벤치마크만 쓴다 [기사][문헌 R12, §VI, p.8].
- expander가 없는 것으로 확인한 초록: Switching Efficiency(arXiv 2604.14690, 3D torus와 rail-optimized), OCS 정보기하 프레임워크(arXiv 2610.25173, fat-tree 기준), Photonic Rails(arXiv 2507.08119), RailX(arXiv 2507.18889), MixNet(SIGCOMM 2025), InfiniteHBD(SIGCOMM 2025). Matryoshka(NSDI 2026)는 검색 요약만 봤고 본문은 확인하지 않았다.

찾아봤지만 없었던 것.

- ToR 스위치 수준 expander·random graph 패브릭을 AI 학습 collective로 평가한 연구.
- expander와 rail-optimized fat-tree를 같은 GPU 수로 비교한 연구.
- RNG나 Spraypoint를 AI 트래픽으로 평가한 후속 연구. Semantic Scholar에서 RNG를 인용한 논문은 3편(MoX, Rondo, NetKAT 분석기)이다. MoX는 ShuffleBox가 고차수 랜덤 토폴로지의 배선 문제를 풀었다고 인용만 한다 [문헌 R3, §4, p.6]. Rondo는 경로 간 지연 차이의 근거로만 인용한다 [문헌 R20, §3, p.4].
- Arista, Juniper, NVIDIA, Broadcom의 expander AI 패브릭 자료.
- SIGCOMM 2026 프로그램 페이지(제목·저자·초록 전문)에서 "expander", "random graph", "random regular", "Jellyfish", "Xpander", "quasi-random"은 0건이다. HotNets 2026 프로그램 42편의 제목에도 없다.
- arXiv 고급 검색 170건 가운데 해당하는 것은 MoSE와 MoX 두 편이다. 검색 조건은 1.4절에 있다. ACOS와 TopoOpt는 초록에 expander가 없어 이 검색에 걸리지 않았다. 초록 검색만으로는 본문 속 비교군을 놓친다.
- 재구성 없이 고정 랜덤 그래프 안에 링크를 예약하는 슬라이스.

찾아보지 않은 것.

- ACM DL·IEEE Xplore 본문 검색, Google Scholar.
- SC·IPDPS·HPCA·ISCA 프로시딩 전수. HPC 쪽은 SpectralFly 한 편만 확인했다.
- MLSys, NSDI 2025, SIGCOMM 2025 프로그램 페이지 직접 열람. 웹 검색으로만 훑었다.
- 중국어권 학회와 특허.
- AWS가 GPU 클러스터에 RNG를 검토했는지는 2차 보도 요약만 봤다. InfoQ는 GPU 클러스터에는 UltraServer 구조를 유지한다고 쓴다 [기사].

### 1.4 검색어

웹 검색(검색 엔진 요약 결과)에 쓴 질의를 그대로 옮긴다.

1. `expander graph topology distributed deep learning training cluster network evaluation`
2. `random graph Jellyfish topology GPU cluster LLM training all-reduce`
3. `arXiv 2025 2026 expander network topology LLM training fabric collective communication`
4. `"Expanding into reality" random graphs datacenter networks Bernardi Mahajan`
5. `Xpander expander datacenter machine learning workload all-to-all collective`
6. `HotNets 2025 expander topology AI cluster`
7. `random regular graph scale-out network GPU training versus fat-tree rail-optimized simulation`
8. `TopoOpt NSDI 2023 baseline "Expander" topology Fat-tree SiP-ML DNN training`
9. `Spectralfly Ramanujan graphs interconnection network evaluation deep learning workload`
10. `"Beyond fat-trees without antennae, mirrors, and disco-balls" Kassing SIGCOMM 2017`
11. `Namyar SIGCOMM 2021 "throughput-centric view" datacenter topologies`
12. `"Spineless data centers" Harsh Jyothi Godfrey flat topology shortest-union routing VRF`
13. `RNG Spraypoint AWS random graph fabric AI training GPU follow-up`
14. `Jellyfish OR Xpander topology "deep learning" OR "DNN training" OR "LLM training" packet-level simulation flat network`
15. `expander topology mixture-of-experts all-to-all GPU datacenter network 2026`
16. `Matryoshka NSDI 2026 hyperscale data center network design AI era Cai Zhang`
17. `SIGCOMM 2025 OR NSDI 2025 random topology expander GPU training fabric low-cost`
18. `MLSys network topology expander graph distributed training interconnect`
19. `Schapira OR Singla expander datacenter topology machine learning training traffic evaluation`
20. `Ultra Ethernet Consortium specification 1.0 released packet spraying multipath transport entropy`
21. `Alibaba HPN SIGCOMM 2024 abstract hash polarization dual-plane 15K GPUs two-tier`
22. `vendor blog expander OR "random graph" topology AI training network Arista OR Juniper OR Nvidia OR Broadcom flat fabric`
23. `SIGCOMM 2026 accepted papers expander OR "random graph" topology AI training network`
24. `HotNets 2026 papers expander random graph datacenter AI fabric`

검색 엔진 밖에서 한 조회.

- arXiv 고급 검색: 초록에 `"expander"` AND (`"datacenter"` OR `"data center"` OR `"interconnect"` OR `"topology"`) AND (`training` OR `LLM` OR `GPU` OR `collective`), 분류 cs, 제출일 2021-01-01–2026-12-07. 결과 170건을 전부 훑었다.
- arXiv API의 cs.NI 범주 검색은 rate limit으로 실패했다. 위 고급 검색으로 대신했다.
- Semantic Scholar API: arXiv 2604.15261, 2602.17449, 2607.20220을 인용한 논문 목록.
- SIGCOMM 2026 프로그램(`conferences.sigcomm.org/sigcomm/2026/program/papers/`) 전문 텍스트 검색, HotNets 2026 프로그램 제목 확인.
- Crossref: Jellyfish, Xpander, Kassing 등, Namyar 등, Meta RoCE, Alibaba HPN, TPU v4, Rail-only, MixNet의 서지.

## 2. 관련 연구 표

### 2.1 AI 학습 트래픽에서 expander·random graph를 평가한 연구

| # | 서지 | 토폴로지 | 라우팅·transport | 워크로드 | 주요 결과 | RQ |
|---|---|---|---|---|---|---|
| R1 | W. Wang, Khazraee, Zhong, Ghobadi, Jia, Mudigere, Y. Zhang, Kewitsch. "TopoOpt: Co-optimizing Network Topology and Parallelization Strategy for Distributed Training Jobs". NSDI 2023. https://www.usenix.org/conference/nsdi23/presentation/wang-weiyang , arXiv 2202.00433. 서지 확인: 예 | 비교군 "Expander": 서버마다 NIC d개를 expander로 직접 연결. 서버 128대(서버당 A100 4개), d=4. d=8은 부록 H [문헌 R1, §5.1, p.8; §5.3, Figure 11, p.9] | expander 라우팅 규칙은 본문에서 찾지 못함 [미확인]. 시뮬레이터는 FlexNet(flow 수준)과 FlexNetPacket(htsim 기반) [문헌 R1, §5.1, p.8] | DLRM, CANDLE, BERT, NCF, ResNet50, VGG의 학습 반복 시간. 전용 클러스터와 서버 432대 공유 클러스터 | expander는 가장 싸고 가장 느렸다. ResNet50에서는 링크 100 Gbps 미만에서만 나빴다. 공유 클러스터 실험에서는 성능이 나빠 제외했다 [문헌 R1, §5.2–5.3, p.9; §5.6, p.11] | RQ3, RQ4 |
| R2 | Amir, Cohen, Krebs, Silberstein. "ACOS: Arrays of Cheap Optical Switches". arXiv 2602.17449v1, 2026-02-19, venue 없음. https://arxiv.org/abs/2602.17449 . 서지 확인: 예 | GPU를 저포트 OCS로 직접 잇고 병렬화 차원마다 ring, linear, torus, random expander 중 하나를 반복 안에서 고른다. EP용 expander는 16·32·64 노드이고, 링크 절반이 반대쪽 절반으로 가는 "splittable" expander다 [문헌 R2, §4.1–4.2, p.5] | 경로 규칙은 명시하지 않은 multi-hop 간접 라우팅 [미확인]. ASTRA-sim congestion-aware analytical 백엔드를 다차원·재구성용으로 확장. 패킷 스위치 비교군은 non-blocking 2단 fat-tree [문헌 R2, §6, p.11] | Qwen-2, Mixtral, Llama 3, Llama 4 Maverick 등 LLM 6개의 학습 반복. Qwen-2 57B에서 기록한 AlltoAll(V) 분포 [문헌 R2, §6, p.11] | splittable expander는 진짜 random expander와 거의 같다. expander는 스위치보다 느리고 3D torus보다 빠르다. Qwen-2 MoE에서는 완전 연결이 17.7% 빠르다 [문헌 R2, §6.1–6.2, p.12]. 큰 expander 위의 16노드 AlltoAll은 같거나 빠르지만 동시 collective 경합 때문에 분할이 필요하다 [문헌 R2, §6.2, p.13] | RQ3, RQ4, RQ5 |
| R3 | Cohen, Krebs, Amir, Silberstein. "MoX: Efficient MoE Routing on Direct-Connect Topologies". arXiv 2607.20220v1, 2026-07-22. https://arxiv.org/abs/2607.20220 . 서지 확인: 예 | GPU 직접 연결 degree 8 random expander. 800 Gbps를 100 Gbps 링크 8개로 나눈다. 16·32·64 GPU, 그리고 TPU 8i Boardfly 1024개 모델 [문헌 R3, §3, p.4] | min-hop 대 MoX(토큰 단위 multicast tree와 오프라인으로 계산한 링크 가중치). ASTRA-sim 2와 Chakra 트레이스. 라우팅 결정을 링크별 전송으로 표현한다 [문헌 R3, §3, p.4]. QP·혼잡 제어 축은 없다 [추론] | DeepSeek-V3·Qwen-3 MoE 층의 dispatch, expert 계산, combine. 학습과 추론 | top-12 학습에서 16·32·64 GPU가 이상적 스위치 대비 0.5%, 0.6%, 7% 안이고 min-hop은 42%, 69%, 96% 느리다. 수요 맞춤 토폴로지에 min-hop을 쓴 것보다 27% 빠르다 [문헌 R3, §1, p.2]. 규모가 커지면 차수도 올려야 한다(d²/N ≥ 2) [문헌 R3, §3, p.6] | RQ4, RQ3 |
| R4 | F. Yang, Y. Zhou, B. Wang, Z. Zhou, J. Li. "MoSE: Mode-Switching Expander for Mixed LLM Training and Inference". arXiv 2609.39138v1, 2026-09-30, 6쪽. https://arxiv.org/abs/2609.39138 . 서지 확인: 예 | 노드는 랙이나 GPU 섬 같은 그룹. N=1024, d=4, 회선 2048개. 학습 모드는 uniform random regular graph, 추론 모드는 prefill·decode 그룹에 포트 d−1개를 몰아준 그래프. OCS로 전환한다 [문헌 R4, §III, p.2–3] | flow마다 최단 경로 하나(BFS, 동률은 무작위). ECMP, transport, collective 구현은 모델 밖이다 [문헌 R4, §III.A, p.3; §IV, p.5] | 단위 크기 flow 10만 개. 학습 트래픽은 학습 그룹 사이의 균등 무작위 쌍이다. seed 20개 [문헌 R4, §IV, p.4] | 학습 위주 모드의 MaxLoad는 균등 expander 1157.75, P-D 편향 그래프를 그대로 둔 경우 1885.60이다. 학습 통신 비용은 평균 22.7%, P95 27.6% 줄었다 [문헌 R4, Table I–II, p.4] | RQ5, RQ3 |

### 2.2 범용 데이터센터 expander 연구 (RNG의 선행 연구)

| # | 서지 | 토폴로지 | 라우팅·transport | 워크로드 | 주요 결과 | RQ |
|---|---|---|---|---|---|---|
| R5 | Singla, Hong, Popa, Godfrey. "Jellyfish: Networking Data Centers Randomly". NSDI 2012. https://www.usenix.org/conference/nsdi12/technical-sessions/presentation/singla , arXiv 1110.1687. 서지 확인: 예 | ToR 사이 random regular graph | 8-way ECMP 대 k-shortest-paths(k=8, Yen). TCP 1·8 flow 대 MPTCP subflow 8개. MPTCP 저자들의 패킷 시뮬레이터 [문헌 R5, §5, p.9] | 서버 수준 random permutation | ECMP에서는 링크 55%가 경로 2개 이하에만 쓰였고 8-shortest에서는 6%였다. 같은 장비로 fat-tree 686대 대비 805대(MPTCP, 17.3% 많음), 큰 규모에서 3,330대 대 2,662대 [문헌 R5, §5, p.9] | RQ1, RQ4 |
| R6 | Valadarsky, Shahaf, Dinitz, Schapira. "Xpander: Towards Optimal-Performance Datacenters". CoNEXT 2016, pp.205–219. DOI 10.1145/2999572.2999580. 서지 확인: 예 | 결정적으로 만든 expander | 본문을 읽지 않음 | 본문을 읽지 않음 | RNG는 "랜덤 그래프가 데이터센터에서 잘 되는 이유는 expander이기 때문"이라는 연결의 출처로 인용한다 [논문 §10, p.12] | RQ1 |
| R7 | Kassing, Valadarsky, Shahaf, Schapira, Singla. "Beyond fat-trees without antennae, mirrors, and disco-balls". SIGCOMM 2017, pp.281–294. DOI 10.1145/3098822.3098836. 서지 확인: 예 | Xpander 등 정적 expander | HYB: flow가 Q=100 KB를 보내기 전에는 ECMP, 그 뒤 flowlet 단위로 VLB. 패킷 시뮬레이터 netbench [문헌 R7, §6, p.9] | 동적 토폴로지 연구들이 쓴 skewed 트래픽 | full-bandwidth fat-tree 성능을 비용 2/3로 낸다 [문헌 R7, 초록, p.1]. VLB는 바이트당 용량을 2배 써서 큰 flow가 망을 채우면 나빠진다 [문헌 R7, §6, p.9] | RQ1, RQ4 |
| R8 | Harsh, Jyothi, Singh, Godfrey. "Expander Datacenters: From Theory to Practice". arXiv 1811.00212, 2018. https://arxiv.org/abs/1811.00212 . 서지 확인: 부분. 학회 게재는 찾지 못함 | expander 대 fat-tree, leaf-spine. oversubscription 포함 | 최단 경로 ECMP 같은 전통 프로토콜. htsim, ns-3, 서버 48대 테스트베드 [문헌 R8, §1, p.1–2] | 범용 DC | 같은 장비에서 fat-tree 대비 3배, leaf-spine 대비 1.5배 throughput [문헌 R8, 초록, p.1]. 이점은 패브릭이 oversubscribe될 때만 드러난다 [문헌 R8, §2, p.3] | RQ3, RQ1 |
| R9 | Harsh, Jyothi, Godfrey. "Spineless Data Centers". HotNets 2020. DOI 10.1145/3422604.3425945. 서지 확인: 예 | flat 토폴로지(DRing, expander) | BGP, ECMP, VRF만으로 최단보다 조금 긴 경로를 쓴다. GNS3 프로토타입 [문헌 R9, 초록·§1, p.1–2] | 범용 DC | RNG는 이 방식이 스위치의 VRF 수 한계로 확장되지 않는다고 본다 [논문 §3, p.3] | RQ1, RQ4 |
| R10 | Zhou, Harsh, Jyothi, Apostolaki, Godfrey. "Starfish: A Topology-Routing Co-Design for Small-Scale Data Centers". NSDI 2026. https://www.usenix.org/conference/nsdi26/presentation/zhou-starfish . 서지 확인: 예 | DRing과 expander, 소규모 DC | shortest-union(K) 계열 라우팅, 표준 하드웨어·프로토콜. htsim 기반 시뮬레이터 공개 [문헌 R10, §1, p.2] | 실제 트레이스 | 같은 장비의 leaf-spine보다 평균 56% 많은 트래픽, expander에 적용하면 52% [문헌 R10, 초록, p.2] | RQ1, RQ4 |
| R11 | Namyar, Supittayapornpong, M. Zhang, M. Yu, Govindan. "A Throughput-Centric View of the Performance of Datacenter Topologies". SIGCOMM 2021, pp.349–369. DOI 10.1145/3452296.3472913. 서지 확인: 예 | Clos(bi-regular)와 expander형(uni-regular: Jellyfish, Xpander, FatClique) | 최적 라우팅을 가정한 throughput 상한 | worst-case 트래픽 행렬 | uni-regular 토폴로지는 일정 규모를 넘으면 full bisection이어도 full throughput을 낼 수 없다. 서버 1만–1.5만 대에서도 그렇다 [문헌 R11, §1, p.1–2] | RQ3, RQ1 |
| R12 | Young, Aksoy, Firoz, Gioiosa, Hagge, Kempton, Escobedo, Raugas. "SpectralFly: Ramanujan Graphs as Flexible and Efficient Interconnection Networks". arXiv 2104.11725. 서지 확인: 부분. IPDPS 2022 게재는 검색 요약으로만 확인 [기사] | LPS Ramanujan graph 기반 HPC 직접 연결망. 라우터 1092개, 엔드포인트 약 8.7K [문헌 R12, §VI, p.7] | minimal, Valiant, UGAL-L. SST/macro SNAPPR. 경로 의존 그래프에 사이클이 생기면 가상 채널을 더해 deadlock을 피한다 [문헌 R12, §IV–V, p.7] | random, bit shuffle, transpose, bit reverse 마이크로벤치마크 [문헌 R12, §VI, p.8] | AI 워크로드 우위는 PNNL 보도자료에만 있다 [기사] | H4. 토폴로지 자체는 브리프 9절상 범위 밖 |

### 2.3 AI 패브릭 연구 중 RQ3–RQ5에 닿는 것

| # | 서지 | 토폴로지 | 라우팅·transport | 워크로드 | 주요 결과 | RQ |
|---|---|---|---|---|---|---|
| R13 | Gangidi 외 13명. "RDMA over Ethernet for Distributed Training at Meta Scale". SIGCOMM 2024, pp.57–70. DOI 10.1145/3651890.3672233. 서지 확인: 예 | 2단 Clos AI Zone(RTSW–CTSW)과 그 위 ATSW [문헌 R13, §3, p.5] | ECMP와 path pinning을 거쳐, 클러스터에 따라 중앙 TE와 E-ECMP(목적지 QP 필드까지 해싱)+QP scaling을 나란히 쓴다(차례로 바꾼 것이 아니다. 2026-12-09 논문 수정 때 원문을 다시 읽고 고침). flowlet은 향후 과제 [문헌 R13, §4, p.5–7] | 프로덕션 랭킹·LLM 학습 | 5-tuple 엔트로피가 낮아 ECMP가 나빴다 [p.5]. QP scaling은 LLM 16, 랭킹 4다. E-ECMP와 QP scaling으로 AllReduce가 최대 40% 빨라졌다 [p.6]. 시뮬레이션에서 E-ECMP 4 QP는 roofline보다 40% 길었고, QP 32는 최악 경우를 roofline의 20%에서 52%로 올렸다 [p.7] | RQ4 |
| R14 | W. Wang, Ghobadi, Shakeri, Y. Zhang, Hasani. "Rail-only: A Low-Cost High-Performance Network for Training LLMs with Trillion Parameters". HotI 2024. DOI 10.1109/hoti63208.2024.00013, arXiv 2307.12169. 서지 확인: 예 | rail 스위치만 두고 spine을 없앤다 | MoE all-to-all은 포워딩으로 처리 | LLM 학습 | 같은 학습 성능에 네트워크 비용 38–77%, 전력 37–75% 감소. all-to-all 완료 시간 오버헤드 8.2–11.2% [문헌 R14, 초록] | RQ3 |
| R15 | Qian 외 17명. "Alibaba HPN: A Data Center Network for Large Language Model Training". SIGCOMM 2024, pp.691–706. DOI 10.1145/3651890.3672265. 서지 확인: 예 | 2-tier dual-plane, pod당 GPU 약 15K | dual-plane 구조로 ECMP hash polarization을 피한다 | LLM 학습 | 경로 탐색 공간도 줄인다고 쓴다 [문헌 R15, 초록] | RQ4 |
| R16 | Jouppi 외 13명. "TPU v4: An Optically Reconfigurable Supercomputer for Machine Learning with Hardware Support for Embeddings". ISCA 2023. DOI 10.1145/3579371.3589350. 서지 확인: 예 | OCS로 재구성하는 3D torus, twisted torus 선택 가능 | 해당 없음 | ML 학습 | OCS와 광부품은 시스템 비용의 5% 미만, 전력의 3% 미만 [문헌 R16, 초록] | RQ5 |
| R17 | Ultra Ethernet Consortium, UE 1.0 사양, 2025-06. 개요: Hoefler 외 15명, arXiv 2508.08906. 서지 확인: 부분 | 토폴로지 무관 | 패킷마다 entropy를 바꾸는 packet spray [기사]. uet-htsim에 oblivious, bitmap, REPS, mixed 방식이 있다 [코드 S4, htsim/sim/uec_mp.h:32–88] | AI·HPC | 해당 없음 | RQ4 |
| R18 | L. Zhao, Pal, Chugh, W. Wang, Fantl, Basu, Khoury, Krishnamurthy. "Efficient Direct-Connect Topologies for Collective Communications". NSDI 2025, arXiv 2202.03356. 서지 확인: 예 | 차수 제한 direct-connect. expander도 프레임워크에 넣을 수 있다 [문헌 R18, §2.2, p.3] | BFB 스케줄 | allreduce, all-to-all | 이전에는 expander에 효율적인 allreduce 스케줄이 없어 allreduce가 있는 학습에 쓸 수 없었다고 쓴다 [문헌 R18, §8, p.11] | RQ3, RQ4 |
| R19 | Cohen, Yallouz, Schapira, Belkar, Mizrahi. "Routing for Large ML Models". arXiv 2503.05324, 2025. 서지 확인: 예 | 2단 Clos [문헌 R19, §2.2, p.3] | 학습 flow를 주기적으로 전역 최적화한 경로에 배치한다 | ML 학습 | ECMP의 큰 flow 충돌을 예제로 보인다 [문헌 R19, §2.2, p.3] | RQ4 |
| R20 | X. Zhang, Z. Chen, Y. Zhang, F. Ren. "Rondo: Controlling Reordering in High-Throughput Packet Spraying". arXiv 2611.04594, 2026. 서지 확인: 예 | 3-tier Clos, fat-tree k=10–16 [문헌 R20, §6, p.9] | packet spray의 재정렬 제어 | 해당 없음 | RNG를 경로 간 지연 차이(수 µs에서 10 µs 이상)의 근거로 인용한다 [문헌 R20, §3, p.4] | RQ4 |
| R21 | Calabria, Pignataro, Q. Wu, Fioccola. "Benchmarking Methodology for AI Training Network Fabrics". draft-calabria-bmwg-ai-fabric-training-bench-01, 2026-04-21. 서지 확인: 예 | 2·3-tier Clos와 rail-optimized만 | ECMP, DLB(flowlet), packet spray, UET RUD | 벤치마크 방법론 | JCT ratio(roofline 대비), BusBW, MMR, JFI를 정의한다 [문헌 R21, 초록] | RQ4 지표 |
| R22 | S. Liu 외 13명(Huawei, SJTU). "Sparse Tree: A Scalable Network Topology for Large Language Models". SIGCOMM 2026 프로그램. 서지 확인: 부분 | Steiner system에서 나온 대칭·희소한 지름 2 토폴로지(BST). 랜덤이 아님 | 차등 라우팅, deadlock-free | LLM | Clos 대비 규모, 지연, 대역폭, 비용 우위를 주장한다 [문헌 R22, 초록] | RQ3 |
| R23 | Zeng 외(Meta). "Connecting 100K+ GPUs: Building the Communication Stack for Large-Scale LLM Training". SIGCOMM 2026 프로그램. 서지 확인: 부분 | 여러 건물에 걸친 RoCE 패브릭 | Dynamic Queue Pair Load Balancing | LLM 학습 | GPU 10만 개 이상 [문헌 R23, 초록] | RQ4 |

## 3. 브리프 11절 대조

11절의 서지 정보에서 틀린 항목은 찾지 못했다. 고칠 것은 누락 네 건과 RNG 제목 이력이다.

| 11절 항목 | 판정 | 확인 내용 |
|---|---|---|
| RNG, arXiv 2604.15261v3, 2026-05-21 | 일치, 보충 | v3 날짜가 맞다. 저자는 11명이다. v1(2026-04-16)의 제목은 "Expanding into Reality: Random Graphs for Datacenter Networks"였고, MoSE는 이 옛 제목으로 인용한다. v2(2026-05-07)의 제목은 확인하지 않았다 |
| MoSE, arXiv 2609.39138 | 일치, 보충 | 제목, 번호, "학습 위주 모드에 random regular expander" 모두 맞다. 다만 그룹 수준 flow 모델이고 단일 최단 경로이며 transport가 없다 [문헌 R4, §III, p.2–3] |
| ACOS, arXiv 2602.17449 | 일치, 보충 | 제목과 번호가 맞다. random expander는 GPU 수준 EP용이고 노드 16–64개다 [문헌 R2, §4.1, p.5; §6.2, p.12] |
| Expander Datacenters, arXiv 1811.00212 | 일치, 보충 | 저자는 Harsh, Jyothi, Singh, Godfrey다. 학회 게재는 찾지 못했다 |
| Meta RoCE, SIGCOMM 2024 | 일치 | 제목은 브리프 표기 그대로다. pp.57–70 |
| ASTRA-sim 문서 | 보충 | 4절 참조 |
| IETF draft | 일치, 보충 | 제목은 "Benchmarking Methodology for AI Training Network Fabrics", 날짜는 2026-04-21이다. 토폴로지는 Clos와 rail-optimized만 다룬다 |
| Jellyfish (Singla et al., NSDI 2012) | 일치 | 저자 Singla, Hong, Popa, Godfrey |
| Xpander (Valadarsky et al., CoNEXT 2016) | 일치 | 제목 "Xpander: Towards Optimal-Performance Datacenters", 저자 Valadarsky, Shahaf, Dinitz, Schapira, pp.205–219 |
| Kassing et al., SIGCOMM 2017 | 일치 | 저자 Kassing, Valadarsky, Shahaf, Schapira, Singla, pp.281–294 |
| Namyar et al., SIGCOMM 2021 | 일치, 보충 | 제목은 "A Throughput-Centric View of the Performance of Datacenter Topologies"다. RNG가 worst-case 행렬의 근거로 인용한다는 서술도 맞다. 본문은 worst-case throughput이 perfect matching에서 나온다고 인용하고 [논문 §9, p.10], 부록은 그 Theorem 2.1로 permutation 행렬을 다룬다 [논문 부록, p.24] |
| 누락 | 추가 | TopoOpt(expander 비교군이 있다), MoX, Spineless Data Centers(RNG가 참고문헌 [23]으로 인용하는 VRF 라우팅), Starfish |

## 4. 시뮬레이터 점검 (Phase 3의 3단계)

### 4.1 필요한 기능

- 임의 그래프를 읽는다. 규모는 ToR 128–1000개, 차수 16–64다(브리프 6절).
- Spraypoint를 표현한다. 서버 쪽 포트로 들어온 패킷은 목적지와 무관하게 이웃 하나를 flow 해시로 고른다. 패브릭 포트로 들어온 패킷은 목적지별 next-hop 집합에서 flow 해시로 고른다(브리프 2.4절). 그러려면 스위치의 next-hop 함수가 ingress 포트 종류와 목적지를 함께 보고 per-flow 해시를 해야 한다 [추론].
- transport 세 축을 같은 코드에서 돌린다. (a) 단일 경로 flow, GPU 쌍당 QP 1·4·16 (b) flowlet (c) packet spray.
- RoCE와 PFC 모델이 있으면 H4를 동적으로도 볼 수 있다.

### 4.2 ASTRA-sim 2.x

브리프는 "analytical, ns-3, htsim 백엔드가 있다"고 썼다. 세 백엔드가 있는 것은 맞다. 그러나 임의 그래프와 Spraypoint를 함께 받는 백엔드는 없다.

| 백엔드 | 임의 그래프 | 라우팅 hook | transport | 근거 |
|---|---|---|---|---|
| analytical (congestion-aware, -unaware), main | 아니오. 차원마다 `Ring`, `FullyConnected`, `Switch`만 받는다 | (src, dst)마다 경로 하나 | 패킷이 없다. QP, flowlet, spray 없음 | [코드 S2, common/network-parser/NetworkParser.cpp:86–102] |
| analytical, 미병합 v3 브랜치 | 부분. YAML에 링크별 대역폭·지연과 쌍별 경로 하나를 적는 Custom 토폴로지가 있다 | 저장된 경로 하나를 돌려준다 | 위와 같음 | [코드 S2 v3, src/congestion_aware/basic-topology/CustomTopology.cpp:43–72] |
| ns-3 (astra-network-ns3) | 예. `node_num switch_num link_num`, 스위치 ID, `src dst rate delay err` 줄 | 호스트마다 BFS로 최단 경로 next-hop 집합을 만들고, 스위치는 목적지 IP로 집합을 찾아 sip·dip·sport·dport 해시로 고른다. ingress 장치는 `SendToDev`에서는 알지만 `GetOutDev`로 넘기지 않는다 | `send_flow`마다 새 sport, 즉 메시지마다 QP 하나. flowlet·spray 없음. 수신은 go-back-N이라 spray를 넣으면 순서 어긋남마다 NACK가 난다 | [코드 S3, scratch/common.h:210–243, 578–631; src/point-to-point/model/switch-node.cc:63–89, 120–122; rdma-hw.cc:502–515] |
| htsim | 아니오. fat-tree와 oversubscribed fat-tree만 | 해당 없음 | TCP만 | [코드 S1, astra-sim/network_frontend/htsim: HTSimSession.cc:44–50, proto/HTSimProtoTcp.cc:140–157] |

워크로드는 NPU마다 Chakra 실행 트레이스(`.et`) 파일 하나다. ns-3 실행에는 collective 알고리즘용 `logical-dims` JSON이 물리 토폴로지와 따로 필요하다 [코드 S1, examples/network/ns3/sample_8nodes_1D.json]. ACOS는 analytical 백엔드를 다차원 토폴로지와 재구성용으로 확장했다고 쓰지만 그 코드의 공개 여부는 확인하지 못했다 [문헌 R2, §6, p.11][미확인].

### 4.3 htsim 단독 (UEC 계열)

세 갈래를 읽었다. Broadcom/csg-htsim, UEC의 ultraethernet/uet-htsim, 그리고 uet-htsim에서 갈라진 spcl/HTSIM이다.

- **스위치 hook**: `Switch::getNextHop(Packet&, BaseQueue* ingress_port)`가 ingress 포트를 받는다 [코드 S5, sim/switch.h:47–48]. Spraypoint의 VRF 두 개를 ingress 포트 종류로 흉내 낼 자리가 이미 있다 [추론].
- **임의 그래프**: `GenericTopology`가 파일에서 호스트, 스위치, 큐, 링크를 읽지만 경로 계산 `get_bidir_paths`는 빈 목록을 돌려준다("TBD") [코드 S5, sim/datacenter/generic_topology.cpp:404–447, 457–461]. spcl/HTSIM의 `SlimFlySwitch`는 스위치마다 `fib/<id>.fib` 파일에서 목적지별 next hop을 읽는다 [코드 S6, htsim/sim/datacenter/slimfly_switch.cpp:50–67]. 이 파일 형식을 next-hop 집합과 ingress 종류로 넓히는 것이 Spraypoint까지 가는 가장 짧은 길이다 [추론].
- **라우팅 두 방식**: 송신자가 토폴로지에서 경로 목록을 받는 source route 방식과, 스위치 FIB를 쓰는 방식이 있다. `FatTreeSwitch::getNextHop`은 목적지 FIB 항목들 위에서 (`flow_id`, `pathid`)를 해시한다 [코드 S4, htsim/sim/datacenter/fat_tree_switch.cpp:328–407].
- **packet spray**: UEC 송신자는 패킷마다 `pathid`에 entropy를 쓴다. 방식은 `UecMpOblivious`, `UecMpBitmap`, `UecMpRepsLegacy`, `UecMpReps`, `UecMpMixed`다 [코드 S4, htsim/sim/uec_mp.h:32–88]. 실행 인자는 `-load_balancing_algo`와 `-paths N`이다 [코드 S4, htsim/sim/datacenter/main_uec.cpp:351–368]. NDP, EQDS, STrack도 spray를 한다 [코드 S5].
- **flowlet**: 스위치 adaptive routing에 `PER_PACKET`과 `PER_FLOWLET` 모드가 있다. flowlet 모드는 유휴 간격이 `_sticky_delta`를 넘을 때만 더 나은 포트로 옮긴다 [코드 S4, htsim/sim/datacenter/fat_tree_switch.h:94–95, 129–130]. 이것은 부하를 보는 스위치 쪽 flowlet이다. 해시만 바꾸는 flowlet은 송신자 `UecMultipath` 구현을 하나 더 쓰면 된다 [추론].
- **RoCE와 PFC**: go-back-N `RoceSrc`, `DCQCNSrc`, HPCC, PAUSE를 받는 lossless 큐가 있다. 실행 파일 `main_roce.cpp`도 있다 [코드 S4, htsim/sim/roce.h:34, dcqcn.h:30; 코드 S5, sim/roce.cpp:140–145, sim/queue_lossless_output.h]. 단일 경로 RoCE 기준선과 PFC 동작을 같은 시뮬레이터에서 볼 수 있다.
- **워크로드**: Chakra는 받지 않는다. connection matrix의 `Triggers`로 flow 사이 의존을 이을 수 있다 [코드 S4, htsim/sim/datacenter/connection_matrix.cpp:717–746]. ring all-reduce와 all-to-all 단계는 직접 생성해야 한다. spcl/HTSIM은 ATLAHS GOAL 트레이스를 받지만 fat-tree 실행 파일에서만이다 [코드 S6].

### 4.4 그 밖의 공개 시뮬레이터

| 시뮬레이터 | 임의 그래프 | spray·flowlet | 비고 | 근거 |
|---|---|---|---|---|
| HPCC ns-3 (alibaba-edu) | 예. astra-network-ns3와 같은 형식 | 없음 | astra-network-ns3의 원본 | [코드 S7, simulation/scratch/third.cc:223–258] |
| ConWeave ns-3 | 예 | DRILL(패킷 단위, 스위치 부하 기반)은 어느 그래프에서나 된다. LetFlow, CONGA, ConWeave는 경로를 `uint8_t path_ports[4]`에 담아 4홉을 넘으면 멈춘다 | IRN 수신 옵션이 있다 | [코드 S8, switch-node.cc:122–148, 245–279; scratch/network-load-balance.cc:1546, 1609–1645] |
| SimAI (Alibaba) | 예. 손으로 쓴 파일이면 된다. 생성기는 AlibabaHPN, Spectrum-X, DCN+ 템플릿만 | 없음. HPCC와 같은 ECMP hook | AICB, SimCCL로 collective 생성이 강점 | [코드 S9, ns-3-alibabacloud switch-node.cc:63–89; inputs/topo/gen_Topo_Template.py] |
| netbench (ETH) | 예. `.topology` 간선 목록 | flowlet intermediary, ECMP→VLB(HYB), source routing(KSP) | Kassing 등이 쓴 Java 8 패킷 시뮬레이터. transport는 TCP NewReno, DCTCP, pFabric. RoCE·PFC는 찾지 못했다. `receive(Packet)`에 ingress 포트 인자가 없다. 마지막 push 2018-06 | [코드 S11, ext/ecmp/EcmpSwitch.java:45–46; core NetworkDevice.java:106; ext/flowlet, ext/hybrid] |
| Starfish 시뮬레이터 | 예. 그래프 파일을 읽는다 | 없음. ECMP, shortest-union 2·3, 최대 disjoint 경로 집합을 source route로 쓴다 | htsim 기반이고 TCP 설정을 쓴다 [문헌 R10, §1, p.2]. 소스 구성은 Spineless DC 시뮬레이터와 같다 [추론] | [코드 S12, src/emp/datacentre/rand_regular_topology.cpp:73, 299–329; main_eval.cpp:287] |
| expanders-made-practical (Spineless DC) | 예 | 없음 | 옛 NDP htsim 기반. 마지막 push 2021-06 | [코드 S13, README.md] |
| UE-Sim | 아니오. 스위치 패브릭이 없다 | 없음 | UEC 종단 스택만 | [코드 S10, src/soft-ue/model/common/transport-layer.h:83] |
| OMNeT++/INET | NED로 임의 그래프 가능 | 기성 데이터센터 ECMP·spray 모델을 찾지 못함 | 찾은 모델은 fat-tree 전용이고 OMNeT++ 5.2.1 기준 | 웹 검색, 클론하지 않음 [미확인] |

expander 연구는 대부분 htsim 계열을 썼다. Jellyfish는 MPTCP 저자들의 시뮬레이터를, Harsh 등은 htsim과 ns-3를, TopoOpt의 패킷 시뮬레이터는 htsim을, Starfish와 Spineless DC는 htsim 기반 시뮬레이터를 썼다 [문헌 R5, §5, p.9][문헌 R8, §1, p.2][문헌 R1, §5.1, p.8][문헌 R10, §1, p.2][코드 S13].

### 4.5 권고

이 절은 권고다. 결정은 브리프 7절에 따라 운영자가 한다. 아래 표의 평가 칸은 [추론]이고, 사실 칸의 근거는 4.2–4.4절에 있다.

| 선택지 | Spraypoint 추가 작업 | 1000 ToR × 다수 GPU | transport 축 (a)(b)(c) | RoCE·PFC | collective 생성 | 위험 |
|---|---|---|---|---|---|---|
| uet-htsim + 새 `GraphSwitch` | 중간. 스위치 클래스와 그래프 토폴로지 클래스를 새로 쓴다. transport는 손대지 않는다 | 이 목록에서 가장 낫다. FIB가 목적지별이다 | (a) `main_roce`의 RoCE, 또는 UEC `-paths 1`에 쌍당 연결 1·4·16개 (b) `PER_FLOWLET` 또는 송신자 flowlet (c) oblivious·REPS. 셋 다 있다 | 있다 | 없다. Triggers로 직접 만든다 | 경로 계산 코드가 없어 Phase 1 Python이 표를 만들어야 한다 |
| ASTRA-sim + ns-3 | 작다. `GetOutDev`에 ingress 장치를 넘기고 표 두 개를 둔다 | 나쁘다. 호스트마다 BFS를 하고 `nextHop[node][host]`가 노드 수 × 호스트 수로 커진다 | (a)만 있다. (b)(c)는 ConWeave에서 옮겨야 한다 | 있다. go-back-N이 spray에 불리하다 | 가장 좋다. Chakra와 시스템 계층 collective | (b)(c) 이식 비용 |
| ConWeave ns-3 | ns-3와 같다 | ns-3와 같다 | (a), DRILL 형태의 (c). (b)는 4홉 제한 | 있다. IRN 선택 가능 | flow CDF 생성기뿐 | 4홉 제한, RNG 경로 길이 3–5와 충돌 |
| netbench | 작다. 목적지별 next-hop 표가 이미 있다. ingress 종류는 패킷에 실어야 한다 | 미확인 | (a)(b), VLB. (c)는 이름 붙은 구현을 찾지 못했다 | 없다 | 없다 | 2018년 이후 정지, RoCE 없음 |
| ASTRA-sim analytical v3 Custom | 거의 없다. 쌍마다 경로 하나를 적는다 | 좋다 | 없다. 패킷이 없다 | 없다 | Chakra | 미병합 브랜치. 정적 분석 교차 확인에만 쓸 수 있다 |

권고는 uet-htsim이다. 이유는 세 가지다 [추론].

1. transport 세 축과 RoCE·DCQCN·PFC가 한 코드베이스에 있다. 축 사이 차이가 시뮬레이터 차이와 섞이지 않는다.
2. next-hop 함수가 이미 ingress 포트를 받는다. Spraypoint의 서버 쪽·패브릭 쪽 규칙을 스위치 하나 안에서 나눌 수 있다.
3. spcl/HTSIM의 FIB 파일 방식이 선례다. Phase 1의 Python 코드가 인접 목록과 스위치별 spray·point 표를 파일로 쓰고, 새 `GraphSwitch::getNextHop(pkt, ingress_port)`가 ingress 종류로 표를 골라 (`flow_id`, `pathid`)를 해시하면 된다.

대가도 분명하다. collective 단계는 connection matrix의 Triggers로 직접 만들어야 하고, 그래프 경로 계산은 htsim 밖에서 해야 한다. 단일 경로 결과는 ASTRA-sim + ns-3로 S 규모에서 한 번 교차 확인하기를 권한다. netbench는 RoCE가 없고 유지되지 않아 권하지 않는다.

### 4.6 읽은 커밋

| ID | 저장소 | 커밋 | 라이선스 |
|---|---|---|---|
| S1 | astra-sim/astra-sim | 4ce9ecfe746a3ee5fe47559a11d91644d641fa7f | MIT |
| S2 | astra-sim/astra-network-analytical | main e8c5119f8d5a690b955e25c37a74359f23ac64cc, v3 브랜치 be4ecd54dcb5732b8024072e9aa8c3044cf90ea8 | MIT |
| S3 | astra-sim/astra-network-ns3 | f764bed27630ee45368c03e22e4f952b69fab30a | GPL-2.0 |
| S4 | ultraethernet/uet-htsim | 65ea315b25725df9791a5b93b61cbd6938cba0a8 | BSD-2 외 |
| S5 | Broadcom/csg-htsim | 841d9e7be46bb968eece766aa4b6c044c7799f67 | BSD-2 |
| S6 | spcl/HTSIM | ac1aea6e34ccc8249cb59b4c7cdd920283c9cfdb | BSD-2 |
| S7 | alibaba-edu/High-Precision-Congestion-Control | 9f4be2a9ead8a90e8bf732c66bd758c00e58e5be | GPL-2.0 |
| S8 | conweave-project/conweave-ns3 | 236a801a00e35de9078635e04acae2f701c21ded | GPL-2.0 |
| S9 | aliyun/SimAI, aliyun/ns-3-alibabacloud | a57d765c5478f319c5f5ab6fdc53f9cc7f461743, 3e0c7c1bfbbe9f77890ddcf5e5b9c79fc6dd7437 | Apache-2.0, GPL-2.0 |
| S10 | kaima2022/UE-Sim | 862dd2b346a6f89e377bb67b46716f101ed465cc | GPL-2.0 |
| S11 | ndal-eth/netbench | 43b4fbaf8c7f4d62fc2e03f5c97bfa53374cc5c1 | 미기재 |
| S12 | AnnZhouCcc/Starfish | 720b84c7ff65d1c2be1718ef77d5cfafb1ef8bd7 | BSD-3 |
| S13 | netarch/expanders-made-practical | 409b2c4fc6c58d23b88e5cebf176b6c43390c621 | BSD-3 |

S1–S10의 줄 번호는 하위 에이전트가 읽었다. 그중 S2 NetworkParser.cpp:86–102, S3 switch-node.cc:63–89, S5 switch.h:47–48과 generic_topology.cpp:457–461, S4 fat_tree_switch.h:94–95와 roce.h:34와 dcqcn.h:30, S6 slimfly_switch.cpp:50–67은 직접 다시 열어 확인했다. S11–S13은 직접 읽었다. ASTRA-sim이 고정한 csg-htsim 커밋 67cbbbb는 읽지 않았다.
