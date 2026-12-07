#!/usr/bin/env python3
"""14주차 벤치 결과 → 요약 표(md) + 상자 그림(png).

컨테이너에는 matplotlib 이 없으므로 **호스트**에서 실행한다:
    python3 experiments/mac_bench/report.py            # results/local/mac_bench/bench.csv, results/local/mac_bench/bench_many.csv 읽음
출력: results/local/mac_bench/bench_summary.md, results/local/mac_bench/bench_boxplot.png
"""
import csv
import sys
from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager

ROOT = Path(__file__).resolve().parents[2]
RES = ROOT / "results" / "local" / "mac_bench"
LEVELS = ["plain", "fast", "slow"]
INPUTS = [  # (csv, 접미사, 그림 범례)
    ("bench.csv", "", "bm (vtable 2개)"),
    ("bench_many.csv", "_many", "bm_many (vtable 201개, vtsec 17,840B)"),
]
COLORS = ["#257de0", "#f47230"]  # 범주형 1·2번 (validate_palette.js 통과)
TEXT, TEXT2 = "#191919", "#666666"


def load(name, suffix):
    p = RES / name
    if not p.exists():
        return None
    d = {lv: [] for lv in LEVELS}
    calls = {}
    for r in csv.DictReader(open(p)):
        lv = r["level"][: len(r["level"]) - len(suffix)] if suffix else r["level"]
        d[lv].append(float(r["ns_per_call"]))
        calls[lv] = int(r["calls"])
    return {lv: np.array(v) for lv, v in d.items()}, calls


def stats(v):
    q1, med, q3 = np.percentile(v, [25, 50, 75])
    return dict(n=len(v), med=med, q1=q1, q3=q3, iqr=q3 - q1, lo=v.min(), hi=v.max())


def fmt(x):
    return f"{x:,.2f}"


def main():
    data = [(lab, *ld) for (f, s, lab) in INPUTS if (ld := load(f, s))]
    if not data:
        sys.exit("results/local/mac_bench/bench.csv 없음 — 먼저 experiments/mac_bench/run.sh 실행")

    # ---- 요약 표 ----
    md = ["# 14주차 벤치 요약 — 가상 호출 1회당 시간 (ns)", "",
          "대표값 = 중앙값, IQR = Q1–Q3. 배수 = 같은 입력의 plain 중앙값 대비.", ""]
    for lab, d, calls in data:
        base = np.median(d["plain"])
        md += [f"## 입력: {lab}", "",
               "| 수준 | 호출 수 | 실행 수 | 중앙값 | IQR (Q1–Q3) | IQR 폭 | 최소 | 최대 | plain 대비 배수 | plain 대비 추가 |",
               "|---|---:|---:|---:|---|---:|---:|---:|---:|---:|"]
        for lv in LEVELS:
            s = stats(d[lv])
            md.append(f"| `{lv}` | {calls[lv]:,} | {s['n']} | **{fmt(s['med'])}** | "
                      f"{fmt(s['q1'])}–{fmt(s['q3'])} | {fmt(s['iqr'])} | {fmt(s['lo'])} | {fmt(s['hi'])} | "
                      f"{s['med'] / base:,.1f}× | +{fmt(s['med'] - base)} |")
        f, sl = np.median(d["fast"]), np.median(d["slow"])
        md += ["", f"- fast/plain = **{f / base:.1f}×**, slow/plain = **{sl / base:,.0f}×**, "
                   f"slow/fast = **{sl / f:,.0f}×**", ""]
    (RES / "bench_summary.md").write_text("\n".join(md), encoding="utf-8")

    # ---- 상자 그림 (로그 축: plain·fast 는 ns, slow 는 µs 단위라 한 선형 축에 못 담음) ----
    for fam in ["AppleGothic", "Apple SD Gothic Neo", "NanumGothic", "Noto Sans CJK KR"]:
        if any(fam == f.name for f in font_manager.fontManager.ttflist):
            plt.rcParams["font.family"] = fam
            break
    plt.rcParams["axes.unicode_minus"] = False
    fig, ax = plt.subplots(figsize=(8, 5), dpi=150)
    k = len(data)
    width = 0.32
    for i, (lab, d, _) in enumerate(data):
        pos = [j + (i - (k - 1) / 2) * (width + 0.06) for j in range(len(LEVELS))]
        bp = ax.boxplot([d[lv] for lv in LEVELS], positions=pos, widths=width, whis=(0, 100),
                        patch_artist=True, manage_ticks=False)
        for b in bp["boxes"]:
            b.set(facecolor=COLORS[i] + "40", edgecolor=COLORS[i], linewidth=1.5)
        for part in ("whiskers", "caps"):
            for ln in bp[part]:
                ln.set(color=COLORS[i], linewidth=1.2)
        for ln in bp["medians"]:
            ln.set(color=COLORS[i], linewidth=2.5)
        # 개별 실행 30점 (살짝 흩뿌림)
        rng = np.random.default_rng(0)
        for p, lv in zip(pos, LEVELS):
            ax.scatter(p + rng.uniform(-width / 4, width / 4, len(d[lv])), d[lv], s=8,
                       color=COLORS[i], alpha=0.45, linewidths=0, zorder=3)
            med = np.median(d[lv])
            ax.annotate(f"{med:,.1f}", (p, np.max(d[lv])), xytext=(0, 4), textcoords="offset points",
                        ha="center", va="bottom", fontsize=8, color=TEXT)
        ax.plot([], [], color=COLORS[i], linewidth=6, alpha=0.6, label=lab)
    ax.set_yscale("log")
    ax.set_xticks(range(len(LEVELS)))
    ax.set_xticklabels(["plain\n(검사 끔)", "fast\n(vtsec 빠른 경로)", "slow\n(호출마다 maps 조회)"],
                       color=TEXT)
    ax.set_ylabel("가상 호출 1회당 시간 (ns, 로그 축)", color=TEXT)
    ax.set_title("검사 방식별 가상 호출 비용 — 30회 실행, 숫자는 중앙값", color=TEXT, fontsize=11)
    ax.grid(axis="y", which="major", color="#e5e5e5", linewidth=0.8)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color("#bbbbbb")
    ax.tick_params(colors=TEXT2)
    ax.set_ylim(1, 2e4)
    ax.legend(frameon=False, loc="upper left", fontsize=9)
    fig.text(0.01, 0.01, "환경: MacBook M3 · Docker Desktop linux/amd64 (Rosetta 에뮬레이션). "
             "절대값은 13주차(WSL2 네이티브)와 비교 불가, 같은 환경 안의 배수만 비교.",
             fontsize=7, color=TEXT2)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(RES / "bench_boxplot.png")
    print("\n".join(md))
    print(f"\n그림: {RES / 'bench_boxplot.png'}")


if __name__ == "__main__":
    main()
