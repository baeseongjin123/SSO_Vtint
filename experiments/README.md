# 14주차 실험 (본측정)

13주차 실험 계획(`docs/week13/EXPERIMENT_PLAN_week14.md`)을 그대로 실행한다. 아래 규칙은 **측정 전에 정했고, 결과를 본 뒤 바꾸지 않는다.**

## 실험 질문

VTint 검사가 가상 호출 비용을 얼마나 늘리는가, 그리고 13주차에 넣은 vtsec 빠른 경로가 그 비용을 얼마나 줄이는가.

## 변수 (하나: 검사 방식)

| 수준 | 만드는 방법 | 의미 |
|---|---|---|
| `plain` | `g++`로 빌드한 원본 | 검사 끔 (기준선) |
| `fast` | `src/tools/vrewriter.py plain fast` | 검사 + vtsec 빠른 경로 (기본값) |
| `slow` | `VTINT_FASTPATH=0 src/tools/vrewriter.py plain slow` | 검사 + 호출마다 `/proc/self/maps` 조회 |

같은 소스(`bench/bm.cpp`, `bf.cpp`, `b.h`), 같은 컴파일 옵션, 같은 커밋의 VRewriter. 바뀌는 것은 `VTINT_FASTPATH` 하나다.

## 고정한 측정 규칙

- 지표: 루프 전체를 `clock_gettime(CLOCK_MONOTONIC)`으로 재서 호출 수로 나눈 **호출 1회당 ns**
- 호출 수: plain·fast 1,000,000회, slow 20,000회
- 예열: 수준마다 1회 실행, CSV에 `rep=0`으로 남기고 통계에서 제외
- 반복: 30라운드, 라운드마다 plain → fast → slow (라운드 로빈)
- 제외 기준: 없음. 30회를 모두 보고한다
- 대표값: 중앙값. IQR(선형 보간)과 최소~최대를 같이 적는다
- 예비 측정(13주차, `results/week13_worklog/02_bench_pilot.txt`)은 본측정과 섞지 않는다

## 실행

```powershell
docker run --rm -v "${PWD}:/work" vtint-env bash experiments/bench/run_main.sh
docker run --rm -v "${PWD}:/work" vtint-env python3 experiments/bench/summarize.py results/week14/bench_raw.csv
```

보조 지표(판정 정확도): 빠른 경로를 끈 상태로 전체 테스트를 돌려 fast와 판정이 같은지 본다. `N_fd_exhausted`만 fail-closed로 탈락하는 것이 기대값이다.

```powershell
docker run --rm --cap-add=SYS_PTRACE --security-opt seccomp=unconfined -e VTINT_FASTPATH=0 -v "${PWD}:/work" vtint-env bash -lc "bash scripts/test.sh"
```

## 결과 위치

`results/week14/`: `bench_raw.csv`(원본), `bench_summary.csv`(요약), `bench_env.txt`(환경·커밋), `bench_run.log`, `bench_meta_*.json`(계측 지점 수), `pytest_fastpath0.txt`(보조 지표)
