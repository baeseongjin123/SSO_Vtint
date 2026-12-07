# 제출 구조·출처·남은 자료

## 출처

| 대상 | 원본 브랜치·커밋 |
|---|---|
| 구현·문서·테스트·최종 PDF | week14 `7367d3f5f9a8a8d4d355e77a8f3008f40860da1e` |
| Mac 결과·벤치 스크립트 | test_mac `c2619d9402f793a8c089929a73ec1d0451f4d953` |
| Windows 결과 | test_windows `b55d24a56e0851e0ee9e466ae1e93e0c62e41b59` |

## 보고서·과거 로그의 경로 대응

| 이전 위치 | 현재 위치 |
|---|---|
| `tools/` | `src/tools/` |
| `runtime/` | `src/runtime/` |
| `tests/fixed/`, `tests/victim.cpp`, `tests/factory.cpp`, `tests/common.h` | `cases/fixed/` |
| `tests/cases/` | `cases/extra/week12/` |
| `tests/week13/` | `cases/extra/week13/` |
| test_mac의 `tests/bench/` | `experiments/mac_bench/` |
| `docs/results/` | `results/` |
| `docs/week14/EXPERIMENT_RESULTS.md` | `results/week14/EXPERIMENT_RESULTS.md` |
| `docs/week14/figures/` | `results/week14/figures/` |
| `docs/report/` | `report/drafts/` |
| 기존 상세 README | `docs/IMPLEMENTATION.md` |

최종 PDF·고정 사례 정의와 C++ 소스·런타임·기존 원본 로그·CSV·그림은 내용을 보존합니다.
새 실행 결과는 `results/local/`에 저장하며 Git에서 제외합니다.

## 남은 자료

최종 보고서는 이미 `report/final_report.pdf`에 있습니다.
기존 본측정 원본 8개는 아직 없습니다. [목록](../results/week14/README.md)을 확인하세요.
Windows 원본 브랜치에는 테스트 출력·비교표가 있으며 별도의 실행 환경 파일은 없었습니다.

## 브랜치 이력

`main`과 `week14`는 서로 다른 루트 커밋에서 시작했습니다. `main` 대상 PR 비교를 위해 제출 브랜치 안에서만 두 이력을 연결합니다. 기존 브랜치는 갱신하지 않고 PR 병합도 하지 않습니다.

## AI 활용

이번 정리는 AI가 파일 이동, 경로 수정, 결과 통합, README 작성 및 실행 검증을 수행했습니다.
기존 팀의 구현·측정과 구분하며, [검증 기록](VALIDATION.md)에 실제 실행 범위를 적습니다.
