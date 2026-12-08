# u0-empty

- 논문 대상: 없음. Phase 1 U0의 실행 기록 형식 확인
- 토폴로지와 라우팅: 없음
- 트래픽: 없음
- 솔버: 없음
- 게이트: [`scripts/gates.py`](../../scripts/gates.py)의 U0 행
- 보고와 노트: [Phase 1 계획 4절](../../phase1/PLAN.md#4-단위와-통과-기준), [Phase 1 보고, 다시 돌리는 법](../../phase1/README.md#다시-돌리는-법)

`empty` 종류는 아무것도 계산하지 않는다. U0 게이트는 `scripts/gates.py`가 이 config를 직접 돌린 뒤, 실행 폴더에 `config.yaml`, `result.json`, `run.log` 세 파일이 있고 seed `[1, 2, 3]`과 40자리 commit이 기록됐는지 본다. `results/u0-empty/`는 `.gitignore`에 있어 저장소에 실행 기록이 남지 않는다. 그래서 아래 최근 실행 칸이 비어 있다.

<!-- generated:start -->

## 설정

`experiments/u0-empty.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `u0-empty` |
| `kind` | `empty` |
| `seeds` | `[1, 2, 3]` |

## 다시 돌리기

```bash
uv run rnglab run experiments/u0-empty.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gates.py`](../../scripts/gates.py).

## 최근 실행

`results/`에 git이 무시하지 않는 실행 기록이 없다.

<!-- generated:end -->
