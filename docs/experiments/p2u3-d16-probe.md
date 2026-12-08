# p2u3-d16-probe

- 논문 대상: Figure 16의 평평한 구간 원인 탐침. 게이트 아님 [논문 부록 A.1, p.16]
- 토폴로지와 라우팅: [random regular](../topologies/rng-random-regular.md)(d=16, n = 100–450), [Spraypoint](../routing/spraypoint.md) p=4, h=2
- 트래픽: 무작위 permutation, seed마다 행렬 3개의 최악값
- 솔버: LP(해석 B), HiGHS IPX, 허용오차 1e-7, 스레드 1
- 게이트: 없음
- 보고와 노트: [P2-U3 노트 6절 Figure 16](../../phase2/notes/u3.md#6-figure-16-oversubscription)

`p2u3-lp` 실행 뒤에 더한 탐침이다. 물음은 Figure 16의 평평한 구간이 노드마다 서로 다른 이웃 16개인 패브릭과 맞는지다. 무작위 16-정규 그래프의 LP는 n = 100–450에서 2.89, 3.29, 3.50, 3.67, 3.74로, 판독값 3.02, 3.27, 3.38, 3.47, 3.56보다 가파르게 오른다 [측정]. 논문은 Figure 16의 d를 쓰지 않아 원인을 확정하지 못했다 [미확인].

<!-- generated:start -->

## 설정

`experiments/p2u3-d16-probe.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p2u3-d16-probe` |
| `kind` | `oversub` |
| `seeds` | `[1, 2, 3]` |
| `matrices` | `3` |
| `workers` | `6` |
| `lp.solver` | `ipm` |
| `lp.tolerance` | `1e-07` |
| `lp.threads` | `1` |
| `lp.time_limit` | `3600` |
| `cases` | 아래 `cases` 표, 5행 |

`cases`:

| # | `name` | `n` | `d` | `p` | `h` |
| --- | --- | --- | --- | --- | --- |
| 0 | `n100` | `100` | `16` | `4` | `2` |
| 1 | `n200` | `200` | `16` | `4` | `2` |
| 2 | `n300` | `300` | `16` | `4` | `2` |
| 3 | `n400` | `400` | `16` | `4` | `2` |
| 4 | `n450` | `450` | `16` | `4` | `2` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p2u3-d16-probe.yaml
```

이 실험의 `result.json`을 읽는 게이트: 없음.

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261207T225650Z-fdd338d` |
| commit | `fdd338d` |
| 시작 (UTC) | 2026-12-07T22:56:50+00:00 |
| 걸린 시간 | 4분 28초 (268.426 s) |
| seed | `[1, 2, 3]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p2u3-d16-probe/20261207T225650Z-fdd338d/result.json`](../../results/p2u3-d16-probe/20261207T225650Z-fdd338d/result.json), [`run.log`](../../results/p2u3-d16-probe/20261207T225650Z-fdd338d/run.log) |

<!-- generated:end -->
