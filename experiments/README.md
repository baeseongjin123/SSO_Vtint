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
- 예비 측정(13주차, `docs/week13/worklog/02_bench_pilot.txt`)은 본측정과 섞지 않는다

## 실행

```powershell
docker run --rm -v "${PWD}:/work" vtint-env bash experiments/bench/run_main.sh
docker run --rm -v "${PWD}:/work" vtint-env python3 experiments/bench/summarize.py results/local/week14/bench_raw.csv
```

보조 지표(판정 정확도): 빠른 경로를 끈 상태로 전체 테스트를 돌려 fast와 판정이 같은지 본다. `N_fd_exhausted`만 fail-closed로 탈락하는 것이 기대값이다.

```powershell
docker run --rm --cap-add=SYS_PTRACE --security-opt seccomp=unconfined -e VTINT_FASTPATH=0 -v "${PWD}:/work" vtint-env bash -lc "./test.sh"
```

## 결과 위치

본측정 스크립트는 `results/local/week14/`에 raw CSV·환경·실행 로그·재작성 메타데이터를 생성한다.
요약기는 stdout으로 출력하므로 로컬 Linux/컨테이너 안에서 다음과 같이 저장한다.

```bash
python3 experiments/bench/summarize.py results/local/week14/bench_raw.csv > results/local/week14/bench_summary.csv
VTINT_FASTPATH=0 bash test.sh > results/local/week14/pytest_fastpath0.txt 2>&1
bash test.sh > results/local/week14/pytest_fastpath1.txt 2>&1
```

기존 보고서의 결과·그림은 [results/week14/](../results/week14/README.md)에 보존한다.
당시 원본은 일부 누락되어 있으므로 재실행 값을 과거 원본으로 표시하지 않는다.
`VTINT_BENCH_DIR`로 본측정 출력 폴더를 지정할 수 있다.

## Mac의 별도 벤치

test_mac의 스크립트는 [mac_bench/](mac_bench/)에 있다. 기존 CSV·그래프는 [Mac 결과](../results/week14_mac/README.md)에 보존한다.
이 스크립트의 반복 규칙은 위 본측정의 예열 규칙과 다르므로 같은 데이터로 취급하지 않는다.

```bash
bash experiments/mac_bench/run.sh
# 호스트의 별도 Python 환경 (핵심 Docker 의존성과 별도)
python3 -m pip install numpy matplotlib
python3 experiments/mac_bench/report.py
```

새 출력은 `results/local/mac_bench/`에 생성된다.
