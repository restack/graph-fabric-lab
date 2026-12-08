# p3u5-figure

- 논문 대상: 없음. [p3u5-weighted](p3u5-weighted.md)의 최신 결과를 그림 하나로 그린다 (P3-U5)
- 토폴로지와 라우팅: p3u5-weighted와 같다
- 트래픽: p3u5-weighted의 ring all-reduce, MoE all-to-all, permutation
- 그림: [`phase3/figures/p3u5-completion.svg`](../../phase3/figures/p3u5-completion.svg)
- 솔버: 없음. `result.json`의 `summary`만 읽는다(`src/rnglab/experiments/htsim_weighted_figure.py`)
- 보고와 노트: [P3-U5 노트](../../phase3/notes/u5.md)

열은 workload다. 막대는 모드별 완료 시간 / t_nic의 seed 평균이고 오차 막대는 최소–최대다. RNG 모드 다섯 개 뒤에 트리 모드 두 개가 온다. 막대 위 검은 눈금은 그 실행이 기록한 경로 위 max-min 유체 값, 빈 마름모는 그 모드가 쓰는 분할의 유체 r(oracle은 LP, agnostic은 균등 all-to-all LP, 나머지는 균등 분할), RNG 색 점선은 ECMP 균등 분할, 회색 선 1은 LP 한계다. permutation 열은 가장 느린 쌍 속도의 역수다.

<!-- generated:start -->

## 설정

`experiments/p3u5-figure.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u5-figure` |
| `kind` | `htsim_weighted_figure` |
| `seeds` | `[1, 2, 3]` |
| `source` | `p3u5-weighted` |
| `figure` | `phase3/figures/p3u5-completion.svg` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u5-figure.yaml
```

이 실험의 `result.json`을 읽는 게이트: 없음.

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261208T143720Z-5a73f5e` |
| commit | `5a73f5e` |
| 시작 (UTC) | 2026-12-08T14:37:20+00:00 |
| 걸린 시간 | 0.2초 (0.188 s) |
| seed | `[1, 2, 3]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u5-figure/20261208T143720Z-5a73f5e/result.json`](../../results/p3u5-figure/20261208T143720Z-5a73f5e/result.json), [`run.log`](../../results/p3u5-figure/20261208T143720Z-5a73f5e/run.log) |

<!-- generated:end -->
