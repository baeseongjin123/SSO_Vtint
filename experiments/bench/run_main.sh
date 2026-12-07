#!/usr/bin/env bash
# 14주차 본측정: 검사 방식 3수준(plain / fast / slow)별 가상 호출 1회당 시간(ns)
#   실행 (저장소 루트, PowerShell/bash):
#     docker run --rm -v "${PWD}:/work" vtint-env bash experiments/bench/run_main.sh
#   결과: results/local/week14/bench_raw.csv, bench_env.txt, bench_meta_*.json, bench_run.log
#
# 측정 규칙 (측정 전에 고정, 결과를 본 뒤 바꾸지 않음 — experiments/README.md 참고)
#   - 변수: 검사 방식만 바꾼다. 같은 소스·같은 컴파일 옵션·같은 VRewriter 커밋.
#   - 호출 수: plain·fast 1,000,000회, slow 20,000회 (실행 1회 1초 이내)
#   - 예열: 수준마다 1회 실행하고 rep=0 으로 기록, 통계에서 제외
#   - 본측정: 30라운드, 라운드마다 plain → fast → slow 순서 (라운드 로빈)
#   - 제외 기준: 없음. 30회 전부 보고 (중앙값, IQR, 최소~최대)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
SRC="$ROOT/experiments/bench"
OUT="${VTINT_BENCH_DIR:-$ROOT/results/local/week14}"
BIN="$(mktemp -d)"
trap 'rm -rf "$BIN"' EXIT
REPS="${REPS:-30}"
mkdir -p "$OUT"
F="-std=c++17 -O0 -no-pie -fno-pie -fno-devirtualize -fno-devirtualize-speculatively"

{
  echo "date_utc: $(date -u '+%Y-%m-%d %H:%M:%S')"
  echo "commit: $(git -c safe.directory="*" -C "$ROOT" rev-parse --short HEAD 2>/dev/null || echo unknown)$(git -c safe.directory="*" -C "$ROOT" diff --quiet 2>/dev/null || echo ' (+uncommitted)')"
  echo "kernel: $(uname -srm)"
  echo "os: $(. /etc/os-release && echo "$PRETTY_NAME")"
  echo "cpu: $(grep -m1 'model name' /proc/cpuinfo | cut -d: -f2- | sed 's/^ //')"
  echo "nproc: $(nproc)"
  echo "g++: $(g++ --version | head -1)"
  echo "python: $(python3 --version 2>&1)"
  echo "lief: $(python3 -c 'import lief;print(lief.__version__)' 2>/dev/null)"
  echo "capstone: $(python3 -c 'import capstone;print(capstone.__version__)' 2>/dev/null)"
  echo "flags: $F"
  echo "calls: plain=1000000 fast=1000000 slow=20000, reps=$REPS (+1 warmup)"
} > "$OUT/bench_env.txt"

g++ $F -o "$BIN/plain" "$SRC/bf.cpp" "$SRC/bm.cpp"
python3 "$ROOT/src/tools/vrewriter.py" "$BIN/plain" "$BIN/fast" > "$OUT/bench_meta_fast.json" 2> "$OUT/bench_build.log"
VTINT_FASTPATH=0 python3 "$ROOT/src/tools/vrewriter.py" "$BIN/plain" "$BIN/slow" > "$OUT/bench_meta_slow.json" 2>> "$OUT/bench_build.log"

calls() { [ "$1" = slow ] && echo 20000 || echo 1000000; }
echo "level,rep,calls,ns_per_call" > "$OUT/bench_raw.csv"
: > "$OUT/bench_run.log"
for rep in $(seq 0 "$REPS"); do
  for lev in plain fast slow; do
    n=$(calls $lev)
    line=$("$BIN/$lev" "$n")          # 출력: "<체크섬> <ns_per_call>"
    echo "$lev rep=$rep $line" >> "$OUT/bench_run.log"
    echo "$lev,$rep,$n,${line#* }" >> "$OUT/bench_raw.csv"
  done
done
echo "done: $OUT/bench_raw.csv ($((REPS+1)) rounds x 3 levels)"
