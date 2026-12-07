> 기존 Mac 측정 기록입니다. 링크·재실행 명령은 새 구조에 맞게 수정했습니다. 새 벤치 출력은 `results/local/mac_bench/`에 생성됩니다.

# 14주차 실험 결과 — MacBook M3 (Docker linux/amd64, Rosetta 에뮬레이션)

계획: [`docs/week13/EXPERIMENT_PLAN_week14.md`](../../docs/week13/EXPERIMENT_PLAN_week14.md) · 측정일 2026-12-03

## 0. 측정 환경 (13주차와 다름)

| 항목 | 값 |
|---|---|
| 호스트 | MacBook (Apple M3, RAM 16GB), macOS 15.7.4 (arm64) |
| Docker | Docker Desktop 4.42.1, Engine 28.2.2, VM 8 CPU / 7.65GiB |
| amd64 실행 방식 | **Rosetta 에뮬레이션** (Docker VM 안 amd64 프로세스의 exe 가 `/run/rosetta/rosetta` 임을 확인) |
| 컨테이너 | `vtint-env` (Ubuntu 22.04, `--platform linux/amd64`), 커널 6.10.14-linuxkit, `uname -m` = x86_64 |
| 도구 | g++ 11.4.0, LIEF 0.15.1, capstone 5.0.1, pyelftools 0.31 |
| 컴파일 옵션 | `-std=c++17 -O0 -no-pie -fno-pie -fno-devirtualize -fno-devirtualize-speculatively` |
| 저장소 | VTintver2 `6657850` + 이번 주 추가 `experiments/mac_bench/` |
| 측정 시 상태 | AC 전원 연결, Chrome 종료(백그라운드 프로세스 1개 잔존, CPU 상위 아님), load average 약 2.5, 측정 중 Docker 설정 변경 없음 |

**비교 범위:** 13주차 환경(Windows 11 + WSL2, 네이티브 x86-64)과 달리 x86 명령을 Rosetta가 번역해 실행한다.
따라서 **절대 시간(ns)은 13주차와 비교하지 않는다.** 특히 `slow`는 호출마다 하는 `open/read/close` syscall 처리에 번역 비용이 섞인다.
이 문서에서는 **같은 환경 안에서의 배수와 크기 순서(plain ≪ fast ≪≪ slow)** 만 비교한다.

## 1. 판정 검증 (실험 전)

### 1-1. 최종: x86_64 전체 시스템 VM — `./docker-test.sh` **96 통과 / 0 실패 / 3 건너뜀**

Rosetta(1-2절)에서는 gdb가 ptrace를 못 써서 메모리맵 테스트가 실패했다. 그래서 **colima x86_64 VM**(QEMU가 x86_64 커널 전체를 에뮬레이션, 커널 6.8.0-100-generic, 4 CPU / 8GiB, colima 0.10.3)의 Docker에서 같은 `vtint-env` 이미지로 다시 실행했다.

- `DOCKER_CONTEXT=colima ./docker-test.sh` → **96 passed, 3 skipped** ([`docker-test_output_mac.txt`](docker-test_output_mac.txt))
- `save_results.sh mac_rerun_01` → [`pytest_output_mac.txt`](pytest_output_mac.txt), [`before_after_mac.md`](before_after_mac.md) (12개 사례 전부 기대와 일치), [`env_mac.txt`](env_mac.txt)
- gdb 메모리맵 테스트 B1~B4 **모두 통과** (실행 중 vtsec `r--p`, 검사 코드 `r-xp`, 가짜 vtable `rw`, rodata 함수 포인터 배열 `r--p`)
- 건너뜀 3개는 `-O1`/`-O2`/PIE 입력을 도구가 **일부러 거부**하는 경우다(13주차 R12, 테스트가 "허용되는 처리"로 정의). 환경 때문에 건너뛴 것이 아니다.
- 저장소의 `docker-run.sh`, `docker-test.sh`, `test.sh`가 실행 권한 없이(100644) 커밋되어 있어 `chmod +x`를 했다(작업트리에서 모드만 바뀜).

### 1-2. 참고: Docker Desktop + Rosetta — [`rosetta/`](rosetta)

- **데모** (`docker-run.sh`): normal 0→0, inject 66→99 (READONLY), rodata 66→99 (ID). README 4절 기대값과 일치.
- **테스트** (`rosetta/pytest_output.txt`): **92 통과 / 2 실패 / 5 건너뜀** (99개)
  - 실패 2개 `test_B1_vtsec_mapped_r__p`, `test_B2_check_code_mapped_r_xp`는 gdb 메모리맵 테스트다. 원인은 **에뮬레이션**이고 VTint 판정 오류가 아니다.
    Rosetta에서는 gdb가 게스트 바이너리가 아닌 `/usr/bin/rosetta-wrapper`(arm64)에 붙는다. 그래서 `Couldn't get registers: Input/output error`가 나고 브레이크포인트에 걸리지 않으며, 읽힌 maps에는 vtsec(0x500000)과 code(0x600000)가 없다.
    테스트의 skip 조건(`MAPS_BEGIN` 문자열 유무)에 걸리지 않아 skip이 아닌 실패로 기록됐을 뿐, 성격은 아래 B3·B4 skip과 같다.
  - 건너뜀 5개: B3, B4 (gdb 출력에 `[leak]` 줄 없음, 같은 ptrace 문제), `-O1`/`-O2`/PIE 입력 명시적 거부 3개 (13주차 R12, 허용되는 처리)
  - K 탐지 11/11, N 오탐 0/19, `N_fd_exhausted`·threads·fork 사례 모두 통과
- 빠른 경로 끔(`VTINT_FASTPATH=0`) 테스트 결과: [`slow_fastpath0/`](slow_fastpath0) (3절)

## 2. 주 실험: 검사 방식별 가상 호출 1회당 시간

- 변수: `plain`(원본) / `fast`(`vrewriter.py`, 빠른 경로) / `slow`(`VTINT_FASTPATH=0`, 호출마다 maps 조회)
- 입력: `bm <호출 수>` (객체 하나에서 같은 가상 함수를 반복 호출). plain·fast 1,000,000회, slow 20,000회
- 30라운드, 매 라운드 plain → fast → slow (라운드 로빈). 스크립트 [`experiments/mac_bench/run.sh`](../../experiments/mac_bench/run.sh), 원자료 [`bench/bench.csv`](bench/bench.csv)
- 계측 확인: `hooked_vcalls=1`, `patched_refs=4` (fast·slow 같음). 세 수준의 합계 출력이 같아(501500) 재작성 후에도 계산 결과가 바뀌지 않았다 ([`bench/bench_meta.txt`](bench/bench_meta.txt))

| 수준 | 호출 수 | 중앙값 (ns) | IQR (Q1–Q3) | 최소 | 최대 | plain 대비 |
|---|---:|---:|---|---:|---:|---:|
| `plain` | 1,000,000 | **2.17** | 2.15–2.20 | 2.08 | 3.30 | 1× |
| `fast` | 1,000,000 | **10.15** | 9.69–11.58 | 8.28 | 23.74 | **4.7×** (+8.0 ns) |
| `slow` | 20,000 | **4,067.78** | 4,047.74–4,096.89 | 4,033.86 | 4,579.48 | **1,870×** (+4.07 µs) |

![상자 그림](bench/bench_boxplot.png)

**해석**
- 크기 순서 **plain ≪ fast ≪≪ slow**가 13주차 예비 측정(WSL2: 약 5.6×, 약 2,300×)과 같다. 배수도 같은 자릿수다.
- 빠른 경로는 검사 비용을 slow 대비 약 **400분의 1**로 줄인다(slow/fast = 401×). 남은 비용은 호출당 약 8ns로, syscall 없이 트램펄린(레지스터 저장·복원과 간접 call)만 더해지는 비용이라는 13주차 가설과 맞는다.
- 반복 간 편차는 작다. IQR 폭이 중앙값 대비 plain 2%, fast 19%, slow 1%다. fast 최대값 23.74ns는 30회 중 1회만 튄 값이고 중앙값에는 영향이 없다.

## 3. 보조 지표: 빠른 경로 끔에서도 판정이 같은가

`VTINT_FASTPATH=0`으로 테스트 전체를 실행했다: [`slow_fastpath0/pytest_output.txt`](slow_fastpath0/pytest_output.txt)

| | fast (기본) | slow (`VTINT_FASTPATH=0`) |
|---|---|---|
| 전체 | 92 통과 / 2 실패 / 5 건너뜀 | 91 통과 / 3 실패 / 5 건너뜀 |
| K 탐지 | 11/11 | 11/11 |
| N 오탐 없음 | 19/19 | 18/19 (`N_fd_exhausted`) |

- 99개 테스트 중 판정이 다른 것은 `N_fd_exhausted` **1개뿐**이다 ([`verdict_diff_fast_vs_slow.txt`](slow_fastpath0/verdict_diff_fast_vs_slow.txt)).
  slow는 fd가 바닥나 maps를 열지 못하면 `READONLY 탐지 [maps-unavailable]`로 **fail-closed** 처리한다(13주차 3-5의 예상 동작).
  fast는 vtsec 안의 vfptr이면 maps를 조회하지 않으므로 이 사례를 통과한다.
- `before_after.md`(고정 사례 표)는 두 수준이 같다.

## 4. (선택) vtable이 많을 때: `bm_many`

`tests/progs/fp_many.cpp`와 같은 구성(`Big<0..199>`, vtable 201개, vtsec 17,840B, 여러 페이지)으로 맨 뒤 객체를 반복 호출했다. 원자료 [`bench/bench_many.csv`](bench/bench_many.csv), 30라운드

| 수준 | 중앙값 (ns) | IQR | plain 대비 | bm 중앙값 대비 |
|---|---:|---|---:|---:|
| `plain` | 2.21 | 2.14–2.32 | 1× | +2% |
| `fast` | 11.91 | 10.71–12.54 | 5.4× | +17% |
| `slow` | 4,315.09 | 4,301.28–4,333.88 | 1,953× | +6% |

- 크기 순서와 배수의 자릿수는 bm과 같다. vtsec이 여러 페이지로 커져도 비용 구조가 바뀌지 않는다.
- fast와 slow 모두 bm보다 조금 높다(slow는 IQR이 겹치지 않음). 다만 bm_many는 bm 30라운드가 **끝난 뒤** 따로 측정해 시간대 효과와 분리되지 않으므로, 이 차이를 vtable 수의 효과로 결론 내리지 않는다. 확인하려면 bm과 bm_many를 같은 라운드 안에서 섞어 측정해야 한다.

## 5. 재현 방법

```bash
# 판정 검증 (gdb 테스트까지 통과): x86_64 전체 시스템 VM
colima start default                     # 프로필 arch=x86_64, runtime=docker
export DOCKER_CONTEXT=colima
docker build -t vtint-env .
chmod +x docker-run.sh docker-test.sh test.sh
./docker-test.sh
docker run --rm --cap-add=SYS_PTRACE --security-opt seccomp=unconfined \
    -v "$PWD":/work vtint-env bash -lc "bash tests/save_results.sh mac_rerun_01"
unset DOCKER_CONTEXT; docker context use desktop-linux

# 벤치(2~4절)와 Rosetta 참고 결과: Docker Desktop
export DOCKER_DEFAULT_PLATFORM=linux/amd64
docker build -t vtint-env .
# 저장소 스크립트가 실행 권한 없이(100644) 커밋되어 있어 bash 로 실행
bash ./docker-run.sh
docker run --rm --platform linux/amd64 --cap-add=SYS_PTRACE --security-opt seccomp=unconfined \
    -v "$PWD":/work vtint-env bash -lc "bash tests/save_results.sh mac_rerun_01"
docker run --rm --platform linux/amd64 -v "$PWD":/work vtint-env bash experiments/mac_bench/run.sh
python3 experiments/mac_bench/report.py      # 호스트 (matplotlib 필요) → results/local/mac_bench/bench_summary.md, bench_boxplot.png
```

## 파일

| 파일 | 내용 |
|---|---|
| `docker-test_output_mac.txt` | `./docker-test.sh` 전체 출력 (colima x86_64 VM, 96 통과) |
| `pytest_output_mac.txt`, `before_after_mac.md`, `env_mac.txt`, `week13_results.md`, `saved_at.txt` | 2단계 테스트 (`save_results.sh mac_rerun_01`, colima x86_64 VM) |
| `rosetta/` | 같은 테스트를 Docker Desktop + Rosetta에서 실행한 결과 (gdb B1/B2 실패, 참고용) |
| `slow_fastpath0/` | `VTINT_FASTPATH=0` 테스트 결과와 fast 대비 판정 차이 |
| `bench/bench.csv`, `bench/bench_many.csv` | 원자료 (`level,rep,calls,ns_per_call`) |
| `bench/bench_summary.md`, `bench/bench_boxplot.png` | 요약 표, 상자 그림 |
| `bench/bench_meta.txt`, `bench/bench_host.txt` | 컨테이너 쪽 메타(hooked_vcalls 등), 호스트 측정 조건 |
