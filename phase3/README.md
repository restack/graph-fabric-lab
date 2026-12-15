# Phase 3 보고: AI 패브릭

- 작성일: 2026-12-08
- 범위: 운영자가 고른 두 묶음. 1:1 비용과 collective LP/ECMP(브리프 Phase 3의 1, 2번), transport 패킷 시뮬레이션(3번). deadlock 분석(4번, H4)과 슬라이스(5번, RQ5)는 미뤘다.
- 상태: 최초 범위(P3-U0–U4) 완료. 2026-12-16에 [P3-U13](notes/u13.md)으로 H4를 분석했다. 슬라이스(RQ5)는 남아 있다.

## 설정과 토폴로지

| 실험 | 내용 | 토폴로지 |
|---|---|---|
| [p3u0-designs](../docs/experiments/p3u0-designs.md) | GPU 1K·4K·16K, 64·128포트에서 1:1 설계와 스위치 수 | [rail-optimized fat-tree](../docs/topologies/rail-fat-tree.md), [random regular RNG](../docs/topologies/rng-random-regular.md) |
| [p3u1-ai-search](../docs/experiments/p3u1-ai-search.md), [p3u1-figure14-lp](../docs/experiments/p3u1-figure14-lp.md) | LP로 1:1인 가장 작은 RNG 탐색, 논문 §7.4 1:1 설계점의 LP 확인 | 같음, [3-tier fat-tree](../docs/topologies/fat-tree.md) |
| [p3u2-collectives](../docs/experiments/p3u2-collectives.md) | ring all-reduce, MoE all-to-all, parameter server의 LP·ECMP r, 잡 비율 f | 같음 |
| [p3u3-htsim-validation](../docs/experiments/p3u3-htsim-validation.md) | uet-htsim GraphSwitch가 라우팅과 정적 계산을 따르는지 | 작은 RNG(n=32, d=8)와 fat-tree |
| [p3u4-transport](../docs/experiments/p3u4-transport.md) | 단일 경로(QP 1/4/16), flowlet, packet spray(oblivious, REPS)의 collective 완료 시간 | GPU 1,024개. sparse: RNG 128 ToR d=24 대 3계층 fat-tree 160, dense: RNG 64 ToR d=48 대 2계층 fat-tree 48 |

GPU NIC이 스위치에 붙는 방식은 두 가지다. per_rack은 서버의 NIC 8개가 모두 같은 ToR에 붙고, rail은 NIC i가 rail i의 스위치에 붙는다. 같은 서버 안 트래픽(NVLink)은 패브릭 수요에서 뺀다. 1:1은 모든 스위치 순열 수요에서 LP r ≤ 1이다.

라우팅은 [Spraypoint](../docs/routing/spraypoint.md)와 [ECMP 최단 경로](../docs/routing/shortest-path.md)다.

## RQ3 답: 1:1 비용 (H2)

H2는 성립한다. LP로 1:1임을 확인한 가장 작은 RNG가 rail-optimized fat-tree보다 아끼는 스위치는 최대 27.5%다. 논문의 3:1 절감 45%보다 작다 [측정, P3-U1]. 판정 규칙은 실행 전에 기록했다. 다만 아래의 용량 하한(최대 약 41%)이 45%보다 낮으므로 H2는 처음부터 실패할 수 없는 형태였다. 의미 있는 숫자는 판정이 아니라 측정한 절감 폭(20.0–27.5%)과 2계층 규모에서의 손해다.

| 포트, GPU | fat-tree 스위치 | RNG per_rack | RNG rail |
|---|---|---|---|
| 64, 1K | 48 (2계층) | 55 (14.6% 더 씀) | 56 (16.7% 더 씀) |
| 64, 4K | 320 (3계층) | 256 (20.0% 절감) | 232 (27.5% 절감) |
| 64, 16K | 1,280 (3계층) | 1,024 (20.0%) | 1,016 (20.6%) |
| 128, 1K | 24 (2계층) | 46 (91.7% 더 씀) | 48 (100% 더 씀) |
| 128, 4K | 96 (2계층) | 103 (7.3% 더 씀) | 104 (8.3% 더 씀) |
| 128, 16K | 640 (3계층) | 484 (24.4%) | 464 (27.5%) |

- fat-tree가 3계층이 되는 규모에서만 RNG가 싸다. 링크는 16.3–23.3%, 포트는 19.5–28.0% 덜 쓴다. 2계층 규모에서는 스위치, 링크, 포트를 모두 더 쓴다 [측정].
- 단순 그래프 RNG가 1:1이 되려면 스위치 수가 n ≥ 3E/(P+1)이어야 한다. E는 GPU 수, P는 포트 수다. 그래서 절감은 3계층 fat-tree 대비 약 41%, 2계층 대비 약 1%를 넘을 수 없다 [추론, 계산].
- 이 1:1은 LP 최적 분할에서만 성립한다. 같은 설계의 ECMP r은 3.2–9.7이다 [측정].
- 논문 Figure 14의 1:1 설계점을 LP로 확인했다. 32포트 2,048 서버는 1:1이 맞다(20% 절감). 4,096 서버는 어떤 라우팅으로도 1:1이 아니어서 절감이 11.9–16.4%로 줄어든다. 8,192 서버는 h=4, p=8에서만 1:1이다. 논문의 p 선택(p=d)은 여기서 가장 나빠 r이 1.75까지 간다 [측정]. 128포트 131K 서버 이상은 LP 예산을 넘어 확인하지 못했다.
- 1:1 판정은 그래프 seed 3개 × 순열 2개로 했다. 최악의 경우를 보장하지 않는다. 쌍별 max-flow 검사가 더 강하다.

![1:1 RNG 대 rail fat-tree 스위치 수](figures/p3u1-switches.svg)

## H1: 잡 크기와 우열

LP 기준으로 H1은 126개 경우 중 19개에서 성립한다. 126개 중 18개는 a2a8(그룹이 서버 하나라 패브릭 트래픽이 없음)이라 성립할 수 없는 경우이고, 64포트 1K 설계는 탐색 실행에 쓴 설계다. 하지만 그 19개 모두 f=1에서 두 패브릭의 r이 1 이하다. 1:1 패브릭이라 완료 시간은 NIC가 정하고 차이가 없다 [측정, P3-U2]. ECMP 기준으로는 126개 모두에서 기각된다. 단일 작업에서 RNG의 seed 평균 ECMP r은 1,038점 중 134점(12.9%)에서 1을 넘는다. 스위치 간 수요가 있는 경우로 한정하면 RNG 134/788(17.0%), 중복을 뺀 fat-tree 0/314다. RNG 개별 실행의 ECMP/LP 비율은 1.6–6.2배다 [측정].

- **작은 잡에서 fat-tree가 이기는 이유는 NIC 배치다.** per_rack은 서버의 NIC 8개를 한 ToR에 모으고 rail fat-tree는 8개 leaf에 흩는다. RNG에 rail 배치를 쓰면 shuffled 18개 경우 중 17개에서 RNG가 모든 f에서 낮다 [측정].
- **주의**: H1이 성립한 19개 중 15개는 shuffled 배치다. 이 배치는 탐색 실행에서 random 배치가 contiguous와 같다는 것을 본 뒤 더했다. 규칙을 등록하기 전의 두 번째 탐색이 이미 H1이 shuffled에서만 성립한다는 것을 보였다. 같은 탐색 뒤에 "패브릭을 채운 경우" 점검에서 f=1 조건을 빼고, "일반적으로 성립" 표현을 개수 보고로 바꿨다. 그래서 이 15개는 독립 증거가 아니다 [측정, `.audit/p3u2.tsv` 04:31:43Z].
- **논문 패턴은 이 질문에 맞지 않는다.** clique, hubs, matchings는 1:1 fat-tree를 모든 f에서 r=1.000으로 예측해 교차가 없다고 본다. shuffled 잡에서 fat-tree의 r을 0.50–0.68, host 순서 잡에서 최대 1.00 과대평가한다 [측정].

![collective별 LP·ECMP r과 잡 비율](figures/p3u2-collectives.svg)

![collective와 논문 패턴 비교](figures/p3u2-patterns.svg)

## RQ4 답: transport (H3)

실행 전에 정한 규칙으로 H3은 기각된다. H3은 "단일 경로가 RNG만의 약점이고 다중 경로가 그것을 회복한다"고 예측했다. 결과는 대체로 반대 방향이다 [측정, P3-U4]. 판정은 경계에 가깝다. sparse ring에서 단일 경로 RNG/fat-tree 비의 seed 범위가 1.07–1.38로 기준 1.25를 걸친다. 이 칸이 성립했다면 판정은 기각이 아니라 혼합이다. 또 이 실험의 "단일 경로"는 H3가 말한 RoCE/DCQCN이 아니라 UEC 엔트로피 하나다. PFC 위 RoCE는 멈추고 DCQCN은 이 htsim 커밋에서 메모리가 새서 쓰지 못했다.

완료 시간을 NIC 한계 대비 배수로 쟀다. RNG / fat-tree, seed 3개 평균이다. 혼잡 제어는 모두 UEC 기본(NSCC)이다.

| 방식 | sparse ring | sparse all-to-all | dense ring | dense all-to-all |
|---|---|---|---|---|
| 단일 경로, QP 1 | 6.14 / 5.06 | 2.75 / 2.41 | 5.67 / 5.02 | 2.40 / 2.14 |
| 단일 경로, QP 16 | 3.11 / 1.82 | 2.23 / 1.75 | 1.96 / 1.69 | 1.94 / 1.58 |
| flowlet | 3.10 / 2.93 | 1.54 / 1.58 | 3.04 / 2.95 | 1.37 / 1.33 |
| packet spray (oblivious) | 2.75 / 1.12 | 1.83 / 1.03 | 1.29 / 1.02 | 1.24 / 1.01 |
| REPS | 2.12 / 1.12 | 1.61 / 1.02 | 1.28 / 1.03 | 1.08 / 1.01 |
| LP 한계 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |
| ECMP 균등 분할 계산 | 2.92 / 1.00 | 1.76 / 1.00 | 1.56 / 1.00 | 1.41 / 1.00 |

- **단일 경로는 두 패브릭에 똑같이 나쁘다.** QP 1개에서 둘 다 NIC 한계의 2–6배이고 RNG는 fat-tree의 1.12–1.21배다.
- **sparse 설계에서 RNG의 손실은 다중 경로에서 드러난다.** fat-tree는 packet spray로 NIC 한계(약 1.0)에 닿는다. sparse RNG는 ring에서 2.1–2.8배, all-to-all에서 1.6–1.8배에 머문다. sparse ring의 oblivious 값 2.75는 ECMP 균등 분할 계산값 2.92와 가깝다 [측정]. 기제는 추론이다. oblivious spray는 Spraypoint 경로들에 똑같이 나누고, LP 한계에는 경로마다 다른 분할이 필요하다. 다만 패킷 trimming 뒤 재전송이 다른 경로로 가서 oblivious spray도 일부는 부하에 반응한다. 링크 부하 불균형(최대/평균)은 sparse ring에서 RNG oblivious 2.68, REPS 2.06, fat-tree 1.25–1.28이다 [측정].
- **dense 설계와 일부 방식은 가중치 없이 가까워진다.** dense 순열에서 RNG는 QP 16개로 가장 느린 쌍이 0.973에 이른다(ECMP 계산 0.62보다 높음). REPS는 dense all-to-all에서 1.08(fat-tree 1.01), flowlet은 sparse all-to-all에서 fat-tree와 비슷하다(1.54 대 1.58) [측정, [U4 노트](notes/u4.md)]. 부하에 반응하는 분할만으로 충분한 경우가 있다는 뜻이다.
- **ring 결과는 라우팅이 정한다.** 시뮬레이션 시간이 해시된 경로 위의 max-min 계산과 1–2%(최대 8%) 안에서 맞는다. all-to-all에서는 단일 경로와 flowlet 방식에서 UEC 기본 혼잡 제어가 max-min보다 20–37% 더 걸린다. spray 방식은 0.98–1.01배다 [측정].
- 시뮬레이터 검증(P3-U3)에서 포워딩 위반은 0건이고, spray 부하가 ECMP 계산과 −0.7%–+1.1% 안에서 맞는다. 통과 기준 9개 중 2개는 FAIL로 기록했다(fat-tree +3.3% 대 3%, RNG 단일 경로의 가장 붐비는 링크 −15%) [측정].

![transport 방식별 collective 완료 시간](figures/p3u4-completion.svg)

## 가중 분할 (P3-U5)

RQ4의 남은 질문은 "sparse RNG가 LP 용량에 닿으려면 무엇이 필요한가"였다. 실행 전에 정한 규칙으로 판정은 **가중치 필요**다 [측정, P3-U5, [실험 페이지](../docs/experiments/p3u5-weighted.md)].

설계는 P3-U1의 실제 절감 설계다. 64포트, GPU 4,096개, rail 배치, ToR 232개, d=46, p=46, h=4이고 rail fat-tree(320) 대비 스위치를 27.5% 아낀다. 가중치는 두 가지다. oracle은 시뮬레이션하는 행렬 자체의 LP 해이고, 행렬 무관 가중치는 균등 all-to-all LP 해 하나다.

| 작업 (RNG ECMP 계산) | RNG oblivious | REPS | oracle 가중 | 행렬 무관 가중 | QP 16 | fat-tree oblivious | fat-tree REPS |
|---|---|---|---|---|---|---|---|
| ring (1.58) | 1.95 | 1.60 | **1.14** | 4.84 | 2.33 | 1.17 | 1.16 |
| all-to-all (1.49) | 1.75 | 1.62 | **1.01** | 2.62 | 2.02 | 1.17 | 1.10 |
| 순열 (2.76) | 7.27 | 3.77 | **1.40** | 51.4 | 1.79 | 1.16 | 1.15 |

완료 시간 / NIC 한계, seed 3개 평균. LP 한계는 모두 1.00이다.

- **oracle 가중치로 ring과 all-to-all이 NIC 한계에 닿는다.** fat-tree 대비 0.98배, 0.92배다. REPS는 1.38배, 1.47배에 머문다. oracle 실행에서 링크 부하는 LP 해와 1.1% 안에서 맞고, 1.0을 넘는 나머지는 UEC 혼잡 제어 몫이다. fat-tree도 같은 7–13%를 낸다 [측정].
- **순열에서는 어느 조항도 성립하지 않는다.** oracle이 1.40, REPS가 3.77이다 [측정].
- **ring oracle은 기준에 걸쳐 있다.** seed 범위가 1.12–1.15로 기준 1.15에 닿는다 [측정].
- **행렬 무관 가중치는 균등 spray보다 나쁘다.** 모든 작업에서 그렇다. 쌍마다 최단 경로에 무게를 두는데, 실제 잡이 그 쌍에 훨씬 많이 보내면 넘친다. 시험한 행렬 무관 가중치는 이 하나뿐이다 [측정].
- **뜻**: 이 설계에서 RNG가 LP 용량에 닿으려면 잡의 트래픽에 맞춰 푼 가중치가 필요하다. 이것은 잡마다 가중치를 계산해 스위치에 내려 주는 제어가 필요하다는 뜻이다. 논문은 중앙 제어 없이 분산 라우팅으로 동작한다는 것을 RNG의 장점으로 내세운다. 이 점과 충돌한다 [추론].

![가중 분할별 collective 완료 시간](figures/p3u5-completion.svg)

## H4 · 버퍼 의존 순환

PFC 위 RoCE를 쓴 [P3-U4](notes/u4.md) sparse 순열에서 시드별 1,024쌍 중 215·48·4개가 선로 속도의 0.001 미만이었다. [P3-U13](notes/u13.md)에서 이 결과를 재현했다. Spraypoint의 허용 경로에는 세 시드 모두 버퍼 의존 순환이 있었다. 1–2 ms 내내 출력이 멈추고 서로의 재개를 막을 만큼 바이트가 남은 순환은 시드 1에서 7개 채널로 확인됐다. Clos에는 저속 쌍과 순환이 없었다 [측정].

같은 입력을 쓴 2–3 ms 사후 검사에서 시드 1은 같은 순환을 보였고 시드 2에는 6개 채널의 순환이 있었다. 시드 3에는 두 구간 모두 이런 증거가 없었다. 저속 쌍만으로 교착을 판정하지 않는다 [측정, 추론].

## 완료 기준 대조

| 브리프 Phase 3 | 상태 |
|---|---|
| 1. 1:1 비용 비교, NIC 배치 변수 | 완료(P3-U0, U1) |
| 2. collective 트래픽 행렬, f sweep, 논문 패턴과 비교 | 완료(P3-U2) |
| 3. transport 축(QP 1/4/16, flowlet, packet spray) | 완료(P3-U3, U4). GPU 1,024개 규모 |
| 4. lossless 분석 | [P3-U13](notes/u13.md)에서 H4 정적 분석과 PFC 큐 관측 완료 |
| 5. 슬라이스 | 미룸 |

## 결과를 본 뒤 정하거나 바꾼 것

| 단위 | 항목 | 근거 |
|---|---|---|
| P3-U1 | 131K 서버 Figure 14 실행을 1시간 제한 전에 멈추고 32포트만 다시 돌렸다. 커밋 하나는 문서 테스트가 실패한 채 들어갔다가 다음 커밋에서 고쳤다 | `.audit/p3u1.tsv` |
| P3-U2 | shuffled 배치를 탐색 뒤에 더했다(위 H1 주의). fat-tree LP 대 닫힌 형태 허용 오차를 상대 1e-4에서 절대 1e-4로 바꿨다. fat-tree LP는 표본만 풀고 나머지는 상한과 하한이 같은 점에서 인증했다 | `.audit/p3u2.tsv` 08–23행 |
| P3-U3 | 첫 실행 뒤 측정 버그 두 건(goodput, 링크 가중치)을 고쳤다. 허용 오차는 그대로다 | `.audit/p3u3.tsv` 16–20행 |
| P3-U4 | 탐색 두 건을 본 뒤 all-to-all 크기를 GPU당 32 MB에서 16 MB로 줄였다. H3 규칙의 "fat-tree 격차 Y% 미만" 조항을 RNG 대 fat-tree 직접 비교로 바꿨다(등록 시점). 실행 뒤 통과 기준 파일에 보고용 출력만 더했다 | `.audit/p3u4.tsv` 7–15행 |

## 한계

- 모든 결과가 LP와 시뮬레이션이다. 실제 스위치와 NIC 검증은 없다.
- 패킷 시뮬레이션은 GPU 1,024개 규모다. 1:1 절감이 나는 규모(GPU 4K 이상, fat-tree 3계층)의 sparse RNG는 nics/d와 LP r을 맞춘 작은 설계로 대신했다. 대신한 설계는 h=2이고 ECMP 격차(순열 2.86)가 절감이 나는 설계들(대부분 h=4, ECMP r 3.2–9.7)보다 작다. 실제로 싸게 지을 수 있는 설계에서는 다중 경로 손실이 더 클 수 있다 [추론].
- 혼잡 제어는 UEC 기본값 하나다. DCQCN은 이 htsim 커밋에서 메모리가 새서 쓰지 못했다. 부하에 맞춰 가중하는 분할(WCMP 같은 것)은 재지 않았다.

## 다음 단계 후보

- **논문(arXiv 개인 제출)**: 중심 주장은 "비용 절감이 나는 sparse RNG가 AI collective에서 LP 용량에 닿으려면 잡 트래픽에 맞춘 가중 분할이 필요하다. 균등 spray, REPS, 행렬 무관 가중치로는 부족하다"이다. 한계도 함께 적는다. 순열에서는 oracle도 1.40이고, ring은 기준에 걸치며, 시험한 행렬 무관 가중치는 하나이고, 혼잡 제어는 UEC 기본 하나다. 관련 연구(Jellyfish, Kassing 등의 HYB, MoX)와의 차이는 ToR 수준 RNG, AI collective, 실제 transport 방식 위의 측정이다.
- **RQ5 슬라이스**.
- **공개 전 정리**: 2026-12-09에 끝냈다. 언론 기사·발표 사본과 `paper/paper-review.md`를 git 이력에서 지웠다. RNG 논문(CC BY 4.0)은 남겼다. 목록은 `sources/README.md`, 옛 커밋 id 대응은 `docs/commit-map.tsv`에 있다.
