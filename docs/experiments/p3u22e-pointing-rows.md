# p3u22e-pointing-rows

- 논문 대상: 부록 E의 표 16에서 첫 홉 후보를 제한하지 않았을 때 균등 분할을 바꿔야 하는 중간 행 수의 범위를 구한다. [ShuffleBox](../topologies/rng-shufflebox.md) 배선을 사용한다.
- [P3-U22](p3u22-first-hop.md)의 주 표본 여섯 건에서 [Spraypoint](../routing/spraypoint.md) 중간 분할을 바꾸는 논리 행 수를 줄이는 사후 실험이다.
- [물리 배선 H](p3u20-breakout.md)에서 균등 분할과 개별 경로에 직접 배정한 유량을 함께 쓴다. LP를 세 번 풀고 매번 원래 용량에서 유량과 가격을 검산한다.
- [실험 노트](../../phase3/notes/u22e.md)에 예비 계산, 비용 갱신과 선택 규칙을 기록했다.

## 결과

GPU 20,480개와 81,920개에서 U20 H 정수 해 대비 변경 행 수는 시드별 평균 49.05%와 52.14% 줄었다. 여섯 구성 모두 유체 1:1을 지켰지만 각각 147대 또는 291대 전체에서 중간 분할을 바꿨다. [회차별 검산](../../phase3/notes/u22e-rows.tsv)은 가능한 구성과 필요량의 하한을 구분한다.

<!-- generated:start -->

## 설정

`experiments/p3u22e-pointing-rows.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u22e-pointing-rows` |
| `kind` | `sparse_pointing` |
| `seeds` | `[1, 2, 3]` |
| `gpus` | `[20480, 81920]` |
| `source.experiment` | `p3u22-first-hop` |
| `source.run` | `20261220T021831Z-f6d730f` |
| `source.sha256` | `50e4f2e5cf923091b34199de4c1cab847e37cc5274def4b1321856800f14fe84` |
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
uv run rnglab run experiments/p3u22e-pointing-rows.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p3u22e.py`](../../scripts/gate_units/p3u22e.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261220T041617Z-23ef0a8` |
| commit | `23ef0a8` |
| 시작 (UTC) | 2026-12-20T04:16:17+00:00 |
| 걸린 시간 | 10분 46초 (645.668 s) |
| seed | `[1, 2, 3]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u22e-pointing-rows/20261220T041617Z-23ef0a8/result.json`](../../results/p3u22e-pointing-rows/20261220T041617Z-23ef0a8/result.json), [`run.log`](../../results/p3u22e-pointing-rows/20261220T041617Z-23ef0a8/run.log) |

<!-- generated:end -->
