# VTint (ELF 적응 구현) — 가상 함수 테이블 무결성 보호

## 1. 요약

| 항목 | 내용 |
|---|---|
| 논문 | *VTint: Protecting Virtual Function Tables' Integrity* (NDSS 2015) |
| 팀 | 소프트웨어및시스템보안 · 논문 구현 프로젝트 · **3팀** |
| 산출물 형태 | 컴파일된 실행 파일을 입력으로 받아 **보호 바이너리**를 만들어 내는 바이너리 재작성 도구(Python) + 주입되는 검사 루틴(C) + 검증 사례·자동 테스트·실험 스크립트 |

원논문은 Windows **PE** 바이너리를 재작성하지만, 본 구현은 같은 핵심 아이디어를 **Linux x86-64 ELF**에 실제 바이너리 재작성으로 재현한다. 실행 파일을 `ELFParser(논문의 PEParser) → BitCover → VRewriter` 순서로 처리해 가상 호출 직전에 검사를 삽입하고, 공격이 차단되는지를 종료 코드로 판정한다.

최종 보고서: [`report/final_report.pdf`](report/final_report.pdf)

### 저장소 구조

```
SSO_Vtint/
├── README.md
├── report/
│   └── final_report.pdf     # 최종 보고서
├── src/                     # 구현 코드
│   ├── tools/               #   elfparser.py, bitcover.py, vrewriter.py, vtint.py(CLI)
│   └── runtime/             #   주입되는 검사 루틴(vtint_check.c), 링커 스크립트
├── cases/
│   ├── fixed/               # 11주차 고정 사례 3종 (victim: normal / inject / rodata)
│   └── extra/               # 추가 사례·반례
│       ├── week12/          #   12주차 추가 사례 tc1~tc3
│       └── week13/          #   13주차 반례 탐색 프로그램 (35개 모드)
├── experiments/             # 14주차 실험 스크립트 (bench, mac_bench, pilot_week13)
├── results/                 # 비교 로그, 실험 결과
├── docs/                    # 반례 목록, 설계 문서, AI 기록
├── tests/                   # pytest 자동 검증
├── scripts/                 # 실행 스크립트 (run, test, docker-run, docker-test)
└── Dockerfile               # 재현 환경
```

## 2. 환경

| 항목 | 버전 |
|---|---|
| OS | Ubuntu 22.04 (Docker 이미지 `ubuntu:22.04`), Linux x86-64 |
| 컴파일러 | g++ / gcc 11.4.0, binutils |
| 언어 | Python 3.10.12 |
| Python 라이브러리 | pyelftools 0.31, capstone 5.0.1, lief 0.15.1, pytest 8.3.3 |
| 디버거 | gdb 12.1 (메모리 맵 테스트용) |

Windows와 macOS에서는 Docker로 실행한다. Apple Silicon은 `--platform linux/amd64`가 필요하다.

### 설치 명령

Docker (권장, 어느 PC에서도 같은 환경):

```bash
git clone https://github.com/baeseongjin123/SSO_Vtint.git
cd SSO_Vtint
docker build -t vtint-env .
```

Docker 없이 Ubuntu 22.04에서 직접:

```bash
sudo apt-get install -y g++ gcc binutils python3 python3-pip gdb xxd file
pip3 install pyelftools==0.31 capstone==5.0.1 lief==0.15.1 pytest==8.3.3
```

## 3. 실행

모든 명령은 저장소 루트에서 실행한다. `docker run`으로 시작하는 명령은 Windows PowerShell·macOS·Linux에서 그대로 쓸 수 있다(PowerShell이 아니면 `${PWD}`를 `$PWD`로 써도 된다). Ubuntu에서 직접 실행할 때는 `bash -lc "..."` 안쪽 명령만 실행한다.

### 3.1 고정 검증 사례 3종 (데모)

취약 바이너리를 컴파일하고 3단계를 적용한 뒤, 보호 전·후 판정표를 출력한다.

```bash
docker run --rm -v "${PWD}:/work" vtint-env bash -lc "bash scripts/run.sh"
```

### 3.2 전체 자동 검증 (고정 사례 + 추가 사례 + 반례, 99개)

```bash
docker run --rm --cap-add=SYS_PTRACE --security-opt seccomp=unconfined -v "${PWD}:/work" vtint-env bash -lc "bash scripts/test.sh"
```

`--cap-add=SYS_PTRACE --security-opt seccomp=unconfined`는 gdb로 메모리 맵을 확인하는 테스트에 필요하다. 일부만 실행하려면 뒤에 pytest 인자를 붙인다.

| 대상 | 명령 (`bash -lc "..."` 안) |
|---|---|
| 고정 사례 3종 (`cases/fixed/`) | `bash scripts/test.sh tests/test_fixed_cases.py` |
| 12주차 추가 사례 (`cases/extra/week12/`) | `bash scripts/test.sh tests/test_cases.py` |
| 13주차 반례 (`cases/extra/week13/`) | `bash scripts/test.sh tests/test_week13.py` |

macOS·Linux에서는 이미지 빌드까지 한 번에 하는 `bash scripts/docker-run.sh`, `bash scripts/docker-test.sh`도 쓸 수 있다. 테스트 구성과 자세한 실행 방법은 [`tests/README.md`](tests/README.md)를 참고한다.

### 3.3 단계별 실행

컨테이너 셸(`docker run --rm -it -v "${PWD}:/work" vtint-env bash`) 안에서:

```bash
bash tests/build.sh                                                 # 취약 바이너리 컴파일 → out/victim_vuln
python3 src/tools/elfparser.py out/victim_vuln                      # [1] ELF 파싱, 후보 vtable (JSON)
python3 src/tools/bitcover.py out/victim_vuln                       # [2] 디스어셈블, 가상 호출·참조 (JSON)
python3 src/tools/vrewriter.py out/victim_vuln out/victim_hardened  # [3] 재작성 → 보호 바이너리
python3 src/tools/vtint.py judge out/victim_hardened inject         # 한 번 실행하고 판정
bash cases/extra/week12/build_case.sh tc1                           # 추가 사례 하나 빌드 + 보호 적용
```

### 3.4 14주차 실험

검사 방식 3수준(`plain` 검사 없음 / `fast` 빠른 경로 / `slow` 호출마다 maps 조회)별 가상 호출 1회당 시간을 30회씩 측정한다.

```bash
docker run --rm -v "${PWD}:/work" vtint-env bash experiments/bench/run_main.sh
docker run --rm -v "${PWD}:/work" vtint-env python3 experiments/bench/summarize.py results/week14/bench_raw.csv
```

`run_main.sh`는 `results/week14/`의 `bench_*` 파일을 새 측정값으로 덮어쓴다. 측정 규칙은 [`experiments/README.md`](experiments/README.md)에 있다.

## 4. 결과 위치

### 출력의 의미

| 종료 코드 | 출력 | 의미 |
|---|---|---|
| **0** | `DERIVED RUN` | 정상 실행 |
| **66** | `HIJACKED` | 제어 흐름 탈취 성공 (공격이 막히지 않음) |
| **99** | `VTINT DETECTED READONLY vfptr=0x... region=[...]` | 탐지·차단. vtable이 쓰기 가능 영역에 있음 (vtable 주입) |
| **99** | `VTINT DETECTED ID vfptr=0x... region=[...]` | 탐지·차단. 읽기 전용이지만 페이지 선두 ID가 다름 (vtable이 아닌 데이터 악용) |
| **3** | `[VRewriter] 거부: ...` | 지원하지 않는 입력(PIE, `-O1`/`-O2`)을 재작성 단계에서 거부 |

고정 사례 3종의 기대 결과:

| 구분 | 입력 | 보호 전 | 보호 후 |
|---|---|---|---|
| **정상** | `normal`: 오버플로 없음, Base*→Derived 가상 호출 | `DERIVED RUN`, 종료 0 | 같음 (`DERIVED RUN`, 종료 0) |
| **위반** | `inject`: 힙의 가짜 vtable 주소로 vfptr을 덮음 | `HIJACKED`, 종료 66 | `VTINT DETECTED READONLY`, 종료 99 |
| **경계** | `rodata`: .rodata 함수 포인터 배열로 vfptr을 덮음 | `HIJACKED`, 종료 66 | `VTINT DETECTED ID`, 종료 99 |

전체 테스트의 기대 결과는 **96 passed, 3 skipped**다. skip 3개는 도구가 `-O1`·`-O2`·PIE 입력을 종료 코드 3으로 거부한 경우다.

### 실행하면 생기는 파일 (git 제외)

| 경로 | 내용 |
|---|---|
| `out/` | 컴파일·재작성된 바이너리 (`victim_vuln`, `victim_hardened`, `tc1_vuln` 등) |
| `results/local/before_after.md` | 보호 전·후 비교표 |
| `results/local/logs/` | 실행별 로그 (명령, 출력, 종료 코드) |
| `results/local/week13_results.md` | 13주차 반례 35개 모드 결과표 |
| `results/local/env.txt` | 실행 환경 (OS, 컴파일러·라이브러리 버전) |

`bash tests/save_results.sh <이름>`을 실행하면 위 결과가 `results/<이름>/`에 보관용으로 저장된다.

### 저장소에 보관한 결과와 로그

| 경로 | 내용 |
|---|---|
| [`report/final_report.pdf`](report/final_report.pdf) | 최종 보고서 |
| [`results/week12/`](results/week12/) | 12주차 기준 실행 (테스트 64개): 비교표, pytest 출력, 환경 |
| [`results/week13/`](results/week13/) | 13주차 수정 전 (테스트 99개, 실패 20개): pytest 출력, 결과표, 모드별 비교 로그 `logs/` |
| [`results/week13_after/`](results/week13_after/) | 13주차 수정 후 (96 통과, 3 skip): 비교표, pytest 출력, 결과표 |
| [`results/week13_worklog/`](results/week13_worklog/) | 13주차 수정 과정의 중간 출력, 예비 측정 |
| [`results/week14/`](results/week14/) | 14주차 본측정: `bench_raw.csv`(원본), `bench_summary.csv`(요약), `bench_env.txt`(환경), 빠른 경로 끔/켬 pytest 출력 |
| [`results/week14/EXPERIMENT_RESULTS.md`](results/week14/EXPERIMENT_RESULTS.md) | 14주차 결과표와 해석, 그래프는 [`figures/`](results/week14/figures/) |
| [`results/week14_windows/`](results/week14_windows/) | 팀원 Windows(WSL) 재현 결과 |
| [`results/week14_mac/`](results/week14_mac/) | 팀원 MacBook(M3) 재현 결과와 벤치 |
| [`docs/week14/COUNTEREXAMPLES_FINAL.md`](docs/week14/COUNTEREXAMPLES_FINAL.md) | 최종 반례 목록 |
| [`docs/week13/COUNTEREXAMPLES.md`](docs/week13/COUNTEREXAMPLES.md) | 13주차 반례 상세 (원인, 분류) |

---

## 5. 공격 대상과 방어 원리

C++ 다형성 객체의 맨 앞 8바이트는 **vfptr**(가상 함수 테이블 포인터)다. 가상 함수 호출은
`vfptr → vtable[slot] → 간접 call` 로 디스패치된다. 공격자는 UAF/힙 오버플로로 **vfptr 을 덮어**
가짜 테이블을 가리키게 하여 제어 흐름을 탈취한다(vtable hijacking).

**핵심 관찰**: 정상 vtable 은 실행 중 절대 수정되지 않아 **읽기 전용** 영역에 있고, 주입된 가짜
vtable 은 반드시 **쓰기 가능** 영역(힙)에 있다. 따라서 가상 호출 **직전** 에 vtable 의 성질만
확인하면 공격을 가려낼 수 있다.

VTint 는 두 가지 검사를 삽입한다.
- **READONLY 검사** — vtable 이 쓰기 가능 영역이면 거부 → *vtable injection* 차단
- **ID 검사** — vtable 페이지 선두 8바이트가 주입한 랜덤 ID 와 다르면 거부 → 읽기 전용이지만
  vtable 이 아닌 데이터(.rodata) 악용(*vtable reuse*) 차단

```mermaid
flowchart LR
    A["객체 vfptr"] --> B{"가상 호출 직전<br/>VTint 검사"}
    B -->|"쓰기 가능?"| R["READONLY 실패<br/>→ 탐지(exit 99)"]
    B -->|"페이지 ID 불일치?"| I["ID 실패<br/>→ 탐지(exit 99)"]
    B -->|"읽기전용 & ID 일치"| K["정상 디스패치"]
```

---

## 6. 아키텍처 (exe → 3단계 → 보호 바이너리)

```mermaid
flowchart TD
    E["컴파일된 exe<br/>(victim_vuln, -no-pie)"] --> P
    subgraph VTint
      P["① ELFParser<br/>(논문 PEParser)"] -->|"후보 vtable"| B["② BitCover"]
      B -->|"가상호출 지점<br/>vtable 참조"| V["③ VRewriter"]
    end
    V --> H["보호 바이너리<br/>(victim_hardened)"]
    H --> J["실행·판정<br/>정상/탈취/탐지"]
```

| 단계 | 파일 | 역할 | 사용 도구 |
|---|---|---|---|
| ① ELFParser | `src/tools/elfparser.py` | ELF 파싱, **vtable 그룹**(`_ZTV*`·`_ZTC*` 심볼 크기, 다중·가상 상속의 모든 주소점) 식별. 심볼이 없으면 읽기전용 섹션의 코드 포인터 배열 스캔 | pyelftools |
| ② BitCover | `src/tools/bitcover.py` | 디스어셈블, **가상 호출 지점**(`mov base,[this]→[add base,k*8]→mov slot,[base]→…→call slot`) 과 **vtable 참조**(생성자 immediate + VTT·전역 객체 등 데이터 칸) 식별. `-O1/-O2`의 `call [reg+disp]`·PIE 는 거부 | capstone |
| ③ VRewriter | `src/tools/vrewriter.py` | 읽기전용 `vtsec` 생성·vtable 그룹 이전·**페이지마다 ID** 기록, 코드·데이터 참조 패치, 가상 호출에 **트램펄린 detour**(caller-saved 레지스터·플래그 보존)로 검사 삽입 | LIEF + freestanding 검사 루틴 |

> 13주차(2026-11-29) 수정 반영: 5개 파트(PEParser·BitCover·입력 검사·VRewriter·검사 루틴) 구조 설명은 [`docs/week13/ARCHITECTURE_week13.md`](docs/week13/ARCHITECTURE_week13.md), 반례 R1~R12 처리 과정은 [`docs/week13/WORKLOG_구현.md`](docs/week13/WORKLOG_구현.md).

### 재작성 결과(메모리 레이아웃)
```
원본 .rodata 의 vtable  ──이전──▶  vtsec (0x500000, r--p)
                                   ├ [0x500000] 8바이트 랜덤 ID   ← 페이지 선두 (4KB 페이지마다 반복)
                                   ├ [0x500008] _ZTV7Derived 복사본 (그룹 단위, 페이지 경계에 걸치지 않게 배치)
                                   └ [0x500030] _ZTV4Base   복사본
검사 코드 세그먼트        ──주입──▶  code (0x600000, r-x)
                                   ├ __vtint_check (freestanding, raw syscall)
                                   └ 가상 호출별 트램펄린
생성자의 vfptr 대입 immediate  ──패치──▶  새 vtsec 주소점
가상 호출 계측 윈도우         ──detour──▶  jmp → 트램펄린 → 검사 → 복귀
```

트램펄린은 가상 호출 직전 vtable base 를 `__vtint_check(vtbl)` 로 넘긴다. 검사 루틴은
vtbl 이 vtsec 안이면 maps 조회 없이 페이지 선두 ID 만 확인하고(빠른 경로), 그 밖이면
`/proc/self/maps` 를 작은 버퍼로 끝까지 읽어 해당 매핑의 쓰기 가능 여부(READONLY)와 페이지 선두 ID(ID)를 확인한다.
ID 가 없더라도 **다른 파일(.so)의 읽기 전용 매핑이면 통과**시킨다(원논문 V-F 페일세이프).
실패 시 `VTINT DETECTED <검사> vfptr=0x... region=[..]` 를 출력하고 **종료 코드 99** 로 중단한다.

> 원리 애니메이션: [`docs/animation.html`](docs/animation.html) (브라우저로 열기)

---

## 7. 원논문 대비 차이 · 한계

| 항목 | 원논문(VTint) | 본 구현 |
|---|---|---|
| 대상 포맷 | Windows PE | Linux ELF (x86-64) |
| 읽기전용 검사 | SEH(쓰기 예외) | `/proc/self/maps` 매핑 권한 조회 |
| vtable 식별 | relocation 테이블 | `_ZTV*`/`_ZTC*` 심볼 크기로 그룹 식별(없으면 코드 포인터 배열 스캔) |
| 데이터 속 vtable 참조 | relocation 테이블 | 데이터 섹션의 8바이트 칸 값 비교 (VTT, 상수 초기화 전역 객체) |
| 모듈 판별(fail-safe) | PEB 순회, vtsec·ID 확인 | `/proc/self/maps` 의 dev·inode 로 '검사 루틴과 같은 파일인지' 판별 |

- **적용 범위**: `x86-64`, `-no-pie`, g++ `-O0` 바이너리. 범위 밖 입력(PIE, `-O1/-O2`의 `call [reg+disp]`)은
  VRewriter 가 **종료 코드 3으로 거부**한다(`--allow-partial` 로 강제 가능). VTint 역시 컴파일러 관용구에 의존한다.
- **한계**: 이미 존재하는 정상 vtable 을 가리키게 하는 **vtable reuse** 공격은 완전히 막지 못한다
  (논문 VII장과 동일 한계). 보호되지 않은 라이브러리의 읽기 전용 데이터는 페일세이프 때문에 ID 를 요구하지 않는다(논문 V-F와 동일).
  maps 를 열 수 없으면(fd 고갈) vtsec 밖 vtable 호출은 탈락시킨다(fail-closed).

---

## 8. AI 활용 기록
- **요청**: 원논문(PE/SEH) 을 Linux ELF 로 옮기는 방법, `PEParser→BitCover→VRewriter` 각 단계의
  ELF 대응 설계, 검사 루틴(읽기전용·ID) 구현.
- **결과 확인**: 컴파일된 바이너리를 `readelf/objdump` 로 직접 실측하여 vtable 배치(.rodata),
  가상 호출 코드 패턴, 생성자 vtable 참조를 AI 설계와 대조했다.
- **채택·수정**: 3단계 구조와 검증 사례 3종 틀은 그대로 채택. 원논문의 SEH 읽기전용 검사는
  `/proc/self/maps` 기반으로, PE relocation 식별은 읽기전용 섹션 코드 포인터 스캔으로 대체했다.
- **어려웠던 점**: capstone 의 x86 operand 타입 상수(`X86_OP_MEM`=3 vs `CS_OP_MEM`=128) 불일치로
  가상 호출 탐지가 실패 → x86 전용 상수로 교정. LIEF 로 지정 VA 세그먼트 추가가 가능함을 실측 확인.
```

주차별 상세 기록: [12주차 테스트 파트](docs/week12/REPORT_tests_section.md) · [13주차 구현 작업 기록](docs/week13/WORKLOG_구현.md) · [13주차 보고서 초안 8절](docs/week13/REPORT_week13_초안.md) · [13주차 테스트 담당 8절](docs/week13/REPORT_테스트담당.md)
