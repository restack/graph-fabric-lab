# p3u3-htsim-validation

- 논문 대상: 없음. Phase 3 RQ4(H3)의 transport 실험에 쓸 패킷 시뮬레이터를 정적 LP·ECMP 값에 맞춰 보는 검증이다 ([Phase 3 계획 3절](../../phase3/PLAN.md#3-단위와-통과-기준) P3-U3)
- 토폴로지와 라우팅: [random regular](../topologies/rng-random-regular.md) n=32, d=8과 [Spraypoint](../routing/spraypoint.md) p=4, h=2(그래프 seed를 해시 seed로), [fat-tree](../topologies/fat-tree.md) 8포트 3:1 pod 4개(ToR 24개)와 [ECMP 최단 경로](../routing/shortest-path.md). 호스트는 RNG ToR마다 8개, fat-tree ToR마다 4개, NIC은 링크 하나 속도라 ToR 용량과 같다
- 트래픽: ToR permutation(`traffic.permutation`, seed)을 호스트로 올린 것. ToR s의 호스트 k가 ToR π(s)의 호스트 k로 끝나지 않는 flow를 보낸다. `single-4`, `single-16`은 호스트 쌍마다 연결 4개, 16개다
- 솔버: `htsim_graph`(uet-htsim 65ea315에 GraphSwitch를 더한 것, [`third_party/uet-htsim`](../../third_party/uet-htsim/README.md)). UEC NSCC, 링크 100 Gbps, MTU 4096, 홉 1 µs. 2 ms를 돌리고 뒤 1 ms의 수신량으로 속도를 잰다. 비교값은 `oversub.lp`(HiGHS IPX), `oversub.ecmp`, `rnglab.fluid.maxmin`
- 게이트: [`scripts/gate_units/p3u3.py`](../../scripts/gate_units/p3u3.py). V1 모든 (flow, 링크)가 라우팅이 허용하는 것, V2 엔트로피 하나는 경로 하나, V3 spray(엔트로피 32768개)의 최대 링크 부하가 ECMP r의 3% 안, V4 가장 부하가 큰 링크의 flow 속도 × 그 링크 부하가 1의 10% 안, V5 fat-tree spray가 LP λ의 10% 안이고 평균 속도가 균등 분할 max-min 평균의 5% 안
- 보고와 노트: [P3-U3 노트](../../phase3/notes/u3.md)

연결마다 패킷이 지난 링크를 GraphSwitch가 세고, 실험이 그 기록을 라우팅 표와 대조한다. 정적 모델은 링크 부하를 예측하고 패킷 시뮬레이터는 링크가 그 부하로 차는지를 보여 준다. flow 사이 몫은 transport가 정하므로 flow별 속도와 max-min 모델의 차이, 연결 수와 spray에 따른 최대 부하 변화는 게이트가 아니라 노트로 낸다. 속도 측정은 풀이 끝난 뒤 n=32–256 random regular(호스트 8개씩)에서 하나씩 돈다.

기존 게이트 9개 중 7개가 PASS다. 규칙을 어긴 전달은 0이고 spray의 최대 링크 부하는 RNG에서 ECMP r의 [−0.7%, +1.1%] 안이다 [측정]. FAIL은 V3 fat-tree(동률 링크의 극값으로 +3.3%)와 V4 RNG single-1(seed 3의 가장 붐비는 링크가 86%만 참)이다 [측정, 추론]. 연결 하나가 경로 하나를 쓰면 최대 부하가 RNG에서 ECMP r의 1.37배이고, 연결 16개면 0.99배다. NSCC 아래 가장 느린 flow는 어느 모드에서도 LP λ 0.368의 절반에 못 미친다(가장 높은 것이 single-16의 0.176) [측정]. 자세한 표는 [P3-U3 노트 4절](../../phase3/notes/u3.md#4-검증)에 있다.

추가 검증은 8 ms 동안 경로를 기록하고 마지막 7 ms의 수신율을 잰다. 기존 시드 1–3과 별도로 시드 4–6을 검사했다. 새 시드에서 V3 fat-tree 최대 절대 오차 1.685%, V4 RNG single-1 최대 절대 오차 1.462%로 두 검사를 통과했다. V4는 최대 부하가 같은 모든 링크를 확인한다. 기존 시드 3의 79번 링크는 8 ms에서도 오차가 −12.77%다.

<!-- generated:start -->

## 설정

`experiments/p3u3-htsim-validation.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u3-htsim-validation` |
| `kind` | `htsim_validation` |
| `seeds` | `[1, 2, 3]` |
| `workers` | `8` |
| `sim.end_us` | `2000` |
| `sim.window_us` | `[1000, 2000]` |
| `followup.sim.end_us` | `8000` |
| `followup.sim.window_us` | `[1000, 8000]` |
| `followup.holdout_seeds` | `[4, 5, 6]` |
| `followup.modes.fat_tree` | `oblivious-32768` |
| `followup.modes.rng` | `single-1` |
| `fabrics.rng.rng.n` | `32` |
| `fabrics.rng.rng.d` | `8` |
| `fabrics.rng.rng.p` | `4` |
| `fabrics.rng.rng.h` | `2` |
| `fabrics.rng.hosts_per_switch` | `8` |
| `fabrics.fat_tree.fat_tree.ports` | `8` |
| `fabrics.fat_tree.fat_tree.oversub` | `3` |
| `fabrics.fat_tree.fat_tree.pods` | `4` |
| `fabrics.fat_tree.hosts_per_switch` | `4` |
| `modes.single-1.lb` | `single` |
| `modes.single-1.connections` | `1` |
| `modes.single-4.lb` | `single` |
| `modes.single-4.connections` | `4` |
| `modes.single-16.lb` | `single` |
| `modes.single-16.connections` | `16` |
| `modes.flowlet.lb` | `flowlet` |
| `modes.flowlet.connections` | `1` |
| `modes.oblivious-32768.lb` | `oblivious` |
| `modes.oblivious-32768.paths` | `32768` |
| `modes.oblivious-256.lb` | `oblivious` |
| `modes.oblivious-256.paths` | `256` |
| `modes.reps-256.lb` | `reps` |
| `modes.reps-256.paths` | `256` |
| `speed.sizes` | `[32, 64, 128, 256]` |
| `speed.d` | `8` |
| `speed.p` | `4` |
| `speed.h` | `2` |
| `speed.seed` | `1` |
| `speed.hosts_per_switch` | `8` |
| `speed.end_us` | `1000` |
| `speed.modes.single-1.lb` | `single` |
| `speed.modes.oblivious-256.lb` | `oblivious` |
| `speed.modes.oblivious-256.paths` | `256` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u3-htsim-validation.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p3u3.py`](../../scripts/gate_units/p3u3.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261215T025536Z-0cc585b` |
| commit | `0cc585b` (dirty) |
| 시작 (UTC) | 2026-12-15T02:55:36+00:00 |
| 걸린 시간 | 1분 3초 (63.283 s) |
| seed | `[1, 2, 3]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u3-htsim-validation/20261215T025536Z-0cc585b/result.json`](../../results/p3u3-htsim-validation/20261215T025536Z-0cc585b/result.json), [`run.log`](../../results/p3u3-htsim-validation/20261215T025536Z-0cc585b/run.log) |

<!-- generated:end -->
