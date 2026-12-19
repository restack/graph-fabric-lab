# p3u20-reassigned-tight

- 논문 대상: F에서 상한이 1 이하이거나 하한이 1.0001 초과라는 증거가 없는 두 순열을 정밀하게 다시 계산한다.
- 토폴로지와 라우팅: [ShuffleBox](../topologies/rng-shufflebox.md), [Spraypoint](../routing/spraypoint.md) p = 3, h = 4
- 트래픽: [F의 결과](p3u20-reassigned-load.md)에 고정된 300대 배선 시드 7과 18의 재배정 순열이다.
- 솔버: HiGHS PDLP, 허용 오차 10⁻⁸, 각 LP 한 스레드와 한 시간 이내.
- 보고와 노트: [P3-U20 §6.2](../../phase3/notes/u20.md)

같은 수요를 다시 푼 결과다. 새 표본으로 집계하지 않는다. 허용치 안에서의 통과와 정확한 용량 1에서의 실행 가능성을 따로 보고한다.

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

`results/`에 git이 무시하지 않는 실행 기록이 없다.

<!-- generated:end -->
