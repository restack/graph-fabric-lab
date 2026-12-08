# u3-table-size

- 논문 대상: §3의 포워딩 엔트리 수. 8-shortest가 n=10K에서 약 320K라는 논증이다 [논문 §3, p.3]
- 토폴로지와 라우팅: [random regular](../topologies/rng-random-regular.md)(n=10,000, d=64), [Spraypoint](../routing/spraypoint.md)(p=4, h=2). k-shortest는 Yen 순서다
- 트래픽: 없음. k-shortest는 seed마다 표본 순서쌍 5,000개, Spraypoint는 표본 목적지 100개
- 솔버: 없음. 경로와 next hop을 센다
- 게이트: [`scripts/gate_units/u3.py`](../../scripts/gate_units/u3.py). 8-shortest 라우터당 엔트리가 논문의 4kn = 320K 근처인지 본다
- 보고와 노트: [U3 노트 6절 포워딩 엔트리 수](../../phase1/notes/u3.md#6-포워딩-엔트리-수-논문-3), [Phase 1 보고, 재현 표](../../phase1/README.md#재현-표)

d는 §3에 없어서 §5의 128포트 예를 따라 64로 뒀다 [추론]. 8-shortest는 라우터당 315,712로 논문 320K와 맞고, 같은 계산법의 Spraypoint는 16,697이다 [측정]. 목적지별 그룹 방식의 Spraypoint는 스위치 한도 16K를 넘는다. 논문의 d^h 그룹 방식은 구현하지 않았다 [논문 §5, p.5].

<!-- generated:start -->

## 설정

`experiments/u3-table-size.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `u3-table-size` |
| `kind` | `table_size` |
| `seeds` | `[1, 2, 3]` |
| `graph` | `random_regular` |
| `n` | `10000` |
| `d` | `64` |
| `k` | `8` |
| `pairs` | `5000` |
| `destinations` | `100` |
| `spraypoint.p` | `4` |
| `spraypoint.h` | `2` |

## 다시 돌리기

```bash
uv run rnglab run experiments/u3-table-size.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/u3.py`](../../scripts/gate_units/u3.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261207T082105Z-d5695db` |
| commit | `d5695db` |
| 시작 (UTC) | 2026-12-07T08:21:05+00:00 |
| 걸린 시간 | 42초 (41.827 s) |
| seed | `[1, 2, 3]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/u3-table-size/20261207T082105Z-d5695db/result.json`](../../results/u3-table-size/20261207T082105Z-d5695db/result.json), [`run.log`](../../results/u3-table-size/20261207T082105Z-d5695db/run.log) |

<!-- generated:end -->
