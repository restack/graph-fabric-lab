# 패킷 시뮬레이션의 경로 선택 (uet-htsim GraphSwitch)

`htsim_graph`는 저장소가 만든 라우팅 표 위에서 패킷을 보낸다. GraphSwitch는 패킷이 들어온 포트와 목적지를 보고 후보 링크를 정한다. 같은 후보에서 한 연결이 경로 하나를 유지할지, 패킷마다 경로를 바꿀지는 송신자가 넣는 엔트로피(path ID)에 달렸다.

- 코드: [`htsim_export.py`](../../src/rnglab/htsim_export.py), [`htsim_collectives.py`](../../src/rnglab/htsim_collectives.py), [`graph_switch.cpp`](../../third_party/uet-htsim/overlay/graph_switch.cpp), [`main_graph.cpp` 옵션](../../third_party/uet-htsim/overlay/main_graph.cpp), [`uec_mp_flowlet.cpp`](../../third_party/uet-htsim/overlay/uec_mp_flowlet.cpp)
- 쓰는 토폴로지와 라우팅: [RNG](../topologies/rng-random-regular.md)의 [Spraypoint](spraypoint.md), [fat tree](../topologies/fat-tree.md)와 [all-rail tree 및 per-rail Clos](../topologies/rail-fat-tree.md)의 [최단 경로](shortest-path.md)
- 비교 상대: 같은 행렬의 [균등 분할과 LP 분할](splits.md), 실행에서 기록한 경로에 max-min으로 대역폭을 나눈 유체 완료 시간
- 코드 동작을 설명하는 문장의 근거는 위에 링크한 소스 파일이다. 논문, 측정, 추론에는 태그를 단다.

## Routing에서 GraphSwitch 표까지

`write_graph(path, topo, routing, hosts)`는 출력 파일에 아래 순서로 쓴다. Spraypoint의 WP·IR·OR 레벨과 최단 경로의 거리로 Python 빌더가 이미 `next_hop`을 골랐다. 파일에는 그 결과를 써서 시뮬레이터가 레벨을 다시 계산할 필요가 없다 [측정, `phase3/notes/u3.md` 3절].

| 그래프 파일의 행 | 의미 |
|---|---|
| `htsim-graph 1`, `switches n`, `first_hop`, `max_switch_hops k` | 형식, 스위치 수, 첫 홉 규칙, RTT와 BDP 계산용 홉 수 상한 |
| `links L` 뒤의 `u v` | 물리 링크마다 한 줄. 병렬 링크는 같은 이웃 쌍을 반복한다. |
| `hosts H` 뒤의 `switch speed` | 호스트 하나가 NIC 하나다. `Attachment`에서 붙은 스위치와 NIC 속도(링크 단위)를 가져온다. |
| `routes R` 뒤의 `t u v1 v2 …` | 목적지 스위치 t로 갈 때 현재 스위치 u가 가리킬 이웃들. GraphSwitch가 각 이웃을 그쪽으로 나가는 모든 물리 포트로 펼친다. |

목적지 NIC이 현재 스위치에 붙어 있으면 바로 host downlink로 보낸다. 그 밖에는 들어온 포트가 첫 홉과 그 뒤의 홉을 구분한다.

| 들어온 포트 | `all_neighbors` (Spraypoint) | `next_hop` (최단 경로) |
|---|---|---|
| 호스트 | 패브릭 포트 전체가 첫 홉 spray 그룹 | 목적지별 pointing 그룹 |
| 패브릭 | 목적지별 pointing 그룹. 출발 ToR로 돌아온 패킷도 여기에 해당 | 목적지별 pointing 그룹 |

스위치는 `freeBSDHash(flow_id, pathid, salt)`로 후보를 고른다. salt는 스위치와 seed로 정한다. 균등 표에서는 해시를 후보 수로 나눈 나머지가 링크 번호다. `-weights`를 주면 같은 해시를 누적 가중치 구간에 대응시킨다. 가중치 있는 표를 쓴 패킷 실험은 oblivious spray로 돌렸다 [측정, `phase3/notes/u3.md` 3절, `phase3/notes/u5.md` 2절].

## 송신자가 경로를 바꾸는 단위

P3-U4의 비교는 같은 UEC NSCC 전송에서 아래처럼 경로 선택만 바꿨다. QP(queue pair)는 GPU 쌍 사이의 병렬 연결 단위다 [측정, `phase3/notes/u4.md` 3절].

| `-lb` | 엔트로피를 고르는 때 | 실험 설정 |
|---|---|---|
| `single` | 연결을 시작할 때 고정 | GPU 쌍당 1·4·16 QP에 바이트를 고르게 나눈다. QP마다 flow ID가 달라 각자 경로를 뽑는다. |
| `oblivious` | 패킷마다 바꾼다 | 엔트로피 32,768개로 spray한다. 링크마다 패킷이 나뉘는 균등 기준선이다. |
| `reps` | 수신 피드백으로 덜 막힌 엔트로피를 다시 쓴다 | 엔트로피 256개. 다음 패킷이 선택할 경로 분포가 바뀐다. |
| `flowlet` | 송신 공백이 문턱을 넘으면 새 값을 뽑는다 | 공백 10 µs. 한 flowlet 안에서는 경로를 유지하고 NSCC가 오래 멈춘 뒤에는 바꿀 수 있다. |
| `bitmap`, `mixed` | upstream의 해당 multipath 송신기가 정한다 | overlay가 지원하는 옵션이다. P3-U3·U4의 모드별 측정 표는 위 네 모드를 비교한다. |

P3-U3의 작은 RNG에서 실제 경로의 최대 부하 / ECMP 균등 분할 r는 single-1에서 1.37, single-16에서 0.99, oblivious에서 1.00이었다. 연결 수를 늘리면 더 많은 경로를 표본으로 뽑을 수 있다 [측정, `phase3/notes/u3.md` 4.4절].

`htsim_collectives.Schedule`은 GPU 흐름을 연결 행렬과 barrier로 바꾼다. ring은 QP마다 한 연결로 모든 단계의 바이트를 보내 경로를 유지한다. MoE는 한 GPU로 들어오는 dispatch가 모두 송신 완료된 뒤 그 GPU의 combine을 시작한다. 고정한 upstream에서 수신 완료 trigger가 발동하지 않아 송신 완료를 기준으로 잡았다 [측정, `phase3/notes/u4.md` 3절].

## 전송과 큐가 측정에 미치는 영향

- **UEC NSCC**는 기본 전송이다. P3-U4는 100 Gb/s 링크와 1 BDP trimming 큐를 썼다. 혼잡한 큐가 데이터를 잘라 헤더만 넘기면 trace에는 그 경로가 남고, 재전송 데이터는 다른 엔트로피로 갈 수 있다. 그래서 spray의 패킷 수로 계산한 병목과 실제 링크를 지난 바이트의 병목이 달라진다 [측정, 추론, `phase3/notes/u4.md` 3·4.4절].
- **RoCE와 DCQCN**은 연결마다 경로가 하나다. 기본은 PFC가 있는 lossless input 큐이고 `-lossy`는 drop-tail로 바꾼다. P3-U4의 sparse 순열에서 RoCE/PFC는 seed별로 1,024쌍 중 215·48·4쌍이 선로 속도의 0.001 미만이었다. 같은 실험의 up-down 트리에서는 그런 쌍이 없었다. P3-U13에서 같은 입력으로 큐를 추적했다 [측정, [P3-U4 §5](../../phase3/notes/u4.md)].
- **DCQCN 메모리**는 고정한 upstream 실행 파일에서도 증가했다. 자체 128노드 fat tree에서 57초에 4 GB를 쓰고 128개 중 13개 연결만 끝냈다. 이 때문에 패킷 비교의 단일 경로 기준선도 UEC NSCC로 잡았다 [측정, `phase3/notes/u3.md` 6절].

## 한 레일의 대규모 패킷 실험

[P3-U11](../../phase3/notes/u11.md)은 전체 20,480·81,920 GPU 설계에서 각각 NIC 2,560·10,240개가 연결된 한 레일을 실행했다. 각 규모에서 작업 2개 × (Clos 균등, RNG 균등, RNG oracle) × 시드 3개로 18회씩 측정했다. 36회 모두 미완료 연결, 추적 누락, 라우팅 위반은 0건이었다. [P3-U17](../../phase3/notes/u17.md)은 같은 Clos에서 REPS를 12회 실행했다. 추가로 다시 실행한 균등 분할 대조군 3건은 U11의 이벤트 수와 완료 시간을 그대로 재현했다 [측정].

[원고 그림 5](../../paper/figures/fig5-rail-packets.pdf)는 각 작업의 완료 시간을 가장 바쁜 100G NIC의 기준 시간으로 나눈 뒤 세 시드에 걸쳐 평균했다. 짧은 마지막 패킷도 MTU 한 개로 환산한 값이라 [실제 직렬화 하한](../../phase3/notes/u21.md)보다 조금 길다. [Clos 대비 짝비](splits.md)는 분모가 같은 시드의 Clos 완료 시간이다 [측정].

| 전체 GPU | 작업 | RNG oracle | Clos REPS | Clos 균등 | RNG 균등 |
|---:|---|---:|---:|---:|---:|
| 20,480 | ring | 1.130 | 1.167 | 1.175 | 1.722 |
| 20,480 | MoE | 1.012 | 1.252 | 1.327 | 1.713 |
| 81,920 | ring | 1.133 | 1.200 | 1.181 | 1.772 |
| 81,920 | MoE | 1.012 | 1.386 | 1.448 | 1.753 |

예를 들어 81,920 GPU의 MoE에서 NIC 기준 시간은 2.28 ms, RNG oracle은 2.31 ms, Clos REPS는 3.16 ms, Clos 균등은 3.30 ms였다. oracle은 미리 계산한 작업별 가중치를 쓴다. REPS와 균등 분할은 엔트로피 수도 각각 256개와 32,768개로 다르고 U11·U17은 해당 규모의 RNG에서 REPS를 시험하지 않았다 [측정, [원고 §6.4](../../paper/sections/06-capacity.tex)].

[81,920 GPU 설정](../experiments/p3u11-packets-81920.md)의 Clos all-to-all 추적을 해석하는 데 작업 하나당 약 40 GiB가 필요했다. 3개를 동시에 처리하다가 메모리가 부족해져 기존 LP 12개와 패킷 실행 6개를 재사용하고 worker 1개로 완료했다. 같은 규모의 [U17 Clos REPS](../experiments/p3u17-clos-reps-81920.md)는 worker 1개, 메모리 상한 32 GiB에서 최대 22.5 GiB를 썼다. 두 설정을 재현할 때는 각각의 메모리 요구량과 체크포인트를 확인한다 [측정].

## 400G NIC와 100G 패브릭 레인을 함께 쓰는 경우

[P3-U21](../../phase3/notes/u21.md)은 [H의 물리 배선](../topologies/rng-shufflebox.md), 논리 RNG, Clos 모두에서 NIC를 400 Gb/s로 맞췄다. U11·U17의 NIC는 100 Gb/s였으므로, 두 대조군도 새로 실행했다. H의 패브릭은 레인당 100 Gb/s, 논리 RNG와 Clos는 링크당 400 Gb/s다 [측정].

- [별도 빌드](../../third_party/uet-htsim/breakout/README.md)인 `htsim_breakout`은 송신 제어와 NIC 큐에는 400G, 패브릭 큐에는 각 링크의 속도를 적용한다. 최대 경로 길이로 초기 RTT를 정하므로 같은 1 BDP라도 H의 레인 큐는 35패킷, Clos의 링크 큐는 153패킷이다. 배선 효과와 큐 설정의 영향을 이 비교만으로 분리하기 어렵다 [측정, 추론].
- [패킷 추적 판독기](../../src/rnglab/breakout_trace.py)는 파일을 8 MiB 단위로 읽는다. 한 번에 모든 행을 보관하지 않고 연결별 송수신과 스위치별 보존 관계를 확인한다. 패브릭 행은 시뮬레이터가 연결과 링크별로 하나씩 합산해 출력한다. 판독기에서 모든 키의 중복을 따로 검사하지 않는다. 시뮬레이터 자체가 보관하는 경로 카운터에는 별도 메모리가 필요하다 [측정]. 가장 긴 추적은 81,920 Clos의 MoE 균등 시드 2에서 119,887,758행이었다. 이 실행에서 판독기가 포함된 Python 프로세스의 최대 RSS는 350.0 MiB였다. 81,920의 63건 전체에서 시뮬레이터의 단일 프로세스 최대 RSS는 12.91 GiB, Python 프로세스의 최댓값은 381.6 MiB였다 [측정].
- 송신 완료 시각 T와 누적 ACK 카운터를 구분한다. 마지막 패킷은 남은 데이터와 헤더만 선로를 점유하지만 ACK 카운터는 MTU 단위다. RTS 제어 패킷도 순번을 쓸 수 있다. 카운터가 맞지 않으면 [송신 로그를 켠 재실행](../../scripts/p3u21_rts.py)으로 전체 추적과 데이터 개수의 일치를 확인할 때까지 판정을 보류한다 [측정].

두 규모에서 완료한 [연결 480만 개](../../phase3/notes/u21-data.md) 중 누적 ACK 초과는 81,920 MoE 균등에서 두 건이었다. 물리 RNG의 combine 한 건과 논리 RNG의 dispatch 한 건에서 각각 RTS 한 개가 확인됐다. 두 경우 모두 같은 전문가의 다른 연결이 더 늦게 끝났다. RTS가 없었다면 큐 지연이 어떻게 달라졌을지는 알 수 없다 [측정, 추론].

## 원본 uet-htsim과의 대조

[P3-U19](../../phase3/notes/u19.md)는 호스트 1,024개를 연결한 [fat tree](../topologies/fat-tree.md)에서 호스트마다 2 MB를 보내는 순열을 사용했다. 공개 기록 시점과 저장소 고정 버전의 `htsim_uec`가 모두 원본 10행을 재현했다. 그중 `htsim_graph`로도 실행할 수 있는 네 조건에서 각 구현을 시드 20개로 비교했다 [측정].

마지막 흐름의 평균 완료 시간은 같은 버전의 `htsim_uec` 대비 REPS −0.67%, 균등 분할 +0.98%, bitmap +0.23%, mixed −0.11%였다. 평균 차이의 95% 구간은 모두 ±3% 안에 들었다. 완료 시간 분포와 균등 분할 대비 효과를 포함한 C1–C4를 모두 통과해 **CALIBRATED**로 판정했다. [RTT 상수 검사](../research-gates-analysis.md)는 1 ps 차이로 실패했다. [대조하지 못한 여섯 조건](../experiments/p3u19-reps-calibration.md), RNG와 실제 장비로 이 결론을 확대할 수 없다 [측정, 추론].

## PFC에서 실제로 서로를 기다린 채널

[P3-U13](../../phase3/notes/u13.md)은 U4의 그래프와 순열을 재현했다. 관측 구간 내내 PAUSE가 유지되고 전송을 마치지 못한 출력들을 모았다. 그 출력들로 가는 대기 바이트가 재개 임계값 88,064바이트에 못 미치는 입력 링크를 반복해서 제거했다. 표는 남은 채널 중 순환에 직접 속한 수다 [측정].

| 구간 | 패브릭 | 시드 1 | 시드 2 | 시드 3 | 평균 [최소, 최대] |
|---|---|---:|---:|---:|---:|
| [1–2 ms 등록 구간](../experiments/p3u13-pfc-dependencies.md) | RNG | 7 | 0 | 0 | 2.33 [0, 7] |
| 1–2 ms 등록 구간 | Clos | 0 | 0 | 0 | 0 [0, 0] |
| [2–3 ms 사후 관측](../experiments/p3u13-pfc-later.md) | RNG | 7 | 6 | 0 | 4.33 [0, 7] |

추가 관측은 같은 입력을 처음부터 다시 실행한 결과다. 첫 시드에서 같은 순환이 다시 보였고, 세 번째 시드의 저속 쌍은 두 구간 모두 순환으로 설명되지 않았다. 이 관측만으로 영구 교착을 판정할 수 없다 [측정, 추론].

## 관련 기록

- [uet-htsim 고정 커밋과 빌드](../../third_party/uet-htsim/README.md), [P3-U3 GraphSwitch 전달 규칙과 검증](../../phase3/notes/u3.md)
- [P3-U4 collective와 전송 비교](../../phase3/notes/u4.md), [P3-U5 가중 spray](../../phase3/notes/u5.md)
