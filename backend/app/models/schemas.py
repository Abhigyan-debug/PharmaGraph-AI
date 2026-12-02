from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

MIN_DRUGS, MAX_DRUGS = 2, 10
EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


class DrugUse(BaseModel):
    name: str  # a MeSH pharmacological action, e.g. "Anticoagulants"
    note: str | None  # its MeSH definition, e.g. "Agents that prevent blood clotting."


class DrugExplanation(BaseModel):
    # Written by an AI model (ml/pipelines/ai_explanations.py) from MeSH and MED-RT facts only.
    used_for: str
    how_it_works: str
    model: str


class DrugOut(BaseModel):
    id: str
    name: str
    summary: str | None = None  # first sentence of the MeSH description, for search results
    matched: str | None = None  # the synonym or brand name that matched, when the drug's own name didn't
    uses: list[DrugUse] | None = None  # what it is used for; sent with check results
    conditions: list[str] | None = None  # NLM MED-RT "may treat"; sent with check results
    explanation: DrugExplanation | None = None


class PrescriptionText(BaseModel):
    # Text the browser read from a prescription photo; the photo itself never reaches the server.
    text: str = Field(max_length=5000)


class TextMatch(DrugOut):
    read_as: str  # the word in the text that found this drug, as read


class StructureOut(BaseModel):
    id: str
    name: str
    drugbank_id: str | None
    pubchem_cid: str | None
    smiles: str
    formula: str
    molecular_weight: float
    heavy_atoms: int
    svg: str
    molblock: str | None
    note_3d: str | None


class DrugSelection(BaseModel):
    drug_ids: list[str] = Field(examples=[["pg_000472", "pg_000702"]])

    @field_validator("drug_ids")
    @classmethod
    def two_to_ten_distinct(cls, ids):
        ids = list(dict.fromkeys(ids))
        if not MIN_DRUGS <= len(ids) <= MAX_DRUGS:
            raise ValueError(f"select between {MIN_DRUGS} and {MAX_DRUGS} different drugs (got {len(ids)})")
        return ids


class KnownInteractionOut(BaseModel):
    result_type: Literal["known"] = "known"
    interaction_id: str
    pair: tuple[str, str]
    interaction_type: int
    description: str
    severity: str
    contraindicated: bool
    severity_raw: str | None
    severity_sources: str | None
    source: str


class KnownInteractionsResponse(BaseModel):
    drugs: list[DrugOut]
    pairs_checked: int
    interactions: list[KnownInteractionOut]
    pairs_without_record: list[tuple[str, str]]


class PredictionOut(BaseModel):
    result_type: Literal["potential_gnn"] = "potential_gnn"
    pair: tuple[str, str]
    probability: float
    confidence_band: Literal["low", "medium", "high"]
    explanation: str
    disclaimer: str
    known_partners: tuple[int, int]  # documented partners of each drug in the pair
    shared_partner_count: int  # drugs documented to interact with both
    shared_partners: list[DrugOut]  # the first few of them by name, for the neighbourhood graph


class NotScoredPair(BaseModel):
    pair: tuple[str, str]
    reason: Literal["drug_not_in_model", "too_few_known_interactions"]


class PredictionsResponse(BaseModel):
    drugs: list[DrugOut]
    pairs_checked: int
    confidence_bands: dict[str, float]  # where each band starts, from the validation precision curve
    predictions: list[PredictionOut]
    pairs_documented: list[tuple[str, str]]  # have a source record: shown by /known, not scored
    pairs_not_scored: list[NotScoredPair]
    pairs_below_threshold: list[tuple[str, str]]  # scored under 0.5: no signal, not proof of safety


class Credentials(BaseModel):
    email: str = Field(max_length=254, pattern=EMAIL_PATTERN, examples=["you@example.com"])
    password: str = Field(min_length=12, max_length=128)

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, email):
        return email.strip().lower() if isinstance(email, str) else email


class RegisterIn(Credentials):
    # The form's consent box: an account keeps a history of the drugs checked.
    accept_history: Literal[True]


class UserOut(BaseModel):
    email: str
    created_at: datetime


class SavedCheckOut(BaseModel):
    id: int
    created_at: datetime
    drugs: list[DrugOut]


class DrugRow(BaseModel):
    id: str
    name: str
    drugbank_id: str | None
    smiles: str | None
    has_3d: bool
    interactions: int
    thumbnail: str | None


class DrugPage(BaseModel):
    total: int
    page: int
    page_size: int
    drugs: list[DrugRow]


class Partner(BaseModel):
    id: str
    name: str
    severity: str
    description: str
    contraindicated: bool


class DrugDetail(BaseModel):
    id: str
    name: str
    description: str | None
    mesh_id: str | None
    uses: list[DrugUse]
    conditions: list[str]
    explanation: DrugExplanation | None
    synonyms: list[str]
    smiles: str | None
    inchi: str | None
    inchikey: str | None
    identifiers: dict[str, list[str]]
    interaction_total: int
    by_severity: dict[str, int]
    partners: list[Partner]


class Stats(BaseModel):
    drugs: int
    pairs: int
    graded: int
    with_3d: int
    drugbank: int
    pubchem: int
    ddinter: int
    kegg: int
    inchikey: int
    severity: dict[str, int]
