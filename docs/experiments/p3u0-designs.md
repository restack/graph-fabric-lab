# p3u0-designs

- 논문 대상: RQ3 1:1 비용 비교에 쓸 설계. 같은 GPU 수의 rail-optimized fat tree와 non-blocking RNG [브리프 1절 RQ3, 4절 Phase 3]
- 토폴로지와 라우팅: [rail-optimized fat-tree](../topologies/rail-fat-tree.md)와 [ECMP 최단 경로](../routing/shortest-path.md) 대 [random regular](../topologies/rng-random-regular.md)("AI 패브릭 설계" 절)와 [Spraypoint](../routing/spraypoint.md). GPU 1K, 4K, 16K × 64·128포트, 서버당 GPU 8개, 400G NIC
- 트래픽: 무장애 순열 둘. 스위치 순열(`collectives.switch_permutation`, 스위치마다 NIC 용량 전부를 다른 스위치 하나로, PLAN의 1:1 기준)과 GPU 무작위 순열(`collectives.permutation`, 배치마다 따로 모음). 그래프 seed 3개, 행렬은 seed마다 하나
- 솔버: LP, HiGHS PDLP, KKT 1e-5, 스레드 1, 12개 동시 실행. 같은 수요의 ECMP r도 낸다
- 게이트: [`scripts/gate_units/p3u0.py`](../../scripts/gate_units/p3u0.py). rail fat tree는 `verify` 통과, 닫힌 형태 스위치 수, 순열 LP r = 1. RNG는 `verify` 통과와 모든 LP Optimal만 본다. RNG r ≤ 1 판정은 P3-U1의 일이다
- 보고와 노트: [Phase 3 계획 3절](../../phase3/PLAN.md#3-단위와-통과-기준), [P3-U0 노트](../../phase3/notes/u0.md)

P3-U1이 비교할 설계를 짓고 스위치·링크 수와 무장애 순열 LP r를 낸다. RNG 크기는 `aifabric.rng_size`가 Model 7.3으로 고른다. 서버를 쪼개지 않고 단순 그래프가 되는 nics 중 종단 비율 1 이하인 p가 있는 가장 적은 ToR이다. Spraypoint는 h = 2에서 그 p 중 가장 작은 값과 p = d를 둘 다 푼다. 한 seed의 그래프를 `per_rack`과 `rail` 배치가 함께 쓴다. 스위치 순열은 스위치 수준 수요가 배치와 무관하므로 그래프마다 한 번(`placement: any`) 푼다.

rail fat tree는 여섯 설계 모두 스위치 순열 LP r = ECMP r = 1이다. RNG의 스위치 순열 LP r는 0.14–0.92인데, 64포트 GPU 16K(ToR 1,024개, nics 16, d 48)만 1.003–1.009로 1을 넘는다. Model 7.3은 0.978–0.986이었다. r는 (nics/d) × 평균 Spraypoint 경로 길이를 따르고 이 크기에서 경로가 3홉을 넘는다 [측정, 추론]. 자세한 표는 [P3-U0 노트](../../phase3/notes/u0.md) 3절이다.

<!-- generated:start -->

## 설정

`experiments/p3u0-designs.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u0-designs` |
| `kind` | `ai_fabrics` |
| `seeds` | `[1, 2, 3]` |
| `workers` | `12` |
| `gpus` | `[1024, 4096, 16384]` |
| `ports` | `[64, 128]` |
| `gpus_per_server` | `8` |
| `routing.spraypoint.h` | `2` |
| `routing.spraypoint.p` | `[p_min, d]` |
| `patterns` | `[switch_permutation, gpu_permutation]` |
| `lp.solver` | `pdlp` |
| `lp.tolerance` | `1e-05` |
| `lp.threads` | `1` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u0-designs.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p3u0.py`](../../scripts/gate_units/p3u0.py), [`scripts/gate_units/p3u1.py`](../../scripts/gate_units/p3u1.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261208T030000Z-294c5b0` |
| commit | `294c5b0` |
| 시작 (UTC) | 2026-12-08T03:00:00+00:00 |
| 걸린 시간 | 58분 6초 (3486.479 s) |
| seed | `[1, 2, 3]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u0-designs/20261208T030000Z-294c5b0/result.json`](../../results/p3u0-designs/20261208T030000Z-294c5b0/result.json), [`run.log`](../../results/p3u0-designs/20261208T030000Z-294c5b0/run.log) |

<!-- generated:end -->
