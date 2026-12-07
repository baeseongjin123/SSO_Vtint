# 자동 검증

모든 명령은 저장소 루트에서 실행합니다. [환경·설치](../README.md)를 먼저 확인하세요.

```bash
bash docker-test.sh
# 이미 준비된 Linux x86-64 환경에서는
bash test.sh
bash test.sh tests/test_fixed_cases.py
bash test.sh tests/test_cases.py
bash test.sh tests/test_week13.py
```

| 파일 | 검증 대상 |
|---|---|
| `test_fixed_cases.py` | `cases/fixed/`의 11주차 고정 사례와 체크섬 |
| `test_cases.py` | `cases/extra/week12/`의 tc1~tc3 |
| `test_week13.py` | `cases/extra/week13/`의 정상·계측·한계·빌드 옵션 |
| `test_build.py` | ELF 배치·ID·실행 중 메모리 매핑 |
| `test_runtime_unit.py` | 검사 루틴 단위 동작 |
| `test_false_positive.py` | 다중 상속·반복 호출·여러 페이지 등 오탐 |

기존 기준 환경 결과는 99개 중 96 통과, 3 skip입니다. `-O1`·`-O2`·PIE 거부가 skip 3개에 해당합니다. gdb 부재 또는 에뮬레이션 제약은 별도 skip/실패를 만들 수 있습니다. Linux 검증 결과(92 passed, 7 skipped)는 [테스트 출력](../results/submission_validation/pytest_output.txt)에서 확인할 수 있습니다.

출력: `results/local/before_after.md`, `env.txt`, `week13_results.md`, `logs/`.

```bash
bash tests/save_results.sh my_run_01
```

새로 실행한 테스트 출력·요약·환경을 `results/my_run_01/`에 저장합니다. 기존 폴더명이나 `local`은 사용할 수 없습니다. 저장된 출력에 개인 PC 경로가 포함되는지 확인한 뒤 커밋하세요.

새 사례 작성은 [추가 방법](../cases/extra/week12/HOW_TO_ADD.md)을 참고하세요. 빌드만 하려면 `bash cases/extra/week12/build_case.sh tc1`을 사용합니다.
