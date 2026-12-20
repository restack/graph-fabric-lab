# p3u22d-slot-packets

- 논문 대상: §6.7 재배정 순열에서 첫 홉 가중치, 동일 확률 슬롯, 이웃 수 제약이 패킷 완료 시간에 주는 영향을 비교한다.
- [U21의 20,480 GPU](p3u21-packets-20480.md)와 [81,920 GPU](p3u21-packets-81920.md)에서 쓴 [ShuffleBox](../topologies/rng-shufflebox.md) H와 [Spraypoint](../routing/spraypoint.md)를 그대로 쓴다. 시드 1~3의 입력과 전송 설정을 기존 기록에서 읽는다.
- [U22](p3u22-first-hop.md), [U22b](p3u22b-neighbor-cap.md), [U22c](p3u22c-equal-slots.md)의 결과로 표 21개를 만들고, 규모별로 시드 1의 전체 LP 표도 재생한다. 각 짝의 분모는 같은 입력의 U21 H 전체 LP 패킷 시간이다.
- 필요한 프로그램은 [U21 빌드 스크립트](../../scripts/p3u21_build.sh)로 만드는 `htsim_breakout`이다. 원래 바이너리와 해시가 같아야 한다. 원래 가중치 파일이 없을 때만 U21 대조용 LP를 다시 푼다.
- [연구 노트](../../phase3/notes/u22d.md)에 제약별 표 작성법과 판정 기준을 기록했다.
- 23건 모두 완료했다. [시드별 비교](../../phase3/notes/u22d-times.tsv)에서 최대 72·144슬롯과 이웃 최대 128개는 모든 시드에서 U21 전체 LP 대비 지연이 5% 이내였다. 첫 홉만 바꾼 표와 이웃 번호순으로 처음 64·128개 경로를 고른 표는 매번 5%를 넘었다. 이웃 제한 표는 첫 홉과 중간 홉 모두 2¹⁶ 배율로 [가중치를 변환](../../phase3/notes/u22-hardware.md#42-중간-행을-줄이면-저장-항목도-그만큼-줄어드는가)했다. [측정]

<!-- generated:start -->

## 설정

`experiments/p3u22d-slot-packets.yaml`을 그대로 옮긴 표다. 설정 파일의 주석은 옮기지 않는다.

| 키 | 값 |
| --- | --- |
| `experiment` | `p3u22d-slot-packets` |
| `kind` | `slot_packets` |
| `seeds` | `[1, 2, 3]` |
| `cases` | 아래 `cases` 표, 2행 |
| `repeat_seed` | `1` |
| `workers` | `3` |
| `overhead_limit` | `1.05` |
| `binary_sha256` | `6fc11564451073021294bd382496b156c26cc5b7c6ac4ffd6f1e67c48d97dd12` |
| `sources.first_only.experiment` | `p3u22-first-hop` |
| `sources.first_only.run` | `20261220T021831Z-f6d730f` |
| `sources.first_only.sha256` | `50e4f2e5cf923091b34199de4c1cab847e37cc5274def4b1321856800f14fe84` |
| `sources.neighbors.experiment` | `p3u22b-neighbor-cap` |
| `sources.neighbors.run` | `20261220T024950Z-fca1a54` |
| `sources.neighbors.sha256` | `97bf7d6a480dab73d93b269761296d7efed260cc4cad16867a3b4fd0a6bad48b` |
| `sources.slots.experiment` | `p3u22c-equal-slots` |
| `sources.slots.run` | `20261220T031646Z-d0bdf1c` |
| `sources.slots.sha256` | `bf8fd37f5cb8c55ec6d65fc349a7a44b6f2fbd4d4e0ff450e8aece6745a1bae5` |

`cases`:

| # | `gpus` | `tors` | `narrow` | `full` | `variants` |
| --- | --- | --- | --- | --- | --- |
| 0 | `20480` | `147` | `64` | `72` | `[slots_full, slots_narrow, first_only]` |
| 1 | `81920` | `291` | `128` | `144` | `[slots_full, slots_narrow, first_only, neighbors]` |

## 다시 돌리기

```bash
uv run rnglab run experiments/p3u22d-slot-packets.yaml
```

이 실험의 `result.json`을 읽는 게이트: [`scripts/gate_units/p3u22d.py`](../../scripts/gate_units/p3u22d.py).

## 최근 실행

| 항목 | 값 |
| --- | --- |
| 실행 | `20261220T033037Z-9c07331` |
| commit | `9c07331` |
| 시작 (UTC) | 2026-12-20T03:30:37+00:00 |
| 걸린 시간 | 2시간 4분 (7497.444 s) |
| seed | `[1, 2, 3]` |
| 환경 | python 3.13.9, numpy 2.5.5, scipy 1.18.1, networkx 3.7. 기계 정보는 기록하지 않는다 |
| 실행 config | 현재 yaml과 같다 |
| 결과 | [`results/p3u22d-slot-packets/20261220T033037Z-9c07331/result.json`](../../results/p3u22d-slot-packets/20261220T033037Z-9c07331/result.json), [`run.log`](../../results/p3u22d-slot-packets/20261220T033037Z-9c07331/run.log) |

<!-- generated:end -->
