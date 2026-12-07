# VTint — 가상 함수 테이블 무결성 보호

소프트웨어및시스템보안 논문 구현 프로젝트 · 3팀

*VTint: Protecting Virtual Function Tables’ Integrity* (NDSS 2015)의 핵심 아이디어를 **Linux x86-64 ELF**에 적용했습니다. ELFParser → BitCover → VRewriter로 실행 파일을 재작성하여 가상 호출 직전에 읽기 전용 여부와 페이지 ID를 검사합니다. Windows PE를 대상으로 하는 원논문과의 차이와 남은 한계는 [최종 보고서](report/final_report.pdf)에 설명합니다.

## 제출 구성

| 위치 | 내용 |
|---|---|
| [report/final_report.pdf](report/final_report.pdf) | 최종 보고서 |
| [src/tools/](src/tools/) | ELFParser, BitCover, VRewriter, CLI |
| [src/runtime/](src/runtime/) | 주입되는 검사 루틴·링커 스크립트 |
| [cases/fixed/](cases/fixed/) | 11주차 고정 사례 3종 |
| [cases/extra/](cases/extra/) | 12주차 추가 사례·13주차 반례 |
| [experiments/](experiments/README.md) | 14주차 실험 및 Mac 벤치 스크립트 |
| [results/](results/) | 비교 로그·실험 결과·그래프 |
| [docs/](docs/IMPLEMENTATION.md) | 설계·반례·작업 및 AI 활용 기록 |
| [tests/](tests/README.md) | pytest 자동 검증 및 빌드·결과 보관 |

## 환경

- 기준 환경: Ubuntu 22.04, Linux x86-64, Python 3.10, gcc/g++ 11, binutils, gdb
- Python 의존성: pyelftools 0.31, capstone 5.0.1, LIEF 0.15.1, pytest 8.3.3 (`Dockerfile`)
- 지원 입력: `-O0 -no-pie` ELF. PIE와 지원하지 않는 최적화 패턴은 종료 코드 3으로 거부합니다.
- Windows에서는 WSL2 또는 Docker Linux 컨테이너를 사용합니다.
- Apple Silicon은 x86-64 환경이 필요합니다. gdb 검증에는 전체 x86-64 VM을 권장합니다. Rosetta의 기존 실패 결과도 [Mac 기록](results/week14_mac/README.md)에 보존했습니다.

## 빠른 시작

```bash
git clone --branch submission-cleanup https://github.com/baeseongjin123/SSO_Vtint.git
cd SSO_Vtint
bash docker-run.sh
bash docker-test.sh
```

Apple Silicon의 Bash 래퍼 사용 시 `DOCKER_DEFAULT_PLATFORM=linux/amd64`를 설정하세요.

Windows PowerShell:

```powershell
docker build --platform linux/amd64 -t vtint-env .
docker run --rm --platform linux/amd64 -v "${PWD}:/work" vtint-env bash run.sh
docker run --rm --platform linux/amd64 --cap-add=SYS_PTRACE --security-opt seccomp=unconfined -v "${PWD}:/work" vtint-env bash test.sh
```

로컬 Linux x86-64 (gcc, g++, binutils, gdb 별도 필요):

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install setuptools==80.9.0 pyelftools==0.31 capstone==5.0.1 lief==0.15.1 pytest==8.3.3
bash run.sh
bash test.sh
```

Python 3.12 이상에서는 capstone의 `distutils`·`pkg_resources` 의존성 때문에 setuptools 80.9.0을 사용합니다.

## 고정 사례와 개별 실행

고정 사례는 `victim`의 세 입력입니다. `tc1~tc3`는 추가 사례입니다.

| 입력 | 보호 전 | 보호 후 기대값 |
|---|---|---|
| `normal` | 정상, 종료 0 | 정상, 종료 0 |
| `inject` | 제어 흐름 탈취, 종료 66 | READONLY 탐지, 종료 99 |
| `rodata` | 제어 흐름 탈취, 종료 66 | ID 탐지, 종료 99 |

```bash
bash tests/build.sh
python3 src/tools/elfparser.py out/victim_vuln
python3 src/tools/bitcover.py out/victim_vuln
python3 src/tools/vrewriter.py out/victim_vuln out/victim_hardened
python3 src/tools/vtint.py judge out/victim_hardened inject
bash test.sh -k D
bash cases/extra/week12/build_case.sh tc1
```

자동 테스트 결과는 `results/local/`에 생성되며 Git에서 제외됩니다. `bash tests/save_results.sh my_run_01`로 새 이름의 결과 폴더를 만들면 제출용으로 추가할 수 있습니다. 기존 결과 폴더는 덮어쓰지 않습니다.

## 14주차 실험

Docker 이미지를 만든 후 저장소 루트에서:

```bash
docker run --rm -v "$PWD:/work" vtint-env bash experiments/bench/run_main.sh
docker run --rm -v "$PWD:/work" vtint-env python3 experiments/bench/summarize.py results/local/week14/bench_raw.csv
```

로컬 Linux에서는 컨테이너 안쪽 명령만 실행합니다. 새 결과는 `results/local/week14/`에 저장합니다. 측정 규칙, 출력 저장, Mac의 별도 벤치는 [실험 안내](experiments/README.md)를 참고하세요.

## 결과와 한계

Linux 검증 결과는 **92 passed, 7 skipped**입니다. gdb 미설치로 4개, 미지원 입력(-O1·-O2·PIE) 거부로 3개가 건너뛰어졌습니다. [테스트 출력](results/submission_validation/pytest_output.txt)과 [실행 환경](results/submission_validation/env.txt)을 참고하세요. Docker 및 실제 Mac·Windows에서의 재실행은 수행하지 않았으며, 아래 Mac·Windows 자료는 기존 팀 측정 결과입니다.


- [최종 보고서](report/final_report.pdf), [14주차 결과표·해석](results/week14/EXPERIMENT_RESULTS.md)
- [Mac 결과](results/week14_mac/README.md), [Windows 결과](results/week14_windows/)
- [최종 반례 목록](docs/week14/COUNTEREXAMPLES_FINAL.md)
- [상세 구현·AI 활용 기록](docs/IMPLEMENTATION.md)

다른 정상 vtable을 재사용하는 공격 등 원논문의 한계와 구현의 미지원 범위를 구분합니다. 보호되지 않은 공유 라이브러리의 읽기 전용 영역은 페일세이프 정책에 따라 통과할 수 있습니다.
