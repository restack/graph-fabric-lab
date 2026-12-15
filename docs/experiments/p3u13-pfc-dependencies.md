# p3u13-pfc-dependencies

- 논문 대상: H4 · Spraypoint의 버퍼 의존 순환과 PFC 정지
- 토폴로지와 라우팅: [random regular](../topologies/rng-random-regular.md), [rail-optimized fat-tree](../topologies/rail-fat-tree.md), [spraypoint](../routing/spraypoint.md), [shortest-path](../routing/shortest-path.md)
- 트래픽: P3-U4 sparse의 스위치 순열과 역방향 응답, GPU 쌍당 RoCE 연결 1개
- 솔버: NetworkX 강연결 성분 분석과 uet-htsim의 lossless input queue
- 보고와 노트: [P3-U13](../../phase3/notes/u13.md), [P3-U4 §5](../../phase3/notes/u4.md)

먼저 `JOBS=2 third_party/uet-htsim/build.sh`로 관측 기능이 있는 실행 파일을 빌드한다.
방향별 물리 링크를 정점으로 두고 허용 경로의 연속 링크가 순환을 만드는지 본다.
실제 1–2 ms 내내 멈춘 출력에 남은 바이트로 재개 임계값을 유지하는 순환은 따로 집계한다.

시드 3개 모두 RNG의 방향별 링크 3,072개가 정적 순환에 속했다. 관측 구간 내내 서로의 재개를 막은 순환 채널은 7·0·0개였다. 대조군은 두 검사 모두 순환이 없었다. [2–3 ms 후속 관측](p3u13-pfc-later.md)은 별도 결과다.

<!-- generated:start -->

## 설정

`experiments/p3u13-pfc-dependencies.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u13-pfc-dependencies` |
| `kind` | `pfc_dependencies` |
| `seeds` | `[1, 2, 3]` |
| `design.gpus` | `1024` |
| `design.ports` | `32` |
| `design.nics` | `8` |
| `design.p` | `4` |
| `design.h` | `2` |
| `fabrics` | `[rng, fat_tree]` |
| `workload.kind` | `permutation` |
| `workload.end_us` | `2000` |
| `workload.window_us` | `[1000, 2000]` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u13-pfc-dependencies.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p3u13.py`](../../scripts/gate_units/p3u13.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261215T173729Z-65f9ec3` |
| commit | `65f9ec3` |
| 시작 (UTC) | 2026-12-15T17:37:29+00:00 |
| 걸린 시간 | 2분 13초 (133.053 s) |
| seed | `[1, 2, 3]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u13-pfc-dependencies/20261215T173729Z-65f9ec3/result.json`](../../results/p3u13-pfc-dependencies/20261215T173729Z-65f9ec3/result.json), [`run.log`](../../results/p3u13-pfc-dependencies/20261215T173729Z-65f9ec3/run.log) |

<!-- generated:end -->
