# RNG: configuration model 그래프

노드마다 반쪽 간선 d개를 두고 무작위로 짝지은 뒤, 자기 루프는 버리고 중복 간선은 하나로 합친 그래프다. 평균 차수가 d보다 조금 낮다. Phase 1에서 Figure 7 p = 16의 차이를 설명하는 후보로 넣었고, 비교용으로만 쓴다.

- 코드: [`src/rnglab/topology.py`](../../src/rnglab/topology.py)의 `configuration_model`, 이름표는 [`src/rnglab/graphs.py`](../../src/rnglab/graphs.py)
- 라우팅: [Spraypoint](../routing/spraypoint.md)
- 기본 그래프: [random regular](rng-random-regular.md). 평균 차수가 같은 물리 구성: [ShuffleBox](rng-shufflebox.md). 목록은 [README](README.md)
- 코드 동작을 설명하는 문장의 근거는 위에 링크한 소스 파일이다. 논문, 측정, 추론에는 태그를 단다.

![반쪽 간선 짝짓기에서 자기 루프와 중복 간선이 빠져 차수가 d 아래로 내려가는 과정](figures/rng-configuration-model.svg)

## 구조

- 논문은 라우터 그래프를 n 노드, 차수 d의 configuration model로 모델링한다. 노드마다 반쪽 간선 d개를 두고, 모든 반쪽 간선의 균등 무작위 순열에서 첫째와 둘째, 셋째와 넷째를 짝지어 간선을 만든다 [논문 부록 D, p.19].
- 짝짓기는 자기 루프와 중복 간선을 만든다. d = 64에서는 단순 그래프가 나올 때까지 다시 뽑는 방법이 끝나지 않는다. 그래서 이 생성기는 루프를 버리고 중복을 합친다 [추론, `src/rnglab/topology.py` docstring].
- 논문이 시뮬레이션에서 중복 간선을 합쳤는지는 알 수 없다 [미확인].
- 결과는 단순 그래프다. 모든 arc의 `arc_capacity`가 1이고, 노드마다 차수가 d 이하다. 모든 노드가 endpoint이고 `capacity`는 `from_edges` 기본값인 그 노드의 링크 수다. 차수가 58인 ToR은 수요도 58을 보낸다.

## 코드가 만드는 법

| 항목 | 값 |
|---|---|
| 함수 | `topology.configuration_model(n, d, seed)`, 또는 `graphs.make("configuration_model", n, d, seed)` |
| 내부 | `nx.Graph(nx.configuration_model([d] * n, seed=seed))`가 중복을 합치고, `remove_edges_from(nx.selfloop_edges(...))`가 루프를 지운다 |
| 인자 | n, d, seed. 기본값이 없다 |
| 실험 설정 | 케이스에 `graph: configuration_model` |
| `meta` | `{"generator": "networkx.configuration_model, loops dropped, multi-edges merged", "n", "d", "seed"}` |

## 차수 분포

![n = 1000, d = 64에서 configuration model과 ShuffleBox 두 배선의 차수 분포](figures/degree-histogram.svg)

`uv run python scripts/topology_degree_figure.py`가 생성기를 직접 불러 이 그림을 다시 그린다. seed 1–3의 ToR 3000개를 합친 값이다 [측정, `scripts/topology_degree_figure.py`].

| 생성기 (n = 1000, d = 64) | 평균 차수 | 최소 | 최대 |
|---|---|---|---|
| random regular | 64 | 64 | 64 |
| configuration model | 61.99 | 55 | 64 |
| ShuffleBox `xor` | 61.97 | 56 | 64 |
| ShuffleBox `transpose` | 61.17 | 54 | 64 |

configuration model과 ShuffleBox `xor`는 평균 차수가 0.02 안에서 같고 분포 모양도 겹친다. Figure 7로는 둘을 가를 수 없다 [측정, 추론, `phase1/notes/u7.md` 5.3절].

## 실험에 쓰인 설계

모두 random regular와 같은 n, d, seed에서 나란히 돌렸다.

| 케이스 | n | d | 라우팅 | 쓰인 곳 |
|---|---|---|---|---|
| L-p2-cm, L-p16-cm | 1000 | 64 | Spraypoint p = 2, 16, h = 2 | U2 Figure 7 (`experiments/u2-path-length.yaml`) |
| L-cm | 1000 | 64 | Spraypoint p = 4, 16, 21, 32, h = 1, 2, 4. 8-, 64-shortest | U3 min cut과 F.3, k-shortest 동률 실험 (`experiments/u3-min-cut.yaml`, `u3-k-ties.yaml`) |
| L-cm | 1000 | 64 | Spraypoint p = 4, h = 2 | U4 LP (`experiments/u4-oversub-l.yaml`) |
| S2-cm | 256 | 16 | Spraypoint p = 4, h = 2 | U4 LP, 게이트 아님 (`experiments/u4-oversub-s2.yaml`) |

## 측정한 차이

| 지표 | configuration model | random regular | 논문 |
|---|---|---|---|
| Figure 7 p = 16 CDF(3) | 0.9256 [0.9252, 0.9260] | 0.9380 | 0.925 (픽셀 판독) |
| Figure 7 p = 16 WP1 | 862.6 | 873.1 | |
| Figure 12 Spraypoint min cut 중앙값 | 57 | 59 | 58.6 |
| F.3 (p = 0, h = 1) 중앙값 / 64 | 0.578 (기준 0.58, FAIL) | 0.594 | 0.63 |

[측정, `phase1/notes/u7.md` 5.3절, `phase1/notes/u3.md` 3절, `phase1/README.md` 재현 표]

- CDF(3)은 (|WP0| + |WP1|)/(n − 1)과 0.001 안에서 같다. WP1은 WP0 노드가 아직 표시되지 않은 이웃 중에서 고른 노드라, 서로 다른 이웃 수가 CDF(3)을 정한다 [추론, `phase1/notes/u7.md` 5.3절].
- F.3 한 칸의 FAIL은 분모 때문이다. 중앙값 37을 64로 나누면 0.578이고 평균 차수 61.99로 나누면 0.597이다. 분모는 측정 전에 64로 정했으므로 FAIL로 남겼다 [측정, `phase1/notes/u3.md` 3절].
- LP는 random regular보다 약 0.017 높다 [측정, `phase1/README.md` "남은 차이"].

## 알려진 주의점

- **평균 차수가 d가 아니다.** n = 1000, d = 64에서 약 62다. 그래프 크기에 기대는 지표(레벨 크기, 경로 길이, min cut)를 d로 정규화하면 random regular보다 1–2 경로 낮게 나온다.
- **ToR 용량도 d가 아니다.** `capacity`가 그 노드의 차수라서, 차수가 낮은 ToR은 수요도 그만큼 적게 보낸다. random regular와 r를 비교할 때 수요 총량이 다르다는 점을 같이 봐야 한다 [추론].
- **Spraypoint의 ℓ 식은 평균 차수를 쓴다.** `spraypoint.build`가 d 대신 `topo.degree.mean()`을 넣는다(선택 S6). n = 1000에서는 ℓ = 1이라 결과가 같다 [추론].

## 지원하는 장애 단위

[random regular](rng-random-regular.md)와 같다. 랜덤 링크(`failures.physical_links`와 `failures.fail(links=...)`)와 ToR 노드(`failures.fail(nodes=...)`)다. 이 그래프로 장애 실험을 돌린 단위는 아직 없다.

## 관련 기록

- `phase1/PLAN.md` 1절(생성기 둘), `decisions.tsv` 2026-12-07 U2 행(configuration model을 비교용으로 둔 결정)
- `phase1/notes/u3.md`, `phase1/notes/u7.md` 5.3절, `phase1/README.md` "남은 차이"
