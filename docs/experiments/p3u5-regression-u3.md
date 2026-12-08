# p3u5-regression-u3

- 논문 대상: 없음. 가중 선택을 더한 GraphSwitch가 가중치 1일 때 P3-U3 결과를 그대로 내는지 보는 회귀 점검이다 (P3-U5)
- 토폴로지와 라우팅: [p3u3-htsim-validation](p3u3-htsim-validation.md)과 같다. [random regular](../topologies/rng-random-regular.md) n=32, d=8과 [Spraypoint](../routing/spraypoint.md) p=4, h=2, [fat-tree](../topologies/fat-tree.md) 8포트 3:1 pod 4개와 [ECMP 최단 경로](../routing/shortest-path.md)
- 트래픽: p3u3-htsim-validation과 같다. 속도 측정은 뺐다
- 솔버: 가중 선택을 더한 `htsim_graph`. 가중치 파일 없이 돌리므로 모든 후보의 가중치가 1이다
- 게이트: [`scripts/gate_units/p3u5.py`](../../scripts/gate_units/p3u5.py)가 42개 기록을 저장된 P3-U3 실행(`results/p3u3-htsim-validation/20261208T033637Z-305afb2`)과 숫자 하나하나 비교한다. 실행 시간 외에는 모두 같아야 한다
- 보고와 노트: [P3-U5 노트](../../phase3/notes/u5.md)

가중치가 모두 1이면 누적 가중치 선택은 해시를 후보 수로 나눈 나머지와 같다. 같은 입력에서 같은 패킷 경로와 같은 결과가 나와야 한다.

<!-- generated:start -->

## 설정

`experiments/p3u5-regression-u3.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u5-regression-u3` |
| `kind` | `htsim_validation` |
| `seeds` | `[1, 2, 3]` |
| `workers` | `8` |
| `sim.end_us` | `2000` |
| `sim.window_us` | `[1000, 2000]` |
| `fabrics.rng.rng.n` | `32` |
| `fabrics.rng.rng.d` | `8` |
| `fabrics.rng.rng.p` | `4` |
| `fabrics.rng.rng.h` | `2` |
| `fabrics.rng.hosts_per_switch` | `8` |
| `fabrics.fat_tree.fat_tree.ports` | `8` |
| `fabrics.fat_tree.fat_tree.oversub` | `3` |
| `fabrics.fat_tree.fat_tree.pods` | `4` |
| `fabrics.fat_tree.hosts_per_switch` | `4` |
| `modes.single-1.lb` | `single` |
| `modes.single-1.connections` | `1` |
| `modes.single-4.lb` | `single` |
| `modes.single-4.connections` | `4` |
| `modes.single-16.lb` | `single` |
| `modes.single-16.connections` | `16` |
| `modes.flowlet.lb` | `flowlet` |
| `modes.flowlet.connections` | `1` |
| `modes.oblivious-32768.lb` | `oblivious` |
| `modes.oblivious-32768.paths` | `32768` |
| `modes.oblivious-256.lb` | `oblivious` |
| `modes.oblivious-256.paths` | `256` |
| `modes.reps-256.lb` | `reps` |
| `modes.reps-256.paths` | `256` |
| `speed.sizes` | `[]` |
| `speed.modes` | `{}` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u5-regression-u3.yaml
```

이 실험의 `result.json`을 읽는 게이트: 없음.

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261208T125114Z-7d1c5da` |
| commit | `7d1c5da` |
| 시작 (UTC) | 2026-12-08T12:51:14+00:00 |
| 걸린 시간 | 16초 (16.079 s) |
| seed | `[1, 2, 3]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u5-regression-u3/20261208T125114Z-7d1c5da/result.json`](../../results/p3u5-regression-u3/20261208T125114Z-7d1c5da/result.json), [`run.log`](../../results/p3u5-regression-u3/20261208T125114Z-7d1c5da/run.log) |

<!-- generated:end -->
