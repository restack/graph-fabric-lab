# p3u18-unrestricted-flow

- 논문 대상: RQ5 후속으로, P3-U14에서 GPU 랙 16개일 때 배경 1:1이 깨진 원인이 Spraypoint 경로 제약인지 남은 그래프의 용량인지 가른다 [추론].
- 토폴로지와 라우팅: [random regular RNG](../topologies/rng-random-regular.md). GPU 팔을 예약한 뒤 남은 물리 링크의 두 방향을 모두 쓴다. 경로 제약이 없고 GPU 랙도 중계한다. U14의 [Spraypoint](../routing/spraypoint.md) 값은 같은 짝의 비교 대상으로만 쓴다.
- 트래픽: U14 기록의 그래프 다섯 개마다 배경 랙 112개의 고정점 없는 순열 세 개. 쌍마다 수요 8이다. 같은 순열을 full, outside, inside에 똑같이 쓴다.
- 솔버: 경로 제약 없는 arc-flow LP를 HiGHS IPM과 crossover로 한 건씩 푼다. 한 건당 1시간 한도다. 판정은 솔버 값이 아니라 정확한 유리수 증명서(경로 흐름 상한, 쌍대 길이·절단 하한)로 한다.
- 보고와 노트: [P3-U18](../../phase3/notes/u18.md).

입력은 커밋된 [U14 기록](../../results/p3u14-gpu-slice/20261216T004522Z-5cf7f75/result.json)에 sha256으로 고정한다. 실행은 예약 계획, 경로 해시, 순열 해시를 다시 만들어 기록과 같을 때만 LP를 푼다. r_up ≤ 1 + 10⁻⁴이면 통과, r_lo > 1 + 10⁻⁴일 때만 실패이고 나머지는 미결이다. 게이트 `scripts/gate_units/p3u18.py`는 입력을 따로 다시 만들고 저장 경로의 흐름 보존, 링크별 부하, 하한을 별도 코드로 정확히 다시 계산한다 [추론].

**결과.** 45건 모두 등록 기준 r_up ≤ 1 + 10⁻⁴를 통과했고 엄밀한 실패는 없다. 경로 제약 없는 r*는 full 0.761 [0.756, 0.771], inside 0.916 [0.903, 0.926]이다. outside는 하한이 정확히 1(중계점 절단)이고 상한은 1 + 2 × 10⁻¹⁰ 이하다. U14에서 실패한 outside 15개와 inside 10개가 모두 통과로 바뀌어, 그 실패는 Spraypoint 경로 제약에서 왔다. 정확한 등호 r* = 1은 사후 분석 [p3u18-relay-exact](p3u18-relay-exact.md)에서 보였다. 표와 해석은 [P3-U18 8–9절](../../phase3/notes/u18.md)에 있다 [측정, 추론].

<!-- generated:start -->

## 설정

`experiments/p3u18-unrestricted-flow.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u18-unrestricted-flow` |
| `kind` | `unrestricted_flow` |
| `seeds` | `[1, 2, 3, 4, 5]` |
| `source.record` | `results/p3u14-gpu-slice/20261216T004522Z-5cf7f75/result.json` |
| `source.sha256` | `42c6e347c2d29631d36482d88054fc214d19112bf010e31719171cd4f3b6b255` |
| `fabric.n` | `128` |
| `fabric.d` | `24` |
| `fabric.nics` | `8` |
| `gpu_racks` | `16` |
| `policies` | `[full, outside, inside]` |
| `permutations` | `[1, 2, 3]` |
| `epsilon` | `0.0001` |
| `optimality_gap` | `1e-06` |
| `lp.solver` | `ipm` |
| `lp.crossover` | `true` |
| `lp.tolerance` | `1e-09` |
| `lp.threads` | `1` |
| `lp.time_limit` | `3600` |
| `certificate.denominator` | `10000` |
| `certificate.digits` | `10` |
| `checkpoints` | `results/p3u18-unrestricted-flow/checkpoints` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u18-unrestricted-flow.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p3u18.py`](../../scripts/gate_units/p3u18.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261216T150045Z-f903331` |
| commit | `f903331` |
| 시작 (UTC) | 2026-12-16T15:00:45+00:00 |
| 걸린 시간 | 38분 53초 (2333.447 s) |
| seed | `[1, 2, 3, 4, 5]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u18-unrestricted-flow/20261216T150045Z-f903331/result.json`](../../results/p3u18-unrestricted-flow/20261216T150045Z-f903331/result.json), [`run.log`](../../results/p3u18-unrestricted-flow/20261216T150045Z-f903331/run.log) |

<!-- generated:end -->
