# p3u20-expanded-sample

- 논문 대상: P3-U20에서 299대 설계가 새 배선 검증에 실패한 뒤 표본을 늘려 크기를 다시 선택한다.
- 토폴로지와 라우팅: [ShuffleBox](../topologies/rng-shufflebox.md), [rail-optimized fat-tree](../topologies/rail-fat-tree.md), [spraypoint](../routing/spraypoint.md), [shortest-path](../routing/shortest-path.md)
- 트래픽: 시드당 5개 순열을 사용한다. 탐색 시드는 1–12, 새 배선의 시드는 13–18이다.
- 솔버: HiGHS PDLP 한 스레드, LP당 1시간 이내. 정수 흐름이나 링크 가격으로 판정을 검산한다.
- 보고와 노트: [P3-U20 §5](../../phase3/notes/u20.md)

여기서는 NIC와 광섬유 한 쌍의 속도를 같게 둔다. 400G 포트 하나를 100G 네 레인으로 나누는 조건은 [별도 실험 H](p3u20-breakout.md)에서 다룬다.

20,480 GPU에서는 160대, 81,920 GPU에서는 300대부터 한 대씩 늘린다. 각 규모에서 탐색용 60개를 통과하는 첫 설계를 고정하고 새 순열 30개를 검사한다. 더 작은 크기를 제외한 근거는 [기존 실험](p3u20-physical-crossover.md)에서 확인한다. 기존 실험의 판정은 유지한다.

시드 1–12에서 rail당 160대와 300대를 선택했고, 시드 13–18의 새 순열은 규모별로 30건씩 모두 통과했다. 배선한 Clos 대비 스위치는 각각 21.18%, 25.37% 적다. 이 절감률은 정해진 표본에서 측정했다. 이후 [링크 공유를 이용한 공격](p3u20-shared-links.md)은 300대의 시드 5에서 어떤 경로로도 감당할 수 없는 순열을 찾았다.

<!-- generated:start -->

## 설정

`experiments/p3u20-expanded-sample.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u20-expanded-sample` |
| `kind` | `physical_crossover` |
| `seeds` | `[1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18]` |
| `search_seeds` | `[1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]` |
| `holdout_seeds` | `[13, 14, 15, 16, 17, 18]` |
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

| # | `gpus` | `ports` | `u8_tors` | `first_n` |
| --- | --- | --- | --- | --- |
| 0 | `20480` | `64` | `147` | `160` |
| 1 | `81920` | `128` | `291` | `300` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u20-expanded-sample.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p3u20.py`](../../scripts/gate_units/p3u20.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261219T032818Z-413d5fe` |
| commit | `413d5fe` |
| 시작 (UTC) | 2026-12-19T03:28:18+00:00 |
| 걸린 시간 | 12분 26초 (745.656 s) |
| seed | `[1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u20-expanded-sample/20261219T032818Z-413d5fe/result.json`](../../results/p3u20-expanded-sample/20261219T032818Z-413d5fe/result.json), [`run.log`](../../results/p3u20-expanded-sample/20261219T032818Z-413d5fe/run.log) |

<!-- generated:end -->
