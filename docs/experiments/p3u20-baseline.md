# p3u20-baseline

- 논문 대상: RQ3 후속으로, U8 확장 설계의 1:1 판정이 ShuffleBox 배선 모형에서도 유지되는지 사전 검산을 재현한다 [추론].
- 토폴로지와 라우팅: [random regular](../topologies/rng-random-regular.md)(U8 논리 그래프), [ShuffleBox](../topologies/rng-shufflebox.md)(147대·44링크, 147대·48레인 템플릿, 291대·92링크 배선), [Spraypoint](../routing/spraypoint.md) p = 3, h = 4
- 트래픽: U8 사후 검증 기록의 설계별 순열 15개(시드 1–3, 탐색 2개, counting 3개)를 해시로 맞춰 다시 만든다. 배선마다 counting 순열 하나를 새로 만들고 같은 순열을 논리 그래프에도 넣는다. 모든 ToR이 NIC 수만큼 보낸다.
- 솔버: HiGHS PDLP 10⁻⁵, 스레드 1, LP당 1시간, 동시 3개. LP 분할 재생 부하와 정수 약쌍대 하한을 함께 기록한다. 배선별 반례는 정수 용량 계산의 유리수 하한으로 판정한다.
- 보고와 노트: [P3-U20 A](../../phase3/notes/u20a.md), 계획 [P3-U20](../../phase3/notes/u20.md) 3절 A

여기서는 NIC와 광섬유 한 쌍의 속도를 같게 둔다. 400G 포트 하나를 100G 네 레인으로 나누는 조건은 [별도 실험 H](p3u20-breakout.md)에서 다룬다.

사전 검산 결과를 이미 본 **재현 실험**이다. 입력은 [U8 사후 검증 기록](p3u8-crossover-audit.md)의 바이트 해시로 고정한다. 147대의 44링크 배선은 네 쌍 묶음 제약에서 나온 용량이 더 작은 대안이고 U8의 46링크 설계와 같지 않다. 48레인 템플릿 하한은 그 템플릿에서 스위치당 46링크 이하를 고르는 경우에만 적용되고 재배선이나 다른 장비를 배제하지 않는다. 게이트 `scripts/gate_units/p3u20a.py`는 원본 기록과 수요 해시, 배선의 광섬유 쌍 양 끝에서 센 병렬 링크, 반례의 유리수 하한과 저장된 길이의 약쌍대 하한을 모두 다시 계산하고 분류를 원자료에서 다시 정한다 [추론].

**결과.** 사전 검산을 그대로 재현했다. 147대·44링크 배선에서 U8 순열 15건은 해당 경로에서 모두 과부하로 증명됐다. 가장 작은 정수 가격 하한은 약 1.03029다. 291대·92링크 배선에서는 15건이 r_split 0.9799–0.9856으로 통과한다. 배선별 counting 순열은 방향별 용량을 147대 44링크에서 587–591, 48레인 템플릿에서 41–84, 291대에서 114–223 단위 초과한다. 이 9개 순열은 어떤 라우팅으로도 1:1이 불가능하지만 U8 논리 그래프에서는 r_split 0.9274–0.9410으로 통과한다. 표와 해석은 [P3-U20 A 5–7절](../../phase3/notes/u20a.md)에 있다 [측정, 추론].

<!-- generated:start -->

## 설정

`experiments/p3u20-baseline.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u20-baseline` |
| `kind` | `physical_baseline` |
| `seeds` | `[1, 2, 3]` |
| `source.record` | `results/p3u8-crossover-audit/20261214T023447Z-ae40bcb/result.json` |
| `source.sha256` | `ded2646c3c6410d38cb7cb001358bf6240c74e10880a5821055b497e87971cc4` |
| `designs` | 아래 `designs` 표, 2행 |
| `plants` | 아래 `plants` 표, 3행 |
| `wiring.rooms` | `10` |
| `wiring.alpha` | `1.0` |
| `wiring.spare` | `0.0` |
| `wiring.wiring` | `xor` |
| `wiring.max_connectors` | `7` |
| `wiring.keep_parallel` | `true` |
| `counting.stream` | `73` |
| `counting.draw` | `0` |
| `pass_tolerance` | `0.0001` |
| `certificate.scale_bits` | `32` |
| `lp.solver` | `pdlp` |
| `lp.tolerance` | `1e-05` |
| `lp.threads` | `1` |
| `lp.time_limit` | `3600` |
| `budget.workers` | `3` |
| `budget.process_s` | `3600` |
| `budget.post_reserve_s` | `60` |

`designs`:

| # | `gpus` | `ports` | `n` | `d` | `c_lo` | `c_hi` | `count_hi` | `p` | `h` |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | `20480` | `64` | `147` | `46` | `17` | `18` | `61` | `3` | `4` |
| 1 | `81920` | `128` | `291` | `92` | `35` | `36` | `55` | `3` | `4` |

`plants`:

| # | `gpus` | `role` | `graph` | `n` | `d` | `budget_d` |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | `20480` | `plant` | `shufflebox` | `147` | `44` |  |
| 1 | `20480` | `template` | `shufflebox` | `147` | `48` | `46` |
| 2 | `81920` | `plant` | `shufflebox` | `291` | `92` |  |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u20-baseline.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p3u20a.py`](../../scripts/gate_units/p3u20a.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261219T032106Z-3825a90` |
| commit | `3825a90` |
| 시작 (UTC) | 2026-12-19T03:21:06+00:00 |
| 걸린 시간 | 8분 29초 (509.019 s) |
| seed | `[1, 2, 3]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u20-baseline/20261219T032106Z-3825a90/result.json`](../../results/p3u20-baseline/20261219T032106Z-3825a90/result.json), [`run.log`](../../results/p3u20-baseline/20261219T032106Z-3825a90/run.log) |

<!-- generated:end -->
