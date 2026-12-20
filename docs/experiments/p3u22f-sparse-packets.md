# p3u22f-sparse-packets

- 논문 대상: 그림 8과 표 17에서 중간 행을 줄인 뒤 정수 가중치 변환 방식에 따른 유체 부하와 패킷 완료 시간을 비교한다. [ShuffleBox](../topologies/rng-shufflebox.md) 배선을 사용한다.
- [U22e](p3u22e-pointing-rows.md)가 선택한 [Spraypoint](../routing/spraypoint.md) 분할을 전체 확률 기준과 행별 최대 확률 기준으로 각각 정수화한다.
- 여섯 입력 모두에서 두 변환의 유체 부하와 패킷 완료 시간을 검사한다. 각 규모의 첫 시드는 원래 U21 전체 가중치 실행을 반복해 대조한다.
- [실험 노트](../../phase3/notes/u22f.md)에 가중치 표현과 비교 규칙을 기록했다.
- [12건의 비교](../../phase3/notes/u22f-times.tsv) 모두 전체 LP 대비 완료 시간이 1.05배 이하였다. 유체 부하가 1 이하인 파일은 행별 최댓값 방식을 쓴 여섯 개였다. [측정]

<!-- generated:start -->

## 설정

`experiments/p3u22f-sparse-packets.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u22f-sparse-packets` |
| `kind` | `slot_packets` |
| `seeds` | `[1, 2, 3]` |
| `cases` | 아래 `cases` 표, 2행 |
| `repeat_seed` | `1` |
| `workers` | `3` |
| `overhead_limit` | `1.05` |
| `binary_sha256` | `6fc11564451073021294bd382496b156c26cc5b7c6ac4ffd6f1e67c48d97dd12` |
| `sources.first_only.experiment` | `p3u22-first-hop` |
| `sources.first_only.run` | `20261220T021831Z-f6d730f` |
| `sources.first_only.sha256` | `50e4f2e5cf923091b34199de4c1cab847e37cc5274def4b1321856800f14fe84` |
| `sources.sparse.experiment` | `p3u22e-pointing-rows` |
| `sources.sparse.run` | `20261220T041617Z-23ef0a8` |
| `sources.sparse.sha256` | `30401779645a011ae2b6fb1e4998e5b4b8af0c969ec4feb8982b75d54ff17759` |

`cases`:

| # | `gpus` | `tors` | `variants` |
| --- | --- | --- | --- |
| 0 | `20480` | `147` | `[sparse_scale, sparse_max]` |
| 1 | `81920` | `291` | `[sparse_scale, sparse_max]` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u22f-sparse-packets.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p3u22f.py`](../../scripts/gate_units/p3u22f.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261220T042955Z-427c9ef` |
| commit | `427c9ef` |
| 시작 (UTC) | 2026-12-20T04:29:55+00:00 |
| 걸린 시간 | 1시간 15분 (4501.123 s) |
| seed | `[1, 2, 3]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u22f-sparse-packets/20261220T042955Z-427c9ef/result.json`](../../results/p3u22f-sparse-packets/20261220T042955Z-427c9ef/result.json), [`run.log`](../../results/p3u22f-sparse-packets/20261220T042955Z-427c9ef/run.log) |

<!-- generated:end -->
