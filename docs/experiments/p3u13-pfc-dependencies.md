# p3u13-pfc-dependencies

- 논문 대상: H4 · Spraypoint의 버퍼 의존 순환과 PFC 정지
- 토폴로지와 라우팅: [random regular](../topologies/rng-random-regular.md), [rail-optimized fat-tree](../topologies/rail-fat-tree.md), [spraypoint](../routing/spraypoint.md), [shortest-path](../routing/shortest-path.md)
- 트래픽: P3-U4 sparse의 스위치 순열과 역방향 응답, GPU 쌍당 RoCE 연결 1개
- 솔버: NetworkX 강연결 성분 분석과 uet-htsim의 lossless input queue
- 보고와 노트: [P3-U13](../../phase3/notes/u13.md), [P3-U4 §5](../../phase3/notes/u4.md)

먼저 `JOBS=2 third_party/uet-htsim/build.sh`로 관측 기능이 있는 실행 파일을 빌드한다.
방향별 물리 링크를 정점으로 두고 허용 경로의 연속 링크가 순환을 만드는지 본다.
실제 1–2 ms 내내 멈춘 출력에 남은 바이트로 재개 임계값을 유지하는 순환은 따로 집계한다.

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

이 실험의 `result.json`을 읽는 게이트: 없음.

## 최근 실행

`results/`에 git이 무시하지 않는 실행 기록이 없다.

<!-- generated:end -->
