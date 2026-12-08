# u1-topology

- 논문 대상: 없음. 그래프 생성기를 외부 구현의 홉 분포와 맞춘다
- 토폴로지와 라우팅: [random regular](../topologies/rng-random-regular.md). 라우팅 없음
- 트래픽: 없음
- 솔버: 없음. networkx 그래프 생성과 BFS 거리
- 게이트: [`scripts/gates.py`](../../scripts/gates.py)의 U1 행. 모든 규모와 seed에서 단순, d-정규, 연결이고, L에서 그래프 거리 1/2/3홉 비율이 외부 구현의 6.4/92.3/1.2%와 ±1%p 안이다
- 보고와 노트: [Phase 1 계획 3절 규모](../../phase1/PLAN.md#3-규모), [4절 통과 기준](../../phase1/PLAN.md#4-단위와-통과-기준). U1은 단위 노트가 없다

`networkx.random_regular_graph`로 Phase 1 계획의 다섯 규모(XS, S, S2, M, L)를 seed 5개씩 만든다. L(n=1000, d=64)의 거리 1/2/3홉 비율은 6.41/92.35/1.25%다 [측정]. 이후 모든 random regular 실험이 이 생성기를 쓴다.

<!-- generated:start -->

## 설정

`experiments/u1-topology.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `u1-topology` |
| `kind` | `topology` |
| `seeds` | `[1, 2, 3, 4, 5]` |
| `scales` | 아래 `scales` 표, 5행 |

`scales`:

| # | `name` | `n` | `d` |
| --- | --- | --- | --- |
| 0 | `XS` | `64` | `8` |
| 1 | `S` | `128` | `16` |
| 2 | `S2` | `256` | `16` |
| 3 | `M` | `512` | `32` |
| 4 | `L` | `1000` | `64` |

## 다시 돌리기

```bash
uv run rnglab run experiments/u1-topology.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gates.py`](../../scripts/gates.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261207T072111Z-2a2b278` |
| commit | `2a2b278` |
| 시작 (UTC) | 2026-12-07T07:21:11+00:00 |
| 걸린 시간 | 3.4초 (3.442 s) |
| seed | `[1, 2, 3, 4, 5]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/u1-topology/20261207T072111Z-2a2b278/result.json`](../../results/u1-topology/20261207T072111Z-2a2b278/result.json), [`run.log`](../../results/u1-topology/20261207T072111Z-2a2b278/run.log) |

<!-- generated:end -->
