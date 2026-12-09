# Phase 0-4: 발표 영상과 2차 자료 대조

- 작성일: 2026-12-07
- 범위: 브리프 4절 Phase 0의 4단계(발표 장애 그래프), 2.1·2.2·2.6·2.7절의 [발표]·[블로그]·[기사] 항목
- 한 줄 요약: 랜덤 링크 장애 슬라이드를 찾아 축과 값을 판독했다. 토폴로지 크기, 시행 수, y축의 "ideal" 정의는 슬라이드와 발언 어디에도 없다.

태그는 브리프 0절을 따른다. [발표]는 이제 NANOG 98 발표 영상을 가리킨다. "판독"은 슬라이드 그림에서 픽셀로 읽은 값이라는 뜻이다.

## 1. 자료

RNG 논문 외의 사본은 저작권 때문에 저장소에 넣지 않고 로컬에만 둔다. 파일 목록과 원문 링크는 [`sources/README.md`](../sources/README.md)에 있다.

| 자료 | 내용 | 로컬 사본(미배포) |
|---|---|---|
| 발표 영상 | "RNG: Flat Datacenter Networks at Scale", Ratul Mahajan, NANOG 98, Miami, 2026년 10월. YouTube NANOG 채널 https://www.youtube.com/watch?v=AVKZmklWsAQ, 업로드 2026-10-30, 길이 35:05. 본 발표는 01:03–27:10, Q&A는 27:20–34:56 | `sources/talk/nanog-rng-mahajan.mp4`(720p, gitignore), `.en-orig.vtt`, `.transcript.txt`, `.meta.json` |
| 장애 슬라이드 1080p 구간 | 같은 영상의 24:50–26:05 | `sources/talk/nanog-rng-mahajan.1080p-failure-slide.mp4`(gitignore) |
| 슬라이드 캡처 | 장애 슬라이드와 앞뒤 슬라이드, 그 밖의 주요 슬라이드 | `sources/talk/slides/*.png`. 파일명 앞 네 자리가 영상 시각 mmss이고, 시각별 영상 링크는 `sources/README.md`에 있다 |
| Amazon Science 블로그 | "How flat is replacing fat in AWS data center networks", Bernardi·Mahajan·Comandur, 2026-05-28, https://www.amazon.science/blog/how-flat-is-replacing-fat-in-aws-data-center-networks | `sources/press/amazon-science-2026-05-28.txt` |
| InfoQ | "AWS Replaces Fat-Tree Data Center Networks with Random Graph Theory, Cutting Routers by 69%", Steef-Jan Wiggers, 2026-06-04, https://www.infoq.com/news/2026/06/aws-random-graph-data-center/ | `sources/press/infoq-2026-06-04.txt` |
| Network World | "New data center routing design cuts AWS networking energy costs by 40%, Amazon claims", John E. Dunn, 2026-06-05, https://www.networkworld.com/article/4181879/new-data-center-routing-design-cuts-aws-networking-energy-costs-by-40-amazon-claims.html | `sources/press/networkworld-2026-06-05.txt` |
| Amazon News 영상(추가) | "How AWS's radical network redesign is forging a more resilient cloud", 2026-05-28, 5:50, https://www.youtube.com/watch?v=yDoRYRRPOA0 | `sources/press/amazon-news-video-2026-05-28.captions.txt` |

- 장소와 시기는 제목 슬라이드의 "NANOG 98 | Oct 2026"과 화면 하단 로고 "NANOG MIAMI N98 2026"에서 읽었다. [발표]
- 자막의 "Anog"는 사회자가 말한 "NANOG"를 자동 자막이 잘못 받아 적은 것이다(00:19). [발표]
- 발표한 날짜(일)는 확인하지 못했다. nanog.org의 NANOG 98 일정 페이지가 자동 요청을 402와 403으로 막았다. [미확인]
- 타임스탬프는 YouTube 영상 기준 mm:ss다. 발언 시각은 자동 자막(en-orig)의 cue 시작 시각이고, 슬라이드 시각은 프레임을 뽑아 정했다.
- 영상은 화면 오른쪽에 슬라이드, 왼쪽에 발표자를 보여 준다. Q&A 구간(27:20 이후)은 카메라 화면만 나오고 슬라이드가 보이지 않는다. [발표]
- Amazon News 영상에는 수치가 없다. "이전 설계"나 transport에 대한 언급도 없다. 브리프 태그에는 이 영상이 없다. 같은 Amazon의 1차 자료라서 이 문서에서는 [블로그]로 묶는다.

## 2. 랜덤 링크 장애 슬라이드

### 2.1 슬라이드에 적힌 것

- 화면에 나오는 시각은 24:55–25:57(±2초)이다. 직전 슬라이드는 "RNG offers generally better throughput"(22:26–24:55)이고 직후 슬라이드는 요약 "RNG enables flat datacenter networks"(25:58부터)다. [발표]
- 제목은 "Failures degrade performance gracefully in RNG"다. [발표]
- 패널은 두 개다. 왼쪽은 "Traffic pattern: clique/hubs", 오른쪽은 "Traffic pattern: matchings"다. [발표]
- x축은 "Fraction failed links"다. 범위는 0.0–0.3이고 단위 없는 비율이다. 주 눈금은 0.1 간격, 보조 격자는 0.05 간격이다. [발표]
- y축은 "Oversub. ratio / ideal"이다. 범위는 1.0–1.3이고 단위 없는 비다. 두 패널이 y축을 공유한다. [발표]
- 계열은 둘이다. Fat tree는 진한 파란 실선과 옅은 파란 음영, RNG는 주황 실선이다. [발표]
- RNG에도 음영이 있다면 선 두께 안에 들어간다. 선 두께는 y로 약 0.005다. [발표, 판독]
- 슬라이드에 없는 것은 토폴로지 크기(n, d, 포트 수, 서버 수), 설계 oversubscription, 시행 수, 음영의 통계량, 라우팅 방식, "ideal"의 정의다. 슬라이드 번호도 없다. [발표]
- 저장한 캡처는 `sources/talk/slides/2510-failures-degrade-gracefully.png`(슬라이드 부분, 1260×705)와 `2510-failures-degrade-gracefully.full-1080p.png`(전체 화면)다. 앞뒤 슬라이드는 `2452-throughput-before-failure-slide.png`, `2602-summary-after-failure-slide.png`다. 캡처는 배포하지 않는다. 같은 화면은 [영상 25:10](https://www.youtube.com/watch?v=AVKZmklWsAQ&t=1510s)에서 볼 수 있다.

### 2.2 판독값

1080p 슬라이드 캡처에서 격자선의 픽셀 위치로 축을 보정했다. y=1.0, 1.1, 1.2, 1.3은 행 472, 389, 306.5, 224다. x=0, 0.1, 0.2, 0.3은 왼쪽 패널에서 열 184.5, 336, 488, 639.5, 오른쪽 패널에서 열 704.5, 856, 1008, 1159.5다. 선 두께와 압축 때문에 오차는 y로 ±0.005 정도다.

선과 음영 경계가 꺾이는 x 위치로 보아 표본점은 0, 0.01, 0.02, 0.05, 0.10, 0.15, 0.20, 0.25, 0.30이다. [발표, 판독][추론]

| 링크 장애 비율 | clique/hubs: Fat tree 평균 (음영) | clique/hubs: RNG | matchings: Fat tree 평균 (음영) | matchings: RNG |
|---|---|---|---|---|
| 0.01 | 1.02 (1.00–1.04) | 1.00 | 1.02 (1.00–1.04) | 1.00 |
| 0.02 | 약 1.03 (범례에 가림) | 1.00 | 1.03 (1.01–1.06) | 1.00 |
| 0.05 | 1.05 (1.02–1.10) | 1.005 | 1.05 (1.02–1.11) | 1.005 |
| 0.10 | 1.07 (1.04–1.12) | 1.01 | 1.07 (1.03–1.12) | 1.01 |
| 0.15 | 1.09 (1.045–1.17) | 1.02 | 1.08 (1.045–1.17) | 1.02 |
| 0.20 | 1.11 (1.065–1.19) | 1.03 | 1.10 (1.045–1.19) | 1.03 |
| 0.25 | 1.13 (1.065–1.26) | 1.05 | 1.12 (1.065–1.26) | 1.045 |
| 0.30 | 1.16 (1.08–1.28) | 1.07 | 1.15 (1.065–1.28) | 1.06 |

표의 모든 값은 [발표, 판독]이다.

- Fat tree 평균은 링크 1%가 끊겨도 약 2% 오른다. 30%에서 음영 폭은 약 0.2다. [발표, 판독]
- RNG는 30%에서 약 6–7% 오른다. 곡선에 꺾임이 보이지 않는다. [발표, 판독]
- 두 패널의 fat tree 음영 상한이 거의 같다. 0.05부터 차례로 1.10, 1.12, 1.17, 1.19, 1.26, 1.28이다. [발표, 판독] 음영 폭이 트래픽 패턴보다 어느 링크가 끊기는지에 좌우된다고 읽힌다. [추론]
- 30%에서 RNG 평균(1.06–1.07)은 fat tree 음영 하한(1.065–1.08)과 비슷하다. fat tree의 가장 좋은 경우가 RNG의 평균 수준이다. [발표, 판독]

### 2.3 발표자의 설명

- 24:57–25:10 "This is the other property ... how trees essentially have poor performance when failures happen." [발표]
- 25:10–25:25 "in the experiment where random links fail in the graph, ... the lines are measuring ... for the resulting fabric, what is the oversubscription ratio" [발표]
- 25:25–25:35 파란 음영의 폭은 "depending on the link, the actual oversubscription you will get varies a lot"를 뜻한다고 말한다. [발표]
- 25:37–25:55 RNG는 "compared to the ideal" 매끄러운 곡선이고, 어떤 링크도 특별하지 않으며 "no privileged tier"라서 그렇다고 말한다. [발표]
- 시행 수, 토폴로지 크기, "ideal"의 정의는 말하지 않는다. [발표]

### 2.4 설정 추정: Phase 2가 정할 것

| 항목 | 슬라이드와 발언 | 추정 | 근거 |
|---|---|---|---|
| 토폴로지 크기 | 없음 | 직전 슬라이드와 같은 설정. 서버 61.4K, ToR 960, worst-case 3:1, RNG 스위치 45% 감소 [추론] | 직전 슬라이드가 논문 Figure 13과 같은 그림이다. 패턴 이름과 그림 양식(평균 선과 음영)이 같다. Figure 13 설정은 [논문 §9.3, p11] |
| 활성 비율 f | 없음 | f=1 [추론] | clique와 hubs를 한 패널로 묶었다. 직전 슬라이드에서 두 패턴은 f=1에서 같은 값으로 만난다. fat tree 약 2.9, RNG 약 2.05다 [발표, 판독]. f=1이면 clique와 hubs는 둘 다 all-to-all이 된다 [추론] |
| 음영 | "varies a lot depending on the link" | 장애 표본 간 최소와 최대 [추론] | Figure 13 캡션이 선은 평균, 음영은 최소와 최대라고 쓴다 [논문 §9.3, p11] |
| 시행 수 | 없음 | 없음 [미확인] | Figure 13처럼 점당 100개일 수 있다 [추론] |
| "ideal" | "compared to the ideal" | 후보 셋. (a) r0/(1−x), 곧 남은 용량에 비례한 저하. (b) uplink가 같은 비율만큼 적은 무장애 토폴로지의 r(모델 예측 포함). (c) 장애 전 r0. (c)는 가능성이 낮다 [추론] | 3:1 패브릭에서 링크 30%를 잃으면 패브릭 용량도 약 30% 준다. (c)라면 r이 1/0.7≈1.43배 근처까지 올라야 하는데 RNG는 1.07이다 [추론]. 블로그도 "loss of 1% of routers results in a roughly 1% capacity loss"를 비례 저하로 설명한다 [블로그] |
| 장애 대상 | "random links fail in the graph" | 스위치 간 링크만. 서버와 ToR 사이 링크는 제외 [추론] | 서버 링크가 끊기면 ToR의 수요가 바뀌어 r의 정의가 흔들린다 |
| fat tree 구성 | 없음 | Figure 13의 3-tier fat tree [추론] | 위와 같다. Figure 13 fat tree의 구체 구성은 브리프 10절의 미확인 항목이다 |
| r 계산 | "oversubscription ratio for the resulting fabric" | 장애 뒤 그래프에서 RNG는 Spraypoint 경로, fat tree는 ECMP 경로 위의 LP [추론] | 논문의 r과 지표 이름이 같다 |

Phase 2에서는 (a), (b), (c) 세 정규화를 모두 계산한다. RNG가 30%에서 1.06–1.07, fat tree 평균이 1.15–1.16에 가까운 쪽을 택한다. [추론] 축소 규모에서도 fat tree 음영 폭이 RNG보다 한 자릿수 이상 넓으면 방향이 재현된 것으로 본다. [추론]

## 3. 논문에 없는 발표 내용

| 시각 | 내용 | 태그 |
|---|---|---|
| 01:26–02:01, 26:47–27:00 | 헤드라인 슬라이드 "69% fewer switches, 40% less power, 27% lower cost". 비교 대상은 "our older design"이라고만 말한다. 4절 참조 | [발표] |
| 01:09–01:13, 27:01–27:06 | "the default design right now for most of our workloads starting earlier this year" | [발표] |
| 04:33–04:49 | tree의 약점을 피하는 첫째 길은 fabric을 과잉 구축하는 것이다. "a path we might take for some very very serious high performance workloads, but it's very expensive" | [발표] |
| 05:01–05:26 | 둘째 길은 OCS 같은 재구성 토폴로지다. 상용이 아닌 하드웨어와 중앙 제어 평면이 필요해서 택하지 않았다 | [발표] |
| 06:08–06:49 | 출발점은 Penrose tiling 구조였다. 물리 환경에 맞지 않아 접었다 | [발표] |
| 14:02–14:09 | k-shortest-paths에는 "about 20 to 100x more memory"가 필요하다. 블로그는 "20 to 80 times"라고 쓴다 | [발표][블로그] |
| 17:02–17:54 | edge-disjoint path CDF. ToR 1000개, 상한 64. 8-shortest는 약 5, 64-shortest는 약 30–35, Spraypoint는 대부분 55–62 | [발표, 판독] |
| 20:41–21:18 | 설계 예는 n=1000, d=64, p=4다. 모델 대 시뮬레이션 그래프는 x축이 n(1000–4000), y축이 oversubscription(약 3.05에서 3.7)이다. 논문 Figure 11의 n 패널로 보인다 | [발표, 판독][추론] |
| 21:23–22:22 | "Path to production" 슬라이드. 2022년 연구 시작. 2024년 더블린 실험 패브릭 2개(ShuffleBox 대신 패치 패널). 철거. 2025년 프로덕션 패브릭 2개(스페인 1, 독일 1). 이후 신규 패브릭 기본값. Mahajan은 2022년에 Amazon에 합류했다 | [발표] |
| 24:16–24:22 | f가 클수록 더 많은 노드가 통신하므로 패턴이 현실적이다 | [발표] |
| 24:55–25:57 | 랜덤 링크 장애 슬라이드. 2절 참조 | [발표] |
| 28:02–28:06 | 평균 홉 수는 tree보다 random graph에서 낮다 | [발표] |
| 28:41–29:15 | ToR 쌍 사이에 길이 3과 4 경로가 섞인다. 길이 차이는 multipath transport("MPTCP", "in the case of Amazon we run RRD")에서만 문제가 되고, 응용 성능에 영향이 없다고 그래프로 보였다고 한다. 그 그래프는 영상에 나오지 않는다 | [발표] |
| 29:18–29:26 | "Latency is very similar to trees". 수치는 없다 | [발표] |
| 31:52–32:22 | 작은 패브릭에서도 이득이 있다. spine이 없어 최소 설치 규모가 작다 | [발표] |
| 32:38–33:00 | 증설 때 c-port 사이 연결을 바꾼다. 방법은 논문에 있다고 말한다 | [발표] |
| 33:37–34:43 | 경로 우선순위 질문에 대한 답. 경로 간 지연 차이는 "trivially not different"다. 링크 일부를 예약하는 소프트웨어 격리(슬라이싱)가 가능하다. random graph는 안에 여러 random graph를 품고 있어 워크로드마다 oversubscription을 다르게 줄 수 있다. "we've looked at it", "we haven't built anything super serious", "It's not something we've done so far" | [발표] |

## 4. 헤드라인 수치의 출처

| 수치 | 출처 | 원문 표현 | 비교 대상 |
|---|---|---|---|
| 69% | 발표 01:39–01:48, 26:47, 슬라이드 01:26 | "we are now using 69% fewer switches in our data center network than we used to before uh compared to our older design" | "older design". 구성은 말하지 않는다 |
| 69% | 블로그 | "It uses 69% fewer routers" / "The 69% reduction in the number of routers" | 쓰지 않는다. 글 흐름상 fat tree [추론] |
| 69% | InfoQ | "69% fewer networking devices" | 쓰지 않는다. 블로그를 옮긴 것이다 |
| 69% | Network World | "33% better throughput from 69% fewer routers", 부제 "cutting the number of switch-routers needed by 69%" | 쓰지 않는다. "Amazon's overview"를 인용한다 |
| 40% | 발표 01:48–01:57, 26:53, 슬라이드 | "We are using 40% less power in the data center compared to what our [older] design was", 슬라이드 "40% less power" | "older design". 이미 달성한 것으로 말한다 |
| 40% | 블로그 | "projects a 40% reduction in network equipment electricity consumption" | 쓰지 않는다. 전망치다 |
| 40% | InfoQ | "a projected 40% reduction in network equipment power consumption" | 블로그와 같다 |
| 40% | Network World | 본문 "a projected reduction in network infrastructure electricity consumption of 40%", 제목 "cuts AWS networking energy costs by 40%" | 제목은 전력 소비를 에너지 비용으로 바꿔 쓴다 |
| 27% | 발표 01:57, 26:55, 슬라이드 | "we've lowered the cost by 27%", "the fabric is 27% cheaper", 슬라이드 "27% lower cost" | "older design"(01:39 문장의 흐름). 어떤 비용인지 말하지 않는다 |
| 9–45% | 논문 §1 p2, §9.4 p12 | "9–45% cheaper than fat trees with equivalent oversubscription ratio", "The reduction is low for the 1:1 oversub case" | 같은 oversubscription의 fat tree. 9%는 1:1 쪽이다. 논문 대조 담당이 Figure 14로 확정할 것 |
| 9–45% | InfoQ | "The arXiv paper reports cost savings between 9% and 45% compared to fat-tree designs" | fat tree |
| 45% | 발표 24:23–24:35 | "both of the fabrics are configured for the same over subscription ratio, which is 3:1 in this case, RNG is using 45% fewer switches" | 3:1 fat tree |
| 30% | 논문 §9.3 p11 | "RNG performs better by as much as 30% across a wide regime for clique and hubs" | 같은 oversubscription의 fat tree |
| 1/3 | 발표 24:35–24:42 | "generally better performance, in some cases up to a third, like for hubs" | 3:1 fat tree |
| 33% | 블로그, InfoQ | "delivers up to 33% better throughput", "up to 33% higher throughput" | 쓰지 않는다 |
| 33% | Network World | "33% better throughput" | "up to"를 뺐다 |

- 69%, 40%, 27%, 33%와 전력에 관한 서술은 논문 텍스트 추출본에 없다. [논문]
- 27%는 블로그, InfoQ, Network World에도 없다. 발표에만 있다. [발표][블로그][기사]
- 9–45%는 발표, 블로그, Network World에 없다. [발표][블로그][기사]
- 30%와 33%가 같은 격차인지는 확인하지 못했다. 직전 슬라이드의 f=1 판독값(fat tree 약 2.92, RNG 약 2.05)으로 계산하면 r은 약 30% 낮고 1/r은 약 42% 높다. [발표, 판독][추론] 논문의 30%는 r 감소율로 읽히지만 33%가 어떤 계산인지는 어느 자료에도 없다. [미확인]

"이전 설계"는 풀리지 않았다. 발표는 "our older design"(01:40)과 "what our [older] design was"(01:54)라고만 말한다. [발표] 블로그, InfoQ, Network World, Amazon News 영상은 비교 대상을 밝히지 않는다. [블로그][기사] 같은 3:1 조건의 스위치 감소가 45%인데 69%는 그보다 크다. 그래서 "older design"은 Figure 13의 3-tier fat tree와 같은 구성이 아닐 수 있다. [추론]

multipath transport 이름은 어느 자료에도 없다.

- 발표 28:54의 해당 단어를 YouTube 자동 자막과 Whisper small.en이 둘 다 "RRD"로 받아 적었다. [발표]
- 블로그는 "multipath-transport workloads"라고만 쓴다. InfoQ와 Network World는 transport를 언급하지 않는다. [블로그][기사]
- 논문은 multipath transport의 참고문헌으로 [42], [44], [57]을 단다. [논문 §8, p9] [42]는 SRD 논문(Shalev et al., "A Cloud-Optimized Transport Protocol for Elastic and Scalable HPC", IEEE Micro 2020)이다. [논문 참고문헌, p14]
- 그래서 SRD라는 추정은 유지하되 [추론]으로 남긴다.

GPU 범위는 InfoQ만 다룬다.

- InfoQ는 "the default for most new non-GPU AWS data center builds globally"라고 쓰고, GPU 클러스터에는 "UltraServer architecture"를 계속 쓴다고 쓴다. 근거 출처는 밝히지 않는다. [기사]
- 블로그는 고객 이점으로 "machine learning training job"을 든다. GPU 빌드가 대상인지는 말하지 않는다. [블로그]
- 발표는 "most workloads"의 기본값이라고 말한다. 고성능 워크로드에는 과잉 구축을 택할 수 있다고 말한다(04:43). [발표]
- Network World와 Amazon News 영상은 GPU를 언급하지 않는다. [기사][블로그]

## 5. 브리프 수정 목록

| 위치 | 브리프 주장 | 판정 | 근거 |
|---|---|---|---|
| 2.1 첫째 | RNG는 Resilient Network Graphs의 약자이고 aggregation·spine 계층이 없다 [발표] | 일치 | 07:47–07:52 "It stands for resilient network graphs". 슬라이드 제목이 "RNG: ~~Random~~ Resilient network graphs"다. 32:02 "you don't have to deploy a spine" |
| 2.1 둘째 | 2026년 4월부터 신규 데이터센터 대부분의 기본 설계 [블로그] | 일치, 표현 보정 | 블로그 원문은 "By April 2026, quasi-random wiring became the default architecture for most new AWS data centers globally"다. "4월까지 기본값이 됐다"가 원문에 가깝다. Network World는 "since April", InfoQ는 "the default in April 2026"이다. 발표는 "starting earlier this year"(01:13), 슬라이드는 "Default for new fabrics"(21:23)다 |
| 2.1 둘째 | 대상은 non-GPU 빌드다 [기사] | 일치, 단 InfoQ 단독 | InfoQ의 "non-GPU" 문장과 "UltraServer" 문장. 근거 출처가 없다. 블로그, Network World, 발표, Amazon News 영상에는 없다 |
| 2.1 셋째 | 2024년 더블린 실험 패브릭 2개, 이후 스페인·독일 프로덕션 패브릭 [발표] | 수정 | 연도를 보강한다. 2022년 시작, 2024년 더블린 실험 패브릭 2개, 철거, 2025년 프로덕션 2개(스페인, 독일)다(21:23–22:22). 블로그는 더블린의 첫 패브릭이 "at the end of 2024"에 "real production traffic"을 실었고 이어 "two additional deployments"를 했다고 쓴다. InfoQ는 아일랜드·독일·스페인의 "three deployments"라고 쓴다. 발표는 더블린 패브릭을 실험용이라 부르고 철거했다고 말한다. 자료 사이에 서술이 엇갈린다 |
| 2.2 69% | 비교 대상은 "이전 설계" [발표][블로그] | 일치, 보정 | 발표는 "older design"이라고 말한다. 블로그는 비교 대상을 쓰지 않는다. 블로그의 단위는 "routers", 발표는 "switches"다 |
| 2.2 40% | 발표는 달성, 블로그는 전망 [발표][블로그] | 일치 | 발표 01:48 "We are using 40% less power". 블로그 "projects". 대상은 블로그가 "network equipment electricity consumption", 발표 자막이 "in the data center"다. Network World 제목은 "energy costs"로 바꿔 쓴다 |
| 2.2 27% | 논문·블로그에서 못 찾음 [발표] | 일치 | 01:57, 26:55, 슬라이드. 블로그, InfoQ, Network World, 논문 텍스트를 검색해도 없다 |
| 2.2 9–45% | 어느 쪽이 9%인지 미확인 [논문 §1] | 수정, 부분 해소 | §9.4 p12 "The reduction is low for the 1:1 oversub case"이므로 9%는 1:1 쪽이다. InfoQ도 이 범위를 인용한다. 논문 대조 담당이 Figure 14로 확정할 것 |
| 2.2 45% | Figure 13 설정의 스위치 감소 [논문] | 일치 | 발표 24:23–24:35가 같은 수치와 3:1 조건을 말한다 |
| 2.2 30% | 발표는 "최대 1/3", 블로그는 "최대 33% throughput" | 일치 | 24:39 "in some cases up to a third, like for hubs". 블로그 "delivers up to 33% better throughput". Network World는 "up to"를 뺐다 |
| 2.6 첫째 | 발표자는 f가 클수록 현실적인 패턴이라고 본다 [발표] | 일치 | 24:16–24:22 |
| 2.6 셋째 | 발표에는 랜덤 링크 장애 그래프가 있다 [발표] | 일치 | 24:55–25:57. 축과 값은 2절 |
| 2.6 넷째 | 그래프가 랜덤이라 운영 소프트웨어가 더 필요하다 [발표 Q&A] | 일치 | 32:28–32:36 "you need better operational software" |
| 2.7 둘째 | 자막의 "RRD"는 SRD로 추정 [추론] | 확인 불가 | 4절. 두 음성 인식 모두 "RRD"다. 논문은 SRD 논문을 multipath transport 참고문헌으로 인용한다 [논문 §8 p9, p14] |
| 2.7 넷째 | 슬라이싱. 아직 해 보지 않았다 [발표 Q&A] | 일치, 보강 | 33:46–34:43. 경로 우선순위 질문에 대한 답이다. 검토만 했고 만든 것은 없다고 말한다 |
| 2.7 다섯째 | 고성능 워크로드에는 fat-tree를 과잉 구축하는 길도 있다 [발표] | 수정, 표현 | 04:33–04:49의 원문은 "overbuild the fabric"이다. "fat-tree"라는 단어는 없다. tree의 약점을 다루는 문맥이라 fat tree를 가리킨다고 읽을 수는 있다 [추론]. 발표자는 비싸다고 덧붙인다 |

범위 밖이지만 2.3–2.5절의 [발표] 항목도 확인했다.

| 위치 | 브리프 주장 | 판정 | 근거 |
|---|---|---|---|
| 2.3 | 전원 없는 수동 광학 장치, 내부 배선은 결정적이고 모두 같다 | 일치 | 10:17–10:23, 30:28–30:34 |
| 2.3 | 무작위성은 ToR–r-port, c-port–c-port 두 곳 | 일치 | 30:55–31:34 |
| 2.3 | ShuffleBack은 같은 방의 ToR끼리 연결한다 | 일치 | 12:15–12:42 |
| 2.4 | 현실적인 규모에서는 ℓ=1 | 일치, 간접 | 15:06–15:17 "for most realistic fabric sizes ... You are not going to need an outer outer ring". 레벨 수를 직접 말하지는 않는다 |
| 2.4 | flow 단위 5-tuple 해싱, 복제 아님 | 일치 | 15:51–16:07 |
| 2.4 | point 순서 OR → IR → WP1 → WP0 → t | 일치 | 16:25–16:36 |
| 2.4 | 발표는 20–100배 | 일치 | 14:06. 블로그는 "20 to 80 times" [블로그] |
| 2.4 | 경로 길이 3과 4, 최악 약 log_d n, 2만 근처에서 5 | 일치 | 28:41–30:04 |
| 2.4 | 단일 경로 transport는 길이 차이를 겪지 않는다 | 일치 | 29:03–29:15. TCP를 예로 든다 |
| 2.5 | 발표는 n, d, p 셋만 언급한다 | 일치 | 19:02–19:19 |

## 6. 자료끼리 어긋나는 곳

- 증설. 블로그는 "When a new rack arrives, a technician plugs its router into an available port on the local ShuffleBox. No rewiring elsewhere."라고 쓴다. [블로그] 발표는 증설 때 c-port 사이 연결을 바꾼다고 말한다(32:38). [발표] 브리프 2.3도 c-port 재배치를 적는다. 블로그 문장은 방 단위 증설의 재배치를 빼고 랙 추가만 설명한다. [추론] Phase 2-4의 재배치 측정은 논문과 발표를 근거로 삼는다.
- 스프레이. InfoQ가 인용한 Reddit 댓글은 스프레이를 패킷 복제("packet copies")로 설명한다. [기사] 발표는 복제가 아니라 flow 단위 해싱이라고 분명히 말한다(15:51). [발표]
- 독립 경로 수. 블로그는 "nearly twice as many independent paths ... as standard shortest-path routing techniques"라고 쓴다. [블로그] 발표 그래프로는 64-shortest의 약 2배, 8-shortest의 10배 이상이다. [발표, 판독] 블로그의 "standard shortest-path"가 무엇인지는 쓰여 있지 않다.
- 장애 단위. 블로그의 "loss of 1% of routers results in a roughly 1% capacity loss"는 라우터 장애다. [블로그] InfoQ와 Network World도 같은 문장을 옮긴다. [기사] 발표 슬라이드는 링크 장애다. [발표] 라우터 장애 그래프는 어느 자료에도 없다.
- InfoQ는 ShuffleBox가 "add no latency, consume no power, and introduce no failure mode"라고 쓴다. [기사] 다른 자료에는 없는 주장이다. 광섬유 경로가 길어지는 만큼 전파 지연은 생긴다. [추론]

## 7. 남은 미확인

찾아봤지만 확인하지 못한 것:

- 장애 그래프의 토폴로지 크기(n, d, 포트, 서버 수), 설계 oversubscription, fat tree 구성, 시행 수, 음영의 통계량, "ideal"의 정의, 장애 대상 링크의 범위, 활성 비율 f. 슬라이드와 발언에 없다. 2.4절의 추정은 모두 [추론]이다.
- 69%·40%·27%의 비교 대상인 "older design"의 구성. 다섯 자료(발표, 블로그, InfoQ, Network World, Amazon News 영상) 모두 설명하지 않는다.
- 27%가 어떤 비용(장비, 광학 부품, 설치)인지.
- 30%와 33%의 관계.
- multipath transport의 이름.
- non-GPU 범위의 1차 출처. InfoQ만 쓴다.
- Q&A 28:35에서 언급한 홉 수 변동 그래프. 영상에 슬라이드가 나오지 않는다. 논문 Figure 9–10(multipath transport 처리량, block storage)과 같은 그림일 수 있다. [추론]
- 발표 날짜(일)와 슬라이드 PDF 공개 여부. nanog.org 접근에 실패했다.

찾아보지 않은 것:

- InfoQ가 인용한 Reddit 토론 원문.
- James Hamilton의 Perspectives 글(https://perspectives.mvdirona.com/2026/06/flat-datacenter-networks-at-scale/)과 Fierce Network 기사. 검색 결과에만 보였고 열지 않았다.
- 같은 내용의 다른 학회 발표가 있는지.

## 8. 다시 만드는 법

시스템의 yt-dlp 2025.12.08은 403으로 실패했다. `uvx`로 받은 yt-dlp 2026.12.06에 node JS 런타임을 붙이니 받아졌다. 자막은 처음에 429가 나서 `--sleep-subtitles`를 붙였다.

```sh
cd sources/talk
Y='uvx --from yt-dlp[default]@latest yt-dlp --js-runtimes node'
$Y -f 'bv[height<=720][vcodec^=avc1]+ba[ext=m4a]' --merge-output-format mp4 -o 'nanog-rng-mahajan.%(ext)s' https://www.youtube.com/watch?v=AVKZmklWsAQ
$Y --skip-download --write-auto-subs --sub-langs en-orig --sub-format vtt --sleep-subtitles 5 -o 'nanog-rng-mahajan.%(ext)s' https://www.youtube.com/watch?v=AVKZmklWsAQ
$Y -f 'bv[height=1080][vcodec^=avc1]' --download-sections '*24:50-26:05' -o 'nanog-rng-mahajan.1080p-failure-slide.%(ext)s' https://www.youtube.com/watch?v=AVKZmklWsAQ
ffmpeg -i nanog-rng-mahajan.mp4 -vf fps=1/10 frames/every10s/t_%04d.png
ffmpeg -ss 1490 -to 1565 -i nanog-rng-mahajan.mp4 -vf fps=1/3 frames/fail/f_%03d.png
ffmpeg -ss 20 -i nanog-rng-mahajan.1080p-failure-slide.mp4 -frames:v 1 -vf crop=1260:705:660:165 slides/2510-failures-degrade-gracefully.png
```

- 720p 영상에서 슬라이드 영역은 `crop=840:470:440:110`, 1080p에서는 `crop=1260:705:660:165`다.
- `frames/`(10초 간격 210장, 장면 전환 17장, 장애 구간 3초 간격 25장)는 gitignore 대상이다.
- 2.2절의 판독은 일회용 Pillow 스크립트로 했다. 색으로 선과 음영을 가르고, 2.2절의 격자선 픽셀 위치로 값을 환산했다. 스크립트는 저장소에 넣지 않았다.
- 기사 사본은 `curl`로 HTML을 받아 `w3m -dump`로 텍스트로 바꾼 뒤 본문만 남겼다. 각 파일 첫 줄에 URL이 있다.
