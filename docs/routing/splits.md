# 경로 분할 (균등, LP, 가중치)

라우팅은 각 스위치가 목적지로 보낼 수 있는 next hop을 정한다. 경로 분할은 그 후보마다 트래픽을 얼마나 보낼지 정한다. 같은 Spraypoint 표에서도 출발 ToR이 어느 이웃에 얼마나 뿌리느냐에 따라 가장 바쁜 링크와 collective 완료 시간이 달라진다.

- 코드: [`oversub.py`](../../src/rnglab/oversub.py)의 `Split`, `even_split`, `lp_split`, `split_load`. 스위치가 직접 계산하는 가중치는 [`local_weights.py`](../../src/rnglab/local_weights.py), 패킷 시뮬레이터로 넘기는 코드는 [`htsim_export.py`](../../src/rnglab/htsim_export.py)와 [`graph_switch.cpp`](../../third_party/uet-htsim/overlay/graph_switch.cpp)
- 쓰는 토폴로지와 라우팅: [RNG](../topologies/rng-random-regular.md)의 [Spraypoint](spraypoint.md), [all-rail tree와 per-rail Clos](../topologies/rail-fat-tree.md)의 [최단 경로](shortest-path.md)
- 비교 상대: 같은 경로 집합의 even split과 LP split. 패킷 단위 선택은 [uet-htsim GraphSwitch](htsim.md)
- 코드 동작을 설명하는 문장의 근거는 위에 링크한 소스 파일이다. 논문, 측정, 추론에는 태그를 단다.

## 어느 링크에 얼마를 보내나

`Split.spray`는 출발지 s와 목적지 t마다 s의 각 이웃으로 보내는 몫이다. `Split.point`는 목적지 t와 현재 스위치 u마다 next hop으로 보내는 몫이다. 최단 경로 라우팅은 출발지부터 point만 쓴다. `split_load`가 주어진 분할대로 수요 행렬을 흘려 링크 부하를 계산한다.

| 분할 | 몫을 정하는 법 |
|---|---|
| ECMP 균등 분할(even split) | 매 홉에서 후보 물리 링크마다 같은 몫을 준다. 같은 이웃으로 병렬 링크가 여러 개면 그 수만큼 받는다. 완성된 경로들의 몫은 홉마다 정한 비율의 곱이다. |
| LP 분할(LP split) | 허용된 경로에서 최대 링크 이용률 r를 최소화한다. `lp_split`은 최적해의 각 spray 행과 point 행을 그 행의 흐름 합으로 나눈다. LP 흐름이 없는 행은 균등하게 둔다. |

pointing DAG에서는 같은 목적지로 가는 패킷이 한 스위치에서 합쳐진다. 이 스위치가 LP의 송출 비율을 지키면 다음 스위치에도 LP가 정한 양이 들어간다. 출발 spray부터 이 계산을 반복하면 목적지별 표로 LP의 arc 흐름을 재현할 수 있다 [추론, `phase3/notes/u5.md` 2절].

## 가중치의 출처

| 논문 이름 | 필요한 정보 | spray와 pointing에 적용하는 규칙 |
|---|---|---|
| oracle weights | 시뮬레이션할 잡의 스위치 수요 행렬 | 그 행렬의 LP split을 두 표에 쓴다. P3-U5의 workload는 한 실행 안에서 단계별 스위치 행렬이 같다. |
| agnostic weights | 스위치별 NIC 용량 | 모든 스위치가 다른 스위치들의 NIC 용량에 비례해 보내는 균등 all-to-all을 한 번 푼다. 그 LP split을 다른 잡에도 그대로 쓴다. |
| shortest weights | 이웃마다 pointing DAG에 남은 홉 수 | 출발 링크의 몫을 `base ** (depth − 최소 depth)`에 비례시킨다. base가 1이면 균등, P3-U9에서 고른 0이면 남은 경로가 가장 짧은 링크끼리 나눈다. |
| hose weights | 남은 홉 수와 출발 ToR의 NIC 용량 C_s(링크 단위) | 가까운 이웃부터 채우되 한 출발 링크가 한 쌍 수요의 1/C_s까지만 받는다. 같은 거리에서는 링크마다 고르게 나눈다. |

시험한 Spraypoint 표에서 한 스위치의 pointing 후보는 모두 목적지까지 남은 홉 수가 같다. 거리로 차등을 줄 수 있는 곳은 서로 다른 레벨에 이웃이 있는 첫 홉이다. 그래서 shortest와 hose는 pointing을 균등하게 둔다. hose의 상한은 출발지 몫에 걸린다. 같은 링크에 다른 스위치에서 온 pointing 트래픽이 더해질 수 있다 [측정, `phase3/notes/u9.md` 2–3절].

## 스위치 표와 정수 가중치

`htsim_export.write_weights`는 이웃의 몫을 병렬 링크 수로 나눈 뒤 링크당 몫에 2¹⁶을 곱해 반올림한다. 출력의 `spray` 행은 `t s v:w …`, `point` 행은 `t u v:w …`다. 양의 몫이 모두 같으면 해당 링크의 가중치는 1이고, 모든 후보가 균등하면 행 자체를 생략할 수 있다. GraphSwitch는 해시를 가중치 합으로 나눈 나머지를 구하고, 누적 가중치가 그 값을 처음 넘는 링크를 고른다. 행을 생략하면 모든 후보의 가중치는 1이다 [측정, `phase3/notes/u5.md` 2절].

[P3-U21](../../phase3/notes/u21.md)에서는 [같은 이웃으로 가는 레인](../topologies/rng-shufflebox.md)이 여러 개일 수 있어 이 구분이 중요하다. 예를 들어 후보 A에 100G 레인 3개, B에 1개가 있으면 레인별 균등 분할은 A에 75%, B에 25%를 보낸다. LP가 A와 B에 각각 50%를 배정했다면 A의 레인당 목표는 1/6, B는 1/2이다. 패킷 실험에는 이 비율을 정수로 반올림한 표를 쓰고, 같은 표로 유체 부하도 다시 계산한다. 실제 패킷 수에는 해시와 재전송이 영향을 준다 [추론, [가중치 재생 코드](../../src/rnglab/experiments/breakout_static.py)].

232-ToR 설계의 균등 spray는 ToR마다 이웃 46개의 그룹 하나를 공유한다. 목적지별로 가중하면 **ToR마다 최대 231개 spray 그룹 × 링크 46개**, pointing은 **최대 231개 그룹 × next hop 4개**다. 이 수는 논리적인 그룹 크기다. 실제 WCMP는 그룹 슬롯을 복제해 가중치를 표현하므로 표현할 수 있는 비율은 슬롯 수에 달렸다 [이 저장소 논문 §9, `paper/sections/09-discussion.tex`] [추론, `phase3/notes/u5.md` 2·5절의 n−1, d, h].

## 같은 설계의 완료 시간

GPU 4,096개, 64포트, ToR 232개, p = d = 46, h = 4다. 값은 마지막 연결의 송신 완료 시간 / NIC 한계 시간이며 seed 평균이다. 첫 행은 정적 계산, 나머지는 UEC NSCC 패킷 측정이다 [측정, `phase3/notes/u5.md` 5–7절, `phase3/notes/u9.md` 5–6절].

| 분할 또는 모드 | ring all-reduce | MoE all-to-all |
|---|---:|---:|
| RNG ECMP even split (유체) | 1.58 | 1.49 |
| RNG 균등 패킷 spray (oblivious) | 1.95 | 1.75 |
| RNG REPS | 1.60 | 1.62 |
| RNG oracle | **1.14** | **1.01** |
| RNG agnostic | 4.84 | 2.62 |
| RNG shortest | 4.84 | 2.68 |
| RNG hose | 1.82 | 1.57 |
| all-rail tree REPS | 1.16 | 1.10 |

이 두 collective 모두에서 트리 수준에 닿은 RNG 모드는 oracle이었다. 균등 all-to-all의 LP는 작은 쌍 수요를 짧은 경로에 몰아도 된다. 실제 ring에서 이웃한 ToR 쌍이 링크 하나 분량보다 많이 보내면 그 직결 링크가 막힌다. p를 4로 낮춰도 oracle은 1.15와 1.01이었다 [측정, `phase3/notes/u5.md` 3·6절, `phase3/notes/u6.md` 2·4절]. 실제 배치에는 같은 ToR을 쓰는 잡들의 합산 행렬이 필요하다. P3-U5에서 행렬마다 LP를 푸는 데 10–82초가 걸렸다. 실행 도중 배치가 바뀌고 새 표를 설치할 때까지의 전환 구간은 측정하지 않았다 [측정, `phase3/notes/u5.md` 8절] [이 저장소 논문 §9].

## 배치와 정밀도를 바꾼 두 실험

같은 4,096 GPU 설계에서 [P3-U15](../../phase3/notes/u15.md)는 다른 서버 배치에서 구한 가중치를 재사용하고, 원래 배치에 없던 경로 선택에는 균등 분할을 썼다. [P3-U16](../../phase3/notes/u16.md)은 현재 배치의 LP 해를 고정하고 정수 배율과 슬롯 수를 바꿨다. 표는 시드마다 실험 조건의 완료 시간을 기준 조건의 시간으로 나눈 뒤 세 값을 평균한 결과다. 1보다 크면 기준보다 느리다 [측정, [원고 부록 C 표 12](../../paper/sections/13-appendix.tex)].

| 실험 조건 | 기준 조건 | ring all-reduce | MoE all-to-all |
|---|---|---:|---:|
| 다른 배치의 LP 가중치 | 균등 spray | 1.5805 | 1.5581 |
| 다른 배치의 LP 가중치 | 현재 배치 oracle | 2.7139 | 2.6946 |
| 현재 배치, 배율 2⁷ | 현재 배치 oracle(2¹⁶) | 1.0066 | 0.9998 |
| 현재 배치, 배율 2⁶ | 현재 배치 oracle(2¹⁶) | 1.0125 | 0.9999 |
| 현재 배치, 그룹당 슬롯 64개 | 현재 배치 oracle(2¹⁶) | 1.0038 | 0.9999 |

다른 배치의 가중치를 쓰면 여섯 실행 모두 균등 spray보다 느렸다. MoE에서 원래 배치에도 있던 ToR 쌍이 새 수요의 99%를 차지했지만, 일부 쌍에 트래픽이 집중됐다. 반면 현재 배치의 가중치를 반올림한 실험은 두 작업 모두 3% 기준을 통과했다. 배율이 64·128일 때 정숫값도 64·128에 이를 수 있다. 따라서 6·7비트 필드에 항상 들어간다는 보장은 없다 [측정, 추론].

마지막 행은 그룹마다 슬롯 수를 64개로 고정하고 남은 슬롯을 소수 부분이 큰 순서로 배분한 별도 실험이다. 슬롯 128개는 유체 모델에서만 확인했다. 이 실험은 링크가 포화에 가까운 순열을 포함하지 않는다 [측정, [P3-U16 설정](../experiments/p3u16-weight-precision.md)].

## 레일 하나에서 가중치가 바꾼 완료 시간

아래 [P3-U11](../../phase3/notes/u11.md) 표는 **같은 시드의 균등 spray Clos 완료 시간**으로 RNG 완료 시간을 나눈 결과다. 시드마다 서버 순서 또는 MoE 그룹을 맞췄다. 각 칸은 세 비율의 평균 [최소, 최대]다. 1보다 작으면 RNG가 먼저 끝났다 [측정].

| 전체 GPU | 작업 | RNG 균등 spray | RNG 작업별 가중치(oracle) |
|---:|---|---:|---:|
| 20,480 | ring all-reduce | 1.464 [1.410, 1.558] | 0.961 [0.945, 0.974] |
| 20,480 | MoE all-to-all | 1.293 [1.230, 1.326] | 0.764 [0.718, 0.797] |
| 81,920 | ring all-reduce | 1.500 [1.493, 1.506] | 0.959 [0.954, 0.963] |
| 81,920 | MoE all-to-all | 1.211 [1.201, 1.228] | 0.699 [0.694, 0.704] |

사전 기준은 각 규모에서 두 작업의 평균이 **각각 1.15 이하**인 것이다. 두 규모 모두 oracle은 통과했고 균등 spray는 초과했다. [20,480 GPU](../experiments/p3u11-packets-20480.md)와 [81,920 GPU](../experiments/p3u11-packets-81920.md) 모두 8개 레일 중 한 레일만 시뮬레이션했다. oracle은 작업의 수요 행렬을 알고 있으며 가중치 계산과 설치 시간은 제외한다 [측정].

### Clos에서 REPS를 쓰면 판정이 달라지나?

[P3-U17](../../phase3/notes/u17.md)은 U11의 RNG 기록을 같은 시드로 새로 실행한 Clos REPS와 짝지었다. 아래 표는 각 열의 분자와 분모를 같은 시드에서 나눈 뒤 평균한 값이다. [NIC 하한 대비 시간](htsim.md) 표의 평균끼리 나누면 이 값과 달라질 수 있다 [측정, [원고 부록 C 표 13](../../paper/sections/13-appendix.tex)].

| 전체 GPU | 작업 | Clos REPS / Clos 균등 | RNG oracle / Clos REPS | RNG 균등 / Clos REPS |
|---:|---|---:|---:|---:|
| 20,480 | ring | 0.993 | 0.968 | 1.475 |
| 20,480 | MoE | 0.945 | 0.809 | 1.369 |
| 81,920 | ring | 1.016 | 0.944 | 1.476 |
| 81,920 | MoE | 0.957 | 0.734 | 1.271 |

Clos REPS를 기준으로 바꿔도 oracle만 1.15 기준을 통과했다. Clos끼리 비교하면 20,480 GPU의 MoE만 사전에 정한 5% 개선 기준에 들었다. 이 경우에도 한 시드의 비율은 0.996으로 차이가 작았다 [측정].

## LP와 재생 부하가 가리키는 범위

[131,072 GPU의 적대적 순열](../../phase3/notes/u12.md)에서는 최적 상태와 함께 LP 흐름의 보정값 `r_feasible`과 실제 홉별 분할을 다시 적용한 `r_split`이 모두 1.0001 이하여야 해당 순열이 통과한다. 정수 증명서의 하한과 재생한 분할의 상한은 최적값을 사이에 둔다. 9개 순열의 구간은 모두 [0.98247, 0.98331] 안에 들어왔다. 이 사후 검산과 별개로 HiGHS가 `Unknown`을 반환한 2개는 사전 규칙대로 미결이다 [측정].

## 장애 뒤 per-rail Clos의 LP split

P3-U10 표의 **Clos LP**는 장애 뒤 다시 구한 같은 최단 경로들에 수요를 최적으로 나눈 값이다. WCMP로 회복할 수 있는 성능의 상한으로 읽는다. 무장애 대비 최악 완료 시간 배수는 링크 하나를 잃었을 때 Clos ECMP 1.333, Clos LP 1.032였고, 랜덤 링크 10%를 잃었을 때는 5.333과 1.600이었다. 장애로 줄어든 leaf uplink 용량은 분할을 바꿔도 돌아오지 않는다 [측정, `phase3/notes/u10.md` 2·4·6절].

## 관련 기록

- [P3-U5 가중치와 패킷 결과](../../phase3/notes/u5.md), [P3-U6 p 탐색](../../phase3/notes/u6.md), [P3-U9 스위치 로컬 가중치](../../phase3/notes/u9.md)
- [P3-U10 장애 뒤 분할](../../phase3/notes/u10.md), [논문 §6 용량](../../paper/sections/06-capacity.tex), [§9 구현 한계](../../paper/sections/09-discussion.tex), [논문 수치의 근거](../../paper/CLAIMS.md)
