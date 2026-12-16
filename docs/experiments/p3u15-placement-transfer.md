# p3u15-placement-transfer

- 논문 대상: 다른 배치의 RNG 가중치를 재사용할 때의 패킷 완료 시간. [원고 부록 C 표 12](../../paper/sections/13-appendix.tex)에서 같은 배치의 oracle과 균등 분할을 각각 기준으로 비교한다.
- 토폴로지와 라우팅: P3-U5와 같은 RNG(64포트, GPU 4,096개, rail 배치, ToR 232개, [random regular](../topologies/rng-random-regular.md) d=46), [Spraypoint](../routing/spraypoint.md) p=46, h=4. 그래프, 라우팅, htsim seed는 실행 seed s다. 서로 다른 그래프 사이의 이전은 하지 않는다
- 트래픽: 평가 잡은 [`p3u5-weighted`](p3u5-weighted.md)의 seed s 잡 그대로(ring all-reduce 100 MB, MoE all-to-all GPU당 16 MB). 원천 잡은 같은 workload를 배치 seed `source_seeds`(1→2, 2→3, 3→1)로 뽑은 것이다
- 솔버: 가중 선택을 더한 `htsim_graph`, UEC NSCC, 패킷 spray(엔트로피 32,768개), 한 번에 하나. LP와 가중치는 [`p3u15-fluid`](p3u15-fluid.md)와 같은 체크포인트를 읽는다
- 게이트: [`scripts/gate_units/p3u15.py`](../../scripts/gate_units/p3u15.py). 짝 seed 재현(저장된 P3-U5 oracle 실행 두 개와 필드 단위 비교), 불법 hop과 끝나지 않은 연결 0, 실행 전에 `.audit/p3u15.tsv`에 고정한 TRANSFERS / PARTLY / NO 규칙
- 보고와 노트: [P3-U15 노트](../../phase3/notes/u15.md)

대조군은 같은 평가 잡의 P3-U5 실행(oracle, oblivious = 균등, agnostic)이다. 이 단위의 코드로 저장된 oracle 실행 두 개(ring과 all-to-all, seed 1)를 다시 돌려 모든 필드가 같고 정적 값 6칸이 같으면 저장된 대조군을 쓰고, 아니면 같은 코드로 대조군 18개를 새로 돌려 그것만 쓴다. 판정은 seed마다 같은 평가 잡의 짝 값 ρ = T_이전 / T_oracle과 κ = (T_균등 − T_이전) / (T_균등 − T_oracle)의 평균으로 읽는다.

[유체 단계](p3u15-fluid.md)에서 MoE 수요의 99%가 원래 배치에도 있던 쌍에 속했다. 하지만 가중치를 옮긴 실행은 여섯 번 모두 균등 분할보다 느렸고 시드별 시간 비율의 평균은 ring 1.58, MoE 1.56이었다. [P3-U16](p3u16-weight-precision.md)은 배치를 유지하고 가중치의 정밀도를 바꿨다 [측정].

<!-- generated:start -->

## 설정

`experiments/p3u15-placement-transfer.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u15-placement-transfer` |
| `kind` | `placement_transfer` |
| `stage` | `packets` |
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
uv run rnglab run experiments/p3u15-placement-transfer.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p3u15.py`](../../scripts/gate_units/p3u15.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261216T131003Z-946ae7c` |
| commit | `946ae7c` |
| 시작 (UTC) | 2026-12-16T13:10:03+00:00 |
| 걸린 시간 | 1시간 16분 (4592.378 s) |
| seed | `[1, 2, 3]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u15-placement-transfer/20261216T131003Z-946ae7c/result.json`](../../results/p3u15-placement-transfer/20261216T131003Z-946ae7c/result.json), [`run.log`](../../results/p3u15-placement-transfer/20261216T131003Z-946ae7c/run.log) |

<!-- generated:end -->
