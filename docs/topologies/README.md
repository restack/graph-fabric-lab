# 토폴로지와 라우팅

graph-fabric-lab의 시뮬레이션이 쓰는 네트워크 토폴로지와 그 위의 라우팅을 한 페이지씩 정리한다. 실험 페이지와 phase 보고서는 여기 페이지를 링크한다.

모든 생성기는 같은 `Topology`(CSR arc, `arc_capacity`, `endpoint`, `capacity`)를 만들고, 두 라우팅 빌더는 같은 `Routing`(`level`, `next_hop`, `first_hop`, `dst_index`)을 만든다. 그래서 경로 길이, min cut, LP, ECMP 코드는 토폴로지나 라우팅 종류로 갈라지지 않는다. 장애는 `failures.fail`이 `Topology`를 받아 줄어든 `Topology`를 돌려주는 함수이고, 라우팅은 그 결과에 다시 만든다.

AI 패브릭은 GPU NIC의 배치(`Attachment`)도 돌려준다. 한 `Routing` 위에서 링크별 몫을 균등하게 나누거나 LP로 구할 수 있다. 패킷 실험은 그래프와 선택한 가중치를 GraphSwitch에 넘긴다.

![그래프와 AI 패브릭 생성기에서 Topology, Routing, 경로 분할, GraphSwitch로 이어지는 흐름](figures/overview.svg)

## 설계와 실험을 찾는 법

| 읽고 싶은 결과 | 설계와 경로 | 실험 근거 |
|---|---|---|
| 20,480·81,920 GPU의 비용 절감과 완료 시간 | [레일별 Clos 배선](rail-fat-tree.md)과 [RNG 가중치](../routing/splits.md) | [비용 검증](../experiments/p3u8-crossover-audit.md) → [균등 분할 Clos](../../phase3/notes/u11.md) → [Clos REPS](../../phase3/notes/u17.md) |
| 같은 스위치 수에서 포트 분할이 용량에 미치는 영향 | [ShuffleBox와 광섬유 쌍](rng-shufflebox.md) | [등속 링크 묶음](../../phase3/notes/u20.md) · [400G 포트의 4×100G 분할](../../phase3/notes/u20h.md) |
| 100G 레인 여러 개에 한 연결의 패킷을 나누는 효과 | [혼합 속도의 패킷 경로](../routing/htsim.md)와 [가중치](../routing/splits.md) | [물리 RNG·논리 RNG·Clos 비교](../../phase3/notes/u21.md) |
| 4,096 GPU에서 LP 가중치의 배치 의존성과 정밀도 | [232대 RNG](rng-random-regular.md)와 [경로 분할](../routing/splits.md) | [배치 변경](../../phase3/notes/u15.md) · [정수 반올림](../../phase3/notes/u16.md) |
| GPU 랙에 경로를 예약한 뒤의 배경 용량 | [128대 RNG](rng-random-regular.md)와 [Spraypoint](../routing/spraypoint.md) | [GPU 랙 예약](../../phase3/notes/u14.md) → [경로 제약 제거](../../phase3/notes/u18.md) |
| 호스트 1,024개에서 시뮬레이터 검증 | [fat tree](fat-tree.md)와 [패킷 경로 선택](../routing/htsim.md) | [원본 uet-htsim 대조](../../phase3/notes/u19.md) |
| 131,072 GPU의 무작위·적대적 순열 | [전체 레일을 잇는 RNG](rng-random-regular.md)와 [Spraypoint](../routing/spraypoint.md) | [무작위 표본](../experiments/p3u8-resume-131072.md) → [적대적 표본](../experiments/p3u12-adversarial-131072.md) |
| 1,024 GPU의 PFC 정지 | [버퍼 의존성](../routing/spraypoint.md)과 [큐 추적](../routing/htsim.md) | [등록 구간](../experiments/p3u13-pfc-dependencies.md) → [추가 구간](../experiments/p3u13-pfc-later.md) |

## 토폴로지

| 페이지 | 한 줄 | 코드 | 실험에 쓰인 설계 | 쓰인 곳 |
|---|---|---|---|---|
| [random regular](rng-random-regular.md) | ToR마다 무작위 ToR d개와 링크 하나씩인 단순 d-정규 그래프. 기본 RNG 그래프. Phase 3 1:1 AI 설계도 여기 | `topology.random_regular`, `aifabric.rng` | n = 1000, d = 64(L); n = 960, d = 64, P = 128; n = 192, d = 16, P = 32; n = 256, d = 16(S2); 축소 A, B, C(n = 288, 288, 384). AI rail 설계는 232·464·1,016 ToR | U1–U8, U6b, P2-U0·U1·U3, P3-U0–U18. U14·U18은 랙별 RNG, U15·U16은 전체 레일 RNG, U17은 U11의 레일별 RNG 측정값을 재사용 |
| [configuration model](rng-configuration-model.md) | 반쪽 간선 짝짓기에서 루프를 버리고 중복을 합친 그래프. 평균 차수 약 62 | `topology.configuration_model` | n = 1000, d = 64; n = 256, d = 16 | U2, U3, U4 비교 |
| [ShuffleBox](rng-shufflebox.md) | 논문 §6의 방, 패널, ShuffleBox, 트렁크를 짓고 광섬유 경로를 따라간 그래프 | `shufflebox.generate`, `expansion.py` | n = 1000, d = 64, 방 10 × 100, 박스 500; n = 960, d = 64, 방 10 × 96, 박스 480, `keep_parallel`; n = 256, d = 16, 방 4; 증설 방 1–5 × 100 | U7, P2-U2, P2-U3 |
| [fat tree](fat-tree.md) | 3계층 fat tree, 3:1은 agg–spine 사이, pod 안 ToR–agg 병렬 링크 | `fattree.topology`, `fattree.pod_cut_bound` | 32포트 pod 8 × 24(192 + 128 + 32); 128포트 pod 40 × 24(960 + 640 + 160, 링크 4개, spine–pod 3–4); 64포트 pod 16 × 24(축소 C) | U6, U6b, P2-U0–U2, P3-U1 비용 비교, P3-U3·U5 검증, U19 원본 대조 |
| [all-rail tree (rail-optimized fat tree)](rail-fat-tree.md) | GPU NIC i를 rail leaf i에 꽂는 non-blocking 2·3계층 트리. GPU–스위치 연결(`Attachment`)과 GPU→스위치 수요 집계도 여기 | `aifabric.rail_fat_tree`, `attachment` | GPU 1K, 4K, 16K × 64·128포트(24–1,280 스위치) | P3-U0–U2 설계·용량, U4–U6·U9 패킷 비교 기준, U7·U8 비용, U10 장애, U13 PFC 대조군 |
| [per-rail Clos](rail-fat-tree.md#rail별-clos-per-rail-clos) | rail별로 분리된 Clos. 같은 rail의 NIC끼리 도달한다 | `aifabric.per_rail_clos` | GPU 4,096개에서 총 192대, 20,480·81,920개에서 레일당 203·402대 | P3-U7 도달성, U8 계층 경계, U10 장애, U11·U17 패킷 |

## 라우팅

| 페이지 | 한 줄 | 코드 | 쓰는 토폴로지와 실험 |
|---|---|---|---|
| [Spraypoint](../routing/spraypoint.md) | 출발지는 모든 이웃으로 스프레이하고, 그 뒤 목적지별 레벨 WP0..WPℓ, IR, OR을 따라 포인팅한다. p, h와 S1–S6 플래그 | `spraypoint.build` | random regular, configuration model, ShuffleBox. P3-U0–U16의 RNG 실험. U18은 잔여 링크의 모든 경로를 허용 |
| [ECMP 최단 경로](../routing/shortest-path.md) | t에 한 홉 가까운 이웃 전부가 next hop. fat tree에서는 up-down, 장애 뒤에는 valley 경로가 섞일 수 있다 | `shortest.build` | fat tree, all-rail tree, per-rail Clos, random regular(Figure 12 비교군). P3-U2–U5 비교, U7·U10·U11·U17 Clos, U13 대조군, U19 fat tree |
| [경로 분할](../routing/splits.md) | even split, LP split과 oracle·agnostic·shortest·hose 가중치 | `oversub`, `local_weights` | P3-U2 용량, U5·U6·U9 RNG 가중치, U10 Clos·RNG 장애, U11 패킷, U12 LP 검산, U14 배경 수요, U15 배치, U16 정밀도 |
| [패킷 경로 선택](../routing/htsim.md) | 라우팅 표를 물리 포트 그룹으로 옮기고 송신 엔트로피로 링크를 고른다 | `htsim_export`, `GraphSwitch` | P3-U3 검증, U4–U6·U9 전송, U11·U17 레일별 패킷, U13 PFC, U15·U16 가중치, U19 원본 대조, U21 혼합 속도 |

## 실험 설정별 토폴로지와 라우팅

[실험 설정 101개](../experiments/README.md)가 쓰는 그래프와 라우팅이다. [v1.1.0의 설정 71개](https://github.com/restack/graph-fabric-lab/tree/v1.1.0/experiments)에 v1.2.0의 P3-U14–U19 설정 10개와 v1.3.0의 P3-U20 설정 9개, P3-U21의 3개를 더했다. v1.4.0에서는 같은 4×100G 배선에 포워딩 제약을 적용하는 설정 8개를 추가했다. 설계 수치는 각 페이지의 "실험에 쓰인 설계" 표에 있다. 자동 생성되는 실험 목록에서 U17과 U21의 ToR 수는 레일당 RNG의 크기다. 실제로 REPS를 실행한 Clos의 스위치 수는 아래 표에 따로 적었다.

| 설정 | 토폴로지 | 라우팅 |
|---|---|---|
| `u0-empty` | 없음 (실행 기록 점검) | 없음 |
| `u1-topology` | random regular XS–L | 없음 |
| `u2-path-length` | random regular, configuration model | Spraypoint, 플래그 다섯 변형 |
| `u3-min-cut` | random regular, configuration model | Spraypoint, k-shortest |
| `u3-k-ties` | random regular, configuration model | k-shortest의 같은 길이 경로 선택 비교 |
| `u3-s2-crosscheck` | random regular | Spraypoint |
| `u3-table-size` | random regular | Spraypoint, k-shortest |
| `u4-oversub-l`, `u4-oversub-s2` | random regular, configuration model | Spraypoint |
| `u5-*` | 없음(닫힌 형태 모델, 스위치 수) | 없음 |
| `u6-figure13`, `u6-min-cut` | random regular n = 192; fat tree 32포트 pod 8 | Spraypoint p = 10; 최단 경로(up-down) |
| `u6b-matchings-paper` | random regular n = 960; fat tree는 `pod_cut_bound`만 | Spraypoint p = 13, 64 |
| `u7-shufflebox`, `u7-path-length` | ShuffleBox, random regular | Spraypoint |
| `u8-figure11-lp` | random regular | Spraypoint |
| `p2u0-fattree-paper` | fat tree 128포트 pod 40 × 24 | 최단 경로 |
| `p2u0-figure12-ecmp` | random regular L | 최단 경로 |
| `p2u0-reduced-design` | fat tree 축소 A, B, C; random regular n = 288, 288, 384 | 최단 경로; Spraypoint |
| `p2u1-link-failures` | random regular와 3:1 fat tree | RNG는 Spraypoint, 트리는 최단 경로. 링크 장애 뒤 재구성 |
| `p2u1b-pod-size` | pod 크기를 바꾼 fat tree | 최단 경로 LP로 컷 하한 확인. 배선할 수 없는 pod 크기는 모델만 계산 |
| `p2u2-correlated-failures`, `p2u2-smoke` | ShuffleBox `keep_parallel`, fat tree (본 실험 128포트, smoke 16포트) | Spraypoint (p = 13, smoke는 4), 최단 경로. 장애 뒤 재구성 |
| `p2u3-curves`, `p2u3-lp` | ShuffleBox 증설(`transpose` + `lane_pair`) | Spraypoint p = 4 |
| `p2u3-d16-probe` | random regular d = 16 | Spraypoint p = 4 |
| `p3u0-designs` | rail-optimized fat tree 6개; random regular n = 64–1024, d = 48–120 | 최단 경로; Spraypoint p = p_min, d |
| `p3u1-ai-search` | all-rail RNG (per_rack·rail 배치), all-rail tree 비용 기준 | RNG에서 Spraypoint p_min 또는 d로 순열 LP |
| `p3u1-figure14-lp` | 서버를 붙인 random regular, 3계층 fat tree 비용식 | RNG에서 Spraypoint 순열 LP |
| `p3u2-collectives` | P3-U0의 RNG와 all-rail tree | Spraypoint와 최단 경로, collective의 LP·ECMP |
| `p3u3-htsim-validation`, `p3u5-regression-u3` | 작은 random regular와 3:1 fat tree | Spraypoint와 최단 경로를 GraphSwitch에서 검증 |
| `p3u4-transport`, `p3u5-regression-u4` | dense·sparse per_rack RNG와 all-rail tree | Spraypoint와 최단 경로, 패킷 전송 모드 비교 |
| `p3u4-steady-state` | sparse per_rack RNG와 all-rail tree | Spraypoint와 최단 경로, single·oblivious |
| `p3u5-lp-check` | 작은 random regular | Spraypoint LP split을 패킷 부하와 대조 |
| `p3u5-weighted` | 232-ToR all-rail RNG와 all-rail tree | RNG는 Spraypoint의 균등·oracle·agnostic, 트리는 최단 경로 |
| `p3u6-p-scan`, `p3u7-p-scan-*` | rail 배치 RNG (232·216·224 ToR) | Spraypoint의 p별 순열 LP. 224 ToR은 h = 8도 확인 |
| `p3u6-weighted` | 232-ToR all-rail RNG | p = 4에서 균등·oracle·agnostic spray, REPS, 고정 경로 QP |
| `p3u7-permutations-*`, `p3u7-lp-quality` | P3-U1의 rail 배치 RNG | Spraypoint 순열 LP. 전자는 새 순열과 min cut, 후자는 같은 LP의 솔버 비교 |
| `p3u7-capacity-bound` | P3-U1 탐색의 정규 그래프 | 라우팅과 무관한 링크 용량 하한 |
| `p3u7-rail-clos` | per-rail Clos, all-rail tree와 U1 RNG의 비용 비교 | per-rail Clos 최단 경로에서 도달성·LP·ECMP 확인 |
| `p3u8-crossover` | per-rail·all-rail RNG와 두 트리의 크기 모델 | RNG는 Spraypoint 순열 LP로 일부 점을 확인. 트리는 계층별 비용식 |
| `p3u8-large`, `p3u8-finish` | 큰 all-rail RNG 후보와 per-rail Clos 비용 기준 | all-rail 후보에서 Spraypoint LP 추가 확인 |
| [`p3u8-crossover-audit`](../experiments/p3u8-crossover-audit.md) | 레일별 RNG와 균형 배선한 5개 pod의 Clos | 적대적 순열에서 RNG LP 분할을 재생하고 Clos의 ECMP 부하를 확인 |
| [`p3u8-resume-131072`](../experiments/p3u8-resume-131072.md), [`p3u8-resume-262144`](../experiments/p3u8-resume-262144.md) | 128포트 all-rail RNG | Spraypoint 순열 LP를 재개. 131,072 표본 통과, 262,144 시간 초과 |
| `p3u9-distributed` | 232-ToR all-rail RNG | Spraypoint의 shortest·hose 가중치와 균등 가중치 대조 |
| `p3u9-sensitivity` | 같은 all-rail RNG | 균등 spray·REPS·oracle·hose로 속도, 메시지, 큐 크기를 바꿈 |
| `p3u10-failures` | per-rail Clos, all-rail tree, 232-ToR all-rail RNG | 장애 뒤 트리 최단 경로와 RNG Spraypoint 재구성. Clos·RNG는 LP 분할도 비교 |
| [`p3u11-packets-20480`](../experiments/p3u11-packets-20480.md), [`p3u11-packets-81920`](../experiments/p3u11-packets-81920.md) | RNG 147·291대, Clos 203·402대의 레일 하나 | RNG는 Spraypoint 균등·oracle, Clos는 최단 경로 균등 spray |
| [`p3u12-adversarial-131072`](../experiments/p3u12-adversarial-131072.md) | U8의 4,176대 all-rail RNG | Spraypoint p = 96, h = 4에서 적대적 순열과 정수 하한 검증 |
| [`p3u13-pfc-dependencies`](../experiments/p3u13-pfc-dependencies.md), [`p3u13-pfc-later`](../experiments/p3u13-pfc-later.md) | U4 sparse RNG와 all-rail tree. 추가 관측은 RNG만 사용 | 단일 경로 RoCE/PFC. 허용된 경로의 의존성과 실제 큐 정지를 구분 |
| [`p3u14-gpu-slice`](../experiments/p3u14-gpu-slice.md) | U4 sparse RNG 128대 | GPU 랙에 중계 경로 8개를 예약하고 나머지 링크에 Spraypoint를 다시 구성 |
| [`p3u15-fluid`](../experiments/p3u15-fluid.md), [`p3u15-placement-transfer`](../experiments/p3u15-placement-transfer.md) | U5의 232대 all-rail RNG | 다른 배치에서 구한 LP 가중치를 같은 그래프의 Spraypoint 표에 적용 |
| [`p3u16-pilot`](../experiments/p3u16-pilot.md), [`p3u16-weight-precision`](../experiments/p3u16-weight-precision.md) | U5의 232대 all-rail RNG | 현재 배치의 LP 가중치를 정수로 반올림하거나 슬롯에 배분 |
| [`p3u17-clos-reps-20480`](../experiments/p3u17-clos-reps-20480.md), [`p3u17-clos-reps-81920`](../experiments/p3u17-clos-reps-81920.md) | U11의 레일별 Clos 203·402대 | 최단 경로에서 REPS를 실행하고 U11의 RNG·Clos 기록과 비교 |
| [`p3u18-unrestricted-flow`](../experiments/p3u18-unrestricted-flow.md), [`p3u18-relay-exact`](../experiments/p3u18-relay-exact.md) | U14의 GPU 랙 16개 표본 | 모든 잔여 링크에서 다중 상품 흐름 LP를 풀고 외부 중계점의 최적 부하를 사후 검증 |
| [`p3u19-reps-calibration`](../experiments/p3u19-reps-calibration.md) | 16포트 1:1 fat tree, 호스트 1,024개 | 최단 경로에서 원본 uet-htsim과 GraphSwitch의 패킷 전송 비교 |
| [P3-U20 A](../experiments/p3u20-baseline.md), [B](../experiments/p3u20-screen.md) | 400G 링크 네 개를 묶은 ShuffleBox | U8 수요 재생과 병렬 링크 용량에 따른 스위치 수 후보 검사 |
| [C](../experiments/p3u20-physical-crossover.md), [D](../experiments/p3u20-expanded-sample.md), [E](../experiments/p3u20-shared-links.md) | 같은 배선 규칙에서 ToR 수와 배선 시드를 바꾼 설계 | Spraypoint 분할과 경로에 무관한 공유 링크 하한 비교 |
| [F](../experiments/p3u20-reassigned-load.md), [F2](../experiments/p3u20-reassigned-tight.md), [G](../experiments/p3u20-fixed-confirmation.md) | 등속 링크 묶음, 최종 검사 시 160·301대 | 재배정 순열, 정수 흐름, 고정 설계의 추가 배선 검사 |
| [H](../experiments/p3u20-breakout.md) | 147·291대, 400G 포트 하나를 100G 레인 네 개로 분할 | 물리 배선 위의 Spraypoint 유체 부하와 흐름 검증 |
| [P3-U21 예비 실행](../experiments/p3u21-pilot.md), [20,480](../experiments/p3u21-packets-20480.md), [81,920](../experiments/p3u21-packets-81920.md) | H와 논리 정규 RNG 각각 147·291대, 레일별 Clos 203·402대 | 400G NIC에서 RNG의 Spraypoint와 Clos의 최단 경로로 패킷 전송 |
| [첫 홉](../experiments/p3u22-first-hop.md), [이웃 수](../experiments/p3u22b-neighbor-cap.md), [슬롯 수](../experiments/p3u22c-equal-slots.md), [패킷 비교](../experiments/p3u22d-slot-packets.md) | U20 H의 4×100G 배선, 레일당 147·291대 | Spraypoint의 첫 홉 가중치와 그룹 폭에 따른 부하 및 완료 시간 |
| [중간 행](../experiments/p3u22e-pointing-rows.md), [정수 변환](../experiments/p3u22f-sparse-packets.md), [공동 제약](../experiments/p3u22g-joint-pointing.md), [패킷 검증](../experiments/p3u22g-joint-packets.md) | 같은 배선의 재배정 순열 6건, 공동 제약은 291대에서 3건 | 균등 분할에서 바뀌는 중간 행의 수와 장비에 쓸 가중치의 정밀도 |
| `p3u4-figure`, `p3u5-figure`, `p3u6-figure`, `p3u8-figure`, `p3u9-figure`, `p3u9-sensitivity-figure`, `p3u10-figure` | 각 설정의 원본 실험 결과를 읽어 그린다 | 새 라우팅 계산 없음 |

각 설정의 원본 YAML과 실행 기록은 [실험 설정 목록](../experiments/README.md), 설계별 측정값과 판정 근거는 [Phase 3 보고서](../../phase3/README.md)에서 볼 수 있다.

## 그림과 도구

- 그림은 `figures/`와 `../routing/figures/`의 SVG다. 손으로 고칠 수 있게 인라인 `<style>`과 CSS 변수로 그렸고, 어두운 면이 기본, 밝은 면은 `prefers-color-scheme: light`다.
- `figures/degree-histogram.svg`만 실제 데이터에서 나온다. `uv run python scripts/topology_degree_figure.py`가 생성기를 불러 다시 그린다.
