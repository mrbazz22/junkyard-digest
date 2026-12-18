#!/usr/bin/env python3
"""Recompute wheel-set comps from single OEM wheel listings (title-validated, year required)."""
import json, sys, re, statistics
from pathlib import Path
REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import hidden_gems_research as hg

DATA = REPO / "data"
OUT = DATA / "hidden_gems_2026-12-18.json"
ALIAS = {(y, m, mo, r): a for (y, m, mo, r, a, parts) in hg.T}
BAD = re.compile(r"center cap|hubcap|hub cap|lug nut|tpms|valve stem|\bbolt|spare|cover|emblem|logo|cap set", re.I)

def main():
    tok = hg.token()
    d = json.load(open(OUT))
    for v in d["vehicles"]:
        vv = v["vehicle"]; y = int(vv["year"])
        alias = ALIAS.get((vv["year"], vv["make"], vv["model"], vv["yard_row"]))
        if not alias:
            continue
        q = f"{y} {vv['make']} {vv['model']} OEM wheel rim"
        items = hg.search(tok, q)
        kept = []
        for it in items:
            t = it.get("title", "")
            if BAD.search(t): continue
            tl = t.lower()
            if not re.search(alias, tl): continue
            if not re.search(r"\bwheel|\brim\b", tl): continue
            yrs = hg.years_in(t)
            if not yrs or not any(y - 2 <= x <= y + 2 for x in yrs): continue
            try: p = float(it["price"]["value"])
            except Exception: continue
            if p < 40: continue
            kept.append({"t": t, "p": p})
        if kept:
            prices = sorted(x["p"] for x in kept)
            med = statistics.median(prices)
            set_est = round(med * 4, 2)
            margin = round(set_est - 140 - 12 - (set_est * 0.13 + 0.30), 2)
            v["parts"]["wheels (set)"] = {"q": q, "cost": 140, "median": set_est, "avg_trim": set_est,
                                           "min": prices[0]*4, "max": prices[-1]*4, "n": len(kept),
                                           "est_margin": margin, "comps": kept[:8],
                                           "single_wheel_median": med}
            print(f"{vv['year']} {vv['make']} {vv['model']} r{vv['yard_row']}: single ${med:.0f} x4=${set_est:.0f} n={len(kept)} margin ${margin:.0f}")
        else:
            v["parts"].pop("wheels (set)", None)
            print(f"{vv['year']} {vv['make']} {vv['model']} r{vv['yard_row']}: -- none")
        json.dump(d, open(OUT, "w"), indent=2)

if __name__ == "__main__":
    main()
