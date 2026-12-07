# VTint 구조 설명 (13주차, `VTintver2` 브랜치 기준)

> 대상: 팀원 전체. 12주차 구조를 알고 있다고 가정하지 않고, 5개 파트가 각각 **무엇을 받아서 무엇을 내놓는지**, **어떤 순서로 동작하는지**, **13주차에 무엇이 바뀌었는지**를 코드 위치와 함께 정리했다.
> 수정 과정과 실행 결과: [`WORKLOG_구현.md`](WORKLOG_구현.md) · 수정 전·후 애니메이션: [`animation_week13.html`](animation_week13.html) · 반례 목록: [`COUNTEREXAMPLES.md`](COUNTEREXAMPLES.md)
> R1~R12는 테스트 담당의 수정 요청 번호([`HANDOFF_구현팀.md`](HANDOFF_구현팀.md)), C1~C14는 반례 번호다.

---

## 0. 전체 흐름

```
  입력: g++ -O0 -no-pie 로 만든 ELF 실행 파일 (보호 전)
     │
     ▼
 ① PEParser (src/tools/elfparser.py, ELFParser 클래스)
     │   섹션·심볼을 읽어 "후보 vtable 그룹" 목록을 만든다
     ▼
 ② BitCover (src/tools/bitcover.py)
     │   기계어를 디스어셈블해 "가상 호출 지점"과 "vtable 주소 참조(코드·데이터)"를 찾는다
     ▼
 ③ 입력 검사 (src/tools/vrewriter.py, check_supported)          ← 13주차 신규
     │   보호할 수 없는 입력이면 여기서 종료 코드 3으로 멈춘다
     ▼
 ④ VRewriter (src/tools/vrewriter.py, VRewriter.rewrite)
     │   vtable 을 vtsec 으로 옮기고, 참조를 패치하고, 가상 호출마다 트램펄린을 단다
     ▼
  출력: 보호된 ELF 실행 파일
     │
     ▼  (실행할 때)
 ⑤ 검사 루틴 (src/runtime/vtint_check.c, __vtint_check)
         가상 호출 직전마다 실행되어 vptr 가 가리키는 곳을 검사한다
```

①~④는 **보호 바이너리를 만들 때 한 번** 실행되는 파이썬 도구다. ⑤는 C 코드인데, ④가 컴파일해서 **보호 바이너리 안에 넣어 두고**, 보호 바이너리가 실행될 때마다 동작한다.

실행 명령은 12주차와 같다.

```bash
python3 src/tools/vrewriter.py out/victim_vuln out/victim_hardened     # ①~④ 한 번에
python3 src/tools/vtint.py pipeline out/victim_vuln out/victim_hardened # 같은 일 + 단계별 출력
python3 src/tools/vtint.py demo --build                                 # 고정 사례 3종 보호 전·후 비교표
```

### 파트 사이에 오가는 데이터

| 만드는 곳 | 이름 | 내용 | 쓰는 곳 |
|---|---|---|---|
| ① | `candidate_vtables` | vtable 그룹 목록 (`vaddr`, `size`, `addr_points`, …) | ②, ④ |
| ② | `vtables` (+ `confirmed`) | ①의 목록에 "코드나 데이터에서 실제로 참조되는가" 표시 | ③, ④ |
| ② | `vcall_sites` | 계측할 가상 호출 지점과 그 윈도우(바꿔 칠 명령 구간) | ③, ④ |
| ② | `vref_sites` | 코드 안의 vtable 주소 상수 (생성자의 `mov $주소`) | ④ |
| ② | `data_ref_sites` | 데이터 섹션 안의 vtable 주소 칸 (VTT, 전역 객체) — 13주차 신규 | ④ |
| ② | `unsupported_calls` | 계측할 수 없는 `call [reg+disp]` 목록 — 13주차 신규 | ③ |
| ④ | `meta` (JSON 출력) | ID, vtsec 주소, 옮긴 vtable, 계측 수, 패치 수 | 테스트(`conftest.py`) |

---

## ① PEParser — vtable 후보 찾기

**파일**: `src/tools/elfparser.py` · **클래스**: `ELFParser` · **주요 함수**: `find_candidate_vtables()` → `_symbol_vtable_groups()` / `_scan_vtables()`

원논문의 PEParser 를 ELF 에 맞춘 것이라 이름이 ELFParser 다.

### 하는 일
보호 전 바이너리에서 **vtable 이 어디에 있는지** 찾는다. 이 목록이 있어야 ②가 "이 상수가 vtable 주소인가"를 판단하고, ④가 vtable 을 옮길 수 있다.

### 입력 / 출력
- 입력: ELF 파일 경로
- 출력: `candidate_vtables` 목록. 항목 하나 = vtable 그룹 하나

| 필드 | 뜻 | 예 (`_ZTV2M3`) |
|---|---|---|
| `name` | 심볼 이름 | `_ZTV2M3` |
| `vaddr` | 그룹 시작 주소 | `0x405460` |
| `size` | 그룹 전체 크기 | `136` (0x88) |
| `addr_points` | 객체의 vptr 가 가리킬 수 있는 위치 전부 | `[0x405470, 0x4054a8, 0x4054d0]` |
| `addr_point` | 첫 번째 주소점 (12주차 호환용) | `0x405470` |
| `entries` | 첫 주소점 뒤의 함수 주소들 (출력용) | |
| `source` | `symbol` 또는 `scan` | `symbol` |

### 동작 순서 (13주차)
1. 섹션 목록을 읽어 실행 영역(`.text`, `.plt` 등)과 **읽기 전용 비실행 영역**(`.rodata` 등)을 나눈다.
2. 심볼 표(`.symtab`, `.dynsym`)를 읽는데, 이름·주소와 함께 **크기(`st_size`)**도 저장한다.
3. 심볼에 `_ZTV…`(vtable) 또는 `_ZTC…`(construction vtable)가 있으면 `_symbol_vtable_groups()`를 쓴다.
   - 심볼의 `[주소, 주소+크기)`가 읽기 전용 섹션 안에 통째로 있어야 한다. 쓰기 가능 섹션에 있는 것(`.data.rel.ro`의 libstdc++ vtable copy relocation)은 우리 것이 아니므로 뺀다.
   - 그룹 안을 8바이트씩 보며 값이 `_ZTI…`(typeinfo) 심볼 주소인 칸을 찾는다. **그 다음 칸이 주소점**이다.
   - typeinfo 가 없는(`-fno-rtti`) 경우는 `[0][0][함수 주소]`로 시작하면 +16 을 주소점으로 본다.
4. 심볼이 없으면(strip) `_scan_vtables()`로 12주차 방식의 패턴 스캔을 한다. `[offset-to-top=0][typeinfo][코드 주소…]`를 찾고, 바로 뒤에 `[음수 offset-to-top][같은 typeinfo][코드 주소…]`가 이어지면 같은 그룹으로 묶는다.

### 왜 그룹 단위인가
C++ 컴파일러(Itanium ABI)는 다중·가상 상속 클래스의 vtable 을 **여러 조각이 붙은 하나의 덩어리**로 만든다.

```
_ZTV2M3 (struct M3 : PA, PB, PC)              _ZTV2VD (struct VD : VL, VR, 가상 기반 VB)
+0x00  0          offset-to-top               +0x00  0x10       vbase offset ← 변환 코드가 vptr-24 로 읽음
+0x08  _ZTI2M3                                +0x08  0          offset-to-top
+0x10  M3::pa…    ← 주소점 1 (PA*)            +0x10  _ZTI2VD
+0x38  -16                                    +0x18  …          ← 주소점 1
+0x40  _ZTI2M3                                …                 (주소점 3개, 168바이트)
+0x48  M3::pb…    ← 주소점 2 (PB*)
+0x60  -32
+0x68  _ZTI2M3
+0x70  M3::pc…    ← 주소점 3 (PC*)
```

- 12주차 파서는 offset-to-top 이 0 인 곳부터 잘라서 **2·3차 주소점을 놓쳤고**(→ C4, ID 오탐), 가상 상속 vtable 의 **맨 앞 vbase offset 칸을 빼먹었다**(→ C1, 크래시).
- 심볼 크기를 쓰면 컴파일러가 정한 경계를 그대로 쓰므로 추측이 필요 없다.

### 13주차 변경 요약
| 변경 | 관련 | 확인 테스트 |
|---|---|---|
| 심볼 크기 기반 그룹 식별, 주소점 전부 기록 | R1, R4 (C1, C4) | `N_vd_vb`, `N_m3_pb/pc`, `N_vd_vr`, `E2_multi_base2` |
| strip 바이너리용 스캔에 2·3차 테이블 묶기 추가 | R4 | (테스트 바이너리는 심볼이 있어 직접 시험 안 됨) |

### 한계
- strip 된 바이너리에서는 가상 상속 vtable 의 앞쪽 칸(vbase/vcall offset)을 찾지 못한다.
- `.rodata` 등 읽기 전용 섹션에 있는 vtable 만 대상이다(`-no-pie` g++ 기준으로는 모두 여기 있다).

---

## ② BitCover — 가상 호출과 vtable 참조 찾기

**파일**: `src/tools/bitcover.py` · **클래스**: `BitCover` · **주요 함수**: `analyze()`, `_match_vcall()`, `data_refs()`, `run()`

### 하는 일
capstone 으로 실행 영역을 디스어셈블해서 세 가지를 찾는다.
1. **가상 호출 지점** — 검사를 끼워 넣을 곳 (`vcall_sites`)
2. **vtable 주소 참조** — vtable 을 옮긴 뒤 새 주소로 바꿔야 할 곳 (`vref_sites`, `data_ref_sites`)
3. **계측할 수 없는 호출** — ③ 입력 검사의 판단 재료 (`unsupported_calls`)

그리고 ①의 후보 중 **실제로 참조되는 것만 `confirmed`(확정)**으로 표시한다. ④는 확정된 vtable 만 옮긴다.

### 1. 가상 호출 지점 (`_match_vcall`)
g++ `-O0`의 가상 호출은 이렇게 생겼다.

```
mov rax,[rbp-0x140]   ; 객체 포인터
mov rax,[rax]         ; ┐ base load : rax = vptr          ┐
add rax,0x8           ; │ (slot 1 이상일 때만 있음)        │ 이 구간 = "윈도우"
mov rdx,[rax]         ; ┘ slot load : rdx = vtable[slot]  ┘ → jmp 트램펄린 으로 바꿔 친다
mov rdi,rax           ; this 등 인자 준비 (0개 ~ 수십 개)
call rdx              ; 가상 호출
```

찾는 순서:
1. `call 레지스터`를 만나면 그 레지스터(rS)를 기억한다.
2. 거꾸로 **최대 64개 명령**(`BACKTRACK`)을 올라가며 `mov rS,[rB+d]`(slot load)를 찾는다. 사이에 rS 를 덮어쓰는 명령이 있으면 포기한다.
3. slot load 바로 앞이 `add rB, 상수`면 함께 포함한다.
4. 그 앞이 `mov rB,[무엇]`(base load)이면 가상 호출로 인정한다.
5. 안전장치 — 다음 경우는 계측하지 않는다.
   - base/slot load 가 RIP 기준 주소를 쓴다 → 트램펄린으로 옮기면 주소가 틀어진다.
   - 함수 안의 다른 분기가 윈도우 중간으로 들어온다 → 윈도우를 jmp 로 덮으면 그 분기가 깨진다.
   - 윈도우가 5바이트보다 짧다 → `jmp rel32`(5바이트)를 넣을 수 없다.

결과 `vcall_sites` 항목에는 윈도우 주소·길이, base 레지스터, base load 바이트, `[add +] slot load` 바이트, 복귀 주소가 들어간다.

### 2. vtable 주소 참조
- **코드 상수** (`vref_sites`, 12주차부터): 명령의 즉시값이 어떤 주소점과 같으면 기록한다. 생성자·소멸자의 `mov $0x405638, …`(vptr 대입)이 여기 해당한다.
- **데이터 칸** (`data_ref_sites`, 13주차 신규, `data_refs()`): `.rodata*`, `.data*` 섹션을 8바이트 단위로 읽어 값이 주소점과 같은 칸을 기록한다(vtable 그룹 안쪽은 제외). 다음 두 경우 때문에 필요하다.
  - **VTT**(`_ZTT2VD` 등): 가상 상속 클래스를 생성하는 도중 쓸 vtable 주소를 모아 둔 데이터 표. (R1)
  - **상수 초기화 전역 객체**(`Derived g_static_derived;`): 컴파일러가 `.data`에 vptr 값까지 미리 써 둬서 생성자가 실행되지 않는다. (R8)
- 원논문은 PE 의 relocation 표로 이런 참조를 찾는다. `-no-pie` ELF 에는 그 정보가 없어서 값 비교를 쓴다.

### 3. 계측할 수 없는 호출
`call qword ptr [레지스터+오프셋]`을 센다. RIP 기준(라이브러리 함수 호출)과 RSP 기준은 가상 호출이 아니므로 뺀다. `-O1` 이상에서 가상 호출이 이 형태가 된다.

### 13주차 변경 요약
| 변경 | 관련 | 확인 테스트 |
|---|---|---|
| base·slot load 사이 `add` 허용 | R6 (C6) | `K_heap_slot1/3`, `K_heap_wide20`, `K_heap_vdtor`, `K_ro_slot1` |
| 역추적 10 → 64개 명령 | R7 (C7) | `K_heap_args` (slot load~call 사이 24개 명령) |
| RIP 기준·분기 목적지 안전장치 | R6 부수 | 전체 회귀 |
| 모든 주소점을 참조 대상으로 | R4 | `N_m3_*` |
| 데이터 칸 참조 탐지 | R1, R8 | `N_vd_vb`, `N_static` |
| 계측 불가 호출 집계 | R12 | `B1_O1`, `B2_O2` |

결과(w13 테스트 프로그램): 계측된 가상 호출 **18 → 32개(전체)**, 확정 vtable 14 → 16, 코드 참조 26 → 36, 데이터 참조 0 → 12.

### 한계
- `-O1` 이상의 `call [reg+disp]`는 계측하지 못한다(③에서 거부).
- 데이터 참조는 값 비교라, 우연히 주소점과 같은 정수 데이터가 있으면 함께 바뀐다.

---

## ③ 입력 검사 — 보호할 수 없는 입력 거부 (13주차 신규)

**파일**: `src/tools/vrewriter.py` · **함수**: `check_supported()`, 예외 `UnsupportedInput` · **호출 위치**: `VRewriter.__init__` 마지막 줄 (재작성 시작 전)

### 하는 일
①②의 결과를 보고, 보호 바이너리를 만들어도 **보호가 안 되거나 결과물이 깨지는 입력**이면 아무것도 쓰지 않고 멈춘다. 12주차에는 이런 입력도 "성공"으로 끝나서, 사용자는 보호됐다고 믿게 됐다(C12, C13).

### 거부 기준 (위에서부터 차례로 확인)
| 순서 | 기준 | 판단 방법 | `--allow-partial`로 넘김 |
|---|---|---|---|
| 1 | PIE 바이너리 | ELF 헤더 `e_type == ET_DYN` | 불가 (항상 거부) |
| 2 | 계측할 수 없는 간접 호출 존재 | ②의 `unsupported_calls`가 1개 이상 | 가능 |
| 3 | 확정 vtable 이 있는데 계측 0개 | `confirmed` 1개 이상 && `vcall_sites` 0개 | 가능 |

- **PIE**: 실행할 때마다 주소가 바뀌므로 절대 주소 패치와 고정 주소 vtsec 이 성립하지 않는다. 12주차 코드로 재작성하면 정상 입력에서도 크래시가 났다.
- **간접 호출**: 테스트 프로그램을 `-O1/-O2`로 빌드하면 32개, `-O0`에서는 0개 → 지원 범위인 `-O0` 입력은 걸리지 않는다.
- **계측 0개**: 2가 놓친 경우를 막는 마지막 안전장치.

### 거부 시 동작
`UnsupportedInput` 예외 → `vrewriter.py`/`vtint.py pipeline`이 이유를 출력하고 **종료 코드 3**. 출력 파일은 만들지 않는다.

```
[VRewriter] 거부: 계측할 수 없는 메모리 간접 호출 32개 (예: 0x402da2 call qword ptr [rax], ...).
-O1 이상 최적화 빌드로 보임 → 보호가 불완전하므로 거부 (-O0 로 다시 빌드하거나 --allow-partial)
[VRewriter] 거부: PIE(ET_DYN) 입력은 지원하지 않음: ...
```

테스트 `B1_O1`, `B2_O2`, `B3_pie_build`는 "도구가 명시적으로 거부하면 허용"으로 짜여 있어 **skip** 처리된다.

### 한계
- **거부는 보호가 아니다.** 이 입력들은 여전히 보호되지 않는다.
- `call 레지스터` 형태 중 일부만 계측된 **부분 계측**은 잡지 못한다(계측이 1개 이상이면 통과).
- g++ `-O0`만 확인했다. 다른 컴파일러가 `-O0`에서도 `call [reg+disp]`를 만들면 거부될 수 있다.

---

## ④ VRewriter — 보호 바이너리 만들기

**파일**: `src/tools/vrewriter.py` · **클래스**: `VRewriter` · **주요 함수**: `rewrite()`, `build_trampoline()`, `build_check_blob()`

### 하는 일
원본 바이너리에 새 세그먼트 두 개를 더하고, 기존 코드·데이터 몇 곳을 고쳐서 보호 바이너리를 쓴다(LIEF 사용).

```
보호 바이너리 메모리 배치
0x400000~  원본 코드·데이터 (일부 바이트만 패치됨)
0x500000   vtsec  (R)   : [ID][vtable 그룹…][0 패딩] | [ID][vtable 그룹…] | …   4KB 페이지마다 ID
0x600000   code   (R+X) : [__vtint_check (⑤를 컴파일한 것)][트램펄린 1][트램펄린 2]…
```

### `rewrite()` 단계
**1단계 — vtsec 만들기** (R1, R4, R5)
- 랜덤 8바이트 ID 를 하나 뽑는다(재작성할 때마다 다름).
- 확정 vtable 그룹을 원본 바이트 그대로 이어 붙인다.
- 그룹이 4KB 페이지 경계를 넘게 되면 0 으로 채워 페이지를 끝내고, **새 페이지 선두에 ID 를 다시 쓴 뒤** 그룹을 놓는다. 그래서 모든 vtable 의 페이지 선두에 ID 가 있다. (그룹 하나가 4088바이트를 넘으면 경고)
- 그룹마다 **모든 주소점의 새 주소**를 계산해 `newpoint`(옛 주소점 → 새 주소점) 표를 만든다.

**2단계 — 검사 코드와 트램펄린** (R3, R10)
- `build_check_blob()`이 ⑤(`src/runtime/vtint_check.c`)를 gcc 로 컴파일해 0x600000 에 놓일 바이트 덩어리를 만든다. 이때 `-DVTINT_ID=…`(1단계의 ID)와 `-DVTSEC_START/-DVTSEC_END`(vtsec 범위, ⑤의 빠른 경로용)를 넣는다.
- 가상 호출 지점마다 트램펄린을 만들고, 원래 윈도우는 `jmp 트램펄린` + `nop`으로 바꿔 친다.

트램펄린 (13주차):
```
<원래 base load>              ; rB = vptr
lea rsp,[rsp-128]             ; 함수가 스택 아래 임시로 둔 값(red zone)을 건드리지 않게
pushfq                        ; 플래그 저장
push rax,rcx,rdx,rsi,rdi,r8,r9,r10,r11   ; 호출 규약상 검사 함수가 덮어쓸 수 있는 9개 저장
push rbp
mov  rdi, rB                  ; 검사할 값 = vptr
mov  rbp, rsp
and  rsp, -16                 ; 호출 규약이 요구하는 16바이트 정렬
movabs rax, __vtint_check
call rax                      ; 공격이면 여기서 종료 99, 아니면 복귀
mov  rsp, rbp
pop  rbp
pop  r11 … rax
popfq
lea rsp,[rsp+128]
<원래 [add +] slot load>      ; rS = vtable[slot]
jmp  <원래 윈도우 다음 명령>
```
12주차는 base 레지스터 하나만 저장했다. `delete p`처럼 윈도우 밖에서 rax 에 `this`를 넣어 두고 `call` 직전에 다시 쓰는 코드에서, 검사 함수가 rax 를 덮어써 크래시가 났다(C3).

**3단계 — 코드 상수 패치**: `vref_sites`의 즉시값을 `newpoint`의 새 주소로 바꾼다(4바이트).

**3b단계 — 데이터 칸 패치** (13주차 신규, R1, R8): `data_ref_sites`의 8바이트 칸을 새 주소로 바꾼다. VTT 와 상수 초기화 전역 객체가 여기서 처리된다.

**4단계 — 쓰기**: LIEF 로 두 세그먼트를 추가하고 모든 패치를 적용해 저장한다. 메타데이터(JSON)를 표준 출력으로 낸다.

### 13주차 변경 요약
| 변경 | 관련 | 확인 테스트 |
|---|---|---|
| 그룹 통째 복사, 모든 주소점 매핑 | R1, R4 | `N_vd_vb`, `N_m3_*` |
| 페이지마다 ID | R5 (C5) | `E5_first/last/all`, `A12` |
| 데이터 칸 패치 | R1, R8 (C8) | `N_static`, `N_vd_vb` |
| 트램펄린 레지스터·플래그 보존, red zone, 정렬 | R3 (C3) | `N_vdtor`, `N_args` |
| 검사 코드에 vtsec 범위 전달 | R10 | `N_fd_exhausted` |
| 입력 검사 호출, `--allow-partial` | R12 | `B1~B3` |

### 한계
- 트램펄린 때문에 가상 호출마다 명령 약 30개가 더해진다. 예비 측정: 호출 1회당 약 2.7ns → 약 15ns (빠른 경로 포함).
- 그룹 하나가 4088바이트를 넘으면(가상 함수 약 500개 이상) 둘째 페이지 주소점은 ID 검사를 통과하지 못한다.

---

## ⑤ 검사 루틴 — 실행 중 vptr 검사

**파일**: `src/runtime/vtint_check.c` · **함수**: `__vtint_check(vtbl)`, `scan_maps()`, `detected()`
**빌드**: ④가 `-ffreestanding -nostdlib`로 컴파일 → libc 없이 시스템 콜을 직접 부른다(검사 중에 프로그램의 libc 상태를 건드리지 않기 위해).

### 하는 일
트램펄린이 넘긴 vptr 값(`vtbl`)이 **진짜 vtable(우리가 옮긴 것)인지** 확인한다. 아니면 `VTINT DETECTED <종류> vfptr=0x… region=[권한]`을 stderr 에 쓰고 **종료 코드 99**로 프로세스를 끝낸다. 맞으면 아무것도 안 하고 돌아간다.

### 판정 순서 (13주차)
```
1. 빠른 경로 (R10)
   vtbl 이 [VTSEC_START, VTSEC_END) 안인가?
     예 → 페이지 선두 8바이트 == ID 면 통과, 아니면 ID 탐지.   (시스템 콜 0번)
   ※ vtsec 은 ④가 읽기 전용(R)으로 만든 세그먼트라 쓰기 불가가 보장된다 → READONLY 확인 생략.

2. /proc/self/maps 읽기 (R2, R9)
   512바이트 버퍼로 EOF 까지 반복 read, 한 글자씩 상태 기계로
   "시작-끝 권한 오프셋 장치 inode 경로"를 파싱.
   찾을 것: (t) vtbl 이 속한 매핑, (o) __vtint_check 자신이 속한 매핑(= 보호된 실행 파일)
   둘 다 찾으면 즉시 중단.
     maps 를 못 열면 → READONLY 탐지 region=[maps-unavailable]   (fail-closed)
     t 를 못 찾으면  → READONLY 탐지 region=[unmapped]

3. READONLY 검사: t 의 권한에 w 가 있으면 → READONLY 탐지   (힙·스택의 가짜 vtable)
   읽기 권한(r)이 없으면 → ID 탐지 (ID 를 읽다 죽지 않도록)

4. ID 검사: vtbl 이 속한 페이지 선두 8바이트 != ID 이면
     페일세이프 (R11, 원논문 V-F):
       t 가 파일 매핑(inode≠0)이고 o 와 다른 파일(dev·inode 다름)이면 → 통과
       (VTint 로 보호되지 않은 라이브러리의 vtable. READONLY 는 3에서 이미 통과)
     그 외(익명 매핑, 실행 파일 자신) → ID 탐지   (.rodata 재사용 등)
```

### 12주차와 달라진 점
| 12주차 | 13주차 | 관련 |
|---|---|---|
| 스택에 64KB 배열을 잡고 maps 를 한 번에 읽음 | 512바이트 버퍼로 끝까지 반복, 스택 1KB 미만 | R2 (C2 크래시), R9 (C9 오탐) |
| 64KB 넘는 뒤쪽 매핑은 못 봄 | maps 크기 제한 없음 | R9 |
| 모든 호출에서 maps 를 읽음 | vtsec 안이면 maps 생략 | R10 (C10 오탐), 성능 |
| 라이브러리 vtable 도 ID 요구 | 다른 파일의 읽기 전용 매핑이면 ID 면제 | R11 (C11 오탐) |
| 경로·inode 무시 | dev·inode 까지 파싱 | R11 |

### 한계
- vtsec 밖 vtable(라이브러리)을 쓰는 호출은 여전히 maps 를 읽는다 → 느리고(예비 측정 약 6,200ns/회), fd 가 바닥나면 탈락한다(의도한 정책).
- 페일세이프 때문에 **라이브러리 안의 읽기 전용 데이터**를 가짜 vtable 로 쓰면 통과한다(원논문 V-F 와 같은 한계).
- 다른 **진짜** vtable 을 가리키게 하는 재사용 공격은 READONLY·ID 를 모두 통과한다(원논문 VII 장 한계, 테스트 `L_reuse`, `L_mid`).
- 검사 직후 다른 스레드가 vptr 를 바꾸는 경쟁(TOCTOU)은 막지 못한다.

---

## 부록 A. 실험·디버깅용 스위치

| 스위치 | 어디서 | 효과 | 용도 |
|---|---|---|---|
| `VTINT_FASTPATH=0` | 환경 변수, `vrewriter.py` 실행 시 | ⑤의 빠른 경로 없이 빌드 (모든 호출이 maps 경로) | 14주차 성능 실험, R10 비교 |
| `VTINT_FAILSAFE=0` | 환경 변수, `vrewriter.py` 실행 시 | ⑤의 페일세이프 없이 빌드 (`-DVTINT_NO_FAILSAFE`) | R11 수정 전·후 비교 |
| `--allow-partial` | `vrewriter.py` 인자 | ③의 기준 2·3 무시 (PIE 는 여전히 거부) | 부분 보호를 일부러 만들 때 |

## 부록 B. 파일·함수 색인

| 파트 | 파일 | 함수 / 위치 |
|---|---|---|
| ① PEParser | `src/tools/elfparser.py` | `ELFParser._load_symbols`, `_ro_section_of`, `find_candidate_vtables`, `_symbol_vtable_groups`, `_scan_vtables` |
| ② BitCover | `src/tools/bitcover.py` | `BitCover.analyze`, `_match_vcall` (`BACKTRACK = 64`), `data_refs`, `run` |
| ③ 입력 검사 | `src/tools/vrewriter.py` | `UnsupportedInput`, `check_supported` |
| ④ VRewriter | `src/tools/vrewriter.py` | `VRewriter.rewrite` (1·2·3·3b·4단계), `build_trampoline` (`CALLER_SAVED`), `build_check_blob` |
| ⑤ 검사 루틴 | `src/runtime/vtint_check.c` | `__vtint_check`, `scan_maps`, `lp_*`(줄 파서), `detected` |
| 실행 도구 | `src/tools/vtint.py` | `pipeline`, `judge`, `demo` (거부 시 종료 코드 3 처리) |

## 부록 C. 검증 결과 (Docker `vtint-env`, Ubuntu 22.04, g++ 11.4)

| | 12주차 코드 (`VTint`) | 13주차 코드 (`VTintver2`) |
|---|---|---|
| 전체 테스트 99개 | 79 통과 / 20 실패 | 96 통과 / 3 skip(거부) / 0 실패 |
| 고정 사례 3종·tc1~3 | 통과 | 통과 (입력·기대값 변경 없음) |
| w13 가상 호출 계측 | 18 / 32 | 32 / 32 |
| K 계측 범위 검사 탐지 | 5 / 11 | 11 / 11 |

원본: `results/week13/`(수정 전), `results/week13_after/`(수정 후).
