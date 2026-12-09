# p3u9-figure

- 논문 대상: 없음. [p3u9-distributed](p3u9-distributed.md)의 최신 결과를 [p3u5-weighted](p3u5-weighted.md)의 모드와 나란히 그린다 (P3-U9 A부)
- 토폴로지와 라우팅: 두 실행의 RNG(Spraypoint p=46)와 rail fat-tree
- 트래픽: ring all-reduce, MoE all-to-all, permutation
- 그림: [`phase3/figures/p3u9-completion.svg`](../../phase3/figures/p3u9-completion.svg)
- 솔버: 없음. 두 `result.json`의 `summary`만 읽는다(`src/rnglab/experiments/htsim_weighted_figure.py`의 `include`)
- 보고와 노트: [P3-U9 노트](../../phase3/notes/u9.md)

P3-U5 그림과 같은 틀이다. 막대는 P3-U5의 RNG 모드(oblivious, REPS, oracle, agnostic), 이 단위의 스위치 로컬 가중치(shortest, hose), P3-U5의 트리 모드 순이고, 높이는 완료 시간 / t_nic의 seed 평균(오차 막대는 최소–최대)이다. 검은 눈금은 경로 위 max-min 유체 값, 빈 마름모는 모드가 쓰는 분할의 유체 r, RNG 색 점선은 ECMP 균등 분할, 회색 선 1은 LP 한계다.

<!-- generated:start -->

## 설정

`experiments/p3u9-figure.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u9-figure` |
| `kind` | `htsim_weighted_figure` |
| `seeds` | `[1, 2, 3]` |
| `source` | `p3u9-distributed` |
| `modes` | `[shortest, hose]` |
| `include.experiment` | `p3u5-weighted` |
| `include.modes` | `[oblivious, reps, oracle, agnostic]` |
| `figure` | `phase3/figures/p3u9-completion.svg` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u9-figure.yaml
```

이 실험의 `result.json`을 읽는 게이트: 없음.

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261209T044141Z-3fdf5f6` |
| commit | `3fdf5f6` |
| 시작 (UTC) | 2026-12-09T04:41:41+00:00 |
| 걸린 시간 | 0.4초 (0.372 s) |
| seed | `[1, 2, 3]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u9-figure/20261209T044141Z-3fdf5f6/result.json`](../../results/p3u9-figure/20261209T044141Z-3fdf5f6/result.json), [`run.log`](../../results/p3u9-figure/20261209T044141Z-3fdf5f6/run.log) |

<!-- generated:end -->
