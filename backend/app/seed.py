
import json
import numpy as np
import pandas as pd

from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.core.config import BASE_DIR
from app.core.database import Base, SessionLocal, engine
from app.models.tables import Drug, DrugTerm, KnownInteraction


PROCESSED = BASE_DIR / "data" / "processed"
BATCH = 500


TERMS_SQL = text("""
    INSERT INTO drug_terms (drug_id, term, key, is_name)
    SELECT drug_id, name, name_normalized, true
    FROM drugs
    WHERE supported

    UNION ALL

    SELECT drug_id, s, lower(s), false
    FROM drugs, unnest(synonyms) s
    WHERE supported
""")


def records(df):
    return df.astype(object).where(df.notna(), None).to_dict("records")


def load(model, rows, conflict_columns, primary_key):
    total = len(rows)

    for start in range(0, total, BATCH):
        batch = rows[start:start + BATCH]

        if not batch:
            continue

        stmt = pg_insert(model).values(batch)

        update_columns = [
            column
            for column in batch[0]
            if column not in conflict_columns
            and column != primary_key
        ]

        if update_columns:
            stmt = stmt.on_conflict_do_update(
                index_elements=conflict_columns,
                set_={
                    column: getattr(stmt.excluded, column)
                    for column in update_columns
                }
            )
        else:
            stmt = stmt.on_conflict_do_nothing(
                index_elements=conflict_columns
            )

        # Each batch has its own transaction.
        # Successfully committed batches survive a later failure.
        with SessionLocal.begin() as session:
            session.execute(stmt)

        completed = min(start + len(batch), total)

        print(
            f"{model.__tablename__}: "
            f"{completed:,}/{total:,} records committed",
            flush=True
        )


def main():

    print("Reading Parquet files...", flush=True)

    drugs = pd.read_parquet(PROCESSED / "drugs.parquet")

    for filename in [
        "conformers",
        "identifiers",
        "descriptions",
        "uses"
    ]:
        path = PROCESSED / f"{filename}.parquet"

        drugs = drugs.merge(
            pd.read_parquet(path),
            on="drug_id",
            how="left"
        )

    for name in ["conditions", "explanations"]:
        path = PROCESSED / f"{name}.parquet"

        if path.exists():
            drugs = drugs.merge(
                pd.read_parquet(path),
                on="drug_id",
                how="left"
            )
        else:
            print(
                f"No {path.name}: drug pages will leave out that section"
            )

    interactions = pd.read_parquet(
        PROCESSED / "known_interactions.parquet"
    )

    drugs["synonyms"] = drugs.synonyms.apply(
        lambda value: list(value)
        if isinstance(value, (list, np.ndarray))
        else []
    )

    for column in ["uses", "conditions", "explanation"]:
        values = (
            drugs[column]
            if column in drugs
            else pd.Series(None, index=drugs.index)
        )

        drugs[column] = values.apply(
            lambda value: json.loads(value)
            if isinstance(value, str)
            else value
        )

    for column in ["ddinter_ids", "kegg_ids"]:
        if column in drugs:
            drugs[column] = drugs[column].apply(
                lambda ids: list(ids)
                if isinstance(ids, (list, np.ndarray))
                else None
            )

    drug_rows = records(drugs)
    interaction_rows = records(interactions)

    print(f"Loaded {len(drug_rows):,} drugs")
    print(f"Loaded {len(interaction_rows):,} interactions")

    # Ensure required tables and PostgreSQL extension exist.
    with engine.begin() as conn:
        conn.execute(
            text("CREATE EXTENSION IF NOT EXISTS pg_trgm")
        )

        Base.metadata.create_all(conn)

    print("\nStarting safe, resumable insertion...", flush=True)

    # Insert or update drugs using drug_id.
    load(
        Drug,
        drug_rows,
        ["drug_id"],
        "drug_id"
    )

    print("\nDrug insertion completed.", flush=True)

    # Insert or update interactions using their unique pair and type.
    load(
        KnownInteraction,
        interaction_rows,
        ["pair_key", "interaction_type"],
        "interaction_id"
    )

    print("\nInteraction insertion completed.", flush=True)

    # Rebuild only search terms. This does not delete drugs or interactions.
    print("\nGenerating drug search terms...", flush=True)

    with SessionLocal.begin() as session:
        session.execute(
            text("DELETE FROM drug_terms")
        )
        session.execute(TERMS_SQL)

    print("Drug search terms generated.", flush=True)

    print("\nAnalyzing database...", flush=True)

    with engine.begin() as conn:
        conn.execute(
            text(
                "ANALYZE drugs, known_interactions, drug_terms"
            )
        )

    with SessionLocal() as session:
        n_drugs = session.scalar(
            select(func.count()).select_from(Drug)
        )

        n_interactions = session.scalar(
            select(func.count()).select_from(KnownInteraction)
        )

        n_terms = session.scalar(
            select(func.count()).select_from(DrugTerm)
        )

    print("\n========== SEED SUMMARY ==========")

    print(f"drugs: {n_drugs:,} (expected {len(drug_rows):,})")
    print(
        f"known_interactions: {n_interactions:,} "
        f"(expected {len(interaction_rows):,})"
    )
    print(f"drug_terms: {n_terms:,}")

    if (
        n_drugs != len(drug_rows)
        or n_interactions != len(interaction_rows)
    ):
        raise SystemExit(
            "ERROR: Database row counts do not match Parquet files"
        )

    print("\nPharmGraph AI database seeded successfully!")


if __name__ == "__main__":
    main()

