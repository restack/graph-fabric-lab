# p3u8-large

- 논문 대상: [p3u8-crossover](p3u8-crossover.md)와 같다. rail 전체 RNG가 rail별 3계층 Clos보다 싼지를 LP가 닿는 가장 큰 규모에서 본다 [추론]
- 토폴로지와 라우팅: [random regular](../topologies/rng-random-regular.md)와 [Spraypoint](../routing/spraypoint.md)(h = 4, p ∈ {p_lo, d}) 대 rail별 Clos([rail-optimized fat-tree](../topologies/rail-fat-tree.md)를 rail마다, [shortest-path](../routing/shortest-path.md)). Clos 수는 닫힌 형태다
- 트래픽: P3-U1의 스위치 순열. 그래프 seed 3개 × 순열 2개, 가장 큰 두 검사(64포트 64K, 128포트 256K)는 순열 1개
- 솔버: LP, HiGHS PDLP, KKT 1e-5, 스레드 1, worker 3개(첫 실행의 작은 검사 worker 1개와 함께 4개). 한 건 1시간 제한. 제한에 걸린 검사는 혼자 멈추고 아무것도 정하지 않는다
- 보고와 노트: [P3-U8 노트](../../phase3/notes/u8.md), 사전 등록은 `.audit/p3u8.tsv`

첫 실행([p3u8-crossover](p3u8-crossover.md))의 LP가 1–7분이라 rail 전체 RNG를 더 큰 규모(64포트 GPU 64K, 128포트 128K·256K)에서 확인하고, 첫 실행에서 순열 1개로 본 두 검사(64포트 32K, 128포트 81,920)를 P3-U1의 표본 6개로 다시 본다. 규칙은 첫 실행과 같다.

**중단 뒤의 기록.** 여기에는 최초 실행의 기록을 남긴다. [81,920 GPU](p3u8-finish.md)는 별도 실행으로 확인했다. [131,072 GPU](p3u8-resume-131072.md)는 4,176대 설계로 무작위 표본을 통과했다. [262,144 GPU](p3u8-resume-262144.md)는 재시도에서도 첫 LP가 시간 한도에 걸렸다. [게이트 23–25번의 판정 변화](../research-gates-analysis.md)를 함께 본다 [측정].

<!-- generated:start -->

## 설정

`experiments/p3u8-large.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u8-large` |
| `kind` | `tier_crossover` |
| `ports` | `[64, 128]` |
| `gpus` | `[32768, 65536, 81920, 131072, 262144]` |
| `curve.lo` | `32768` |
| `curve.hi` | `262144` |
| `curve.per_octave` | `1` |
| `routing.spraypoint.h` | `[2, 4]` |
| `seeds` | `[1, 2, 3]` |
| `matrices` | `2` |
| `workers` | `3` |
| `prune_model_above` | `1.1` |
| `pass_tolerance` | `0.0001` |
| `step` | `0.03` |
| `lp_checks` | 아래 `lp_checks` 표, 5행 |
| `lp.solver` | `pdlp` |
| `lp.tolerance` | `1e-05` |
| `lp.threads` | `1` |
| `lp.time_limit` | `3600` |

`lp_checks`:

| # | `endpoints` | `ports` | `rng` | `h` | `start_factor` | `matrices` |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | `32768` | `64` | `all_rail` | `[4]` | `1.06` |  |
| 1 | `81920` | `128` | `all_rail` | `[4]` |  |  |
| 2 | `131072` | `128` | `all_rail` | `[4]` |  |  |
| 3 | `65536` | `64` | `all_rail` | `[4]` | `1.06` | `1` |
| 4 | `262144` | `128` | `all_rail` | `[4]` |  | `1` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u8-large.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p3u8.py`](../../scripts/gate_units/p3u8.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261209T031946Z-81058d9` |
| commit | `81058d9` |
| 시작 (UTC) | 2026-12-09T03:19:46+00:00 |
| 걸린 시간 | 1시간 47분 (6465.45 s) |
| seed | `[1, 2, 3]` |
| 환경 | versions not in run.log (rebuilt). 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u8-large/20261209T031946Z-81058d9/result.json`](../../results/p3u8-large/20261209T031946Z-81058d9/result.json), [`run.log`](../../results/p3u8-large/20261209T031946Z-81058d9/run.log) |

<!-- generated:end -->
