# p3u4-figure

- 논문 대상: 없음. [p3u4-transport](p3u4-transport.md)의 최신 결과를 그림 하나로 그린다 (P3-U4)
- 토폴로지와 라우팅: p3u4-transport와 같다
- 트래픽: p3u4-transport의 ring all-reduce, all-to-all, permutation
- 그림: [`phase3/figures/p3u4-completion.svg`](../../phase3/figures/p3u4-completion.svg)
- 솔버: 없음. `result.json`의 `summary`만 읽는다(`src/rnglab/experiments/htsim_transport_figure.py`)
- 보고와 노트: [P3-U4 노트](../../phase3/notes/u4.md)

행은 설계(dense, sparse), 열은 workload다. 막대는 모드별 완료 시간 / t_nic의 seed 평균이고 오차 막대는 최소–최대다. 막대 위 검은 눈금은 그 실행이 기록한 경로 위 max-min 유체 값, 패브릭 색 점선은 ECMP 균등 분할, 회색 선 1은 LP 한계다. permutation 열은 가장 느린 쌍 속도의 역수다. 시뮬레이션 체크포인트의 키가 htsim_transport 코드를 덮으므로 그림은 따로 그려 그 키를 건드리지 않는다.

<!-- generated:start -->

## 설정

`experiments/p3u4-figure.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u4-figure` |
| `kind` | `htsim_transport_figure` |
| `seeds` | `[1, 2, 3]` |
| `source` | `p3u4-transport` |
| `figure` | `phase3/figures/p3u4-completion.svg` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u4-figure.yaml
```

이 실험의 `result.json`을 읽는 게이트: 없음.

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261208T083221Z-c756560` |
| commit | `c756560` |
| 시작 (UTC) | 2026-12-08T08:32:21+00:00 |
| 걸린 시간 | 0.5초 (0.534 s) |
| seed | `[1, 2, 3]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u4-figure/20261208T083221Z-c756560/result.json`](../../results/p3u4-figure/20261208T083221Z-c756560/result.json), [`run.log`](../../results/p3u4-figure/20261208T083221Z-c756560/run.log) |

<!-- generated:end -->
