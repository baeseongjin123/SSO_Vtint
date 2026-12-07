# 최종 반례 목록 (11~14주차, VTint 3팀)

> 정리: 정정훈 · 2026-12-03
> 근거: 12주차 결과 `docs/results/week12/`, 13주차 수정 전 `docs/results/week13/`, 수정 후 `docs/results/week13_after/`, 14주차 팀원 재현 2회(`docs/week14/EXPERIMENT_RESULTS.md` 표 1·3)
> 13주차 상세 원인과 수정 요청: `docs/week13/COUNTEREXAMPLES.md`, `docs/week13/HANDOFF_구현팀.md`, 수정 과정: `docs/week13/WORKLOG_구현.md`

분류: **구현 버그** (지원 범위 안인데 명세대로 동작하지 않음) / **명세상 미지원** (11·12주차에 다루지 않기로 한 입력) / **원논문 한계** (원논문도 막지 못한다고 밝힌 공격)

지원 범위(11·12주차 명세): x86-64 Linux, g++ `-O0`, `-no-pie`, 단일 실행 파일, 다중·가상 상속 포함.

## 1. 요약

| 분류 | 건수 | 수정 완료 | 거부 처리 | 한계로 남김 |
|---|---:|---:|---:|---:|
| 구현 버그 | 10 (C1~C10) | 10 | — | 0 |
| 명세상 미지원 | 3 (C11~C13) | 1 (C11 페일세이프 구현) | 2 (C12, C13) | 2 (계측은 여전히 안 됨) |
| 원논문 한계 | 1 (C14) | — | — | 1 |
| **합계** | **14** | **11** | **2** | **3** |

- 12주차에 실패한 4건(`E2_multi_base2`, `E5_first`, `E5_all`, `C14_big_maps`)은 원인을 추적해 C4·C5·C9에 합쳤다.
- 고정 사례 3종(정상·위반·경계)과 tc1~tc3는 11주차부터 14주차 재현까지 입력·기대값을 바꾸지 않았고 매번 기대와 일치했다. 반례가 아니다.
- 14주차에 새로 발견된 반례는 없다. 두 팀원 환경 재현에서 13주차 수정 후와 같은 결과(96 통과 / 3 skip / 0 실패)가 나왔고, 14주차 본측정 PC에서도 같았다(`docs/results/week14/pytest_fastpath1.txt`).

## 2. 반례 목록

| 번호 | 발견 | 입력 | 기대 결과 | 실제 결과 (수정 전) | 분류 | 원인 | 처리 (파일) | 처리 후 결과 | 14주차 재현 |
|---|---|---|---|---|---|---|---|---|---|
| C1 | 13주차 | `N_vd_vb` 가상 상속 객체를 가상 기반 포인터로 호출 | `VD VB v=7` / 0 | 보호 후 SIGSEGV | 구현 버그 | 가상 상속 vtable 그룹(`_ZTC*`, VTT)이 통째로 옮겨지지 않음 | R1+R4: 심볼 크기로 그룹 통째 복사, 그룹 안 모든 주소점 매핑 (`elfparser.py`, `bitcover.py`, `vrewriter.py`) | `VD VB v=7` / 0 | A·B 일치 |
| C2 | 13주차 | `N_small_stack` 스택 64KB 스레드 | `DERIVED F0` / 0 | 보호 후 SIGSEGV | 구현 버그 | 검사 루틴이 maps 버퍼로 스택 64KB 사용 | R2: 512B 버퍼 반복 읽기 + 문자 단위 줄 파서 (`vtint_check.c`) | `DERIVED F0` / 0 | A·B 일치 |
| C3 | 13주차 (잠재) | `N_vdtor`, `N_args` (R6 시험 수정 상태) | 출력 동일 / 0 | `delete` 지점 SIGSEGV | 구현 버그 | 트램펄린이 `rax`(=this)와 인자 레지스터를 덮어씀 | R3: caller-saved 레지스터 9개·플래그 보존, red zone 건너뜀, 16B 정렬 (`vrewriter.py`) | `DERIVED DTOR` / 0, `SUM6 108642` / 0 | A·B 일치 |
| C4 | 12주차 → 13주차 | `E2_multi_base2`, `N_m3_pb`, `N_m3_pc`, `N_vd_vr` 2·3차 vptr | 탐지 없음 / 0 | ID 오탐 / 99 `[r--p]` | 구현 버그 | ELFParser가 offset-to-top ≠ 0에서 그룹을 끊어 2차 주소점(`mov $0x402090`)이 패치 목록에서 빠짐 | R4 (C1과 같은 수정) | 출력 동일 / 0 | A·B 일치 |
| C5 | 12주차 → 13주차 | `E5_first`, `E5_all` vtable 201개 (vtsec 20KB) | 탐지 없음 | ID 오탐 `vfptr=0x504480` | 구현 버그 | ID를 vtsec 첫 페이지에만 기록 (201개 중 154개가 둘째 페이지 이후) | R5: 페이지마다 선두 ID, 그룹이 페이지 경계에 걸치지 않게 배치 (`vrewriter.py`) | 통과 | A·B 일치 |
| C6 | 13주차 | `K_heap_slot1/3`, `K_heap_wide20`, `K_heap_vdtor`, `K_ro_slot1` | READONLY 또는 ID / 99 | 탐지 없이 실행 (미탐) | 구현 버그 (12주차 "한계" → 재분류) | BitCover가 slot 0 형태만 인식, `add base,imm` 미허용 | R6: `add base,imm` 허용, RIP 상대·분기 목적지 안전장치 (`bitcover.py`) | READONLY / 99 `[rw-p]`, ID / 99 `[r--p]` | A·B 일치 |
| C7 | 13주차 | `K_heap_args` 인자 5개 호출 | READONLY / 99 | 탐지 없이 실행 (미탐) | 구현 버그 | slot load ~ call 사이 역추적이 10개 명령으로 제한 | R7: 역추적 64개 명령 (`bitcover.py`) | READONLY / 99 `[rw-p]` | A·B 일치 |
| C8 | 13주차 | `N_static` 전역 객체 | `DERIVED F0` / 0 | ID 오탐 / 99 | 구현 버그 | 상수 초기화로 vptr이 `.data`에 미리 기록돼 생성자 패치 대상이 아님 | R8: 데이터 섹션 8바이트 칸 중 주소점 값 패치 (VTT 11칸, 전역 객체 1칸) | `DERIVED F0` / 0 | A·B 일치 |
| C9 | 12주차 → 13주차 | `C14_big_maps` 매핑 3000개 뒤 정상 vtable | 통과 | READONLY 오탐 `[unmapped]` | 구현 버그 | 검사 루틴이 maps를 64KB까지만 읽음 | R9: 끝까지 반복 읽기 + vtsec 빠른 경로 (`vtint_check.c`) | 통과 | A·B 일치 |
| C10 | 13주차 | `N_fd_exhausted` fd 고갈 후 호출 | `DERIVED F0` / 0 | READONLY 오탐 `[unmapped]` | 구현 버그 | maps 열기 실패를 "매핑 없음"으로 처리 | R10: vtsec 빠른 경로로 maps 없이 판정, vtsec 밖은 fail-closed | `DERIVED F0` / 0 | A·B 일치 |
| C11 | 13주차 (잠재) | `N_lib_object` libstdc++ 예외 객체 `what()` | `LIB WHAT` / 0 | ID 오탐 (vtable이 `.so` 안) | 명세상 미지원 → 구현 | 페일세이프(원논문 V-F) 미구현 | R11: ID가 달라도 다른 파일의 읽기 전용 매핑이면 통과, 모듈 판별은 maps의 dev·inode (`vtint_check.c`) | `LIB WHAT` / 0 | A·B 일치 |
| C12 | 13주차 | `B1_O1`, `B2_O2` 최적화 빌드 | 보호 또는 거부 | 도구 성공(0), `hooked_vcalls: 0` → 보호 없는 결과물 | 명세상 미지원 (+거부 누락은 버그) | `-O1` 이상은 `call [reg+disp]` 형태라 트램펄린으로 계측 불가 | R12: 계측 불가 간접 호출이 있으면 종료 코드 3으로 거부 (`bitcover.py`, `vrewriter.py`, `vtint.py`) | 거부 (skip) | A·B 같은 메시지로 거부 |
| C13 | 13주차 | `B3_pie_build` PIE 빌드 | 보호 또는 거부 | 도구 성공, 결과물이 정상 입력에서 SIGSEGV | 명세상 미지원 (+버그) | vtable 주소가 실행 시 재배치돼 immediate 패치·고정 VA vtsec이 성립 안 함 | R12: ET_DYN 입력 거부 | 거부 (skip) | A·B 같은 메시지로 거부 |
| C14 | 13주차 | `L_reuse` 다른 클래스의 진짜 vtable, `L_mid` 같은 vtable의 다른 칸 | 탐지 없음 (원논문 한계) | 탐지 없음, `BASE F0` / `DERIVED F1` 실행 | 원논문 한계 | 대상이 읽기 전용이고 ID도 맞아 두 검사 모두 통과 | 수정 안 함, 한계로 기록 (원논문 Security Analysis and Discussion 절) | 탐지 없음 (변화 없음) | A·B 일치 |

## 3. 분류 판단 근거

- **C1~C10을 구현 버그로 본 이유**: 입력이 모두 지원 범위 안에 있고, 명세의 "모든 가상 호출 직전 두 검사", "정상 입력 오탐 0건"을 어겼다.
- **C6 재분류**: 12주차 `TEST_PLAN`에는 "slot ≥ 1 미계측"을 한계로 적었다. 하지만 slot 1 이상 호출은 `-O0`에서 흔하고, 원논문 BitCover는 가상 호출을 모두 찾는 것이 목표라서 우리 구현 문제로 바꿨다. 고정 사례가 전부 slot 0이라 12주차에는 드러나지 않았다.
- **C3·C11 (잠재 반례)**: 처음에는 통과했지만, 그 호출이 계측되지 않아서 통과한 것이었다. C6을 시험 수정하자 드러났다. 시험 수정은 확인용으로만 돌렸고 저장소에는 넣지 않았다.
- **C12·C13**: 지원하지 않는 입력이라는 분류는 맞다. 다만 "성공"이라고 하면서 깨진 결과물을 내는 것은 버그라서 거부 처리만 넣었다.
- **C14만 원논문 한계로 둔 이유**: 우리가 정한 값(빌드 옵션, 버퍼 크기 등) 때문에 생긴 문제가 아니라, 원논문 설계(읽기 전용 여부 + ID)로는 원리상 구별할 수 없는 입력이다. 막으려면 호출 지점별 클래스 계층 정보가 필요하다.

## 4. 수정 효과 확인 (하나씩 끄고 켜기)

| 조건 | 결과 | 확인한 것 |
|---|---|---|
| R6만 적용 (R3 없이) | `N_vdtor`·`N_args` 크래시 재현 | C3은 C6 수정과 함께 고쳐야 함 |
| `VTINT_FAILSAFE=0` | `N_lib_object` ID 오탐 재현 | C11의 원인이 페일세이프 부재임 |
| `VTINT_FASTPATH=0` (13주차: `N_small_stack`, `N_many_maps`, `N_fd_exhausted` 3개 비교) | 앞의 둘은 정상 / 0, `N_fd_exhausted`는 `READONLY region=[maps-unavailable]` / 99 | C2·C9는 버퍼 수정으로, C10은 빠른 경로로 해결됨. 끄면 fail-closed 정책대로 탈락 |
| `VTINT_FASTPATH=0` (14주차 본측정: 테스트 99개 전체) | 95 통과 / 1 실패 / 3 skip, 실패는 `N_fd_exhausted` 하나 (`vfptr=0x500478 region=[maps-unavailable]`) | 빠른 경로가 판정을 바꾸는 곳은 C10 하나뿐. 다른 반례 수정은 빠른 경로에 기대지 않음 (`docs/results/week14/pytest_fastpath0.txt`) |

출처: `docs/week13/WORKLOG_구현.md`, 13주차 보고서 3절, 14주차 `docs/week14/EXPERIMENT_RESULTS.md` 표 5.

## 5. 남은 한계 (반례가 아니라 범위 밖이거나 시험하지 않은 것)

| 항목 | 내용 | 성격 | 시험 여부 |
|---|---|---|---|
| vtable 재사용 (C14) | 다른 진짜 vtable이나 같은 vtable의 다른 칸 | 원논문 한계 | 시험함 (`L_reuse`, `L_mid`) |
| `-O1/-O2`, PIE (C12·C13) | 거부만 하고 보호하지 않음 | 명세상 미지원 | 시험함 (B1~B3) |
| `.so` 안 읽기 전용 데이터 | 페일세이프 때문에 ID 검사가 면제됨 | 원논문 페일세이프와 같은 설계상 한계 | 시험 안 함 |
| 데이터 참조 패치 (R8) | relocation이 아니라 값 비교로 찾음 → 같은 정수 데이터가 있으면 잘못 바뀔 수 있음 | 원논문과의 차이 (PE relocation 없음) | 시험 안 함 |
| 심볼 없는(strip) 바이너리 | 가상 상속 그룹 앞쪽 vbase/vcall 칸을 못 잡음 | 명세상 미지원 | 시험 안 함 |
| 그룹 하나가 4088B 초과 | 둘째 페이지 주소점은 ID 검사 실패 가능 (도구가 경고 출력) | 명세상 미지원 | 시험 안 함 |
| maps 열기 실패 | vtsec 밖 vtable 호출은 fail-closed로 탈락 | 의도한 정책 | 시험함 (`VTINT_FASTPATH=0` + `N_fd_exhausted`) |
| 검사와 호출 사이 경쟁 (TOCTOU) | 검사 직후 다른 스레드가 vptr을 바꾸면 못 막음 | 원논문과 같은 구조상 한계 | 시험 안 함 |
