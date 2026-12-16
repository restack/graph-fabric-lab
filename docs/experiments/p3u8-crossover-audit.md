# p3u8-crossover-audit

- 논문 대상: §5.3의 첫 두 rail별 RNG 비용 절감 지점에 대한 사후 검증
- 토폴로지와 라우팅: [random regular](../topologies/rng-random-regular.md), [rail-optimized fat-tree](../topologies/rail-fat-tree.md), [shortest-path](../routing/shortest-path.md), [Spraypoint](../routing/spraypoint.md)
- 트래픽: Clos는 다음 pod로 보내는 순환 순열과 무작위 순열 3개. RNG는 그래프별 탐색 순열 2개와 counting adversary의 동점 처리 3회
- 솔버: PDLP로 푼 뒤 분할을 다시 적용해 링크 부하를 확인한다.
- 보고와 노트: [P3-U8 §10](../../phase3/notes/u8.md), [원래 탐색](p3u8-crossover.md)

원래의 이상적 Clos 수와, spine마다 각 pod로 같은 수의 링크를 둔 배선을 비교한다. 게이트는 포트 한도와 ECMP 부하를 확인한다. RNG는 원래 크기와 3% 늘려 올림한 크기에서 각각 15건을 푼다. 142·282대는 추가 순열에서 과부하가 생겼다. 147·291대는 검사한 표본을 통과했다. 모든 순열에 대한 보장은 없다.

**후속 패킷 실험.** 확대 설계를 그대로 쓴 [20,480 GPU](p3u11-packets-20480.md)와 [81,920 GPU](p3u11-packets-81920.md) 실험에서 레일 하나씩을 시뮬레이션했다. [완료 시간 표](../routing/splits.md)에서 각 RNG와 균형 배선한 Clos를 시드별로 비교한다.

<!-- generated:start -->

## 설정

`experiments/p3u8-crossover-audit.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u8-crossover-audit` |
| `kind` | `crossover_audit` |
| `source` | `results/p3u8-crossover/20261209T025926Z-81058d9/result.json` |
| `seeds` | `[1, 2, 3]` |
| `workers` | `6` |
| `step` | `0.03` |
| `adversarial.counting` | `3` |
| `pass_tolerance` | `0.0001` |
| `lp.solver` | `pdlp` |
| `lp.tolerance` | `1e-05` |
| `lp.threads` | `1` |
| `lp.time_limit` | `3600` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u8-crossover-audit.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p3u8.py`](../../scripts/gate_units/p3u8.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261214T023447Z-ae40bcb` |
| commit | `ae40bcb` (dirty) |
| 시작 (UTC) | 2026-12-14T02:34:47+00:00 |
| 걸린 시간 | 3분 30초 (209.67 s) |
| seed | `[1, 2, 3]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u8-crossover-audit/20261214T023447Z-ae40bcb/result.json`](../../results/p3u8-crossover-audit/20261214T023447Z-ae40bcb/result.json), [`run.log`](../../results/p3u8-crossover-audit/20261214T023447Z-ae40bcb/run.log) |

<!-- generated:end -->
