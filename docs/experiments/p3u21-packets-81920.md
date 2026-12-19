# p3u21-packets-81920

- 논문 대상: GPU 81,920개에서 400G NIC와 4×100G 물리 배선의 패킷 완료 시간을 비교한다.
- 토폴로지와 라우팅은 [P3-U20 H](p3u20-breakout.md)의 [ShuffleBox](../topologies/rng-shufflebox.md), [논리 정규 그래프](../topologies/rng-random-regular.md)의 [Spraypoint](../routing/spraypoint.md)와 [fat-tree](../topologies/fat-tree.md)의 변형인 [레일별 Clos](../topologies/rail-fat-tree.md)의 [최단 경로](../routing/shortest-path.md)를 쓴다.
- [실험 계획과 판정 기준](../../phase3/notes/u21.md)에서 레일당 291대의 배선과 시드별 비교 방법을 정했다.

시드 1–3을 짝지어 독립 레일 하나에서 ring all-reduce와 MoE all-to-all을 측정한다. 별도로 H에서 재배정한 목적지 순열을 재생해 NIC 하나를 여러 레인으로 분산하는 효과를 본다. 빌드 순서는 `third_party/uet-htsim/build.sh`, `scripts/p3u21_build.sh`다.

<!-- generated:start -->

## 설정

`experiments/p3u21-packets-81920.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u21-packets-81920` |
| `kind` | `breakout_packets` |
| `seeds` | `[1, 2, 3]` |
| `pilot` | `false` |
| `size_scale` | `1.0` |
| `source.experiment` | `p3u20-breakout` |
| `source.run` | `20261219T040925Z-98bdd5f` |
| `source.sha256` | `61be66b0bec15c8782519fdc2355a97c68e5ac976a6d7605c2eee192f5a61701` |
| `design.gpus` | `81920` |
| `design.ports` | `128` |
| `design.placement` | `per_rail` |
| `design.tors` | `291` |
| `design.p` | `3` |
| `design.h` | `4` |
| `units.nic_gbps` | `400` |
| `units.lane_gbps` | `100` |
| `units.lanes_per_port` | `4` |
| `lp.solver` | `pdlp` |
| `lp.tolerance` | `1e-05` |
| `lp.threads` | `1` |
| `lp.time_limit` | `3480` |
| `sim.transport` | `uec` |
| `sim.mtu` | `4096` |
| `sim.hop_latency_us` | `1` |
| `sim.switch_latency_us` | `0` |
| `sim.end_us` | `100000` |
| `workloads.ring.kind` | `ring` |
| `workloads.ring.size` | `100000000.0` |
| `workloads.all_to_all.kind` | `all_to_all` |
| `workloads.all_to_all.servers_per_group` | `8` |
| `workloads.all_to_all.size` | `16000000.0` |
| `workloads.reassigned.kind` | `reassigned` |
| `workloads.reassigned.size` | `16000000.0` |
| `modes.oblivious.lb` | `oblivious` |
| `modes.oblivious.paths` | `32768` |
| `modes.oracle.lb` | `oblivious` |
| `modes.oracle.paths` | `32768` |
| `modes.oracle.weight_scale` | `65536` |
| `modes.reps.lb` | `reps` |
| `modes.reps.paths` | `256` |
| `modes.single.lb` | `single` |
| `modes.single.paths` | `1` |
| `collectives.breakout` | `[oblivious, oracle, reps]` |
| `collectives.rng` | `[oblivious, oracle, reps]` |
| `collectives.fat_tree` | `[oblivious, reps]` |
| `stress.breakout` | `[oblivious, oracle, reps, single]` |
| `stress.fat_tree` | `[oblivious]` |
| `paired_limit` | `1.15` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u21-packets-81920.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p3u21.py`](../../scripts/gate_units/p3u21.py).

## 최근 실행

`results/`에 git이 무시하지 않는 실행 기록이 없다.

<!-- generated:end -->
