# p3u15-fluid

- 논문 대상: 다른 배치의 RNG 가중치를 재사용할 때의 유체 부하. [원고 §6.3](../../paper/sections/06-capacity.tex)의 배치 변경 실험에서 패킷 실행 전에 수요 쌍의 겹침과 링크 부하를 계산한다.
- 토폴로지와 라우팅: P3-U5와 같은 RNG(64포트, GPU 4,096개, rail 배치, ToR 232개, [random regular](../topologies/rng-random-regular.md) d=46), [Spraypoint](../routing/spraypoint.md) p=46, h=4. 그래프, 라우팅, htsim seed는 실행 seed s다. 서로 다른 그래프 사이의 이전은 하지 않는다
- 트래픽: 평가 잡은 [`p3u5-weighted`](p3u5-weighted.md)의 seed s 잡 그대로(ring all-reduce 100 MB, MoE all-to-all GPU당 16 MB). 원천 잡은 같은 workload를 배치 seed `source_seeds`(1→2, 2→3, 3→1)로 뽑은 것이다
- 솔버: HiGHS PDLP(허용오차 1e-5, 스레드 1, 3,600초 한계). 가중치는 `src/rnglab/transfer_weights.py`가 원천 LP에서 만들고 `htsim_export.write_weights`(16비트)로 쓴다. 패킷 시뮬레이션은 하지 않는다
- 게이트: [`scripts/gate_units/p3u15.py`](../../scripts/gate_units/p3u15.py). 등록 설정, 누출 방지(행렬 해시, 가중치 해시), 자기 이전과 쓴 가중치 점검, 저장된 P3-U5 정적 값과의 일치
- 보고와 노트: [P3-U15 노트](../../phase3/notes/u15.md)

원천 잡의 LP 분할에서 원천 행렬에 있는 쌍의 spray 비율과, 원천 흐름이 θ = 1e-5 링크 이상 지나는 pointing 상태의 비율만 가져오고 나머지는 균등(가중치 파일에 줄 없음)으로 둔다. 평가 행렬을 각 분할로 흘린 가장 붐비는 링크 부하 r(LP, oracle, 이전, θ = 0 이전, 쓴 16비트 파일, 균등, agnostic)와 평가 수요 중 원천 데이터가 결정한 몫(쌍, 수요, pointing, 경로 전체, 가장 붐비는 링크)을 잰다. 등록한 규칙을 max(1, r)에 적용한 단어가 패킷 실행 전의 예측이다.

<!-- generated:start -->

## 설정

`experiments/p3u15-fluid.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u15-fluid` |
| `kind` | `placement_transfer` |
| `stage` | `fluid` |
| `seeds` | `[1, 2, 3]` |
| `source_seeds` | `[2, 3, 1]` |
| `checkpoint` | `results/p3u15-checkpoint` |
| `tmpdir` | `results/p3u15-checkpoint/tmp` |
| `archive` | `results/p3u5-weighted/20261208T130616Z-dcb2f25/result.json` |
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
| `transfer.theta` | `1e-05` |
| `transfer.side_theta` | `0.0` |
| `modes.oblivious.lb` | `oblivious` |
| `modes.oblivious.paths` | `32768` |
| `modes.oracle.lb` | `oblivious` |
| `modes.oracle.paths` | `32768` |
| `modes.oracle.weights` | `oracle` |
| `modes.oracle.fabrics` | `[rng]` |
| `modes.agnostic.lb` | `oblivious` |
| `modes.agnostic.paths` | `32768` |
| `modes.agnostic.weights` | `agnostic` |
| `modes.agnostic.fabrics` | `[rng]` |
| `modes.transfer.lb` | `oblivious` |
| `modes.transfer.paths` | `32768` |
| `modes.transfer.weights` | `transfer` |
| `modes.transfer.fabrics` | `[rng]` |
| `controls.modes` | `[oblivious, oracle, agnostic]` |
| `controls.replay` | `[[ring, oracle, 1], [all_to_all, oracle, 1]]` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u15-fluid.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p3u15.py`](../../scripts/gate_units/p3u15.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261216T125558Z-b94d9e6` |
| commit | `b94d9e6` |
| 시작 (UTC) | 2026-12-16T12:55:58+00:00 |
| 걸린 시간 | 12분 36초 (755.876 s) |
| seed | `[1, 2, 3]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u15-fluid/20261216T125558Z-b94d9e6/result.json`](../../results/p3u15-fluid/20261216T125558Z-b94d9e6/result.json), [`run.log`](../../results/p3u15-fluid/20261216T125558Z-b94d9e6/run.log) |

<!-- generated:end -->
