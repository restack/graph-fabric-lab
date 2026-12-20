# p3u20-screen

- 논문 대상: RQ3 후속 P3-U20 B. 각 스위치 수에서 ShuffleBox 배선이 충족해야 하는 용량 하한을 계산하고 링크와 스위치 수를 비교한다.
- 토폴로지와 라우팅: [ShuffleBox](../topologies/rng-shufflebox.md) 배선(방 10개, XOR, α = 1, 커넥터 7개 이하, 병렬 링크 보존). 라우팅은 고정하지 않는다. 한 링크·두 링크 경로의 용량 상한만 쓴다.
- 트래픽: 시드마다 `capacity_bound.counting_permutation`이 고른 부하 집단 내 순열 하나. ToR i는 c_i개의 NIC를 σ(i)로 보낸다. 동률은 `default_rng([seed, 73, 0])`로 푼다.
- 솔버: LP 없음. 정수 할당(`scipy.optimize.linear_sum_assignment`)과 유리수 계산만 쓴다.
- 보고와 노트: [P3-U20 계획](../../phase3/notes/u20.md) 3절 B, [P3-U20 B](../../phase3/notes/u20b.md).

여기서는 NIC와 광섬유 한 쌍의 속도를 같게 둔다. 400G 포트 하나를 100G 네 레인으로 나누는 조건은 [별도 실험 H](p3u20-breakout.md)에서 다룬다.

20,480 GPU(rail당 n = 80–202)와 81,920 GPU(n = 160–401)의 모든 n을 시드 1–3에서 본다. 점마다 포트 묶음 d = 4⌊(P − ⌈E/n⌉)/4⌋, 제외 사유, 배선 진단(활성·루프·긴 경로, 서로 다른 이웃, 차수), 이상적·배선한 Clos 대비 스위치와 링크, r = 1의 최소 통과량 R₁과 λ = 10000/10001에서의 정확한 용량 초과 여부를 남긴다. `result.json`의 `points`는 점 하나가 탭으로 구분한 한 줄이며 `uv run python -m rnglab.experiments.physical_screen <result.json>`이 같은 내용을 TSV로 출력한다. 게이트 `scripts/gate_units/p3u20b.py`는 등록 설정, 점의 완전성, 정수 항등식, 판정과 요약을 기록에서 다시 계산하고 규모별 대표점을 별도 코드로 재현한다. `--replay`는 모든 점을 다시 만든다. 통과는 1:1을 뜻하지 않는다 [추론].

**결과.** 세 시드에서 모두 제외되지 않는 첫 n은 20,480 GPU에서 160(배선 Clos 대비 21.18% 절감), 81,920 GPU에서 294(26.87%)다. 147대·44링크 대안과 291대·92링크 설계는 이 모형의 세 시드 모두 용량 필요조건에서 탈락한다. 20,480에서는 160 위의 167이 배선 실패, 197이 ineligible이라 크기에 단조롭지 않다. 미제외는 1:1을 뜻하지 않는다 [측정, [P3-U20 B](../../phase3/notes/u20b.md) 3–4절].

`uv run --frozen python scripts/p3u20_compare.py --ports`는 원래 두 스위치 수에서 포트 속도 해석을 바꿔 이 하한을 다시 계산한다.

<!-- generated:start -->

## 설정

`experiments/p3u20-screen.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u20-screen` |
| `kind` | `physical_screen` |
| `seeds` | `[1, 2, 3]` |
| `scales` | 아래 `scales` 표, 2행 |
| `rails` | `8` |
| `group` | `4` |
| `wiring.rooms` | `10` |
| `wiring.alpha` | `1.0` |
| `wiring.spare` | `0.0` |
| `wiring.wiring` | `xor` |
| `wiring.max_connectors` | `7` |
| `wiring.keep_parallel` | `true` |
| `counting_stream` | `[73, 0]` |
| `overload` | `[10001, 10000]` |

`scales`:

| # | `gpus` | `nics` | `ports` | `n` | `clos_ideal` | `clos_wired` |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | `20480` | `2560` | `64` | `[80, 202]` | `200` | `203` |
| 1 | `81920` | `10240` | `128` | `[160, 401]` | `400` | `402` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u20-screen.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p3u20b.py`](../../scripts/gate_units/p3u20b.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261219T030918Z-924721e` |
| commit | `924721e` |
| 시작 (UTC) | 2026-12-19T03:09:18+00:00 |
| 걸린 시간 | 47초 (47.296 s) |
| seed | `[1, 2, 3]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u20-screen/20261219T030918Z-924721e/result.json`](../../results/p3u20-screen/20261219T030918Z-924721e/result.json), [`run.log`](../../results/p3u20-screen/20261219T030918Z-924721e/run.log) |

<!-- generated:end -->
