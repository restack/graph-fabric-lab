# p3u9-sensitivity-figure

- 논문 대상: 없음. [p3u9-sensitivity](p3u9-sensitivity.md)의 seed 1 결과를 변형별로 그린다 (P3-U9 B부)
- 토폴로지와 라우팅: P3-U5와 같은 RNG(Spraypoint p=46)와 rail fat-tree
- 트래픽: ring all-reduce, MoE all-to-all, permutation
- 그림: [`phase3/figures/p3u9-sensitivity.svg`](../../phase3/figures/p3u9-sensitivity.svg)
- 솔버: 없음. 세 `result.json`의 seed 1 기록만 읽는다(`src/rnglab/experiments/htsim_weighted_figure.py`의 `variants`)
- 보고와 노트: [P3-U9 노트](../../phase3/notes/u9.md)

workload마다 한 칸이다. 가로축은 기준(100G, [p3u5-weighted](p3u5-weighted.md)와 [p3u9-distributed](p3u9-distributed.md)의 seed 1)과 변형 다섯 개, 세로축은 완료 시간 / t_nic(log)이다. 선 하나가 패브릭과 모드 하나(RNG oblivious, REPS, oracle, hose, 트리 REPS)다. permutation 칸에는 메시지 크기 변형이 없다.

<!-- generated:start -->

## 설정

`experiments/p3u9-sensitivity-figure.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u9-sensitivity-figure` |
| `kind` | `htsim_weighted_figure` |
| `seeds` | `[1]` |
| `source` | `p3u9-sensitivity` |
| `seed` | `1` |
| `variants.base.p3u5-weighted` | `[oblivious, reps, oracle]` |
| `variants.base.p3u9-distributed` | `[hose]` |
| `variants.labels.base` | `base (100G)` |
| `variants.labels.link-400g` | `400 Gb/s` |
| `variants.labels.size-half` | `size x0.5` |
| `variants.labels.size-double` | `size x2` |
| `variants.labels.queue-half` | `queue x0.5` |
| `variants.labels.queue-double` | `queue x2` |
| `figure` | `phase3/figures/p3u9-sensitivity.svg` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u9-sensitivity-figure.yaml
```

이 실험의 `result.json`을 읽는 게이트: 없음.

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261209T064603Z-3dd2e8c` |
| commit | `3dd2e8c` (dirty) |
| 시작 (UTC) | 2026-12-09T06:46:03+00:00 |
| 걸린 시간 | 0.2초 (0.178 s) |
| seed | `[1]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u9-sensitivity-figure/20261209T064603Z-3dd2e8c/result.json`](../../results/p3u9-sensitivity-figure/20261209T064603Z-3dd2e8c/result.json), [`run.log`](../../results/p3u9-sensitivity-figure/20261209T064603Z-3dd2e8c/run.log) |

<!-- generated:end -->
