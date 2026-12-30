import csv
import re
import statistics
from collections import Counter, defaultdict

with open("excel_templates_market_scrape.csv", encoding="utf-8-sig", newline="") as f:
    rows = list(csv.DictReader(f))

print(f"TOTAL LISTINGS: {len(rows)}")
by_plat = defaultdict(list)
by_cat = defaultdict(list)
all_prices = []
free_count = 0
cf_rows = []

for r in rows:
    p_str = (r["Price_USD"] or "").replace("$", "").replace(",", "").strip()
    try:
        p = float(p_str)
    except ValueError:
        p = None
    if p == 0:
        free_count += 1
    if p is not None and p > 0:
        all_prices.append(p)
        by_plat[r["Platform"]].append(p)
        by_cat[r["Category / Sub-niche"]].append(p)
    hay = f"{r['Category / Sub-niche']} {r['Product Title']} {r['Key_Tabs_Or_Features']}".lower()
    if any(k in hay for k in ["13-week", "13 week", "cash flow", "cashflow", "dso", "dpo", "dio", "working capital", "treasury", "revolver", "liquidity"]):
        cf_rows.append(r)


def stats(arr):
    arr = sorted(arr)
    if not arr:
        return "n=0"
    q = statistics.quantiles(arr, n=4) if len(arr) >= 4 else [arr[0], statistics.median(arr), arr[-1]]
    return (
        f"n={len(arr)}, min=${min(arr):.0f}, Q1=${q[0]:.1f}, "
        f"med=${statistics.median(arr):.1f}, mean=${statistics.mean(arr):.1f}, "
        f"Q3=${q[2]:.1f}, max=${max(arr):.0f}"
    )


print(f"FREE LISTINGS: {free_count}")
print("ALL PAID:", stats(all_prices))
print("\nBY PLATFORM:")
for k, v in sorted(by_plat.items()):
    print(f"  {k}: {stats(v)}")

print("\nBY CATEGORY:")
for k, v in sorted(by_cat.items()):
    print(f"  {k}: {stats(v)}")

print(f"\nDIRECT CASH FLOW / WORKING CAPITAL COMPS ({len(cf_rows)}):")
cf_prices = []
for r in cf_rows:
    p_str = (r["Price_USD"] or "").replace("$", "").replace(",", "").strip()
    try:
        pv = float(p_str)
        if pv > 0:
            cf_prices.append(pv)
    except ValueError:
        pass
    print(
        f"  [{r['Platform']}] ${r['Price_USD']} | {r['Category / Sub-niche']} | {r['Product Title']} "
        f"| Seller={r['Seller / Author Name']} | Demand={r['Demand_Signal']}"
    )
    if r["Key_Tabs_Or_Features"]:
        print(f"      Features: {r['Key_Tabs_Or_Features']}")
    if r["Buyer_Questions_Or_Complaints"] and r["Buyer_Questions_Or_Complaints"].lower() not in ("none", "none visible", "n/a"):
        print(f"      Buyer Q/C: {r['Buyer_Questions_Or_Complaints']}")
    if r["Listing_Quality_Weakness"]:
        print(f"      Weakness: {r['Listing_Quality_Weakness']}")

print("\nDIRECT COMPS PAID STATS:", stats(cf_prices))

print("\nALL BUYER QUESTIONS / COMPLAINTS (ALL 68):")
for r in rows:
    q = (r["Buyer_Questions_Or_Complaints"] or "").strip()
    if q and q.lower() not in ("none", "none visible", "n/a", ""):
        print(f"  [{r['Platform']} ${r['Price_USD']}] {r['Product Title'][:50]} -> {q}")

print("\nTITLE KEYWORD FREQUENCIES (ALL 68):")
stop = {"the", "and", "for", "with", "in", "of", "to", "a", "an", "on", "by", "or", "-", "&", "|", "–"}
wc = Counter()
for r in rows:
    words = re.findall(r"[A-Za-z0-9\-]+", r["Product Title"].lower())
    for w in words:
        if len(w) > 1 and w not in stop:
            wc[w] += 1
print(" ", wc.most_common(35))
