# p3u16-pilot

- 논문 대상: 없음. [p3u16-weight-precision](p3u16-weight-precision.md) 전체 실행 전에 메모리와 실행 시간을 재는 파일럿이다
- 토폴로지와 라우팅: P3-U5와 같은 RNG, [random regular](../topologies/rng-random-regular.md) d=46과 [Spraypoint](../routing/spraypoint.md) p=46, h=4
- 트래픽: MoE all-to-all seed 1 하나. 두 워크로드 중 연결이 많아(57,344개) 무거운 쪽이다
- 솔버: 그 행렬의 LP 하나(HiGHS PDLP)와 `htsim_graph` 실행 하나. 조건은 16비트 대조 `q16`뿐이다
- `scripts/gate_units/p3u16.py`의 P 행은 파일럿 설정, 깨끗한 실행, 본실험과 같은 기록 감사(A1–A6), cgroup `memory.peak` ≤ 14 GiB를 확인한다. 파일럿 기록이 없거나 P가 실패하면 두 정밀도 판정과 세 U5 W 조항을 모두 보류한다.
- 보고와 노트: [P3-U16 노트](../../phase3/notes/u16.md) 10절

T는 P3-U5에 이미 있는 대조값이라 양자화 결과를 미리 보여 주지 않는다. 체크포인트를 따로 두므로 전체 실행은 이 실행을 다시 쓰지 않는다.

<!-- generated:start -->

## 설정

`experiments/p3u16-pilot.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u16-pilot` |
| `kind` | `weight_precision` |
| `seeds` | `[1]` |
| `checkpoint` | `results/p3u16-pilot-checkpoint` |
| `tmpdir` | `results/p3u16-tmp` |
| `sim.end_us` | `100000` |
| `lp.solver` | `pdlp` |
| `lp.tolerance` | `1e-05` |
| `lp.threads` | `1` |
| `lp.time_limit` | `3600` |
| `design.gpus` | `4096` |
| `design.ports` | `64` |
| `design.placement` | `rail` |
| `design.tors` | `232` |
| `design.p` | `46` |
| `design.h` | `4` |
| `workloads.ring.kind` | `ring` |
| `workloads.ring.size` | `100000000.0` |
| `workloads.all_to_all.kind` | `all_to_all` |
| `workloads.all_to_all.servers_per_group` | `8` |
| `workloads.all_to_all.size` | `16000000.0` |
| `transport.lb` | `oblivious` |
| `transport.paths` | `32768` |
| `conditions.q16.interpretation` | `exporter` |
| `conditions.q16.bits` | `16` |
| `conditions.q16.packets` | `true` |
| `jobs` | 아래 `jobs` 표, 1행 |

`jobs`:

| # | `workload` | `seed` |
| --- | --- | --- |
| 0 | `all_to_all` | `1` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u16-pilot.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p3u16.py`](../../scripts/gate_units/p3u16.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261216T125822Z-5cbff88` |
| commit | `5cbff88` |
| 시작 (UTC) | 2026-12-16T12:58:22+00:00 |
| 걸린 시간 | 9분 30초 (569.863 s) |
| seed | `[1]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u16-pilot/20261216T125822Z-5cbff88/result.json`](../../results/p3u16-pilot/20261216T125822Z-5cbff88/result.json), [`run.log`](../../results/p3u16-pilot/20261216T125822Z-5cbff88/run.log) |

<!-- generated:end -->
