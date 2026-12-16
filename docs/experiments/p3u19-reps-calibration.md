# p3u19-reps-calibration

- 논문 대상: 호스트 1,024개에서 원본 uet-htsim과 패킷 시뮬레이터의 완료 시간 대조. [원고 §3.4](../../paper/main.pdf)에서 P3-U4·U5·U9의 REPS·spray 결과를 낸 `htsim_graph`를 uet-htsim이 직접 공개한 load-balancing 검증 기록(`validate_load_balancing_snd.out`, 커밋 26582774)과 비교한다 [코드].
- 토폴로지와 라우팅: upstream 기본 1,024노드 [fat-tree](../topologies/fat-tree.md)(k = 16, 3계층, 1:1, ToR당 호스트 8)를 `rnglab.fattree`로 만들고 [ECMP 최단 경로](../routing/shortest-path.md)로 내보낸다. Core 번호만 다르고 upstream 배선과 같다(게이트 S1).
- 트래픽: upstream 파일 `perm_1024n_1024c_0u_2000000b.cm`을 그대로 쓴다. 호스트 1,024개가 각각 다른 한 호스트로 2,000,000 B를 0 µs에 보낸다.
- 솔버: LP는 없다. 시뮬레이터 세 개(기록 커밋 `htsim_uec`, 고정 커밋 `htsim_uec`, 고정 커밋 `htsim_graph`)를 한 번에 하나씩 돌린다.
- 보고와 노트: [P3-U19](../../phase3/notes/u19.md). 사전 등록은 그 노트 1절이다.

L0은 기록 커밋 바이너리로 upstream 실험 10개를 기록된 명령줄 그대로 돌려 공개 기록과 맞춘다. L1은 같은 명령줄을 고정 커밋 바이너리로 돌려 버전 차이를 잰다. L1b와 L2는 `htsim_graph`가 표현할 수 있는 네 실험(oblivious, bitmap, 기본 SACK REPS, 기본 SACK mixed)을 seed 1–20으로 돌린다. L1b는 upstream `htsim_uec`로, L2는 `htsim_graph`로 돌려 꼬리 FCT 분포를 비교한다. 패킷마다 SACK을 보내는 실험과 큐 500 실험은 `htsim_graph`가 SACK 문턱과 큐 크기에 맞춘 최소 RTO를 표현하지 못해 L0·L1에서만 돈다.

**결과(실행 20261216T172615Z-fee828e).** 기록 커밋과 고정 커밋의 `htsim_uec` 모두 공개 기록 10행을 꼬리·최소 FCT와 송신 요약까지 정확히 재현했다. `htsim_graph`의 seed 평균 꼬리 FCT는 같은 커밋 upstream 대비 REPS −0.67%, oblivious +0.98%, bitmap +0.23%, mixed −0.11%다. 네 실험 모두 95% 구간이 ±3% 안에 들었다. C1–C4를 모두 통과해 등록 판정은 **CALIBRATED**다. 연결별 중앙값 차이는 0.1% 안이다. S2는 `htsim_graph`의 RTT가 1 ps 작아 등록대로 FAIL이다. seed 간 꼬리 퍼짐은 한두 연결의 지연 때문에 달라 보이지만 유의하지 않다. 표와 분류, 한계는 [P3-U19 2–5절](../../phase3/notes/u19.md)에 있다 [측정].

게이트는 입력 해시(I1), 바이너리 출처(I2), 배선과 경로(S1), 유도 상수(S2), 실행 유효성(V), 기록 재현(L0, L1), 결정성(D), 보정 지표(C1–C4)를 확인한다. C1은 두 구현의 시드 평균 꼬리 FCT 차이가 절댓값으로 3% 이하면 PASS, 3% 초과 6% 이하면 NEAR다.

**S2 실패와 판정 보류는 다르다.** 원본에서 재계산한 RTT는 기준보다 1 ps 짧다. S2는 실패하지만 C1–C4는 독립적으로 판정한다. 반면 재계산한 값과 저장된 요약이 다르거나 실행 폴더 이름, 출처 커밋, 작업별 인자와 해시 등 [무결성 검사](../../phase3/notes/u19.md)가 실패하면 보정 판정을 보류한다(`WITHHELD`).

체크포인트가 있는 기계에서 연결별 FCT로 통계와 해시를 다시 계산하려면 `uv run python scripts/gate_units/p3u19.py`를 실행한다. 새로 시뮬레이션할 때는 먼저 `scripts/p3u19_build_upstream.sh`로 바이너리를 빌드한다.

<!-- generated:start -->

## 설정

`experiments/p3u19-reps-calibration.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u19-reps-calibration` |
| `kind` | `reps_calibration` |
| `seeds` | `[1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20]` |
| `checkpoint` | `results/p3u19-checkpoint` |
| `timeout_s` | `600` |
| `connections` | `1024` |
| `upstream.repo` | `https://github.com/ultraethernet/uet-htsim` |
| `upstream.recorded_commit` | `26582774401d2679e13a1141b3aad652dff34b63` |
| `upstream.files.spec.path` | `htsim/sim/datacenter/validate_load_balancing_snd.txt` |
| `upstream.files.spec.sha256` | `9be0e1b81925198afa8bede87ddc92a932daa3e217fb3951a40c30b928ceae26` |
| `upstream.files.record.path` | `htsim/sim/datacenter/validate_outputs/validate_load_balancing_snd.out` |
| `upstream.files.record.sha256` | `a2898217ce52c80251e05c2b838e6dd4feb6e89cd894dbcf6fa686a028878f08` |
| `upstream.files.matrix.path` | `htsim/sim/datacenter/connection_matrices/perm_1024n_1024c_0u_2000000b.cm` |
| `upstream.files.matrix.sha256` | `59fed7ae6bcc12a863a81d16a36a514e975b7a1b6c9fd729542d69d550480c3e` |
| `upstream.files.runner.path` | `htsim/sim/datacenter/validate.py` |
| `upstream.files.runner.sha256` | `42575f37e92e88bab18d80e8eaf0235e5ebc4bcbb841d665f3ba90cd33f17267` |
| `binaries.recorded.kind` | `htsim_uec` |
| `binaries.recorded.commit` | `recorded` |
| `binaries.recorded.path` | `third_party/uet-htsim/build/p3u19/build-26582774401d2679e13a1141b3aad652dff34b63/datacenter/htsim_uec` |
| `binaries.recorded.checkout` | `third_party/uet-htsim/build/p3u19/src-26582774401d2679e13a1141b3aad652dff34b63` |
| `binaries.pinned.kind` | `htsim_uec` |
| `binaries.pinned.commit` | `pinned` |
| `binaries.pinned.path` | `third_party/uet-htsim/build/htsim/datacenter/htsim_uec` |
| `binaries.pinned.checkout` | `third_party/uet-htsim/src` |
| `binaries.graph.kind` | `htsim_graph` |
| `binaries.graph.commit` | `pinned` |
| `binaries.graph.path` | `third_party/uet-htsim/build/htsim_graph` |
| `binaries.graph.checkout` | `third_party/uet-htsim/src` |
| `fabric.fat_tree.ports` | `16` |
| `fabric.fat_tree.oversub` | `1` |
| `fabric.fat_tree.pods` | `16` |
| `fabric.hosts_per_switch` | `8` |
| `graph.paths` | `128` |
| `graph.end_us` | `1000` |
| `graph.extra` | `[-linkspeed_gbps, 100, -mtu, 4150]` |
| `static.rtt_ps` | `14022720` |
| `static.bdp_pkt` | `43` |
| `static.queue_bytes` | `178450` |
| `static.mtu` | `4150` |
| `static.linkspeed_bps` | `100000000000` |
| `static.ecn_low` | `37350` |
| `static.ecn_high` | `145250` |
| `experiments` | 아래 `experiments` 표, 10행 |
| `calibrated` | `[oblivious, bitmap, reps, mixed]` |
| `determinism.experiment` | `reps` |
| `determinism.seed` | `1` |
| `gates.c1_pass` | `0.03` |
| `gates.c1_near` | `0.06` |
| `gates.c2` | `0.03` |
| `gates.c3` | `0.02` |
| `gates.c4` | `0.03` |

`experiments`:

| # | `key` | `name` | `params` | `graph_lb` | `recorded` |
| --- | --- | --- | --- | --- | --- |
| 0 | `oblivious` | `Large permutation, oblivious (1024 nodes)` | `[-sender_cc_only, -end, 1000, -load_balancing_algo, oblivious, -paths, 128]` | `oblivious` | `{tail_us: 212.794, min_us: 167.831, new: 501760, rtx: 628, acks: 187305, nacks: 628}` |
| 1 | `oblivious-q500` | `Large permutation, oblivious, large queues (1024 nodes)` | `[-sender_cc_only, -end, 1000, -q, 500, -load_balancing_algo, oblivious, -paths, 128]` |  | `{tail_us: 221.895, min_us: 167.573, new: 501760, rtx: 0, acks: 187792, nacks: 0}` |
| 2 | `bitmap` | `Large permutation, bitmap (1024 nodes)` | `[-sender_cc_only, -end, 1000, -load_balancing_algo, bitmap, -paths, 128]` | `bitmap` | `{tail_us: 200.507, min_us: 167.749, new: 501760, rtx: 1, acks: 171855, nacks: 1}` |
| 3 | `bitmap-q500` | `Large permutation, bitmap, large queues (1024 nodes)` | `[-sender_cc_only, -end, 1000, -q, 500, -load_balancing_algo, bitmap, -paths, 128]` |  | `{tail_us: 202.349, min_us: 167.749, new: 501760, rtx: 0, acks: 171850, nacks: 0}` |
| 4 | `reps-sack1` | `Large permutation, REPS, 1SACK/packet (1024 nodes)` | `[-sender_cc_only, -end, 1000, -load_balancing_algo, reps, -sack_threshold, 4000, -paths, 128]` |  | `{tail_us: 198.246, min_us: 169.306, new: 501760, rtx: 0, acks: 501760, nacks: 0}` |
| 5 | `reps-sack1-q500` | `Large permutation, REPS 1 packet per SACK, large queues (1024 nodes)` | `[-sender_cc_only, -end, 1000, -q, 500, -load_balancing_algo, reps, -sack_threshold, 4000, -paths, 128]` |  | `{tail_us: 198.246, min_us: 169.306, new: 501760, rtx: 0, acks: 501760, nacks: 0}` |
| 6 | `reps` | `Large permutation, REPS, 4SACK/packet (1024 nodes)` | `[-sender_cc_only, -end, 1000, -load_balancing_algo, reps, -paths, 128]` | `reps` | `{tail_us: 208.239, min_us: 167.884, new: 501760, rtx: 44, acks: 183437, nacks: 44}` |
| 7 | `mixed-sack1` | `Large permutation, mixed (bitmap+REPS), 1SACK/packet (1024 nodes)` | `[-sender_cc_only, -end, 1000, -load_balancing_algo, mixed, -sack_threshold, 4000, -paths, 128]` |  | `{tail_us: 193.184, min_us: 169.237, new: 501760, rtx: 0, acks: 501760, nacks: 0}` |
| 8 | `mixed-sack1-q500` | `Large permutation, mixed 1 packet per SACK, large queues (1024 nodes)` | `[-sender_cc_only, -end, 1000, -q, 500, -load_balancing_algo, mixed, -sack_threshold, 4000, -paths, 128]` |  | `{tail_us: 193.184, min_us: 169.237, new: 501760, rtx: 0, acks: 501760, nacks: 0}` |
| 9 | `mixed` | `Large permutation, mixed, 4SACK/packet (1024 nodes)` | `[-sender_cc_only, -end, 1000, -load_balancing_algo, mixed, -paths, 128]` | `mixed` | `{tail_us: 200.507, min_us: 167.619, new: 501760, rtx: 0, acks: 170700, nacks: 0}` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u19-reps-calibration.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p3u19.py`](../../scripts/gate_units/p3u19.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261216T172615Z-fee828e` |
| commit | `fee828e` |
| 시작 (UTC) | 2026-12-16T17:26:15+00:00 |
| 걸린 시간 | 22분 19초 (1338.555 s) |
| seed | `[1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u19-reps-calibration/20261216T172615Z-fee828e/result.json`](../../results/p3u19-reps-calibration/20261216T172615Z-fee828e/result.json), [`run.log`](../../results/p3u19-reps-calibration/20261216T172615Z-fee828e/run.log) |

<!-- generated:end -->
