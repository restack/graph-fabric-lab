# p3u22e-pointing-rows

- 논문 대상: §5.4와 §6.7의 [ShuffleBox](../topologies/rng-shufflebox.md) 재배정 순열에 필요한 중간 분할을 분석한다.
- [P3-U22](p3u22-first-hop.md)의 주 표본 여섯 건에서 [Spraypoint](../routing/spraypoint.md) 중간 분할을 바꾸는 논리 행 수를 줄이는 사후 실험이다.
- [물리 배선 H](p3u20-breakout.md)에서 균등 분할과 개별 경로에 직접 배정한 유량을 함께 쓴다. LP를 세 번 풀고 매번 원래 용량에서 유량과 가격을 검산한다.
- [실험 노트](../../phase3/notes/u22e.md)에 예비 계산, 비용 갱신과 선택 규칙을 기록했다.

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

`results/`에 git이 무시하지 않는 실행 기록이 없다.

<!-- generated:end -->
