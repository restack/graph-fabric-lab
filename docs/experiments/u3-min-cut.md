# u3-min-cut

- 논문 대상: Figure 12와 부록 F.3 표. 링크가 겹치지 않는 경로 수다 [논문 §9.2 p.10–11, Figure 12 p.11, 부록 F.3 p.24]
- 토폴로지와 라우팅: [random regular](../topologies/rng-random-regular.md), [configuration model](../topologies/rng-configuration-model.md), [Spraypoint](../routing/spraypoint.md). k-shortest는 networkx의 Yen 순서다(`rnglab.paths.k_shortest`)
- 트래픽: 없음. 순서쌍마다 min cut을 잰다. Spraypoint는 L의 순서쌍 999,000개 전부(p>0 행은 인접 쌍 64,000개), k-shortest는 seed마다 균등 표본 20,000쌍이다
- 솔버: arc 용량 1의 최대 흐름(`rnglab.paths.min_cut`). LP 없음
- 게이트: [`scripts/gate_units/u3.py`](../../scripts/gate_units/u3.py). D1은 F.3 12칸마다 중앙값/d가 표 값 − 0.05 이상이다. Figure 12는 Spraypoint 중앙값이 58.6 ±2, 8·64-shortest 사분위가 판독값 ±1이다. [`p2u0.py`](../../scripts/gate_units/p2u0.py)는 ECMP 최단 경로 비교군과 나란히 놓으려고 이 결과를 읽는다
- 보고와 노트: [Phase 1 보고, 재현 표](../../phase1/README.md#재현-표), [U3 노트 1절 F.3 행과 열](../../phase1/notes/u3.md#1-f3-표의-행과-열), [3절 D1](../../phase1/notes/u3.md#3-d1-f3-각-칸), [4절 Figure 12](../../phase1/notes/u3.md#4-figure-12-n1000-d64-p4-h2), [7절 생성기 비교](../../phase1/notes/u3.md#7-생성기-비교-l)

F.3의 p=0 행은 p=4의 비인접 쌍에서, p = d/4, d/3, d/2 행은 p = 16, 21, 32의 인접 쌍에서 읽는다. 열은 h다. random regular에서 Spraypoint 중앙값은 59, 8-shortest 사분위는 4/5/5로 Figure 12와 맞는다 [측정]. 64-shortest는 16/17/18.7로 논문 33.0/34.4/35.9의 절반이라 FAIL이다 [측정]. regime-rr(n=8192)는 부록 F의 pd/n ≤ 0.25 가정을 지키는 참고 case이고 게이트가 아니다.

<!-- generated:start -->

## 설정

`experiments/u3-min-cut.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `u3-min-cut` |
| `kind` | `min_cut` |
| `seeds` | `[1, 2, 3]` |
| `processes` | `6` |
| `spraypoint` | 아래 `spraypoint` 표, 12행 |
| `cases` | 아래 `cases` 표, 3행 |

`spraypoint`:

| # | `p` | `h` | `pairs` |
| --- | --- | --- | --- |
| 0 | `4` | `1` | `all` |
| 1 | `4` | `2` | `all` |
| 2 | `4` | `4` | `all` |
| 3 | `16` | `1` | `adjacent` |
| 4 | `16` | `2` | `adjacent` |
| 5 | `16` | `4` | `adjacent` |
| 6 | `21` | `1` | `adjacent` |
| 7 | `21` | `2` | `adjacent` |
| 8 | `21` | `4` | `adjacent` |
| 9 | `32` | `1` | `adjacent` |
| 10 | `32` | `2` | `adjacent` |
| 11 | `32` | `4` | `adjacent` |

`cases`:

| # | `name` | `graph` | `n` | `d` | `k_shortest` | `destinations` | `spraypoint` |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | `L-rr` | `random_regular` | `1000` | `64` | `{k: [8, 64], pairs: 20000}` |  |  |
| 1 | `L-cm` | `configuration_model` | `1000` | `64` | `{k: [8, 64], pairs: 20000}` |  |  |
| 2 | `regime-rr` | `random_regular` | `8192` | `64` |  | `50` | `[{p: 4, h: 1, pairs: 20000}, {p: 4, h: 2, pairs: 20000}, {p: 4, h: 4, pairs: 20000}, {p: 16, h: 1, pairs: adjacent}, {p: 16, h: 2, pairs: adjacent}, {p: 16, h: 4, pairs: adjacent}, {p: 21, h: 1, pairs: adjacent}, {p: 21, h: 2, pairs: adjacent}, {p: 21, h: 4, pairs: adjacent}, {p: 32, h: 1, pairs: adjacent}, {p: 32, h: 2, pairs: adjacent}, {p: 32, h: 4, pairs: adjacent}]` |

## 다시 돌리기

```bash
uv run rnglab run experiments/u3-min-cut.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p2u0.py`](../../scripts/gate_units/p2u0.py), [`scripts/gate_units/u3.py`](../../scripts/gate_units/u3.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261207T074644Z-1beb9b7` |
| commit | `1beb9b7` |
| 시작 (UTC) | 2026-12-07T07:46:44+00:00 |
| 걸린 시간 | 34분 20초 (2060.484 s) |
| seed | `[1, 2, 3]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/u3-min-cut/20261207T074644Z-1beb9b7/result.json`](../../results/u3-min-cut/20261207T074644Z-1beb9b7/result.json), [`run.log`](../../results/u3-min-cut/20261207T074644Z-1beb9b7/run.log) |

<!-- generated:end -->
