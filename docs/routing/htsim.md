# 패킷 시뮬레이션의 경로 선택 (uet-htsim GraphSwitch)

`htsim_graph`는 저장소가 만든 라우팅 표 위에서 패킷을 보낸다. GraphSwitch는 패킷이 들어온 포트와 목적지를 보고 후보 링크를 정한다. 같은 후보에서 한 연결이 경로 하나를 유지할지, 패킷마다 경로를 바꿀지는 송신자가 넣는 엔트로피(path ID)에 달렸다.

- 코드: [`htsim_export.py`](../../src/rnglab/htsim_export.py), [`htsim_collectives.py`](../../src/rnglab/htsim_collectives.py), [`graph_switch.cpp`](../../third_party/uet-htsim/overlay/graph_switch.cpp), [`main_graph.cpp` 옵션](../../third_party/uet-htsim/overlay/main_graph.cpp), [`uec_mp_flowlet.cpp`](../../third_party/uet-htsim/overlay/uec_mp_flowlet.cpp)
- 쓰는 토폴로지와 라우팅: [RNG](../topologies/rng-random-regular.md)의 [Spraypoint](spraypoint.md), [fat tree](../topologies/fat-tree.md)와 [all-rail tree](../topologies/rail-fat-tree.md)의 [최단 경로](shortest-path.md)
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
- **RoCE와 DCQCN**은 연결마다 경로가 하나다. 기본은 PFC가 있는 lossless input 큐이고 `-lossy`는 drop-tail로 바꾼다. P3-U4의 sparse 순열에서 RoCE/PFC는 seed별로 1,024쌍 중 215·48·4쌍이 선로 속도의 0.001 미만이었다. 같은 실험의 up-down 트리에서는 그런 쌍이 없었다. Spraypoint의 버퍼 의존 순환이 원인일 수 있으나 이 실험은 순환을 추적하지 않았다 [측정, 추론, `phase3/notes/u4.md` 5절].
- **DCQCN 메모리**는 고정한 upstream 실행 파일에서도 증가했다. 자체 128노드 fat tree에서 57초에 4 GB를 쓰고 128개 중 13개 연결만 끝냈다. 이 때문에 패킷 비교의 단일 경로 기준선도 UEC NSCC로 잡았다 [측정, `phase3/notes/u3.md` 6절].

## 관련 기록

- [uet-htsim 고정 커밋과 빌드](../../third_party/uet-htsim/README.md), [P3-U3 GraphSwitch 전달 규칙과 검증](../../phase3/notes/u3.md)
- [P3-U4 collective와 전송 비교](../../phase3/notes/u4.md), [P3-U5 가중 spray](../../phase3/notes/u5.md)
