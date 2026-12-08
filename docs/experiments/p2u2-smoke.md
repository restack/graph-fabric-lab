# p2u2-smoke

- 논문 대상: 없음. `p2u2-correlated-failures` 파이프라인의 연기 시험이고 결과가 아니다
- 토폴로지와 라우팅: [ShuffleBox](../topologies/rng-shufflebox.md)(n=96, d=16, 방 4개)와 [Spraypoint](../routing/spraypoint.md) 대 [fat-tree](../topologies/fat-tree.md)(16포트)와 [ECMP 최단 경로](../routing/shortest-path.md)
- 트래픽: f=1 matchings
- 솔버: LP(HiGHS PDLP, KKT 1e-5)와 ECMP
- 게이트: 없음
- 보고와 노트: [P2-U2 노트 머리말의 다시 돌리기](../../phase2/notes/u2.md)

코드를 고친 뒤 전체 config 전에 돌린다. 몇 초 걸린다. 그림과 checkpoint를 `/tmp/rnglab-smoke/`에 쓰므로 결과 폴더도 그쪽으로 둔다.

```bash
uv run rnglab run experiments/p2u2-smoke.yaml --results /tmp/rnglab-smoke
```

<!-- generated:start -->

## 설정

`experiments/p2u2-smoke.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p2u2-smoke` |
| `kind` | `failure_units` |
| `seeds` | `[1, 2]` |
| `workers` | `6` |
| `tors` | `96` |
| `f` | `1.0` |
| `min_cut_pairs` | `200` |
| `lp.solver` | `pdlp` |
| `lp.tolerance` | `1e-05` |
| `lp.threads` | `1` |
| `lp.time_limit` | `3600` |
| `rng.n` | `96` |
| `rng.d` | `16` |
| `rng.p` | `4` |
| `rng.h` | `2` |
| `rng.rooms` | `4` |
| `rng.keep_parallel` | `true` |
| `rng.server_links` | `16` |
| `fat_tree.ports` | `16` |
| `fat_tree.oversub` | `3` |
| `fat_tree.pods` | `16` |
| `fat_tree.tors_per_pod` | `6` |
| `models.rng.tor` | `[1, 5]` |
| `models.rng.box` | `[1]` |
| `models.rng.trunk` | `[1, 4]` |
| `models.rng.panel` | `[1]` |
| `models.rng.room` | `[1]` |
| `models.fat_tree.agg` | `[1, 4]` |
| `models.fat_tree.spine` | `[1, 2]` |
| `models.fat_tree.pod` | `[1]` |
| `figure` | `/tmp/rnglab-smoke/p2u2-smoke.svg` |
| `checkpoint` | `/tmp/rnglab-smoke/p2u2-smoke.jsonl` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p2u2-smoke.yaml
```

이 실험의 `result.json`을 읽는 게이트: 없음.

## 최근 실행

`results/`에 git이 무시하지 않는 실행 기록이 없다.

<!-- generated:end -->
