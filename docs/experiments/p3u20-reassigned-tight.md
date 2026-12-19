# p3u20-reassigned-tight

- 논문 대상: F에서 상한이 1 이하이거나 하한이 1.0001 초과라는 증거가 없는 두 순열을 정밀하게 다시 계산한다.
- 토폴로지와 라우팅: [ShuffleBox](../topologies/rng-shufflebox.md), [Spraypoint](../routing/spraypoint.md) p = 3, h = 4
- 트래픽: [F의 결과](p3u20-reassigned-load.md)에 고정된 300대 배선 시드 7과 18의 재배정 순열이다.
- 솔버: HiGHS PDLP, 허용 오차 10⁻⁸, 각 LP 한 스레드와 한 시간 이내.
- 보고와 노트: [P3-U20 §6.2](../../phase3/notes/u20.md)

여기서는 NIC와 광섬유 한 쌍의 속도를 같게 둔다. 400G 포트 하나를 100G 네 레인으로 나누는 조건은 [별도 실험 H](p3u20-breakout.md)에서 다룬다.

같은 수요를 다시 푼 결과다. 새 표본으로 집계하지 않는다.

| 시드 | F에서 얻은 증거 | F2의 정수 흐름 상한 | Spraypoint 판정 |
|---:|---:|---:|---|
| 7 | 상한 16385/16384 | 65517/65536 | 1 이하에서 전달 가능 |
| 18 | 하한 37724424183853/37721470972620 | 8389429/8388608 | 1 초과, 1.0001 이내 |

두 번의 계산에서 시드별 배선, 수요와 경로가 같아 증거를 결합할 수 있다. 시드 18의 최적 부하는 바깥쪽으로 반올림해 [1.00007828, 1.00009788]에 있다. F에서 미결이던 이 경우는 허용치에서만 통과한다. [측정, F·F2]

<!-- generated:start -->

## 설정

`experiments/p3u20-reassigned-tight.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u20-reassigned-tight` |
| `kind` | `reassigned_load` |
| `seeds` | `[7, 18]` |
| `source.experiment` | `p3u20-shared-links` |
| `source.run` | `20261219T034336Z-09eb9b8` |
| `source.sha256` | `26585839d8139b51d9a8eb8265afd270e87594c0007f1ca5196e85e1139128af` |
| `refine.experiment` | `p3u20-reassigned-load` |
| `refine.run` | `20261219T034958Z-dafec72` |
| `refine.sha256` | `9e0a65cb044f87804be08139f3b86cd824d429a0c7ace106028405699a893be3` |
| `cases` | 아래 `cases` 표, 1행 |
| `plant.rooms` | `10` |
| `plant.alpha` | `1.0` |
| `plant.spare` | `0.0` |
| `plant.wiring` | `xor` |
| `plant.max_connectors` | `7` |
| `plant.keep_parallel` | `true` |
| `spraypoint.p` | `3` |
| `spraypoint.h` | `4` |
| `pass_tolerance` | `0.0001` |
| `workers` | `2` |
| `lp.solver` | `pdlp` |
| `lp.threads` | `1` |
| `lp.tolerance` | `1e-08` |
| `lp.time_limit` | `3480` |

`cases`:

| # | `gpus` | `ports` | `n` | `d` | `graph` |
| --- | --- | --- | --- | --- | --- |
| 0 | `81920` | `128` | `300` | `92` | `shufflebox` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u20-reassigned-tight.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p3u20.py`](../../scripts/gate_units/p3u20.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261219T035304Z-bc57a51` |
| commit | `bc57a51` |
| 시작 (UTC) | 2026-12-19T03:53:04+00:00 |
| 걸린 시간 | 7.6초 (7.568 s) |
| seed | `[7, 18]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u20-reassigned-tight/20261219T035304Z-bc57a51/result.json`](../../results/p3u20-reassigned-tight/20261219T035304Z-bc57a51/result.json), [`run.log`](../../results/p3u20-reassigned-tight/20261219T035304Z-bc57a51/run.log) |

<!-- generated:end -->
