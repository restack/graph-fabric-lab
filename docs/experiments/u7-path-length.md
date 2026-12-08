# u7-path-length

- 논문 대상: Figure 7 p=16의 누적 3홉 비율 0.925 [논문 Figure 7, p.7]
- 토폴로지와 라우팅: 기본 [ShuffleBox](../topologies/rng-shufflebox.md) 그래프(방 10개, xor 배선), [Spraypoint](../routing/spraypoint.md)(p=16과 2, h=2)
- 트래픽: 없음. 모든 순서쌍의 경로 길이
- 솔버: 없음. `u2-path-length`와 같은 `path_length` 종류
- 게이트: [`scripts/gate_units/u7.py`](../../scripts/gate_units/u7.py). `u2-path-length` 결과와 나란히 비교한다
- 보고와 노트: [U7 노트 5.3절 Figure 7](../../phase1/notes/u7.md#53-figure-7-p16-cdf3), [Phase 1 보고, 남은 차이](../../phase1/README.md#남은-차이)

ShuffleBox의 p=16 누적 3홉은 0.9253으로 논문 0.925와 맞는다. random regular는 0.938, configuration model은 0.9256이다 [측정]. 이 값은 평균 차수가 정한다. 평균 차수가 비슷한 두 그래프를 Figure 7로는 가릴 수 없다 [추론]. xor 배선은 transpose(0.919)를 함께 잰 뒤에 골랐으므로 독립 증거가 아니다.

<!-- generated:start -->

## 설정

`experiments/u7-path-length.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `u7-path-length` |
| `kind` | `path_length` |
| `seeds` | `[1, 2, 3]` |
| `h` | `2` |
| `cases` | 아래 `cases` 표, 2행 |
| `variants.default` | `{}` |

`cases`:

| # | `name` | `n` | `d` | `p` | `graph` |
| --- | --- | --- | --- | --- | --- |
| 0 | `L-p16-shufflebox` | `1000` | `64` | `16` | `shufflebox` |
| 1 | `L-p2-shufflebox` | `1000` | `64` | `2` | `shufflebox` |

## 다시 돌리기

```bash
uv run rnglab run experiments/u7-path-length.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/u7.py`](../../scripts/gate_units/u7.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261207T075007Z-72c5d8e` |
| commit | `72c5d8e` |
| 시작 (UTC) | 2026-12-07T07:50:07+00:00 |
| 걸린 시간 | 27초 (26.86 s) |
| seed | `[1, 2, 3]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/u7-path-length/20261207T075007Z-72c5d8e/result.json`](../../results/u7-path-length/20261207T075007Z-72c5d8e/result.json), [`run.log`](../../results/u7-path-length/20261207T075007Z-72c5d8e/run.log) |

<!-- generated:end -->
