#!/usr/bin/env bash
# 14주차 실험: 검사 방식(plain / fast / slow)에 따른 가상 호출 1회당 시간(ns)
#   계획: docs/week13/EXPERIMENT_PLAN_week14.md
#   실행: docker run --rm --platform linux/amd64 -v "$PWD":/work vtint-env bash experiments/mac_bench/run.sh
#
# 출력 (모두 results/local/mac_bench/ 아래, Git 제외)
#   bench.csv        level,rep,calls,ns_per_call   (주 실험, 30라운드 라운드 로빈)
#   bench_many.csv   같은 형식, vtable 200개 입력(bm_many) — BENCH_MANY=0 이면 생략
#   bench_meta.txt   빌드 옵션, 재작성 메타(hooked_vcalls 등), 합계 일치 확인, 환경
#
# 환경 변수: ROUNDS(기본 30), N_FAST(기본 1000000), N_SLOW(기본 20000),
#            BENCH_MANY(기본 1), ROUNDS_MANY(기본 30)
set -euo pipefail
cd "$(dirname "$0")"
ROOT="$(cd ../.. && pwd)"
OUT="$ROOT/results/local/mac_bench"
mkdir -p "$OUT"
BIN="$(mktemp -d)"
trap 'rm -rf "$BIN"' EXIT

ROUNDS=${ROUNDS:-30}
N_FAST=${N_FAST:-1000000}
N_SLOW=${N_SLOW:-20000}
BENCH_MANY=${BENCH_MANY:-1}
ROUNDS_MANY=${ROUNDS_MANY:-30}
F="-std=c++17 -O0 -no-pie -fno-pie -fno-devirtualize -fno-devirtualize-speculatively"
META="$OUT/bench_meta.txt"

{
    echo "# 14주차 벤치 메타 ($(date '+%Y-%m-%d %H:%M:%S %Z'))"
    echo "uname -m      : $(uname -m)"
    echo "kernel        : $(uname -r)"
    echo "g++           : $(g++ --version | head -1)"
    echo "python/lief   : $(python3 -c 'import sys,lief,capstone,elftools;print(sys.version.split()[0], "lief", lief.__version__, "capstone", capstone.__version__, "pyelftools", elftools.__version__)')"
    echo "git           : $(git -c safe.directory="*" -C "$ROOT" rev-parse --short HEAD 2>/dev/null || echo '? (컨테이너에 git 없음, results/local/mac_bench/bench_host.txt 참고)')"
    echo "flags         : $F"
    echo "rounds        : $ROUNDS (many: $ROUNDS_MANY)"
    echo "calls         : plain/fast $N_FAST, slow $N_SLOW"
    echo
} > "$META"

# 한 입력(prefix)에 대해 plain / fast / slow 세 바이너리를 만들고 메타를 기록한다.
build() {
    local tag=$1; shift
    g++ $F -o "$BIN/${tag}_plain" "$@"
    python3 "$ROOT/src/tools/vrewriter.py" "$BIN/${tag}_plain" "$BIN/${tag}_fast" \
        > "$BIN/${tag}_fast.json" 2>/dev/null
    VTINT_FASTPATH=0 python3 "$ROOT/src/tools/vrewriter.py" "$BIN/${tag}_plain" "$BIN/${tag}_slow" \
        > "$BIN/${tag}_slow.json" 2>/dev/null
    for lv in fast slow; do
        local h
        h=$(python3 -c 'import json,sys;m=json.load(open(sys.argv[1]));print(m["hooked_vcalls"], m["patched_refs"], m["vtsec_size"], len(m["moved_vtables"]))' "$BIN/${tag}_${lv}.json")
        set -- $h
        echo "[$tag/$lv] hooked_vcalls=$1 patched_refs=$2 vtsec_size=$3 moved_vtables=$4" >> "$META"
        if [ "$1" -le 0 ]; then
            echo "오류: $tag/$lv 의 hooked_vcalls 가 0 — 측정 대상이 계측되지 않음" | tee -a "$META" >&2
            exit 1
        fi
    done
    # 세 수준의 계산 결과(합계)가 같은지: 재작성이 의미를 바꾸지 않았는지 확인
    local sp sf ss
    sp=$("$BIN/${tag}_plain" 1000 | cut -d' ' -f1)
    sf=$("$BIN/${tag}_fast" 1000 | cut -d' ' -f1)
    ss=$("$BIN/${tag}_slow" 1000 | cut -d' ' -f1)
    echo "[$tag] sum(1000 calls) plain=$sp fast=$sf slow=$ss" >> "$META"
    if [ "$sp" != "$sf" ] || [ "$sp" != "$ss" ]; then
        echo "오류: $tag 수준별 합계 불일치" | tee -a "$META" >&2
        exit 1
    fi
}

# rounds 회 동안 매 라운드 plain → fast → slow 순서로 실행 (라운드 로빈)
measure() {
    local tag=$1 rounds=$2 csv=$3 suffix=$4
    echo "level,rep,calls,ns_per_call" > "$csv"
    for rep in $(seq 1 "$rounds"); do
        for lv in plain fast slow; do
            local n=$N_FAST
            [ "$lv" = slow ] && n=$N_SLOW
            local ns
            ns=$("$BIN/${tag}_${lv}" "$n" | cut -d' ' -f2)
            echo "${lv}${suffix},$rep,$n,$ns" >> "$csv"
        done
        echo "  [$tag] round $rep/$rounds" >&2
    done
}

echo "# 빌드·재작성" >&2
build bm bf.cpp bm.cpp
[ "$BENCH_MANY" = 1 ] && build many bm_many.cpp

echo "# 측정: bm (${ROUNDS} 라운드)" >&2
measure bm "$ROUNDS" "$OUT/bench.csv" ""
if [ "$BENCH_MANY" = 1 ]; then
    echo "# 측정: bm_many (${ROUNDS_MANY} 라운드)" >&2
    measure many "$ROUNDS_MANY" "$OUT/bench_many.csv" "_many"
fi

echo "완료: $OUT/bench.csv $( [ "$BENCH_MANY" = 1 ] && echo "$OUT/bench_many.csv") $META" >&2
cat "$META" >&2
