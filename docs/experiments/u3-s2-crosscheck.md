# u3-s2-crosscheck

- 논문 대상: 없음. 외부 구현의 평균 min cut과 교차 확인
- 토폴로지와 라우팅: [random regular](../topologies/rng-random-regular.md), [Spraypoint](../routing/spraypoint.md)(p=4, h=2)
- 트래픽: 없음. S2(n=256, d=16)의 모든 순서쌍
- 솔버: arc 용량 1의 최대 흐름
- 게이트: [`scripts/gate_units/u3.py`](../../scripts/gate_units/u3.py)가 노트로만 출력한다
- 보고와 노트: [U3 노트 2절 측정 정의](../../phase1/notes/u3.md#2-측정-정의)

평균 min cut은 비인접 13.89 [13.87, 13.90], 인접 12.28 [12.27, 12.29]이고 외부 구현은 13.9, 12.3이다 [측정]. 두 구현이 같은 min cut 정의를 쓴다는 근거다 [추론].

<!-- generated:start -->

## 설정

`experiments/u3-s2-crosscheck.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `u3-s2-crosscheck` |
| `kind` | `min_cut` |
| `seeds` | `[1, 2, 3]` |
| `processes` | `6` |
| `cases` | 아래 `cases` 표, 1행 |

`cases`:

| # | `name` | `graph` | `n` | `d` | `spraypoint` |
| --- | --- | --- | --- | --- | --- |
| 0 | `S2` | `random_regular` | `256` | `16` | `[{p: 4, h: 2, pairs: all}]` |

## 다시 돌리기

```bash
uv run rnglab run experiments/u3-s2-crosscheck.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/u3.py`](../../scripts/gate_units/u3.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261207T082209Z-d5695db` |
| commit | `d5695db` |
| 시작 (UTC) | 2026-12-07T08:22:09+00:00 |
| 걸린 시간 | 7.0초 (6.997 s) |
| seed | `[1, 2, 3]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/u3-s2-crosscheck/20261207T082209Z-d5695db/result.json`](../../results/u3-s2-crosscheck/20261207T082209Z-d5695db/result.json), [`run.log`](../../results/u3-s2-crosscheck/20261207T082209Z-d5695db/run.log) |

<!-- generated:end -->
