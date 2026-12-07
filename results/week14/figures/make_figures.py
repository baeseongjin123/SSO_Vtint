"""14주차 실험결과 그래프 생성 (SVG). 외부 라이브러리 없이 실행: python make_figures.py
데이터 출처는 각 그림 아래 주석과 results/week14/EXPERIMENT_RESULTS.md 참고."""
import math, os
OUT = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(OUT, "..", "bench_raw.csv")
if not os.path.isfile(RAW):
    raise SystemExit("원본 results/week14/bench_raw.csv 누락: 기존 그래프를 유지합니다. results/week14/README.md 참고.")
FONT = "'Malgun Gothic','Apple SD Gothic Neo','Noto Sans CJK KR',sans-serif"
TXT, TXT2, GRID = "#191919", "#666666", "#e3e3e3"
C_PASS, C_FAIL, C_SKIP = "#257de0", "#f47230", "#b0b0b0"

def svg(w, h, body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
            f'font-family="{FONT}"><rect width="{w}" height="{h}" fill="#ffffff"/>{body}</svg>')

def t(x, y, s, size=13, color=TXT, anchor="start", weight="normal"):
    return f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" text-anchor="{anchor}" font-weight="{weight}">{s}</text>'

def legend(x, y, items):
    out, cx = "", x
    for label, col in items:
        out += f'<rect x="{cx}" y="{y-10}" width="12" height="12" rx="2" fill="{col}"/>' + t(cx+18, y, label, 12, TXT2)
        cx += 30 + len(label) * 10
    return out

# ---------- 그림 1: 실행 회차별 테스트 결과 (누적 가로 막대) ----------
runs = [  # (라벨, 보조라벨, 통과, 실패, skip)
    ("12주차 기준", "WSL2 6.6 · 11/22", 60, 4, 0),
    ("13주차 수정 전", "WSL2 6.6 · 11/24", 79, 20, 0),
    ("13주차 수정 후", "WSL2 5.15 · 11/29", 96, 0, 3),
    ("재현 A (팀원1)", "Docker vtint-env", 96, 0, 3),
    ("재현 B (팀원2)", "macOS 호스트 · 커널 6.8", 96, 0, 3),
]
W, H, L, R, top, bh, gap = 760, 330, 190, 70, 70, 30, 14
scale = (W - L - R) / 100
b = t(20, 30, "그림 1. 실행 회차별 테스트 결과 (전체 테스트 수 기준)", 16, weight="bold")
b += legend(L, 55, [("통과", C_PASS), ("실패", C_FAIL), ("skip (도구가 명시적으로 거부)", C_SKIP)])
for i in range(0, 101, 20):
    x = L + i * scale
    b += f'<line x1="{x}" y1="{top-4}" x2="{x}" y2="{top+len(runs)*(bh+gap)}" stroke="{GRID}"/>' + t(x, top+len(runs)*(bh+gap)+16, i, 11, TXT2, "middle")
for k, (lab, sub, p, f, s) in enumerate(runs):
    y = top + k * (bh + gap)
    b += t(L-10, y+14, lab, 13, anchor="end") + t(L-10, y+28, sub, 10, TXT2, "end")
    x = L
    for v, col in ((p, C_PASS), (f, C_FAIL), (s, C_SKIP)):
        if v:
            w = v * scale
            b += f'<rect x="{x}" y="{y}" width="{max(w-2,1)}" height="{bh}" rx="3" fill="{col}"/>'
            if w > 22: b += t(x + w/2 - 1, y+20, v, 12, "#ffffff" if col != C_SKIP else TXT, "middle", "bold")
            x += w
    b += t(x+6, y+20, f"/ {p+f+s}", 11, TXT2)
b += t(L, H-12, "출처: results/week12·week13·week13_after/pytest_output, 팀원 제출 test_result.txt · docker-test_output_mac.txt", 10, TXT2)
open(os.path.join(OUT, "fig1_test_runs.svg"), "w", encoding="utf-8").write(svg(W, H, b))

# ---------- 그림 2: 묶음별 통과 수, 수정 전 vs 후 (묶음 막대) ----------
groups = [  # (묶음, 전체, 수정 전 통과, 수정 후 통과)
    ("12주차 기존 64", 64, 60, 64), ("N 정상 19", 19, 12, 19), ("K 계측 범위 11", 11, 5, 11),
    ("L 원논문 한계 2", 2, 2, 2), ("B 빌드 옵션 3", 3, 0, 0),
]
W, H, L, top = 760, 360, 60, 80
plot_h, maxv = 220, 64
colw = (W - L - 30) / len(groups)
C_BEFORE, C_AFTER = "#f47230", "#257de0"
b = t(20, 30, "그림 2. 테스트 묶음별 통과율: 13주차 수정 전 → 수정 후", 16, weight="bold")
b += legend(L, 58, [("수정 전 (11/24)", C_BEFORE), ("수정 후 (11/29)", C_AFTER)])
base = top + plot_h
for pct in (0, 25, 50, 75, 100):
    y = base - plot_h * pct / 100
    b += f'<line x1="{L}" y1="{y}" x2="{W-30}" y2="{y}" stroke="{GRID}"/>' + t(L-8, y+4, f"{pct}%", 11, TXT2, "end")
for k, (name, tot, bef, aft) in enumerate(groups):
    cx = L + colw * k + colw / 2
    for j, (v, col) in enumerate(((bef, C_BEFORE), (aft, C_AFTER))):
        hgt = plot_h * v / tot
        x = cx - 34 + j * 36
        if hgt > 0:
            b += f'<rect x="{x}" y="{base-hgt}" width="32" height="{hgt}" rx="3" fill="{col}"/>'
        b += t(x+16, base-hgt-6, f"{v}/{tot}", 11, TXT, "middle")
    b += t(cx, base+20, name, 12, TXT, "middle")
b += t(cx, base+36, "수정 후 3개 모두 skip(거부)", 10, TXT2, "middle")
b += t(L, H-14, "출처: results/week13/pytest_week13.txt, results/week13_after/pytest_output.txt (같은 99개 테스트, 기대값 변경 없음)", 10, TXT2)
open(os.path.join(OUT, "fig2_groups_before_after.svg"), "w", encoding="utf-8").write(svg(W, H, b))

# ---------- 그림 3: 예비 측정 가상 호출 1회당 시간 (로그 축 점 그림) ----------
import csv

bench = {}
for r in csv.DictReader(open(RAW)):
    if int(r["rep"]) > 0:  # rep=0 은 예열(측정 전에 제외하기로 정함)
        bench.setdefault(r["level"], []).append(float(r["ns_per_call"]))
def med(xs):
    xs = sorted(xs); n = len(xs); return (xs[n//2] + xs[(n-1)//2]) / 2
cols = {"plain": "#257de0", "fast": "#00b894", "slow": "#f47230"}
W, H, L, R, top = 760, 300, 110, 40, 70
lo, hi = 1, 10000
def lx(v): return L + (W - L - R) * (math.log10(v) - math.log10(lo)) / (math.log10(hi) - math.log10(lo))
b = t(20, 30, "그림 3. 검사 방식별 가상 호출 1회당 시간 (본측정, ns, 로그 축)", 16, weight="bold")
b += t(20, 50, "각 수준 30회 (예열 1회 제외), plain·fast 호출 10⁶, slow 호출 2×10⁴, 라운드 로빈", 11, TXT2)
rowh = 50
for e in range(0, 5):
    x = lx(10 ** e)
    b += f'<line x1="{x}" y1="{top}" x2="{x}" y2="{top+3*rowh}" stroke="{GRID}"/>' + t(x, top+3*rowh+16, f"{10**e:,}", 11, TXT2, "middle")
for k, lev in enumerate(("plain", "fast", "slow")):
    y = top + k * rowh + rowh / 2
    vals = sorted(bench[lev]); md = med(vals); base = med(bench["plain"])
    b += t(L-12, y+4, lev, 13, anchor="end", weight="bold")
    b += f'<line x1="{lx(vals[0])}" y1="{y}" x2="{lx(vals[-1])}" y2="{y}" stroke="{cols[lev]}" stroke-width="2"/>'
    for v in vals:
        b += f'<circle cx="{lx(v)}" cy="{y}" r="4" fill="{cols[lev]}" fill-opacity="0.35" stroke="#fff" stroke-width="1.5"/>'
    b += f'<rect x="{lx(md)-2}" y="{y-12}" width="4" height="24" rx="1" fill="{TXT}"/>'
    ratio = "" if lev == "plain" else f" (plain의 {md/base:,.1f}배)"
    if lev == "slow":
        b += t(lx(vals[0])-14, y+4, f"중앙값 {md:,.1f} ns (plain의 {md/base:,.0f}배)", 12, anchor="end")
    else:
        b += t(lx(vals[-1])+12, y+4, f"중앙값 {md:,.2f} ns{ratio}", 12)
b += t(L, top+3*rowh+34, "점 = 개별 실행, 검은 막대 = 중앙값, 선 = 최소~최대", 10, TXT2)
b += t(L, H-12, "출처: results/week14/bench_raw.csv, Docker vtint-env, 호스트 Win11 + WSL2 6.6, Intel Core Ultra 9 185H", 10, TXT2)
open(os.path.join(OUT, "fig3_bench_main.svg"), "w", encoding="utf-8").write(svg(W, H, b))
print("ok")
