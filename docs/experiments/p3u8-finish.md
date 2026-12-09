# p3u8-finish

- 논문 대상: [p3u8-crossover](p3u8-crossover.md)와 같다. 128포트 GPU 81,920개(rail당 NIC 10,240개, rail별 Clos 3계층 첫 크기)에서 rail 전체 RNG가 rail별 Clos보다 싼지를 LP로 끝낸다 [추론]
- 토폴로지와 라우팅: [random regular](../topologies/rng-random-regular.md)와 [Spraypoint](../routing/spraypoint.md)(h = 4, p ∈ {p_lo, d}) 대 rail별 Clos([rail-optimized fat-tree](../topologies/rail-fat-tree.md)를 rail마다, [shortest-path](../routing/shortest-path.md)), 닫힌 형태
- 트래픽: P3-U1의 스위치 순열, 그래프 seed 3개 × 순열 2개
- 솔버: LP, HiGHS PDLP, KKT 1e-5, 스레드 1, worker 4개, 한 건 1시간 제한
- 보고와 노트: [P3-U8 노트](../../phase3/notes/u8.md), 사전 등록은 `.audit/p3u8.tsv`

[p3u8-large](p3u8-large.md)가 2시간 백그라운드 제한에 끊겨 이 검사의 confirm을 돌리지 못했다. screen을 통과한 n = 2,568(모델 n의 1.032배)부터 같은 규칙으로 다시 돌린다.

<!-- generated:start -->

## 설정

`experiments/p3u8-finish.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u8-finish` |
| `kind` | `tier_crossover` |
| `ports` | `[128]` |
| `gpus` | `[81920]` |
| `curve.lo` | `81920` |
| `curve.hi` | `81920` |
| `curve.per_octave` | `1` |
| `routing.spraypoint.h` | `[2, 4]` |
| `seeds` | `[1, 2, 3]` |
| `matrices` | `2` |
| `workers` | `4` |
| `prune_model_above` | `1.1` |
| `pass_tolerance` | `0.0001` |
| `step` | `0.03` |
| `lp_checks` | 아래 `lp_checks` 표, 1행 |
| `lp.solver` | `pdlp` |
| `lp.tolerance` | `1e-05` |
| `lp.threads` | `1` |
| `lp.time_limit` | `3600` |

`lp_checks`:

| # | `endpoints` | `ports` | `rng` | `h` | `start_factor` |
| --- | --- | --- | --- | --- | --- |
| 0 | `81920` | `128` | `all_rail` | `[4]` | `1.032` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u8-finish.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p3u8.py`](../../scripts/gate_units/p3u8.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261209T063238Z-281f297` |
| commit | `281f297` |
| 시작 (UTC) | 2026-12-09T06:32:38+00:00 |
| 걸린 시간 | 3분 20초 (199.514 s) |
| seed | `[1, 2, 3]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u8-finish/20261209T063238Z-281f297/result.json`](../../results/p3u8-finish/20261209T063238Z-281f297/result.json), [`run.log`](../../results/p3u8-finish/20261209T063238Z-281f297/run.log) |

<!-- generated:end -->
