# p3u22g-joint-pointing

- 논문 대상: 부록 E의 표 16에서 GPU 81,920개 설계의 첫 홉 후보를 128개로 고정하고 필요한 중간 행 수의 범위를 구한다. [ShuffleBox](../topologies/rng-shufflebox.md) 배선을 사용한다.
- [U22b](p3u22b-neighbor-cap.md)와 같은 첫 홉 이웃 128개 안에서 [U22e](p3u22e-pointing-rows.md)의 세 목적함수로 [Spraypoint](../routing/spraypoint.md) 중간 분할 변경 행 수를 줄인다.
- 하한은 선택한 첫 홉 집합에 한한다. 다른 이웃 조합의 해에 대해서는 [실험 노트](../../phase3/notes/u22g.md)의 조건을 적용할 수 없다.

## 결과

세 시드에서 LP를 세 번씩 풀어 유체 용량을 지킨 [정수 해 9개](../../phase3/notes/u22g-rows.tsv)를 얻었다. 각 시드에서 고른 해의 중간 분할 변경 행은 같은 이웃을 허용한 U22b보다 평균 32.24% 적었다. 모두 스위치 291대에서 변경이 있었다. [가중치 변환](../../phase3/notes/u22g-weights.tsv) 후에는 행별 최댓값 방식 세 건만 유체 용량을 지켰다. [패킷 실험](p3u22g-joint-packets.md)에서 이 세 표로 보냈다.

<!-- generated:start -->

## 설정

`experiments/p3u22g-joint-pointing.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u22g-joint-pointing` |
| `kind` | `sparse_pointing` |
| `seeds` | `[1, 2, 3]` |
| `gpus` | `[81920]` |
| `source.experiment` | `p3u22-first-hop` |
| `source.run` | `20261220T021831Z-f6d730f` |
| `source.sha256` | `50e4f2e5cf923091b34199de4c1cab847e37cc5274def4b1321856800f14fe84` |
| `neighbor_source.experiment` | `p3u22b-neighbor-cap` |
| `neighbor_source.run` | `20261220T024950Z-fca1a54` |
| `neighbor_source.sha256` | `97bf7d6a480dab73d93b269761296d7efed260cc4cad16867a3b4fd0a6bad48b` |
| `limit` | `128` |
| `rounds` | `3` |
| `margin_denominator` | `1024` |
| `offset_denominator` | `10` |
| `flow_scale` | `262144` |
| `price_bits` | `32` |
| `bound_scale` | `256` |
| `workers` | `3` |
| `lp.solver` | `pdlp` |
| `lp.threads` | `1` |
| `lp.tolerance` | `1e-07` |
| `lp.time_limit` | `3430` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u22g-joint-pointing.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p3u22g.py`](../../scripts/gate_units/p3u22g.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261220T044355Z-ee368ed` |
| commit | `ee368ed` |
| 시작 (UTC) | 2026-12-20T04:43:55+00:00 |
| 걸린 시간 | 7분 23초 (442.98 s) |
| seed | `[1, 2, 3]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u22g-joint-pointing/20261220T044355Z-ee368ed/result.json`](../../results/p3u22g-joint-pointing/20261220T044355Z-ee368ed/result.json), [`run.log`](../../results/p3u22g-joint-pointing/20261220T044355Z-ee368ed/run.log) |

<!-- generated:end -->
