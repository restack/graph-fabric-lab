# p3u10-figure

- 논문 대상: 장애 시 collective 완료 시간 그림(P3-U10). 실패 종류마다 rail별 Clos, 3계층 rail fat tree, RNG(균등 spray, oracle 가중치)의 느려짐
- 토폴로지와 라우팅: 없음. [`p3u10-failures`](p3u10-failures.md)의 최신 결과를 읽어 그리기만 한다
- 트래픽: `p3u10-failures`와 같다(ring all-reduce, MoE all-to-all, 스위치 순열)
- 솔버: 없음
- 보고와 노트: [P3-U10 노트](../../phase3/notes/u10.md)

왼쪽 패널은 같은 패브릭의 무장애 완료 시간 대비, 오른쪽은 rail별 Clos(ECMP)의 무장애 완료 시간 대비다. 실패 인스턴스(패브릭, seed, 상태)마다 세 workload 중 가장 나쁜 값을 잡고, 채운 표시는 그중 최악(규칙이 비교하는 값), 세로선은 인스턴스의 최소–최대다. leaf와 ToR 장애는 고립된 NIC을 다음 rail NIC으로 옮긴(pxn1) 값이다.

![p3u10-failures](../../phase3/figures/p3u10-failures.svg)

<!-- generated:start -->

## 설정

`experiments/p3u10-figure.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u10-figure` |
| `kind` | `rail_failures_figure` |
| `seeds` | `[1, 2, 3]` |
| `source` | `p3u10-failures` |
| `figure` | `phase3/figures/p3u10-failures.svg` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u10-figure.yaml
```

이 실험의 `result.json`을 읽는 게이트: 없음.

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261209T075657Z-36d9ee4` |
| commit | `36d9ee4` |
| 시작 (UTC) | 2026-12-09T07:56:57+00:00 |
| 걸린 시간 | 0.2초 (0.159 s) |
| seed | `[1, 2, 3]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u10-figure/20261209T075657Z-36d9ee4/result.json`](../../results/p3u10-figure/20261209T075657Z-36d9ee4/result.json), [`run.log`](../../results/p3u10-figure/20261209T075657Z-36d9ee4/run.log) |

<!-- generated:end -->
