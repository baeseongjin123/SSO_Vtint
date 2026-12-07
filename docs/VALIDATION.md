# 정리 후 검증

## 실행 환경

Debian 13 / Linux x86-64 / g++ 14.2.0 / Python 3.12.16.
pyelftools 0.31, capstone 5.0.1, LIEF 0.15.1, pytest 8.3.3, setuptools 80.9.0.
Docker 실행기와 gdb가 없어 Ubuntu 22.04 Docker 실행 및 gdb 메모리맵 검증은 이번 환경에서 수행하지 못했습니다.

## 결과

| 검증 | 결과 |
|---|---|
| 원본 week14 (`7367d3f`) `bash test.sh` | 92 passed, 7 skipped, 실패 0 |
| 정리본 `bash tests/save_results.sh submission_validation` | 92 passed, 7 skipped, 실패 0 |
| `bash run.sh` | normal 0→0, inject 66→99(READONLY), rodata 66→99(ID) |
| 본측정 스크립트 `REPS=2` 및 요약기 | 예열 포함 3라운드×3수준 CSV 및 요약 생성 |
| Mac 스크립트 `ROUNDS=2 ROUNDS_MANY=2` | 두 입력에서 각 2라운드×3수준 실행, 계산 합계 일치, 요약·그래프 생성 성공 (NumPy 2.3.5/Matplotlib 3.10.8) |

7개 skip은 gdb 미설치 4개, -O1/-O2/PIE 거부 3개입니다.
capstone의 pkg_resources 사용으로 경고 1개가 있습니다. 테스트 기대값과 개수는 바꾸지 않았습니다.
2회 벤치는 실행·경로 확인용이며, 기존 보고서의 30회 본측정 재현이나 성능 검증이 아닙니다.
Mac 스크립트도 Linux에서 실행한 것이며 실제 Mac에서 새로 측정했다고 주장하지 않습니다.

## 근거

- [원본 pytest 출력](../results/submission_validation/baseline_pytest_output.txt)
- [정리본 pytest 출력](../results/submission_validation/pytest_output.txt)
- [환경](../results/submission_validation/env.txt), [전후 비교표](../results/submission_validation/before_after.md), [13주차 반례 결과](../results/submission_validation/week13_results.md)
- [데모](../results/submission_validation/demo_output.txt)
- [본측정 스크립트 실행](../results/submission_validation/main_bench_smoke.txt), [Mac 벤치 실행](../results/submission_validation/mac_bench_smoke.txt)
- [파일 보존·구문·링크·출력 경로 점검](../results/submission_validation/structure_checks.txt)

이번 검증 로그에서 작업 환경의 절대 경로만 `<WORKSPACE>`로 치환했습니다. 기존 팀의 원본 로그는 수정하지 않았습니다.
원본 Mac slow pytest 로그에 있는 공백 3줄은 보존하고 해당 파일만 whitespace 검사에서 제외했습니다.
Docker 테스트 래퍼의 인자 전달은 모의 실행으로 확인하며 실제 Docker 실행 성공을 의미하지 않습니다.

최종 PDF는 원본과 일치하는지 확인합니다. 본측정 원본 8개 누락은 [자료 상태](SUBMISSION_STATUS.md)에 기록했습니다.
