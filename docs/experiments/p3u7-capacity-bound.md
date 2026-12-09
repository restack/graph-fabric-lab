# p3u7-capacity-bound

- 논문 대상: 5절의 스위치 수 하한(리뷰 5절)과 1:1 판정(리뷰 M1). 어떤 라우팅으로도 넘을 수 없는 링크 수 하한을 P3-U1의 모든 답에서 확인한다
- 토폴로지와 라우팅: P3-U1 답의 [random regular](../topologies/rng-random-regular.md) 그래프(`aifabric.regular`, 그래프 seed 1–3). 라우팅과 무관한 하한이라 LP를 풀지 않는다
- 트래픽: NIC 수가 같은 스위치끼리의 스위치 순열. 이웃이 아닌 짝만 고른 순열(배정 문제로 존재를 확인)과, 링크 수 하한을 가장 크게 만드는 순열(counting adversary, 배정 문제로 정확히 최대화)
- 솔버: `scipy.optimize.linear_sum_assignment`, 하한의 r는 이분법
- 게이트: [`scripts/gate_units/p3u7.py`](../../scripts/gate_units/p3u7.py)의 C3. 사전 등록: `.audit/p3u7.tsv`
- 보고와 노트: [P3-U7 노트](../../phase3/notes/u7.md)

스위치 i가 짝 σ(i)로 NIC 용량 c_i를 보낼 때, 한 단위는 직결 링크(한 단위만)로 링크 1개, 공통 이웃 v를 거치면(v마다 한 단위) 링크 2개, 그 밖에는 링크 3개 이상을 지난다. 그래서 1:1이려면 Σ f_i(c_i) ≤ Σ d_i이고, 모든 짝이 이웃이 아니면 Σ d_i ≥ 2G, 곧 n ≥ 3G/P다. 실험은 P3-U1 답 30개(AI 24개, Figure 14 6개)마다 이웃이 아닌 순열이 있는지, n ≥ 3G/P와 nd ≥ 2G가 맞는지, counting adversary가 강제하는 r가 얼마인지 잰다. 3계층 rail 크기 셋에서는 n을 4G/P까지 올리며 이 하한이 1 이하가 되는 가장 작은 n을 찾는다(GPU 4,096개 스캔은 사전 등록, GPU 16K 두 스캔은 등록 뒤에 더했다).

<!-- generated:start -->

## 설정

`experiments/p3u7-capacity-bound.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u7-capacity-bound` |
| `kind` | `capacity_bound` |
| `seeds` | `[1, 2, 3]` |
| `searches` | `[results/p3u1-ai-search/20261208T043159Z-55b1f9e/result.json, results/p3u1-figure14-lp/20261208T060845Z-f34e3a2/result.json]` |
| `scans` | 아래 `scans` 표, 3행 |

`scans`:

| # | `gpus` | `ports` | `placement` | `n` |
| --- | --- | --- | --- | --- |
| 0 | `4096` | `64` | `rail` | `[232, 256]` |
| 1 | `16384` | `64` | `rail` | `[1016, 1024]` |
| 2 | `16384` | `128` | `rail` | `[464, 512]` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u7-capacity-bound.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p3u7.py`](../../scripts/gate_units/p3u7.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261209T025604Z-70cabb0` |
| commit | `70cabb0` |
| 시작 (UTC) | 2026-12-09T02:56:04+00:00 |
| 걸린 시간 | 21초 (20.581 s) |
| seed | `[1, 2, 3]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u7-capacity-bound/20261209T025604Z-70cabb0/result.json`](../../results/p3u7-capacity-bound/20261209T025604Z-70cabb0/result.json), [`run.log`](../../results/p3u7-capacity-bound/20261209T025604Z-70cabb0/run.log) |

<!-- generated:end -->
