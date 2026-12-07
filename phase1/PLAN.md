# Phase 1 계획: 재현

- 작성일: 2026-12-07
- 근거: `docs/research-brief.md` 4절 Phase 1, `phase0/README.md`의 결정 D1·D6, `phase0/paper-unknowns.md`, `phase0/ext-spraypoint-flow-bypass.md`
- 목표: 그래프 생성, Spraypoint, oversubscription을 공개 설명만으로 다시 만들고 Figure 7, 11, 12, 13, 14를 재현한다.

## 1. 데이터 구조

모든 분석은 두 개의 불변 구조 위에서 돈다. 라우팅 종류(Spraypoint, ECMP 최단 경로, fat-tree up-down)는 같은 `Routing` 모양으로 표현한다. 그래서 경로 길이, min cut, LP, ECMP 부하 코드는 라우팅 종류로 분기하지 않는다.

```python
@dataclass(frozen=True)
class Topology:
    n: int                      # 스위치 수. RNG는 전부 ToR, fat-tree는 ToR + 상위 계층
    indptr: np.ndarray          # int32[n+1], CSR
    nbr: np.ndarray             # int32[A]. arc a = (u, nbr[a]), u는 indptr로 찾는다. A = 2 * 간선 수
    rev: np.ndarray             # int32[A]. 반대 방향 arc 번호
    endpoint: np.ndarray        # bool[n]. 트래픽을 내고 받는 노드(ToR)
    capacity: np.ndarray        # float64[n]. endpoint의 최대 송신 속도, arc 용량 1 기준. RNG ToR은 d
    meta: dict                  # 생성기 이름, 인자, seed

@dataclass(frozen=True)
class Routing:
    level: np.ndarray           # int8[n_dst, n]. 목적지별 노드 등급. Spraypoint는 WP0..WPℓ, IR, OR, DEST
    next_hop: np.ndarray        # int32[n_dst, n, k], -1로 채움. 목적지 t로 가는 중계 next hop 집합
    first_hop: Literal["all_neighbors", "next_hop"]  # 출발지 규칙. Spraypoint는 all_neighbors
    dst_index: np.ndarray       # int32[n]. 노드 -> 목적지 행 번호, endpoint가 아니면 -1
    meta: dict                  # 라우팅 이름, S1-S6 플래그, seed
```

- 목적지 t의 포인팅 그래프 `next_hop[t]`는 DAG여야 한다. 검증기가 매번 확인한다.
- k-shortest-paths는 목적지별 DAG가 아니라 쌍별 경로 집합이라 `Routing`에 넣지 않는다. Figure 12와 테이블 크기 계산에서만 쓰는 별도 함수로 둔다.
- Spraypoint 설정은 `SpraypointConfig(p, h, s2, s3_fallback, s3b_bfs_domain, parent_order, seed)` 하나로 받는다. 플래그 기본값은 D6을 따른다. S2와 S3은 두 해석, S3b는 `all_nodes`(외부 구현)와 `outer_ring_only`, 부모 순서는 `random`(기본)과 `sorted`(외부 구현)다.

U0–U2에서 고정한 세부(2026-12-07). 위 두 구조의 필드는 그대로다.

- `Routing`은 `src/rnglab/routing.py`에 둔다. Spraypoint, ECMP, fat-tree 생성기가 모두 import해야 해서 `spraypoint.py`에 둘 수 없다. `Routing.destinations`는 행 번호 순서의 목적지 노드다.
- 두 구조의 배열은 읽기 전용이다. 바꾼 사본은 `dataclasses.replace`로 만든다.
- `Topology`는 `from_edges(n, edges, endpoint=, capacity=, meta=)`로 만든다. 자기 루프와 중복 간선은 거부한다. `degree`, `arc_src`, `neighbors(u)`를 함께 쓴다. 이웃은 노드 번호 순으로 정렬돼 있다.
- 생성기는 둘이다. 기본은 `random_regular(n, d, seed)`(networkx, 단순 d-정규)다. `configuration_model(n, d, seed)`는 configuration model 짝짓기에서 자기 루프를 빼고 중복 간선을 합친 그래프로, 평균 차수가 d보다 조금 낮다(n=1000, d=64에서 약 62). Figure 7 p=16의 차이를 설명하는 후보라 비교용으로만 둔다(`decisions.tsv` 2026-12-07 U2 행).
- Spraypoint 레벨 코드: WP_l은 l(0 이상), `DEST = -1`, `IR = -2`, `OR = -3`(`rnglab.spraypoint`). `next_hop`의 k는 h다.
- `SpraypointConfig(p=, h=, seed=, s2=, s3_fallback=, s3b_bfs_domain=, parent_order=)`는 키워드 전용이다. 값은 `s2 ∈ {"wp_last"(§5 규칙 3, 기본), "any_waypoint"(Definition F.1)}`, `s3_fallback ∈ {True(기본), False}`, `s3b_bfs_domain ∈ {"all_nodes"(기본), "outer_ring_only"}`, `parent_order ∈ {"random"(기본), "sorted"}`다. 그래프 seed와 해시 키는 같은 seed를 쓴다.
- S3의 두 해석은 "IR 이웃, 없으면 IR까지 BFS 최단 경로"(`s3_fallback=True`, §5 규칙 4)와 "IR 이웃만"(`False`, Definition F.1을 글자대로)이다. IR 이웃이 있는 OR 노드에서는 BFS 최단 경로 이웃이 곧 IR 이웃이라, "(a) 뒤 (b)"와 "(b)"는 같은 테이블을 만든다. `False`에서 IR 이웃이 없는 OR 노드는 next hop이 없고 검증기가 `no_next_hop`으로 잡는다.
- 경로 길이 가중치(`rnglab.paths.WEIGHTING`): 순서쌍 (s, t), s ≠ t마다 1. 쌍 안에서 첫 홉은 s의 이웃에 균등, 이후 홉은 next hop에 균등. 정규 그래프에서는 논문 부록 E.2의 "목적지마다 출발지 × 스프레이 이웃" 모집단과 같다.

## 2. 모듈

| 파일 | 내용 |
|---|---|
| `src/rnglab/topology.py` | `Topology`, random regular 생성기(networkx), 스펙트럴 갭, 지름, 평균 거리 |
| `src/rnglab/shufflebox.py` | ShuffleBox 제약 quasi-random 생성기(방, 패널, r-port/c-port, ShuffleBack) |
| `src/rnglab/routing.py` | `Routing`. 모든 라우팅 생성기가 같이 쓴다 |
| `src/rnglab/spraypoint.py` | `SpraypointConfig`, 목적지별 레벨 분할과 `Routing` 생성 |
| `src/rnglab/fattree.py` | fat-tree `Topology`와 up-down 최단 경로 `Routing`, 스위치 수 계산 |
| `src/rnglab/verify.py` | `Routing` 규칙 검증(DAG, 레벨 순서, WP0→t) |
| `src/rnglab/paths.py` | 경로 길이 분포, 쌍별 min cut, k-shortest-paths, 포워딩 엔트리 수 |
| `src/rnglab/traffic.py` | permutation, clique(f), hubs(f), matchings(f) 수요 행렬 |
| `src/rnglab/oversub.py` | LP(해석 B, HiGHS), ECMP 균등 분할 부하(해석 C) |
| `src/rnglab/model.py` | §7 닫힌 형태 모델(§7.3의 μ5), §7.4 설계 절차 |
| `src/rnglab/cli.py` | `rnglab run <config.yaml>`. 결과는 `results/<실험>/<run>/`에 config, seed, git commit, 로그, `result.json`으로 남긴다 |
| `src/rnglab/experiments/<kind>.py` | 실험 종류 하나에 모듈 하나. `run(config, log) -> dict`. config의 `kind`가 모듈 이름이라 단위마다 공유 등록표 없이 파일만 더한다 |
| `experiments/*.yaml` | 실험별 설정. 그림 하나에 파일 하나 |
| `scripts/read_figure7.py` | Figure 7의 RNG p=16 곡선을 PDF 픽셀에서 다시 읽는다(`uv run --with pillow`) |
| `scripts/gates.py` | 4절 통과 기준을 PASS/FAIL로 출력한다. U1 이후는 `results/`의 가장 최근 `result.json`을 읽는다 |
| `tests/` | 동작 테스트. 입력은 작은 그래프, 기대값은 손으로 셀 수 있거나 논문에서 온 값 |

## 3. 규모

| 이름 | n | d | 용도 |
|---|---|---|---|
| XS | 64 | 8 | 단위 테스트 |
| S | 128 | 16 | 전체 sweep |
| S2 | 256 | 16 | 외부 구현 수치와 교차 확인 |
| M | 512 | 32 | 경향 확인, 모델 유효 구간 안 |
| L | 1000 | 64 | 논문 설정 |

## 4. 단위와 통과 기준

각 단위는 커밋 하나 이상으로 끝나고, 통과 기준을 스크립트로 다시 돌릴 수 있어야 한다. 기준을 못 넘으면 다음 단위로 가지 않고 원인을 적는다.

| 단위 | 만드는 것 | 통과 기준 |
|---|---|---|
| U0 | uv 프로젝트, 패키지 골격, CLI, pytest | `uv run pytest` 통과, 빈 실험 하나가 `results/`에 config·seed·commit·로그를 남긴다 |
| U1 | `topology.py` | 모든 seed에서 단순, d-정규, 연결. L에서 그래프 거리 1/2/3홉 비율이 외부 구현의 6.4/92.3/1.2%와 ±1%p |
| U2 | `spraypoint.py`, `verify.py`, 경로 길이 | 검증기 통과. L(p=4, h=2)에서 레벨 크기가 64/256/679/0 근처, 경로 길이 1/2/3/4홉이 0.1/6.3/25.6/68.0%와 ±1%p. Figure 7(p 두 값)의 목표값(`paper-unknowns.md` 10절)과 비교표 |
| U3 | min cut, k-shortest, 엔트리 수 | D1: F.3 각 칸에서 재현 중앙값 ≥ 표 값 − 0.05. L의 (p=4, h=2) 중앙값이 Figure 12의 약 0.92·d(외부 구현 59/58)와 ±2. 논문의 k-shortest 엔트리 수 약 320K(n=10K, k=8)를 같은 계산법으로 재현 |
| U4 | `traffic.py`, `oversub.py` | S2에서 LP 최악값이 외부 구현의 [3.32, 3.48] 근처, ECMP가 약 9.9. L 기본점에서 matching 10개 최악값이 [3.12, 3.30] 또는 논문 3.25 근처. ECMP 부하를 인접 쌍과 비인접 쌍으로 나눠 보고. LP 한 건 시간 기록, 1시간을 넘으면 멈추고 보고 |
| U5 | `model.py`, Figure 11·14 | 기본값에서 모델 3.27. Figure 11 d, p, h 패널 모델 곡선 ±0.03. Figure 14 막대 30개 ±0.5%p. Figure 11 시뮬레이션 곡선은 M·L에서 LP로 |
| U6 | `fattree.py`, Figure 13 | 축소 규모에서 방향 재현. clique·hubs는 f<0.1에서, matching은 f<0.4에서 fat-tree 우세이고 높은 f에서 RNG 우세 |
| U7 | `shufflebox.py` | 생성된 그래프가 ShuffleBox 제약(포트 수, 커넥터 7개 한도)을 지킨다. random regular와 스펙트럴 갭, 지름, 경로 길이, min cut 분포 비교표 |

## 5. 작업 순서와 병렬화

- **막는 단계**: U0 → U1 → U2. 모든 분석이 `Topology`와 `Routing`에 의존하므로 한 작업자가 순서대로 만든다.
- **독립 작업**: U2 뒤에는 U3, U4, U5, U7이 서로 다른 파일을 쓴다. 각각 별도 worktree에서 병렬로 돌릴 수 있다.
- **공유 상태**: `Topology`와 `Routing`의 정의는 U2에서 고정한다. 이후 단위는 이 정의를 읽기만 한다. 바꿔야 하면 그 단위를 멈추고 따로 커밋한다.
- **최소 분해**: U0–U2는 작업자 한 명이 맡는다. 데이터 구조를 정하는 단계라 나누면 경계가 흔들린다. U6은 U4의 LP를 쓰므로 U4 뒤에 둔다.

## 6. 범위 밖

- 장애와 증설(Phase 2). U7의 ShuffleBox 생성기만 Phase 2를 위해 여기서 만든다.
- 패킷 수준 시뮬레이션(Phase 3).
- 외부 구현 코드 복사. LICENSE가 없으므로 인용만 한다.
