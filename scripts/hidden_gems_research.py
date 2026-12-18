#!/usr/bin/env python3
"""Hidden-gems deep dive: title-validated eBay active-listing comps for premium parts
on the current Cagle's lot. Uses Cagle's published price list for yard cost."""
import os, sys, json, time, base64, re, statistics, requests
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
DATA = REPO / "data"
OUT = DATA / "hidden_gems_2026-12-18.json"
INV = DATA / "cagles_inventory_latest.json"

CRED = json.load(open(Path.home() / ".openclaw" / "ebay_credentials.json"))["production"]
CLIENT_ID, CLIENT_SECRET = CRED["app_id"], CRED["cert_id"]
_last = 0

def rate_limit():
    global _last
    e = time.time() - _last
    if e < 0.4:
        time.sleep(0.4 - e)
    _last = time.time()

def token():
    b = base64.b64encode(f"{CLIENT_ID}:{CLIENT_SECRET}".encode()).decode()
    r = requests.post("https://api.ebay.com/identity/v1/oauth2/token",
                      headers={"Authorization": f"Basic {b}"},
                      data={"grant_type": "client_credentials", "scope": "https://api.ebay.com/oauth/api_scope"},
                      timeout=20)
    r.raise_for_status()
    return r.json()["access_token"]

def search(tok, q):
    rate_limit()
    r = requests.get("https://api.ebay.com/buy/browse/v1/item_summary/search",
                     headers={"Authorization": f"Bearer {tok}", "X-EBAY-C-MARKETPLACE-ID": "EBAY_US"},
                     params={"q": q, "limit": 20, "filter": "conditionIds:{3000|4000|5000}"}, timeout=25)
    if r.status_code != 200:
        return []
    return r.json().get("itemSummaries", [])

# ---- parts: query text, title regex, Cagle's price-list cost ----
P = {
    "instrument cluster": ("instrument cluster", r"instrument cluster|speedometer|gauge cluster|\bcluster\b", 25),
    "ECU/DME": ("ECU ECM computer", r"\becu\b|\becm\b|\bdme\b|\bmsv\b|engine computer|brain box|computer", 30),
    "ABS/DSC module": ("ABS module", r"\babs\b.*(module|pump|controller|unit)|(module|pump|controller|unit).*\babs\b|\bdsc\b|\bvdim\b", 45),
    "amplifier": ("amplifier", r"\bamp\b|amplifier", 20),
    "navigation/radio": ("navigation radio", r"navigation|\bnav\b|\bradio\b|head unit|\bscreen\b|\bdisplay\b|comand|idrive|\bccc\b|sync", 25),
    "headlight (HID)": ("headlight assembly", r"headlight|head lamp|headlamp", 50),
    "wheels (set)": ("wheels set of 4", r"set of (4|four)|4[ -]?(pc|pcs|wheel)|wheels", 140),
    "turbocharger": ("turbocharger", r"\bturbo", 60),
    "transmission": ("transmission", r"transmission|\btransaxle\b", 200),
    "transfer case": ("transfer case", r"transfer case", 125),
    "engine": ("engine motor", r"\bengine\b|\bmotor\b", 300),
    "valve body": ("transmission valve body", r"valve body", 100),
    "steering column": ("steering column", r"steering column", 40),
    "seat (bucket)": ("seat", r"\bseat\b", 35),
    "rear DVD": ("rear DVD player", r"\bdvd\b|rear entertainment", 20),
    "liftgate motor": ("power liftgate motor", r"liftgate|lift gate|tailgate", 25),
    "sliding door motor": ("sliding door motor", r"sliding door|door motor|door actuator", 25),
    "air suspension": ("air suspension compressor", r"air ride|air suspension|air strut|air shock", 25),
    "carburetor": ("carburetor", r"carburetor|carb\b", 25),
}

# ---- target vehicles: aliases must match title; parts to query ----
# alias regex is lowercased-match on title
T = [
    ("2006","BMW","325","33", r"325|328|330|\be90\b|3[ -]?series", ["instrument cluster","ECU/DME","ABS/DSC module","amplifier","navigation/radio","headlight (HID)","wheels (set)","steering column","transmission"]),
    ("2006","LEXUS","IS 350","33", r"is[ -]?250|is[ -]?350|\bis\b|gse2", ["instrument cluster","ECU/DME","ABS/DSC module","amplifier","navigation/radio","headlight (HID)","wheels (set)","steering column","transmission"]),
    ("2011","MERCEDES-BENZ","C 300","24", r"c[ -]?300|c[ -]?250|c[ -]?350|\bw204\b|c[ -]?class", ["instrument cluster","ECU/DME","ABS/DSC module","amplifier","navigation/radio","headlight (HID)","wheels (set)","valve body","transmission"]),
    ("2009","CADILLAC","CTS","53", r"\bcts\b", ["instrument cluster","ECU/DME","ABS/DSC module","amplifier","navigation/radio","headlight (HID)","wheels (set)","seat (bucket)","transmission"]),
    ("2010","MAZDA","CX-9","33", r"cx[ -]?9", ["instrument cluster","ECU/DME","ABS/DSC module","amplifier","navigation/radio","headlight (HID)","wheels (set)","liftgate motor","transmission"]),
    ("2015","FORD","FUSION","16", r"fusion", ["instrument cluster","ECU/DME","ABS/DSC module","amplifier","navigation/radio","headlight (HID)","wheels (set)","turbocharger","transmission"]),
    ("2013","FORD","FUSION","19", r"fusion", ["instrument cluster","ECU/DME","ABS/DSC module","amplifier","navigation/radio","headlight (HID)","wheels (set)","turbocharger","transmission"]),
    ("2012","FORD","FOCUS","19", r"focus", ["instrument cluster","ECU/DME","ABS/DSC module","amplifier","navigation/radio","headlight (HID)","wheels (set)","transmission"]),
    ("2013","DODGE","DART","57", r"dart", ["instrument cluster","ECU/DME","ABS/DSC module","amplifier","navigation/radio","headlight (HID)","wheels (set)","turbocharger","transmission"]),
    ("2013","NISSAN","JUKE","33", r"juke", ["instrument cluster","ECU/DME","ABS/DSC module","amplifier","navigation/radio","headlight (HID)","wheels (set)","turbocharger","transmission"]),
    ("2001","SUBARU","OUTBACK","33", r"outback|legacy|ez30|ez25", ["instrument cluster","ECU/DME","amplifier","navigation/radio","wheels (set)","engine","transmission"]),
    ("1998","TOYOTA","4RUNNER","24", r"4[ -]?runner", ["instrument cluster","ECU/DME","ABS/DSC module","wheels (set)","transfer case","engine","transmission"]),
    ("2000","CHEVROLET","TAHOE","1", r"tahoe|yukon|silverado|suburban", ["instrument cluster","ECU/DME","ABS/DSC module","amplifier","wheels (set)","transfer case","engine","transmission"]),
    ("2004","ACURA","TL","24", r"\btl\b", ["instrument cluster","ECU/DME","ABS/DSC module","amplifier","navigation/radio","headlight (HID)","wheels (set)","transmission"]),
    ("2011","HONDA","CR-V","24", r"cr[ -]?v", ["instrument cluster","ECU/DME","ABS/DSC module","amplifier","navigation/radio","headlight (HID)","wheels (set)","transmission"]),
    ("2007","TOYOTA","CAMRY","24", r"camry", ["instrument cluster","ECU/DME","ABS/DSC module","amplifier","navigation/radio","headlight (HID)","wheels (set)","transmission"]),
    ("2010","DODGE","GRAND CARAVAN","57", r"grand caravan|caravan|town.*country|voyager", ["instrument cluster","ECU/DME","amplifier","navigation/radio","rear DVD","wheels (set)","sliding door motor","liftgate motor","seat (bucket)","transmission"]),
    ("2008","CHRYSLER","TOWN & COUNTRY","57", r"town.*country|grand caravan|caravan|voyager", ["instrument cluster","ECU/DME","amplifier","navigation/radio","rear DVD","wheels (set)","sliding door motor","liftgate motor","seat (bucket)","transmission"]),
    ("2015","DODGE","JOURNEY","57", r"journey", ["instrument cluster","ECU/DME","amplifier","navigation/radio","rear DVD","wheels (set)","seat (bucket)","transmission"]),
    ("2009","HONDA","CIVIC","33", r"civic", ["instrument cluster","ECU/DME","ABS/DSC module","navigation/radio","headlight (HID)","wheels (set)","engine","transmission"]),
    ("2008","HONDA","FIT","24", r"\bfit\b", ["instrument cluster","ECU/DME","ABS/DSC module","wheels (set)","engine","transmission"]),
    ("2011","KIA","SPORTAGE","24", r"sportage", ["instrument cluster","ECU/DME","ABS/DSC module","amplifier","navigation/radio","headlight (HID)","wheels (set)","engine","transmission"]),
    ("2015","CHEVROLET","CRUZE","47", r"cruze", ["instrument cluster","ECU/DME","ABS/DSC module","amplifier","navigation/radio","headlight (HID)","wheels (set)","turbocharger","transmission"]),
    ("2008","CHEVROLET","HHR","47", r"\bhhr\b", ["instrument cluster","ECU/DME","ABS/DSC module","amplifier","navigation/radio","wheels (set)","turbocharger","engine","transmission"]),
    ("2011","NISSAN","ALTIMA","33", r"altima", ["instrument cluster","ECU/DME","ABS/DSC module","amplifier","navigation/radio","headlight (HID)","wheels (set)","transmission"]),
    ("1999","VOLVO","S70","33", r"\bs70\b|\bv70\b|850", ["instrument cluster","ECU/DME","ABS/DSC module","amplifier","wheels (set)","turbocharger","engine","transmission"]),
    ("2004","NISSAN","PATHFINDER","24", r"pathfinder", ["instrument cluster","ECU/DME","ABS/DSC module","wheels (set)","transfer case","engine","transmission"]),
    ("2007","NISSAN","FRONTIER","24", r"frontier|xterra|pathfinder", ["instrument cluster","ECU/DME","ABS/DSC module","wheels (set)","transfer case","engine","transmission"]),
    ("2013","BUICK","ENCLAVE","53", r"enclave|traverse|acadia", ["instrument cluster","ECU/DME","ABS/DSC module","amplifier","navigation/radio","headlight (HID)","wheels (set)","rear DVD","seat (bucket)","liftgate motor","transmission"]),
    ("2013","CHEVROLET","EQUINOX","53", r"equinox|terrain", ["instrument cluster","ECU/DME","ABS/DSC module","amplifier","navigation/radio","headlight (HID)","wheels (set)","transmission"]),
    ("2012","BUICK","ENCLAVE","53", r"enclave|traverse|acadia", ["instrument cluster","ECU/DME","ABS/DSC module","amplifier","navigation/radio","headlight (HID)","wheels (set)","transmission"]),
    ("2000","BUICK","PARK AVENUE","47", r"park avenue|lesabre|bonneville|riviera", ["instrument cluster","ECU/DME","ABS/DSC module","amplifier","wheels (set)","engine","transmission"]),
    ("2008","CHEVROLET","MALIBU","53", r"malibu", ["instrument cluster","ECU/DME","ABS/DSC module","amplifier","navigation/radio","wheels (set)","engine","transmission"]),
    ("2004","CHEVROLET","IMPALA","53", r"impala", ["instrument cluster","ECU/DME","ABS/DSC module","amplifier","navigation/radio","wheels (set)","engine","transmission"]),
    ("2015","CHEVROLET","SONIC","47", r"sonic", ["instrument cluster","ECU/DME","ABS/DSC module","navigation/radio","wheels (set)","engine","transmission"]),
    ("2010","CHEVROLET","EQUINOX","47", r"equinox|terrain", ["instrument cluster","ECU/DME","ABS/DSC module","amplifier","navigation/radio","wheels (set)","engine","transmission"]),
    ("2012","CHEVROLET","IMPALA","47", r"impala", ["instrument cluster","ECU/DME","ABS/DSC module","amplifier","navigation/radio","wheels (set)","engine","transmission"]),
    ("2007","CHRYSLER","PT CRUISER","57", r"pt cruiser", ["instrument cluster","ECU/DME","ABS/DSC module","amplifier","navigation/radio","turbocharger","engine","transmission"]),
    ("2002","CHRYSLER","SEBRING","57", r"sebring", ["instrument cluster","ECU/DME","ABS/DSC module","amplifier","wheels (set)","engine","transmission"]),
    ("2007","CHRYSLER","TOWN & COUNTRY","57", r"town.*country|grand caravan|caravan|voyager", ["instrument cluster","ECU/DME","amplifier","navigation/radio","rear DVD","seat (bucket)","transmission"]),
    ("1998","DODGE","RAM VAN 3500","4", r"ram van|b1500|b2500|b3500", ["instrument cluster","ECU/DME","wheels (set)","engine","transmission"]),
    ("2000","DODGE","DAKOTA","57", r"dakota|durango", ["instrument cluster","ECU/DME","ABS/DSC module","wheels (set)","transfer case","engine","transmission"]),
    ("1983","DODGE","D50","33", r"d50|ram 50|colt|plymouth", ["instrument cluster","carburetor","wheels (set)","engine","transmission"]),
    ("2002","DODGE","DAKOTA","57", r"dakota|durango", ["instrument cluster","ECU/DME","ABS/DSC module","wheels (set)","transfer case","engine","transmission"]),
    ("2001","FORD","F-150","4", r"f-?150|f150", ["instrument cluster","ECU/DME","ABS/DSC module","amplifier","wheels (set)","transfer case","engine","transmission"]),
    ("2012","FORD","FUSION","16", r"fusion", ["instrument cluster","ECU/DME","ABS/DSC module","amplifier","navigation/radio","wheels (set)","engine","transmission"]),
    ("2006","FORD","FUSION","16", r"fusion", ["instrument cluster","ECU/DME","ABS/DSC module","amplifier","navigation/radio","wheels (set)","engine","transmission"]),
    ("2003","FORD","TAURUS","19", r"taurus|sable", ["instrument cluster","ECU/DME","ABS/DSC module","amplifier","wheels (set)","engine","transmission"]),
    ("2001","FORD","TAURUS","19", r"taurus|sable", ["instrument cluster","ECU/DME","ABS/DSC module","amplifier","wheels (set)","engine","transmission"]),
    ("2017","FORD","FIESTA","19", r"fiesta", ["instrument cluster","ECU/DME","ABS/DSC module","navigation/radio","turbocharger","wheels (set)","engine","transmission"]),
    ("2003","FORD","CROWN VICTORIA","19", r"crown victoria|grand marquis|town car", ["instrument cluster","ECU/DME","ABS/DSC module","amplifier","wheels (set)","engine","transmission"]),
    ("2000","HONDA","ACCORD","33", r"accord", ["instrument cluster","ECU/DME","ABS/DSC module","amplifier","navigation/radio","wheels (set)","engine","transmission"]),
    ("1999","HONDA","ACCORD","24", r"accord", ["instrument cluster","ECU/DME","ABS/DSC module","amplifier","navigation/radio","wheels (set)","engine","transmission"]),
    ("2001","HONDA","ACCORD","32", r"accord", ["instrument cluster","ECU/DME","ABS/DSC module","amplifier","navigation/radio","wheels (set)","engine","transmission"]),
    ("2000","HONDA","ACCORD","24", r"accord", ["instrument cluster","ECU/DME","ABS/DSC module","amplifier","navigation/radio","wheels (set)","engine","transmission"]),
    ("2006","HYUNDAI","AZERA","32", r"azera|sonata|grandeur", ["instrument cluster","ECU/DME","ABS/DSC module","amplifier","navigation/radio","wheels (set)","engine","transmission"]),
    ("2009","HYUNDAI","ELANTRA","33", r"elantra", ["instrument cluster","ECU/DME","ABS/DSC module","navigation/radio","wheels (set)","engine","transmission"]),
    ("1999","LINCOLN","TOWN CAR","16", r"town car|crown victoria|grand marquis", ["instrument cluster","ECU/DME","amplifier","wheels (set)","air suspension","engine","transmission"]),
    ("2005","MITSUBISHI","ECLIPSE","24", r"eclipse", ["instrument cluster","ECU/DME","ABS/DSC module","amplifier","wheels (set)","engine","transmission"]),
    ("2014","MITSUBISHI","OUTLANDER","24", r"outlander", ["instrument cluster","ECU/DME","ABS/DSC module","amplifier","navigation/radio","wheels (set)","engine","transmission","transfer case"]),
    ("2005","NISSAN","MURANO","33", r"murano", ["instrument cluster","ECU/DME","ABS/DSC module","amplifier","navigation/radio","wheels (set)","engine","transmission","transfer case"]),
    ("2009","NISSAN","MURANO","33", r"murano", ["instrument cluster","ECU/DME","ABS/DSC module","amplifier","navigation/radio","wheels (set)","engine","transmission","transfer case"]),
    ("2004","PONTIAC","GRAND PRIX","47", r"grand prix", ["instrument cluster","ECU/DME","ABS/DSC module","amplifier","navigation/radio","wheels (set)","engine","transmission"]),
    ("2008","PONTIAC","G6","53", r"\bg6\b|malibu|aura", ["instrument cluster","ECU/DME","ABS/DSC module","amplifier","navigation/radio","wheels (set)","engine","transmission"]),
    ("2006","PONTIAC","TORRENT","47", r"torrent|equinox", ["instrument cluster","ECU/DME","ABS/DSC module","wheels (set)","engine","transmission"]),
    ("2000","PONTIAC","MONTANA","47", r"montana|venture|silhouette", ["instrument cluster","ECU/DME","ABS/DSC module","wheels (set)","engine","transmission"]),
    ("2006","SCION","TC","33", r"\btc\b|scion tc", ["instrument cluster","ECU/DME","ABS/DSC module","amplifier","wheels (set)","engine","transmission"]),
    ("2003","TOYOTA","AVALON","33", r"avalon", ["instrument cluster","ECU/DME","ABS/DSC module","amplifier","navigation/radio","wheels (set)","engine","transmission"]),
]

def years_in(title):
    return [int(y) for y in re.findall(r"(?<!\d)(19\d{2}|20\d{2})(?!\d)", title)]

def relevant(title, y, alias, part_re):
    t = title.lower()
    if not re.search(part_re, t):
        return False
    if not re.search(alias, t):
        return False
    yrs = years_in(title)
    if yrs and not any(y - 2 <= x <= y + 2 for x in yrs):
        return False
    return True

def main():
    tok = token()
    inv = json.load(open(INV))["vehicles"]
    # map targets to actual inventory rows (guard against changes)
    out = {"generated_at": datetime.now().isoformat(), "source": "eBay Browse API active used listings, title-validated",
           "note": "Comps are ACTIVE asking prices (median), not sold prices. Cagle's cost from published price list.",
           "vehicles": []}
    done = set()
    if OUT.exists():
        try:
            prev = json.load(open(OUT))
            out["vehicles"] = prev.get("vehicles", [])
            for x in out["vehicles"]:
                vv = x["vehicle"]
                done.add((vv["year"], vv["make"], vv["model"], vv["yard_row"]))
            print(f"resuming with {len(done)} vehicles done")
        except Exception:
            pass
    for (y, make, model, row, alias, parts) in T:
        if (y, make, model, row) in done:
            continue
        vy = int(y)
        vrow = next((v for v in inv if v["year"] == y and v["make"] == make and v["model"] == model and v["yard_row"] == row), None)
        if not vrow:
            print("SKIP not in current inventory:", y, make, model, row); continue
        print(f"\n=== {y} {make} {model} r{row} ===")
        vres = {"vehicle": vrow, "parts": {}}
        for pname in parts:
            qtext, pre, cost = P[pname]
            q = f"{y} {make} {model} {qtext}"
            items = search(tok, q)
            kept = []
            for it in items:
                title = it.get("title", "")
                if relevant(title, vy, alias, pre):
                    try:
                        price = float(it["price"]["value"])
                    except Exception:
                        continue
                    kept.append({"t": title, "p": price})
            if kept:
                prices = sorted(k["p"] for k in kept)
                med = statistics.median(prices)
                # trim extreme top/bottom 1 when enough samples
                core = prices[1:-1] if len(prices) >= 5 else prices
                tavg = round(sum(core) / len(core), 2)
                est = med
                m = round(est - cost - 12 - (est * 0.13 + 0.30), 2)
                vres["parts"][pname] = {"q": q, "cost": cost, "median": med, "avg_trim": tavg,
                                        "min": prices[0], "max": prices[-1], "n": len(kept),
                                        "est_margin": m, "comps": kept[:8]}
                print(f"  {pname:20s} med ${med:7.0f} avg ${tavg:7.0f} n={len(kept):2d} margin ${m:7.0f}")
            else:
                print(f"  {pname:20s} -- no validated comps")
        out["vehicles"].append(vres)
        json.dump(out, open(OUT, "w"), indent=2)
    print("\nsaved", OUT)

if __name__ == "__main__":
    main()
