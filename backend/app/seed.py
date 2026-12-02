import json

import numpy as np
import pandas as pd
from sqlalchemy import func, insert, select, text

from app.core.config import BASE_DIR
from app.core.database import Base, SessionLocal, engine
from app.models.tables import Drug, DrugTerm, KnownInteraction

PROCESSED = BASE_DIR / "data" / "processed"
BATCH = 10_000
TERMS_SQL = text("""
    INSERT INTO drug_terms (drug_id, term, key, is_name)
    SELECT drug_id, name, name_normalized, true FROM drugs WHERE supported
    UNION ALL
    SELECT drug_id, s, lower(s), false FROM drugs, unnest(synonyms) s WHERE supported
""")


def records(df):
    return df.astype(object).where(df.notna(), None).to_dict("records")


def load(session, model, rows):
    for start in range(0, len(rows), BATCH):
        session.execute(insert(model), rows[start:start + BATCH])


def main():
    drugs = pd.read_parquet(PROCESSED / "drugs.parquet")
    drugs = drugs.merge(pd.read_parquet(PROCESSED / "conformers.parquet"), on="drug_id", how="left")
    drugs = drugs.merge(pd.read_parquet(PROCESSED / "identifiers.parquet"), on="drug_id", how="left")
    drugs = drugs.merge(pd.read_parquet(PROCESSED / "descriptions.parquet"), on="drug_id", how="left")
    drugs = drugs.merge(pd.read_parquet(PROCESSED / "uses.parquet"), on="drug_id", how="left")
    # Optional: need network access to NLM RxNav and a Gemini key, so a seed without them still works.
    for name in ["conditions", "explanations"]:
        path = PROCESSED / f"{name}.parquet"
        if path.exists():
            drugs = drugs.merge(pd.read_parquet(path), on="drug_id", how="left")
        else:
            print(f"no {path.name}: drug pages will leave out that section")
    interactions = pd.read_parquet(PROCESSED / "known_interactions.parquet")
    drugs["synonyms"] = drugs.synonyms.apply(list)
    for column in ["uses", "conditions", "explanation"]:  # stored as JSON text in Parquet
        values = drugs[column] if column in drugs else pd.Series(None, index=drugs.index)
        drugs[column] = values.apply(lambda v: json.loads(v) if isinstance(v, str) else None)
    for column in ["ddinter_ids", "kegg_ids"]:  # Parquet gives arrays (or NaN); PostgreSQL wants lists or NULL
        drugs[column] = drugs[column].apply(lambda ids: list(ids) if isinstance(ids, (list, np.ndarray)) else None)

    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))
    # Only the drug tables are rebuilt; create_all adds the account tables if missing and never drops them.
    Base.metadata.drop_all(engine, tables=[DrugTerm.__table__, KnownInteraction.__table__, Drug.__table__])
    Base.metadata.create_all(engine)

    with SessionLocal.begin() as session:
        load(session, Drug, records(drugs))
        load(session, KnownInteraction, records(interactions))
        session.execute(TERMS_SQL)
    with engine.begin() as conn:
        conn.execute(text("ANALYZE drugs, known_interactions, drug_terms"))

    with SessionLocal() as session:
        n_drugs = session.scalar(select(func.count()).select_from(Drug))
        n_rows = session.scalar(select(func.count()).select_from(KnownInteraction))
    print(f"drugs: {n_drugs:,} (file has {len(drugs):,})")
    print(f"known_interactions: {n_rows:,} (file has {len(interactions):,})")
    if (n_drugs, n_rows) != (len(drugs), len(interactions)):
        raise SystemExit("row counts don't match the Parquet files")


if __name__ == "__main__":
    main()
