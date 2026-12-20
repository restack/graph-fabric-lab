# p3u20-physical-crossover

- 논문 대상: GPU 20,480개와 81,920개에서 ShuffleBox 배선을 반영한 rail별 RNG의 스위치·링크 수를 계산한다.
- 토폴로지와 라우팅: [ShuffleBox](../topologies/rng-shufflebox.md), [rail-optimized fat-tree](../topologies/rail-fat-tree.md), [spraypoint](../routing/spraypoint.md), [shortest-path](../routing/shortest-path.md)
- 트래픽: 같은 NIC 수를 가진 ToR끼리의 전속 순열이다. 배선마다 짧은 경로 수를 이용한 공격 세 개와 무작위 두 개를 만든다.
- 솔버: HiGHS PDLP를 한 스레드로 실행한다. 계산과 검산을 포함해 한 건당 한 시간 이내로 제한한다.
- 보고와 노트: [P3-U20의 탐색 규칙](../../phase3/notes/u20.md)

여기서는 NIC와 광섬유 한 쌍의 속도를 같게 둔다. 400G 포트 하나를 100G 네 레인으로 나누는 조건은 [별도 실험 H](p3u20-breakout.md)에서 다룬다.

ToR마다 완전한 4쌍 묶음을 최대한 사용한다. 시드 1–3에서 물리 링크 통과량 하한을 위반하면 해당 크기를 제외한다. 남은 후보의 LP에서 실행 가능한 흐름과 실제 분할 재생의 부하가 모두 1.0001 이하인지 검사한다. 첫 통과 크기를 고정한 뒤에 시드 4–6을 사용한다. 통과는 이 표본에 한정한다.

시드 1–3에서 처음 통과한 설계는 rail당 160대와 299대다. 새 배선의 15개 순열에서 160대는 15건, 299대는 9건만 통과했다. 나머지 6건은 시드 5와 6에서 과부하 하한을 확인했다. 이 검증 실패를 유지한 채 [확대 검사 D](p3u20-expanded-sample.md)를 별도로 진행했다.

<!-- generated:start -->

## 설정

`experiments/p3u20-physical-crossover.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u20-physical-crossover` |
| `kind` | `physical_crossover` |
| `seeds` | `[1, 2, 3, 4, 5, 6]` |
| `search_seeds` | `[1, 2, 3]` |
| `holdout_seeds` | `[4, 5, 6]` |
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
| `pass_tolerance` | `0.0001` |
| `workers` | `6` |
| `lp.solver` | `pdlp` |
| `lp.threads` | `1` |
| `lp.tolerance` | `1e-05` |
| `lp.time_limit` | `3480` |

`cases`:

| # | `gpus` | `ports` | `u8_tors` |
| --- | --- | --- | --- |
| 0 | `20480` | `64` | `147` |
| 1 | `81920` | `128` | `291` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u20-physical-crossover.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p3u20.py`](../../scripts/gate_units/p3u20.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261219T030442Z-0ba332b` |
| commit | `0ba332b` |
| 시작 (UTC) | 2026-12-19T03:04:42+00:00 |
| 걸린 시간 | 7분 5초 (425.339 s) |
| seed | `[1, 2, 3, 4, 5, 6]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u20-physical-crossover/20261219T030442Z-0ba332b/result.json`](../../results/p3u20-physical-crossover/20261219T030442Z-0ba332b/result.json), [`run.log`](../../results/p3u20-physical-crossover/20261219T030442Z-0ba332b/run.log) |

<!-- generated:end -->
