# p3u22c-equal-slots

- 논문 대상: §6.7, 부록 D에 사용한 배선에서 첫 홉과 중간 홉의 분할을 표시하는 데 필요한 동일 확률 슬롯 수다. v1.3.0 이후의 사후 분석이다.
- [U22](p3u22-first-hop.md)에서 쓴 [ShuffleBox](../topologies/rng-shufflebox.md) 4×100G 배선 18개와 순열 135건을 그대로 쓴다. [Spraypoint](../routing/spraypoint.md) 후보는 그대로다.
- [U22b](p3u22b-neighbor-cap.md)의 이웃 수와 구별한다. 여기서는 첫 홉에서 슬롯 하나가 이웃 하나를 고르고 같은 이웃의 병렬 레인 사이에서는 균등하게 나눈다. 행마다 슬롯 수를 다르게 고를 수 있다.
- 솔버는 쓰지 않는다. 각 출발지에 대해 슬롯 수를 열거하고 U20 H의 정수 유량을 100G 단위 경로로 다시 배정한다. 탐색 실패는 미결이다.
- [연구 노트](../../phase3/notes/u22c.md)에 하한, 구성 절차, 사전 점검 범위를 기록했다.
- 1:1에 필요한 슬롯 수 상한의 최솟값은 20,480 GPU 69건에서 72개, 81,920 GPU 66건에서 144개다. [구간별 검산](../../phase3/notes/u22c-widths.tsv)에서는 행마다 슬롯 수를 달리 정할 수 있다. [측정]

<!-- generated:start -->

## 설정

`experiments/p3u22c-equal-slots.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u22c-equal-slots` |
| `kind` | `equal_slots` |
| `seeds` | `[1, 2, 3, 25, 26, 27, 28, 29, 30]` |
| `source.experiment` | `p3u22-first-hop` |
| `source.run` | `20261220T021831Z-f6d730f` |
| `source.sha256` | `50e4f2e5cf923091b34199de4c1cab847e37cc5274def4b1321856800f14fe84` |
| `cases` | 아래 `cases` 표, 2행 |
| `repair_seed` | `1` |
| `repair_limit` | `50000` |

`cases`:

| # | `gpus` | `tors` | `samples` | `slots` |
| --- | --- | --- | --- | --- |
| 0 | `20480` | `147` | `69` | `64` |
| 1 | `81920` | `291` | `66` | `128` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u22c-equal-slots.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p3u22.py`](../../scripts/gate_units/p3u22.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261220T031646Z-d0bdf1c` |
| commit | `d0bdf1c` |
| 시작 (UTC) | 2026-12-20T03:16:46+00:00 |
| 걸린 시간 | 44초 (43.668 s) |
| seed | `[1, 2, 3, 25, 26, 27, 28, 29, 30]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u22c-equal-slots/20261220T031646Z-d0bdf1c/result.json`](../../results/p3u22c-equal-slots/20261220T031646Z-d0bdf1c/result.json), [`run.log`](../../results/p3u22c-equal-slots/20261220T031646Z-d0bdf1c/run.log) |

<!-- generated:end -->
