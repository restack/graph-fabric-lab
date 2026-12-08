# p2u2-correlated-failures

- 논문 대상: 브리프 3절 H5, 상관 장애. 같은 수의 링크를 잃을 때 상관 장애가 독립 장애보다 RNG를 더 해치는지 본다. 장애 단위는 Phase 0 미상 항목 6.2절이다
- 토폴로지와 라우팅: [ShuffleBox](../topologies/rng-shufflebox.md)(n=960, d=64, 방 10개, `keep_parallel`)와 [Spraypoint](../routing/spraypoint.md)(p=13, h=2) 대 [fat-tree](../topologies/fat-tree.md)(128포트, 24-ToR pod 40개)와 [ECMP 최단 경로](../routing/shortest-path.md). 장애 뒤 두 라우팅을 다시 만든다
- 트래픽: f=1 matchings, 행렬 (trial, 2, 1000, 0). 도달 가능한 쌍만
- 솔버: LP(HiGHS PDLP, KKT 1e-5, 1시간 제한)와 ECMP. min cut은 trial마다 균등 순서쌍 5,000개
- 게이트: [`scripts/gate_units/p2u2.py`](../../scripts/gate_units/p2u2.py). 실행 전에 `.audit/p2u2.tsv`에 적은 H5 규칙과 보조 규칙(고립 수요)
- 보고와 노트: [Phase 2 계획 2절](../../phase2/PLAN.md#2-단위와-통과-기준), [P2-U2 노트 2절 장애 모델](../../phase2/notes/u2.md#2-장애-모델), [3절 판정 규칙](../../phase2/notes/u2.md#3-미리-정한-h5-판정-규칙), [4절 판정](../../phase2/notes/u2.md#4-판정)

상관 장애 크기마다 같은 수의 랜덤 링크 장애를 짝으로 돌린다. 크기는 단위 하나와 잃은 링크 약 10%, 20%다. H5는 r 기준으로 기각이다. RNG 최대 페널티는 +0.2%p이고 fat-tree는 spine 128개에서 +382.6%p다 [측정]. 보조 규칙은 성립한다. 패널 하나가 살아 있는 수요의 19.3%를 고립시킨다 [측정]. config의 `checkpoint`는 끝난 scenario를 적어 두어, 같은 commit에서 다시 띄우면 이어서 돈다.

![상관 장애와 랜덤 링크 장애의 r 분포](../../phase2/figures/p2u2-correlated-failures.svg)

<!-- generated:start -->

## 설정

`experiments/p2u2-correlated-failures.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p2u2-correlated-failures` |
| `kind` | `failure_units` |
| `seeds` | `[1, 2, 3]` |
| `workers` | `6` |
| `tors` | `960` |
| `f` | `1.0` |
| `min_cut_pairs` | `5000` |
| `lp.solver` | `pdlp` |
| `lp.tolerance` | `1e-05` |
| `lp.threads` | `1` |
| `lp.time_limit` | `3600` |
| `rng.n` | `960` |
| `rng.d` | `64` |
| `rng.p` | `13` |
| `rng.h` | `2` |
| `rng.rooms` | `10` |
| `rng.keep_parallel` | `true` |
| `rng.server_links` | `64` |
| `fat_tree.ports` | `128` |
| `fat_tree.oversub` | `3` |
| `fat_tree.pods` | `40` |
| `fat_tree.tors_per_pod` | `24` |
| `models.rng.tor` | `[1, 48, 96]` |
| `models.rng.box` | `[1, 26, 52]` |
| `models.rng.trunk` | `[1, 96, 192]` |
| `models.rng.panel` | `[1, 2]` |
| `models.rng.room` | `[1, 2]` |
| `models.fat_tree.agg` | `[1, 64, 128]` |
| `models.fat_tree.spine` | `[1, 64, 128]` |
| `models.fat_tree.pod` | `[1, 4, 8]` |
| `figure` | `phase2/figures/p2u2-correlated-failures.svg` |
| `checkpoint` | `results/p2u2-correlated-failures/checkpoint.jsonl` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p2u2-correlated-failures.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p2u2.py`](../../scripts/gate_units/p2u2.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261207T222317Z-7b1667b` |
| commit | `7b1667b` |
| 시작 (UTC) | 2026-12-07T22:23:17+00:00 |
| 걸린 시간 | 2시간 15분 (8135.27 s) |
| seed | `[1, 2, 3]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p2u2-correlated-failures/20261207T222317Z-7b1667b/result.json`](../../results/p2u2-correlated-failures/20261207T222317Z-7b1667b/result.json), [`run.log`](../../results/p2u2-correlated-failures/20261207T222317Z-7b1667b/run.log) |

<!-- generated:end -->
