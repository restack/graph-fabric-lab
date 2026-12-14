# Phase 1 보고: 재현

- 작성일: 2026-12-08
- 범위: 브리프 4절 Phase 1의 1–6번. 계획은 `PLAN.md`, 단위별 기록은 `notes/u*.md`.
- 상태: 완료. Phase 1(U0–U8, U6b 포함) 검사 113건 중 107건 통과. U0 테스트와 빈 실행, 그래프 연결성·경로 검증, 수치 대조, 진단 뒤 정한 허용 오차가 섞여 있어 이 비율로 논문 수치 재현율을 해석할 수 없다. FAIL 6건과 그 원인은 "남은 차이"에 있다. 원인을 측정한 것과 추론한 것, 풀지 못한 것을 나눠 적었다. Phase 2 전 운영자 확인 대기.

## 설정과 토폴로지

실험별 설정(설정 파일 전체, 재실행 명령, 실행 기록)은 [실험 페이지](../docs/experiments/README.md)에 있다. 그래프 구조와 라우팅은 [토폴로지 페이지](../docs/topologies/README.md)에 있다. 이 보고서에 쓰인 것은 [random regular RNG](../docs/topologies/rng-random-regular.md), [configuration model RNG](../docs/topologies/rng-configuration-model.md), [ShuffleBox RNG](../docs/topologies/rng-shufflebox.md), [fat-tree](../docs/topologies/fat-tree.md)와 라우팅 [Spraypoint](../docs/routing/spraypoint.md), [ECMP 최단 경로](../docs/routing/shortest-path.md)다. 아래 재현 표의 "실험" 열이 각 행의 실험 페이지로 이어진다.

![RNG 토폴로지 개요](../docs/topologies/figures/overview.svg)

## RQ1 답

대부분 재현된다. 공개 설명만으로 다시 만든 그래프 생성기, Spraypoint, LP가 Figure 7, 11, 14와 Figure 12의 Spraypoint·8-shortest 곡선을 재현한다. Figure 13은 clique와 hubs가 축소 규모(ToR 192)에서 방향을 재현하고, matchings는 논문 규모(ToR 960)에서만 방향을 재현한다 [측정]. 재현되지 않은 것은 Figure 12의 64-shortest 곡선이다.

브리프 Phase 1 완료 기준과 대조하면 다음과 같다.

| 완료 기준 | 상태 |
|---|---|
| Figure 7, 12가 논문과 같은 모양 | Figure 7 충족. Figure 12는 Spraypoint·8-shortest 충족, 64-shortest 불충족 |
| F.3 (D1 단측 기준) | 12칸 모두 하한을 넘는다. 8칸은 표 값보다 0.05 넘게 높고 ±0.05 안은 4칸이라, 브리프 원래의 양측 ±0.05였다면 8칸이 FAIL이다 |
| Figure 13 축소 규모 방향 | clique·hubs 충족. matchings는 축소 규모에서 불충족, 운영자 결정으로 논문 규모에서 충족 |

RNG의 모든 우위는 LP의 최적 분할을 가정한다. ECMP 균등 분할로 계산하면 RNG는 Figure 13의 세 패턴 모두에서 모든 f에 대해 fat-tree보다 나쁘다. 논문 규모 matchings에서 RNG의 ECMP r은 LP의 6.7–12.1배다 [측정, U6, U6b]. Phase 3의 RQ4가 이 차이를 다룬다.

## 남은 차이

원인을 측정으로 확인한 것과 추론한 것, 풀지 못한 것을 나눈다.

- **Figure 7 p=16** [원인 측정, 해석은 추론]: 3홉 이내 비율 0.9379–0.9381은 처음 정한 0.920 ± 0.015의 상한 0.935를 넘는다. 나중의 픽셀 판독값 0.925를 기준으로 하면 허용 범위에 들어오지만 원래 판정을 유지했다. 이 값은 (|WP0| + |WP1|)/(n − 1)과 같아서 노드당 서로 다른 이웃 수가 정한다 [측정]. 논문 그래프의 이웃 수가 평균 약 62였다는 것은 추론이다. ShuffleBox가 0.9253을 내지만 그 내부 배선은 두 방식을 측정한 뒤에 골랐으므로 독립 증거가 아니다.
- **Figure 12 64-shortest** [풀지 못함]: 중앙값이 17로 논문 34.4의 절반이다. Yen 알고리즘의 첫 홉이 17개 정도로 묶이는 것은 측정했다. 동점 규칙을 균등으로 바꾸면 35가 나오지만 그때는 8-shortest가 어긋난다. 두 곡선을 함께 맞추는 규칙은 찾지 못했다.
- **D1 한 칸** [원인 측정]: configuration model 그래프에서 F.3 한 칸이 0.578로 기준 0.58에 0.002 모자란다. 기본 그래프는 12칸 모두 넘는다.
- **Figure 13 matchings 축소 규모** [원인 측정]: ToR 192에서 방향이 뒤집혔다. fat-tree pod가 8개뿐이고, RNG는 d=16에서 3:1을 맞추려면 p/d=0.63이 필요하다. 축소 규모 RNG는 LP로 3.136이라 3:1 설계 목표도 넘는다. 논문 규모에서는 교차가 0.343으로 돌아온다(논문 약 0.39). 이 재실행은 독립 시험이 아니다. 행렬 3개 진단에서 교차 약 0.37을 먼저 본 뒤, 곡선 허용 오차 0.15와 fat-tree pod 크기(ToR 24개)를 정했다. pod당 ToR 96개면 RNG가 matchings에서 한 번도 이기지 못한다 [측정]. 논문은 pod 크기를 밝히지 않는다. ToR 24개 pod는 논문의 스위치 수와 fat-tree 곡선에 맞는다 [추론].
- **Figure 11 LP의 일정한 낮은 쪽 편차** [추론]: 끝난 19점이 판독값보다 평균 0.05 낮고, h=1 한 점은 0.100으로 ±0.1을 0.0001 넘는다. 우리 기본점(U4 3.274, U8 3.273)이 논문 본문 값 3.25보다 높으므로 그림 판독이 약 0.05 높게 읽혔을 가능성이 크다. matching 수(점당 2개 대 논문 100개)와 그래프 생성기(configuration model이면 +0.017)도 일부를 설명한다.
- **Figure 11의 빠진 점** [원인 추론]: n=3000, n=4000, h=16은 LP가 1시간 안에 수렴하지 않았다. 멈춘 시점의 primal-dual gap은 n=3000·4000에서 0.53·0.72로 수렴과 거리가 멀다. 다른 실행과 CPU를 나눠 쓴 탓으로 보지만 측정하지 않았다. 브리프 7절은 LP가 예산을 넘으면 멈추고 축소안을 내라고 한다. 축소안은 아래 "Phase 2·3에 넘기는 것"에 적는다.

## 결과를 본 뒤 정하거나 바꾼 기준

아래 기준은 데이터를 본 뒤에 정했거나 바꿨다. 통과 기준 107개 PASS에 그대로 들어 있다.

| 기준 | 무엇을 봤나 | 근거 |
|---|---|---|
| S2 ECMP 9.9 ±1.0 | 10개 중 최악값 12.2를 본 뒤 행렬별 값으로 바꿨다. 외부 구현의 9.9가 순열 하나의 값이라는 근거가 있다 | `.audit/u4.tsv` 07:41:23Z |
| 엔트리 수 허용 범위 | 한 번 측정한 뒤 정했다 | `.audit/u3.tsv` 07:46:38Z |
| 축소 규모 f=1 matchings ±0.2 | RNG 3.14를 본 뒤 정했다 | `.audit/u6.tsv` 09:39:16Z |
| 논문 규모 matchings 곡선 ±0.15, 24-ToR pod | 진단 실행의 교차 약 0.37과 96-ToR pod 실패를 본 뒤 정했다 | `.audit/u6.tsv` 10:51:32Z |
| Figure 11 h 패널 "내려가다 평평" | h=16을 잃은 뒤 정했다 | `notes/u8.md` |
| ShuffleBox 내부 배선 xor | transpose(0.919)와 xor(0.925)를 측정한 뒤 골랐다 | `decisions.tsv` 07:53:37Z |

## 재현 표

값은 seed 평균이고 대괄호는 [최소, 최대]다. 논문 값은 그림 판독(`phase0/paper-unknowns.md` 10절)이거나 본문이다.

| 그림 | 지표 | 논문 | 재현 | 판정 | 설정 차이 | 실험 |
|---|---|---|---|---|---|---|
| Fig 7 | p=2 경로 길이 누적 1/2/3/4홉 | 0.00/0.06/0.19/1.00 | 0.001/0.064/0.192/1.000 | 일치 | 없음 | [u2-path-length](../docs/experiments/u2-path-length.md) |
| Fig 7 | p=16 경로 길이 누적 3홉 | 0.920 ± 0.015 (최초 기준), 0.925 (후속 픽셀 판독) | 0.938, ShuffleBox 0.9253, configuration model 0.9256 | 최초 기준 초과, 후속 판독과 0.013 차이 | 그래프 생성기 | [u2-path-length](../docs/experiments/u2-path-length.md), [u7-path-length](../docs/experiments/u7-path-length.md) |
| Fig 7 보조 | p=4 경로 길이 1/2/3/4홉 | 모델 0.1/6.4/25.6/67.9% | 0.10/6.31/25.63/67.97% | 일치 | 외부 구현도 같은 값 | [u2-path-length](../docs/experiments/u2-path-length.md) |
| Fig 11 | 기본점 LP, matching 10개 최악값 | 본문 3.25, 그림 약 3.3 | 3.274 [3.270, 3.278] | 일치 | 논문은 matching 100개 | [u4-oversub-l](../docs/experiments/u4-oversub-l.md) |
| Fig 11 | 모델 곡선 d/p/h 패널 | 판독값 | 최대 오차 0.004/0.008/0.014 | 일치 | §7.3의 σ5, 음수 항 0 처리 | [u5-figure11-model](../docs/experiments/u5-figure11-model.md) |
| Fig 11 | 모델 곡선 n 패널 | 판독값 | §7.3 모델은 최대 0.136 어긋남, 각주 7 근사식은 0.008 | 근사식과 일치 | 그림의 n 패널은 각주 7 근사식으로 보임 [추론] | [u5-figure11-model](../docs/experiments/u5-figure11-model.md) |
| Fig 11 | LP 곡선 n/d/p/h 패널 최대 편차 | 판독값 | 0.093/0.070/0.056/0.100 | 방향 일치, h 패널 FAIL 0.0001 초과 | matching 점당 2개, n 2000·h 8까지 | [u8-figure11-lp](../docs/experiments/u8-figure11-lp.md) |
| Fig 11 | 모델 7.3 대 LP 최대 오차 n/d/p/h | 논문 자신의 모델 대 RNG 차이 0.10/0.09/0.08/0.21 | 0.056/0.068/0.093/0.167 | 논문과 같은 수준 | h에서 모델이 3.19로 평평해지고 LP는 3.03까지 내려간다 | [u8-figure11-lp](../docs/experiments/u8-figure11-lp.md) |
| Fig 12 | Spraypoint min cut 중앙값 | 58.6 | 59 | 일치 | configuration model은 57 | [u3-min-cut](../docs/experiments/u3-min-cut.md) |
| Fig 12 | 8-shortest 사분위 | 4.4/4.9/5.5 | 4/5/5 | 일치 | 쌍 2만 개 표본 | [u3-min-cut](../docs/experiments/u3-min-cut.md) |
| Fig 12 | 64-shortest 사분위 | 33.0/34.4/35.9 | 16/17/18.7 | 불일치 | k-shortest 동점 규칙 미상 | [u3-min-cut](../docs/experiments/u3-min-cut.md), [u3-k-ties](../docs/experiments/u3-k-ties.md) |
| F.3 | 12칸, 재현 중앙값 ≥ 표 값 − 0.05 (D1) | 표 | 12/12 통과 | 하한 충족. 8칸은 표보다 0.05 넘게 높음 | p=0 행은 p=4의 비인접 쌍으로 측정. p>0 행은 L에서 모델 유효 구간 밖 | [u3-min-cut](../docs/experiments/u3-min-cut.md) |
| §3 | 8-shortest 라우터당 엔트리, n=10K | 약 320K | 315,712 | 일치 | 스위치 한도 4–16K의 20–80배 | [u3-table-size](../docs/experiments/u3-table-size.md) |
| §5 | Spraypoint ECMP 그룹 메모리, n=10K, h=2 | 미리 정한 d^h 그룹이면 h·d^h ≈ 8K | 목적지별 그룹 방식으로 16,697 | 목적지별 방식은 16K 한도를 넘는다 | 논문은 n이 클 때 d^h 그룹 방식(2·64² = 8,192)을 쓴다고 쓴다 [논문 §5, p.5]. d^h 방식은 구현하지 않았다 | [u3-table-size](../docs/experiments/u3-table-size.md) |
| Fig 13 | clique 교차 f | 0.171 (판독값 보간) | 0.351 | 방향 일치, 교차는 약 2배 늦음 | ToR 192, fat-tree pod 8개 | [u6-figure13](../docs/experiments/u6-figure13.md) |
| Fig 13 | hubs 교차 f | 0.123 (판독값 보간) | 0.205 | 방향 일치, 교차는 약 2배 늦음 | 같음 | [u6-figure13](../docs/experiments/u6-figure13.md) |
| Fig 13 | matchings 교차 f, 축소 규모 | 약 0.39 | 교차 없음 | 역전, 원인 측정 | ToR 192, fat-tree pod 8개 | [u6-figure13](../docs/experiments/u6-figure13.md) |
| Fig 13 | matchings 교차 f, 논문 규모 | 약 0.39 | 0.343 | 일치 | ToR 960, RNG p=13 LP, fat-tree 24-ToR pod 경계 하한식. 곡선 최대 편차 fat-tree 0.050, RNG 0.102 | [u6b-matchings-paper](../docs/experiments/u6b-matchings-paper.md) |
| Fig 13 | clique에서 RNG가 낮은 폭, 최대 / f=1 | 41.5% / 29.5% ("최대 30%") | 29.1% / 18.5% | 작음 | fat-tree pod 8개라 fat-tree f=1이 2.64 (논문 2.92) | [u6-figure13](../docs/experiments/u6-figure13.md) |
| Fig 14 | 막대 30개 | 판독값 | 최대 오차 0.13%p | 일치 | 모델 산술, LP 아님 | [u5-figure14](../docs/experiments/u5-figure14.md) |

## 논문에 없는 발견

- **ECMP 균등 분할은 LP보다 훨씬 나쁘다.** L 기본점에서 RNG의 ECMP r은 11.68로 LP의 3.57배다. 가장 부하가 큰 링크는 매번 어떤 목적지의 마지막 홉이고, 그 부하의 4분의 3이 인접 ToR 쌍에서 온다 [측정, U4]. Figure 13에서 RNG는 ECMP 기준으로 세 패턴 모두 모든 f에서 fat-tree보다 나쁘다. 논문 규모 matchings에서는 ECMP r이 LP의 6.7–12.1배다. fat-tree는 LP와 ECMP가 같다 [측정, U6, U6b]. RNG의 우위는 경로 사이 분할이 최적일 때만 나온다. H3과 RQ4의 출발점이다.
- **1:1 설계점 대부분에 LP 확인이 없다.** §7.4 절차가 고르는 1:1 RNG는 6개 중 4개가 논문 Figure 11의 n 범위(500–4000) 밖이다 [측정, U5]. 우리 LP는 n 500–2000까지만 확인했으므로 LP 확인이 없는 설계점은 더 많다. RQ3의 1:1 절감(20%, 최대 규모 8.5%)은 LP로 다시 확인해야 한다.
- **Figure 13 설계의 최소 p는 13이다.** Phase 0 기록의 14를 고친다 [측정, U5]. p를 64로 올려도 저-f matchings의 열세(fat-tree 대비 약 0.4)는 그대로다. 열세는 p 선택이 아니라 구조에서 온다 [측정, U6b].
- **h에 대한 모델의 한계를 LP로 확인했다.** 모델 7.3은 h ≥ 2에서 약 3.19로 평평하고, LP는 h=4에서 3.075, h=8에서 3.026이다. 모델이 r을 0.12–0.17 과대평가한다 [측정, U8]. 논문 그림에도 같은 차이(모델 3.20 대 RNG 3.06)가 있으므로 새 발견은 아니다.
- **ShuffleBox 그래프는 uplink의 약 3%를 잃는다.** 같은 두 ToR 사이의 두 번째 경로는 합쳐지고, 자기 ToR로 돌아오는 경로는 쓰이지 않는다. 평균 차수로 나눈 스펙트럴 갭은 random regular와 같다 [측정, U7].

## 결정

| 결정 | 내용 | 근거 |
|---|---|---|
| D1 | F.3 단측 기준 | 운영자, Phase 0 |
| D6 | S1–S6 기본값, S2·S3 두 해석 플래그 | 운영자, Phase 0. L 규모에서 플래그는 테이블을 바꾸지 않았다 |
| 기본 그래프 | random regular. configuration model과 ShuffleBox는 민감도 실험 | Figure 7은 이웃 62 쪽, Figure 12는 random regular 쪽, LP는 그 사이. 차이는 r 0.02, min cut 2 |
| L 규모 LP 솔버 | PDLP, 허용 오차 1e-5 | IPX가 1시간 안에 못 끝냄. S2에서 IPX와 상대 3.5e-7 이내 |
| Figure 13 matchings | 논문 규모로 완성. RNG는 LP, fat-tree는 24-ToR pod 경계 하한식 | 운영자, U6 멈춤 |

## 그림

### Figure 7: 경로 길이와 Spraypoint 레벨

Figure 7은 숫자 표로만 재현했다. 레벨 구조는 [Spraypoint 페이지](../docs/routing/spraypoint.md)의 그림에 있다. p=16 차이를 만드는 노드당 이웃 수 분포는 아래와 같다.

![그래프 생성기별 노드당 이웃 수](../docs/topologies/figures/degree-histogram.svg)

### Figure 11: oversubscription, 모델과 LP

실험: [u5-figure11-model](../docs/experiments/u5-figure11-model.md), [u8-figure11-lp](../docs/experiments/u8-figure11-lp.md)

![Figure 11 모델 곡선과 각주 7 근사식](figures/u5-figure11-model.svg)

![Figure 11 LP 곡선, 모델, 논문 판독값](figures/u8-figure11.svg)

### Figure 13: 트래픽 패턴별 RNG 대 fat-tree

실험: [u6-figure13](../docs/experiments/u6-figure13.md)(ToR 192), [u6b-matchings-paper](../docs/experiments/u6b-matchings-paper.md)(ToR 960)

![Figure 13 축소 규모, LP와 ECMP](figures/u6-figure13.svg)

![Figure 13 matchings 논문 규모, pod 크기와 p 민감도](figures/u6b-matchings-paper.svg)

### Figure 14: 3-tier fat-tree 대비 스위치 절감

실험: [u5-figure14](../docs/experiments/u5-figure14.md)

![Figure 14 막대 30개와 논문 판독값](figures/u5-figure14.svg)

## 다시 돌리는 법

```bash
uv sync
uv run pytest
uv run rnglab run experiments/<실험>.yaml   # results/<실험>/<run>/에 config, seed, commit, 로그, result.json
uv run python scripts/gates.py              # 모든 통과 기준을 PASS/FAIL로 출력
```

L 규모 실험은 오래 걸린다. U3 min cut은 6코어에서 약 34분, U4 LP는 8코어에서 약 41분, U6 Figure 13은 16코어에서 약 54분, U6b 논문 규모 matchings는 16코어에서 약 80분, U8 Figure 11 LP는 8코어에서 약 2시간이다. PDLP LP를 여러 개 동시에 돌리면 메모리 대역폭을 나눠 써서 한 건이 단독 실행보다 최대 5배 느려진다.

## Phase 2·3에 넘기는 것

- `rnglab.shufflebox.lost_arcs()`는 포트, ShuffleBox, 패널 장애를 끊기는 arc 집합으로 바꾼다. Phase 2 상관 장애에 쓴다. Phase 2 P2-U0에서 `lost_links()`로 바뀌었다(`phase2/PLAN.md` 1절).
- fat-tree의 r은 pod 경계 하한식으로 어떤 규모에서도 닫힌 형태로 나온다.
- RNG LP는 스프레이 열이 d × 수요 쌍 수만큼 생긴다. clique(1)은 n=960에서 약 5,900만 열이라 풀 수 없다.
- 열린 항목:
  - Figure 11의 n=3000·4000, h=16 LP. 축소안은 둘이다. 기계를 단독으로 쓰고 시간 제한을 늘리는 안, 또는 matching 1개와 허용 오차 1e-4로 줄이는 안이다. 브리프 7절에 따라 운영자가 고른다.
  - Figure 12의 ECMP 최단 경로 비교군. 브리프 Phase 1 3번에 있는데 만들지 않았다. 임의 그래프용 최단 경로 `Routing`이 있으면 min cut 코드는 그대로 쓴다.
  - 64-shortest 동점 규칙, 논문 fat-tree의 pod 크기, Spraypoint의 d^h 그룹 방식 구현.
