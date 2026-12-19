# p3u21-pilot

- 논문 대상: P3-U21의 소규모 패킷 예비 실행으로 단위와 추적을 점검한다.
- 토폴로지와 라우팅은 [P3-U20 H](p3u20-breakout.md)의 [ShuffleBox](../topologies/rng-shufflebox.md), [논리 정규 그래프](../topologies/rng-random-regular.md)의 [Spraypoint](../routing/spraypoint.md)와 [fat-tree](../topologies/fat-tree.md)의 변형인 [레일별 Clos](../topologies/rail-fat-tree.md)의 [최단 경로](../routing/shortest-path.md)를 쓴다.
- [실험 계획과 판정 기준](../../phase3/notes/u21.md)에서 레일당 147대의 배선과 시드별 비교 방법을 정했다.

시드 1에서 바이트를 1/32로 줄인다. 이 결과는 본실험의 성능 판정에 포함하지 않는다. 빌드 순서는 `third_party/uet-htsim/build.sh`, `scripts/p3u21_build.sh`다.

<!-- generated:start -->

## 설정

`experiments/p3u21-pilot.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u21-pilot` |
| `kind` | `breakout_packets` |
| `seeds` | `[1]` |
| `pilot` | `true` |
| `size_scale` | `0.03125` |
| `source.experiment` | `p3u20-breakout` |
| `source.run` | `20261219T040925Z-98bdd5f` |
| `source.sha256` | `61be66b0bec15c8782519fdc2355a97c68e5ac976a6d7605c2eee192f5a61701` |
| `design.gpus` | `20480` |
| `design.ports` | `64` |
| `design.placement` | `per_rail` |
| `design.tors` | `147` |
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
uv run rnglab run experiments/p3u21-pilot.yaml
```

이 실험의 `result.json`을 읽는 게이트: 없음.

## 최근 실행

`results/`에 git이 무시하지 않는 실행 기록이 없다.

<!-- generated:end -->
