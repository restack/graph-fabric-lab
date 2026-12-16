# AI 패브릭 연구 가이드

[graph-fabric-lab](../README.md) · [논문 PDF](https://github.com/restack/graph-fabric-lab/releases/download/v1.1.0/graph-fabric-lab-v1.1.0.pdf) · [LaTeX 소스](https://github.com/restack/graph-fabric-lab/releases/download/v1.1.0/graph-fabric-lab-v1.1.0-tex.tar.gz) · [v1.1.0 릴리스](https://github.com/restack/graph-fabric-lab/releases/tag/v1.1.0) · [논문 주장별 근거](../paper/CLAIMS.md) · [실험 설정과 실행 기록](experiments/README.md) · [발표 자료](https://restack.github.io/graph-fabric-lab/slides/)

**스위치를 줄여도 학습 통신이 빨리 끝날까?** GPU 20,480개와 81,920개를 연결하는 두 설계에서 레일별 RNG는 균형 배선한 Clos보다 스위치를 각각 **27.6%** 적게 썼다. 한 레일에서 ring all-reduce와 MoE all-to-all을 시뮬레이션했을 때, RNG의 완료 시간은 작업별 가중치를 적용하면 Clos의 **0.70–0.96배**, 균등 분할하면 **1.21–1.50배**였다 [측정].

<img src="readme/rail-packet-times.svg" width="100%" alt="균등 분할 Clos 대비 RNG 완료 시간. GPU 20,480개에서 작업별 가중치와 균등 분할은 ring 0.961배와 1.464배, MoE 0.764배와 1.293배다. 81,920개에서는 ring 0.959배와 1.500배, MoE 0.699배와 1.211배다.">

각 점은 같은 시드에서 측정한 RNG 완료 시간을 Clos 완료 시간으로 나눈 뒤 세 시드에 걸쳐 평균을 낸 값이다. 1보다 작으면 RNG가 먼저 끝났다. 8개 레일 중 하나만 측정했고, Clos에는 균등 분할을 썼다. RNG의 작업별 가중치는 트래픽 행렬을 미리 알고 계산했다. 가중치 계산·설치 시간은 제외했다.

[스위치 수 검증](../phase3/notes/u8.md) · [시드별 완료 시간](../phase3/notes/u11.md) · [분할 방식 비교](routing/splits.md)

## v1.1.0에서 확인한 범위

### 왜 레일별 RNG의 스위치를 늘렸나?

레일당 142·282대 설계는 [추가 순열](experiments/p3u8-crossover-audit.md)에서 과부하가 생겼다. 147·291대로 늘린 뒤에는 검사한 표본을 모두 통과했다. [Clos 배선과 스위치 수](topologies/rail-fat-tree.md)에서 두 규모의 절감률을 계산한 과정을 볼 수 있다 [측정].

### 모든 레일을 하나의 RNG로 연결하면?

- **GPU 131,072개**에서 스위치 4,176대로 [무작위 표본](experiments/p3u8-resume-131072.md)을 통과했다. 비교 대상인 이상적 Clos는 5,120대다. [적대적 순열](experiments/p3u12-adversarial-131072.md) 9개 중 7개가 통과했고 2개는 최적성을 확인하지 못해 판정이 미결이다 [측정].
- **GPU 262,144개**에서는 128포트 RNG의 첫 LP가 [재실행](experiments/p3u8-resume-262144.md)에서도 1시간 안에 수렴하지 않았다. 이 규모의 용량 판정은 열려 있다 [측정].

### 우선순위 흐름 제어(PFC)에서 왜 멈췄나?

GPU 1,024개로 실행한 첫 시드에서 채널 7개가 1 ms 내내 서로를 기다렸다. 같은 입력을 다시 실행해 그다음 1 ms를 본 사후 관측에서는 두 번째 시드에서도 채널 6개가 순환을 이뤘다. 세 번째 시드의 저속 쌍은 원인이 불분명하다. 관측 구간이 유한해 영구 교착인지는 판정할 수 없다. [큐 분석](routing/htsim.md)과 [실험 기록](../phase3/notes/u13.md)은 사전에 정한 구간과 사후 관측을 구분한다 [측정].

## 직접 확인하기

저장소 루트에서 [uv](https://docs.astral.sh/uv/)로 실행한다. 첫 명령은 AWS 논문의 Figure 14에 해당하는 스위치 수를 계산한다. 두 번째 명령은 131,072 GPU의 적대적 순열 실험에 대한 회귀 테스트를 실행한다. 저장된 기록에서 9개 검사가 모두 통과하고 설계 판정은 미결로 유지되는지도 확인한다.

```sh
uv run --frozen rnglab run \
  experiments/u5-figure14.yaml
uv run --frozen pytest -q \
  tests/test_p3u12_adversarial.py
```

- **계산 결과**는 [Figure 14](../phase1/figures/u5-figure14.svg)와 출력된 실행 디렉터리의 `config.yaml`, `run.log`, `result.json`에서 본다. 패킷 실험은 [uet-htsim 빌드](../third_party/uet-htsim/README.md)가 필요하다.
- **LP 재개**는 `tier_crossover`와 `adversarial_audit`에서 지원한다. 이전 실행의 `lp/`가 로컬에 남아 있으면 `--resume-from`에 그 상위 실행 디렉터리를 지정한다. [131,072 GPU 재개 예시](experiments/p3u8-resume-131072.md)와 [적대적 순열 재개 예시](experiments/p3u12-adversarial-131072.md)를 참고한다.
- **버전별 검증**에는 `uv run --frozen pytest -q`와 `uv run --frozen python scripts/gates.py`를 쓴다. [v1.1.0](https://github.com/restack/graph-fabric-lab/tree/v1.1.0)은 소프트웨어 테스트 723건을 모두 통과했다. 연구·소프트웨어 게이트는 290건 중 266건을 통과했다. 게이트는 [미통과 24건](research-gates-analysis.md) 때문에 종료 코드 1을 반환한다 [측정].
- **기록 추적**에는 [판정 변경 이력](../decisions.tsv), [공개 전후 커밋 대응표](commit-map.tsv), [진행 현황](status.md)을 쓴다. 실험 목록과 진행 현황에는 릴리스 이후 작업도 포함된다.

## 주제별로 읽기

- [토폴로지와 라우팅 색인](topologies/README.md) · [RNG 그래프](topologies/rng-random-regular.md) · [레일별 Clos](topologies/rail-fat-tree.md)
- [Spraypoint](routing/spraypoint.md) · [최단 경로](routing/shortest-path.md) · [경로별 가중치](routing/splits.md) · [패킷 시뮬레이션](routing/htsim.md)
- [출처 대조](../phase0/README.md) · [AWS 논문 재현](../phase1/README.md) · [장애와 증설](../phase2/README.md) · [AI 학습 패브릭](../phase3/README.md)
