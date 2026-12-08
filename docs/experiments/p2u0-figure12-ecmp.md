# p2u0-figure12-ecmp

- 논문 대상: Figure 12의 ECMP 최단 경로 비교군. 논문 그림에는 없고 브리프 Phase 1 3번 항목이 요구한다 [논문 Figure 12, p.11]
- 토폴로지와 라우팅: [random regular](../topologies/rng-random-regular.md)(n=1000, d=64), [ECMP 최단 경로](../routing/shortest-path.md)(`rnglab.shortest`, t에 한 홉 가까운 이웃 전부). 비교 대상은 `u3-min-cut`의 [Spraypoint](../routing/spraypoint.md) 곡선이다
- 트래픽: 없음. 순서쌍 999,000개 전부
- 솔버: arc 용량 1의 최대 흐름
- 게이트: [`scripts/gate_units/p2u0.py`](../../scripts/gate_units/p2u0.py). 논문 곡선이 없어 사분위를 보고하고 `verify`와 쌍 수만 확인한다
- 보고와 노트: [Phase 2 계획 2절](../../phase2/PLAN.md#2-단위와-통과-기준), [P2-U0 노트 5절 Figure 12 ECMP 비교군](../../phase2/notes/u0.md#5-figure-12-ecmp-최단-경로-비교군)

`u3-min-cut`과 같은 그래프, seed, 쌍이다. ECMP 최단 경로의 min cut은 q1/중앙값/q3 2/4/5이고, 같은 그래프의 Spraypoint는 58/59/61이다 [측정]. 인접 쌍은 직결 링크 하나뿐이라 항상 1이다.

<!-- generated:start -->

## 설정

`experiments/p2u0-figure12-ecmp.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p2u0-figure12-ecmp` |
| `kind` | `min_cut` |
| `seeds` | `[1, 2, 3]` |
| `processes` | `16` |
| `cases` | 아래 `cases` 표, 1행 |

`cases`:

| # | `name` | `graph` | `n` | `d` | `spraypoint` | `shortest_path` |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | `L-rr` | `random_regular` | `1000` | `64` | `[]` | `{pairs: all}` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p2u0-figure12-ecmp.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p2u0.py`](../../scripts/gate_units/p2u0.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261207T193436Z-93acc25` |
| commit | `93acc25` |
| 시작 (UTC) | 2026-12-07T19:34:36+00:00 |
| 걸린 시간 | 2분 45초 (164.983 s) |
| seed | `[1, 2, 3]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p2u0-figure12-ecmp/20261207T193436Z-93acc25/result.json`](../../results/p2u0-figure12-ecmp/20261207T193436Z-93acc25/result.json), [`run.log`](../../results/p2u0-figure12-ecmp/20261207T193436Z-93acc25/run.log) |

<!-- generated:end -->
