# p3u16-weight-precision

- 논문 대상: 현재 배치의 RNG 가중치를 정수로 반올림할 때의 완료 시간. [원고 §6.3](../../paper/sections/06-capacity.tex)과 [부록 C 표 12](../../paper/sections/13-appendix.tex)는 배율을 2¹⁶에서 2⁷ 또는 2⁶으로 낮춘 결과를 [배치 변경 실험](p3u15-placement-transfer.md)과 함께 보고한다.
- 토폴로지와 라우팅: P3-U5와 같은 RNG. 64포트, GPU 4,096개, rail 배치, ToR 232개, [random regular](../topologies/rng-random-regular.md) d=46과 [Spraypoint](../routing/spraypoint.md) p=46, h=4. seed는 그래프, Spraypoint 해시, 트래픽, 스위치 salt를 함께 바꾼다
- 트래픽: P3-U5의 ring all-reduce(100 MB)와 MoE all-to-all(GPU당 16 MB, dispatch와 combine), seed 1–3
- 솔버: (workload, seed)마다 시뮬레이션하는 행렬의 LP 하나(HiGHS PDLP, 허용오차 1e-5, 스레드 1, 1시간 한도). 패킷은 가중 선택을 더한 `htsim_graph`, UEC NSCC, 100 Gbps, MTU 4096, `-lb oblivious -paths 32768`. LP와 htsim은 한 번에 하나씩 돌린다
- 게이트: `scripts/gate_units/p3u16.py`. 등록 설정과 실행 순서, LP 최적, P3-U5와의 출처 대조(C0 LP, C1 16비트 대조), 가중치 파일과 규칙의 일치, 실행 무효 규칙(금지 hop, 가중치 0 링크 선택, 추적 누락, 미완료, 파일 sha256), 기록 감사(A1 깨끗한 커밋과 실행 식별, A2 LP 시간 한도와 재구성한 LP 입력, A3 재구성한 그래프·행렬 해시와 NIC 한계, A4 시간 성분의 일관성, A5 run.log, A6 체크포인트 사본), 그리고 사전 등록한 판정. 감사에 문제가 있으면 판정을 내지 않는다
- 보고와 노트: [P3-U16 노트](../../phase3/notes/u16.md)

같은 LP 해를 조건마다 다른 정수 표로 쓴다. `q16`은 P3-U5가 쓴 파일(비율 × 2^16 반올림) 그대로이고 짝비의 기준이다. `scale7`, `scale6`은 같은 규칙을 2^7, 2^6에서 적용하고, `scale17`은 정밀도를 높이며 `hash mod 합`의 대응만 바꾸는 재해시 대조다. `slots7`, `slots6`은 그룹마다 정확히 2^b개 슬롯을 큰 나머지 순으로 채우는 별도 해석이다. 정적 단계는 조건마다 파일을 다시 파싱한 정수로 유체 재생 r̂와 지원 손실을 내고, 패킷 단계는 T/t_nic, 경로 위 max-min, LP 및 양자화 분할 대비 실현 링크 부하를 잰다. slots의 패킷 실행은 등록한 조건(r̂ 차 > 0.02 또는 r̂ > 1)이 성립할 때만 돈다.

**결과.** 사전 등록 판정은 7비트와 6비트 모두 PRESERVED다. 같은 seed의 16비트 대조 대비 T 짝비 평균은 ring 1.0066(7비트), 1.0125(6비트), all-to-all 0.9998, 0.9999다. 정수화로 유체 재생 최대 부하가 3–9% 오르지만 가장 높은 값이 0.784라 NIC 한계를 바꾸지 않는다. 16비트 대조는 P3-U5 oracle 실행 6개를 비트 단위로 재현했다. 이 결론은 LP r가 0.68–0.72인 이 행렬의 여유에 기댄다. 표와 한계는 [P3-U16 노트](../../phase3/notes/u16.md) 결과 절에 있다 [측정, 추론].

**저장 폭과 슬롯 수.** `scale6`과 `scale7`에는 각각 64와 128로 반올림된 항목이 있다. 정수 필드의 최댓값을 63 또는 127로 제한하는 구현은 시험하지 않았다. 가중 그룹마다 64개 슬롯을 채우는 `slots6`은 추가 패킷 실험에서 ring 1.0038배, MoE 0.9999배였다. `slots7`은 유체 부하만 계산했다 [측정].

<!-- generated:start -->

## 설정

`experiments/p3u16-weight-precision.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u16-weight-precision` |
| `kind` | `weight_precision` |
| `seeds` | `[1, 2, 3]` |
| `checkpoint` | `results/p3u16-checkpoint` |
| `tmpdir` | `results/p3u16-tmp` |
| `sim.end_us` | `100000` |
| `lp.solver` | `pdlp` |
| `lp.tolerance` | `1e-05` |
| `lp.threads` | `1` |
| `lp.time_limit` | `3600` |
| `design.gpus` | `4096` |
| `design.ports` | `64` |
| `design.placement` | `rail` |
| `design.tors` | `232` |
| `design.p` | `46` |
| `design.h` | `4` |
| `workloads.ring.kind` | `ring` |
| `workloads.ring.size` | `100000000.0` |
| `workloads.all_to_all.kind` | `all_to_all` |
| `workloads.all_to_all.servers_per_group` | `8` |
| `workloads.all_to_all.size` | `16000000.0` |
| `transport.lb` | `oblivious` |
| `transport.paths` | `32768` |
| `conditions.q16.interpretation` | `exporter` |
| `conditions.q16.bits` | `16` |
| `conditions.q16.packets` | `true` |
| `conditions.scale16.interpretation` | `scale` |
| `conditions.scale16.bits` | `16` |
| `conditions.scale16.packets` | `false` |
| `conditions.scale17.interpretation` | `scale` |
| `conditions.scale17.bits` | `17` |
| `conditions.scale17.packets` | `true` |
| `conditions.scale7.interpretation` | `scale` |
| `conditions.scale7.bits` | `7` |
| `conditions.scale7.packets` | `true` |
| `conditions.scale6.interpretation` | `scale` |
| `conditions.scale6.bits` | `6` |
| `conditions.scale6.packets` | `true` |
| `conditions.slots7.interpretation` | `slots` |
| `conditions.slots7.bits` | `7` |
| `conditions.slots7.packets` | `conditional` |
| `conditions.slots6.interpretation` | `slots` |
| `conditions.slots6.bits` | `6` |
| `conditions.slots6.packets` | `conditional` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u16-weight-precision.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p3u16.py`](../../scripts/gate_units/p3u16.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261216T130822Z-baf6367` |
| commit | `baf6367` |
| 시작 (UTC) | 2026-12-16T13:08:22+00:00 |
| 걸린 시간 | 3시간 44분 (13487.936 s) |
| seed | `[1, 2, 3]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u16-weight-precision/20261216T130822Z-baf6367/result.json`](../../results/p3u16-weight-precision/20261216T130822Z-baf6367/result.json), [`run.log`](../../results/p3u16-weight-precision/20261216T130822Z-baf6367/run.log) |

<!-- generated:end -->
