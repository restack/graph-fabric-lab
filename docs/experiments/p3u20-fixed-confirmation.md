# p3u20-fixed-confirmation

- 논문 대상: 기존 300대에서 링크 공유를 이용한 반례가 나왔다. 바로 다음 크기와 기존 160대 설계에 같은 검사를 한다.
- 토폴로지와 라우팅: [ShuffleBox](../topologies/rng-shufflebox.md)와 [Spraypoint](../routing/spraypoint.md) p = 3, h = 4. 스위치·링크 수의 기준은 [rail별 Clos](../topologies/rail-fat-tree.md)다. Clos의 [최단 경로](../routing/shortest-path.md) LP는 다시 풀지 않는다.
- 트래픽: [D](p3u20-expanded-sample.md)의 다섯 입력과 [E2](p3u20-shared-links.md)의 절차로 배선마다 선정한 재배정 순열 하나.
- 솔버: HiGHS PDLP, 허용 오차 10⁻⁸, 각 LP 한 스레드와 한 시간 이내.
- 보고와 노트: [P3-U20 §6.3](../../phase3/notes/u20.md)

여기서는 NIC와 광섬유 한 쌍의 속도를 같게 둔다. 400G 포트 하나를 100G 네 레인으로 나누는 조건은 [별도 실험 H](p3u20-breakout.md)에서 다룬다.

시드 1–18은 301대에서만 계산하고, 새 시드 19–24는 160대와 301대에서 각각 검사한다. 허용치 1.0001에서의 판정과 정수 흐름으로 입증한 상한을 따로 기록한다.

<!-- generated:start -->

## 설정

`experiments/p3u20-fixed-confirmation.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u20-fixed-confirmation` |
| `kind` | `fixed_confirmation` |
| `seeds` | `[1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24]` |
| `historical_seeds` | `[1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18]` |
| `holdout_seeds` | `[19, 20, 21, 22, 23, 24]` |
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
| `workers` | `6` |
| `lp.solver` | `pdlp` |
| `lp.threads` | `1` |
| `lp.tolerance` | `1e-08` |
| `lp.time_limit` | `3480` |

`cases`:

| # | `gpus` | `ports` | `u8_tors` | `n` | `d` | `stages` |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | `20480` | `64` | `147` | `160` | `48` | `[holdout]` |
| 1 | `81920` | `128` | `291` | `301` | `92` | `[historical, holdout]` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u20-fixed-confirmation.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p3u20.py`](../../scripts/gate_units/p3u20.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261219T040059Z-42e4f12` |
| commit | `42e4f12` |
| 시작 (UTC) | 2026-12-19T04:00:59+00:00 |
| 걸린 시간 | 3시간 31분 (12713.357 s) |
| seed | `[1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u20-fixed-confirmation/20261219T040059Z-42e4f12/result.json`](../../results/p3u20-fixed-confirmation/20261219T040059Z-42e4f12/result.json), [`run.log`](../../results/p3u20-fixed-confirmation/20261219T040059Z-42e4f12/run.log) |

<!-- generated:end -->
