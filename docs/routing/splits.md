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

이 두 collective 모두에서 트리 수준에 닿은 RNG 모드는 oracle이었다. 균등 all-to-all의 LP는 작은 쌍 수요를 짧은 경로에 몰아도 된다. 실제 ring에서 이웃한 ToR 쌍이 링크 하나 분량보다 많이 보내면 그 직결 링크가 막힌다. p를 4로 낮춰도 oracle은 1.15와 1.01이었다 [측정, `phase3/notes/u5.md` 3·6절, `phase3/notes/u6.md` 2·4절]. 실제 배치에는 같은 ToR을 쓰는 잡들의 합산 행렬이 필요하다. 행렬마다 LP를 푸는 데 10–82초가 걸렸고, 낡은 가중치로 보내는 구간은 측정하지 않았다 [측정, `phase3/notes/u5.md` 8절] [이 저장소 논문 §9].

## 장애 뒤 per-rail Clos의 LP split

P3-U10 표의 **Clos LP**는 장애 뒤 다시 구한 같은 최단 경로들에 수요를 최적으로 나눈 값이다. WCMP로 회복할 수 있는 성능의 상한으로 읽는다. 무장애 대비 최악 완료 시간 배수는 링크 하나를 잃었을 때 Clos ECMP 1.333, Clos LP 1.032였고, 랜덤 링크 10%를 잃었을 때는 5.333과 1.600이었다. 장애로 줄어든 leaf uplink 용량은 분할을 바꿔도 돌아오지 않는다 [측정, `phase3/notes/u10.md` 2·4·6절].

## 관련 기록

- [P3-U5 가중치와 패킷 결과](../../phase3/notes/u5.md), [P3-U6 p 탐색](../../phase3/notes/u6.md), [P3-U9 스위치 로컬 가중치](../../phase3/notes/u9.md)
- [P3-U10 장애 뒤 분할](../../phase3/notes/u10.md), [논문 §6 용량](../../paper/sections/06-capacity.tex), [§9 구현 한계](../../paper/sections/09-discussion.tex), [논문 수치의 근거](../../paper/CLAIMS.md)
