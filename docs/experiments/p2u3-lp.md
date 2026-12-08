# p2u3-lp

- 논문 대상: 부록 A.1의 Figure 16과 재배치 비용. 증설 중 oversubscription과 패널 도착 때 c-port 재배치가 r에 주는 영향이다 [논문 부록 A.1, p.16]
- 토폴로지와 라우팅: [ShuffleBox](../topologies/rng-shufflebox.md) plant 증설(`p2u3-curves`의 본 variant), [Spraypoint](../routing/spraypoint.md) p=4, h=2
- 트래픽: 무작위 permutation, 증설 seed마다 행렬 3개의 최악값
- 솔버: LP(해석 B). n ≤ 150은 HiGHS IPX(허용오차 1e-7), 그 위는 PDLP(KKT 1e-5), LP당 1시간 제한
- 게이트: [`scripts/gate_units/p2u3.py`](../../scripts/gate_units/p2u3.py). Figure 16 두 곡선의 방 1은 판독값의 20% 안, 방 2–5는 ±0.3. 패널 도착마다 재배치 표 완성
- 보고와 노트: [Phase 2 계획 2절](../../phase2/PLAN.md#2-단위와-통과-기준), [P2-U3 노트 6절 Figure 16](../../phase2/notes/u3.md#6-figure-16-oversubscription), [8절 재배치 비용](../../phase2/notes/u3.md#8-재배치-비용)

LP는 Figure 16의 x 격자(0.0125 간격)와 단계 끝마다 푼다. 패널이 도착하면 직후 r와, 재배치된 c-port의 1/B를 지나는 링크를 뺀 r를 함께 푼다(B = 1, 8). Figure 16 행 4개 중 3개가 FAIL이다. 방 2–5 FAIL 대부분은 t ≥ 0.25에서 LP가 판독보다 0.3–0.38 낮은 점이다 [측정]. 방향이 뒤집힌 곳은 없다. 재배치 표는 9건 모두 Optimal로 완성됐다 [측정].

![Figure 16, 증설 중 oversubscription](../../phase2/figures/p2u3-figure16.svg)

<!-- generated:start -->

## 설정

`experiments/p2u3-lp.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p2u3-lp` |
| `kind` | `expansion_lp` |
| `seeds` | `[1, 2, 3]` |
| `matrices` | `3` |
| `workers` | `6` |
| `rooms` | `5` |
| `tors_per_room` | `100` |
| `d` | `64` |
| `p` | `4` |
| `h` | `2` |
| `variant.wiring` | `transpose` |
| `variant.picker` | `lane_pair` |
| `curves.without` |  |
| `curves.with` | `0.3` |
| `steps` | `[0.0125, 0.025, 0.0375, 0.05, 0.0625, 0.075, 0.0875, 0.1, 0.1125, 0.125, 0.1375, 0.15, 0.1625, 0.175, 0.1875, 0.2, 0.2125, 0.225, 0.2375, 0.25, 0.2625, 0.275, 0.2875, 0.3, 0.3125, 0.325, 0.3375, 0.35, 0.3625, 0.375, 0.3875, 0.4, 0.4125, 0.425, 0.4375, 0.45]` |
| `batches` | `[1, 8]` |
| `lp.ipm_up_to_n` | `150` |
| `lp.ipm.solver` | `ipm` |
| `lp.ipm.tolerance` | `1e-07` |
| `lp.ipm.threads` | `1` |
| `lp.ipm.time_limit` | `3600` |
| `lp.pdlp.solver` | `pdlp` |
| `lp.pdlp.tolerance` | `1e-05` |
| `lp.pdlp.threads` | `1` |
| `lp.pdlp.time_limit` | `3600` |
| `figure` | `phase2/figures/p2u3-figure16.svg` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p2u3-lp.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p2u3.py`](../../scripts/gate_units/p2u3.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261207T201708Z-461995b` |
| commit | `461995b` |
| 시작 (UTC) | 2026-12-07T20:17:08+00:00 |
| 걸린 시간 | 2시간 37분 (9459.092 s) |
| seed | `[1, 2, 3]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p2u3-lp/20261207T201708Z-461995b/result.json`](../../results/p2u3-lp/20261207T201708Z-461995b/result.json), [`run.log`](../../results/p2u3-lp/20261207T201708Z-461995b/run.log) |

<!-- generated:end -->
