# p3u13-pfc-later

- 논문 대상: H4 · 첫 관측 이후 RNG의 2–3 ms 순환 검사 (사후 분석)
- 토폴로지와 라우팅: [random regular](../topologies/rng-random-regular.md), [Spraypoint](../routing/spraypoint.md), [rail fat tree](../topologies/rail-fat-tree.md), [shortest path](../routing/shortest-path.md)
- 트래픽: [등록 실험](p3u13-pfc-dependencies.md)의 RNG 순열, 시드 1·2·3
- 솔버: NetworkX와 uet-htsim. 먼저 `JOBS=2 third_party/uet-htsim/build.sh`를 실행한다.
- 보고와 노트: [P3-U13](../../phase3/notes/u13.md)

등록 실험의 RNG에서 저속 쌍이 있어도 순환 증거가 없던 두 시드가 있었다. 같은 입력으로 처음부터 3 ms까지 다시 실행하고 마지막 1 ms에 같은 검사를 적용한다. 대조군과 등록 판정은 원래 실험에만 둔다.

<!-- generated:start -->

## 설정

`experiments/p3u13-pfc-later.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u13-pfc-later` |
| `kind` | `pfc_dependencies` |
| `seeds` | `[1, 2, 3]` |
| `design.gpus` | `1024` |
| `design.ports` | `32` |
| `design.nics` | `8` |
| `design.p` | `4` |
| `design.h` | `2` |
| `fabrics` | `[rng]` |
| `workload.kind` | `permutation` |
| `workload.end_us` | `3000` |
| `workload.window_us` | `[2000, 3000]` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u13-pfc-later.yaml
```

이 실험의 `result.json`을 읽는 게이트: 없음.

## 최근 실행

`results/`에 git이 무시하지 않는 실행 기록이 없다.

<!-- generated:end -->
