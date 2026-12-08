# p2u1b-pod-size

- 논문 대상: NANOG 98 장애 슬라이드의 fat-tree 곡선. P2-U1에서 fat-tree 평균 저하가 재현되지 않은 원인을 pod 크기로 확인한다 [발표]. RQ2
- 토폴로지와 라우팅: [fat-tree](../topologies/fat-tree.md), ToR 960, 128포트, 3:1, pod당 ToR 12·24·48·96(병목 uplink 묶음 256·512·1,024·2,048). pod당 ToR 6(묶음 128)은 spine 포트 128보다 pod가 많아 지을 수 없어 확률 모형으로만 계산한다. LP 확인은 장애 뒤 [ECMP 최단 경로](../routing/shortest-path.md)로 다시 만든 라우팅에서 한다
- 트래픽: matchings f=1, P2-U1과 같은 행렬
- 장애: P2-U1과 같다. 스위치 사이 링크를 균등하게 뽑고, 장애 비율 0–0.3의 9점, 점마다 장애 표본 20개
- 솔버: r는 컷 하한(pod 컷, ToR 컷, 같은 pod 안 쌍의 컷)이다. pod 크기마다 상태 4개를 LP(HiGHS PDLP, KKT 1e-5)로 풀어 하한과 비교한다. 정규화는 P2-U1의 (a)
- 게이트: [`scripts/gate_units/p2u1b.py`](../../scripts/gate_units/p2u1b.py). 하한 = LP(1e-3 이내), 묶음 512 곡선이 P2-U1을 0.01 이내로 재현, 곡선이 묶음 크기 순서
- 보고와 노트: [P2-U1 노트 9절](../../phase2/notes/u1.md#9-p2-u1b-fat-tree-pod-크기-민감도)

하한 = LP는 상태 16개에서 최대 상대 차이 5.3e-5로 PASS다. 첫 실행에서는 pod당 ToR 96, x=0.3의 한 상태에서 LP가 하한보다 5.5% 높았다. 같은 pod 안 쌍의 컷을 하한에 더한 뒤 다시 돌렸고, 실패한 실행도 기록으로 남겼다 [측정]. 묶음 512 곡선은 x=0.3에서 1.0611로 P2-U1의 1.0604를 재현한다. 순서 게이트는 FAIL이다. 묶음 1,024와 2,048 곡선이 0.004 이내에서 서로 뒤바뀐다. matchings가 일부 쌍을 같은 pod 안에 남겨 pod마다 바깥 수요가 달라지기 때문이다 [측정].

x=0.3에서 지을 수 있는 크기 중 슬라이드에 가장 가까운 것은 pod당 ToR 12(묶음 256)로 1.108이다(슬라이드 1.15). 확률 모형은 묶음 약 175–189개(pod당 ToR 약 8–9개)에서 슬라이드 8점을 0.009 이내로 맞춘다. 이 크기는 ToR 960, 128포트, 3:1로는 지을 수 없다 [측정][추론].

![fat-tree pod 크기별 랜덤 링크 장애 곡선과 발표 슬라이드](../../phase2/figures/p2u1b-pod-size.svg)

<!-- generated:start -->

## 설정

`experiments/p2u1b-pod-size.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p2u1b-pod-size` |
| `kind` | `pod_size_failures` |
| `seeds` | `[1]` |
| `workers` | `12` |
| `trials` | `20` |
| `fractions` | `[0, 0.01, 0.02, 0.05, 0.1, 0.15, 0.2, 0.25, 0.3]` |
| `pattern` | `matchings` |
| `f` | `1.0` |
| `tors` | `960` |
| `ports` | `128` |
| `oversub` | `3` |
| `tors_per_pod` | `[6, 96]` |
| `model_only` | `[6]` |
| `lp.solver` | `pdlp` |
| `lp.tolerance` | `1e-05` |
| `lp.threads` | `1` |
| `lp_check.workers` | `4` |
| `lp_check.states` | `[[0, 0], [0.1, 0], [0.3, 0], [0.3, 1]]` |
| `u1_result` | `results/p2u1-link-failures/20261207T202621Z-b36a6a5/result.json` |
| `figure` | `phase2/figures/p2u1b-pod-size.svg` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p2u1b-pod-size.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p2u1b.py`](../../scripts/gate_units/p2u1b.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261208T014653Z-feb75d2` |
| commit | `feb75d2` |
| 시작 (UTC) | 2026-12-08T01:46:53+00:00 |
| 걸린 시간 | 13분 3초 (783.113 s) |
| seed | `[1]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p2u1b-pod-size/20261208T014653Z-feb75d2/result.json`](../../results/p2u1b-pod-size/20261208T014653Z-feb75d2/result.json), [`run.log`](../../results/p2u1b-pod-size/20261208T014653Z-feb75d2/run.log) |

<!-- generated:end -->
