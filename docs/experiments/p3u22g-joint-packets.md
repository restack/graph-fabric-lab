# p3u22g-joint-packets

- 논문 대상: 그림 8과 표 17에서 첫 홉 후보를 128개로 고정하고 중간 행을 줄인 표의 패킷 완료 시간을 측정한다. [ShuffleBox](../topologies/rng-shufflebox.md) 배선을 사용한다.
- [첫 홉 이웃 128개와 중간 행 변경을 함께 제한한 구성](p3u22g-joint-pointing.md)을 [Spraypoint](../routing/spraypoint.md) 패킷으로 검증한다.
- 각 구성의 행별 최댓값 방식만 측정한다. 시드 1에서 U21 전체 LP 대조를 반복한다. 고정 배율 방식은 [유체 계산](../../phase3/notes/u22g.md)까지 확인한다.

## 결과

[시드별 시간](../../phase3/notes/u22g-times.tsv)을 같은 배선의 U21 전체 LP로 나누면 평균 1.0175배이고 세 시드 모두 1.05배 이하였다. 균등 분산 Clos와 비교하면 평균 1.1855배였다. 제어용 재실행은 원본과 일치했다. 가중치 계산과 설치 시간은 제외했다. [다른 두 표와의 보조 비교](../../phase3/notes/u22g.md#61-같은-세-순열의-다른-구성과-비교)에서는 시드별로 시간 차이의 방향이 달랐다.

<!-- generated:start -->

## 설정

`experiments/p3u22g-joint-packets.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u22g-joint-packets` |
| `kind` | `slot_packets` |
| `seeds` | `[1, 2, 3]` |
| `cases` | 아래 `cases` 표, 1행 |
| `repeat_seed` | `1` |
| `workers` | `2` |
| `overhead_limit` | `1.05` |
| `binary_sha256` | `6fc11564451073021294bd382496b156c26cc5b7c6ac4ffd6f1e67c48d97dd12` |
| `sources.first_only.experiment` | `p3u22-first-hop` |
| `sources.first_only.run` | `20261220T021831Z-f6d730f` |
| `sources.first_only.sha256` | `50e4f2e5cf923091b34199de4c1cab847e37cc5274def4b1321856800f14fe84` |
| `sources.sparse.experiment` | `p3u22g-joint-pointing` |
| `sources.sparse.run` | `20261220T044355Z-ee368ed` |
| `sources.sparse.sha256` | `ca6db8898b610ad23075aaab51a973fd631eb911284d02db5eb2b214a2bd3e76` |

`cases`:

| # | `gpus` | `tors` | `variants` |
| --- | --- | --- | --- |
| 0 | `81920` | `291` | `[sparse_max]` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u22g-joint-packets.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p3u22g_packets.py`](../../scripts/gate_units/p3u22g_packets.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261220T053602Z-752e40d` |
| commit | `752e40d` |
| 시작 (UTC) | 2026-12-20T05:36:02+00:00 |
| 걸린 시간 | 50분 0초 (3000.39 s) |
| seed | `[1, 2, 3]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u22g-joint-packets/20261220T053602Z-752e40d/result.json`](../../results/p3u22g-joint-packets/20261220T053602Z-752e40d/result.json), [`run.log`](../../results/p3u22g-joint-packets/20261220T053602Z-752e40d/run.log) |

<!-- generated:end -->
