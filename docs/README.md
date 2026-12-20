# AI 패브릭 연구 가이드

[graph-fabric-lab](../README.md) · [논문 PDF](../paper/main.pdf) · [LaTeX 소스](../paper/) · [v1.4.0 릴리스](https://github.com/restack/graph-fabric-lab/releases/tag/v1.4.0) · [논문 주장별 근거](../paper/CLAIMS.md) · [실험 설정과 실행 기록](experiments/README.md) · [발표 자료 52장](https://restack.github.io/graph-fabric-lab/slides/)

**스위치를 줄여도 학습 통신이 빨리 끝날까?** GPU 20,480개와 81,920개 설계에서 레일별 RNG는 [균형 배선한 Clos](topologies/rail-fat-tree.md)보다 스위치를 **27.6%** 적게 썼다. 400G NIC와 4×100G 패브릭 배선을 시뮬레이션한 결과, 양쪽에 REPS를 적용하면 RNG의 작업 완료 시간이 **31~63% 길었다**. 두 규모에서 Ring과 MoE 모두 Clos 대비 평균 완료 시간 1.15배 이내에 든 방식은 작업별 수요를 미리 아는 가중치 방식뿐이었다 [측정].

[v1.4.0 논문](../paper/main.pdf)은 **26쪽, 그림 8개, 표 17개**다. §6.8과 [그림 8](../paper/figures/fig8-forwarding.pdf)은 같은 배선에서 첫 홉의 가중치, 슬롯 수, 중간 스위치의 분할을 바꾸면 패킷 완료 시간이 어떻게 달라지는지 보여 준다. [부록 E](../paper/sections/15-forwarding.tex)에는 최소 그룹 폭 증명과 표 16·17을 실었다.

[발표 자료 36~39장](https://restack.github.io/graph-fabric-lab/slides/#/35)에서는 첫 홉만 조정했을 때의 한계와 균등 슬롯 수에 따른 완료 시간 차이를 설명한다. 38장의 비교 기준은 같은 배선과 수요에서 모든 단계의 가중치를 최적화한 RNG다. 웹에서 `S`를 누르면 발표자 노트가 열린다.

[v1.3.0 논문](https://github.com/restack/graph-fabric-lab/releases/download/v1.3.0/graph-fabric-lab-v1.3.0.pdf)은 23쪽이다. §5.4와 표 14에서 400G 포트를 100G 레인 네 개로 나눈 배선의 유체 용량을 검증했다. §6.7과 [그림 7](../paper/figures/fig7-breakout.pdf)은 같은 400G NIC를 쓴 RNG와 Clos의 완료 시간을 비교한다. [부록 D](../paper/sections/14-wiring.tex)의 표 15는 작업별 NIC당 유효 전송률을 보여 준다.

[v1.2.0 논문](https://github.com/restack/graph-fabric-lab/releases/download/v1.2.0/graph-fabric-lab-v1.2.0.pdf)은 **20쪽**이며 P3-U14부터 U19까지의 연구를 담았다. 그림 5는 네 가지 전송 방식을 같은 기준으로 비교하고 부록 C의 표 12·13은 시드별 시간 비율의 평균과 범위를 보여 준다. [v1.1.0 PDF](https://github.com/restack/graph-fabric-lab/releases/download/v1.1.0/graph-fabric-lab-v1.1.0.pdf)는 P3-U13까지 담은 17쪽 판이다.

## v1.3.0 · 같은 스위치 수로 물리 배선도 가능한가?

[P3-U20](../phase3/notes/u20.md)에서 [ShuffleBox 배선](topologies/rng-shufflebox.md)을 직접 생성했다. 원 논문의 예처럼 **400G 패브릭 포트 하나를 100G 레인 네 개로 분할**하면 레일당 147대와 291대에서 [검사한 순열 135건](../phase3/notes/u20h.md) 모두를 용량 1 이내로 보낼 수 있었다. 8개 레일에서 스위치 수는 각각 1,176대와 2,328대다. 같은 400G 포트 네 개를 묶는 별도 가정에서는 두 설계 모두 반례가 나왔다 [측정].

| GPU | 4×100G 배선에서 검사한 수요 | 그중 새 시드 | 새 시드의 LP 분할 최대 부하 평균 [최소, 최대] |
|---:|---:|---:|---:|
| 20,480 | 69건 | 36건 | 0.934 [0.919, 0.974] |
| 81,920 | 66건 | 36건 | 0.940 [0.930, 0.967] |

수요마다 LP로 분할을 정했다. 균등 분할은 135건 모두에서 링크 용량을 넘었다. 실제 장비가 스위치당 패브릭 레인 184개 또는 368개를 지원하는지는 미확인이다. 100G 레인 하나에 고정된 흐름은 400G NIC 속도의 25%까지만 쓸 수 있다. 표본 밖의 순열에 대한 보장은 없다. v1.2.0의 패킷 실험은 논리 정규 그래프를 사용했다 [측정, 추론].

[400G 포트 네 개씩을 묶은 별도 실험](../phase3/notes/u20.md)에서는 스위치를 늘렸다. 레일당 160대는 24개 배선의 144건을 모두 통과했다. 301대에서는 [고정 설계 검증](experiments/p3u20-fixed-confirmation.md)에 사용한 24개 배선 중 3개에서 과부하가 증명됐고, 그중 하나는 어떤 경로를 써도 용량을 넘는다 [측정].

[같은 수요 30개 비교](../phase3/figures/p3u20-matched.svg) · [포트 단위 그림](../phase3/figures/p3u20-port-units.svg) · [실험 설정과 원자료](experiments/p3u20-breakout.md)

## 4×100G 배선에서 패킷을 분산하면 충분한가?

[P3-U21](../phase3/notes/u21.md)은 물리 RNG, 논리 RNG, Clos의 NIC를 모두 400G로 맞추고 126건을 새로 시뮬레이션했다. 두 규모 모두 **수요별 LP 가중치(oracle)**만 Ring과 MoE의 평균 완료 시간 비율을 각각 1.15 이내로 유지했다. 8개 레일 중 하나를 시뮬레이션했다. 가중치 계산과 설치 시간은 제외했다. 시드 3개에서 물리 RNG와 Clos를 짝지어 나눈 뒤 평균했다. 균등 분산과 oracle은 균등 Clos, REPS는 REPS Clos를 기준으로 썼다 [측정].

| GPU | 작업 | 균등 | oracle | REPS |
|---:|---|---:|---:|---:|
| 20,480 | Ring | 1.756 | 0.993 | 1.635 |
| 20,480 | MoE | 1.545 | 0.951 | 1.312 |
| 81,920 | Ring | 1.738 | 0.991 | 1.613 |
| 81,920 | MoE | 1.471 | 0.951 | 1.308 |

별도 재배정 순열 6개의 랙 간 연결 38,400개에서 한 경로에 고정하면 100 Gb/s를 넘은 연결이 없었다. 균등, REPS, 수요별 LP를 각각 적용했을 때는 38,400개가 모두 넘었다. 그래도 oracle의 작업 완료 시간은 균등 Clos보다 20,480 GPU에서 평균 17.4%, 81,920 GPU에서 평균 16.5% 길었다. 여러 레인을 쓸 수 있다는 사실만으로 임의의 작업에서 Clos와 비슷한 완료 시간을 보장할 수 없다 [측정, 추론].

[시드별 수치와 절대 전송률](../phase3/notes/u21-data.md) · [20,480 기록](experiments/p3u21-packets-20480.md) · [81,920 기록](experiments/p3u21-packets-81920.md) · [링크별 큐와 검산](routing/htsim.md)

## v1.4.0 · 첫 스위치만 조정하면 되는가?

[첫 홉 최적화](../phase3/notes/u22.md)에서는 출발지에서 분할을 다시 계산하더라도 중간 스위치가 허용 레인마다 같은 비율로 보내면 135개 순열 모두에서 용량이 부족했다. 이 중 같은 [재배정 순열 6건을 패킷으로 비교](../phase3/notes/u22d.md)하면 첫 홉만 조정한 표는 U21 전체 LP 대비 20,480 GPU에서 평균 9.90%, 81,920 GPU에서 14.96% 더 걸렸다 [측정].

81,920 GPU에서 128개라는 제약을 두 가지로 나누면 결과가 달라진다. 두 구성 모두 중간 분할을 조정했다. 같은 세 순열에서 가중치 계산과 설치 시간을 제외하고 완료 시간을 비교했다 [측정].

| 첫 홉 | 유체 부하 | 패킷 완료 시간의 세 시드 평균 |
|---|---|---|
| [가중치를 주는 이웃 최대 128개](../phase3/notes/u22b.md) | 1 이하 | 전체 LP보다 0.56%, 균등 Clos보다 17.17% 길었다 |
| [이웃 번호순으로 처음 128개 경로에 한 슬롯씩 배정](../phase3/notes/u22d.md) | 1.125 | 전체 LP보다 23.73%, 균등 Clos보다 44.13% 길었다 |

첫 구성은 출발지와 중간 스위치에서 모두 2¹⁶ 배율의 가중치를 썼다. [같은 비율을 동일 확률 슬롯으로 표현](../phase3/notes/u22-hardware.md#42-중간-행을-줄이면-저장-항목도-그만큼-줄어드는가)하려면 첫 홉과 중간 홉 각각 가장 넓은 행에 65,000개 넘는 슬롯이 필요하다. 두 번째 구성은 첫 홉 128슬롯, 중간 홉 최대 5슬롯으로 표현할 수 있다. [최적 최대 부하 1.125](../phase3/notes/u22c.md)는 첫 홉의 슬롯 제한에서 나온다. 완료 시간은 경로를 고르는 방법에 따라 달라질 수 있다 [측정, 추론].

같은 이웃 후보를 고정하고 [중간 행 변경 수도 줄인 표](../phase3/notes/u22g.md)는 첫 번째 표보다 중간 변경 행이 평균 32.24% 적었다. 레인 단위로 센 전체 항목은 5.29% 줄었고 이 구성에서는 스위치 291대 모두에서 중간 분할을 바꿨다. 패킷 완료 시간은 U21 전체 LP보다 평균 1.75%, 균등 Clos보다 18.55% 길었다. 세 순열의 결과이며 실제 장비의 설치 시간과 동시 포트 지원은 확인하지 않았다 [측정, 미확인].

[32비트 나머지 연산의 영향](../phase3/notes/u22-modulo.md)을 따로 계산했다. 스위치마다 균등하고 독립적인 해시를 가정하면 이웃과 중간 행을 함께 제한한 세 표에서 가장 바쁜 레인의 여유는 약 0.018~0.020%다. 실제 패킷 시간은 정해진 해시 순서를 쓰는 시뮬레이터로 측정했다 [측정, 추론].

[첫 홉과 중간 가중치의 작동 방식](routing/spraypoint.md) · [정수 변환과 유체 용량](routing/splits.md) · [장비의 지원 범위](../phase3/notes/u22-hardware.md)

## v1.2.0 · 100G 논리 그래프의 패킷 시간은 어떻게 비교했나?

100G NIC를 쓴 8개 레일 중 한 레일에서 ring all-reduce와 MoE all-to-all을 실행했다. 모든 패킷을 MTU 한 개로 환산하고 가장 바쁜 NIC의 전송 시간을 1로 놓았다. 마지막 패킷이 짧으면 [실제 직렬화 하한](../phase3/notes/u21.md)은 조금 더 작다. 표는 규모와 작업별로 세 시드 평균을 구한 뒤 네 평균의 최솟값과 최댓값을 표시한다 [측정].

| 패브릭과 전송 방식 | NIC 기준 시간 대비 완료 시간 |
|---|---:|
| RNG · 작업별 LP 가중치(oracle) | 1.01–1.13배 |
| Clos · 적응형 분할(REPS) | 1.17–1.39배 |
| Clos · 균등 분할 | 1.18–1.45배 |
| RNG · 균등 분할 | 1.71–1.77배 |

[기존 측정](../phase3/notes/u11.md)에 [Clos REPS](../phase3/notes/u17.md)를 추가해도 판정은 같았다. 같은 시드에서 RNG와 Clos의 완료 시간을 나눠 평균했을 때, 두 작업 모두 1.15배 이내로 끝난 RNG는 oracle뿐이었다. oracle은 트래픽을 미리 알며 가중치 계산·설치 시간은 측정에서 제외했다. 이 비교에서는 Clos에만 REPS를 적용했으므로 차이 전체를 토폴로지 효과로 해석할 수 없다.

[규모별 NIC 기준 대비 완료 시간](routing/htsim.md) · [시드별 짝비 계산](routing/splits.md) · [균등 분할 Clos 기준 그림](readme/rail-packet-times.svg) · [스위치 수 검증](../phase3/notes/u8.md)

## v1.2.0에서 검증한 후속 질문

- **[작업 배치가 바뀌어도 가중치를 재사용할 수 있나?](../phase3/notes/u15.md)** GPU 4,096개에서 다른 배치의 가중치를 쓰면 균등 분할 대비 ring은 1.58배, MoE는 1.56배 걸렸다.
- **[현재 배치의 가중치는 얼마나 거칠게 반올림해도 되나?](../phase3/notes/u16.md)** 정수 배율을 2¹⁶에서 2⁷ 또는 2⁶으로 낮췄을 때 시드별 시간 비율의 평균은 최대 1.0125였다.
- **[GPU 랙의 1:1 대역폭을 보장할 수 있나?](../phase3/notes/u14.md)** 고정 그래프 5개에서 각 랙 쌍의 수요를 지정 경로 8개로 균등하게 나누는 유체 모델로 증명했다. 시험한 규모 중 외부 중계점은 GPU 랙 20개까지, 내부 중계점은 16개까지 가능했다.
- **[나머지 랙은 왜 과부하가 생겼나?](../phase3/notes/u18.md)** GPU 랙 16개에서 Spraypoint로 과부하가 생긴 25건 모두 경로 제약을 풀면 통과했다. 외부 중계점의 링크에는 여유가 없었다.
- **[시뮬레이터는 원본과 얼마나 일치하나?](../phase3/notes/u19.md)** 호스트 1,024개 fat tree에서 비교 가능한 네 조건의 마지막 흐름 완료 시간은 평균 차이가 1% 미만이었다. 왕복 시간 상수에는 1 ps 차이가 남았다.

## v1.1.0에서 확인한 범위

### 왜 레일별 RNG의 스위치를 늘렸나?

레일당 142·282대 설계는 [추가 순열](experiments/p3u8-crossover-audit.md)에서 과부하가 생겼다. 논리 정규 그래프를 147·291대로 늘린 뒤에는 검사한 표본을 모두 통과했다. [Clos 배선과 스위치 수](topologies/rail-fat-tree.md)에서 두 규모의 절감률을 계산한 과정을 볼 수 있다 [측정].

### 모든 레일을 하나의 RNG로 연결하면?

- **GPU 131,072개**에서 스위치 4,176대로 [무작위 표본](experiments/p3u8-resume-131072.md)을 통과했다. 비교 대상인 이상적 Clos는 5,120대다. [적대적 순열](experiments/p3u12-adversarial-131072.md) 9개 중 7개가 통과했고 2개는 최적성을 확인하지 못해 판정이 미결이다 [측정].
- **GPU 262,144개**에서는 128포트 RNG의 첫 LP가 [재실행](experiments/p3u8-resume-262144.md)에서도 1시간 안에 수렴하지 않았다. 이 규모의 용량 판정은 열려 있다 [측정].

### 우선순위 흐름 제어(PFC)에서 왜 멈췄나?

GPU 1,024개로 실행한 첫 시드에서 채널 7개가 1 ms 내내 서로를 기다렸다. 같은 입력을 다시 실행해 그다음 1 ms를 본 사후 관측에서는 두 번째 시드에서도 채널 6개가 순환을 이뤘다. 세 번째 시드의 저속 쌍은 원인이 불분명하다. 관측 구간이 유한해 영구 교착인지는 판정할 수 없다. [큐 분석](routing/htsim.md)과 [실험 기록](../phase3/notes/u13.md)은 사전에 정한 구간과 사후 관측을 구분한다 [측정].

## 직접 확인하기

저장소 루트에서 [uv](https://docs.astral.sh/uv/)로 실행한다. 첫 명령은 AWS 논문의 Figure 14에 해당하는 스위치 수를 계산한다. 두 번째 명령은 Git 이력이 있는 저장소에서 두 규모의 Clos REPS 판정을 저장 기록으로 검증한다. 패킷 시뮬레이션을 다시 돌릴 필요가 없다.

```sh
uv run --frozen rnglab run \
  experiments/u5-figure14.yaml
uv run --frozen pytest -q \
  tests/test_p3u17_clos_reps.py
```

- **계산 결과**는 [Figure 14](../phase1/figures/u5-figure14.svg)와 출력된 실행 디렉터리의 `config.yaml`, `run.log`, `result.json`에서 본다. 패킷 실험은 [uet-htsim 빌드](../third_party/uet-htsim/README.md)가 필요하다. 물리 배선의 패킷 실험에는 [별도 빌드](../third_party/uet-htsim/breakout/README.md)도 필요하다.
- **P3-U21 저장 결과**는 `uv run --frozen python scripts/p3u21_verify.py`로 재검산한다. `--tsv`는 시드별 수치를, `--rts`는 제어 패킷으로 누적 ACK가 하나 더 잡힌 두 연결의 시각을 출력한다.
- **P3-U22 패킷 비교**는 전체 Git 이력과 저장된 결과만으로 확인할 수 있다. `uv run --frozen python scripts/p3u22d_report.py --check`로 [첫 홉 제약](../phase3/notes/u22d.md)을 검사한다. 같은 명령에 `--sparse`를 추가하면 [중간 행 변경 수를 줄인 구성](../phase3/notes/u22f.md)을, `--joint`를 추가하면 [이웃 수도 제한한 구성](../phase3/notes/u22g.md)을 검사한다.
- **발표 자료 39쪽**의 [가중치 항목 수](../phase3/notes/u22-packet-members.tsv)는 `uv run --frozen python scripts/p3u22_members.py --check`로 확인한다. 새로 복제한 저장소에 기준 가중치가 없으면 선형계획 6개를 다시 풀기 때문에 몇 분이 걸릴 수 있다.
- **LP 재개**는 `tier_crossover`와 `adversarial_audit`에서 지원한다. 이전 실행의 `lp/`가 로컬에 남아 있으면 `--resume-from`에 그 상위 실행 디렉터리를 지정한다. [131,072 GPU 재개 예시](experiments/p3u8-resume-131072.md)와 [적대적 순열 재개 예시](experiments/p3u12-adversarial-131072.md)를 참고한다.
- **P3-U22 통합 검증**에서는 로컬 체크포인트를 포함해 테스트 2,524건과 게이트 387/412건이 통과했다. 새 검사 9건은 모두 통과했고 [기존 미통과 25건](research-gates-analysis.md)의 측정값과 목표도 v1.3.0과 같다.
- **버전별 검증**에는 `uv run --frozen pytest -q`와 `uv run --frozen python scripts/gates.py`를 쓴다. 로컬 체크포인트가 있는 환경에서 P3-U21 통합 후 테스트 2,075건과 게이트 378/403건이 통과했다. U21의 기록 검사는 6건 모두 통과했다. [미통과 25건](research-gates-analysis.md)은 U20과 v1.2.0 때의 측정값·목표와 같고 전체 게이트 종료 코드는 1이다. 로컬 자료에 따라 검사 수가 달라질 수 있다 [측정].
- **[v1.4.0 릴리스](https://github.com/restack/graph-fabric-lab/releases/tag/v1.4.0)**에서 [논문 PDF](https://github.com/restack/graph-fabric-lab/releases/download/v1.4.0/graph-fabric-lab-v1.4.0.pdf), [발표 자료 52장](https://github.com/restack/graph-fabric-lab/releases/download/v1.4.0/graph-fabric-lab-v1.4.0-slides.pdf), [발표 원본과 노트](https://github.com/restack/graph-fabric-lab/releases/download/v1.4.0/graph-fabric-lab-v1.4.0-slides.tar.gz), [LaTeX 소스](https://github.com/restack/graph-fabric-lab/releases/download/v1.4.0/graph-fabric-lab-v1.4.0-tex.tar.gz), [SHA-256 체크섬](https://github.com/restack/graph-fabric-lab/releases/download/v1.4.0/SHA256SUMS)을 받을 수 있다. [연구 태그](https://github.com/restack/graph-fabric-lab/tree/v1.4.0)에는 실험 설정 101개와 이전 발표 자료가 들어 있다. 새 발표 자료를 편집하려면 별도 발표 원본을 받는다. [v1.3.0 대비 변경 사항](https://github.com/restack/graph-fabric-lab/compare/v1.3.0...v1.4.0)
- **v1.3.0 릴리스 자료**에는 [논문 PDF](https://github.com/restack/graph-fabric-lab/releases/download/v1.3.0/graph-fabric-lab-v1.3.0.pdf), [발표 자료 48쪽](https://github.com/restack/graph-fabric-lab/releases/download/v1.3.0/graph-fabric-lab-v1.3.0-slides.pdf), [LaTeX 압축 파일](https://github.com/restack/graph-fabric-lab/releases/download/v1.3.0/graph-fabric-lab-v1.3.0-tex.tar.gz), [SHA-256 체크섬](https://github.com/restack/graph-fabric-lab/releases/download/v1.3.0/SHA256SUMS)이 있다. [v1.3.0 발표 원본](https://github.com/restack/graph-fabric-lab/tree/v1.3.0/slides)에는 당시 발표자 노트가 있다. [인용 정보](https://github.com/restack/graph-fabric-lab/blob/v1.3.0/CITATION.cff)와 [v1.2.0 대비 변경 내역](https://github.com/restack/graph-fabric-lab/compare/v1.2.0...v1.3.0)도 확인할 수 있다.
- **기록 추적**에는 [판정 변경 이력](../decisions.tsv), [공개 전후 커밋 대응표](commit-map.tsv), [진행 현황](status.md)을 쓴다.

## 주제별로 읽기

- [토폴로지와 라우팅 색인](topologies/README.md) · [RNG 그래프](topologies/rng-random-regular.md) · [레일별 Clos](topologies/rail-fat-tree.md)
- [Spraypoint](routing/spraypoint.md) · [최단 경로](routing/shortest-path.md) · [경로별 가중치](routing/splits.md) · [패킷 시뮬레이션](routing/htsim.md)
- [출처 대조](../phase0/README.md) · [AWS 논문 재현](../phase1/README.md) · [장애와 증설](../phase2/README.md) · [AI 학습 패브릭](../phase3/README.md)
