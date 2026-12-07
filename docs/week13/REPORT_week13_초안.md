# 13주차 주간보고서 (초안) — 3팀 VTint: 검증 사례 확장과 반례 탐색

> 이 파일은 PDF로 옮기기 전 초안이다. 표·수치는 모두 `results/week13/`(수정 전)와 `results/week13_after/`(수정 후) 원본에서 가져왔다.
> 구조 설명: [`ARCHITECTURE_week13.md`](ARCHITECTURE_week13.md) · 과정 상세: [`WORKLOG_구현.md`](WORKLOG_구현.md) · 반례 원본: [`COUNTEREXAMPLES.md`](COUNTEREXAMPLES.md) · 14주차 계획: [`EXPERIMENT_PLAN_week14.md`](EXPERIMENT_PLAN_week14.md)

## 1. 요약

- 11주차 고정 사례 3종은 입력·기대값을 바꾸지 않았고, 수정 전·후 모두 기대와 같다.
- 추가 사례 35개(N 19 / K 11 / L 2 / B 3)를 만들어 반례 **14건(C1~C14)**을 찾았다. 분류: BUG 10, SCOPE 3, PAPER 1.
- 구현 버그 12개(R1~R12)를 모두 처리했다. 전체 테스트 **99개 중 79 통과 / 20 실패 → 96 통과 / 3 skip / 0 실패**. skip 3개는 지원하지 않는 입력(PIE, -O1, -O2)을 도구가 명시적으로 거부한 경우로, 테스트가 허용하는 처리다.
- 계측 범위: 테스트 프로그램 w13의 가상 호출(`call reg`) **18/32 → 32/32**, 계측 범위 검사(K) **5/11 → 11/11** 탐지.

## 2. 보호가 없을 때 공격이 실제로 성공하는 장면 (12주차 피드백 반영)

| 사례 | 보호 전 | 보호 후 |
|---|---|---|
| 정상 `normal` | `DERIVED RUN` / 0 | `DERIVED RUN` / 0 |
| 위반 `inject` (힙 가짜 vtable) | **`HIJACKED` (공격자 함수 실행) / 66** | `VTINT DETECTED READONLY vfptr=0x…feb0 region=[rw-p]` / 99 |
| 경계 `rodata` (.rodata 함수 포인터 배열) | **`HIJACKED` / 66** | `VTINT DETECTED ID vfptr=0x4020b8 region=[r--p]` / 99 |

(`python3 src/tools/vtint.py demo --build`, Docker, 2026-11-29)

## 3. 추가 검증 사례

기대 결과는 실행 전에 `tests/test_week13.py`의 `EXPECT` 표에 고정했다(테스트 담당 작성). 과제의 여섯 방향에 맞춘 입력:

| 방향 | 바꾼 것 | 입력 |
|---|---|---|
| 경계값 | 슬롯 번호 0→1→3→20, 인자 개수, vtsec 4KB 전후 | `N/K_slot*`, `*_wide20`, `*_args`, `E5` |
| 표기 변형 | 같은 가상 호출의 다른 기계어 형태: 다중 상속 2·3차 vptr, 가상 상속, 소멸자, 전역 객체, `-O1/-O2`, PIE | `N_m3_*`, `N_vd_*`, `N_vdtor`, `N_static`, `B1~B3` |
| 반복·동시 | 스레드 4개 동시 호출, fork | `N_threads`, `N_fork` |
| 자원 고갈 | 작은 스레드 스택, fd 고갈, 매핑 수천 개 | `N_small_stack`, `N_fd_exhausted`, `N_many_maps`, `C14` |
| 상태 전이 | 라이브러리가 만든 객체, 정적 초기화 객체 | `N_lib_*`, `N_static` |
| 알려진 한계 | 다른 진짜 vtable 재사용 | `L_reuse`, `L_mid` |

**K(계측 범위) 검사**: 객체의 vptr을 진짜 vtable을 그대로 복사한 사본으로 바꿔 호출한다. 보호 전에는 정상 실행되고, 그 호출 지점에 검사가 붙어 있으면 보호 후 반드시 탐지돼야 한다. 공격 함수 없이 "어떤 형태의 가상 호출이 보호되는가"를 하나씩 확인할 수 있다.

## 4. 반례와 분류

| 번호 | 입력 | 기대 | 수정 전 실제 | 분류 | 판단 근거 |
|---|---|---|---|---|---|
| C1 | `N_vd_vb` | 정상 /0 | 크래시 sig11 | BUG | 지원 범위(-O0, no-PIE, 상속) 안의 정상 입력 |
| C2 | `N_small_stack` | 정상 /0 | 크래시 sig11 | BUG | 검사 루틴이 스택 64KB 사용 |
| C3 | `N_vdtor`, `N_args` (R6 시험 수정 시) | 정상 /0 | 크래시 | BUG(잠재) | 트램펄린이 레지스터를 덮어씀 |
| C4 | `E2_multi_base2`, `N_m3_pb/pc`, `N_vd_vr` | 탐지 없음 | ID 오탐 /99 | BUG | 2·3차 주소점 누락 |
| C5 | `E5_first/all` | 탐지 없음 | ID 오탐 /99 | BUG | ID가 첫 페이지에만 |
| C6 | `K_heap_slot1/3`, `wide20`, `vdtor`, `K_ro_slot1` | 탐지 /99 | 탐지 없이 실행 | BUG | 12주차엔 '한계'로 적었으나, -O0 slot≥1 호출은 지원 범위이고 명세는 "모든 가상 호출 직전 검사" → BUG로 재분류 |
| C7 | `K_heap_args` | 탐지 /99 | 탐지 없이 실행 | BUG | 역추적 10개 명령 제한 |
| C8 | `N_static` | 정상 /0 | ID 오탐 /99 | BUG | .data 속 vptr 미패치 |
| C9 | `C14_big_maps` | 통과 | READONLY 오탐 | BUG | maps 64KB 잘림 |
| C10 | `N_fd_exhausted` | 정상 /0 | READONLY 오탐 | BUG | maps open 실패 처리 |
| C11 | `N_lib_object` (R6 시험 수정 시) | 정상 /0 | ID 오탐 | SCOPE→구현 | 12주차에 미구현으로 넘긴 원논문 **V-F Fail-Safe Check** |
| C12 | `B1_O1`, `B2_O2` | 계측 또는 거부 | 성공이라 하고 계측 0개 | SCOPE(+거부 누락은 BUG) | 지원 범위는 -O0. 조용히 실패한 것은 버그 |
| C13 | `B3_pie_build` | 거부 또는 정상 | 결과물이 정상 입력에서 크래시 | SCOPE(+BUG) | 지원 범위는 no-PIE |
| C14 | `L_reuse`, `L_mid` | 탐지 없음(한계) | 탐지 없음 | PAPER | 원논문 **VII. Security Analysis and Discussion**: 읽기 전용 메모리의 기존 vtable 재사용만 가능하고, 막으려면 클래스 계층 정보가 필요해 future work로 남김 |

반례가 없었던 사례(근거 포함): `N_vd_vl`, `N_abstract`, `N_lib_derived`, `N_threads`, `N_fork`, `N_many_maps`, `K_heap_slot0`, `K_ro_slot0`, `K_heap_m3_pb/pc`, `K_heap_vd_vr` → 수정 전부터 기대와 일치.

## 5. 수정 내용과 수정 전·후 결과

| R | 반례 | 수정 (파일) | 수정 전 → 후 |
|---|---|---|---|
| R12 | C12·C13 | PIE·`call [reg+disp]`·계측 0개면 종료 코드 3으로 거부 (`bitcover.py`, `vrewriter.py`, `vtint.py`) | 깨진 결과물 '성공' → 명시적 거부 (skip) |
| R1+R4 | C1·C4 | `_ZTV*`/`_ZTC*` 심볼 크기로 vtable 그룹 통째 복사, 그룹 안 모든 주소점 매핑 (`elfparser.py`, `bitcover.py`, `vrewriter.py`) | 크래시/ID 오탐 → 정상 |
| R5 | C5 | vtsec 페이지마다 선두 ID, 그룹이 페이지 경계에 걸치지 않게 배치 (`vrewriter.py`) | ID 오탐 → 정상 (vtsec 5페이지 모두 ID 확인) |
| R8 (+R1) | C8 | 데이터 섹션 8바이트 칸 중 주소점 값 패치 — VTT 11칸, 전역 객체 1칸 (`bitcover.py`, `vrewriter.py`) | ID 오탐 → 정상 |
| R2+R9+R10 | C2·C9·C10 | 검사 루틴 재작성: 512B 버퍼 반복 읽기 + 문자 단위 줄 파서, vtsec 빠른 경로, maps 실패 시 fail-closed (`vtint_check.c`) | 크래시/오탐 → 정상 |
| R6+R7 | C6·C7 | `add base,imm` 허용, 역추적 64개 명령, RIP 상대·분기 목적지 안전장치 (`bitcover.py`) | 미탐 → READONLY/ID 탐지 |
| R3 | C3 | 트램펄린이 caller-saved 9개 + 플래그 보존, red zone 건너뜀, 동적 16B 정렬 (`vrewriter.py`) | (R6만 적용 시) 크래시 → 정상 |
| R11 | C11 | 페일세이프: ID 불일치라도 다른 파일(.so)의 읽기 전용 매핑이면 통과 (`vtint_check.c`) | ID 오탐 → 정상 (`VTINT_FAILSAFE=0` 비교로 확인) |

**같은 입력으로 수정 전·후** (`results/week13/week13_results.md` → `results/week13_after/week13_results.md`, 보호 후 결과만 발췌):

| 입력 | 수정 전 | 수정 후 |
|---|---|---|
| `N_vd_vb` | 크래시 sig11 | `VD VB v=7` /0 |
| `N_small_stack` | 크래시 sig11 | `DERIVED F0` /0 |
| `N_m3_pb` / `N_m3_pc` / `N_vd_vr` | ID 탐지 /99 [r--p] (오탐) | 출력 동일 /0 |
| `N_static` | ID 탐지 /99 (오탐) | `DERIVED F0` /0 |
| `N_fd_exhausted` | READONLY /99 [unmapped] (오탐) | `DERIVED F0` /0 |
| `K_heap_slot1` / `slot3` / `wide20` / `vdtor` / `args` | 탐지 없이 실행 /0 (미탐) | READONLY /99 [rw-p] |
| `K_ro_slot1` | 탐지 없이 실행 /0 (미탐) | ID /99 [r--p] |
| `E2_multi_base2`, `E5_first`, `E5_all`, `C14_big_maps` | 실패 | 통과 |
| `B1_O1`, `B2_O2`, `B3_pie_build` | 실패 (조용히 깨진 결과물) | skip (명시적 거부) |
| 고정 사례 3종, tc1~tc3 | 기대 일치 | 기대 일치 (변경 없음) |
| `L_reuse`, `L_mid` | 탐지 없음 | 탐지 없음 (원논문 한계, 수정 안 함) |

전체: **79 passed / 20 failed → 96 passed / 3 skipped** (Docker `vtint-env`, `bash scripts/test.sh`).

## 6. 남은 한계와 원논문과의 차이

| 항목 | 내용 | 성격 |
|---|---|---|
| vtable 재사용 (C14) | 다른 진짜 vtable·같은 vtable의 다른 칸을 가리키면 통과 | 원논문 한계 (VII장) |
| -O1/-O2, PIE | 거부만 하고 계측은 안 함 | 명세상 미지원 |
| 라이브러리 읽기 전용 데이터 | 페일세이프 때문에 .so 안 읽기 전용 데이터를 가짜 vtable로 쓰면 ID 검사 면제 | 원논문 V-F와 같은 설계상 한계 |
| 데이터 참조 패치 | relocation이 아니라 값 비교 → 우연히 같은 정수 데이터가 있으면 잘못 바뀔 수 있음 | 원논문과의 차이 |
| 심볼 없는(strip) 바이너리 | 가상 상속 그룹의 앞쪽 vbase/vcall 칸을 못 잡음 (다중 상속 2·3차는 스캔으로 처리) | 명세상 미지원 |
| 그룹 하나가 4088B 초과 | 둘째 페이지의 주소점은 ID 검사 실패 가능 (경고 출력) | 명세상 미지원 |
| maps 열기 실패 | vtsec 밖 vtable 호출은 fail-closed로 탈락 | 의도한 정책 |
| 모듈 판별 방식 | 원논문은 PEB 순회 + vtsec 섹션 ID, 우리는 maps의 dev·inode 비교 | 원논문과의 차이 |
| 검사와 호출 사이 경쟁(TOCTOU) | 검사 직후 다른 스레드가 vptr를 바꾸면 못 막음 (테스트 담당 TEST_PLAN 6절, 시험하지 않음) | 원논문과 같은 구조상 한계 |

## 7. 14주차 실험 계획

- **변수**: 검사 방식 3수준 — `plain`(검사 끔) / `fast`(검사 + vtsec 빠른 경로, 기본) / `slow`(검사 + 호출마다 maps 조회, `VTINT_FASTPATH=0`)
- **지표**: 가상 호출 1회당 시간(ns), plain 대비 배수. 보조로 판정 정확도(테스트 통과 수), 계측 지점 수
- **반복**: 각 수준 30회 실행(라운드 로빈), 대표값 중앙값 + IQR
- **조건**: Docker Ubuntu 22.04, g++ 11.4 `-O0 -no-pie`, LIEF 0.15.1, 벤치 `bm <호출 수>`
- **예비 측정**(5회 중앙값): plain 2.73ns / fast 15.19ns / slow 6,223.6ns. 반복 사이 편차가 커서 30회가 필요
- 상세: [`EXPERIMENT_PLAN_week14.md`](EXPERIMENT_PLAN_week14.md)

## 8. AI 활용 기록

| 항목 | 내용 |
|---|---|
| 요청 내용 | (테스트 담당) 반례 탐색용 테스트 설계·작성. (구현 담당) HANDOFF 문서의 R1~R12를 순서대로 고치고, 단계마다 과정·결과를 작업 로그로 남기기 |
| AI가 작성한 부분 | `src/tools/*.py`, `src/runtime/vtint_check.c`의 13주차 수정 코드 전부, `WORKLOG_구현.md`, 이 초안, 14주차 계획, 예비 벤치 코드 |
| 직접 확인한 방법 | Docker에서 전체 테스트 재실행(79/20 → 96/3 skip), `objdump`로 호출 지점 기계어 확인, `nm -S`로 vtable 그룹 크기 확인, 수정 하나씩 끄고 켠 비교(R6만 적용 시 크래시 재현, `VTINT_FASTPATH=0`, `VTINT_FAILSAFE=0`), LIEF로 vtsec 페이지별 ID 덤프 |
| 채택·수정한 부분 | HANDOFF 추천 순서를 따르되 R8의 데이터 참조 패치를 R1(VTT) 단계에서 같이 구현. -O1/-O2 계측 지원은 시간상 하지 않고 거부로 처리. 페일세이프의 '보호 모듈 판별'은 PEB 대신 maps의 dev·inode로 바꿈 |
| 어려웠던 점 | R6을 고치면 그동안 '계측이 안 돼서' 통과하던 테스트가 크래시·오탐으로 바뀌어, R3·R11과 묶어야 했다. 원인을 분리하려고 환경 변수로 기능을 끄는 비교 빌드를 만들었다 |
| **(검토 필요)** | 원논문 절 번호(V-F, VII)를 PDF 원문에서 눈으로 다시 확인할 것. AI 작성 코드는 팀원이 diff로 리뷰할 것 |
