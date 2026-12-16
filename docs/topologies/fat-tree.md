# fat tree: 3계층 비교 패브릭

Figure 13과 Phase 2 장애 실험에서 RNG와 맞대는 3계층 fat tree다. ToR, aggregation, spine으로 이루어지고, oversubscription은 aggregation과 spine 사이에 둔다. 논문 규모의 트리는 pod마다 ToR 24개이고 ToR–aggregation 쌍마다 병렬 링크 4개가 있다.

- 코드: [`src/rnglab/fattree.py`](../../src/rnglab/fattree.py)(`topology`, `pod_cut_bound`), 스위치 수는 [`src/rnglab/costs.py`](../../src/rnglab/costs.py)의 `fat_tree`
- 라우팅: [ECMP 최단 경로](../routing/shortest-path.md). 이 트리에서는 up-down 라우팅이다
- 비교 상대: [random regular](rng-random-regular.md), [ShuffleBox](rng-shufflebox.md). 목록은 [README](README.md)
- 코드 동작을 설명하는 문장의 근거는 위에 링크한 소스 파일이다. 논문, 측정, 추론에는 태그를 단다.

![128포트 3:1, 24-ToR pod 40개 fat tree에서 pod 하나를 펼친 그림](figures/fat-tree.svg)

## 구조

- 논문은 Figure 13의 두 패브릭이 모두 서버 61.4K, ToR 960개, 최악 3:1이고 RNG가 스위치를 45% 덜 쓴다고 쓴다 [논문 §9.3 p.11, Figure 13 캡션 p.12]. 포트 수, 계층 수, pod 크기, 어느 계층에서 oversubscribe하는지는 쓰지 않는다 [미확인, `phase0/paper-unknowns.md` 4.1절].
- Figure 14의 비교 대상은 ToR을 oversubscribe하지 않는 3계층 fat tree다 [논문 §9.4, p.12]. Figure 1a의 예는 aggregation과 spine 사이에서 3:1이다 [논문 §2, p.2].
- 이 저장소는 스위치 수가 45%와 맞는 배치 FT-A를 쓴다. ToR은 P/2를 서버로, P/2를 위로 보낸다. aggregation은 P를 r:1로 나눠 아래 Pr/(r+1), 위 P/(r+1)이다. spine은 P를 모두 아래로 쓴다. 128포트 3:1이면 960 + 640 + 160 = 1,760 스위치이고 RNG 960개 대비 45.45% 감소다 [추론, `phase0/paper-unknowns.md` 4.2절].
- 일반식은 서버 s, 포트 P, 비율 r에서 (s/P)(3 + 2/r) 스위치다. ToR 2s/P, aggregation s(r+1)/(rP), spine s/(rP)다. 이 식이 Figure 14의 막대 30개를 맞힌다 [측정, `phase1/notes/u5.md`].
- **pod**: ToR a개짜리 pod은 aggregation a(r+1)/(2r)개를 두고 모든 ToR을 모든 aggregation에 같은 수의 병렬 링크로 잇는다. 쌍마다 링크 수는 (P/2) / (pod의 aggregation 수)다. 꽉 찬 pod(a = Pr/(r+1))은 aggregation P/2개에 단일 링크다. 128포트 3:1에서 꽉 찬 pod은 ToR 96개이고, 24-ToR pod은 aggregation 16개에 링크 4개다.
- **기본 배선의 spine 그룹**: aggregation 번호 j는 그룹 j // g에 속하고, 그룹마다 spine σ개가 있다. 그룹 안의 aggregation g·pods개가 pod 순서로 uplink P/(r+1)개를 그룹의 spine에 차례로 나눠 준다. (스위치, spine) 쌍마다 링크는 하나다. g는 σ ≥ P/(r+1)이 되는 가장 작은 약수다. 모든 spine이 모든 pod에 닿지 않는 배치는 거부한다.
- **번호와 endpoint**: 노드 번호는 ToR(pod 순서), aggregation(pod 순서), spine(그룹 순서) 차례다. ToR만 endpoint이고 `capacity`는 P/2다. 1:1 트리에서 균등 분할로 모든 순열을 수용하려면 spine이 pod마다 받는 링크 수도 확인해야 한다 [측정, [배선 검증](../experiments/p3u8-crossover-audit.md)].

## 코드가 만드는 법

| 항목 | 값 |
|---|---|
| 함수 | `fattree.topology(ports, oversub, pods, *, tors_per_pod=None, balance_pods=False)` |
| 기본값 | `tors_per_pod=None`이면 꽉 찬 pod, P·r/(r+1) |
| `balance_pods` | 기본값은 원 논문 재현용이다. AI용 [레일별 Clos](rail-fat-tree.md)는 `True`로 둔다. P가 pod 수로 나누어떨어지지 않으면 pod마다 같은 순서로 spine에 연결하고 일부 포트를 비운다 |
| 실험 설정 | `fat_tree: {ports, oversub, pods, tors_per_pod}` |
| 오류 | P가 1:1과 r:1로 나뉘지 않을 때, pod이 aggregation을 같은 병렬 링크로 채우지 못할 때, 기본 배선에서 pod 수가 spine을 채우지 못할 때, spine이 어떤 pod에 닿지 않을 때 |
| `meta` | `ports`, `oversub`, `pods`, `servers`, `tor`, `aggregation`, `spine`, `tors_per_pod`, `aggregation_per_pod`, `tor_agg_links`, `spine_groups`, `spines_per_group`, `spine_pod_links`(spine 하나가 pod 하나와 갖는 링크 수의 [최소, 최대]) |
| 닫힌 형태 r | `fattree.pod_cut_bound(traffic, tors_per_pod, oversub)`: ToR 행 합, 열 합, pod에서 나가는 수요, 들어오는 수요 네 컷의 최대 부하 |
| 스위치 수만 | `costs.fat_tree(servers, ports, oversub)`, Figure 14 |
| 라우팅 | `shortest.build(topo)`. 최단 경로가 모두 위로 갔다 내려오므로 up-down이다 |

seed가 없다. 같은 인자는 같은 트리를 만든다.

## 실험에 쓰인 설계

| 이름 | 포트, 비율 | pod × ToR | ToR + agg + spine | ToR–agg 링크 | spine 그룹 | spine–pod 링크 | 쓰인 곳 |
|---|---|---|---|---|---|---|---|
| U6 축소 | 32, 3:1 | 8 × 24 | 192 + 128 + 32 = 352 | 1 | 4 × 8 | 4 (고름) | Figure 13 축소 규모, 서버 3072 (`experiments/u6-figure13.yaml`) |
| U6b 본선 | 128, 3:1 | 40 × 24 | 960 + 640 + 160 | 4 | | | `pod_cut_bound`만, 그래프를 짓지 않음 (`experiments/u6b-matchings-paper.yaml`) |
| U6b 민감도 | 128, 3:1 | 10 × 96 | 960 + 640 + 160 | 1 | 4 × 40 | 12–13 | `pod_cut_bound`만. 고르게 배선할 수 없어 하한이다 |
| 논문 트리 | 128, 3:1 | 40 × 24 | 960 + 640 + 160 = 1,760 | 4 | 4 × 40 | 3–4 (고르지 않음) | P2-U0 (`experiments/p2u0-fattree-paper.yaml`), P2-U2 장애 |
| 축소 A | 32, 3:1 | 12 × 24 | 288 + 192 + 48 | 1 | 4 × 12 | 2–3 | P2-U0 후보 (`experiments/p2u0-reduced-design.yaml`) |
| 축소 B | 64, 3:1 | 12 × 24 | 288 + 192 + 48 | 2 | 2 × 24 | 5–6 | P2-U0 후보 |
| 축소 C | 64, 3:1 | 16 × 24 | 384 + 256 + 64 | 2 | 4 × 16 | 4 (고름) | P2-U0 후보, P2-U1 clique·hubs 설계로 정함 (`decisions.tsv` 2026-12-07T19:46) |
| P2-U2 smoke | 16, 3:1 | 16 × 6 | 96 + 64 + 16 | 2 | 4 × 4 | 1 | 코드 확인용, 결과 아님 (`experiments/p2u2-smoke.yaml`) |
| P3-U19 | 16, 1:1 | 16 × 8 | 128 + 128 + 64 = 320 | 1 | 8 × 8 | 1 (고름) | 호스트 1,024개, [원본 uet-htsim 대조](../experiments/p3u19-reps-calibration.md) |

표의 그룹과 spine–pod 링크는 `fattree.topology`의 `meta`에서 읽었다 [측정]. U6b는 병렬 링크가 `Topology`에 들어가기 전이라 트리를 짓지 않고 `pod_cut_bound`로 r를 계산했다. P2-U0가 `arc_capacity`를 넣은 뒤 같은 트리를 그래프로 지었다.

## 측정한 성질

- **LP = 컷 하한.** 논문 트리의 무장애 matchings LP가 `pod_cut_bound`와 |LP/하한 − 1| ≤ 2.6e-5로 같다(f = 0.1, 0.2, 0.5, 1). U6 축소 트리는 LP와 ECMP가 행렬 855개에서 최대 1.6e-4 안으로 같다 [측정, `phase2/notes/u0.md` 2절, `phase1/notes/u6.md` 2절].
- **ECMP는 논문 트리에서 하한보다 2–15% 높다.** 링크마다 고르게 나누면 aggregation이 spine 32개에 같은 양을 보내고, spine은 목적지 pod에 닿는 링크 3개 또는 4개로 받는다. 3개 쪽이 먼저 찬다 [측정, 추론, `phase2/notes/u0.md` 2절]. P2-U2의 무장애 기준은 LP 3.000, ECMP 3.43이다 [측정, `phase2/notes/u2.md` 5절].
- **f = 1 clique r는 3(T − 24)/(T − 1)이다.** pod 안 트래픽 비율만큼 3에서 내려간다. U6 축소 트리(T = 192)에서 2.639, 축소 C(T = 384)에서 2.82다. 논문은 2.92다 [측정, `phase1/notes/u6.md` 3절, `phase2/notes/u0.md` 3절].
- **ToR 쌍의 min cut은 ToR uplink 수와 같다.** 논문 트리에서 모든 쌍이 64다 [측정, `phase2/notes/u2.md` 7절].

## 알려진 주의점

- **pod 크기는 추론이다.** 24-ToR pod은 논문의 스위치 수와 Figure 13 fat-tree 곡선(matchings 판독과 0.05 안, clique·hubs f = 1의 2.93)에 맞춰 골랐다. 96-ToR pod이면 RNG가 matchings에서 한 번도 이기지 못한다 [측정, 추론, `phase1/notes/u6b.md` 3절]. 곡선을 본 뒤 정한 기준이라 독립 시험이 아니다 (`phase1/README.md` "결과를 본 뒤 정하거나 바꾼 기준").
- **논문 트리의 spine–pod 링크가 고르지 않다.** 128 / 40 = 3.2라 spine 하나가 pod마다 링크 3개 또는 4개로 닿는다. 그래서 `pod_cut_bound`는 하한이다. pod 대 pod 트래픽만 보면 쓸 수 있는 용량이 512 중 480으로 줄어드는 경우가 있다 [추론, `phase2/notes/u0.md` 2절]. U6 트리와 축소 C는 고르다.
- **장애 뒤 최단 경로에 valley 경로가 섞일 수 있다.** 위로 갔다 내려와 다시 오르는 경로다. 실제 fat tree는 정책으로 막을 수 있다 [추론]. 자세한 것은 [ECMP 최단 경로](../routing/shortest-path.md)에 있다.
- **ToR 용량은 장애 뒤에도 P/2다.** `failures.fail`은 살아 있는 ToR의 `capacity`를 줄이지 않는다.

## 지원하는 장애 단위

장애는 모두 `failures.fail(topo, links=..., nodes=...)`이고, 라우팅은 `shortest.build`로 다시 만든다. 단위당 링크 수는 논문 트리 기준이다 [측정, `phase2/notes/u2.md` 2절].

| 단위 | 호출 | 단위당 링크 | P2-U2에서 본 것 |
|---|---|---|---|
| 랜덤 링크 | `failures.physical_links(topo)`에서 비복원 추출해 `links=`. 병렬 링크 4개 중 일부만 끊을 수 있다 | 1 | 같은 수의 링크는 ToR–agg 링크(75%)와 pod 40개에 흩어진다 |
| aggregation | `nodes=[agg]` | 128 | 64개(링크 10%)에서 LP r +35.4%. 같은 수의 랜덤 링크는 +14.8% |
| spine | `nodes=[spine]` | 128 | 64개(링크 10%)에서 +69.0%. 128개(spine의 80%, 링크 20%)에서 +412% |
| pod | `nodes=` pod의 ToR 24 + agg 16 | 2,048 | 서버째 죽어 수요도 사라지므로 r는 3 이하로 머문다 |
| pod의 agg 16개 | `nodes=` 그 pod의 aggregation | 2,048 | P2-U0 프로브에서 그 pod의 ToR 24개가 고립된다 |

f = 1에서 r는 가장 약한 pod의 spine 컷이 정한다. pod 하나가 ToR 24 × 64 = 1536을 내보내고 spine 링크는 512개라 r0 = 3이다. aggregation 하나는 그 컷의 1/16을 한 번에 없애고, spine 하나는 모든 pod 컷에서 3–4개씩 없앤다 [측정, 추론, `phase2/notes/u2.md` 6절].

## 관련 기록

- `phase0/paper-unknowns.md` 4절(FT-A, pod 크기 추론), `phase1/notes/u6.md`, `phase1/notes/u6b.md`
- `phase2/PLAN.md` 1절(`arc_capacity`, 병렬 링크 fat tree), `phase2/notes/u0.md` 2–4절, `phase2/notes/u2.md`
