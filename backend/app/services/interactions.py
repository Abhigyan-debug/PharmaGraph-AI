from collections import defaultdict
from functools import cache
from itertools import combinations

import numpy as np
from fastapi import HTTPException
from sqlalchemy import or_, select

from app.core.config import BASE_DIR, settings
from app.models.tables import Drug, KnownInteraction
from app.services.severity import is_contraindicated

EXPLANATION = ("Model score based on the pattern of known interactions around these two drugs; "
               "not a confirmed clinical interaction.")
DISCLAIMER = "Decision support only. Not a substitute for professional clinical judgement."


def supported_drugs(db, drug_ids):
    drugs = db.scalars(select(Drug).where(Drug.drug_id.in_(drug_ids), Drug.supported)).all()
    unknown = sorted(set(drug_ids) - {d.drug_id for d in drugs})
    if unknown:
        raise HTTPException(status_code=422, detail={"error": "unknown_drug_ids", "detail": unknown})
    return {d.drug_id: d for d in drugs}


def known_interactions(db, drug_ids):
    by_id = supported_drugs(db, drug_ids)
    pairs = list(combinations(sorted(drug_ids), 2))
    keys = [f"{a}__{b}" for a, b in pairs]
    rows = db.scalars(select(KnownInteraction)
                      .where(KnownInteraction.pair_key.in_(keys))
                      .order_by(KnownInteraction.pair_key, KnownInteraction.interaction_type)).all()
    with_record = {r.pair_key for r in rows}

    return {
        "drugs": [{"id": i, "name": by_id[i].name, "uses": by_id[i].uses or [],
                   "conditions": by_id[i].conditions or [], "explanation": by_id[i].explanation} for i in drug_ids],
        "pairs_checked": len(pairs),
        "interactions": [{
            "interaction_id": r.interaction_id,
            "pair": (r.drug_a_id, r.drug_b_id),
            "interaction_type": r.interaction_type,
            "description": r.description,
            "severity": r.severity_display,
            "contraindicated": is_contraindicated(r.severity_raw),
            "severity_raw": r.severity_raw,
            "severity_sources": r.severity_sources,
            "source": r.source,
        } for r in rows],
        "pairs_without_record": [p for p, k in zip(pairs, keys) if k not in with_record],
    }


@cache
def serving_model():
    path = BASE_DIR / settings.MODEL_PATH
    if not path.exists():
        raise HTTPException(status_code=503, detail={"error": "model_unavailable",
                                                     "detail": "run python -m ml.models.export_gcn"})
    model = dict(np.load(path))
    model["row"] = {d: i for i, d in enumerate(model["drug_ids"].tolist())}
    return model


def gcn_probability(m, a, b):
    """Mirrors decode_numpy in ml/models/export_gcn.py, which checks it against the torch model."""
    def mlp(x):
        return np.maximum(x @ m["w1"].T + m["b1"], 0) @ m["w2"].T + m["b2"]
    u, v = m["embeddings"][a], m["embeddings"][b]
    logit = (mlp(np.concatenate([u, v])) + mlp(np.concatenate([v, u])))[0] / 2
    return float(1 / (1 + np.exp(-logit)))


SHARED_SHOWN = 6


def add_neighbourhood(db, predictions):
    """The graph the GCN reads for each pair: each drug's known partners and the ones they share.

    It shows what the model learns from, not an exact reason for one score.
    """
    ids = {d for p in predictions for d in p["pair"]}
    if not ids:
        return
    partners = defaultdict(set)
    rows = db.execute(select(KnownInteraction.drug_a_id, KnownInteraction.drug_b_id).distinct()
                      .where(or_(KnownInteraction.drug_a_id.in_(ids), KnownInteraction.drug_b_id.in_(ids))))
    for a, b in rows:
        partners[a].add(b)
        partners[b].add(a)
    shared = {tuple(p["pair"]): partners[p["pair"][0]] & partners[p["pair"][1]] for p in predictions}
    names = dict(db.execute(select(Drug.drug_id, Drug.name)
                            .where(Drug.drug_id.in_(set().union(*shared.values())))).all())
    for p in predictions:
        both = sorted(shared[tuple(p["pair"])], key=lambda d: names[d].lower())
        p["known_partners"] = (len(partners[p["pair"][0]]), len(partners[p["pair"][1]]))
        p["shared_partner_count"] = len(both)
        p["shared_partners"] = [{"id": d, "name": names[d]} for d in both[:SHARED_SHOWN]]


def predicted_interactions(db, drug_ids):
    by_id = supported_drugs(db, drug_ids)
    pairs = list(combinations(sorted(drug_ids), 2))
    keys = [f"{a}__{b}" for a, b in pairs]
    documented = set(db.scalars(select(KnownInteraction.pair_key)
                                .where(KnownInteraction.pair_key.in_(keys))).all())
    m = serving_model()
    starts = dict(zip(m["band_names"].tolist(), m["band_starts"].tolist()))

    predictions, not_scored, below = [], [], []
    for pair, key in zip(pairs, keys):
        if key in documented:
            continue
        rows = [m["row"].get(d) for d in pair]
        if None in rows:
            not_scored.append({"pair": pair, "reason": "drug_not_in_model"})
        elif min(m["degree"][rows]) < m["min_degree"]:
            not_scored.append({"pair": pair, "reason": "too_few_known_interactions"})
        elif (p := gcn_probability(m, *rows)) < starts["low"]:
            below.append(pair)
        else:
            predictions.append({"pair": pair, "probability": round(p, 2), "explanation": EXPLANATION,
                                "disclaimer": DISCLAIMER,
                                "confidence_band": max((s, b) for b, s in starts.items() if p >= s)[1]})
    add_neighbourhood(db, predictions)

    return {
        "drugs": [{"id": i, "name": by_id[i].name} for i in drug_ids],
        "pairs_checked": len(pairs),
        "confidence_bands": starts,
        "predictions": sorted(predictions, key=lambda r: -r["probability"]),
        "pairs_documented": [p for p, k in zip(pairs, keys) if k in documented],
        "pairs_not_scored": not_scored,
        "pairs_below_threshold": below,
    }
