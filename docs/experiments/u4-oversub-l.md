# u4-oversub-l

- 논문 대상: §9.1 기본점 3.25. Figure 11의 기본점이기도 하다 [논문 §9.1, p.10]
- 토폴로지와 라우팅: [random regular](../topologies/rng-random-regular.md), [configuration model](../topologies/rng-configuration-model.md), [Spraypoint](../routing/spraypoint.md)(p=4, h=2)
- 트래픽: 무작위 permutation(균등 derangement). 그래프 seed s의 행렬 k는 traffic seed (s, k)를 쓴다
- 솔버: LP(해석 B, maximum concurrent flow), HiGHS PDLP, KKT 허용오차 1e-5, LP당 스레드 1. ECMP 균등 분할(해석 C)도 같이 계산한다
- 게이트: [`scripts/gate_units/u4.py`](../../scripts/gate_units/u4.py). L LP의 seed별 최악값 평균이 [3.12, 3.30] 안, LP 한 건 1시간 이하, ECMP 최고 부하 arc의 인접·비인접 분해 기록. [`u8.py`](../../scripts/gate_units/u8.py)는 기본점을 맞대려고 이 결과를 읽는다
- 보고와 노트: [U4 노트 1절 정식화](../../phase1/notes/u4.md#1-정식화), [2절 게이트](../../phase1/notes/u4.md#2-게이트), [4절 ECMP 분해](../../phase1/notes/u4.md#4-ecmp-분해), [Phase 1 보고, 논문에 없는 발견](../../phase1/README.md#논문에-없는-발견)

seed 3개 × 행렬 10개의 LP다. random regular는 3.274 [3.270, 3.278], configuration model은 3.291 [3.290, 3.292]이다 [측정]. ECMP r는 11.68로 LP의 3.57배다. 최고 부하 링크는 매번 어떤 목적지의 마지막 홉이다 [측정]. IPX(interior point)는 L LP 하나를 1시간 안에 풀지 못해서 PDLP를 쓴다.

<!-- generated:start -->

## 설정

`experiments/u4-oversub-l.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `u4-oversub-l` |
| `kind` | `oversub` |
| `seeds` | `[1, 2, 3]` |
| `matrices` | `10` |
| `workers` | `8` |
| `lp.solver` | `pdlp` |
| `lp.tolerance` | `1e-05` |
| `lp.threads` | `1` |
| `cases` | 아래 `cases` 표, 2행 |

`cases`:

| # | `name` | `n` | `d` | `p` | `h` | `graph` |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | `L` | `1000` | `64` | `4` | `2` |  |
| 1 | `L-cm` | `1000` | `64` | `4` | `2` | `configuration_model` |

## 다시 돌리기

```bash
uv run rnglab run experiments/u4-oversub-l.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/u4.py`](../../scripts/gate_units/u4.py), [`scripts/gate_units/u8.py`](../../scripts/gate_units/u8.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261207T084604Z-852af7e` |
| commit | `852af7e` |
| 시작 (UTC) | 2026-12-07T08:46:04+00:00 |
| 걸린 시간 | 41분 18초 (2478.419 s) |
| seed | `[1, 2, 3]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/u4-oversub-l/20261207T084604Z-852af7e/result.json`](../../results/u4-oversub-l/20261207T084604Z-852af7e/result.json), [`run.log`](../../results/u4-oversub-l/20261207T084604Z-852af7e/run.log) |

<!-- generated:end -->
