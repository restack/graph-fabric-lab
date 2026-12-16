# p3u17-clos-reps-81920

- 논문 대상: RQ4 · GPU 81,920개 설계에서 레일당 Clos 402대에 REPS 적용. [원고 그림 5](../../paper/figures/fig5-rail-packets.pdf)는 NIC 하한 대비 시간, [부록 C 표 13](../../paper/sections/13-appendix.tex)은 같은 시드의 완료 시간 비율을 보고한다.
- 토폴로지와 라우팅: 한 레일의 NIC 10,240개에 붙은 [Clos](../topologies/rail-fat-tree.md) 402대([ECMP](../routing/shortest-path.md)) 위에서 REPS(엔트로피 256개)만 새로 돌린다. 짝을 이루는 RNG는 291대(d=92, [Spraypoint](../routing/spraypoint.md) p=3, h=4)이고 [`p3u11-packets-81920`](p3u11-packets-81920.md)의 저장된 실행을 그대로 쓴다.
- 트래픽: U11과 같은 100 MB ring all-reduce와 16 MB MoE all-to-all, 시드 1–3. 대조 재현으로 Clos 균등 spray의 ring 시드 1만 다시 돌린다(1개). all-to-all 대조는 추적 해석에 약 40 GiB가 들어 뺐다.
- 솔버: htsim(UEC NSCC, 100 Gb/s), Clos 정적 LP는 PDLP(thread 1). worker, LP worker 모두 1개.
- 보고와 노트: [P3-U17 노트](../../phase3/notes/u17.md)에 사전 계획, 판정 규칙, 결과가 있다.

실행 7개를 모두 Clos에서 돌린다. 게이트 `scripts/gate_units/p3u17.py`는 설정이 등록한 값인지, Clos 정적 LP가 U11과 같은지, 각 실행이 U11 기록과 t_nic·연결 수·transport 값으로 짝지어지는지, 대조 재현이 U11 기록과 같은지 확인한다. 그다음 T(Clos REPS)/T(Clos 균등)을 5% 폭으로 분류하고, U11의 1.15 규칙을 Clos REPS 기준으로 다시 적용해 U11 판정과 비교한다.

이 설정은 코디네이터가 메모리 계획을 승인한 뒤에만 실행한다. 2026-12-16 승인에 따라 MemoryMax 32G, swap 0, worker 1로 돌렸고 scope 메모리 최대는 22.5 GiB였다(노트 7·8절). 15 GiB 상한으로는 all-to-all의 추적 해석이 들어가지 않는다.

Clos REPS 대비 RNG의 시드별 완료 시간 비율은 ring·MoE 순으로 oracle 평균 0.944·0.734, 균등 분할 평균 1.476·1.271이다. oracle만 두 작업 모두 1.15 기준을 충족했다. 균등 분할 Clos 대비 Clos REPS의 평균 비율은 1.016·0.957이다 [측정].

<!-- generated:start -->

## 설정

`experiments/p3u17-clos-reps-81920.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u17-clos-reps-81920` |
| `kind` | `htsim_weighted` |
| `seeds` | `[1, 2, 3]` |
| `workers` | `1` |
| `lp_workers` | `1` |
| `checkpoint` | `results/p3u17-clos-reps-81920-checkpoint` |
| `sim.end_us` | `100000` |
| `lp.solver` | `pdlp` |
| `lp.tolerance` | `1e-05` |
| `lp.threads` | `1` |
| `lp.time_limit` | `3600` |
| `design.gpus` | `81920` |
| `design.ports` | `128` |
| `design.placement` | `per_rail` |
| `design.tors` | `291` |
| `design.p` | `3` |
| `design.h` | `4` |
| `workloads.ring.kind` | `ring` |
| `workloads.ring.size` | `100000000.0` |
| `workloads.all_to_all.kind` | `all_to_all` |
| `workloads.all_to_all.servers_per_group` | `8` |
| `workloads.all_to_all.size` | `16000000.0` |
| `modes.reps.lb` | `reps` |
| `modes.reps.paths` | `256` |
| `modes.reps.fabrics` | `[fat_tree]` |
| `modes.oblivious.lb` | `oblivious` |
| `modes.oblivious.paths` | `32768` |
| `modes.oblivious.fabrics` | `[fat_tree]` |
| `modes.oblivious.seeds` | `[1]` |
| `modes.oblivious.workloads` | `[ring]` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u17-clos-reps-81920.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p3u17.py`](../../scripts/gate_units/p3u17.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261216T140556Z-1d17607` |
| commit | `1d17607` |
| 시작 (UTC) | 2026-12-16T14:05:56+00:00 |
| 걸린 시간 | 4시간 49분 (17342.401 s) |
| seed | `[1, 2, 3]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u17-clos-reps-81920/20261216T140556Z-1d17607/result.json`](../../results/p3u17-clos-reps-81920/20261216T140556Z-1d17607/result.json), [`run.log`](../../results/p3u17-clos-reps-81920/20261216T140556Z-1d17607/run.log) |

<!-- generated:end -->
