# Phase 3 계획: AI 패브릭

- 작성일: 2026-12-08
- 근거: `docs/research-brief.md` 1절 RQ3·RQ4, 3절 H1·H3, 4절 Phase 3, `phase0/README.md` D2–D4, `phase0/related-work.md` 4절(시뮬레이터), `phase1/README.md`, `phase2/README.md`
- 범위(운영자 결정 2026-12-08): 1:1 비용과 collective LP/ECMP 분석, transport 패킷 시뮬레이션. lossless deadlock(H4)과 1:1 슬라이스(RQ5)는 그 뒤에 한다. 시뮬레이터는 uet-htsim에 GraphSwitch를 더해 쓴다.

## 1. Phase 1·2에서 넘어온 것

- RNG의 모든 우위는 LP 최적 분할에서 나온다. ECMP 균등 분할에서는 RNG r이 LP의 3.6–12배이고, Figure 13과 장애 실험에서 fat-tree보다 나쁘다. fat-tree는 LP와 ECMP가 같다.
- 1:1 설계점(§7.4)은 대부분 LP로 확인한 적이 없다.
- fat-tree 비교는 병목 묶음 크기(pod 크기)에 민감하다. 이번에도 비교 대상의 구성을 명시하고 민감도를 함께 낸다.
- Phase 0 D2 제안을 따른다. RQ4가 중심이다. 트래픽은 ring all-reduce와 MoE all-to-all을 둘 다 쓴다. 1:1은 bisection이 아니라 LP r ≤ 1로 정의한다. D3에 따라 GPU 수준 direct-connect expander는 비교군에 넣지 않는다.

## 2. 데이터 구조

Phase 1·2의 endpoint는 ToR이었다. AI 패브릭에서는 GPU NIC이 endpoint이고 여러 NIC이 한 ToR(또는 rail leaf)에 붙는다. 이 연결을 별도 구조로 둔다.

```python
@dataclass(frozen=True)
class Attachment:
    gpus: int
    server: np.ndarray        # int32[G]. GPU가 속한 서버
    rail: np.ndarray          # int32[G]. 서버 안 NIC 번호(0..7)
    switch: np.ndarray        # int32[G]. NIC이 붙은 스위치 노드
    nic_capacity: float       # NIC 대역폭, 스위치 간 링크 용량 단위
    meta: dict                # 배치 방식: per_rack(서버의 NIC이 모두 같은 ToR) 또는 rail(NIC i가 rail i의 leaf)
```

- GPU 수준 트래픽은 (src GPU, dst GPU, 바이트) 목록이다. LP와 ECMP는 이것을 `Attachment`로 스위치 수준 수요로 모아 쓴다. 같은 스위치 안 트래픽은 패브릭을 지나지 않는다.
- 스위치의 endpoint 용량은 붙은 NIC 용량의 합이다. 1:1은 모든 순열 수요에서 LP r ≤ 1이다.
- htsim 쪽은 Python이 `Topology`, `Routing`, `Attachment`를 파일로 내보내고 C++ GraphSwitch가 읽는다. 형식은 P3-U3이 정하고 테스트로 고정한다.

## 3. 단위와 통과 기준

| 단위 | 만드는 것 | 통과 기준 |
|---|---|---|
| P3-U0 | `Attachment`, rail-optimized fat-tree 빌더, non-blocking RNG 설계(GPU 수 기준), collective 트래픽 생성기(ring all-reduce, all-to-all, parameter server), GPU→스위치 수요 집계 | 손으로 셀 수 있는 작은 경우의 스위치·링크 수와 수요 행렬. rail fat-tree가 `verify`를 통과하고 순열에서 LP r = 1. 생성한 collective의 바이트 합이 알고리즘 정의와 같음 |
| P3-U1 | 1:1 비용 비교 | 같은 GPU 수에서 RNG(LP r ≤ 1을 만족하는 최소 설계) 대 rail-optimized fat-tree의 스위치·링크 수. NIC 배치 두 가지. Phase 1의 §7.4 1:1 설계점을 LP로 확인(p_min과 p=d 둘 다). H2 판정 |
| P3-U2 | collective LP/ECMP | 같은 비용 또는 같은 GPU 수에서 ring all-reduce, MoE all-to-all, PS의 LP r와 ECMP r. 잡 크기 비율 f sweep(H1 교차점). clique/hubs/matchings 근사와 실제 행렬의 차이 |
| P3-U3 | uet-htsim 통합 | 고정 커밋을 `third_party/`에 받고 빌드. GraphSwitch가 Python이 내보낸 그래프와 Spraypoint 테이블(서버 포트는 spray, 패브릭 포트는 point)을 읽는다. 작은 그래프에서 긴 flow의 처리량이 ECMP 균등 분할 예측과 맞고, spray가 LP 쪽으로 다가가는지 확인 |
| P3-U4 | transport 실험 | 같은 토폴로지에서 (a) 단일 경로 RoCE, GPU 쌍당 QP 1/4/16 (b) flowlet (c) packet spray(oblivious, REPS). collective 완료 시간과 링크 부하 불균형. RNG 대 rail-optimized fat-tree. H3 판정 |

## 4. 규모

- 정적 분석(U1, U2)은 GPU 수천–수만 개, 스위치 수백–천 개. LP 크기는 Phase 1·2의 경험을 따른다(PDLP, 한 건 1시간 예산).
- 패킷 시뮬레이션(U4)은 작게 잡는다. 스위치 64–256개, GPU 수백–2천 개를 출발점으로 하고, U3에서 시뮬레이션 속도를 재서 정한다.
- 랜덤 요소는 seed를 기록하고 평균·최소·최대를 보고한다.

## 5. 순서와 병렬화

- **막는 단계**: P3-U0(정적 분석의 공통 구조)과 P3-U3(htsim 통합)은 서로 다른 파일을 쓰므로 병렬로 시작한다.
- **그 다음**: U1과 U2는 U0 뒤, U4는 U0과 U3 뒤다.
- **공유 상태**: U0 뒤 `Attachment`와 트래픽 생성기는 읽기 전용이다. htsim 내보내기 형식은 U3이 고정한다.
- **멈춤**: 브리프 7절. 결과가 방향부터 다르거나, LP가 예산을 넘거나, htsim이 Spraypoint를 표현하지 못하면 멈추고 보고한다.

## 6. 범위 밖

- deadlock 분석(H4)과 슬라이스(RQ5). 이번 범위 다음에 한다.
- 실제 RDMA 스택, NCCL 구현 세부. collective는 알고리즘 수준의 흐름으로 만든다.
- rail-only(Meta), OCS 재구성 패브릭, GPU 수준 direct-connect expander.
