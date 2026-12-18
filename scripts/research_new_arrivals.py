#!/usr/bin/env python3
"""Research only vehicles in the current scrape that are missing from the archive,
then merge them without touching existing archive entries' research."""
import json, sys
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "docs"))
import research_fast_v4 as rf

DATA = REPO / "data"

def vid(v):
    return rf.vehicle_id(v)

def main():
    token = rf.get_token()
    if not token:
        print("auth failed"); sys.exit(1)
    inv = json.load(open(DATA / "cagles_inventory_latest.json"))["vehicles"]
    archive = rf.load_archive()
    ledger = rf.load_ledger()
    partial_path = DATA / "research_new_partial.json"
    partial = json.load(open(partial_path)) if partial_path.exists() else {}
    missing = [v for v in inv if vid(v) not in archive and vid(v) not in partial]
    print(f"current={len(inv)} archive={len(archive)} partial={len(partial)} todo={len(missing)}")
    for v in missing:
        print("  ", v["year"], v["make"], v["model"], "row", v["yard_row"], v["arrival_date"])
    fresh = partial
    for i, v in enumerate(missing, 1):
        print(f"\n[{i}/{len(missing)}] {v['year']} {v['make']} {v['model']} r{v['yard_row']}")
        parts = {}
        for pname, cfg in rf.PARTS.items():
            st = rf.search_part(token, v, pname, cfg)
            if st:
                price = st.get("median", st["avg"])
                m = rf.calc_margin(price, cfg["cost"])
                parts[pname] = {"active": st, "yard_cost": cfg["cost"], "est_margin": m}
                print(f"   {pname:22s} ${price:6.0f} n={st['count']:2d} margin ${m:.0f}")
        margins = {p: d["est_margin"] for p, d in parts.items()}
        result = {
            "vehicle": v, "parts": parts,
            "best_margin": max(margins.values()) if margins else 0,
            "total_margin": sum(margins.values()) if margins else 0,
            "parts_with_data": len(parts),
        }
        fresh[vid(v)] = result
        json.dump(fresh, open(partial_path, "w"), indent=2)
        ledger[vid(v)] = datetime.now().isoformat()
        print(f"   -> best ${result['best_margin']:.0f} total ${result['total_margin']:.0f}", flush=True)

    # merge: add fresh entries, refresh last_seen for every current vehicle,
    # mark others stale / evict past 56 days
    today = datetime.now()
    cur_ids = {vid(v) for v in inv}
    for k, r in fresh.items():
        archive[k] = rf.archive_entry(r["vehicle"], r["parts"], r["best_margin"],
                                      r["total_margin"], r["parts_with_data"], is_stale=False)
    for k in list(archive.keys()):
        if k in cur_ids:
            archive[k]["is_stale"] = False
            archive[k]["last_seen_date"] = today.strftime("%Y-%m-%d")
        else:
            e = archive[k]
            try:
                age = (today - datetime.strptime(e.get("last_seen_date", "1970-01-01"), "%Y-%m-%d")).days
            except Exception:
                age = 999
            if age <= rf.STALE_DAYS:
                e["is_stale"] = True
            else:
                del archive[k]
    rf.save_archive(archive)
    rf.save_ledger(ledger)
    json.dump(list(archive.values()), open(DATA / "research_output_latest.json", "w"), indent=2)
    print(f"\narchive now {len(archive)} (active={sum(1 for e in archive.values() if not e.get('is_stale'))})")
    # all done — clear the partial so a future run starts clean
    try:
        partial_path.unlink()
    except Exception:
        pass

if __name__ == "__main__":
    main()
