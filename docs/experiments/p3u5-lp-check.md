# p3u5-lp-check

- 논문 대상: 없음. 가중 분할 실험(P3-U5, [Phase 3 계획 7절](../../phase3/PLAN.md#7-추가-단위-가중-분할-2026-12-08-운영자-결정))에 쓸 GraphSwitch 가중치가 LP 해를 그대로 실현하는지 보는 작은 그래프 점검이다
- 토폴로지와 라우팅: P3-U3의 [random regular](../topologies/rng-random-regular.md) n=32, d=8(ToR마다 호스트 8개)과 [Spraypoint](../routing/spraypoint.md) p=4, h=2 그리고 p=d=8, h=4. 그래프 seed를 해시 seed로 쓴다
- 트래픽: P3-U3의 ToR permutation을 호스트로 올린 끝나지 않는 연결, 호스트 쌍마다 하나
- 솔버: `oversub.lp_split`(HiGHS IPX, 허용오차 1e-7)의 분할을 `htsim_export.write_weights`로 내보내 `htsim_graph -weights`로 돌린다. 패킷마다 엔트로피 32768개를 도는 spray(`oblivious`), UEC NSCC, 링크 100 Gbps, MTU 4096, 2 ms
- 게이트: 허용오차는 첫 실행 전에 `.audit/p3u5.tsv`에 고정했다. seed와 그래프마다 실현된 링크 부하(연결별 추적 비율 × 수요)와 LP arc 흐름의 L1 차이 3% 이하, 가장 붐비는 링크 차이 ±5%, 정수로 쓴 가중치의 유체 부하 L1 차이 1e-3 이하, 모든 후보를 가중치 1로 쓴 파일과 파일 없음의 출력이 같음, 규칙 위반 전달 0
- 보고와 노트: [P3-U5 노트](../../phase3/notes/u5.md)

LP 해는 목적지마다 단일 sink 흐름이므로, 각 노드가 지나는 트래픽을 LP의 arc 흐름 비율대로 나누면 같은 arc 흐름이 나온다. 이 점검은 그 비율을 정수 가중치로 내보내고 스위치가 패킷마다 그 비율로 링크를 고를 때 링크 부하가 LP와 맞는지 본다.

<!-- generated:start -->

## 설정

`experiments/p3u5-lp-check.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u5-lp-check` |
| `kind` | `htsim_weighted_check` |
| `seeds` | `[1, 2, 3]` |
| `workers` | `6` |
| `paths` | `32768` |
| `sim.end_us` | `2000` |
| `sim.window_us` | `[1000, 2000]` |
| `lp.solver` | `ipm` |
| `lp.tolerance` | `1e-07` |
| `fabrics.rng-h2.rng.n` | `32` |
| `fabrics.rng-h2.rng.d` | `8` |
| `fabrics.rng-h2.rng.p` | `4` |
| `fabrics.rng-h2.rng.h` | `2` |
| `fabrics.rng-h2.hosts_per_switch` | `8` |
| `fabrics.rng-h4.rng.n` | `32` |
| `fabrics.rng-h4.rng.d` | `8` |
| `fabrics.rng-h4.rng.p` | `8` |
| `fabrics.rng-h4.rng.h` | `4` |
| `fabrics.rng-h4.hosts_per_switch` | `8` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u5-lp-check.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p3u5.py`](../../scripts/gate_units/p3u5.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261208T125059Z-7d1c5da` |
| commit | `7d1c5da` |
| 시작 (UTC) | 2026-12-08T12:50:59+00:00 |
| 걸린 시간 | 6.9초 (6.935 s) |
| seed | `[1, 2, 3]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u5-lp-check/20261208T125059Z-7d1c5da/result.json`](../../results/p3u5-lp-check/20261208T125059Z-7d1c5da/result.json), [`run.log`](../../results/p3u5-lp-check/20261208T125059Z-7d1c5da/run.log) |

<!-- generated:end -->
