# Phase 2 보고: 장애와 증설

- 작성일: 2026-12-08
- 범위: 브리프 4절 Phase 2의 1–4번. 계획은 `PLAN.md`, 단위별 기록은 `notes/u*.md`.
- 상태: 완료. 전체 통과 기준 133/149 PASS. Phase 2의 FAIL 10건과 그 원인은 "남은 차이"에 있다. Phase 3 전 운영자 확인 대기.

## 설정과 토폴로지

실험별 설정은 [실험 페이지](../docs/experiments/README.md)에, 그래프 구조와 라우팅은 [토폴로지 페이지](../docs/topologies/README.md)에 있다. Phase 2가 쓴 것은 다음과 같다.

| 실험 | 토폴로지 | 라우팅 | 트래픽 |
|---|---|---|---|
| [p2u1-link-failures](../docs/experiments/p2u1-link-failures.md) | [random regular RNG](../docs/topologies/rng-random-regular.md) n=960 d=64 대 [fat-tree](../docs/topologies/fat-tree.md) 24-ToR pod 40개. clique/hubs는 축소 설계 C(ToR 384) | [Spraypoint](../docs/routing/spraypoint.md) p=13 h=2, [ECMP 최단 경로](../docs/routing/shortest-path.md) | f=1 matchings, clique |
| [p2u1b-pod-size](../docs/experiments/p2u1b-pod-size.md) | fat-tree ToR 960, pod당 ToR 12·24·48·96 | ECMP 최단 경로 | f=1 matchings |
| [p2u2-correlated-failures](../docs/experiments/p2u2-correlated-failures.md) | [ShuffleBox RNG](../docs/topologies/rng-shufflebox.md) n=960 d=64 방 10개 대 fat-tree 24-ToR pod 40개 | Spraypoint p=13 h=2, ECMP 최단 경로 | f=1 matchings |
| [p2u3-curves](../docs/experiments/p2u3-curves.md), [p2u3-lp](../docs/experiments/p2u3-lp.md) | 증설 중인 ShuffleBox RNG, 방 10개 × ToR 100개 중 방 1–5 | Spraypoint p=4 h=2 | 순열 |

모든 장애 실험은 장애 뒤 라우팅을 같은 빌더로 다시 만든다. 링크 상태 프로토콜이 다시 수렴한 상태를 뜻한다. r는 LP(최적 분할)와 ECMP(균등 분할) 둘 다 잰다.

![ShuffleBox 방과 패널, 장애 단위](../docs/topologies/figures/shufflebox-plant.svg)

## RQ2 답

**랜덤 링크 장애.** 발표의 두 주장 중 하나만 재현된다. RNG는 매끄럽게 나빠지고 슬라이드와 맞는다(matchings, 링크 30% 장애에서 1.067 대 1.06). fat-tree의 값이 RNG보다 넓게 흩어진다는 것도 재현된다(띠 폭 8.5–15배). 그러나 fat-tree가 평균에서 더 나빠진다는 것은 우리 fat-tree에서 재현되지 않는다. 30%에서 fat-tree 1.06, RNG 1.067이다 [측정].

원인은 fat-tree의 병목 크기다. LP 기준 fat-tree의 r는 가장 나쁜 pod에 남은 aggregation–spine uplink가 정한다(상태 164개 모두). 우리 fat-tree는 pod 하나가 uplink 512개를 묶어서 무작위 장애가 고르게 퍼진다. pod를 작게 하면 슬라이드에 가까워진다. pod당 ToR 12(uplink 256)에서 1.108이고, 확률 모형은 pod당 ToR 약 8–9에서 슬라이드 8점을 0.009 이내로 맞춘다 [측정][추론]. 발표에 쓰인 fat-tree는 우리 것보다 병목 묶음이 작았던 것으로 보인다.

**상관 장애(H5).** 실행 전에 정한 규칙으로 H5는 r 기준에서 기각된다. RNG의 ShuffleBox와 트렁크 장애는 같은 수의 무작위 링크 장애와 r가 같다(차이 +0.2%p 이하). fat-tree의 aggregation과 spine 장애는 무작위보다 r를 20.6–382.6%p 더 올린다 [측정]. 단일 장비 하나로 비교해도 같다. ShuffleBox 하나는 r를 0.5% 올리고, aggregation 스위치 하나는 5.2% 올린다.

대신 RNG에는 fat-tree에 없는 가용성 위험이 있다. 패널 하나가 장애 나면 그 방의 ToR 96개가 살아 있는데도 링크를 모두 잃고, 살아 있는 수요의 19.3%가 고립된다. fat-tree의 단일 단위 장애는 아무 쌍도 고립시키지 않는다 [측정]. 이 손실은 r에 잡히지 않는다.

**ECMP.** 위 결론은 모두 LP의 최적 분할을 가정한다. ECMP 균등 분할로는 RNG가 장애 없이도 r 21.3으로 LP의 7.2배다. fat-tree ECMP는 장애 1%에서 이미 1.6–2.6배로 뛴다 [측정]. 두 토폴로지의 장애 내성 비교는 분할 방식에 따라 결론이 뒤집힌다.

**증설.** Figure 15(매칭된 uplink 비율)와 Figure 18(β*)은 재현된다. Figure 16(증설 중 oversubscription)은 모양은 맞지만 t ≥ 0.25에서 우리 LP가 3.05–3.20으로 평평하고 논문은 3.27에서 3.56으로 오른다 [측정]. 논문은 Figure 16의 d를 밝히지 않는다.

재배선 비용은 논문에 없는 측정이다. 방 R을 열 때 살아 있는 링크의 1/R을 다시 연결한다(방 2–5에서 50.1%, 33.5%, 25.0%, 20.0%). 한꺼번에 빼면 r가 방 2에서 3.06에서 6.63으로 뛰고, 8분의 1씩 나누면 0.15–0.30만 오른다. 재배선이 끝나면 r는 전과 같거나 낮다 [측정].

## 완료 기준 대조

| 브리프 Phase 2 | 상태 |
|---|---|
| 1. 랜덤 링크 장애에서 발표 그래프 재현 | RNG 곡선과 fat-tree 분산은 재현. fat-tree 평균은 재현 안 됨, 원인 측정(pod 병목 크기) |
| 2. 노드, ShuffleBox, 패널, 방 단위 장애 | 모두 측정. ShuffleBox 안의 c-port 트렁크와 fat-tree의 aggregation, spine, pod도 측정 |
| 3. 장애 뒤 쌍별 min cut 분포 | 측정. 링크 약 10% 장애에서 RNG 분포가 약 5경로 왼쪽으로 이동 |
| 4. Figure 15–18 재현과 재배선 비용 | Figure 15, 18 재현, Figure 16 부분 재현. 재배선 비용 측정 |
| 완료 기준: 장애 모델별 r 분포(평균, 최소, 최대) 표와 그림 | 아래 표와 그림. 전체 표는 [P2-U2 노트 5절](notes/u2.md#5-r-분포) |

## 장애 모델별 r 분포

f=1 matchings, LP r, trial 3개의 평균 [최소, 최대]. "차이"는 같은 수의 링크를 무작위로 끊은 경우보다 r를 얼마나 더 올렸는지다(r0 대비 %p). 실험: [p2u2-correlated-failures](../docs/experiments/p2u2-correlated-failures.md).

| 토폴로지 | 장애 단위 | 단위 수 | 잃은 링크 | LP r | 무작위 링크 r | 차이 | 고립 수요 |
|---|---|---|---|---|---|---|---|
| RNG | 장애 없음 | 0 | 0 | 2.965 [2.963, 2.966] | | | 0 |
| RNG | ShuffleBox | 1 | 0.4% | 2.979 [2.978, 2.980] | 2.979 | −0.0 | 0 |
| RNG | ShuffleBox | 26 | 10.0% | 3.352 [3.337, 3.368] | 3.350 | +0.1 | 0 |
| RNG | ShuffleBox | 52 | 19.8% | 3.845 [3.837, 3.859] | 3.840 | +0.2 | 0 |
| RNG | 트렁크(링크 32) | 96 | 10.0% | 3.350 [3.348, 3.353] | 3.351 | −0.0 | 0 |
| RNG | 트렁크 | 192 | 20.0% | 3.855 [3.853, 3.858] | 3.848 | +0.2 | 0 |
| RNG | 패널 | 1 | 18.9% | 3.144 [3.138, 3.149] | 3.786 | −21.7 | 19.3% |
| RNG | ToR | 48 | 9.8% | 3.060 [3.056, 3.064] | 3.338 | −9.4 | 0 |
| fat-tree | 장애 없음 | 0 | 0 | 3.000 | | | 0 |
| fat-tree | aggregation | 1 | 0.16% | 3.156 [3.067, 3.200] | 3.020 | +4.5 | 0 |
| fat-tree | aggregation | 64 | 10.0% | 4.061 [4.000, 4.182] | 3.444 | +20.6 | 0 |
| fat-tree | aggregation | 128 | 20.0% | 4.978 [4.800, 5.334] | 3.902 | +35.9 | 0 |
| fat-tree | spine | 64 | 10.0% | 5.069 [5.069, 5.069] | 3.467 | +53.4 | 0 |
| fat-tree | spine | 128 | 20.0% | 15.361 [15.208, 15.516] | 3.883 | +382.6 | 0 |
| fat-tree | pod | 4 | 10.0% | 3.000 [3.000, 3.000] | 3.413 | −13.8 | 0 |

- 노드째 죽는 단위(ToR, 방, pod)와 패널은 차이가 음수다. 죽거나 고립된 ToR의 수요가 r 계산에서 빠지기 때문이고, 성능이 좋아졌다는 뜻이 아니다. 죽은 수요와 고립 수요는 따로 센다.
- fat-tree spine 128개는 링크로 20%지만 spine의 80%다. 극단적인 경우다.
- ShuffleBox 슬롯 순서를 transpose로 바꿔 trial 하나를 다시 풀어도 차이는 +0.05/+0.56%p, 패널 고립은 19.27%다. 판정은 슬롯 순서에 좌우되지 않는다 [측정, [P2-U2 노트 8절](notes/u2.md#8-shufflebox-슬롯-순서xor-대-transpose)].

## 남은 차이

원인을 측정한 것과 추론한 것을 나눈다.

- **P2-U1 방향과 값 5건** [원인 측정, 슬라이드 쪽 해석은 추론]: fat-tree 평균이 슬라이드보다 낮다(1.06 대 1.15). LP 기준 fat-tree r가 가장 나쁜 pod의 남은 uplink로 정해지는 것은 측정했다. 발표의 fat-tree가 pod당 ToR 약 8–9개였다는 것은 추론이다. RNG clique/hubs는 축소 설계(d=32)라 슬라이드보다 0.042 높다.
- **P2-U1b 순서 1건** [원인 측정]: uplink 1,024와 2,048 곡선이 0.004 이내에서 뒤바뀐다. matchings가 일부 쌍을 같은 pod 안에 남겨 pod마다 바깥 수요가 다르다.
- **P2-U3 Figure 15 최저점 1건** [원인 측정]: 방 2가 열린 뒤 최저점이 seed 하나에서 0.894로 기준 0.9에 0.006 모자란다. 자기 루프 때문이다.
- **P2-U3 Figure 16 3건** [원인 일부 측정]: t ≥ 0.25에서 LP가 평평하다. 우리 그래프는 방이 늘 때마다 서로 다른 이웃이 늘어 n 증가를 상쇄한다(n=100에서 15, n=400에서 52). 1단계 직후의 큰 값은 링크가 14개뿐인 새 ToR이 정한다. 논문이 d를 밝히지 않아 더 좁힐 수 없다.

## 결과를 본 뒤 정하거나 바꾼 것

| 항목 | 무엇을 봤나 | 근거 |
|---|---|---|
| P2-U1 장애 표본 8개 → 5개 | 17건을 돌린 뒤 예상 시간 5–7시간을 보고 줄였다. 통과 기준은 그대로 | `.audit/p2u1.tsv` |
| P2-U1 정규화 동점 처리 버그 수정 | 실행 뒤 고쳤다. 저장된 실행도 (a)를 골랐으므로 결과는 같다 | `5c0d16c`, `b0bb825` |
| P2-U1b 하한에 같은 pod 안 쌍의 컷 추가 | 첫 실행에서 LP가 하한보다 5.5% 높은 상태를 본 뒤 더했다. 실패한 실행도 남겼다 | `.audit/p2u1b.tsv` |
| P2-U2 2% 크기 장애 제외 | 시간 예산 때문에 실행 중에 뺐다. 판정 규칙의 두 대역(10%, 20%) 밖이다 | `7b1667b` |
| P2-U3 배선 transpose, 트렁크 lane_pair | 네 조합을 Figure 15에 맞춰 시험한 뒤 골랐다. 그래서 Figure 15 통과는 이 선택의 독립 증거가 아니다 | `.audit/p2u3.tsv` 20:04:53Z |

통과 기준 자체는 네 단위 모두 전체 실행 전에 커밋했다(P2-U1 `b412570`, P2-U1b `1b06c66`, P2-U2 `69ef7b0`, P2-U3 `461995b`).

## 그림

### 랜덤 링크 장애와 발표 슬라이드

실험: [p2u1-link-failures](../docs/experiments/p2u1-link-failures.md)

![랜덤 링크 장애, RNG 대 fat-tree와 발표 슬라이드](figures/p2u1-link-failures.svg)

### fat-tree pod 크기 민감도

실험: [p2u1b-pod-size](../docs/experiments/p2u1b-pod-size.md)

![fat-tree pod 크기별 랜덤 링크 장애 곡선](figures/p2u1b-pod-size.svg)

### 상관 장애와 장애 뒤 min cut

실험: [p2u2-correlated-failures](../docs/experiments/p2u2-correlated-failures.md)

![상관 장애 단위별 r와 min cut 분포](figures/p2u2-correlated-failures.svg)

### 증설: Figure 15, 16, 18

실험: [p2u3-curves](../docs/experiments/p2u3-curves.md), [p2u3-lp](../docs/experiments/p2u3-lp.md)

![Figure 15 매칭된 uplink 비율](figures/p2u3-figure15.svg)

![Figure 16 증설 중 oversubscription](figures/p2u3-figure16.svg)

![Figure 18 β*(α)](figures/p2u3-figure18.svg)

## 결정

| 결정 | 내용 | 근거 |
|---|---|---|
| 링크 용량 | `Topology.arc_capacity`를 넣었다. fat-tree 병렬 링크와 부분 장애를 표현한다 | P2-U0. Phase 1 통과 기준 113행이 그대로다 |
| clique/hubs 축소 설계 | 설계 C(64포트, 24-ToR pod 16개, RNG n=384 d=32 p=10) | pod가 가장 많고 spine–pod 배선이 고르다 |
| P2-U1 역전 | 발견으로 기록하고 pod 크기 민감도를 더한다 | 운영자 |
| ShuffleBox 배선 기본값 | 코드 기본값은 xor로 둔다. 새 실험은 `wiring`을 명시한다 | 기본값을 바꾸면 기존 실험을 다시 돌릴 때 결과가 조용히 달라진다. 근거는 transpose 쪽이 더 강하다(Figure 15 모양) |

## Phase 3에 넘기는 것

- **분할 방식이 결론을 바꾼다.** LP에서는 RNG가 장애에 강하고 fat-tree의 aggregation·spine 장애가 치명적이다. ECMP에서는 RNG가 장애 없이도 LP의 7배다. Phase 3의 transport 축(QP 수, flowlet, packet spray)이 이 사이 어디에 놓이는지가 RQ4다.
- **RNG의 상관 장애 위험은 패널이다.** 패널 하나가 방 하나를 고립시킨다. AI 학습 잡이 방을 걸쳐 배치되면 잡 전체가 멈출 수 있다.
- **fat-tree 비교는 pod 크기에 민감하다.** RQ3·RQ4의 rail-optimized fat-tree도 병목 묶음 크기를 명시하고 민감도를 함께 보고한다.
- 장애 뒤 960-ToR fat-tree의 라우팅은 다른 ToR을 거쳐 내려갔다 올라가는 경로를 얻는다. 테이블은 두 배 넘게 커지지만 r는 그대로다 [측정, P2-U1].

## 다시 돌리는 법

```bash
uv sync
uv run pytest
uv run rnglab run experiments/<실험>.yaml
uv run python scripts/gates.py
uv run python scripts/docs_experiments.py --check
```

P2-U1은 8코어에서 약 4.2시간(다른 실행과 동시), P2-U2는 6코어에서 136분, P2-U3 LP는 6코어에서 2시간 38분, P2-U1b는 몇 분이다.
