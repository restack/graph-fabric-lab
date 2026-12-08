# u4-oversub-s2

- 논문 대상: 없음. 외부 구현의 S2 수치와 교차 확인
- 토폴로지와 라우팅: [random regular](../topologies/rng-random-regular.md), [configuration model](../topologies/rng-configuration-model.md)(게이트 아님), [Spraypoint](../routing/spraypoint.md)(p=4, h=2)
- 트래픽: 무작위 permutation, 그래프 seed s의 행렬 k는 traffic seed (s, k)
- 솔버: LP(해석 B), HiGHS IPX(interior point), LP당 스레드 1. ECMP 균등 분할도 계산한다
- 게이트: [`scripts/gate_units/u4.py`](../../scripts/gate_units/u4.py). S2 LP 최악값 평균이 외부 [3.32, 3.48] ±0.05, ECMP가 행렬당 9.9 ±1.0
- 보고와 노트: [U4 노트 2절 게이트](../../phase1/notes/u4.md#2-게이트), [Phase 1 보고, 결과를 본 뒤 정하거나 바꾼 기준](../../phase1/README.md#결과를-본-뒤-정하거나-바꾼-기준)

LP 최악값은 3.431 [3.425, 3.434], 행렬당 ECMP는 10.68 [9.0, 14.0]이다 [측정]. ECMP 기준은 10개 중 최악값 12.2를 본 뒤 행렬당 값으로 바꿨다. 외부의 9.9가 permutation 하나의 값이라는 근거를 찾은 뒤다.

<!-- generated:start -->

## 설정

`experiments/u4-oversub-s2.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `u4-oversub-s2` |
| `kind` | `oversub` |
| `seeds` | `[1, 2, 3, 4, 5]` |
| `matrices` | `10` |
| `workers` | `7` |
| `lp.solver` | `ipm` |
| `lp.threads` | `1` |
| `cases` | 아래 `cases` 표, 2행 |

`cases`:

| # | `name` | `n` | `d` | `p` | `h` | `graph` |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | `S2` | `256` | `16` | `4` | `2` |  |
| 1 | `S2-cm` | `256` | `16` | `4` | `2` | `configuration_model` |

## 다시 돌리기

```bash
uv run rnglab run experiments/u4-oversub-s2.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/u4.py`](../../scripts/gate_units/u4.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261207T092745Z-852af7e` |
| commit | `852af7e` |
| 시작 (UTC) | 2026-12-07T09:27:45+00:00 |
| 걸린 시간 | 40초 (40.165 s) |
| seed | `[1, 2, 3, 4, 5]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/u4-oversub-s2/20261207T092745Z-852af7e/result.json`](../../results/u4-oversub-s2/20261207T092745Z-852af7e/result.json), [`run.log`](../../results/u4-oversub-s2/20261207T092745Z-852af7e/run.log) |

<!-- generated:end -->
