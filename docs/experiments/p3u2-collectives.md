# p3u2-collectives

- 논문 대상: RQ3·RQ4 정적 분석과 H1. 실제 collective 행렬에서 잡 크기 비율 f에 따라 RNG와 rail-optimized fat tree의 우열이 어디서 갈리는지, LP 최적 분할과 ECMP 균등 분할 각각에서 [브리프 1절 RQ3·RQ4, 3절 H1, 4절 Phase 3 2번]. 비교 기준은 논문 Figure 13의 clique/hubs/matchings다 [논문 §9.3, Figure 13, p.11–12]
- 토폴로지와 라우팅: [rail-optimized fat-tree](../topologies/rail-fat-tree.md)와 [ECMP 최단 경로](../routing/shortest-path.md) 대 [random regular](../topologies/rng-random-regular.md)("AI 패브릭 설계" 절)와 [Spraypoint](../routing/spraypoint.md). P3-U0 설계 중 두 패브릭이 같은 GPU 수에서 1:1이고 LP가 한 시간 안에 드는 64포트 1K·4K, 128포트 4K. RNG는 P3-U0이 Model 7.3으로 고른 크기(nics 16·d 48, nics 16·d 48, nics 32·d 96), h = 2, 가장 작은 p, NIC 배치 `per_rack`과 `rail`
- 트래픽: ring all-reduce, MoE all-to-all(expert 그룹 8·64·256 GPU, 균등과 Zipf 0.5), parameter server(잡 서버 8대마다 shard 서버 1대). 잡은 서버 round(f·S)대이고 배치는 `contiguous`, `random`(무작위 서버를 호스트 순서로 rank), `shuffled`(무작위 서버를 무작위 rank 순서로). 잡 하나가 빈 패브릭에 있는 경우(`single`)와 같은 잡 1/f개로 패브릭을 채운 경우(`filled`, f = 1/16, 1/4). 서버 사이 흐름은 받는 GPU의 rail NIC으로 나간다(PXN [추론]). 같은 패브릭에서 논문의 matchings·clique·hubs도 같은 f로 푼다. seed 3개
- 솔버: LP, HiGHS PDLP, KKT 1e-5, 스레드 1, 8개 동시, 한 건 1시간 제한. 같은 수요의 ECMP r도 낸다. rail fat tree는 가장 바쁜 leaf의 패브릭 송수신 비율이라는 닫힌 형태도 함께 기록한다
- 게이트: [`scripts/gate_units/p3u2.py`](../../scripts/gate_units/p3u2.py). 라우팅 `verify`, 모든 LP Optimal과 1시간 이내, rail fat tree의 LP·ECMP r = 닫힌 형태 ≤ 1, 모든 점에서 ECMP r ≥ LP r, 모든 점에 seed 3개. H1 판정과 근사 오차는 노트다. H1 판정 규칙은 실행 전에 `.audit/p3u2.tsv`에 적었다
- 보고와 노트: [Phase 3 계획 3절](../../phase3/PLAN.md#3-단위와-통과-기준), [P3-U2 노트](../../phase3/notes/u2.md)

r는 가장 바쁜 NIC이 선로 속도로 돌 때 패브릭이 전송을 몇 배 늘리는지다(`attachment.switch_traffic`). r ≤ 1이면 NIC이 시간을 정하므로 두 패브릭의 완료 시간은 같고, r의 차이는 다른 트래픽에 남는 여유일 뿐이다. 완료 시간 배수는 max(1, r)로 따로 낸다. 1:1 rail fat tree는 어떤 collective에서도 r ≤ 1이다. 균일하게 배선된 non-blocking Clos에서 균등 분할은 어느 링크도 leaf 링크보다 많이 싣지 않기 때문이다 [추론, 게이트로 측정 확인].

트리 LP는 seed 1의 f = 1/32, 1/4, 1에서만 풀고(`fat_tree_lp`), 나머지 점은 ECMP가 가장 바쁜 leaf의 하한과 같다는 인증으로 LP 최적값을 정한다. 3계층 64포트 4K 트리의 LP를 전부 풀면 4시간 예산을 넘었기 때문이다.

결과(2026-12-08 실행): 사전 등록한 H1 규칙은 LP에서 126사례 중 19사례 성립, ECMP에서 0사례다. 성립한 사례는 모두 per_rack RNG이고 대부분 rank 순서가 토폴로지와 무관한 shuffled 배치다(교차 f 0.24–0.43). f = 1에서 두 패브릭 모두 r ≤ 1이라 완료 시간은 같다. 호스트 순서 배치에서는 rail 트리가 모든 f에서 낮고, rail NIC RNG는 저-f 열세가 없다. 논문의 clique/hubs/matchings는 1:1 트리를 모든 f에서 r = 1로 보아 트리 r를 평균 0.5–1.0 과대평가하고 교차를 놓친다 [측정]. 자세한 표는 [P3-U2 노트](../../phase3/notes/u2.md)다.

![P3-U2 collectives](../../phase3/figures/p3u2-collectives.svg)

![P3-U2 patterns](../../phase3/figures/p3u2-patterns.svg)

<!-- generated:start -->

## 설정

`experiments/p3u2-collectives.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u2-collectives` |
| `kind` | `collective_lp` |
| `seeds` | `[1, 2, 3]` |
| `workers` | `8` |
| `gpus_per_server` | `8` |
| `designs` | 아래 `designs` 표, 3행 |
| `rng.placements` | `[per_rack, rail]` |
| `rng.h` | `2` |
| `rng.p` | `p_min` |
| `collectives` | 아래 `collectives` 표, 7행 |
| `placements` | `[contiguous, random, shuffled]` |
| `pxn` | `true` |
| `f` | `[0.03125, 0.0625, 0.125, 0.1875, 0.25, 0.375, 0.5, 0.75, 1.0]` |
| `filled_f` | `[0.0625, 0.25]` |
| `patterns` | `[matchings, clique, hubs]` |
| `h1.margin` | `0.05` |
| `lp.solver` | `pdlp` |
| `lp.tolerance` | `1e-05` |
| `lp.threads` | `1` |
| `lp.time_limit` | `3600` |
| `fat_tree_lp.seeds` | `[1]` |
| `fat_tree_lp.f` | `[0.03125, 0.25, 1.0]` |
| `figure_design` | `64p-4096` |
| `figures.collectives` | `phase3/figures/p3u2-collectives.svg` |
| `figures.patterns` | `phase3/figures/p3u2-patterns.svg` |

`designs`:

| # | `ports` | `gpus` |
| --- | --- | --- |
| 0 | `64` | `1024` |
| 1 | `64` | `4096` |
| 2 | `128` | `4096` |

`collectives`:

| # | `name` | `group` | `skew` | `ps_every` |
| --- | --- | --- | --- | --- |
| 0 | `ring` |  |  |  |
| 1 | `all_to_all` | `8` |  |  |
| 2 | `all_to_all` | `64` |  |  |
| 3 | `all_to_all` | `64` | `0.5` |  |
| 4 | `all_to_all` | `256` |  |  |
| 5 | `all_to_all` | `256` | `0.5` |  |
| 6 | `parameter_server` |  |  | `8` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u2-collectives.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p3u2.py`](../../scripts/gate_units/p3u2.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261208T052419Z-eb6b6ec` |
| commit | `eb6b6ec` |
| 시작 (UTC) | 2026-12-08T05:24:19+00:00 |
| 걸린 시간 | 3시간 36분 (12983.489 s) |
| seed | `[1, 2, 3]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u2-collectives/20261208T052419Z-eb6b6ec/result.json`](../../results/p3u2-collectives/20261208T052419Z-eb6b6ec/result.json), [`run.log`](../../results/p3u2-collectives/20261208T052419Z-eb6b6ec/run.log) |

<!-- generated:end -->
