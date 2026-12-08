# u7-shufflebox

- 논문 대상: §6 ShuffleBox 그래프의 스펙트럴 갭 주장. ShuffleBox 제약 그래프가 무작위 그래프와 같은 갭을 갖는다는 주장과 부록 B의 편향 배선을 본다 [논문 §6, p.6–7; 부록 B, p.18]
- 토폴로지와 라우팅: [ShuffleBox](../topologies/rng-shufflebox.md) 대 같은 n, d, seed의 [random regular](../topologies/rng-random-regular.md). [Spraypoint](../routing/spraypoint.md)는 p=4, 16, h=2
- 트래픽: 없음
- 솔버: 없음. 스펙트럴 갭, 지름, 경로 길이, 레벨 크기
- 게이트: [`scripts/gate_units/u7.py`](../../scripts/gate_units/u7.py). plant 제약(포트 수, 커넥터 7개 한도, 차수 회계), L과 S2 비교표, 차수로 나눈 스펙트럴 갭 λ/2√(d̄−1)이 random regular와 0.05 안
- 보고와 노트: [U7 노트 3절 열린 구성 선택](../../phase1/notes/u7.md#3-논문이-열어-둔-구성-선택), [5.1절 제약](../../phase1/notes/u7.md#51-제약), [5.2절 비교](../../phase1/notes/u7.md#52-ln1000-d64과-s2n256-d16-비교)

기본값은 방 10개, xor 박스 배선, 필요한 만큼의 패널, α = 1이다. 나머지 case는 transpose 배선, 여유 r-port 25%, α = 0.5, S2를 바꿔 본다. L에서 ShuffleBox 평균 차수는 61.97이다. 병렬 경로와 자기 루프로 uplink의 약 3%가 논다 [측정]. 차수로 나눈 갭은 0.968 대 0.969로 같다 [측정].

<!-- generated:start -->

## 설정

`experiments/u7-shufflebox.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `u7-shufflebox` |
| `kind` | `shufflebox_compare` |
| `seeds` | `[1, 2, 3]` |
| `h` | `2` |
| `ps` | `[4, 16]` |
| `cases` | 아래 `cases` 표, 6행 |

`cases`:

| # | `name` | `n` | `d` | `shufflebox` |
| --- | --- | --- | --- | --- |
| 0 | `L` | `1000` | `64` |  |
| 1 | `L-transpose` | `1000` | `64` | `{wiring: transpose}` |
| 2 | `L-spare25` | `1000` | `64` | `{spare: 0.25}` |
| 3 | `L-alpha05` | `1000` | `64` | `{alpha: 0.5}` |
| 4 | `S2` | `256` | `16` | `{rooms: 4}` |
| 5 | `S2-transpose` | `256` | `16` | `{rooms: 4, wiring: transpose}` |

## 다시 돌리기

```bash
uv run rnglab run experiments/u7-shufflebox.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/u7.py`](../../scripts/gate_units/u7.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261207T074743Z-72c5d8e` |
| commit | `72c5d8e` |
| 시작 (UTC) | 2026-12-07T07:47:43+00:00 |
| 걸린 시간 | 2분 23초 (142.731 s) |
| seed | `[1, 2, 3]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/u7-shufflebox/20261207T074743Z-72c5d8e/result.json`](../../results/u7-shufflebox/20261207T074743Z-72c5d8e/result.json), [`run.log`](../../results/u7-shufflebox/20261207T074743Z-72c5d8e/run.log) |

<!-- generated:end -->
