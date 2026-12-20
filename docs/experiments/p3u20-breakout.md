# p3u20-breakout

- 논문 대상: U8의 두 스위치 수를 고정하고 400G 포트를 4×100G로 나눴을 때의 링크 부하와 비용을 검사한다.
- 토폴로지와 라우팅: [ShuffleBox](../topologies/rng-shufflebox.md), [Spraypoint](../routing/spraypoint.md) p = 3, h = 4. [논리 정규 그래프](../topologies/rng-random-regular.md)에서 기존 수요를 복원하고 [rail별 Clos](../topologies/rail-fat-tree.md)의 비용과 비교한다. Clos의 [최단 경로](../routing/shortest-path.md) LP는 다시 풀지 않는다.
- 트래픽: 시드 1–3의 [A 입력](p3u20-baseline.md) 39개와 새 공격 24개, 시드 25–30의 [G 방식](p3u20-fixed-confirmation.md) 순열 72개다.
- 솔버: 단일 스레드 HiGHS PDLP 오차 10⁻⁵. LP 한 건은 1시간 이내다.
- 보고와 노트: [P3-U20 H](../../phase3/notes/u20h.md)

NIC 1개당 100G 네 단위를 보내고 패브릭 포트 1개당 네 레인을 쓴다. 스위치 포트 수와 총 전송률은 U8과 같다. 레인 수와 400G 포트 쌍으로 환산한 수량은 따로 센다.

**표본 135건 모두에 용량 1 이내의 정수 흐름이 있다.** GPU 20,480개에서는 rail당 147대에 69건, 81,920개에서는 291대에 66건을 풀었다. 새 배선 시드 25–30의 36건씩도 전부 통과했다. 아래는 새 시드에서 최대 링크 부하의 평균 [최소, 최대]다. [측정]

| rail당 ToR | LP 분할 재생 | 균등 분할 | 가장 큰 정수 흐름 상한 |
|---:|---:|---:|---:|
| 147 | 0.93373 [0.91892, 0.97353] | 3.72277 [3.32141, 4.59757] | 3989/4096 |
| 291 | 0.93989 [0.93046, 0.96728] | 4.10106 [3.64947, 4.99004] | 991/1024 |

이 표본에서 배선한 Clos 대비 스위치 수 절감률은 두 규모 모두 27.6%다. 수요에 맞춘 경로 분할과 ToR당 184·368개 레인이 필요하다. 실제 장치의 지원 범위와 모든 순열에 대한 보장은 확인하지 않았다. 후속 [P3-U21](../../phase3/notes/u21.md)은 기존 시드 1–3의 배선으로 Ring·MoE와 재배정 순열 6개의 패킷 전송 시간을 측정했다. [측정, 추론]

<!-- generated:start -->

## 설정

`experiments/p3u20-breakout.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u20-breakout` |
| `kind` | `physical_breakout` |
| `seeds` | `[1, 2, 3, 25, 26, 27, 28, 29, 30]` |
| `historical_seeds` | `[1, 2, 3]` |
| `holdout_seeds` | `[25, 26, 27, 28, 29, 30]` |
| `source.experiment` | `p3u20-baseline` |
| `source.run` | `20261219T032106Z-3825a90` |
| `source.sha256` | `c8b55e0d64926c0e89a326ab6b5edc82157f0343e403282f364cd27cbb8ddde7` |
| `units.port_gbps` | `400` |
| `units.nic_gbps` | `400` |
| `units.lane_gbps` | `100` |
| `units.lanes_per_port` | `4` |
| `cases` | 아래 `cases` 표, 2행 |
| `plant.rooms` | `10` |
| `plant.alpha` | `1.0` |
| `plant.spare` | `0.0` |
| `plant.wiring` | `xor` |
| `plant.max_connectors` | `7` |
| `plant.keep_parallel` | `true` |
| `spraypoint.p` | `3` |
| `spraypoint.h` | `4` |
| `draws.counting` | `[0, 1, 2]` |
| `draws.search` | `[0, 1]` |
| `stress.stream` | `91` |
| `stress.weights` | `[1, 2]` |
| `stress.rounds` | `12` |
| `pass_tolerance` | `0.0001` |
| `strict_witness` | `true` |
| `workers` | `3` |
| `lp.solver` | `pdlp` |
| `lp.threads` | `1` |
| `lp.tolerance` | `1e-05` |
| `lp.time_limit` | `3480` |

`cases`:

| # | `gpus` | `ports` | `u8_tors` | `n` | `fabric_ports` |
| --- | --- | --- | --- | --- | --- |
| 0 | `20480` | `64` | `147` | `147` | `46` |
| 1 | `81920` | `128` | `291` | `291` | `92` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u20-breakout.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p3u20.py`](../../scripts/gate_units/p3u20.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261219T040925Z-98bdd5f` |
| commit | `98bdd5f` |
| 시작 (UTC) | 2026-12-19T04:09:25+00:00 |
| 걸린 시간 | 53분 24초 (3204.059 s) |
| seed | `[1, 2, 3, 25, 26, 27, 28, 29, 30]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u20-breakout/20261219T040925Z-98bdd5f/result.json`](../../results/p3u20-breakout/20261219T040925Z-98bdd5f/result.json), [`run.log`](../../results/p3u20-breakout/20261219T040925Z-98bdd5f/run.log) |

<!-- generated:end -->
