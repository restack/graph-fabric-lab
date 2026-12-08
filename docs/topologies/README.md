# 토폴로지와 라우팅

graph-fabric-lab의 시뮬레이션이 쓰는 네트워크 토폴로지와 그 위의 라우팅을 한 페이지씩 정리한다. 실험 페이지와 phase 보고서는 여기 페이지를 링크한다.

모든 생성기는 같은 `Topology`(CSR arc, `arc_capacity`, `endpoint`, `capacity`)를 만들고, 두 라우팅 빌더는 같은 `Routing`(`level`, `next_hop`, `first_hop`, `dst_index`)을 만든다. 그래서 경로 길이, min cut, LP, ECMP 코드는 토폴로지나 라우팅 종류로 갈라지지 않는다. 장애는 `failures.fail`이 `Topology`를 받아 줄어든 `Topology`를 돌려주는 함수이고, 라우팅은 그 결과에 다시 만든다.

![생성기 네 개, Topology, failures.fail, 라우팅 빌더 두 개, Routing으로 이어지는 흐름](figures/overview.svg)

## 토폴로지

| 페이지 | 한 줄 | 코드 | 실험에 쓰인 설계 | 쓰인 곳 |
|---|---|---|---|---|
| [random regular](rng-random-regular.md) | ToR마다 무작위 ToR d개와 링크 하나씩인 단순 d-정규 그래프. 기본 RNG 그래프. Phase 3 1:1 AI 설계도 여기 | `topology.random_regular`, `aifabric.rng` | n = 1000, d = 64(L); n = 960, d = 64, P = 128; n = 192, d = 16, P = 32; n = 256, d = 16(S2); 축소 A, B, C(n = 288, 288, 384) | U1–U8, U6b, P2-U0, P3-U0 |
| [configuration model](rng-configuration-model.md) | 반쪽 간선 짝짓기에서 루프를 버리고 중복을 합친 그래프. 평균 차수 약 62 | `topology.configuration_model` | n = 1000, d = 64; n = 256, d = 16 | U2, U3, U4 비교 |
| [ShuffleBox](rng-shufflebox.md) | 논문 §6의 방, 패널, ShuffleBox, 트렁크를 짓고 광섬유 경로를 따라간 그래프 | `shufflebox.generate`, `expansion.py` | n = 1000, d = 64, 방 10 × 100, 박스 500; n = 960, d = 64, 방 10 × 96, 박스 480, `keep_parallel`; n = 256, d = 16, 방 4; 증설 방 1–5 × 100 | U7, P2-U2, P2-U3 |
| [fat tree](fat-tree.md) | 3계층 fat tree, 3:1은 agg–spine 사이, pod 안 ToR–agg 병렬 링크 | `fattree.topology`, `fattree.pod_cut_bound` | 32포트 pod 8 × 24(192 + 128 + 32); 128포트 pod 40 × 24(960 + 640 + 160, 링크 4개, spine–pod 3–4); 64포트 pod 16 × 24(축소 C) | U6, U6b, P2-U0, P2-U2 |
| [rail-optimized fat tree](rail-fat-tree.md) | GPU NIC i를 rail leaf i에 꽂는 non-blocking 2·3계층 트리. GPU–스위치 연결(`Attachment`)과 GPU→스위치 수요 집계도 여기 | `aifabric.rail_fat_tree`, `attachment` | GPU 1K, 4K, 16K × 64·128포트(24–1,280 스위치) | P3-U0 |

## 라우팅

| 페이지 | 한 줄 | 코드 | 쓰는 토폴로지 |
|---|---|---|---|
| [Spraypoint](../routing/spraypoint.md) | 출발지는 모든 이웃으로 스프레이하고, 그 뒤 목적지별 레벨 WP0..WPℓ, IR, OR을 따라 포인팅한다. p, h와 S1–S6 플래그 | `spraypoint.build` | random regular, configuration model, ShuffleBox |
| [ECMP 최단 경로](../routing/shortest-path.md) | t에 한 홉 가까운 이웃 전부가 next hop. fat tree에서는 up-down, 장애 뒤에는 valley 경로가 섞일 수 있다 | `shortest.build` | fat tree, rail-optimized fat tree, random regular(Figure 12 비교군) |

## 실험 설정별 토폴로지와 라우팅

`experiments/*.yaml`마다 쓰는 그래프와 라우팅이다. 설계 수치는 각 페이지의 "실험에 쓰인 설계" 표에 있다.

| 설정 | 토폴로지 | 라우팅 |
|---|---|---|
| `u1-topology` | random regular XS–L | 없음 |
| `u2-path-length` | random regular, configuration model | Spraypoint, 플래그 다섯 변형 |
| `u3-min-cut`, `u3-k-ties`, `u3-s2-crosscheck`, `u3-table-size` | random regular, configuration model | Spraypoint, k-shortest |
| `u4-oversub-l`, `u4-oversub-s2` | random regular, configuration model | Spraypoint |
| `u5-*` | 없음(닫힌 형태 모델, 스위치 수) | 없음 |
| `u6-figure13`, `u6-min-cut` | random regular n = 192; fat tree 32포트 pod 8 | Spraypoint p = 10; 최단 경로(up-down) |
| `u6b-matchings-paper` | random regular n = 960; fat tree는 `pod_cut_bound`만 | Spraypoint p = 13, 64 |
| `u7-shufflebox`, `u7-path-length` | ShuffleBox, random regular | Spraypoint |
| `u8-figure11-lp` | random regular | Spraypoint |
| `p2u0-fattree-paper` | fat tree 128포트 pod 40 × 24 | 최단 경로 |
| `p2u0-figure12-ecmp` | random regular L | 최단 경로 |
| `p2u0-reduced-design` | fat tree 축소 A, B, C; random regular n = 288, 288, 384 | 최단 경로; Spraypoint |
| `p2u2-correlated-failures`, `p2u2-smoke` | ShuffleBox `keep_parallel`; fat tree 128포트 | Spraypoint p = 13; 최단 경로, 장애 뒤 다시 만듦 |
| `p2u3-curves`, `p2u3-lp` | ShuffleBox 증설(`transpose` + `lane_pair`) | Spraypoint p = 4 |
| `p2u3-d16-probe` | random regular d = 16 | Spraypoint p = 4 |
| `p3u0-designs` | rail-optimized fat tree 6개; random regular n = 64–1024, d = 48–120 | 최단 경로; Spraypoint p = p_min, d |

## 그림과 도구

- 그림은 `figures/`와 `../routing/figures/`의 SVG다. 손으로 고칠 수 있게 인라인 `<style>`과 CSS 변수로 그렸고, 어두운 면이 기본, 밝은 면은 `prefers-color-scheme: light`다.
- `figures/degree-histogram.svg`만 실제 데이터에서 나온다. `uv run python scripts/topology_degree_figure.py`가 생성기를 불러 다시 그린다.
