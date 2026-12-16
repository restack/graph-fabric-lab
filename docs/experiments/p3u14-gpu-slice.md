# p3u14-gpu-slice

- 논문 대상: RQ5는 고정 RNG에서 GPU 랙에 1:1을 보장할 때 필요한 전용 업링크 수와 나머지 랙의 r 변화를 잰다 [추론].
- 토폴로지와 라우팅: [random regular RNG](../topologies/rng-random-regular.md). GPU는 경로를 지정해 여덟 중계 경로로 균등하게 나눈다. 남은 링크에 [Spraypoint](../routing/spraypoint.md)를 다시 구성한다.
- 트래픽: GPU 랙은 송수신 각각 최대 8인 모든 수요 행렬을 대상으로 한다. 나머지 랙은 랙당 8을 주고받는 순열 세 개를 예약 전후에 똑같이 쓴다.
- 솔버: 배경 순열만 HiGHS IPM으로 한 번에 하나씩 푼다. 한 건당 1시간 한도다.
- 보고와 노트: [P3-U14](../../phase3/notes/u14.md).

게이트는 물리 링크 중복과 랙별 포트, 잔여 경로, 순열 및 균등 분할을 재구성하고 LP 경계와 분할 재생값을 대조한다. 저장한 모든 LP를 새로 풀어 대조하려면 `uv run python scripts/gate_units/p3u14.py`를 실행한다.

<!-- generated:start -->

## 설정

`experiments/p3u14-gpu-slice.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u14-gpu-slice` |
| `kind` | `gpu_slice` |
| `seeds` | `[1, 2, 3, 4, 5]` |
| `fabric.n` | `128` |
| `fabric.d` | `24` |
| `fabric.nics` | `8` |
| `fabric.p` | `4` |
| `fabric.h` | `2` |
| `gpu_racks` | `[4, 8, 12, 16, 20]` |
| `policies` | `[full, outside, inside]` |
| `transit_ports` | `8` |
| `attempts` | `8` |
| `permutations` | `[1, 2, 3]` |
| `lp.solver` | `ipm` |
| `lp.tolerance` | `1e-07` |
| `lp.threads` | `1` |
| `lp.time_limit` | `3600` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u14-gpu-slice.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p3u14.py`](../../scripts/gate_units/p3u14.py).

## 최근 실행

`results/`에 git이 무시하지 않는 실행 기록이 없다.

<!-- generated:end -->
