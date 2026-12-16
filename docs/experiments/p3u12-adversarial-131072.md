# p3u12-adversarial-131072

- 논문 대상: RQ3. 131,072 GPU에서 128포트 rail 전체 RNG의 적대적 순열 검증
- 토폴로지와 라우팅: [random regular](../topologies/rng-random-regular.md)(n = 4,176, d = 96, NIC 31/32, rail 배치)와 [Spraypoint](../routing/spraypoint.md)(p = 96, h = 4). 그래프와 경로 해시가 원 실행과 같아야 한다
- 트래픽: 그래프 시드 1–3마다 counting adversary의 동점 처리 3회, 총 9개. NIC 클래스 안 derangement이고 모든 스위치가 NIC 용량 전부를 한 스위치로 보낸다. 보조로 LP 쌍대 길이에 대한 최선 응답 순열(시드마다 LP 최대 3개, 등록 판정 밖)
- 솔버: HiGHS PDLP, KKT 1e-5, 스레드 1개, 동시 작업 3개. 작업마다 프로세스 하나에 준비부터 종료까지 3,595초. 쌍대 길이로 만든 정수 약쌍대 증명서
- 보고와 노트: [P3-U12 노트](../../phase3/notes/u12.md), 원 설계는 [P3-U8 §11.1](../../phase3/notes/u8.md)과 [기존 LP 실행](p3u8-resume-131072.md)

U8의 1:1 판정은 무작위 스위치 순열 6개에 대한 것이다. 이 실험은 같은 그래프와 경로에서 적대적 순열 9개를 푼다. 행렬마다 LP의 `r_feasible`, LP 분할을 실제로 적용한 `r_split`, 라우팅과 무관한 counting 하한, LP 쌍대 길이로 만든 약쌍대 하한을 기록한다. 통과는 LP 최적 상태에서 `r_feasible`과 `r_split`이 모두 1.0001 이하일 때다. 약쌍대 하한이 1.0001을 넘으면 그 순열은 이 경로의 어떤 분할로도 나를 수 없다는 증명이다. 시간 제한에 걸린 LP는 미결이고, 그 뒤로는 새 LP를 시작하지 않는다. 판정 규칙은 [노트](../../phase3/notes/u12.md) 4–5절에 실행 전에 고정했다. 기록된 증명서는 `uv run --frozen python scripts/p3u12_verify_certificates.py`로 따로 검산한다.

첫 실행(49cab77)의 등록 판정은 미결이다. 통과 7개이고 2개는 HiGHS가 Unknown으로 끝냈다. 증명서와 실제 분할로 보면 9개 모두 r가 [0.98247, 0.98331] 안에 있다(하한은 내림, 상한은 올림). 보조 탐색 LP 5개에서도 1을 넘는 증명서는 없었다(가장 높은 증명서 r ≥ 0.985358). 자세한 값과 해석은 [노트](../../phase3/notes/u12.md) 9절에 있다.

중단되면 직전 실행 폴더를 주어 검증된 최적 LP와 쌍대 값을 재사용한다.

```bash
uv run --frozen rnglab run experiments/p3u12-adversarial-131072.yaml --resume-from "results/p3u12-adversarial-131072/$PREVIOUS_RUN"
```

**검산 범위.** 위 독립 검산 스크립트는 r > 1을 증명하는 하한에 딸린 길이 벡터만 다시 계산한다. v1.1.0의 해당 벡터는 0개다. 저장된 행렬·경로 해시, 정수 비율과 9개 게이트의 판정은 `uv run --frozen pytest -q tests/test_p3u12_adversarial.py`로 확인한다. [게이트 코드](../../scripts/gate_units/p3u12.py)에서 `Unknown`의 처리 규칙을 볼 수 있다.

<!-- generated:start -->

## 설정

`experiments/p3u12-adversarial-131072.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u12-adversarial-131072` |
| `kind` | `adversarial_audit` |
| `source` | `results/p3u8-resume-131072/20261215T050459Z-b7ae8d7/result.json` |
| `expect.endpoints` | `131072` |
| `expect.ports` | `128` |
| `expect.placement` | `rail` |
| `expect.n` | `4176` |
| `expect.d` | `96` |
| `expect.c_lo` | `31` |
| `expect.c_hi` | `32` |
| `expect.count_hi` | `1616` |
| `expect.p` | `96` |
| `expect.h` | `4` |
| `seeds` | `[1, 2, 3]` |
| `adversarial.counting` | `3` |
| `pass_tolerance` | `0.0001` |
| `workers` | `3` |
| `min_free_gb` | `12` |
| `memory_wait_s` | `3600` |
| `lp.solver` | `pdlp` |
| `lp.tolerance` | `1e-05` |
| `lp.threads` | `1` |
| `lp.time_limit` | `3600` |
| `budget.process_s` | `3595` |
| `budget.post_reserve_s` | `240` |
| `certificate.scale_bits` | `16` |
| `dual_adversary` | `true` |
| `search.rounds` | `3` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u12-adversarial-131072.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p3u12.py`](../../scripts/gate_units/p3u12.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261215T075051Z-49cab77` |
| commit | `49cab77` |
| 시작 (UTC) | 2026-12-15T07:50:51+00:00 |
| 걸린 시간 | 33분 40초 (2019.815 s) |
| seed | `[1, 2, 3]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u12-adversarial-131072/20261215T075051Z-49cab77/result.json`](../../results/p3u12-adversarial-131072/20261215T075051Z-49cab77/result.json), [`run.log`](../../results/p3u12-adversarial-131072/20261215T075051Z-49cab77/run.log) |

<!-- generated:end -->
