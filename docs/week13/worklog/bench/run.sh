#!/usr/bin/env bash
# 14주차 실험 예비 측정: 가상 호출 1회당 평균 시간(ns)
#   Docker 셸 안에서:  bash docs/week13/worklog/bench/run.sh
set -e
cd "$(dirname "$0")"
ROOT="$(cd ../../../.. && pwd)"
F="-std=c++17 -O0 -no-pie -fno-pie -fno-devirtualize -fno-devirtualize-speculatively"
g++ $F -o /tmp/bench_plain bf.cpp bm.cpp
python3 "$ROOT/src/tools/vrewriter.py" /tmp/bench_plain /tmp/bench_fast >/dev/null 2>&1
VTINT_FASTPATH=0 python3 "$ROOT/src/tools/vrewriter.py" /tmp/bench_plain /tmp/bench_slow >/dev/null 2>&1
for b in plain fast; do for i in 1 2 3 4 5; do echo "$b 1000000 $(/tmp/bench_$b 1000000 | cut -d' ' -f2)"; done; done
for i in 1 2 3; do echo "slow 20000 $(/tmp/bench_slow 20000 | cut -d' ' -f2)"; done
