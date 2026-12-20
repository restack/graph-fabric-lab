# 실험 설정

`experiments/*.yaml` 하나마다 설정 페이지가 하나 있다. 이 파일과 각 페이지의 생성 블록은 `uv run python scripts/docs_experiments.py`가 쓴다. 손으로 고치지 않는다.

| 실험 | 단계·단위 | 논문 대상 | 토폴로지 | 규모 | 최근 실행 시간 | 페이지 |
| --- | --- | --- | --- | --- | --- | --- |
| `p2u0-fattree-paper` | Phase 2 P2-U0 | Figure 13의 fat-tree | fat-tree | ToR 960 | 1분 0초 | [p2u0-fattree-paper.md](p2u0-fattree-paper.md) |
| `p2u0-figure12-ecmp` | Phase 2 P2-U0 | Figure 12의 ECMP 최단 경로 비교군 | random regular | ToR 1000 | 2분 45초 | [p2u0-figure12-ecmp.md](p2u0-figure12-ecmp.md) |
| `p2u0-reduced-design` | Phase 2 P2-U0 | Figure 13 clique·hubs의 축소 규모 후보 | random regular, fat-tree | ToR 288–384 | 1분 36초 | [p2u0-reduced-design.md](p2u0-reduced-design.md) |
| `p2u1-link-failures` | Phase 2 P2-U1 | NANOG 98 발표 슬라이드 "Failures degrade performance gracefully in RNG"(영상 24:55–25:57) | random regular, fat-tree | ToR 384–960 | 4시간 13분 | [p2u1-link-failures.md](p2u1-link-failures.md) |
| `p2u1b-pod-size` | Phase 2 P2-U1b | NANOG 98 장애 슬라이드의 fat-tree 곡선 | - | ToR 960 | 13분 3초 | [p2u1b-pod-size.md](p2u1b-pod-size.md) |
| `p2u2-correlated-failures` | Phase 2 P2-U2 | 브리프 3절 H5, 상관 장애 | ShuffleBox, fat-tree | ToR 960 | 2시간 15분 | [p2u2-correlated-failures.md](p2u2-correlated-failures.md) |
| `p2u2-smoke` | Phase 2 P2-U2 | 없음 | ShuffleBox, fat-tree | ToR 96 | - | [p2u2-smoke.md](p2u2-smoke.md) |
| `p2u3-curves` | Phase 2 P2-U3 | 부록 A의 Figure 15, 17, 18 | ShuffleBox | ToR 500 | 2분 31초 | [p2u3-curves.md](p2u3-curves.md) |
| `p2u3-d16-probe` | Phase 2 P2-U3 | Figure 16의 평평한 구간 원인 탐침 | random regular | ToR 100–450 | 4분 28초 | [p2u3-d16-probe.md](p2u3-d16-probe.md) |
| `p2u3-lp` | Phase 2 P2-U3 | 부록 A.1의 Figure 16과 재배치 비용 | ShuffleBox | ToR 500 | 2시간 37분 | [p2u3-lp.md](p2u3-lp.md) |
| `p3u0-designs` | Phase 3 P3-U0 | RQ3 1:1 비용 비교에 쓸 설계 | random regular, rail-optimized fat-tree | - | 58분 6초 | [p3u0-designs.md](p3u0-designs.md) |
| `p3u1-ai-search` | Phase 3 P3-U1 | RQ3과 H2 | - | - | 2시간 13분 | [p3u1-ai-search.md](p3u1-ai-search.md) |
| `p3u1-figure14-lp` | Phase 3 P3-U1 | Figure 14의 1:1 막대 | - | - | 51분 9초 | [p3u1-figure14-lp.md](p3u1-figure14-lp.md) |
| `p3u10-failures` | Phase 3 P3-U10 | 장애 시 collective 완료 시간(phase3/PLAN.md 8절 P3-U10) | - | ToR 232 | 49분 46초 | [p3u10-failures.md](p3u10-failures.md) |
| `p3u10-figure` | Phase 3 P3-U10 | 장애 시 collective 완료 시간 그림(P3-U10) | - | - | 0.2초 | [p3u10-figure.md](p3u10-figure.md) |
| `p3u11-packets-20480` | Phase 3 P3-U11 | RQ4 | - | ToR 147 | 25분 45초 | [p3u11-packets-20480.md](p3u11-packets-20480.md) |
| `p3u11-packets-81920` | Phase 3 P3-U11 | RQ4 | - | ToR 291 | 6시간 20분 | [p3u11-packets-81920.md](p3u11-packets-81920.md) |
| `p3u12-adversarial-131072` | Phase 3 P3-U12 | RQ3 | random regular | ToR 4176 | 33분 40초 | [p3u12-adversarial-131072.md](p3u12-adversarial-131072.md) |
| `p3u13-pfc-dependencies` | Phase 3 P3-U13 | H4 · Spraypoint의 버퍼 의존 순환과 PFC 정지 | random regular, rail-optimized fat-tree | - | 2분 13초 | [p3u13-pfc-dependencies.md](p3u13-pfc-dependencies.md) |
| `p3u13-pfc-later` | Phase 3 P3-U13 | H4 · 첫 관측 이후 RNG의 2–3 ms 순환 검사 (사후 분석) | random regular | - | 1분 5초 | [p3u13-pfc-later.md](p3u13-pfc-later.md) |
| `p3u14-gpu-slice` | Phase 3 P3-U14 | RQ5는 고정 RNG에서 GPU 랙에 1:1을 보장할 때 필요한 전용 업링크 수와 나머지 랙의 r 변화를 잰다 | random regular | ToR 128 | 1분 21초 | [p3u14-gpu-slice.md](p3u14-gpu-slice.md) |
| `p3u15-fluid` | Phase 3 P3-U15 | 다른 배치의 RNG 가중치를 재사용할 때의 유체 부하 | - | ToR 232 | 12분 36초 | [p3u15-fluid.md](p3u15-fluid.md) |
| `p3u15-placement-transfer` | Phase 3 P3-U15 | 다른 배치의 RNG 가중치를 재사용할 때의 패킷 완료 시간 | - | ToR 232 | 1시간 16분 | [p3u15-placement-transfer.md](p3u15-placement-transfer.md) |
| `p3u16-pilot` | Phase 3 P3-U16 | RNG 가중치 정밀도 실험의 메모리·실행 시간 예비 측정 | - | ToR 232 | 9분 30초 | [p3u16-pilot.md](p3u16-pilot.md) |
| `p3u16-weight-precision` | Phase 3 P3-U16 | 현재 배치의 RNG 가중치를 정수로 반올림할 때의 완료 시간 | - | ToR 232 | 3시간 44분 | [p3u16-weight-precision.md](p3u16-weight-precision.md) |
| `p3u17-clos-reps-20480` | Phase 3 P3-U17 | RQ4 · GPU 20,480개 설계에서 레일당 Clos 203대에 REPS 적용 | - | ToR 147 | 1시간 5분 | [p3u17-clos-reps-20480.md](p3u17-clos-reps-20480.md) |
| `p3u17-clos-reps-81920` | Phase 3 P3-U17 | RQ4 · GPU 81,920개 설계에서 레일당 Clos 402대에 REPS 적용 | - | ToR 291 | 4시간 49분 | [p3u17-clos-reps-81920.md](p3u17-clos-reps-81920.md) |
| `p3u18-relay-exact` | Phase 3 P3-U18 | RQ5 후속 P3-U18의 사후 분석으로, GPU 랙 16개 outside에서 배경 r*가 중계점 절단 하한 1과 정확히 같은지 확인한다 | random regular | ToR 128 | 10분 34초 | [p3u18-relay-exact.md](p3u18-relay-exact.md) |
| `p3u18-unrestricted-flow` | Phase 3 P3-U18 | RQ5 후속으로, P3-U14에서 GPU 랙 16개일 때 배경 1:1이 깨진 원인이 Spraypoint 경로 제약인지 남은 그래프의 용량인지 가른다 | random regular | ToR 128 | 38분 53초 | [p3u18-unrestricted-flow.md](p3u18-unrestricted-flow.md) |
| `p3u19-reps-calibration` | Phase 3 P3-U19 | 호스트 1,024개에서 원본 uet-htsim과 패킷 시뮬레이터의 완료 시간 대조 | fat-tree | - | 22분 19초 | [p3u19-reps-calibration.md](p3u19-reps-calibration.md) |
| `p3u2-collectives` | Phase 3 P3-U2 | RQ3·RQ4 정적 분석과 H1 | random regular, rail-optimized fat-tree | - | 3시간 36분 | [p3u2-collectives.md](p3u2-collectives.md) |
| `p3u20-baseline` | Phase 3 P3-U20 | RQ3 후속으로, U8 확장 설계의 1:1 판정이 ShuffleBox 배선 모형에서도 유지되는지 사전 검산을 재현한다 | random regular, ShuffleBox | ToR 147–291 | 8분 29초 | [p3u20-baseline.md](p3u20-baseline.md) |
| `p3u20-breakout` | Phase 3 P3-U20 | U8의 두 스위치 수를 고정하고 400G 포트를 4×100G로 나눴을 때의 링크 부하와 비용을 검사한다 | random regular, ShuffleBox, rail-optimized fat-tree | ToR 147–291 | 53분 24초 | [p3u20-breakout.md](p3u20-breakout.md) |
| `p3u20-expanded-sample` | Phase 3 P3-U20 | P3-U20에서 299대 설계가 새 배선 검증에 실패한 뒤 표본을 늘려 크기를 다시 선택한다 | ShuffleBox, rail-optimized fat-tree | - | 12분 26초 | [p3u20-expanded-sample.md](p3u20-expanded-sample.md) |
| `p3u20-fixed-confirmation` | Phase 3 P3-U20 | 기존 300대에서 링크 공유를 이용한 반례가 나왔다 | ShuffleBox, rail-optimized fat-tree | ToR 160–301 | 3시간 31분 | [p3u20-fixed-confirmation.md](p3u20-fixed-confirmation.md) |
| `p3u20-physical-crossover` | Phase 3 P3-U20 | GPU 20,480개와 81,920개에서 ShuffleBox 배선을 반영한 rail별 RNG의 스위치·링크 수를 계산한다 | ShuffleBox, rail-optimized fat-tree | - | 7분 5초 | [p3u20-physical-crossover.md](p3u20-physical-crossover.md) |
| `p3u20-reassigned-load` | Phase 3 P3-U20 | 공유 링크 하한을 높인 순열을 D의 고정 설계에 적용해 같은 경로 집합에서의 부하를 측정한다 | ShuffleBox | ToR 160–300 | 43초 | [p3u20-reassigned-load.md](p3u20-reassigned-load.md) |
| `p3u20-reassigned-tight` | Phase 3 P3-U20 | F에서 상한이 1 이하이거나 하한이 1.0001 초과라는 증거가 없는 두 순열을 정밀하게 다시 계산한다 | ShuffleBox | ToR 300 | 7.6초 | [p3u20-reassigned-tight.md](p3u20-reassigned-tight.md) |
| `p3u20-screen` | Phase 3 P3-U20 | RQ3 후속 P3-U20 B | ShuffleBox | ToR 80–401 | 47초 | [p3u20-screen.md](p3u20-screen.md) |
| `p3u20-shared-links` | Phase 3 P3-U20 | 두 홉 경로가 같은 방향 링크를 공유할 때 생기는 제약을 이용해 라우팅과 무관한 부하 하한을 구한다 | ShuffleBox | - | 54초 | [p3u20-shared-links.md](p3u20-shared-links.md) |
| `p3u21-packets-20480` | Phase 3 P3-U21 | GPU 20,480개에서 400G NIC와 4×100G 물리 배선의 패킷 완료 시간을 비교한다 | random regular, ShuffleBox, rail-optimized fat-tree | ToR 147 | 1시간 54분 | [p3u21-packets-20480.md](p3u21-packets-20480.md) |
| `p3u21-packets-81920` | Phase 3 P3-U21 | GPU 81,920개에서 400G NIC와 4×100G 물리 배선의 패킷 완료 시간을 비교한다 | random regular, ShuffleBox, rail-optimized fat-tree | ToR 291 | 11시간 51분 | [p3u21-packets-81920.md](p3u21-packets-81920.md) |
| `p3u21-pilot` | Phase 3 P3-U21 | P3-U21의 소규모 패킷 예비 실행으로 단위와 추적을 점검한다 | random regular, ShuffleBox, rail-optimized fat-tree | ToR 147 | 1분 46초 | [p3u21-pilot.md](p3u21-pilot.md) |
| `p3u22-first-hop` | Phase 3 P3-U22 | §6.7과 부록 D의 4×100G 재배정 순열에서 출발지의 가중치만으로 1:1이 가능한지 확인한다 | ShuffleBox | ToR 147–291 | 28분 4초 | [p3u22-first-hop.md](p3u22-first-hop.md) |
| `p3u22b-neighbor-cap` | Phase 3 P3-U22b | §6.7 재배정 순열에서 첫 홉의 이웃 수를 줄이고 중간 분할을 다시 정하는 후속 분석이다 | ShuffleBox | - | 6분 30초 | [p3u22b-neighbor-cap.md](p3u22b-neighbor-cap.md) |
| `p3u22c-equal-slots` | Phase 3 P3-U22c | §6.7, 부록 D에 사용한 배선에서 첫 홉과 중간 홉의 분할을 표시하는 데 필요한 동일 확률 슬롯 수다 | ShuffleBox | ToR 147–291 | 44초 | [p3u22c-equal-slots.md](p3u22c-equal-slots.md) |
| `p3u22d-slot-packets` | Phase 3 P3-U22d | §6.7 재배정 순열에서 첫 홉 가중치, 같은 확률 슬롯, 이웃 수 제약이 패킷 완료 시간에 주는 영향을 비교한다 | ShuffleBox | ToR 147–291 | - | [p3u22d-slot-packets.md](p3u22d-slot-packets.md) |
| `p3u22e-pointing-rows` | Phase 3 P3-U22e | §5.4와 §6.7의(../topologies/rng-shufflebox.md) 재배정 순열에 필요한 중간 분할을 분석한다 | ShuffleBox | - | 10분 46초 | [p3u22e-pointing-rows.md](p3u22e-pointing-rows.md) |
| `p3u22f-sparse-packets` | Phase 3 P3-U22f | §5.4와 §6.7의(../topologies/rng-shufflebox.md) 재배정 순열을 쓴다 | ShuffleBox | ToR 147–291 | - | [p3u22f-sparse-packets.md](p3u22f-sparse-packets.md) |
| `p3u22g-joint-packets` | Phase 3 P3-U22g | §5.4와 §6.7의 GPU 81,920개(../topologies/rng-shufflebox.md) 재배정 순열 세 건이다 | ShuffleBox | ToR 291 | - | [p3u22g-joint-packets.md](p3u22g-joint-packets.md) |
| `p3u22g-joint-pointing` | Phase 3 P3-U22g | §5.4와 §6.7의 GPU 81,920개(../topologies/rng-shufflebox.md)에서 재배정 순열 세 건을 분석한다 | ShuffleBox | - | 7분 23초 | [p3u22g-joint-pointing.md](p3u22g-joint-pointing.md) |
| `p3u3-htsim-validation` | Phase 3 P3-U3 | 없음 | random regular, fat-tree | ToR 32 | 1분 3초 | [p3u3-htsim-validation.md](p3u3-htsim-validation.md) |
| `p3u4-figure` | Phase 3 P3-U4 | 없음 | - | - | 0.5초 | [p3u4-figure.md](p3u4-figure.md) |
| `p3u4-steady-state` | Phase 3 P3-U4 | 없음 | - | - | 16분 23초 | [p3u4-steady-state.md](p3u4-steady-state.md) |
| `p3u4-transport` | Phase 3 P3-U4 | 없음 | - | - | 3시간 1분 | [p3u4-transport.md](p3u4-transport.md) |
| `p3u5-figure` | Phase 3 P3-U5 | 없음 | - | - | 0.2초 | [p3u5-figure.md](p3u5-figure.md) |
| `p3u5-lp-check` | Phase 3 P3-U5 | 없음 | random regular | ToR 32 | 6.9초 | [p3u5-lp-check.md](p3u5-lp-check.md) |
| `p3u5-regression-u3` | Phase 3 P3-U5 | 없음 | random regular, fat-tree | ToR 32 | 16초 | [p3u5-regression-u3.md](p3u5-regression-u3.md) |
| `p3u5-regression-u4` | Phase 3 P3-U5 | 없음 | - | - | 6분 49초 | [p3u5-regression-u4.md](p3u5-regression-u4.md) |
| `p3u5-weighted` | Phase 3 P3-U5 | 없음 | - | ToR 232 | 1시간 27분 | [p3u5-weighted.md](p3u5-weighted.md) |
| `p3u6-figure` | Phase 3 P3-U6 | 없음 | - | - | 0.2초 | [p3u6-figure.md](p3u6-figure.md) |
| `p3u6-p-scan` | Phase 3 P3-U6 | 없음 | - | ToR 232 | 5분 11초 | [p3u6-p-scan.md](p3u6-p-scan.md) |
| `p3u6-weighted` | Phase 3 P3-U6 | 없음 | - | ToR 232 | 1시간 2분 | [p3u6-weighted.md](p3u6-weighted.md) |
| `p3u7-capacity-bound` | Phase 3 P3-U7 | 5절의 스위치 수 하한(리뷰 5절)과 1:1 판정(리뷰 M1) | - | ToR 232–1024 | 21초 | [p3u7-capacity-bound.md](p3u7-capacity-bound.md) |
| `p3u7-lp-quality` | Phase 3 P3-U7 | 5절의 1:1 판정에 쓴 LP 해의 정확도(리뷰 M3) | - | ToR 232 | 11분 20초 | [p3u7-lp-quality.md](p3u7-lp-quality.md) |
| `p3u7-p-scan-216` | Phase 3 P3-U7 | 5절 "가장 작은 1:1 RNG"의 탐색 최적성(리뷰 M3) | - | ToR 216 | 9분 38초 | [p3u7-p-scan-216.md](p3u7-p-scan-216.md) |
| `p3u7-p-scan-224-h8` | Phase 3 P3-U7 | 5절 탐색 최적성(리뷰 M3)의 민감도 | - | ToR 224 | 13초 | [p3u7-p-scan-224-h8.md](p3u7-p-scan-224-h8.md) |
| `p3u7-p-scan-224` | Phase 3 P3-U7 | 5절 "가장 작은 1:1 RNG"의 탐색 최적성(리뷰 M3) | - | ToR 224 | 11분 34초 | [p3u7-p-scan-224.md](p3u7-p-scan-224.md) |
| `p3u7-permutations-1016` | Phase 3 P3-U7 | 5절의 "가장 작은 1:1 RNG"가 정말 1:1인가(리뷰 M1) | - | ToR 1016 | 24분 5초 | [p3u7-permutations-1016.md](p3u7-permutations-1016.md) |
| `p3u7-permutations-232` | Phase 3 P3-U7 | 5절의 "가장 작은 1:1 RNG"가 정말 1:1인가(리뷰 M1) | - | ToR 232 | 13분 37초 | [p3u7-permutations-232.md](p3u7-permutations-232.md) |
| `p3u7-permutations-464` | Phase 3 P3-U7 | 5절의 "가장 작은 1:1 RNG"가 정말 1:1인가(리뷰 M1) | - | ToR 464 | 9분 39초 | [p3u7-permutations-464.md](p3u7-permutations-464.md) |
| `p3u7-rail-clos` | Phase 3 P3-U7 | 5절과 8절의 스위치 비용 비교(리뷰 M2) | - | - | 2분 35초 | [p3u7-rail-clos.md](p3u7-rail-clos.md) |
| `p3u8-crossover-audit` | Phase 3 P3-U8 | §5.3의 첫 두 rail별 RNG 비용 절감 지점에 대한 사후 검증 | random regular, rail-optimized fat-tree | - | 3분 30초 | [p3u8-crossover-audit.md](p3u8-crossover-audit.md) |
| `p3u8-crossover` | Phase 3 P3-U8 | 리뷰 뒤 방향의 설계 지도(PLAN 8절) | random regular, rail-optimized fat-tree | - | 26분 30초 | [p3u8-crossover.md](p3u8-crossover.md) |
| `p3u8-figure` | Phase 3 P3-U8 | 없음 | - | - | 0.1초 | [p3u8-figure.md](p3u8-figure.md) |
| `p3u8-finish` | Phase 3 P3-U8 | (p3u8-crossover.md)와 같다 | random regular, rail-optimized fat-tree | - | 3분 20초 | [p3u8-finish.md](p3u8-finish.md) |
| `p3u8-large` | Phase 3 P3-U8 | (p3u8-crossover.md)와 같다 | random regular, rail-optimized fat-tree | - | 1시간 47분 | [p3u8-large.md](p3u8-large.md) |
| `p3u8-resume-131072` | Phase 3 P3-U8 | (p3u8-large.md)의 128포트 GPU 131,072개에서 rail 전체 RNG와 rail별 Clos 비교 | random regular, rail-optimized fat-tree | - | 1시간 51분 | [p3u8-resume-131072.md](p3u8-resume-131072.md) |
| `p3u8-resume-262144` | Phase 3 P3-U8 | (p3u8-large.md)의 128포트 GPU 262,144개에서 rail 전체 RNG와 rail별 Clos 비교 | random regular, rail-optimized fat-tree | - | 1시간 0분 | [p3u8-resume-262144.md](p3u8-resume-262144.md) |
| `p3u9-distributed` | Phase 3 P3-U9 | 없음 | - | ToR 232 | 1시간 9분 | [p3u9-distributed.md](p3u9-distributed.md) |
| `p3u9-figure` | Phase 3 P3-U9 | 없음 | - | - | 0.4초 | [p3u9-figure.md](p3u9-figure.md) |
| `p3u9-sensitivity-figure` | Phase 3 P3-U9 | 없음 | - | - | 0.2초 | [p3u9-sensitivity-figure.md](p3u9-sensitivity-figure.md) |
| `p3u9-sensitivity` | Phase 3 P3-U9 | 없음 | - | ToR 232 | 2시간 48분 | [p3u9-sensitivity.md](p3u9-sensitivity.md) |
| `u0-empty` | Phase 1 U0 | 없음 | - | - | - | [u0-empty.md](u0-empty.md) |
| `u1-topology` | Phase 1 U1 | 없음 | random regular | ToR 64–1000 | 3.4초 | [u1-topology.md](u1-topology.md) |
| `u2-path-length` | Phase 1 U2 | Figure 7 | random regular, configuration model | ToR 128–1000 | 4분 41초 | [u2-path-length.md](u2-path-length.md) |
| `u3-k-ties` | Phase 1 U3 | Figure 12의 64-shortest 곡선 차이 원인 | random regular, configuration model | ToR 1000 | 47초 | [u3-k-ties.md](u3-k-ties.md) |
| `u3-min-cut` | Phase 1 U3 | Figure 12와 부록 F.3 표 | random regular, configuration model | ToR 1000–8192 | 34분 20초 | [u3-min-cut.md](u3-min-cut.md) |
| `u3-s2-crosscheck` | Phase 1 U3 | 없음 | random regular | ToR 256 | 7.0초 | [u3-s2-crosscheck.md](u3-s2-crosscheck.md) |
| `u3-table-size` | Phase 1 U3 | §3의 포워딩 엔트리 수 | random regular | ToR 10000 | 42초 | [u3-table-size.md](u3-table-size.md) |
| `u4-oversub-l` | Phase 1 U4 | §9.1 기본점 3.25 | random regular, configuration model | ToR 1000 | 41분 18초 | [u4-oversub-l.md](u4-oversub-l.md) |
| `u4-oversub-s2` | Phase 1 U4 | 없음 | random regular, configuration model | ToR 256 | 40초 | [u4-oversub-s2.md](u4-oversub-s2.md) |
| `u5-figure11-model` | Phase 1 U5 | Figure 11의 Model 곡선 | - | ToR 500–4000 | 0.1초 | [u5-figure11-model.md](u5-figure11-model.md) |
| `u5-figure14` | Phase 1 U5 | Figure 14, RNG의 스위치 절감률 | - | - | 0.1초 | [u5-figure14.md](u5-figure14.md) |
| `u5-path-models` | Phase 1 U5 | Figure 7 모델 선과 Figure 12 참조값 | - | ToR 1000 | 0.0초 | [u5-path-models.md](u5-path-models.md) |
| `u6-figure13` | Phase 1 U6 | Figure 13, 축소 규모 | random regular, fat-tree | ToR 192 | 54분 4초 | [u6-figure13.md](u6-figure13.md) |
| `u6-min-cut` | Phase 1 U6 | §9.3의 저-f 차이 설명 | random regular | ToR 192 | 1.5초 | [u6-min-cut.md](u6-min-cut.md) |
| `u6b-matchings-paper` | Phase 1 U6b | Figure 13 matchings, 논문 규모 | random regular, fat-tree | ToR 960 | 1시간 19분 | [u6b-matchings-paper.md](u6b-matchings-paper.md) |
| `u7-path-length` | Phase 1 U7 | Figure 7 p=16의 누적 3홉 비율 0.925 | ShuffleBox | ToR 1000 | 27초 | [u7-path-length.md](u7-path-length.md) |
| `u7-shufflebox` | Phase 1 U7 | §6 ShuffleBox 그래프의 스펙트럴 갭 주장 | random regular, ShuffleBox | ToR 256–1000 | 2분 23초 | [u7-shufflebox.md](u7-shufflebox.md) |
| `u8-figure11-lp` | Phase 1 U8 | Figure 11의 시뮬레이션("RNG") 곡선 | random regular | ToR 500–4000 | 2시간 3분 | [u8-figure11-lp.md](u8-figure11-lp.md) |
