import argparse
import json
import os
import time
import urllib.parse
import urllib.request

import pandas as pd

# NLM RxClass: the MED-RT "may_treat" relation names the conditions a drug is used for.
RXCLASS = "https://rxnav.nlm.nih.gov/REST/rxclass/class/byRxcui.json"
PAUSE_S = 0.1  # NLM allows 20 requests a second per address; stay well under it
MAX_CONDITIONS = 12


def conditions(response):
    """Condition names from an RxClass byRxcui response, may_treat relations only, sorted."""
    items = (response.get("rxclassDrugInfoList") or {}).get("rxclassDrugInfo") or []
    names = {item["rxclassMinConceptItem"]["className"] for item in items
             if item.get("rela") == "may_treat" and item.get("relaSource") == "MEDRT"}
    return sorted(names, key=str.lower)[:MAX_CONDITIONS]


def fetch(rxcuis, cache):
    """RxClass answer for each RxCUI not in the cache; the cache is saved even if a request fails."""
    todo = sorted(set(rxcuis) - set(cache))
    for n, rxcui in enumerate(todo, start=1):
        query = urllib.parse.urlencode({"rxcui": rxcui, "relaSource": "MEDRT", "relas": "may_treat"})
        for attempt in range(3):
            try:
                cache[rxcui] = conditions(json.load(urllib.request.urlopen(f"{RXCLASS}?{query}", timeout=60)))
                break
            except Exception as error:
                if attempt == 2:
                    raise
                print(f"  retrying {rxcui}: {error}")
                time.sleep(5)
        time.sleep(PAUSE_S)
        if n % 100 == 0 or n == len(todo):
            print(f"  {n} / {len(todo)}")
    return cache


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--drugs", default="data/processed/drugs.parquet")
    parser.add_argument("--ddinter-kb", default="data/raw/openmrs_ddi/ddi_knowledge_base.json")
    parser.add_argument("--cache", default="data/raw/rxclass_cache.json")
    parser.add_argument("--out", default="data/processed/conditions.parquet")
    args = parser.parse_args()

    with open(args.ddinter_kb, encoding="utf-8") as f:
        rxcui_of = {d["drugbank_id"]: d["rxcui"] for d in json.load(f)["drugs"] if d.get("drugbank_id") and d.get("rxcui")}
    drugs = pd.read_parquet(args.drugs, columns=["drug_id", "drugbank_id"])
    drugs["rxcui"] = drugs.drugbank_id.map(rxcui_of)

    cache = json.load(open(args.cache, encoding="utf-8")) if os.path.exists(args.cache) else {}
    try:
        fetch(drugs.rxcui.dropna(), cache)
    finally:
        with open(args.cache, "w", encoding="utf-8") as f:
            json.dump(cache, f)

    drugs["conditions"] = [json.dumps(cache.get(r, []) if isinstance(r, str) else []) for r in drugs.rxcui]
    drugs[["drug_id", "conditions"]].to_parquet(args.out, index=False)
    found = sum(c != "[]" for c in drugs.conditions)
    print(f"{found:,} of {len(drugs):,} drugs have conditions from MED-RT -> {args.out}")


if __name__ == "__main__":
    main()
