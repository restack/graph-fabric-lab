# p3u11-packets-20480

- 논문 대상: RQ4. GPU 20,480개에서 비용 절감 설계의 레일당 패킷 완료 시간을 측정한다.
- [기존 적대적 순열 표본](p3u8-crossover-audit.md)을 통과한 64포트 [random regular](../topologies/rng-random-regular.md) RNG 147대(d=46, [Spraypoint](../routing/spraypoint.md) p=3, h=4)와 균형 배선한 [Clos](../topologies/rail-fat-tree.md) 203대([ECMP](../routing/shortest-path.md))를 비교한다.
- 8개 레일 중 하나에 연결된 NIC 2,560개를 모두 사용한다. 전체 작업의 ring 전송량과 MoE 그룹 구성을 보존한다. 나머지 레일의 완료 시간과 전체 학습 시간은 측정하지 않는다.
- [P3-U5](p3u5-weighted.md)의 NSCC, 메시지 크기와 시드를 사용한다. 양쪽에 균등 분할을 적용하고 RNG는 해당 트래픽의 LP 가중치도 비교한다. 판정 기준은 [실험 계획](../../phase3/notes/u11.md)에 기록했다.

[같은 규모의 P3-U17](p3u17-clos-reps-20480.md)은 여기서 측정한 RNG의 완료 시간을 Clos REPS와 비교했다. [네 조건의 완료 시간](../routing/htsim.md)은 모두 같은 NIC 하한을 기준으로 한다.

<!-- generated:start -->

## 설정

`experiments/p3u11-packets-20480.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u11-packets-20480` |
| `kind` | `htsim_weighted` |
| `seeds` | `[1, 2, 3]` |
| `workers` | `8` |
| `lp_workers` | `4` |
| `checkpoint` | `results/p3u11-packets-20480-checkpoint` |
| `sim.end_us` | `100000` |
| `lp.solver` | `pdlp` |
| `lp.tolerance` | `1e-05` |
| `lp.threads` | `1` |
| `lp.time_limit` | `3600` |
| `design.gpus` | `20480` |
| `design.ports` | `64` |
| `design.placement` | `per_rail` |
| `design.tors` | `147` |
| `design.p` | `3` |
| `design.h` | `4` |
| `workloads.ring.kind` | `ring` |
| `workloads.ring.size` | `100000000.0` |
| `workloads.all_to_all.kind` | `all_to_all` |
| `workloads.all_to_all.servers_per_group` | `8` |
| `workloads.all_to_all.size` | `16000000.0` |
| `modes.oblivious.lb` | `oblivious` |
| `modes.oblivious.paths` | `32768` |
| `modes.oracle.lb` | `oblivious` |
| `modes.oracle.paths` | `32768` |
| `modes.oracle.weights` | `oracle` |
| `modes.oracle.fabrics` | `[rng]` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u11-packets-20480.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p3u11.py`](../../scripts/gate_units/p3u11.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261215T071917Z-ce21b6b` |
| commit | `ce21b6b` |
| 시작 (UTC) | 2026-12-15T07:19:17+00:00 |
| 걸린 시간 | 25분 45초 (1545.027 s) |
| seed | `[1, 2, 3]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u11-packets-20480/20261215T071917Z-ce21b6b/result.json`](../../results/p3u11-packets-20480/20261215T071917Z-ce21b6b/result.json), [`run.log`](../../results/p3u11-packets-20480/20261215T071917Z-ce21b6b/run.log) |

<!-- generated:end -->
