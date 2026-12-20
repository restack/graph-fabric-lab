# p3u21-packets-81920

- 논문 대상: GPU 81,920개에서 400G NIC와 4×100G 물리 배선의 패킷 완료 시간을 비교한다.
- 토폴로지와 라우팅은 [P3-U20 H](p3u20-breakout.md)의 [ShuffleBox](../topologies/rng-shufflebox.md), [논리 정규 그래프](../topologies/rng-random-regular.md)의 [Spraypoint](../routing/spraypoint.md)와 [fat-tree](../topologies/fat-tree.md)의 변형인 [레일별 Clos](../topologies/rail-fat-tree.md)의 [최단 경로](../routing/shortest-path.md)를 쓴다.
- [실험 계획과 판정 기준](../../phase3/notes/u21.md)에서 레일당 291대의 배선과 시드별 비교 방법을 정했다.

시드 1–3을 짝지어 독립 레일 하나에서 ring all-reduce와 MoE all-to-all을 측정한다. 별도로 H에서 재배정한 목적지 순열을 재생해 NIC 하나를 여러 레인으로 분산하는 효과를 본다. 빌드 순서는 `third_party/uet-htsim/build.sh`, `scripts/p3u21_build.sh`다.

## 결과

400G NIC 10,240개가 달린 물리 RNG 291대와 Clos 402대를 비교했다. 각 값은 같은 시드의 완료 시간 비율 T(물리 RNG) / T(Clos)의 평균 [최소, 최대]다. 두 작업에서 모두 평균 1.15 이하여야 기준을 충족한다. [측정]

| 물리 RNG / Clos | Ring | MoE | 판정 |
|---|---:|---:|---|
| 균등 / 균등 | 1.738 [1.727, 1.752] | 1.471 [1.421, 1.560] | FAILS |
| 수요별 LP / 균등 | 0.991 [0.989, 0.995] | 0.951 [0.950, 0.951] | MEETS |
| REPS / REPS | 1.613 [1.585, 1.658] | 1.308 [1.289, 1.329] | FAILS |

별도 진단인 H 재배정에서는 단일 경로로 고정한 30,720개 연결 중 100 Gb/s를 넘은 연결이 없었다. 세 분산 방식은 각각 30,720개 모두가 넘었다. 수요별 LP를 쓴 재배정 완료 시간은 균등 Clos의 1.165배 [1.153, 1.177]였다. [측정]

LP 24개가 모두 Optimal이었다. 패킷 실행 63건, 연결 3,840,000개에서 미완료, 추적 누락과 경로 위반은 0건이었다. MoE 균등 분산에서 물리 RNG 시드 1과 논리 RNG 시드 3에 각각 한 건씩 누적 ACK가 한 MTU만큼 더해졌다. [송신 로그 재검산](../../phase3/notes/u21.md)에서 두 건 모두 RTS 제어 패킷을 확인했다. 원래 완료 시각을 유지했다. [측정]

`uv run --frozen python scripts/p3u21_verify.py --gpus 81920`으로 모든 완료 시각과 전문가별 전송 순서를 검산할 수 있다. `--rts`를 추가하면 두 연결이 끝난 시각과 각각의 선후 관계를 출력한다.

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

| 항목 | 값 |
| --- | --- |
| 실행 | `20261219T091838Z-bf45c02` |
| commit | `bf45c02` |
| 시작 (UTC) | 2026-12-19T09:18:38+00:00 |
| 걸린 시간 | 11시간 51분 (42689.939 s) |
| seed | `[1, 2, 3]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u21-packets-81920/20261219T091838Z-bf45c02/result.json`](../../results/p3u21-packets-81920/20261219T091838Z-bf45c02/result.json), [`run.log`](../../results/p3u21-packets-81920/20261219T091838Z-bf45c02/run.log) |

<!-- generated:end -->
