# u6-min-cut

- 논문 대상: §9.3의 저-f 차이 설명. Figure 13 RNG 설계의 경로 수다 [논문 §9.3, p.11]
- 토폴로지와 라우팅: [random regular](../topologies/rng-random-regular.md)(n=192, d=16), [Spraypoint](../routing/spraypoint.md)(p=10, h=2). `u6-figure13`과 같은 그래프다
- 트래픽: 없음. 모든 순서쌍
- 솔버: arc 용량 1의 최대 흐름
- 게이트: 없음. U6 노트 4절의 원인 분석 근거다
- 보고와 노트: [U6 노트 4절 matchings 역전의 원인](../../phase1/notes/u6.md#4-matchings-역전의-원인)

fat-tree의 up-down 경로는 모든 쌍에 ToR 차수(여기서 16)만큼 링크가 겹치지 않는 경로를 준다. 이 설계의 Spraypoint min cut 중앙값은 인접 쌍 10, 비인접 쌍 13이다 [측정]. 저-f matchings의 r가 활성 쌍 중 가장 나쁜 d/min cut에 묶이는 이유다 [추론].

<!-- generated:start -->

## 설정

`experiments/u6-min-cut.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `u6-min-cut` |
| `kind` | `min_cut` |
| `seeds` | `[1, 2, 3]` |
| `processes` | `16` |
| `spraypoint` | 아래 `spraypoint` 표, 1행 |
| `cases` | 아래 `cases` 표, 1행 |

`spraypoint`:

| # | `p` | `h` | `pairs` |
| --- | --- | --- | --- |
| 0 | `10` | `2` | `all` |

`cases`:

| # | `name` | `graph` | `n` | `d` |
| --- | --- | --- | --- | --- |
| 0 | `figure13-rng` | `random_regular` | `192` | `16` |

## 다시 돌리기

```bash
uv run rnglab run experiments/u6-min-cut.yaml
```

이 실험의 `result.json`을 읽는 게이트: 없음.

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261207T105121Z-7c19419` |
| commit | `7c19419` |
| 시작 (UTC) | 2026-12-07T10:51:21+00:00 |
| 걸린 시간 | 1.5초 (1.517 s) |
| seed | `[1, 2, 3]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/u6-min-cut/20261207T105121Z-7c19419/result.json`](../../results/u6-min-cut/20261207T105121Z-7c19419/result.json), [`run.log`](../../results/u6-min-cut/20261207T105121Z-7c19419/run.log) |

<!-- generated:end -->
