# p3u4-transport

- 논문 대상: 없음. 브리프 RQ4·H3(flow 단위 해싱과 단일 경로에서 RNG의 정적 용량 우위가 collective 완료 시간으로 이어지는가)를 패킷 시뮬레이션으로 판정한다 ([Phase 3 계획 3절](../../phase3/PLAN.md#3-단위와-통과-기준) P3-U4)
- 토폴로지와 라우팅: GPU 1,024개, 서버당 8개. dense는 64포트로 [random regular](../topologies/rng-random-regular.md) n=64, d=48(ToR당 NIC 16개, per_rack) 대 2계층 [rail-optimized fat-tree](../topologies/rail-fat-tree.md)(leaf 32, spine 16), sparse는 32포트로 n=128, d=24(NIC 8개) 대 3계층 rail fat-tree(leaf 64, aggregation 64, spine 32)다. RNG는 [Spraypoint](../routing/spraypoint.md) h=2(dense p=1, sparse p=4, seed를 해시 seed로), 트리는 [ECMP 최단 경로](../routing/shortest-path.md). 호스트는 GPU NIC이고 링크 하나 속도다
- 트래픽: `ring`은 서버를 무작위 순서로 돈 `collectives.ring_allreduce`(100 MB, 링 간선마다 25 MB)를 QP마다 연결 하나로 보낸다. `all_to_all`은 서버 8개 블록의 rail r이 expert 그룹 하나인 `collectives.all_to_all`(GPU당 16 MB, 쌍마다 2 MB)이고, GPU e의 combine은 e로 들어오는 dispatch가 모두 송신 완료된 뒤 시작한다(barrier trigger). `permutation`은 `collectives.switch_permutation`의 끝나지 않는 연결이다. NVLink 쌍(같은 서버)은 넣지 않는다
- transport: UEC NSCC. `single-N`은 엔트로피 하나에 GPU 쌍당 연결 N개, `flowlet`은 10 µs 넘게 쉬면 엔트로피를 바꾸는 송신자 flowlet, `oblivious`는 패킷마다 엔트로피 32768개, `reps`는 REPS 256개다. `roce-pfc`는 sparse permutation에서만 도는 PFC 위 RoCE로, H4 곁 관찰이다
- 솔버: `htsim_graph`(uet-htsim 65ea315 + GraphSwitch, [`third_party/uet-htsim`](../../third_party/uet-htsim/README.md)), 링크 100 Gbps, MTU 4096, 홉 1 µs, 100 ms에서 멈춘다(끝난 뒤 빈 시간은 비용이 없다). 비교값은 `oversub.lp`(HiGHS IPX), `oversub.ecmp`, 실행이 기록한 경로 위의 max-min 유체 모델(`htsim_collectives.fluid_finish`)
- 게이트: [`scripts/gate_units/p3u4.py`](../../scripts/gate_units/p3u4.py). G1·G2는 U3의 V1·V2(전달이 라우팅을 따르고 엔트로피 하나는 경로 하나)를 모든 실행에 다시 건다. H3 판정 규칙과 seed는 전체 실행 전에 `.audit/p3u4.tsv`에 고정했다
- 보고와 노트: [P3-U4 노트](../../phase3/notes/u4.md)

완료 시간은 모든 연결이 송신을 마친 시각이고, 가장 바쁜 NIC이 선로 속도로 보낼 때의 시간 t_nic으로 나눠 쓴다. 두 패브릭 모두 LP r ≤ 1이라 LP가 예측하는 값은 둘 다 1이다. 그 옆에 ECMP 균등 분할(t_nic × max(1, ECMP r)), 같은 경로 위 max-min 유체 완료 시간을 둔다. 앞의 둘은 라우팅이 정하는 값이고, 셋째와 시뮬레이션의 차이가 NSCC의 몫이다. 링크 부하 불균형은 패브릭 방향 링크의 바이트 최대/평균이다. 실행마다 기록은 htsim 입력(그래프, 연결 행렬, 인자, 고정 커밋, overlay와 측정 코드)의 해시로 `results/p3u4-checkpoint/`에 남아, 끊긴 실행을 다시 부르면 남은 것만 돈다.

<!-- generated:start -->

## 설정

`experiments/p3u4-transport.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u4-transport` |
| `kind` | `htsim_transport` |
| `seeds` | `[1, 2, 3]` |
| `workers` | `8` |
| `checkpoint` | `results/p3u4-checkpoint` |
| `sim.end_us` | `100000` |
| `designs.dense.gpus` | `1024` |
| `designs.dense.ports` | `64` |
| `designs.dense.nics` | `16` |
| `designs.dense.p` | `1` |
| `designs.dense.h` | `2` |
| `designs.sparse.gpus` | `1024` |
| `designs.sparse.ports` | `32` |
| `designs.sparse.nics` | `8` |
| `designs.sparse.p` | `4` |
| `designs.sparse.h` | `2` |
| `workloads.ring.kind` | `ring` |
| `workloads.ring.size` | `100000000.0` |
| `workloads.all_to_all.kind` | `all_to_all` |
| `workloads.all_to_all.servers_per_group` | `8` |
| `workloads.all_to_all.size` | `16000000.0` |
| `workloads.permutation.kind` | `permutation` |
| `workloads.permutation.end_us` | `2000` |
| `workloads.permutation.window_us` | `[1000, 2000]` |
| `modes.single-1.lb` | `single` |
| `modes.single-1.connections` | `1` |
| `modes.single-4.lb` | `single` |
| `modes.single-4.connections` | `4` |
| `modes.single-16.lb` | `single` |
| `modes.single-16.connections` | `16` |
| `modes.flowlet.lb` | `flowlet` |
| `modes.flowlet.connections` | `1` |
| `modes.flowlet.extra` | `[-flowlet_gap_us, 10]` |
| `modes.oblivious.lb` | `oblivious` |
| `modes.oblivious.paths` | `32768` |
| `modes.reps.lb` | `reps` |
| `modes.reps.paths` | `256` |
| `modes.roce-pfc.transport` | `roce` |
| `modes.roce-pfc.lb` | `single` |
| `modes.roce-pfc.connections` | `1` |
| `modes.roce-pfc.workloads` | `[permutation]` |
| `modes.roce-pfc.designs` | `[sparse]` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u4-transport.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p3u4.py`](../../scripts/gate_units/p3u4.py).

## 최근 실행

`results/`에 git이 무시하지 않는 실행 기록이 없다.

<!-- generated:end -->
