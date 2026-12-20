# p3u20-reassigned-load

- 논문 대상: 공유 링크 하한을 높인 순열을 D의 고정 설계에 적용해 같은 경로 집합에서의 부하를 측정한다.
- 토폴로지와 라우팅: [ShuffleBox](../topologies/rng-shufflebox.md), [Spraypoint](../routing/spraypoint.md) p = 3, h = 4
- 트래픽: D의 두 설계와 시드 1–18의 각 배선에서 E의 하한이 가장 높은 순열 하나를 사용한다. 입력은 [E 기록](p3u20-shared-links.md)의 SHA-256으로 고정한다.
- 솔버: HiGHS PDLP 한 스레드, 6개 병렬 실행, LP당 한 시간 이내다.
- 보고와 노트: [P3-U20](../../phase3/notes/u20.md)

여기서는 NIC와 광섬유 한 쌍의 속도를 같게 둔다. 400G 포트 하나를 100G 네 레인으로 나누는 조건은 [별도 실험 H](p3u20-breakout.md)에서 다룬다.

E의 결과를 보고 추가한 검사다. 배선과 스위치 수를 고정하고 36개 순열의 부하를 계산한다. 통과에는 실행 가능한 흐름과 분할 재생 부하가 모두 1.0001 이하인 최적해가 필요하다. 불가 판정에는 해당 경로의 가격 하한이 1.0001을 초과한다는 증명서가 필요하다.

160대는 18/18 통과했다. 300대에서는 12건이 통과했고 시드 3·5·10·15·17의 과부하가 증명됐다. 시드 18은 재생한 부하가 허용치를 넘었으나 가격 하한이 1.0001 이하라 미결이다. 시드 7의 정수 흐름은 1을 넘고 1.0001 이하였다. [정밀 재풀이 F2](p3u20-reassigned-tight.md)에서 시드 7은 1 이하의 흐름이 확인됐고, 시드 18은 1을 초과하면서 허용치 안에만 든다.

<!-- generated:start -->

## 설정

`experiments/p3u20-reassigned-load.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u20-reassigned-load` |
| `kind` | `reassigned_load` |
| `seeds` | `[1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18]` |
| `source.experiment` | `p3u20-shared-links` |
| `source.run` | `20261219T034336Z-09eb9b8` |
| `source.sha256` | `26585839d8139b51d9a8eb8265afd270e87594c0007f1ca5196e85e1139128af` |
| `cases` | 아래 `cases` 표, 2행 |
| `plant.rooms` | `10` |
| `plant.alpha` | `1.0` |
| `plant.spare` | `0.0` |
| `plant.wiring` | `xor` |
| `plant.max_connectors` | `7` |
| `plant.keep_parallel` | `true` |
| `spraypoint.p` | `3` |
| `spraypoint.h` | `4` |
| `pass_tolerance` | `0.0001` |
| `workers` | `6` |
| `lp.solver` | `pdlp` |
| `lp.threads` | `1` |
| `lp.tolerance` | `1e-05` |
| `lp.time_limit` | `3480` |

`cases`:

| # | `gpus` | `ports` | `n` | `d` | `graph` |
| --- | --- | --- | --- | --- | --- |
| 0 | `20480` | `64` | `160` | `48` | `shufflebox` |
| 1 | `81920` | `128` | `300` | `92` | `shufflebox` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u20-reassigned-load.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p3u20.py`](../../scripts/gate_units/p3u20.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261219T034958Z-dafec72` |
| commit | `dafec72` |
| 시작 (UTC) | 2026-12-19T03:49:58+00:00 |
| 걸린 시간 | 43초 (42.518 s) |
| seed | `[1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u20-reassigned-load/20261219T034958Z-dafec72/result.json`](../../results/p3u20-reassigned-load/20261219T034958Z-dafec72/result.json), [`run.log`](../../results/p3u20-reassigned-load/20261219T034958Z-dafec72/run.log) |

<!-- generated:end -->
