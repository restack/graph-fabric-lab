# p3u21-pilot

- 논문 대상: P3-U21의 소규모 패킷 예비 실행으로 단위와 추적을 점검한다.
- 토폴로지와 라우팅은 [P3-U20 H](p3u20-breakout.md)의 [ShuffleBox](../topologies/rng-shufflebox.md), [논리 정규 그래프](../topologies/rng-random-regular.md)의 [Spraypoint](../routing/spraypoint.md)와 [fat-tree](../topologies/fat-tree.md)의 변형인 [레일별 Clos](../topologies/rail-fat-tree.md)의 [최단 경로](../routing/shortest-path.md)를 쓴다.
- [실험 계획과 판정 기준](../../phase3/notes/u21.md)에서 레일당 147대의 배선과 시드별 비교 방법을 정했다.

시드 1에서 바이트를 1/32로 줄인다. 이 결과는 본실험의 성능 판정에 포함하지 않는다. 빌드 순서는 `third_party/uet-htsim/build.sh`, `scripts/p3u21_build.sh`다.

예비 실행에서 LP 8개가 모두 Optimal이었고 패킷 실행 21개에서 모든 연결이 끝났다. 누락, 포워딩 위반과 수신 바이트 불일치는 없었다. 준비한 가중치 파일을 다시 읽어 병렬 레인 수를 반영한 링크 부하를 검산했다. [측정]

`uv run --frozen python scripts/p3u21_crosscheck.py`는 예비 실행 21건을 다시 시뮬레이션하고 기존 방식으로 전체 추적을 읽는다. 균일 속도 대조군 11건은 기존 `htsim_graph`로, 혼합 속도 10건은 `htsim_breakout`으로 재실행했다. 모든 연결의 완료 시각, 이벤트 수, 전달 바이트, 추적 행 수, 경로 적법성, 평균 홉 수와 최대 링크 바이트가 일치했다. 원래 가중치 체크포인트가 필요하다. 대규모 본실험은 메모리 사용량 때문에 스트리밍 판독기를 유지한다. [측정]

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

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p3u21.py`](../../scripts/gate_units/p3u21.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261219T085700Z-d533734` |
| commit | `d533734` |
| 시작 (UTC) | 2026-12-19T08:57:00+00:00 |
| 걸린 시간 | 1분 46초 (106.121 s) |
| seed | `[1]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u21-pilot/20261219T085700Z-d533734/result.json`](../../results/p3u21-pilot/20261219T085700Z-d533734/result.json), [`run.log`](../../results/p3u21-pilot/20261219T085700Z-d533734/run.log) |

<!-- generated:end -->
