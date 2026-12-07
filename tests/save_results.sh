#!/usr/bin/env bash
# 테스트 출력은 results/local/, 제출용 복사본은 results/<새 이름>/에 저장한다.
set -uo pipefail
cd "$(dirname "$0")/.."
if [ $# -ne 1 ] || [[ ! "$1" =~ ^[A-Za-z0-9][A-Za-z0-9_-]*$ ]] || [ "$1" = local ]; then
    echo "사용법: bash tests/save_results.sh <새 저장 이름>" >&2
    exit 2
fi
DEST="results/$1"
if [ -e "$DEST" ]; then
    echo "기존 결과는 덮어쓰지 않습니다: $DEST" >&2
    exit 2
fi
mkdir -p "$DEST" || exit 1
rm -f results/local/before_after.md results/local/env.txt results/local/week13_results.md
python3 -m pytest -q -ra 2>&1 | tee "$DEST/pytest_output.txt"
RUN_STATUS=${PIPESTATUS[0]}
for name in before_after.md env.txt week13_results.md; do
    if [ -f "results/local/$name" ]; then
        cp "results/local/$name" "$DEST/" || exit 1
    fi
done
date -u '+%Y-%m-%d %H:%M:%S UTC' > "$DEST/saved_at.txt"
echo "저장 완료: $DEST"
exit "$RUN_STATUS"
