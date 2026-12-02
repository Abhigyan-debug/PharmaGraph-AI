import argparse
import hashlib
import json
import os
import time

import pandas as pd
from pydantic import BaseModel, Field

MODEL = "gemini-3.5-flash-lite"  # Google's fast, low-cost model (ai.google.dev models page, 2026-11)
NOT_STATED = "Not stated in our sources."

# The model only rewords facts we already hold (MeSH, MED-RT); it must not add any of its own.
SYSTEM = f"""You write short drug summaries for patients in plain English, for a 12-year-old reader.
Use only the facts in the message. Do not add conditions, doses, side effects, brand names, warnings
or advice that the facts do not state, even if you know them. Leave out non-medical uses (such as
pest control). Use everyday words for medical terms ("high blood pressure" for hypertension)
without changing the meaning.
used_for: one or two short sentences on what the drug is used for, naming only conditions or uses
found in the facts. If the facts give none, write exactly: {NOT_STATED}
how_it_works: one short sentence on how the drug works, only if the facts say. Otherwise write
exactly: {NOT_STATED}"""


class Explanation(BaseModel):
    used_for: str = Field(description="What the drug is used for, in one or two short plain-English sentences.")
    how_it_works: str = Field(description="How the drug works, in one short plain-English sentence.")


def facts(name, description, uses, conditions):
    """The text the model sees, or None when we hold nothing to explain (then the model isn't asked)."""
    if not (description or uses or conditions):
        return None
    lines = [f"Drug: {name}"]
    if description:
        lines.append(f"Definition (MeSH): {description}")
    if uses:
        lines.append("Drug classes (MeSH): " + "; ".join(f"{u['name']}: {u['note'] or ''}".rstrip(": ") for u in uses))
    if conditions:
        lines.append("May treat (MED-RT): " + ", ".join(conditions))
    return "\n".join(lines)


def explain(client, model, text):
    interaction = client.interactions.create(
        model=model,
        system_instruction=SYSTEM,
        input=text,
        response_format={"type": "text", "mime_type": "application/json", "schema": Explanation.model_json_schema()},
    )
    return Explanation.model_validate_json(interaction.output_text)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--drugs", default="data/processed/drugs.parquet")
    parser.add_argument("--descriptions", default="data/processed/descriptions.parquet")
    parser.add_argument("--uses", default="data/processed/uses.parquet")
    parser.add_argument("--conditions", default="data/processed/conditions.parquet")
    parser.add_argument("--cache", default="data/raw/ai_explanations_cache.json")
    parser.add_argument("--out", default="data/processed/explanations.parquet")
    parser.add_argument("--model", default=MODEL)
    parser.add_argument("--limit", type=int, help="ask about at most this many new drugs (a trial run)")
    parser.add_argument("--pause", type=float, default=4.0, help="seconds between requests; free tiers allow few per minute")
    args = parser.parse_args()

    drugs = pd.read_parquet(args.drugs, columns=["drug_id", "name"])
    drugs = drugs.merge(pd.read_parquet(args.descriptions, columns=["drug_id", "description"]), on="drug_id", how="left")
    drugs = drugs.merge(pd.read_parquet(args.uses), on="drug_id", how="left")
    if os.path.exists(args.conditions):
        drugs = drugs.merge(pd.read_parquet(args.conditions), on="drug_id", how="left")
    else:
        print(f"no {args.conditions}: run ml.pipelines.drug_conditions first for the 'may treat' facts")
        drugs["conditions"] = None
    drugs["facts"] = [facts(r.name, r.description if isinstance(r.description, str) else None,
                            json.loads(r.uses) if isinstance(r.uses, str) else [],
                            json.loads(r.conditions) if isinstance(r.conditions, str) else [])
                      for r in drugs.itertuples()]

    # Keyed by model + facts, so an answer is reused until either changes.
    key = lambda text: hashlib.sha256(f"{args.model}\n{text}".encode()).hexdigest()
    cache = json.load(open(args.cache, encoding="utf-8")) if os.path.exists(args.cache) else {}
    todo = [t for t in drugs.facts.dropna() if key(t) not in cache][:args.limit]
    if todo:
        from google import genai  # only needed when there is something new to ask

        api_key = os.environ.get("GEMINI_API_KEY")
        if not api_key:
            raise SystemExit("set GEMINI_API_KEY first (Google AI Studio key); see docs/README.md")
        client = genai.Client(api_key=api_key)
        try:
            for n, text in enumerate(todo, start=1):
                for attempt in range(3):
                    try:
                        cache[key(text)] = explain(client, args.model, text).model_dump()
                        break
                    except Exception as error:  # rate limits and dropped connections: wait and try again
                        if attempt == 2:
                            raise
                        print(f"  retrying ({error.__class__.__name__}): {str(error)[:120]}")
                        time.sleep(30)
                print(f"  {n} / {len(todo)}")
                time.sleep(args.pause)
        finally:
            with open(args.cache, "w", encoding="utf-8") as f:
                json.dump(cache, f, indent=1)

    drugs["explanation"] = [json.dumps({**cache[key(t)], "model": args.model}) if isinstance(t, str) and key(t) in cache
                            else None for t in drugs.facts]
    drugs[["drug_id", "explanation"]].to_parquet(args.out, index=False)
    print(f"{drugs.explanation.notna().sum():,} of {len(drugs):,} drugs have an AI explanation -> {args.out}")


if __name__ == "__main__":
    main()
