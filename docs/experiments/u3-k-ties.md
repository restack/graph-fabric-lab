# u3-k-ties

- 논문 대상: Figure 12의 64-shortest 곡선 차이 원인. 게이트 아님 [논문 §9.2, p.10–11]
- 토폴로지와 라우팅: [random regular](../topologies/rng-random-regular.md), [configuration model](../topologies/rng-configuration-model.md). k-shortest에서 k번째 길이의 동점만 균등 무작위로 고른다(`ties: uniform`)
- 트래픽: 없음. seed마다 균등 표본 순서쌍 20,000개
- 솔버: arc 용량 1의 최대 흐름
- 게이트: [`scripts/gate_units/u3.py`](../../scripts/gate_units/u3.py)가 노트로만 출력한다
- 보고와 노트: [U3 노트 5절 64-shortest 차이의 원인](../../phase1/notes/u3.md#5-64-shortest-차이의-원인), [Phase 1 보고, 남은 차이](../../phase1/README.md#남은-차이)

논문은 k-shortest 알고리즘도 동점 처리도 쓰지 않는다 [논문 §9.2, p.10–11]. `u3-min-cut`은 Yen 순서를 쓰고, 이 실행은 더 짧은 경로를 모두 넣은 뒤 k번째 길이에서 균등하게 고른다. 64-shortest 사분위는 34/35/37로 그림에 맞지만, 같은 규칙의 8-shortest는 7/8/8로 그림 4.4/4.9/5.5에서 멀어진다 [측정]. 두 곡선을 함께 맞추는 규칙은 찾지 못했다.

<!-- generated:start -->

## 설정

`experiments/u3-k-ties.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `u3-k-ties` |
| `kind` | `min_cut` |
| `seeds` | `[1, 2, 3]` |
| `processes` | `6` |
| `cases` | 아래 `cases` 표, 2행 |

`cases`:

| # | `name` | `graph` | `n` | `d` | `spraypoint` | `k_shortest` |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | `L-rr` | `random_regular` | `1000` | `64` | `[]` | `{k: [8, 64], pairs: 20000, ties: uniform}` |
| 1 | `L-cm` | `configuration_model` | `1000` | `64` | `[]` | `{k: [8, 64], pairs: 20000, ties: uniform}` |

## 다시 돌리기

```bash
uv run rnglab run experiments/u3-k-ties.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/u3.py`](../../scripts/gate_units/u3.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261207T082217Z-d5695db` |
| commit | `d5695db` |
| 시작 (UTC) | 2026-12-07T08:22:17+00:00 |
| 걸린 시간 | 47초 (47.388 s) |
| seed | `[1, 2, 3]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/u3-k-ties/20261207T082217Z-d5695db/result.json`](../../results/u3-k-ties/20261207T082217Z-d5695db/result.json), [`run.log`](../../results/u3-k-ties/20261207T082217Z-d5695db/run.log) |

<!-- generated:end -->
