# p2u0-fattree-paper

- 논문 대상: Figure 13의 fat-tree. 128포트, 3:1, 24-ToR pod 40개를 그래프로 짓는다 [논문 §9.3, p.11]
- 토폴로지와 라우팅: [fat-tree](../topologies/fat-tree.md)(960 + 640 + 160 스위치, ToR–aggregation 쌍마다 병렬 링크 4개), [ECMP 최단 경로](../routing/shortest-path.md)
- 트래픽: matchings, f = 0.1, 0.2, 0.5, 1.0, 행렬 2개. `u6b-matchings-paper`와 같은 행렬이다(seed 1, k = 0, 1)
- 솔버: LP, HiGHS PDLP, KKT 1e-5, 스레드 1. ECMP도 계산한다
- 게이트: [`scripts/gate_units/p2u0.py`](../../scripts/gate_units/p2u0.py). `verify` 통과, 무장애 matchings LP가 모든 행렬에서 `fattree.pod_cut_bound`와 같음
- 보고와 노트: [Phase 2 계획 2절](../../phase2/PLAN.md#2-단위와-통과-기준), [P2-U0 노트 2절 병렬 링크 fat-tree](../../phase2/notes/u0.md#2-병렬-링크-fat-tree)

Phase 1은 공유 `Topology`가 병렬 링크를 받지 않아 이 트리를 닫힌 형태로만 풀었다. P2-U0이 arc 용량을 넣은 뒤 그래프로 짓는다. |LP/하한 − 1|의 최대는 2.6e-5로 PDLP 허용오차 안이다 [측정]. ECMP는 하한보다 2–15% 높다. spine 하나가 pod마다 링크 3개 또는 4개로 닿아 3개 쪽이 먼저 찬다 [측정, 추론].

<!-- generated:start -->

## 설정

`experiments/p2u0-fattree-paper.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p2u0-fattree-paper` |
| `kind` | `fabric_lp` |
| `seeds` | `[1]` |
| `workers` | `6` |
| `lp.solver` | `pdlp` |
| `lp.tolerance` | `1e-05` |
| `lp.threads` | `1` |
| `fabrics.ft-128-40x24.fat_tree.ports` | `128` |
| `fabrics.ft-128-40x24.fat_tree.oversub` | `3` |
| `fabrics.ft-128-40x24.fat_tree.pods` | `40` |
| `fabrics.ft-128-40x24.fat_tree.tors_per_pod` | `24` |
| `runs` | 아래 `runs` 표, 1행 |

`runs`:

| # | `fabric` | `pattern` | `f` | `matrices` |
| --- | --- | --- | --- | --- |
| 0 | `ft-128-40x24` | `matchings` | `[0.1, 0.2, 0.5, 1.0]` | `2` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p2u0-fattree-paper.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p2u0.py`](../../scripts/gate_units/p2u0.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261207T193032Z-552358c` |
| commit | `552358c` |
| 시작 (UTC) | 2026-12-07T19:30:32+00:00 |
| 걸린 시간 | 1분 0초 (60.284 s) |
| seed | `[1]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p2u0-fattree-paper/20261207T193032Z-552358c/result.json`](../../results/p2u0-fattree-paper/20261207T193032Z-552358c/result.json), [`run.log`](../../results/p2u0-fattree-paper/20261207T193032Z-552358c/run.log) |

<!-- generated:end -->
