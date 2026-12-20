# p3u22-first-hop

- 논문 대상: §6.8과 부록 E.1의 첫 홉 최적화. 표 16은 중간 홉에서 균등 분할을 유지할 때의 최소 부하를 구간으로 제시한다.
- 토폴로지와 라우팅: [ShuffleBox](../topologies/rng-shufflebox.md), [Spraypoint](../routing/spraypoint.md) p = 3, h = 4.
- 트래픽: [U20 H](p3u20-breakout.md)의 135개 순열을 쓴다. 주 표본은 U21에서 패킷 전송을 측정한 재배정 6건이다.
- 솔버: HiGHS PDLP, 오차 10⁻⁷, LP당 스레드 1개. 최대 3건을 동시에 푼다.
- 보고와 노트: [P3-U22](../../phase3/notes/u22.md)

첫 홉을 지난 뒤에는 목적지별 후보 레인에 균등하게 나눈다. 출발지의 분할을 새로 계산한다. 최대 링크 부하의 상한이 1 이하이면 가능하고, 하한이 1을 넘으면 불가능하다. 나머지는 미결이다. [추론]

U20 H의 135건 모두에서 최대 부하의 하한이 1을 넘었다. 중간 분할도 허용한 H의 정수 유량은 모두 1 미만이다. [계산표](../../phase3/notes/u22-data.md)와 [이웃 제한 실험](p3u22b-neighbor-cap.md)을 함께 본다. [측정]

<!-- generated:start -->

## 설정

`experiments/p3u22-first-hop.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u22-first-hop` |
| `kind` | `first_hop` |
| `seeds` | `[1, 2, 3, 25, 26, 27, 28, 29, 30]` |
| `primary_seeds` | `[1, 2, 3]` |
| `cases` | 아래 `cases` 표, 2행 |
| `spraypoint.p` | `3` |
| `spraypoint.h` | `4` |
| `source.experiment` | `p3u20-breakout` |
| `source.run` | `20261219T040925Z-98bdd5f` |
| `source.sha256` | `61be66b0bec15c8782519fdc2355a97c68e5ac976a6d7605c2eee192f5a61701` |
| `packet_sources` | 아래 `packet_sources` 표, 2행 |
| `workers` | `3` |
| `lp.solver` | `pdlp` |
| `lp.threads` | `1` |
| `lp.tolerance` | `1e-07` |
| `lp.time_limit` | `3480` |
| `flow_scale` | `4194304` |
| `price_bits` | `32` |
| `bound_scale` | `256` |

`cases`:

| # | `gpus` | `tors` | `fabric_ports` | `samples` |
| --- | --- | --- | --- | --- |
| 0 | `20480` | `147` | `46` | `69` |
| 1 | `81920` | `291` | `92` | `66` |

`packet_sources`:

| # | `experiment` | `run` | `sha256` |
| --- | --- | --- | --- |
| 0 | `p3u21-packets-20480` | `20261219T090041Z-7454bbc` | `2c319b585a73f3c6a55c1dcea8ff52cc37678b3d28e7865f851ede50d2b8d98b` |
| 1 | `p3u21-packets-81920` | `20261219T091838Z-bf45c02` | `ea50deb3a5439208a8da23ed91a6ec582c57259217b5acab5b86873814134d58` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u22-first-hop.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p3u22.py`](../../scripts/gate_units/p3u22.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261220T021831Z-f6d730f` |
| commit | `f6d730f` |
| 시작 (UTC) | 2026-12-20T02:18:31+00:00 |
| 걸린 시간 | 28분 4초 (1684.022 s) |
| seed | `[1, 2, 3, 25, 26, 27, 28, 29, 30]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u22-first-hop/20261220T021831Z-f6d730f/result.json`](../../results/p3u22-first-hop/20261220T021831Z-f6d730f/result.json), [`run.log`](../../results/p3u22-first-hop/20261220T021831Z-f6d730f/run.log) |

<!-- generated:end -->
