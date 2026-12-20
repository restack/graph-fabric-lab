# RNG: ShuffleBox 그래프

논문 §6을 바탕으로 물리 배선을 생성하고 광섬유 경로를 하나씩 따라가 라우터 그래프를 얻는다. ToR의 r-port 배정과 패널 사이 트렁크 연결에 난수를 쓴다. 방과 패널, 박스와 포트를 기록하므로 이 구성 요소를 공유하는 링크의 동시 장애와 증설 효과를 계산할 수 있다. 원문에서 정하지 않은 배선 규칙은 [U7의 구현 선택](../../phase1/notes/u7.md)에 정리했다 [논문 §6 p.6] [추론].

- 코드: [`src/rnglab/shufflebox.py`](../../src/rnglab/shufflebox.py)(`build_plant`, `trace`, `generate`, `lost_links`, `audit`), 증설은 [`src/rnglab/expansion.py`](../../src/rnglab/expansion.py)
- 라우팅: [Spraypoint](../routing/spraypoint.md)
- 같은 자리의 다른 생성기: [random regular](rng-random-regular.md), [configuration model](rng-configuration-model.md). 목록은 [README](README.md)
- 코드 동작을 설명하는 문장의 근거는 위에 링크한 소스 파일이다. 논문, 측정, 추론에는 태그를 단다.

## 구조

![ShuffleBox 하나의 r-port, c-port, 내부 배선과 ShuffleBack 쌍](figures/shufflebox-box.svg)

- ShuffleBox는 전원이 없는 수동 광학 장치다. r-port d_r개(FP f_r개씩)와 c-port d_c개(FP f_c개씩)가 있고 d_r·f_r = d_c·f_c다. 채택값은 d_r = 32, f_r = 4, d_c = 4, f_c = 32다 [논문 §6, Figure 4, p.5–6].
- 내부는 full bipartite다. r-port의 FP 4개는 서로 다른 c-port 4개로 가고, c-port의 FP 32개는 서로 다른 r-port 32개에서 온다 [논문 §6, p.6]. 코드는 r-port i의 lane j를 c-port j로 잇는다.
- 원문의 예에서 400G 패브릭 포트 하나는 100G 레인 네 개로 나뉜다. 레인 하나가 광섬유 쌍(FP) 하나에 대응한다 [논문 §4 p.3, §6 p.6]. 생성기는 라우터마다 FP를 `d`개, r-port를 `d/4`개 할당한다. 레인과 NIC의 상대 속도는 각 실험에서 정한다 [추론, [U7 §3 선택 4](../../phase1/notes/u7.md)].
- 방마다 shuffle panel이 하나 있다. 패널은 ShuffleBox의 줄이다. 라우터 uplink는 자기 방 패널의 무작위 r-port에 꽂는다 [논문 §6, p.6].
- 다른 방 패널의 c-port끼리 트렁크로 잇는다. 패널마다 약 (R − 1)·C·d_c/R개를 다른 패널에 잇고 나머지 c-port에는 ShuffleBack을 꽂는다 [논문 §6, p.6]. 편향 배선은 패널 쌍마다 α·(1/R)·C·d_c개를 잇고 기본은 α = 1이다 [논문 부록 B, p.18].
- ShuffleBack은 FP1–FP2, FP3–FP4처럼 짝을 잇는다 [논문 §6, p.6]. c-port ShuffleBack은 같은 박스의 두 r-port를 다리 놓고, r-port ShuffleBack은 다른 방에서 들어온 경로를 되돌려 보낸다 [논문 §6, Figure 6, p.6].
- 같은 §6의 "Resulting graphs" 문단은 "deterministic router-to-ShuffleBox connections"라고 써서 무작위 r-port 배정과 충돌한다. 생성기는 무작위 r-port를 따른다 [논문 §6, p.6–7] [추론].

![방 세 개의 패널, ToR uplink, 트렁크와 장애 단위](figures/shufflebox-plant.svg)

### 물리 포트와 LP 용량의 단위

![같은 400G NIC에 등속 링크 네 개를 묶는 경우와 400G 포트를 네 레인으로 나누는 경우](../../phase3/figures/p3u20-port-units.svg)

[P3-U20](../../phase3/notes/u20.md)은 NIC 속도를 400G로 두고 두 가지 배선 가정을 비교한다. 아래 표는 64포트 ToR에서 NIC가 최대 18개인 경우다. LP에서 한 단위는 광섬유 한 쌍으로 한 방향에 보낼 수 있는 양이다 [추론].

| 조건 | r-port 하나에 연결하는 포트 | ToR당 FP | ToR당 r-port | NIC 한 개의 LP 수요 |
|---|---|---:|---:|---:|
| [A의 44포트 대안](../experiments/p3u20-baseline.md) | 400G 포트 4개 | 44 | 11 | 1 |
| [H의 46포트 설계](../experiments/p3u20-breakout.md) | 400G 포트 1개를 4×100G로 분할 | 184 | 46 | 4 |

A–G에서는 등속 포트를 네 개씩 묶도록 제한했다. 46개 가운데 두 개가 남는 이유다. H에서는 46개를 모두 사용할 수 있다. 128포트 설계의 92개는 두 방식 모두 묶을 수 있지만, 92개의 400G 연결과 368개의 100G 연결은 이웃과 병렬 경로의 분포가 다르다. 이 비교로 실제 장비의 레인 분할 지원 범위나 사업자의 광학 사양을 확인할 수는 없다 [추론].

[P3-U21](../../phase3/notes/u21.md)은 H의 시드 1–3 배선을 그대로 패킷 시뮬레이터에 옮겼다. 아래 수는 한 레일에서 양방향을 한 번만 센 값이다. ‘명목’은 ToR 수 × ToR당 패브릭 레인 수 / 2다. 배선이 중간에 끊기거나 출발 ToR로 돌아오면 패브릭 링크로 쓰지 않는다. 같은 두 ToR 사이의 활성 레인은 각각 별도의 100G 큐를 쓴다 [측정].

| 전체 GPU | 명목 링크 수 | 활성 링크 수 (시드 1 / 2 / 3) | 서로 다른 ToR 쌍 수 (시드 1 / 2 / 3) |
|---:|---:|---:|---:|
| [20,480](../experiments/p3u21-packets-20480.md) | 13,524 | 13,435 / 13,437 / 13,437 | 7,640 / 7,698 / 7,623 |
| [81,920](../experiments/p3u21-packets-81920.md) | 53,544 | 53,376 / 53,348 / 53,356 | 30,377 / 30,122 / 30,243 |

예를 들어 첫 번째 배선에서 13,435개 링크를 7,640개 이웃 쌍으로 압축해도 LP의 쌍별 용량에는 각 쌍의 링크 수가 남는다. [패킷 실행](../routing/htsim.md)에서는 이 링크들을 다시 펼친다. 한 이웃 쌍에 링크가 3개면 그 방향으로 100G 큐 3개가 생긴다 [측정].

## 코드가 만드는 법

생성기는 물리 배선(`Plant`)과 논리 그래프를 나눈다. `build_plant`가 배선을 무작위로 만들고, `trace`가 FP 경로를 하나씩 따라가 `Topology`를 만든다. `generate`는 둘을 차례로 부르고, `graphs.make("shufflebox", n, d, seed, **kwargs)`가 `generate`를 부른다.

| 인자 | 기본값 | 뜻 |
|---|---|---|
| `n`, `d`, `seed` | 없음 | 라우터 수, 라우터당 uplink(FP) 수, 난수 seed. d는 f_r = 4의 배수여야 한다 |
| `rooms` | 10 | 방 수 R. 방 크기는 n/R이고 차이는 1 이하다 |
| `alpha` | 1.0 | 트렁크 배율. 0.5가 부록 B의 편향 배선이다 |
| `spare` | 0.0 | 패널의 여유 r-port 비율. 패널은 ceil(방의 uplink × (1 + spare) / 32)개 박스다 |
| `wiring` | `"xor"` | c-port 슬롯 순서. `"xor"` 또는 `"transpose"` |
| `max_connectors` | 7 | 이보다 긴 경로는 끈다 [논문 §6, p.6] |
| `keep_parallel` | False | 같은 두 라우터 사이 두 번째 경로부터를 링크로 둘지(True) 쉬게 할지(False) |

- **트렁크 수**: 패널 쌍 (a, b)마다 round(α·c_a·c_b / Σc)개다. c는 패널의 c-port 수다. 같은 크기 패널이면 α·C·d_c/R이다. 합이 패널의 c-port 수를 넘으면 오류를 낸다. 트렁크는 슬롯 s를 슬롯 s에 잇는다.
- **경로 추적**: 경로는 라우터 lane에서 시작해 r-port → c-port → (트렁크 → c-port) → r-port로 가고, 만나는 ShuffleBack마다 돌아 다른 라우터 lane에서 끝난다. c-port ShuffleBack은 슬롯 s를 s^1로, r-port ShuffleBack은 lane j를 j^1로 돌린다. 커넥터 수는 지나간 포트 수다.
- **경로 종류**(`FiberPaths.kind`): `LINK`(링크 하나), `PARALLEL`(같은 두 라우터의 두 번째 경로, 쉰다), `SELF_LOOP`(자기 라우터로 돌아옴, 쉰다), `TOO_LONG`(커넥터 초과, 쉰다). 경로 수는 n·d/2다. `keep_parallel=True`면 `PARALLEL`이 없어지고 모두 `LINK`가 되어 arc의 `arc_capacity`가 늘어난다.
- **용량**: `capacity`는 `from_edges` 기본값인 라우터의 링크 수다. P2-U2는 서버 포트 수 64로 바꿔 쓴다(`server_links: 64`).
- **`meta`**: `generator`, `n`, `d`, `seed`, `rooms`, `alpha`, `spare`, `wiring`, `d_r`, `f_r`, `d_c`, `f_c`에 더해 `plant`(Plant), `paths`(FiberPaths), `max_connectors`, `keep_parallel`.
- **검증**: `audit(topo)`가 plant와 추적 결과를 다시 센다. 위반 항목 10개(c-port full bipartite, 라우터당 r-port 수, 방 밖 r-port, 트렁크 대칭, 방 안 트렁크, 한도 초과 경로, lane마다 경로 하나, arc와 경로의 라우터, 링크 수, 차수 = d − 쉬는 lane)가 모두 0이어야 한다.

### 경로의 세 모양

![Figure 6의 세 경로 모양과 커넥터 수 3, 4, 7](figures/shufflebox-paths.svg)

논리 링크의 모양은 (a) 같은 박스의 c-port ShuffleBack, (b) 트렁크로 이어진 c-port, (c) 다른 방에서 ShuffleBack된 r-port 세 가지다 [논문 §6, Figure 6, p.6]. 커넥터를 지나간 포트 수로 세면 3, 4, 7이다. 라우터 쪽 커넥터까지 세면 (c)가 9가 되어 꺼지는데, 논문은 (c)를 유효한 연결로 보이므로 그 해석은 버렸다 [추론, `phase1/notes/u7.md` 3절 선택 7].

### c-port 슬롯 순서

Figure 4는 r-port마다 c-port 4개로 선을 그릴 뿐 슬롯 순서를 그리지 않는다 [논문 Figure 4, p.5]. 두 해석을 둔다.

- `xor`(기본): c-port j의 슬롯 2k와 2k+1이 j번째 비트만 다른 r-port 둘이다. c-port마다 ShuffleBack 짝이 겹치지 않는다.
- `transpose`: 모든 c-port에서 슬롯 s가 r-port s다. 한 박스에 ShuffleBack된 c-port가 둘이면 같은 두 라우터가 두 번 이어진다. 논문은 d_c = f_r로 정한 이유를 "r-port의 FP가 서로 다른 곳에 닿도록"이라고 쓴다. `transpose`는 이 의도를 어긴다 [논문 §6, p.6] [추론].

## 실험에 쓰인 설계

| 이름 | n | d | 방 × ToR | 패널 박스 | 방 쌍 트렁크 | 옵션 | 라우팅 | 쓰인 곳 |
|---|---|---|---|---|---|---|---|---|
| L | 1000 | 64 | 10 × 100 | 50 | 20 | `xor`, 여유 0 | Spraypoint p = 4, 16 | U7 비교 (`experiments/u7-shufflebox.yaml`) |
| L-transpose | 1000 | 64 | 10 × 100 | 50 | 20 | `transpose` | p = 4, 16 | U7 |
| L-spare25 | 1000 | 64 | 10 × 100 | 63 | 25 | `spare` 0.25 | p = 4, 16 | U7. 7커넥터 한도가 실제로 작동한다 |
| L-alpha05 | 1000 | 64 | 10 × 100 | 50 | 10 | `alpha` 0.5 | p = 4, 16 | U7 편향 배선 |
| S2 | 256 | 16 | 4 × 64 | 8 | 8 | `xor` | p = 4, 16 | U7 |
| S2-transpose | 256 | 16 | 4 × 64 | 8 | 8 | `transpose` | p = 4, 16 | U7 |
| L-p16, L-p2 | 1000 | 64 | 10 × 100 | 50 | 20 | 기본값 | p = 16, 2 | U7 Figure 7 (`experiments/u7-path-length.yaml`) |
| P2-U2 | 960 | 64 | 10 × 96 | 48 (모두 480) | 19 (모두 855) | `xor`, `keep_parallel` | p = 13, h = 2 | 상관 장애 (`experiments/p2u2-correlated-failures.yaml`) |
| P2-U2 smoke | 96 | 16 | 4 × 24 | 3 | 3 | `keep_parallel` | p = 4, h = 2 | 코드 확인용, 결과 아님 |
| P2-U3 증설 | 100–500 | 64 | 방 1–5 × 100 | 50 | 비례 | `transpose` + `lane_pair`(주), `xor`·`port`(민감도) | p = 4, h = 2 | Figure 15–18 (`experiments/p2u3-curves.yaml`, `p2u3-lp.yaml`) |

- P2-U2 seed 1 그래프는 링크 30,685개, 병렬 링크가 둘 이상인 arc 960개, 자기 루프 35개다. 링크 수 평균 63.93, 서로 다른 이웃 평균 61.88이다 [측정, 이 페이지 작성 때 `generate(960, 64, 1, keep_parallel=True)`, `phase2/notes/u2.md` 1절].
- P2-U3의 증설은 `generate`를 부르지 않는다. `expansion.py`가 패널 도착과 랙 도착 사건마다 `Plant`를 직접 고치고 `trace(keep_parallel=True)`를 다시 부른다. 방 1은 30% 크기의 1단계로 나누는 변형이 있다 [추론, `phase2/notes/u3.md` 1–2절].

## 측정한 성질

L(n = 1000, d = 64), seed 3개의 평균 [최소, 최대]다 [측정, `phase1/notes/u7.md` 5절].

| 지표 | ShuffleBox `xor` | random regular |
|---|---|---|
| 평균 차수 | 61.97 [61.94, 62.02], 최소 56 | 64 |
| 쉬는 경로/seed | 병렬 984, 자기 루프 31 | 0 |
| 스펙트럴 갭 | 46.88 [46.86, 46.91] | 48.62 [48.49, 48.71] |
| λ / 2√(d̄ − 1) | 0.968 | 0.969 |
| 지름, 평균 거리 | 3, 1.955 | 3, 1.948 |
| p = 4 WP0/WP1/IR/OR | 62.0 / 247.9 / 689.1 / 0 | 64 / 256 / 679 / 0 |
| Figure 7 p = 16 CDF(3) | 0.9253 (논문 0.925) | 0.9380 |

![n = 1000, d = 64에서 configuration model과 ShuffleBox 두 배선의 차수 분포](figures/degree-histogram.svg)

- 논문은 ShuffleBox 그래프의 스펙트럴 갭이 제약 없는 랜덤 그래프와 같다고 쓴다 [논문 §6, p.7]. 차수로 나눈 비율은 0.968 대 0.969로 같고, 갭 자체는 평균 차수 차이만큼 3.6% 작다 [측정, 추론].
- 여유가 없으면 r-port ShuffleBack이 없어서 (c) 모양이 생기지 않고 켜진 경로의 커넥터는 최대 4개다. `spare` 0.25에서는 r-port의 20.6%가 ShuffleBack이고 seed마다 경로 1343개(4.2%)가 7커넥터 한도로 꺼진다 [측정, `phase1/notes/u7.md` 5.1절].
- α = 0.5는 갭을 48.6에서 29.5로 39% 줄인다. 방 단위로 뭉친 구조가 두 번째 고유벡터를 만든다 [측정, 추론, `phase1/notes/u7.md` 5.3절].

## 알려진 주의점

- **평균 차수가 약 62다.** uplink의 약 3%가 병렬 경로나 자기 루프로 쉰다. `transpose`는 61.17로 더 낮다. 그래서 이 그래프는 d-정규가 아니고, 레벨 크기, 경로 길이, 갭이 모두 이 차이 방향으로 움직인다 [측정, `phase1/notes/u7.md` 5.2절].
- **패널 하나가 방 하나를 고립시킨다.** 라우터의 r-port가 모두 제 방 패널에 있으므로, 패널이 끊기면 그 방의 ToR 96개가 링크를 모두 잃는다. P2-U2에서 패널 하나가 살아 있는 수요의 19.3%를, 패널 둘이 36.2%를 고립시켰다 [측정, `phase2/notes/u2.md` 4절]. 논문에는 이 단일 장애점을 피하는 배선이 없다 [추론].
- **`keep_parallel`이 장애 손실을 바꾼다.** 기본값(병렬 경로를 합침)에서는 트렁크 하나가 링크 25–32개, r-port 하나가 1–4개를 잃어 손실이 숨는다. `keep_parallel=True`면 끊긴 FP 경로 하나가 정확히 링크 하나이고, ToR 링크 수가 57–64에서 62–64로 오른다 [측정, `phase2/notes/u2.md` 1절].
- **기본 슬롯 순서는 `xor`로 남긴다.** 기본값 `xor`는 두 배선을 측정한 뒤 골랐으므로 Figure 7의 0.925 일치는 독립 증거가 아니다 (`decisions.tsv` 2026-12-07T07:53). P2-U3는 Figure 15의 방 1이 선형이려면 `transpose`가 필요함을 보였다. 근거는 `transpose` 쪽이 더 강하다. 그래도 코드 기본값은 바꾸지 않는다. `u7-*`, `p2u2-*` 설정이 기본값에 기대고 있어서, 바꾸면 이 실험들을 다시 돌릴 때 결과가 조용히 달라진다. 새 ShuffleBox 실험은 `wiring`을 설정에 명시한다 (`decisions.tsv` 2026-12-08, 2026-12-07T23:12 행을 대체). P2-U2는 `xor`로 돌았고, trial 하나를 `transpose`로 다시 풀어 판정이 바뀌지 않음을 확인했다 [측정, `phase2/notes/u2.md` 8절].
- **ToR 용량의 기본값은 링크 수다.** 장애 실험은 서버 포트 수(d)로 바꿔 써야 random regular, fat-tree와 수요가 같다. P2-U2가 그렇게 했다.

## 지원하는 장애 단위

`lost_links(topo, ports=, boxes=, panels=)`가 물리 단위를 끊기는 링크 목록으로 바꾸고, 그 목록을 `failures.fail(topo, links=..., nodes=...)`에 넘긴다. `topo`는 `trace`가 만든 그래프여야 한다. arc는 min(용량, 끊기지 않은 LINK·PARALLEL 경로 수)를 남긴다.

| 단위 | 호출 | 끊는 것 (P2-U2, `keep_parallel`) |
|---|---|---|
| r-port | `ports=[r-port id]` | FP 경로 4개, 링크 4 |
| 트렁크 | 한쪽 끝 c-port를 `ports=`로 | FP 경로 32개, 링크 32 |
| ShuffleBox | `boxes=[b]` | 박스의 포트 36개, 링크 78–128 |
| 패널 | `panels=[방 번호]` | 방의 박스 전부(48), 링크 약 5,805, 방 ToR 96개 고립 |
| 방 | 패널 링크 + `fail(nodes=방의 라우터)` | 패널과 같은 링크, ToR은 죽은 노드 |
| ToR | `fail(nodes=...)` | 링크 62–64 |
| 랜덤 링크 | `failures.physical_links`에서 추출 | P2-U2의 대조군 |

포트 번호는 박스 b의 r-port i가 `b·36 + i`, c-port j가 `b·36 + 32 + j`다 (`Plant.rport_id`, `Plant.cport_id`). 증설 중 재배치는 같은 `lost_links`로 drain할 링크를 센다(P2-U3).

## 관련 기록

- `phase1/notes/u7.md`(생성기, 열린 구성 선택 11개, L·S2 비교), `phase0/section2-revised.md` 2.3절, `phase0/paper-unknowns.md` 6.2절
- `phase2/PLAN.md` 1절(`keep_parallel`, `lost_links`), `phase2/notes/u0.md` 4절, `phase2/notes/u2.md`(상관 장애, H5), `phase2/notes/u3.md`(증설, 재배치)
