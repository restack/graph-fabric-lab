# p3u8-figure

- 논문 대상: 없음. [p3u8-crossover](p3u8-crossover.md)의 최신 결과와 [p3u1-ai-search](p3u1-ai-search.md)의 LP 답을 한 그림에 그린다 (P3-U8)
- 토폴로지와 라우팅: 닫힌 형태의 rail별 Clos와 rail 전체 트리, RNG 하한, Model 7.3 RNG(rail 전체, rail별), LP로 1:1인 RNG 설계
- 트래픽: 없음. 두 `result.json`만 읽는다
- 그림: [`phase3/figures/p3u8-crossover.svg`](../../phase3/figures/p3u8-crossover.svg)
- 솔버: 없음(`src/rnglab/experiments/tier_crossover_figure.py`)
- 보고와 노트: [P3-U8 노트](../../phase3/notes/u8.md)

포트 수마다 한 칸이다. x는 GPU 수(로그), y는 스위치 수 × P / G다. 이 축에서 2계층 Clos는 3, 3계층은 5, 4계층은 7이고 RNG 하한은 약 3이다. 검은 계단이 rail별 Clos, 회색 점선 계단이 rail 전체 트리, 점선이 하한이다. 파랑(rail 전체 RNG)과 주황(rail별 RNG) 실선은 Model 7.3 크기이고 모델의 d ≪ n이 깨지는 곳은 점선이다. 원은 P3-U1, 마름모는 P3-U8의 LP 1:1 설계다. E개 endpoint와 n개 ToR의 설계 하나는 G = E의 rail 전체 RNG(n개)이자 G = 8E의 rail별 RNG(8n개)다. 세로선은 rail 하나가 P²/2 NIC을 넘는 곳(rail별 Clos가 3계층), 연한 세로선은 rail 전체가 P²/2와 P³/4를 넘는 곳이다.

<!-- generated:start -->

## 설정

`experiments/p3u8-figure.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u8-figure` |
| `seeds` | `[1]` |
| `kind` | `tier_crossover_figure` |
| `source` | `p3u8-crossover` |
| `more_checks` | `[p3u8-large, p3u8-finish]` |
| `p3u1` | `p3u1-ai-search` |
| `figure` | `phase3/figures/p3u8-crossover.svg` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u8-figure.yaml
```

이 실험의 `result.json`을 읽는 게이트: 없음.

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261209T063733Z-db25cb3` |
| commit | `db25cb3` |
| 시작 (UTC) | 2026-12-09T06:37:33+00:00 |
| 걸린 시간 | 0.1초 (0.11 s) |
| seed | `[1]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u8-figure/20261209T063733Z-db25cb3/result.json`](../../results/p3u8-figure/20261209T063733Z-db25cb3/result.json), [`run.log`](../../results/p3u8-figure/20261209T063733Z-db25cb3/run.log) |

<!-- generated:end -->
