# p3u8-crossover

- 논문 대상: 리뷰 뒤 방향의 설계 지도(PLAN 8절). rail별 Clos가 3계층이 되는 규모(rail당 NIC > P²/2)를 넘으면 1:1 RNG가 다시 싸지는가 [추론]
- 토폴로지와 라우팅: [random regular](../topologies/rng-random-regular.md)와 [Spraypoint](../routing/spraypoint.md) 대 [rail-optimized fat-tree](../topologies/rail-fat-tree.md)를 rail마다 따로 둔 rail별 Clos([shortest-path](../routing/shortest-path.md)). 이 실행은 포트를 다 채운 이상적 Clos 수를 공식으로 계산한다. [배선과 적대적 LP 검증](p3u8-crossover-audit.md)은 별도 실행이다
- 트래픽: P3-U1의 스위치 순열. 부하가 같은 ToR끼리 derangement를 돌린다. 검사마다 그래프 seed 3개 × 순열 2개, 큰 검사 둘은 순열 1개
- 솔버: LP, HiGHS PDLP, KKT 1e-5, 스레드 1. 큰 검사 셋이 worker 3개, 작은 검사 둘이 worker 1개를 따로 쓴다(작은 LP가 큰 LP 뒤에 줄 서지 않게). 한 건 1시간 제한. 닫힌 형태와 Model 7.3은 솔버가 없다
- 보고와 노트: [Phase 3 계획 8절](../../phase3/PLAN.md#8-리뷰-뒤-방향-2026-12-09), [P3-U8 노트](../../phase3/notes/u8.md), 사전 등록한 판정 기준은 `.audit/p3u8.tsv`

GPU 1K–256K(서버당 8개, NIC i는 rail i)를 64·128포트 스위치에 놓을 때 네 패브릭의 스위치·링크·포트 수를 낸다. 모든 수는 endpoint 수 E 하나의 함수 두 개로 줄어든다. k계층 Clos는 clos(E)이고 RNG는 Model 7.3으로 P3-U1처럼 고른 n(E)다. rail 전체를 덮는 트리와 RNG는 E = G, rail별 Clos와 RNG는 rail 8개 × E = G/8이다. RNG 하한은 P3-U1의 3E/(P + 1)이다.

모델이 RNG가 이긴다고 하는 곳은 LP로 확인한다. 검사 하나(E, P)는 rail 전체 RNG의 G = E와 rail별 RNG의 G = 8E를 함께 확인한다. rail 배치 후보와 rail별 후보가 n = 8m에서 같은 스위치 수준 문제이기 때문이다. 검사는 모델의 n(큰 검사 둘은 1.06배)에서 P3-U1의 screen과 confirm을 돌리고, 실패하면 n을 3% 올리며 Clos 수 아래에서 멈춘다. 통과는 가장 작은 설계가 아니라 LP로 확인한 1:1 설계 하나다. 규칙은 [`tier_crossover.py`](../../src/rnglab/experiments/tier_crossover.py) 머리말이다.

<!-- generated:start -->

## 설정

`experiments/p3u8-crossover.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u8-crossover` |
| `kind` | `tier_crossover` |
| `ports` | `[64, 128]` |
| `gpus` | `[1024, 2048, 4096, 8192, 16384, 20480, 32768, 65536, 81920, 131072, 262144]` |
| `curve.lo` | `1024` |
| `curve.hi` | `262144` |
| `curve.per_octave` | `4` |
| `routing.spraypoint.h` | `[2, 4]` |
| `seeds` | `[1, 2, 3]` |
| `matrices` | `2` |
| `workers` | `3` |
| `small_workers` | `1` |
| `prune_model_above` | `1.1` |
| `pass_tolerance` | `0.0001` |
| `step` | `0.03` |
| `lp_checks` | 아래 `lp_checks` 표, 5행 |
| `lp.solver` | `pdlp` |
| `lp.tolerance` | `1e-05` |
| `lp.threads` | `1` |
| `lp.time_limit` | `3600` |

`lp_checks`:

| # | `endpoints` | `ports` | `rng` | `h` | `small` | `matrices` | `start_factor` |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | `2560` | `64` | `per_rail` | `[2, 4]` | `true` |  |  |
| 1 | `10240` | `128` | `per_rail` | `[2, 4]` | `true` |  |  |
| 2 | `32768` | `128` | `all_rail` | `[4]` |  |  |  |
| 3 | `32768` | `64` | `all_rail` | `[4]` |  | `1` | `1.06` |
| 4 | `81920` | `128` | `all_rail` | `[4]` |  | `1` | `1.06` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u8-crossover.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p3u8.py`](../../scripts/gate_units/p3u8.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261209T025926Z-81058d9` |
| commit | `81058d9` |
| 시작 (UTC) | 2026-12-09T02:59:26+00:00 |
| 걸린 시간 | 26분 30초 (1589.83 s) |
| seed | `[1, 2, 3]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u8-crossover/20261209T025926Z-81058d9/result.json`](../../results/p3u8-crossover/20261209T025926Z-81058d9/result.json), [`run.log`](../../results/p3u8-crossover/20261209T025926Z-81058d9/run.log) |

<!-- generated:end -->
