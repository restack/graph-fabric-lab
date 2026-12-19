# p3u20-shared-links

- 논문 대상: 두 홉 경로가 같은 방향 링크를 공유할 때 생기는 제약을 이용해 라우팅과 무관한 부하 하한을 구한다.
- 토폴로지와 라우팅: [ShuffleBox](../topologies/rng-shufflebox.md). 입력 대조에만 [Spraypoint](../routing/spraypoint.md) 해시를 사용한다.
- 트래픽: C와 D에서 실제로 푼 순열 전부와 D의 두 설계에서 같은 NIC 수를 유지하며 목적지를 재배정한 순열이다.
- 솔버: 방향 링크의 정수 길이를 구할 때 SciPy 최대 유량을 사용한다. 재배정은 최소 비용 할당으로 푼다.
- 보고와 노트: [P3-U20 §6](../../phase3/notes/u20.md)

각 방향의 링크 길이를 2 이상으로 둔다. 모든 직결 경로와 두 홉 경로의 길이가 6 이상이면, 그보다 긴 모든 경로도 길이가 6 이상이다. 수요 합계의 6배를 길이로 가중한 방향별 용량 합계로 나누면 어떤 경로 선택에도 적용되는 부하 하한이 된다. 하한이 1.0001을 넘는 경우만 실패로 증명한다.

이 실험은 기존 결과를 본 뒤 추가했다. 원래 판정과 추가 공격의 결과를 구분한다.

<!-- generated:start -->

## 설정

`experiments/p3u20-shared-links.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u20-shared-links` |
| `kind` | `shared_links` |
| `seeds` | `[1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18]` |
| `inputs` | 아래 `inputs` 표, 2행 |
| `stress.stream` | `91` |
| `stress.weights` | `[1, 2]` |
| `stress.rounds` | `12` |

`inputs`:

| # | `label` | `experiment` | `run` | `sha256` |
| --- | --- | --- | --- | --- |
| 0 | `C` | `p3u20-physical-crossover` | `20261219T030442Z-0ba332b` | `2922621be388a32ad37f78b854faace3463a72161fe268f35ea2efee515f6527` |
| 1 | `D` | `p3u20-expanded-sample` | `20261219T032818Z-413d5fe` | `a012f87aed992f26a49995db85a1a1265a0a8f28fb282f25384c7094c6c467f0` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u20-shared-links.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p3u20.py`](../../scripts/gate_units/p3u20.py).

## 최근 실행

`results/`에 git이 무시하지 않는 실행 기록이 없다.

<!-- generated:end -->
