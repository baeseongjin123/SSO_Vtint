# 14주차 실험 계획 (VTint, 3팀)

> 13주차 과제 10쪽 기준: **변수 하나 / 지표 / 반복·대표값 / 조건**을 정한다.
> 원논문 수치와 직접 비교하지 않고, **같은 조건에서 변수만 바꾼 결과**를 비교한다.

## 1. 실험 질문

VTint 검사가 가상 호출 비용을 얼마나 늘리는가, 그리고 13주차에 넣은 **vtsec 빠른 경로**(maps 조회 생략)가 그 비용을 얼마나 줄이는가?

과제 예시의 VTint 변수 중 "검사 켬/끔"과 "메모리맵 조회 캐시"를 합친 것이다. "최적화 수준"은 13주차에 `-O1/-O2`를 **거부**하기로 해서(R12) 쓸 수 없다.

## 2. 변수 (바꿀 값 하나: 검사 방식, 3수준)

| 수준 | 만드는 방법 | 의미 |
|---|---|---|
| `plain` | 원본 바이너리 | 검사 끔 (기준선) |
| `fast` | `python3 src/tools/vrewriter.py plain fast` | 검사 켬 + 빠른 경로 (13주차 기본값) |
| `slow` | `VTINT_FASTPATH=0 python3 src/tools/vrewriter.py plain slow` | 검사 켬, 호출마다 `/proc/self/maps` 조회 (12주차 방식과 같은 경로) |

빠른 경로 켬/끔 외의 코드는 같다(같은 커밋, 같은 VRewriter).

## 3. 지표

| 지표 | 측정 방법 | 비고 |
|---|---|---|
| **가상 호출 1회당 시간 (ns)** — 주 지표 | 벤치 프로그램이 `clock_gettime(CLOCK_MONOTONIC)`으로 루프 전체 시간을 재고 호출 수로 나눔 | 프로그램 로드·재작성 시간 제외 |
| 오버헤드 배수 | `fast/plain`, `slow/plain` 중앙값 비 | |
| 판정 정확도 (보조) | `bash scripts/test.sh` 통과 수, K 11개 탐지 수, N 19개 오탐 수 | 각 수준에서 탐지 능력이 같은지 확인 (`fast`와 `slow`의 판정이 달라지면 안 됨) |
| 계측 지점 수 (보조) | VRewriter 메타 `hooked_vcalls` | 측정 대상이 실제로 계측됐는지 확인 |

## 4. 반복 횟수와 대표값

- `plain`, `fast`: 호출 **1,000,000회** × **30회 실행**
- `slow`: 호출당 수 µs라 **20,000회** × **30회 실행** (실행 한 번이 1초 이내가 되도록)
- 대표값: **중앙값**(평균은 백그라운드 잡음에 약함). 사분위 범위(IQR)와 최소·최대를 같이 적는다.
- 매 실행 순서를 `plain → fast → slow`로 섞어서(라운드 로빈) 시간대에 따른 치우침을 줄인다.
- 예비 측정에서 같은 수준의 두 번 실행 결과가 1.5배까지 차이 났다(아래 5절). 그래서 30회가 필요하다.

## 5. 예비 측정 (13주차, 각 5회·3회)

`experiments/pilot_week13/` (벤치 소스·스크립트), 원본 출력 `results/week13_worklog/02_bench_pilot.txt`

| 수준 | 1회당 시간 (ns, 중앙값) | plain 대비 |
|---|---|---|
| plain | 2.73 | 1× |
| fast | 15.19 | 약 5.6× (+12ns) |
| slow | 6,223.6 | 약 2,300× |

같은 날 앞서 한 번 더 돌렸을 때는 plain 3.55 / fast 22.0 / slow 11,010ns였다. 절대값은 흔들리지만 **크기 순서(plain ≪ fast ≪≪ slow)는 같다.**
해석(가설): `slow`는 호출마다 `open/read/close` syscall과 maps 전체 파싱을 하므로 µs 단위가 된다. `fast`는 syscall 없이 트램펄린(레지스터 10개 저장·복원 + 간접 call)만 더한 비용이다.

## 6. 측정 조건 (고정)

| 항목 | 값 |
|---|---|
| 실행 환경 | Docker `vtint-env` (Ubuntu 22.04), 호스트 Windows 11 + WSL2 커널 5.15.167.4 |
| 컴파일러 | g++ 11.4.0, `-std=c++17 -O0 -no-pie -fno-pie -fno-devirtualize -fno-devirtualize-speculatively` |
| 라이브러리 | LIEF 0.15.1, capstone 5.0.1, pyelftools 0.31 |
| 입력 | `bm <호출 수>` (단일 객체에서 같은 가상 함수 반복 호출) |
| 실행 명령 | `docker run --rm -v "${PWD}:/work" vtint-env bash experiments/pilot_week13/run.sh` (14주차에 30회 반복 + CSV 출력으로 확장) |
| 기타 | 측정 중 다른 무거운 프로그램 종료, 노트북은 전원 연결 |

## 6-1. 테스트 담당 안과의 차이 (팀에서 하나로 정할 것)

테스트 담당 보고서(`REPORT_테스트담당.md` 7절)의 안: 변수 = maps 매번 읽기 / vtsec 빠른 경로 (2수준), 입력 = 가상 호출 10⁵회, 반복 10회 중앙값.
이 계획은 같은 변수에 **검사 끔(plain)을 기준선으로 더한 3수준**이고, 예비 측정에서 편차가 커서 **30회**로 늘렸다. 호출 수는 plain·fast는 10⁶, slow는 2×10⁴(실행 1회 1초 이내).

## 7. 14주차에 할 일

1. `run.sh`를 30회 라운드 로빈 + CSV(`level,rep,calls,ns_per_call`) 출력으로 확장하고 `experiments/bench/`로 옮긴다.
2. 측정 → 중앙값·IQR 표와 상자 그림 1장.
3. 판정 정확도 보조 지표: `VTINT_FASTPATH=0`으로도 `bash scripts/test.sh`를 돌려 `fast`와 판정이 같은지 확인 (단, `N_fd_exhausted`는 `slow`에서 fail-closed로 탈락하는 것이 정상 — 13주차 3-5 참고).
4. (선택) 두 번째 입력: vtable 개수를 늘린 `fp_many.cpp`로 vtsec 페이지 수가 비용에 영향 없는지 확인.
