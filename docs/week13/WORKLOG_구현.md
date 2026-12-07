# 13주차 구현 작업 로그 (구현 담당)

> 목적: 테스트 담당의 반례(C1~C14, 수정 요청 R1~R12)를 받아 구현 버그를 고치고, 같은 입력으로 수정 전·후를 비교한다.
> 작업 위치: `week13/SSO_Vtint`, 브랜치 `week13-fix` (기준: `origin/tests` `0c15565`)
> 작성 방식: 단계마다 **무엇을 했는지 / 실행 명령 / 결과 / 판단**을 적는다. AI(Claude Code)가 작성·수정한 부분은 각 단계에 표시한다.
> 참고 문서: [`HANDOFF_구현팀.md`](HANDOFF_구현팀.md), [`COUNTEREXAMPLES.md`](COUNTEREXAMPLES.md), [`TEST_SUMMARY.md`](TEST_SUMMARY.md)

**결과 한 줄**: R1~R12를 모두 처리해 전체 99개 테스트가 **79 통과 / 20 실패 → 96 통과 / 3 skip(명시적 거부) / 0 실패**가 됐다(Docker). 고정 사례 3종은 수정 전·후 모두 기대와 같고, `tests/`는 바꾸지 않았다. 커밋은 아직 안 했다.

| 단계 | 내용 |
|---|---|
| 0 | 준비 (클론, 브랜치, Docker) |
| 1 | 기준선 재현 79/20 |
| 2 | 반례 분류 검토, 원논문 절 확인 |
| 3-1 ~ 3-7 | R12 → R4+R1 → R5 → R8 → R2+R9+R10 → R6+R3+R7 → R11 수정 |
| 4 | 전체 재실행, 수정 전·후 비교 |
| 5 | 14주차 실험 계획, 예비 측정, 보고서 초안, README 갱신 |

---

## 0단계. 준비

- 저장소 클론: `git clone -b tests https://github.com/baeseongjin123/SSO_Vtint.git` (week13 폴더)
  - 브랜치별 최신: `tests` 0c15565 (11/24) / `docs` 5985837 (11/22, README·TESTING.md만, tests에 미포함) / `VTint` 6fea608 (tests에 포함)
- 작업 브랜치: `git checkout -b week13-fix`
- 실행 환경: Docker Desktop 29.2.1, 이미지 `vtint-env`를 Dockerfile로 재빌드 (Ubuntu 22.04, g++ 11.4, pyelftools 0.31, capstone 5.0.1, LIEF 0.15.1, pytest 8.3.3)

## 1단계. 기준선 재현 (수정 전)

- 명령 (PowerShell, 저장소 루트):
  ```powershell
  docker run --rm --cap-add=SYS_PTRACE --security-opt seccomp=unconfined -v "${PWD}:/work" vtint-env bash -lc "bash scripts/test.sh -q -rf"
  ```
- 결과: **`20 failed, 79 passed in 50.52s`**. 테스트 담당이 11/24에 기록한 결과(79/20)와 같다.
  - 실패 20개 목록이 TEST_SUMMARY.md 1절의 20개와 정확히 같다(E2_multi_base2, E5_first, E5_all, C14_big_maps + 13주차 16개).
  - 고정 사례 3종(D)과 tc1~tc3(F)은 모두 통과.
- 원본 저장: [`worklog/00_baseline_pytest.txt`](../../results/week13_worklog/00_baseline_pytest.txt), [`worklog/00_baseline_week13_results.md`](../../results/week13_worklog/00_baseline_week13_results.md)
- 개발 중 빠른 반복은 WSL Ubuntu-22.04(g++ 11.4, LIEF 0.15.1, capstone 5.0.1 — Docker와 같은 버전)에서 하고, **판정용 결과는 항상 Docker에서** 다시 돌렸다.

## 2단계. 반례 분류 검토와 원논문 절 확인

COUNTEREXAMPLES.md의 분류(BUG 10 / SCOPE 3 / PAPER 1)를 원논문(week11 `03_1_2.pdf`, NDSS'15)과 대조했다. **분류는 그대로 유지**한다. 보고서에 넣을 근거 절은 다음과 같다.

| 반례 | 분류 | 원논문 근거 (확인한 위치) |
|---|---|---|
| C14 `L_reuse`, `L_mid` (다른 진짜 vtable 재사용) | PAPER | **VII. Security Analysis and Discussion** 첫 두 문단: "공격자는 읽기 전용 메모리의 기존 vtable을 재사용하는 것만 가능하다", "세밀한(fine-grained) vtable 검사 정책은 클래스 계층 정보가 필요해 바이너리 분석으로는 얻기 어렵다 → future work". IX. Conclusion에도 "*most* vtable reuse attacks"로 적혀 있어 전부는 막지 못함을 인정한다. |
| C11 `N_lib_object` (라이브러리 vtable) | SCOPE → 이번에 구현 | **V-F. Fail-Safe Check**: 보호되지 않은 모듈의 vtable에는 ID가 없으므로, ID가 틀리면 "그 vtable이 보호된 모듈 소속인지" 먼저 보고 아니면 읽기 전용 검사만 적용한다. |
| C12·C13 (-O1/-O2, PIE) | SCOPE | VII 마지막 문단: 바이너리 분석은 "주요 컴파일러의 패턴과 호출 규약"에 의존하며 패턴을 따르지 않는 바이너리는 열린 문제라고 밝힘. 원논문은 PE의 relocation table로 재배치(VI-A 부근)를 처리했고, 우리는 11·12주차에 `-no-pie -O0`만 지원 범위로 정했다. |
| C6 (slot ≥1 미계측) | BUG (12주차 '한계'에서 변경) | 원논문 IV장 BitCover 설명은 모든 가상 호출 지점 식별이 목표이다. 우리 패턴 매칭이 좁았던 것이므로 구현 버그가 맞다. |

- 참고: 추출 텍스트에서 2~5쪽은 그림 위주라 절 번호 일부가 빠진다. "F. Modularity and Compatibility Support"가 "Section V-E"를 참조하는 것으로 보아 설계 절은 IV, 구현 절은 V이다. 위 절 번호는 PDF 원문에서 한 번 더 눈으로 확인할 것.
- 바이너리 실측(WSL, `nm -S`): w13의 `_ZTV*`, `_ZTC*`(construction vtable), `_ZTT*`(VTT)는 모두 `.rodata`에 있고 심볼 크기(`st_size`)가 남아 있다. 예: `_ZTV2VD` 0x405198 크기 0xa8, `_ZTV2M3` 0x405460 크기 0x88. `.data.rel.ro`의 `_ZTVN10__cxxabiv1…`은 libstdc++ vtable의 copy relocation이라 이동 대상에서 빼야 한다.

## 3단계. 구현 버그 수정

각 항목은 **원인 → 수정 내용 → 확인 명령 → 결과** 순서로 적는다. 코드 수정은 AI(Claude Code)가 작성했고, 결과 확인은 테스트 실행 로그로 했다.

### 3-1. R12 지원하지 않는 입력 거부 (C12, C13) — `B1_O1`, `B2_O2`, `B3_pie_build`

- **원인 확인**: `-O1` 빌드를 objdump로 보면 가상 호출이 `call *(%rax)`, `call *0x8(%rax)` 같은 **메모리 간접 호출**이다. BitCover는 `call reg` 형태만 찾으므로 계측 0개인데 VRewriter는 그대로 성공(종료 0)했다. PIE는 `ET_DYN`이라 vtable 주소가 실행 때 바뀌는데 immediate 패치를 그대로 해서 결과물이 깨졌다.
  - 같은 프로그램의 `-O0` 빌드에는 RIP 상대 호출(`call *__libc_start_main@GOT`) 1개만 있고 `call [reg+disp]`는 0개였다 → `-O0`에서는 오탐 없이 구분 가능.
- **수정** (`src/tools/bitcover.py`, `src/tools/vrewriter.py`, `src/tools/vtint.py`):
  1. BitCover가 `call qword ptr [reg+disp]`(RIP·RSP 기준 제외)를 `unsupported_calls`로 따로 모은다.
  2. `check_supported()` 추가. 다음이면 `UnsupportedInput`을 올리고 **종료 코드 3**으로 거부한다.
     - PIE(`ET_DYN`)
     - 계측할 수 없는 메모리 간접 호출이 1개 이상
     - 확정 vtable이 있는데 계측된 가상 호출이 0개
  3. 의도적으로 부분 보호를 원하면 `--allow-partial`로 넘길 수 있게 했다(기본은 거부).
- **확인**: `pytest tests -k "B1_O1 or B2_O2 or B3_pie" -rs`
- **결과**: 3개 모두 **skip(도구가 명시적으로 거부 = 테스트가 허용하는 처리)**. 거부 메시지 예:
  ```
  [VRewriter] 거부: 계측할 수 없는 메모리 간접 호출 32개 (예: 0x402da2 call qword ptr [rax], ...). -O1 이상 최적화 빌드로 보임
  [VRewriter] 거부: PIE(ET_DYN) 입력은 지원하지 않음 ...
  ```
- 남은 한계: `-O1/-O2`의 `call [reg+disp]` 계측 자체는 구현하지 않았다(HANDOFF의 '선택' 항목). 14주차 '최적화 수준' 실험은 하지 않고 다른 변수를 쓴다.

### 3-2. R4 + R1 vtable 그룹 파싱 (C4, C1) — `E2_multi_base2`, `N_m3_pb/pc`, `N_vd_vr`, `N_vd_vb`

- **원인 확인** (w13 바이너리 `.rodata` 덤프):
  - `_ZTV2M3`(0x405460, 0x88B) = `[0][ti][PA쪽 5칸][-16][ti][PB쪽 3칸][-32][ti][PC쪽 3칸]`. 주소점이 0x405470, 0x4054a8, 0x4054d0 세 개인데, 12주차 파서는 offset-to-top ≠ 0 인 곳을 건너뛰어 첫 번째만 후보로 잡았다 → 2·3차 vptr 대입이 패치되지 않아 원래 `.rodata` 주소로 남음 → ID 오탐.
  - `_ZTV2VD`(0x405198, 0xa8B)는 맨 앞 두 칸이 vbase offset(0x10)·offset-to-top(0)이고 typeinfo가 +0x10에 있다. 12주차 파서는 offset-to-top==0 인 +0x08부터 잘라서 **+0x00의 vbase offset 칸이 복사되지 않았다** → vtsec에서 그 자리에 앞 테이블 값이 와서 VD→VB 변환이 엉뚱한 오프셋을 더함 → 크래시.
  - VTT(`_ZTT2VD` 0x405240, 7칸)는 vtable·construction vtable 주소점을 **데이터로** 가진다 → immediate 패치만으로는 못 바꾼다.
- **수정** (`src/tools/elfparser.py`, `src/tools/bitcover.py`, `src/tools/vrewriter.py`):
  1. 심볼이 있으면 `_ZTV*`, `_ZTC*`의 `st_size`로 **그룹 전체**를 후보로 잡는다. 그룹 안에서 값이 `_ZTI*`(typeinfo) 주소인 칸의 바로 다음을 모두 주소점(`addr_points`)으로 기록한다. 쓰기 가능 섹션(`.data.rel.ro`의 libstdc++ copy relocation)은 제외.
  2. 심볼이 없을 때(strip) 쓰는 기존 스캔에도 "바로 뒤의 `[음수 offset-to-top][같은 typeinfo][코드 포인터]`는 같은 그룹"을 추가했다. (가상 상속의 앞쪽 칸은 심볼 없이는 못 잡는다 → 한계로 기록)
  3. BitCover가 모든 주소점을 참조 대상으로 보고, VRewriter가 그룹을 통째로 vtsec에 복사한 뒤 모든 주소점을 새 주소로 매핑한다.
  4. **데이터 참조 패치**(R8과 같은 기능): `.rodata*`, `.data*` 섹션의 8바이트 정렬 칸 중 값이 후보 주소점과 같은 곳을 찾아 새 주소로 바꾼다(vtable 그룹 내부는 제외). VTT와 construction vtable이 이걸로 처리된다.
- **재작성 로그(발췌)**:
  ```
  [move] _ZTV2VD 0x405198 -> 0x500030 (168B, addr_points 0x4051b0->0x500048, 0x4051f0->0x500088, 0x405228->0x5000c0)
  [move] _ZTC2VD0_2VL 0x405278 -> 0x5000d8 (104B, addr_points 0x405290->0x5000f0, 0x4052c8->0x500128)
  [move] _ZTV2M3 0x405460 -> 0x5002a0 (136B, addr_points 0x405470->0x5002b0, 0x4054a8->0x5002e8, 0x4054d0->0x500310)
  [dref] .rodata@0x405240 _ZTT2VD  0x4051b0 -> 0x500048     (VTT 7칸, _ZTT2VR 2칸, _ZTT2VL 2칸 모두 패치)
  [dref] .data@0x409010 g_static_derived  0x405638 -> 0x500478
  ```
- **수동 확인** (보호 전 → 후, 출력·종료 코드):

  | 모드 | 보호 전 | 수정 전 보호 후 | 수정 후 보호 후 |
  |---|---|---|---|
  | `N_vd_vb` | `VD VB v=7` /0 | 크래시 sig11 | `VD VB v=7` /0 |
  | `N_vd_vr` | `VD VR` /0 | ID 오탐 /99 | `VD VR` /0 |
  | `N_m3_pb` | `M3 PB b=2` /0 | ID 오탐 /99 | `M3 PB b=2` /0 |
  | `N_m3_pc` | `M3 PC c=3` /0 | ID 오탐 /99 | `M3 PC c=3` /0 |
  | `K_heap_m3_pb/pc`, `K_heap_vd_vr` | 정상 /0 | READONLY /99 | READONLY /99 (유지) |

### 3-3. R5 페이지마다 ID (C5) — `E5_first`, `E5_all`

- **원인**: ID를 vtsec 맨 앞에 한 번만 썼다. 검사 루틴은 `vfptr & ~0xFFF`의 8바이트를 보므로 둘째 페이지 이후 vtable은 ID 불일치.
- **수정** (`src/tools/vrewriter.py`): vtable 그룹을 이어 붙이다가 **그룹이 페이지 경계를 넘게 되면 다음 페이지로 패딩하고 그 페이지 선두에 ID를 다시 쓴다.** 그룹 하나가 4088B보다 크면 경고를 남긴다(현실적으로 드묾 → 한계로 기록).
- **확인**: `fp_many.cpp`(vtable 201개) 재작성 → vtsec 17,840B = 5페이지, **5페이지 선두 모두 같은 ID** 확인(LIEF로 세그먼트 내용 덤프). `./manyh all` → `SUM 19900` /0.

### 3-4. R8 데이터 속 vtable 주소 패치 (C8) — `N_static`

- **원인**: `Derived g_static_derived;`는 상수 초기화라 g++가 `.data`(0x409010)에 vptr(0x405638)을 미리 써 둔다. 실행 중 생성자가 돌지 않으므로 immediate 패치로는 못 바꾼다.
- **수정**: 3-2의 4번(데이터 참조 패치)으로 함께 해결. 데이터 참조가 있는 vtable도 '확정'으로 본다(생성자 없이 전역 객체로만 쓰이는 클래스 대비).
- **수동 확인**: `N_static` 보호 후 `DERIVED F0` /0 (수정 전: ID 오탐 /99).
- 한계: 값 비교 방식이라 우연히 주소점과 같은 정수 데이터가 있으면 잘못 바뀔 수 있다. 원논문은 relocation 표를 쓰므로 이 문제가 없다(원논문과의 차이로 기록).

### 3-2~3-4 테스트 결과 (WSL)

- `pytest tests -k "N_vd or E2_multi_base2 or N_m3 or K_heap_m3 or K_heap_vd_vr or N_static or E5"` → **14 passed**
- 회귀: `pytest tests/test_fixed_cases.py tests/test_cases.py tests/test_build.py` → **40 passed** (고정 사례 3종 포함)

### 3-5. R2 + R9 + R10 검사 루틴의 maps 읽기 재작성 (C2, C9, C10) — `N_small_stack`, `C14_big_maps`, `N_fd_exhausted`

- **원인**:
  - R2: `char buf[65536]` — 검사 한 번에 스택 64KB 사용 → 스택 64KB 스레드에서 스택 프로빙 지점(`orq $0x0,(%rsp)`) 크래시.
  - R9: 64KB까지만 읽고 잘라서, maps가 그보다 크면 뒤쪽 매핑을 못 찾아 `unmapped` → READONLY 오탐.
  - R10: `open` 실패(fd 고갈) → 내용 0바이트 → 매핑 없음 → 오탐.
- **수정** (`src/runtime/vtint_check.c` 전면 재작성, `src/tools/vrewriter.py`):
  1. **512B 버퍼로 EOF까지 반복 읽기 + 문자 단위 줄 파서**(상태 기계). 줄이 버퍼 경계에서 잘려도 상태가 이어지므로 조각 이어 붙이기가 필요 없다. 필요한 매핑을 찾으면 바로 중단. 스택 사용은 1KB 미만, maps 크기 제한 없음.
  2. **빠른 경로**: vfptr이 `[VTSEC_START, VTSEC_END)`(VRewriter가 만든 R 권한 세그먼트) 안이면 maps를 읽지 않고 ID만 본다. VRewriter가 `-DVTSEC_START/-DVTSEC_END`를 넣어 컴파일한다. 정상 가상 호출은 전부 이 경로라 **syscall 0번**.
  3. maps를 못 열면 **fail-closed**(vtsec 밖 vfptr은 `READONLY region=[maps-unavailable]`로 탈락)로 정책을 정하고 메시지를 구분했다.
  4. 읽기 권한 없는 페이지(`---p`)면 ID를 읽다 죽지 않도록 먼저 탈락.
  5. 줄 파서가 inode·dev까지 읽어 둔다(→ 3-7 R11 페일세이프에서 사용).
  6. 14주차 실험용으로 `VTINT_FASTPATH=0` 환경 변수를 주면 빠른 경로 없이 빌드된다.
- **확인 1** — `pytest tests -k "small_stack or N_threads or big_maps or many_maps or fd_exhausted or test_check_routine"` → **18 passed** (단위 테스트 C1~C14 포함)
- **확인 2** — 빠른 경로를 끈 빌드(`VTINT_FASTPATH=0`)로 원인 분리:

  | 모드 | 빠른 경로 켬 | 빠른 경로 끔 | 해석 |
  |---|---|---|---|
  | `N_small_stack` | 정상 /0 | 정상 /0 | 작은 버퍼만으로 R2 해결 |
  | `N_many_maps` | 정상 /0 | 정상 /0 | 반복 읽기로 해결 |
  | `N_fd_exhausted` | 정상 /0 | `READONLY region=[maps-unavailable]` /99 | **빠른 경로가 있어야 해결.** 끄면 fail-closed 정책대로 탈락 |
  | `K_heap_slot0`, `K_ro_slot0` | READONLY/99, ID/99 | 같음 | 탐지 능력은 그대로 |

- 남은 한계: vtsec 밖 vtable(라이브러리 등)을 쓰는 호출은 여전히 maps가 필요하므로, fd가 바닥난 상태에서 라이브러리 vtable 호출은 탈락한다(fail-closed, 의도된 정책).

### 3-6. R6 + R3 + R7 계측 범위와 트램펄린 (C6, C3, C7) — `K_heap_slot1/3`, `K_heap_wide20`, `K_heap_vdtor`, `K_ro_slot1`, `K_heap_args`, `N_vdtor`, `N_args`

- **원인 확인** (w13 objdump, Intel 문법):
  ```
  slot 1  : mov rax,[rbp-0x140]; mov rax,[rax]; add rax,0x8;  mov rdx,[rax]; ...; call rdx
  slot 20 : mov rax,[rax]; add rax,0xa0; mov rdx,[rax]
  delete p: mov rdx,[rax]; add rdx,0x30; mov rdx,[rdx]; mov rdi,rax; call rdx     ← base=rdx, this=rax
  sum6    : mov rax,[rax]; add rax,0x20; mov r10,[rax]; (인자 계산 24개 명령) ...; call r10
  ```
  - R6: BitCover는 slot load **바로 앞**이 base load여야만 인정했다. slot k≥1은 사이에 `add base, k*8`이 있어서 놓쳤다.
  - R7: call에서 거꾸로 최대 10개 명령까지만 slot load를 찾았다. `sum6` 호출은 24개(BitCover 실측 gap_insns).
  - R3: 트램펄린이 base 레지스터만 저장했다. 검사 함수가 rax·rcx·rdx·rsi·rdi·r8~r11을 덮어쓴다.
- **R3 재현** (R6·R7만 고치고 트램펄린은 그대로 둔 상태): `N_vdtor` 보호 후 **크래시**(Segmentation fault). `K_heap_slot1/vdtor/args`는 READONLY/99로 바뀜 → 계측은 붙었지만 정상 경로를 깨뜨린다. HANDOFF 문서의 관찰과 같다.
- **수정**:
  1. `src/tools/bitcover.py` — base load와 slot load 사이의 `add base_reg, imm` 한 개를 허용하고, 그 바이트를 slot 쪽에 같이 넣는다. 역추적 범위를 10 → **64**개 명령으로 늘림(그 사이 slot 레지스터를 덮어쓰는 명령이 있으면 지금처럼 거부). 안전장치 두 개를 추가했다: (a) base/slot load가 RIP 상대 주소면 거부(트램펄린으로 옮기면 주소가 틀어짐), (b) 함수 안 직접 분기의 목적지가 윈도우 중간이면 거부.
  2. `src/tools/vrewriter.py` `build_trampoline` — 다음 순서로 바꿨다.
     ```
     <base load>; lea rsp,[rsp-128]        ; red zone 보호 (플래그 불변)
     pushfq; push rax,rcx,rdx,rsi,rdi,r8,r9,r10,r11
     push rbp; mov rdi,<base>; mov rbp,rsp; and rsp,-16   ; 호출 지점 정렬과 무관하게 16B 정렬
     movabs rax,&__vtint_check; call rax
     mov rsp,rbp; pop rbp; pop r11..rax; popfq; lea rsp,[rsp+128]
     [add base,k*8]; <slot load>; jmp resume
     ```
- **결과** (수동, 보호 후):

  | 모드 | 수정 전 | R6·R7만 | R6·R7·R3 |
  |---|---|---|---|
  | `K_heap_slot1` / `slot3` / `wide20` | 탐지 없이 실행 /0 | READONLY /99 | READONLY /99 |
  | `K_heap_vdtor` | 탐지 없이 실행 /0 | READONLY /99 | READONLY /99 |
  | `K_heap_args` | 탐지 없이 실행 /0 | READONLY /99 | READONLY /99 |
  | `K_ro_slot1` | 탐지 없이 실행 /0 | ID /99 | ID /99 |
  | `N_vdtor` | 정상 (계측 안 돼서) | **크래시** | 정상 /0 |
  | `N_args`, `N_slot1/3`, `N_wide20` | 정상 (계측 안 돼서) | 정상 | 정상 /0 (이제 계측된 상태에서 통과) |

- 계측 수: w13의 `call reg` 간접 호출 **32개 전부 계측**(수정 전 18개). slot load~call 사이 명령 수 분포: 2개 28곳, 1개 2곳, 24개 2곳.

### 3-7. R11 라이브러리 vtable 페일세이프 (C11) — `N_lib_object`

- **원인**: R6을 고치면 `e.what()`(slot 2)이 계측되는데, 그 vtable은 libstdc++.so 안(`r--p`)에 있어 ID가 없다 → 오탐. 원논문 **V-F Fail-Safe Check**의 규칙("보호되지 않은 모듈의 vtable은 읽기 전용 검사만")이 없었다.
- **수정** (`src/runtime/vtint_check.c`): maps 줄 파서가 dev·inode를 읽는다. 검사 루틴 자신의 주소(`&__vtint_check`)가 든 매핑 = 보호된 실행 파일로 보고, ID가 틀렸을 때 vtbl의 매핑이 **inode≠0(파일 매핑)이면서 다른 파일**이면 통과시킨다. 실행 파일 자신의 `.rodata`, 익명 매핑(힙·mmap)은 그대로 ID로 탈락한다. 원논문은 PEB를 순회해 모듈에 vtsec·ID가 있는지 보는데, 우리는 maps의 파일 정보로 같은 판단을 한다(원논문과의 차이).
  - 비교 실험을 위해 `VTINT_FAILSAFE=0`으로 재작성하면 페일세이프 없이 빌드된다.
- **결과** (R6·R3 적용 상태에서 켬/끔 비교):

  | 모드 | 페일세이프 끔 | 페일세이프 켬 |
  |---|---|---|
  | `N_lib_object` | `ID vfptr=0x7f58…2318 region=[r--p]` /99 (오탐) | `LIB WHAT` /0 |
  | `N_lib_derived` | 정상 /0 | 정상 /0 |
  | `K_ro_slot0` (익명 r--p 사본) | ID /99 | ID /99 (탐지 유지) |
  | 단위 테스트 C6 `rodata`, C7 `code` (실행 파일 자신의 매핑) | ID | ID (탐지 유지) |

- 남은 한계(원논문 한계와 같은 성격): 라이브러리 안의 **다른 읽기 전용 데이터**를 가짜 vtable로 쓰면 READONLY는 통과하고 ID는 면제되므로 막지 못한다. 원논문 V-F도 "보호되지 않은 모듈에 대해서는 읽기 전용만 강제"한다고 명시한다.

### 3단계 중간 결과 (WSL 전체)

`pytest tests -rf` → **96 passed, 3 skipped** (skip 3개 = B1_O1, B2_O2, B3_pie_build: 도구가 명시적으로 거부, 테스트가 허용하는 처리).

## 4단계. 전체 재실행과 수정 전·후 비교 (Docker)

- 명령: `docker run --rm --cap-add=SYS_PTRACE --security-opt seccomp=unconfined -v "${PWD}:/work" vtint-env bash -lc "bash scripts/test.sh -q -rfs"`
- 결과: **`96 passed, 3 skipped in 51.12s`** (수정 전 `79 passed, 20 failed`). 원본: [`worklog/01_after_pytest.txt`](../../results/week13_worklog/01_after_pytest.txt), [`worklog/01_after_week13_results.md`](../../results/week13_worklog/01_after_week13_results.md)
- 저장: `bash tests/save_results.sh week13_after` → [`results/week13_after/`](../../results/week13_after/) (`before_after.md`, `week13_results.md`, `pytest_output.txt` = 96 passed / 3 skipped, `env.txt`, `saved_at.txt` = 2026-11-29 12:40 UTC)
- 고정 사례: `before_after.md`의 victim·tc1~tc3 12줄 모두 기대 일치(O). **`tests/` 아래 파일은 하나도 바꾸지 않았다**(`git status`로 확인: 수정 파일은 `src/tools/*.py` 4개 + `src/runtime/vtint_check.c`).
- 오케스트레이터: `python3 src/tools/vtint.py demo --build` → "모든 시나리오 기대 결과와 일치 ✔" (보호 전 inject·rodata = HIJACKED/66, 보호 후 READONLY·ID/99)
- 계측 수 비교(원래 코드 `origin/tests`의 bitcover.py vs 수정본, 같은 w13 바이너리):

  | | 확정 vtable | 계측된 가상 호출 | vtable 참조(코드) | vtable 참조(데이터) |
  |---|---|---|---|---|
  | 수정 전 | 14 | **18** | 26 | — |
  | 수정 후 | 16 | **32** | 36 | 12 |

  (확정 vtable 16 = construction vtable 2개 추가. 코드 참조 36 = 2·3차 주소점 대입 추가)

| 테스트 묶음 | 수정 전 | 수정 후 |
|---|---|---|
| 13주차 N(정상) 19 | 12 통과 / 7 실패 | **19 통과** |
| 13주차 K(계측 범위) 11 | 5 / 6 | **11 통과** |
| 13주차 L(원논문 한계) 2 | 2 / 0 | 2 통과 (탐지 없음 유지) |
| 13주차 B(빌드 옵션) 3 | 0 / 3 | **3 skip (명시적 거부)** |
| 12주차 E2·E5·C14 4개 | 0 / 4 | **4 통과** |
| 고정 사례 D + tc1~3 F + 나머지 | 모두 통과 | 모두 통과 |
| **합계 99** | **79 / 20** | **96 통과 / 3 skip / 0 실패** |

## 5단계. 14주차 실험 계획과 보고서 초안

- 예비 측정: 가상 호출 1회당 시간 (Docker, `experiments/pilot_week13/run.sh`, 원본 [`worklog/02_bench_pilot.txt`](../../results/week13_worklog/02_bench_pilot.txt))

  | 수준 | 중앙값 (ns) | 비고 |
  |---|---|---|
  | plain (검사 끔) | 2.73 | 5회 |
  | fast (검사 + vtsec 빠른 경로) | 15.19 | 5회, plain 대비 약 5.6배 |
  | slow (검사 + 호출마다 maps 조회, `VTINT_FASTPATH=0`) | 6,223.6 | 3회, 약 2,300배 |

  같은 날 첫 실행은 3.55 / 22.0 / 11,010ns로 실행마다 편차가 커서 14주차에는 30회 반복·중앙값으로 정했다.
- 작성한 문서:
  - [`EXPERIMENT_PLAN_week14.md`](EXPERIMENT_PLAN_week14.md) — 변수(검사 방식 3수준) / 지표(호출당 ns, 배수, 판정 정확도) / 반복(30회, 중앙값+IQR) / 조건
  - [`REPORT_week13_초안.md`](REPORT_week13_초안.md) — 과제 11쪽 항목 순서대로 작성. PDF로 옮겨 제출
  - 루트 `README.md` 3·5절을 13주차 기준으로 갱신(12주차 피드백 "README와 보고서를 같은 시점으로")

## 검토할 때 볼 것 (사용자 확인 필요)

1. 원논문 절 번호 **V-F**(Fail-Safe Check), **VII**(Security Analysis)를 PDF 원문에서 눈으로 확인.
2. 코드 diff 리뷰: `git diff origin/tests -- tools runtime` (434줄 추가, 111줄 삭제).
3. 아직 **커밋·푸시하지 않았다.** 브랜치 `week13-fix`에 작업 트리 변경으로만 있다.
4. 테스트 담당 문서(COUNTEREXAMPLES.md, TEST_SUMMARY.md, HANDOFF)는 건드리지 않았다. 수정 결과를 그쪽에도 반영할지는 팀에서 결정.
5. 보고서 초안을 PDF로 옮겨 **11/30 23:59까지** 팀당 1부 제출.
