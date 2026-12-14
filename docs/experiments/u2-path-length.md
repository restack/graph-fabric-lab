# u2-path-length

- 논문 대상: Figure 7. Spraypoint 경로 길이 분포다 [논문 Figure 7, p.7]
- 토폴로지와 라우팅: [random regular](../topologies/rng-random-regular.md), [configuration model](../topologies/rng-configuration-model.md)(Figure 7 민감도 두 case), [Spraypoint](../routing/spraypoint.md)
- 트래픽: 없음. 모든 순서쌍의 Spraypoint 경로 길이를 센다
- 솔버: 없음. 라우팅 테이블 생성, 검증기(`rnglab.verify`), 경로 수 세기
- 게이트: [`scripts/gates.py`](../../scripts/gates.py)의 U2 행(검증기, L-p4 레벨 크기 64/256/679/0, L-p4 경로 길이 1/2/3/4홉이 외부 구현 0.1/6.3/25.6/68.0%와 ±1%p, Figure 7 p=2·p=16 누적값 ±0.015). [`u5.py`](../../scripts/gate_units/u5.py)는 Model 7.2와 비교하려고, [`u7.py`](../../scripts/gate_units/u7.py)는 ShuffleBox와 비교하려고 이 결과를 읽는다
- 보고와 노트: [Phase 1 보고, 재현 표](../../phase1/README.md#재현-표), [남은 차이](../../phase1/README.md#남은-차이), [Phase 1 계획 4절](../../phase1/PLAN.md#4-단위와-통과-기준). U2는 단위 노트가 없다

variant 다섯 개는 Phase 0 결정 D6의 S2·S3 해석 플래그다. case마다 seed별로 같은 그래프에서 variant를 모두 돈다. configuration model case는 default만 돈다. L-p4는 0.10/6.31/25.63/67.97%로 외부 구현과 맞고, Figure 7 p=2도 맞는다 [측정]. p=16 누적 3홉 0.938은 당초 기준 0.920 ± 0.015를 넘어 FAIL이다. 이후 픽셀 판독 0.925와는 0.013 차이로 허용 범위 안이지만 판정은 바꾸지 않았다 [측정]. 같은 설정의 configuration model 그래프는 0.9256이다. 이 값은 노드당 서로 다른 이웃 수가 정한다 [측정, 원인 해석은 추론].

<!-- generated:start -->

## 설정

`experiments/u2-path-length.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `u2-path-length` |
| `kind` | `path_length` |
| `seeds` | `[1, 2, 3]` |
| `h` | `2` |
| `cases` | 아래 `cases` 표, 9행 |
| `variants.default` | `{}` |
| `variants.s2_any_waypoint.s2` | `any_waypoint` |
| `variants.s3_no_fallback.s3_fallback` | `false` |
| `variants.s3b_outer_ring_only.s3b_bfs_domain` | `outer_ring_only` |
| `variants.parent_order_sorted.parent_order` | `sorted` |

`cases`:

| # | `name` | `n` | `d` | `p` | `graph` | `variants` |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | `L-p4` | `1000` | `64` | `4` |  |  |
| 1 | `L-p2` | `1000` | `64` | `2` |  |  |
| 2 | `L-p16` | `1000` | `64` | `16` |  |  |
| 3 | `L-p1` | `1000` | `64` | `1` |  |  |
| 4 | `S-p4` | `128` | `16` | `4` |  |  |
| 5 | `S2-p4` | `256` | `16` | `4` |  |  |
| 6 | `sparse-p2` | `1000` | `8` | `2` |  |  |
| 7 | `L-p2-cm` | `1000` | `64` | `2` | `configuration_model` | `[default]` |
| 8 | `L-p16-cm` | `1000` | `64` | `16` | `configuration_model` | `[default]` |

## 다시 돌리기

```bash
uv run rnglab run experiments/u2-path-length.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gates.py`](../../scripts/gates.py), [`scripts/gate_units/u5.py`](../../scripts/gate_units/u5.py), [`scripts/gate_units/u7.py`](../../scripts/gate_units/u7.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261207T072115Z-2a2b278` |
| commit | `2a2b278` |
| 시작 (UTC) | 2026-12-07T07:21:15+00:00 |
| 걸린 시간 | 4분 41초 (281.342 s) |
| seed | `[1, 2, 3]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/u2-path-length/20261207T072115Z-2a2b278/result.json`](../../results/u2-path-length/20261207T072115Z-2a2b278/result.json), [`run.log`](../../results/u2-path-length/20261207T072115Z-2a2b278/run.log) |

<!-- generated:end -->
