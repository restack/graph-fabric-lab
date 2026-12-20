# p3u22b-neighbor-cap

- 논문 대상: §6.8에서 GPU 81,920개 설계의 첫 홉 이웃을 출발지마다 최대 128개로 제한하고 두 단계의 가중치를 다시 계산한다.
- 입력은 [U20 H](p3u20-breakout.md)의 81,920 GPU 재배정 순열 9개다. [U22](p3u22-first-hop.md)의 보조 실험으로 분리했다.
- [ShuffleBox](../topologies/rng-shufflebox.md) 291대에서 링크는 100G 레인 단위다. [Spraypoint](../routing/spraypoint.md) p = 3, h = 4를 쓴다.
- U20 H의 정수 유량이 큰 이웃 128개를 출발지마다 고르고, 그 안에서 첫 홉과 중간 홉의 분할을 함께 푼다. 병렬 레인은 같은 이웃으로 센다.
- 솔버는 HiGHS PDLP다. LP당 스레드 1개, 동시에 최대 3개, 오차 설정 10⁻⁶을 쓴다.
- [연구 노트](../../phase3/notes/u22b.md)와 [장비 사양 대조](../../phase3/notes/u22-hardware.md)에서 이웃 수와 물리 레인 수를 구분한다.
- 재배정 순열 9건 모두 이웃 128개로 1:1 유량을 구성했다. [U21 정수 가중치 형식으로 재생한 부하](../../phase3/notes/u22b-weights.tsv)도 모두 1 이하였다. 활성 수요의 유체 결과이며 패킷 시간과 장비 지원은 미확인이다.

<!-- generated:start -->

## 설정

`experiments/p3u22b-neighbor-cap.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u22b-neighbor-cap` |
| `kind` | `neighbor_cap` |
| `seeds` | `[1, 2, 3, 25, 26, 27, 28, 29, 30]` |
| `gpus` | `81920` |
| `limit` | `128` |
| `selection` | `largest_full_flow_then_neighbor_id` |
| `source.experiment` | `p3u20-breakout` |
| `source.run` | `20261219T040925Z-98bdd5f` |
| `source.sha256` | `61be66b0bec15c8782519fdc2355a97c68e5ac976a6d7605c2eee192f5a61701` |
| `workers` | `3` |
| `lp.solver` | `pdlp` |
| `lp.threads` | `1` |
| `lp.tolerance` | `1e-06` |
| `lp.time_limit` | `3480` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u22b-neighbor-cap.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p3u22.py`](../../scripts/gate_units/p3u22.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261220T024950Z-fca1a54` |
| commit | `fca1a54` |
| 시작 (UTC) | 2026-12-20T02:49:50+00:00 |
| 걸린 시간 | 6분 30초 (389.918 s) |
| seed | `[1, 2, 3, 25, 26, 27, 28, 29, 30]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u22b-neighbor-cap/20261220T024950Z-fca1a54/result.json`](../../results/p3u22b-neighbor-cap/20261220T024950Z-fca1a54/result.json), [`run.log`](../../results/p3u22b-neighbor-cap/20261220T024950Z-fca1a54/run.log) |

<!-- generated:end -->
