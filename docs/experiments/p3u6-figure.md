# p3u6-figure

- 논문 대상: 없음. [p3u6-weighted](p3u6-weighted.md)의 최신 결과를 [p3u5-weighted](p3u5-weighted.md)와 겹쳐 그린다 (P3-U6)
- 토폴로지와 라우팅: p3u6-weighted(Spraypoint p=4)와 p3u5-weighted(p=46)
- 트래픽: 두 실행의 ring all-reduce, MoE all-to-all, permutation
- 그림: [`phase3/figures/p3u6-completion.svg`](../../phase3/figures/p3u6-completion.svg)
- 솔버: 없음. 두 `result.json`의 `summary`만 읽는다(`src/rnglab/experiments/htsim_weighted_figure.py`의 `baseline`)
- 보고와 노트: [P3-U6 노트](../../phase3/notes/u6.md)

P3-U5 그림과 같은 틀이다. 막대는 p=4 RNG 모드별 완료 시간 / t_nic의 seed 평균(오차 막대는 최소–최대), 그 뒤 트리 막대 두 개는 P3-U5 실행의 값이다. RNG 막대마다 RNG 색 빈 원이 P3-U5(p=46)의 같은 모드 seed 평균이다. 검은 눈금은 경로 위 max-min 유체 값, 빈 마름모는 모드가 쓰는 분할의 유체 r, RNG 색 점선은 p=4의 ECMP 균등 분할, 회색 선 1은 LP 한계다.

<!-- generated:start -->

## 설정

`experiments/p3u6-figure.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u6-figure` |
| `kind` | `htsim_weighted_figure` |
| `seeds` | `[1, 2, 3]` |
| `source` | `p3u6-weighted` |
| `baseline` | `p3u5-weighted` |
| `figure` | `phase3/figures/p3u6-completion.svg` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u6-figure.yaml
```

이 실험의 `result.json`을 읽는 게이트: 없음.

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261208T202854Z-8449d87` |
| commit | `8449d87` |
| 시작 (UTC) | 2026-12-08T20:28:54+00:00 |
| 걸린 시간 | 0.2초 (0.198 s) |
| seed | `[1, 2, 3]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u6-figure/20261208T202854Z-8449d87/result.json`](../../results/p3u6-figure/20261208T202854Z-8449d87/result.json), [`run.log`](../../results/p3u6-figure/20261208T202854Z-8449d87/run.log) |

<!-- generated:end -->
