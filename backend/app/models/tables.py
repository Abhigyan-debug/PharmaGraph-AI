from datetime import datetime

from sqlalchemy import (ARRAY, JSON, CheckConstraint, DateTime, ForeignKey, Index, Integer, String, Text,
                        UniqueConstraint, func)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Drug(Base):
    __tablename__ = "drugs"

    drug_id: Mapped[str] = mapped_column(String(9), primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    name_normalized: Mapped[str] = mapped_column(Text, index=True)
    name_source: Mapped[str] = mapped_column(String(16))
    synonyms: Mapped[list[str]] = mapped_column(ARRAY(Text))
    drugbank_id: Mapped[str | None] = mapped_column(String(7), unique=True)
    pubchem_cid: Mapped[str | None] = mapped_column(String(12))
    smiles: Mapped[str | None] = mapped_column(Text)
    molblock: Mapped[str | None] = mapped_column(Text)
    conformer_note: Mapped[str | None] = mapped_column(Text)
    ddinter_ids: Mapped[list[str] | None] = mapped_column(ARRAY(Text))
    kegg_ids: Mapped[list[str] | None] = mapped_column(ARRAY(Text))
    inchi: Mapped[str | None] = mapped_column(Text)
    inchikey: Mapped[str | None] = mapped_column(String(27))
    mesh_id: Mapped[str | None] = mapped_column(String(12))
    description: Mapped[str | None] = mapped_column(Text)
    # What MeSH says the drug is used for: [{"name": "Anticoagulants", "note": "Agents that prevent ..."}]
    uses: Mapped[list | None] = mapped_column(JSON(none_as_null=True))
    # NLM MED-RT "may treat": ["Atrial Fibrillation", ...]
    conditions: Mapped[list | None] = mapped_column(JSON(none_as_null=True))
    # Written by an AI model from the facts above only: {"used_for", "how_it_works", "model"}
    explanation: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    supported: Mapped[bool]
    supported_for_ml: Mapped[bool]
    source: Mapped[str] = mapped_column(String(16))
    dataset_version: Mapped[str] = mapped_column(Text)


class DrugTerm(Base):
    """Each supported drug's name and synonyms, one per row, filled by seed.py. A trigram index can't
    cover an array, so search reads this table instead of `drugs.synonyms`."""

    __tablename__ = "drug_terms"
    __table_args__ = (Index("ix_drug_terms_key_trgm", "key", postgresql_using="gin",
                            postgresql_ops={"key": "gin_trgm_ops"}),)

    id: Mapped[int] = mapped_column(primary_key=True)
    drug_id: Mapped[str] = mapped_column(ForeignKey("drugs.drug_id"))
    term: Mapped[str] = mapped_column(Text)  # as written, shown as "matched"
    key: Mapped[str] = mapped_column(Text)  # lowercase, what queries compare
    is_name: Mapped[bool]  # the drug's own name, not a synonym


class KnownInteraction(Base):
    __tablename__ = "known_interactions"
    __table_args__ = (
        UniqueConstraint("pair_key", "interaction_type"),
        CheckConstraint("drug_a_id < drug_b_id", name="pair_sorted"),
        CheckConstraint("severity_display IN ('major', 'moderate', 'minor', 'unknown')",
                        name="severity_enum"),
    )

    interaction_id: Mapped[str] = mapped_column(String(10), primary_key=True)
    pair_key: Mapped[str] = mapped_column(String(20))
    # Indexed: drug pages and the prediction graph look up every partner of a drug.
    drug_a_id: Mapped[str] = mapped_column(ForeignKey("drugs.drug_id"), index=True)
    drug_b_id: Mapped[str] = mapped_column(ForeignKey("drugs.drug_id"), index=True)
    interaction_type: Mapped[int] = mapped_column(Integer)
    description: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(16))
    severity_display: Mapped[str] = mapped_column(String(8))
    severity_raw: Mapped[str | None] = mapped_column(Text)
    severity_sources: Mapped[str | None] = mapped_column(Text)
    dataset_version: Mapped[str] = mapped_column(Text)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(Text, unique=True)
    password_hash: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class UserSession(Base):
    __tablename__ = "user_sessions"

    # SHA-256 of the cookie's token: a leaked table can't be used to sign in.
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class SavedCheck(Base):
    __tablename__ = "saved_checks"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    # No foreign key to drugs: reseeding the drug tables must not touch anyone's history.
    drug_ids: Mapped[list[str]] = mapped_column(ARRAY(String(9)))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
