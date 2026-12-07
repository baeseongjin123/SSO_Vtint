"""bench_raw.csv → 수준별 중앙값·IQR·최소·최대 (rep=0 예열 제외). 사용: python3 summarize.py results/local/week14/bench_raw.csv"""
import csv, sys, statistics as st
def q(xs, p):  # 선형 보간 사분위수 (numpy 기본값과 같음)
    xs = sorted(xs); k = (len(xs) - 1) * p; f = int(k); c = min(f + 1, len(xs) - 1)
    return xs[f] + (xs[c] - xs[f]) * (k - f)
rows = list(csv.DictReader(open(sys.argv[1])))
data = {}
for r in rows:
    if int(r["rep"]) == 0: continue
    data.setdefault(r["level"], []).append(float(r["ns_per_call"]))
base = st.median(data["plain"])
print("level,n,median,q1,q3,min,max,ratio_vs_plain")
for lev in ("plain", "fast", "slow"):
    xs = data[lev]; m = st.median(xs)
    print(f"{lev},{len(xs)},{m:.2f},{q(xs,.25):.2f},{q(xs,.75):.2f},{min(xs):.2f},{max(xs):.2f},{m/base:.2f}")
