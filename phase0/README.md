# Phase 0 보고

- 작성일: 2026-12-07
- 범위: 브리프 4절 Phase 0의 1–4번. 코드 없음.
- 상태: 완료, 운영자 확인 대기. Phase 1은 시작하지 않았다.

## 결정이 필요한 것

| # | 결정 | 제안 | 근거 |
|---|---|---|---|
| D1 | Phase 1 F.3 완료 기준 | ±0.05 기준을 버리고 Figure 12 시뮬레이션 분포를 목표로 둔다. 허용 오차는 중앙값 ±2 경로(d=64의 약 3%)를 제안한다 | F.3 값은 모델 공식의 출력이다. 논문의 Figure 12 중앙값(약 0.92·d)도 F.3(0.86·d)과 0.06 어긋난다. `paper-unknowns.md` |
| D2 | Phase 3 방향 | 연구 질문은 유지하고 아래 의견 단락의 세 가지를 바꾼다 | 브리프 7절 두 번째 멈춤 조건에 걸렸다. `related-work.md` 1.1–1.2 |
| D3 | GPU 수준 direct-connect expander를 Phase 3 비교군에 넣을지 | 넣지 않는다 | 아래 의견 단락 |
| D4 | 패킷 시뮬레이터 | uet-htsim에 GraphSwitch 클래스를 추가하는 안을 후보 1순위로 둔다. 확정은 Phase 3 직전 | `related-work.md` 4절 |
| D5 | Phase 1 시작 | 시작한다 | 포워딩 규칙의 남은 선택지 S1–S6는 해석안을 둘 다 구현해 비교할 수 있다 |

## 연구 질문별 현황

- **RQ1 (재현)**: 아직 재현하지 않았다. 재현 목표값은 그림에서 읽어 `paper-unknowns.md` "재현 목표값"에 두었다. Figure 14는 LP가 아니라 §7.3 공식과 fat-tree 스위치 수의 산술이다. 이 공식으로 막대 30개가 0.1%p 안에서 맞는다 [추론, 작업자 계산]. 그래서 Figure 14 재현은 공식 검증이고, LP 검증은 Figure 11과 13이 맡는다.
- **RQ2 (장애)**: 논문 v3에는 장애 실험이 없다. 발표 그래프는 NANOG 98 영상 24:55에 있다. 링크 장애 30%에서 fat-tree는 약 1.16(범위 1.08–1.28), RNG는 약 1.07이다 [발표]. 규모, 시행 수, y축 "ideal"의 정의는 영상에도 없다.
- **RQ3 (1:1 비용)**: 3-tier fat-tree 기준으로는 논문 Figure 14가 이미 답한다. 1:1 절감은 작은 두 규모에서 20%, 최대 규모에서 약 8.5%다 [논문 Figure 14, p.12]. 브리프의 H2(1:1 절감이 45%보다 작다)는 맞는 쪽이다. 남은 질문은 rail-optimized fat-tree 대비 절감과 1:1 설계점에서의 LP 확인이다.
- **RQ4 (transport)**: ECMP 균등 분할 부하는 논문 어디에도 없다. flow 해싱 RoCE에서 QP 수, flowlet, packet spray를 expander 위에서 비교한 공개 연구도 찾지 못했다. 열려 있다.
- **RQ5 (슬라이스)**: 발표 Q&A에서 아직 만들지 않았다고 했다 [발표]. 공개 연구의 슬라이스는 모두 OCS 재구성을 전제한다. 고정 랜덤 그래프 안의 링크 예약은 찾지 못했다.

## 브리프에서 틀린 곳

전체 수정본은 `section2-revised.md`에 있다. 결론을 바꾸는 것만 적는다.

- 9–45%에서 9%는 1:1 최대 규모, 45%는 3:1이다. 규모·포트 수와 무관하다는 논문 문장은 1:1, 2:1, 3:1에서 논문 자신의 Figure 14와 어긋난다 [논문 Figure 14, p.12].
- 지연을 줄이는 편향 waypoint와 편향 배선은 throughput을 깎지 않는다. throughput 손실은 스프레이 대상 제한과 거리 기준 next hop 선택에서 생긴다 [논문 부록 B, p.18].
- Figure 13에서 f가 낮을 때 matching 패턴의 RNG는 약 1.4로 fat-tree의 1.0보다 나쁘다 [논문 Figure 13, p.12]. 논문 본문은 이 차이를 설명하지 않는다. AI의 점대점 전송에 가장 가까운 패턴이다.
- 부록 G의 공식에 오탈자가 있다. §7.3의 식이 Figure 11 모델 곡선과 ±0.03 안에서 맞는다 [추론, 작업자 계산].
- 블로그의 "다른 곳의 재배선 없음"은 발표(32:38)와 논문 부록 A의 c-port 재배치와 어긋난다 [블로그][발표][논문].

## Phase 3 방향에 대한 의견

이 단락은 [추론]이다. 공개 연구 중 TopoOpt, ACOS, MoX, MoSE가 AI 학습 트래픽에서 random expander를 평가했다. 넷 다 GPU나 서버를 스위치 없이 직접 잇는 구성이다. ToR 스위치를 랜덤 그래프로 잇는 RNG형 패브릭은 다루지 않았다. rail-optimized fat-tree와의 비교도 없고, flow 해싱 transport 축도 없다. 그래서 연구 질문은 그대로 유효하다. 바꿀 것은 세 가지다. 첫째, RQ4를 Phase 3의 중심에 둔다. MoX에서 min-hop 라우팅은 이상적 스위치보다 42–96% 느렸고 최적 라우팅은 0.5–7% 안에 들었다 [문헌 MoX §1]. expander의 성적은 경로 분할에서 갈린다. Phase 1에서 LP 최적 분할과 ECMP 균등 분할을 함께 구하면 그 차이가 RQ4의 상한과 하한이 된다. 둘째, collective 트래픽은 ring all-reduce와 MoE all-to-all을 둘 다 쓴다. TopoOpt에서 expander는 all-reduce 위주 모델에서 가장 느렸고, ACOS와 MoX에서는 all-to-all에서 이상적 스위치에 가까웠다. 셋째, RQ3의 1:1은 bisection bandwidth가 아니라 LP 기준 r ≤ 1로 정의한다. Namyar 등은 서버 1만–1.5만 대 규모의 expander형 토폴로지가 full bisection이어도 full throughput을 못 낸다고 보였다. GPU 수준 direct-connect expander는 비교군에 넣지 않기를 권한다. 스위치 비용 모델이 달라 같은 축에서 비교하기 어렵다. 그 비교는 이미 ACOS와 MoX가 했다.

## 파일

| 파일 | 내용 |
|---|---|
| `section2-revised.md` | 브리프 2절 수정본. 바뀐 문장마다 근거 표시 |
| `unknowns.md` | 브리프 10절 항목별 상태와 Spraypoint 구현 선택지 S1–S6 |
| `paper-crosscheck.md` | 2절 [논문] 항목별 대조, PDF 쪽 번호 |
| `paper-unknowns.md` | Spraypoint 의사코드, LP 정의, 닫힌 형태 모델, 그림별 설정과 재현 목표값 |
| `talk-and-press.md` | NANOG 98 발표와 보도 대조, 장애 슬라이드 판독 |
| `related-work.md` | 관련 연구 표, 검색 질의 목록, 시뮬레이터 비교 |

검증: 작업자 결과 중 결론을 떠받치는 항목은 원 자료를 직접 열어 확인했다. 장애 슬라이드 프레임, PDF 12쪽의 Figure 13·14, 부록 B 본문, MoX PDF의 42/69/96% 수치, uet-htsim 저장소의 `PER_FLOWLET`와 `main_roce`가 그것이다. 나머지는 작업자의 쪽 번호 인용을 믿었다. 기록은 `../decisions.tsv`에 있다.
