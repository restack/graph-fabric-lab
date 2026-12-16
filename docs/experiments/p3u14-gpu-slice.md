# p3u14-gpu-slice

- 논문 대상: RQ5는 고정 RNG에서 GPU 랙에 1:1을 보장할 때 필요한 전용 업링크 수와 나머지 랙의 r 변화를 잰다 [추론].
- 토폴로지와 라우팅: [random regular RNG](../topologies/rng-random-regular.md). GPU는 경로를 지정해 여덟 중계 경로로 균등하게 나눈다. 남은 링크에 [Spraypoint](../routing/spraypoint.md)를 다시 구성한다.
- 트래픽: GPU 랙은 송수신 각각 최대 8인 모든 수요 행렬을 대상으로 한다. 나머지 랙은 랙당 8을 주고받는 순열 세 개를 예약 전후에 똑같이 쓴다.
- 솔버: 배경 순열만 HiGHS IPM으로 한 번에 하나씩 푼다. 한 건당 1시간 한도다.
- 보고와 노트: [P3-U14](../../phase3/notes/u14.md).

게이트는 물리 링크 중복과 랙별 포트, 잔여 경로, 순열 및 균등 분할을 재구성하고 LP 경계와 분할 재생값을 대조한다. 저장한 모든 LP를 새로 풀어 대조하려면 `uv run python scripts/gate_units/p3u14.py`를 실행한다.

**GPU 랙의 1:1 보장.** 그래프 다섯 개 모두에서 중계점을 GPU 랙 밖에 두면(outside) 4·8·12·16·20개, 안에 두면(inside) 4·8·12·16개에서 증명했다. inside로 20개를 연결하려면 중계 랙에 26포트가 필요해 24포트 한도를 넘는다 [측정, 추론].

**나머지 랙의 혼잡도.** 그래프마다 순열 세 개가 모두 r ≤ 1 + 10⁻⁴이면 통과다. GPU 랙 4·8·12개에서는 두 방식 모두 순열 15개를 통과했고 예약 전 대비 r_split 짝비 평균은 1.03–1.14였다. 13–15개는 시험하지 않았다. 16개에서는 outside 0/5, inside 1/5 그래프가 통과했다. outside의 하한 r ≥ 8/(24 − m)은 16개에서 1이고 20개에서 2다. 16개에서 관측한 초과는 시험한 Spraypoint 경로와 순열에 한정된다. 비용 표와 한계는 [P3-U14 4–7절](../../phase3/notes/u14.md)에 있다 [측정, 추론].

**GPU 랙 16개의 후속 검증.** [P3-U18](p3u18-unrestricted-flow.md)은 같은 표본에서 경로 제약을 풀어 outside 15건과 inside 10건의 과부하가 모두 사라짐을 확인했다. outside의 최적 부하는 [사후 구성](p3u18-relay-exact.md)에서 정확히 1이다. 위의 Spraypoint 판정은 유지한다 [측정, 추론].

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

| 항목 | 값 |
| --- | --- |
| 실행 | `20261216T004522Z-5cf7f75` |
| commit | `5cf7f75` |
| 시작 (UTC) | 2026-12-16T00:45:22+00:00 |
| 걸린 시간 | 1분 21초 (81.319 s) |
| seed | `[1, 2, 3, 4, 5]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u14-gpu-slice/20261216T004522Z-5cf7f75/result.json`](../../results/p3u14-gpu-slice/20261216T004522Z-5cf7f75/result.json), [`run.log`](../../results/p3u14-gpu-slice/20261216T004522Z-5cf7f75/run.log) |

<!-- generated:end -->
