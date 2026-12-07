import argparse
import json
import os
import time
import urllib.parse
import urllib.request

import pandas as pd

from ml.pipelines.descriptions import PAUSE_S, SPARQL, clean

BATCH = 40
MAX_USES = 4

# MeSH "pharmacological actions" of each record, with every tree number of the action.
QUERY = """PREFIX meshv: <http://id.nlm.nih.gov/mesh/vocab#>
PREFIX mesh: <http://id.nlm.nih.gov/mesh/>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
SELECT ?rec ?action ?tree ?note WHERE {{
  VALUES ?rec {{ {values} }}
  ?rec meshv:pharmacologicalAction ?pa .
  ?pa rdfs:label ?action ; meshv:treeNumber ?tn .
  ?tn rdfs:label ?tree .
  OPTIONAL {{ ?pa meshv:preferredConcept ?c . ?c meshv:scopeNote ?note . }}
}}"""

THERAPEUTIC = "D27.505.954"  # Therapeutic Uses: Anticoagulants, Antihypertensive Agents, ...
EFFECT = "D27.505.696"  # Physiological Effects of Drugs: Antipyretics, Diuretics, ...
MECHANISM = "D27.505.519"  # Molecular Mechanisms: Sodium Chloride Symporter Inhibitors, ...


def fetch(mesh_ids, cache):
    """Every pharmacological action of each MeSH record, asking NLM only about records not cached."""
    todo = sorted(set(mesh_ids) - set(cache))
    for start in range(0, len(todo), BATCH):
        batch = todo[start:start + BATCH]
        values = " ".join(f"mesh:{m}" for m in batch)
        url = SPARQL + "?" + urllib.parse.urlencode({"query": QUERY.format(values=values), "format": "JSON", "limit": 5000})
        for attempt in range(3):
            try:
                rows = json.load(urllib.request.urlopen(url, timeout=120))["results"]["bindings"]
                break
            except Exception as error:  # the endpoint sometimes drops a long response; try again
                if attempt == 2:
                    raise
                print(f"  retrying batch {start // BATCH + 1}: {error}")
                time.sleep(5)
        for m in batch:
            cache[m] = []
        for row in rows:
            cache[row["rec"]["value"].rsplit("/", 1)[1]].append(
                [row["action"]["value"], row["tree"]["value"], row.get("note", {}).get("value")])
        time.sleep(PAUSE_S)
        print(f"  {min(start + BATCH, len(todo))} / {len(todo)}")
    return cache


def uses(actions):
    """What a drug is used for, in MeSH's words: therapeutic uses first, then effects such as
    "Antipyretics". Mechanism-only actions ("Sodium Chloride Symporter Inhibitors") and non-medical
    ones ("Rodenticides" for warfarin) are left out."""
    trees, notes = {}, {}
    for action, tree, note in actions:
        trees.setdefault(action, set()).add(tree)
        notes[action] = note
    def rank(action):
        t = trees[action]
        if any(x.startswith(THERAPEUTIC) for x in t):
            return 0
        if any(x.startswith(EFFECT) for x in t) and not any(x.startswith(MECHANISM) for x in t):
            return 1
        return None
    kept = sorted((a for a in trees if rank(a) is not None), key=lambda a: (rank(a), a))
    return [{"name": a, "note": first_sentence(clean(notes[a])) if notes[a] else None} for a in kept[:MAX_USES]]


def first_sentence(text):
    end = text.find(". ")
    return text if end == -1 else text[:end + 1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--descriptions", default="data/processed/descriptions.parquet")
    parser.add_argument("--cache", default="data/raw/mesh_uses_cache.json")
    parser.add_argument("--out", default="data/processed/uses.parquet")
    args = parser.parse_args()

    drugs = pd.read_parquet(args.descriptions, columns=["drug_id", "mesh_id"])
    cache = json.load(open(args.cache, encoding="utf-8")) if os.path.exists(args.cache) else {}
    try:
        fetch(drugs.mesh_id.dropna(), cache)
    finally:  # keep what was fetched even if a batch fails
        with open(args.cache, "w", encoding="utf-8") as f:
            json.dump(cache, f)

    drugs["uses"] = [json.dumps(uses(cache.get(m, [])) if isinstance(m, str) else []) for m in drugs.mesh_id]
    drugs[["drug_id", "uses"]].to_parquet(args.out, index=False)
    with_uses = sum(u != "[]" for u in drugs.uses)
    print(f"{with_uses:,} of {len(drugs):,} drugs have a use from MeSH -> {args.out}")


if __name__ == "__main__":
    main()
