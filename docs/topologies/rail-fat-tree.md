# rail-optimized fat tree: AI 학습 비교 패브릭

논문은 이 저장소의 rail-optimized fat tree를 **all-rail tree**라 부른다. 모든 rail의 leaf가 하나의 패브릭을 공유한다 [이 저장소 논문 §5]. GPU 서버의 NIC i를 rail leaf i에 꽂고, leaf 위를 non-blocking leaf–spine(2계층) 또는 leaf–aggregation–spine(3계층)으로 잇는다. GPU NIC이 스위치에 붙는 방식은 `Attachment`로 따로 둔다. 같은 구조가 RNG의 NIC 배치(랙당 ToR, rail 분산)도 표현한다.

- 코드: [`src/rnglab/aifabric.py`](../../src/rnglab/aifabric.py)(`rail_fat_tree`, `per_rail_clos`, `rng`, `rng_sizes`, `rng_size`, `counts`), [`src/rnglab/attachment.py`](../../src/rnglab/attachment.py)(`Attachment`, `per_rack`, `rail`, `attach`, `switch_traffic`), 3계층은 [`src/rnglab/fattree.py`](../../src/rnglab/fattree.py)의 `topology`를 1:1로 부른다. 크기 비교는 [`tier_crossover.py`](../../src/rnglab/experiments/tier_crossover.py), 장애와 NIC 우회는 [`rail_failures.py`](../../src/rnglab/experiments/rail_failures.py)
- 라우팅: [ECMP 최단 경로](../routing/shortest-path.md). 최단 경로가 모두 위로 갔다 내려오므로 up-down이다
- 비교 상대: [random regular](rng-random-regular.md)(Phase 3 non-blocking RNG). 3:1 비교 패브릭은 [fat tree](fat-tree.md). 목록은 [README](README.md)
- 코드 동작을 설명하는 문장의 근거는 위에 링크한 소스 파일이다. 논문, 측정, 추론에는 태그를 단다.

## 구조

- **NIC 하나가 포트 하나다.** 400G NIC을 400G 포트에 꽂는다고 보고 NIC 용량을 링크 1로 둔다. P포트 스위치는 포트를 NIC과 패브릭 링크로 나눠 쓴다.
- **rail 그룹**: 서버 P/2대의 NIC i가 그룹의 leaf i에 모인다. 서버당 GPU 8개면 그룹은 leaf 8개, GPU 4P개다. leaf는 아래 P/2(NIC), 위 P/2다. rail-only 논문은 이런 rail 스위치만 남기고 spine을 없앤다 [문헌 R14 초록]. Meta의 AI Zone은 랙 스위치(RTSW) 위 2단 Clos라 이 저장소의 `per_rack` 배치에 가깝다 [문헌 R13 §3 p.5]. 그룹 크기를 P/2 서버로 고정한 것은 이 저장소의 선택이다 [추론].
- **2계층**: leaf L = 2G/P개가 P포트 spine 아래 들어가면(L ≤ P) 모든 leaf를 모든 spine에 병렬 링크 c개로 잇는다. c는 P/2의 약수 중 L·c ≤ P인 가장 큰 값이고 spine은 P/(2c)개다. L이 P를 나누면 spine 포트를 다 쓴다.
- **3계층**: L > P면 `fattree.topology(P, 1, pods, tors_per_pod=a, balance_pods=True)`에 leaf를 ToR로 넣는다. pod은 leaf a개(기본 gcd(L, P/2), rail 그룹 단위)이고 aggregation은 아래 P/2·위 P/2다. 각 spine에서 pod별 링크 수를 같게 맞추므로 일부 포트를 비울 수 있다.
- **non-blocking**: 모든 계층에서 위 = 아래이고 배선이 고르다. 그래서 어떤 스위치 순열도 LP r = ECMP r = 1이다 [측정, `tests/test_p3u0_aifabric.py`, `experiments/p3u0-designs.yaml`].
- **스위치 수**: 스위치 포트를 전부 사용할 때 2계층 2G/P + G/P = 3G/P, 3계층 2G/P + 2G/P + G/P = 5G/P다. 패브릭 링크는 계층 경계마다 GPU 수만큼이다.
- **번호와 endpoint**: leaf가 0..L−1(rail 그룹 순서, 그룹 안은 rail 순서), 그 뒤 aggregation, spine이다. leaf만 endpoint이고 `capacity`는 붙은 NIC 용량의 합 P/2다.

## Attachment와 스위치 수요

| 항목 | 값 |
|---|---|
| 모양 | `Attachment(gpus, server, rail, switch, nic_capacity, meta)`. GPU g는 서버 g // 8의 NIC g % 8이다(서버 순서 번호). 생성자가 이 번호를 검사한다 |
| `per_rack(switches, servers_per_switch)` | 서버의 NIC 8개가 모두 한 ToR에 붙는다 |
| `rail(switches, servers_per_group)` | 스위치를 8개씩 묶어 그룹 k의 서버들의 NIC i를 그룹의 스위치 i에 붙인다 |
| `attach(topo, att)` | NIC이 붙은 스위치를 endpoint로, NIC 용량 합을 `capacity`로 바꾼 `Topology` |
| `switch_traffic(att, flows)` | GPU 수준 `GpuTraffic`(src GPU, dst GPU, 바이트)를 스위치 수준 `Traffic`으로 모은다 |

`switch_traffic`의 규칙 셋이다.

- 같은 서버 안 쌍은 NVLink로 간다. NIC에 닿지 않으므로 뺀다.
- 같은 스위치 안 쌍은 스위치에서 돌아 나간다. NIC 부하에는 넣고 패브릭 수요에서는 뺀다.
- 가장 바쁜 NIC(송신과 수신 중 큰 쪽)이 선로 속도로 돌도록 바이트를 줄인다. 그래서 r은 패브릭이 전송을 NIC 한계보다 얼마나 늘리는지다. r ≤ 1이면 시간은 NIC이 정한다. `meta["peak_nic_bytes"]`가 그 NIC의 바이트이고 `meta["bytes"]`가 전체·NVLink·스위치 안·패브릭 몫이다.

## 코드가 만드는 법

| 항목 | 값 |
|---|---|
| 함수 | `aifabric.rail_fat_tree(gpus, ports, *, gpus_per_server=8, tiers=None, leaves_per_pod=None)` → `(Topology, Attachment)` |
| 기본값 | leaf가 P개 이하면 2계층, 넘으면 3계층. pod은 leaf gcd(L, P/2)개 |
| 실험 설정 | `gpus`, `ports`, `gpus_per_server` (`experiments/p3u0-designs.yaml`) |
| 오류 | GPU 수가 rail 그룹(4P GPU)을 채우지 못할 때, 2계층을 강제했는데 leaf가 P개를 넘을 때, pod이 rail 그룹 단위가 아닐 때 |
| `meta` | `gpus`, `ports`, `gpus_per_server`, `tiers`(계층별 스위치 수), 2계층 `leaf_spine_links`, 3계층 `pods`, `leaves_per_pod`, `leaf_aggregation_links`, `spine_pod_links`, `attachment` |
| 수 세기 | `aifabric.counts(topo, att)`: 스위치, 계층별 수, 패브릭 링크, NIC 링크, 쓴 포트 |

seed가 없다. 같은 인자는 같은 트리를 만든다.

## 실험에 쓰인 설계

서버당 GPU 8개, 400G NIC, 400G 포트다 [측정, `aifabric.counts`].

| 포트 | GPU | 계층 | leaf + agg + spine | 스위치 | 패브릭 링크 | 배선 | 쓰인 곳 |
|---|---|---|---|---|---|---|---|
| 64 | 1,024 | 2 | 32 + 16 | 48 | 1,024 | leaf–spine 링크 2개 | P3-U0 (`experiments/p3u0-designs.yaml`) |
| 64 | 4,096 | 3 | 128 + 128 + 64 | 320 | 8,192 | pod 4 × leaf 32, spine–pod 16 | P3-U0 |
| 64 | 16,384 | 3 | 512 + 512 + 256 | 1,280 | 32,768 | pod 16 × leaf 32, spine–pod 4 | P3-U0 |
| 128 | 1,024 | 2 | 16 + 8 | 24 | 1,024 | leaf–spine 링크 8개 | P3-U0 |
| 128 | 4,096 | 2 | 64 + 32 | 96 | 4,096 | leaf–spine 링크 2개 | P3-U0 |
| 128 | 16,384 | 3 | 256 + 256 + 128 | 640 | 32,768 | pod 4 × leaf 64, spine–pod 32 | P3-U0 |

## rail별 Clos (per-rail Clos)

rail마다 독립된 2계층 또는 3계층 Clos를 구성한다. 각 서버에서 r번째 NIC를 모아 rail plane r를 짓고, plane 사이에는 링크를 두지 않는다. P3-U7은 rail 안의 수요를, P3-U10은 장애를, P3-U11과 P3-U17은 한 rail의 패킷 완료 시간을 비교했다.

| 항목 | 값 |
|---|---|
| 함수 | `aifabric.per_rail_clos(gpus, ports, *, gpus_per_server=8, tiers=None)` → `(Topology, Attachment)` |
| plane | `rail_fat_tree(G/8, P, gpus_per_server=1, tiers=tiers)` 하나가 rail 하나다. leaf는 아래 P/2(NIC r), 위 P/2다 |
| 계층 | rail의 leaf 2G/(8P)개가 P포트 spine 아래 들어가면(rail당 NIC ≤ P²/2) 2계층, 넘으면 3계층. `tiers`로 강제할 수 있다 |
| 스위치 수 | 각 계층의 포트를 채울 수 있을 때 2계층 3G/P, 3계층 5G/P. 실제 수는 plane의 계층별 합계에 rail 수를 곱한다 |
| 번호 | plane 순서. plane r는 노드 [r·m, (r+1)·m)이고 그 안은 leaf, (aggregation,) spine 순서다. m은 `meta["plane_switches"]` |
| `Attachment` | GPU g는 서버 g // 8의 NIC g % 8이고, plane (g % 8)의 leaf (g // 8) // (P/2)에 붙는다. `meta["placement"]`는 `rail_planes` |
| `meta` | `gpus`, `ports`, `gpus_per_server`, `planes`, `plane_switches`, `plane_tiers`(plane 하나의 계층별 수), `tiers`(전체), `attachment` |
| 라우팅 | `shortest.build`. plane이 떨어져 있어 rail이 다른 쌍은 경로가 없고 `oversub.routable`이 거른다 |

- **rail에 맞춘 트래픽만 간다.** NIC r에서 NIC r로 가는 트래픽은 같은 plane 안에서 끝난다. rail이 다른 GPU로 가려면 서버 안 NVLink로 먼저 rail을 맞춰야 한다(NCCL의 PXN) [추론]. `collectives.ring_allreduce`와 패킷 시뮬레이션의 MoE all-to-all(rail r끼리 묶은 expert 그룹)은 rail에 맞춰져 있고, `collectives.switch_permutation`은 rail을 건넌다.
- **크기별 수**: P3-U1의 여섯 크기에서 모두 2계층 plane이라 3G/P다. 64포트 GPU 1K·4K·16K는 48, 192, 768, 128포트는 24, 96, 384다. 2계층 rail fat tree가 되는 크기(64포트 1K, 128포트 1K·4K)에서는 그 트리와 스위치 수가 같다 [측정, `experiments/p3u7-rail-clos.yaml`].
- **1:1**: leaf 순열에서 LP r = ECMP r = 1이다. leaf의 위 P/2와 아래 P/2가 같고 각 spine이 pod마다 같은 링크 수를 갖도록 배선한다 [측정, `tests/test_p3u7_rail_clos.py`].

### 어느 크기에서 세 번째 계층이 필요한가

서버당 rail이 8개이고 leaf가 P포트의 절반을 NIC에 쓰면 rail당 leaf 수는 (G/8)/(P/2)다. 이 수가 P일 때까지는 spine 하나가 모든 leaf에 닿을 수 있다. 그래서 **G = 4P²까지** 두 계층으로 지을 수 있고, 이를 넘으면 세 번째 계층이 필요하다. U8의 고르게 채운 3계층 크기에서 전체 leaf·aggregation·spine 수는 각각 2G/P, 2G/P, G/P로 합계 **5G/P**다. all-rail tree는 G개 NIC를 한 트리에 모으므로 먼저 P²/2에서 2계층 한계에 닿는다 [추론, `phase3/notes/u7.md` 2절, `phase3/notes/u8.md` 2·4절].

아래 GPU 구간은 per-rail Clos보다 스위치가 적어지는 지점을 **(마지막으로 패배를 확인한 크기, 처음으로 RNG의 순열 LP 통과와 절감을 함께 확인한 크기]**로 나타낸다. 두 크기 사이에는 모델만 계산한 점도 있다 [측정, `phase3/notes/u8.md` 5–6절].

| 포트 | RNG | 교차점 구간 (GPU) | 첫 무작위 LP 승리의 스위치 수 (RNG / 이상적 per-rail Clos) |
|---:|---|---|---:|
| 64 | per-rail RNG | (16,384, 20,480] | 1,136 / 1,600 |
| 64 | all-rail RNG | (16,384, 32,768] | 2,176 / 2,560 |
| 128 | per-rail RNG | (65,536, 81,920] | 2,256 / 3,200 |
| 128 | all-rail RNG | (32,768, 81,920] | 2,568 / 3,200 |

### 이상적인 수와 실제로 배선한 수

[교차점 검증](../experiments/p3u8-crossover-audit.md)에서 두 설계 모두 rail마다 pod이 5개다. spine 하나가 각 pod에서 같은 수의 링크를 받으려면 pod당 최대 ⌊P/5⌋개를 연결할 수 있다. pod당 aggregation이 a개이고 각각 P/2개를 위로 연결하므로 rail마다 spine이 ⌈a(P/2)/⌊P/5⌋⌉개 필요하다. [배선 코드](../../src/rnglab/fattree.py)는 pod마다 같은 순서로 연결한다. 이 조건에서 구성한 수이며 가능한 모든 배선의 최솟값은 아니다 [추론, [논문 §5](../../paper/sections/05-cost.tex)].

| 전체 GPU | 포트 P | 한 rail의 leaf + aggregation + spine | Clos 전체 8개 rail | RNG 한 rail, 최초 → 확대 | 확대 RNG 전체 | 절감률 |
|---:|---:|---|---:|---:|---:|---:|
| 20,480 | 64 | 80 + 80 + 43 = 203 | 1,624 | 142 → 147 | 1,176 | 27.6% |
| 81,920 | 128 | 160 + 160 + 82 = 402 | 3,216 | 282 → 291 | 2,328 | 27.6% |

위 교차점 표의 1,136·2,256대 RNG는 추가 적대적 순열에서 과부하가 생겼다. 확대한 [논리 정규 그래프](rng-random-regular.md)는 검사한 표본을 통과했다. 절감률은 1 − 1,176/1,624와 1 − 2,328/3,216을 반올림한 값이다.

RNG의 스위치 간 링크 수는 레일당 스위치 수 n과 차수 d를 써서 8nd/2로 계산한다. 균형 배선한 3계층 Clos는 GPU 수 G에 대해 leaf–aggregation과 aggregation–spine 사이에 각각 G개가 필요하다 [측정, [원고 §5](../../paper/sections/05-cost.tex)].

| 전체 GPU | RNG 링크 | Clos 링크 | 링크 절감률 | NIC 링크도 포함한 절감률 |
|---:|---:|---:|---:|---:|
| 20,480 | 27,048 | 40,960 | 34.0% | 22.6% |
| 81,920 | 107,088 | 163,840 | 34.6% | 23.1% |

이 계산은 케이블 길이와 광모듈 가격을 반영하지 않는다. [P3-U11](../../phase3/notes/u11.md)은 확대한 논리 정규 그래프와 균형 배선한 Clos의 레일 하나씩을, [P3-U17](../../phase3/notes/u17.md)은 같은 Clos에서 REPS를 시뮬레이션했다. [NIC 하한 대비 완료 시간](../routing/htsim.md)과 [Clos 기준 짝비](../routing/splits.md)를 함께 볼 수 있다 [측정].

[U20의 ShuffleBox 실험](../../phase3/notes/u20.md)에서는 RNG의 포트 배선도 명시했다. 위 표의 링크 수는 [400G 포트를 4×100G로 나눈 경우](../../phase3/notes/u20h.md)에는 **400G 포트 쌍으로 환산한 총량**이다. 8개 레일에서 할당한 100G 광섬유 쌍 경로는 각각 108,192개와 428,352개다. 루프와 커넥터 7개를 넘는 경로는 비활성으로 세며, Clos에는 별도의 광경로 손실을 적용하지 않았다. 링크 절감률을 광부품 수나 비용 절감률로 해석할 수 없다. U11·U17의 패킷 완료 시간도 새 배선에서 다시 측정해야 한다 [측정, 추론].

128포트 all-rail RNG의 GPU 65,536개 점은 모델에서만 패배했다. 그래서 그 행의 구간은 더 넓다. 비용 비교에서 per-rail 두 설계는 rail 안 수요를, all-rail RNG는 rail 사이 수요까지 실을 수 있다 [측정, `phase3/notes/u8.md` 2·6절].

### P3-U10 장애와 고립된 NIC

64포트, GPU 4,096개의 per-rail Clos는 **8 plane × (leaf 16 + spine 8) = 192스위치**다. 한 plane 안의 leaf–spine 쌍마다 링크 4개가 있다. 같은 GPU에 all-rail tree는 320스위치, all-rail RNG는 232 ToR을 썼다. 실험은 아래 역할별 스위치 하나, 물리 링크 하나, 무작위 패브릭 링크 1·5·10%를 각각 끊고 라우팅을 다시 만들었다 [측정, `phase3/notes/u10.md` 2절].

| 패브릭 | 끊은 스위치 역할 | NIC이 고립된 경우 |
|---|---|---|
| per-rail Clos | spine, leaf | leaf 하나가 서버 32대의 NIC 32개를 고립시킨다. |
| all-rail tree | spine, aggregation, leaf | leaf 하나가 서버 32대의 NIC 32개를 고립시킨다. |
| all-rail RNG | ToR | ToR 하나가 서버 17–18대의 NIC 17–18개를 고립시킨다. |

고립 흐름을 뺀 `drop`은 남은 흐름의 부하만 잰다. 이 상태에서는 원래 collective가 끝날 수 없다. `pxn1`은 NVLink를 거쳐 같은 서버의 다음 rail로, `pxn7`은 다른 NIC 일곱 개로 바이트를 고르게 옮긴다. per-rail Clos에서 두 끝이 다른 plane에 놓이면 상대 끝도 같은 백업 rail로 옮긴다. 두 우회 모두 바이트를 보존했다. Clos leaf 장애의 최악 완료 시간은 무장애 대비 pxn1에서 2.000배, pxn7에서 1.143배였다 [측정, `phase3/notes/u10.md` 2·7절]. 링크 장애 뒤의 재분할은 [Clos LP 비교](../routing/splits.md)에 있다.

## 알려진 주의점

- **ring all-reduce는 rail에 맞춰 서버를 건넌다고 본다.** `collectives.ring_allreduce`는 NIC마다 채널 하나를 두고 서버 사이 홉을 NIC c에서 다음 서버의 NIC c로 보낸다. NCCL이 rail-optimized 패브릭에서 PXN으로 이렇게 한다고 본 가정이다 [추론]. 그래서 같은 rail 그룹 안의 ring은 leaf를 넘지 않는다.
- **rail이 다른 GPU 사이 트래픽은 spine을 지난다.** 실제 시스템은 NVLink로 rail을 먼저 맞춘 뒤 보낼 수 있다. `switch_traffic`은 같은 서버 안 NVLink만 빼고, 서버를 건너는 rail 전환은 패브릭에 남긴다 [추론].
- **all-rail tree의 2계층은 leaf가 spine 포트 수를 넘으면 쓸 수 없다.** 64포트에서 GPU 2,048개, 128포트에서 8,192개까지다.
- **pod 크기 민감도**: 1:1 트리도 pod 수가 포트 수의 약수가 아니면 균형 배선에 필요한 spine 수가 달라진다. 5개 pod의 두 사례에서 포트를 모두 채운 원래 배선의 ECMP 부하는 1.0833·1.0400이었다. 균형 배선으로 고친 뒤 같은 순열에서 1이 됐다 [측정, [P3-U8 §10](../../phase3/notes/u8.md)].

## 관련 기록

- `phase3/PLAN.md` 2절(데이터 구조), 3절(P3-U0), `phase3/notes/u0.md`
- `phase0/related-work.md` R13(Meta RoCE, 랙 스위치 위 2단 Clos), R14(Rail-only)
- [P3-U7 per-rail Clos](../../phase3/notes/u7.md), [P3-U8 계층 경계와 LP 교차점](../../phase3/notes/u8.md), [P3-U10 장애와 NIC 처리](../../phase3/notes/u10.md)
