import math

import numpy as np
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app
from app.services import interactions
from conftest import requires_db

WARFARIN, DAUNORUBICIN, CYANOCOBALAMIN = "pg_000472", "pg_000483", "pg_000008"

pytestmark = requires_db

client = TestClient(app)


def fixture_model(probability):
    """A three-drug serving model whose decoder ignores the embeddings: every pair scores `probability`."""
    ids = [WARFARIN, DAUNORUBICIN, CYANOCOBALAMIN]
    return {
        "drug_ids": np.array(ids), "row": {d: i for i, d in enumerate(ids)},
        "embeddings": np.ones((3, 2)), "degree": np.array([10, 10, 1]), "min_degree": 5,
        "w1": np.zeros((4, 4)), "b1": np.zeros(4), "w2": np.zeros((1, 4)),
        "b2": np.array([math.log(probability / (1 - probability))]),
        "band_names": np.array(["low", "medium", "high"]), "band_starts": np.array([0.5, 0.78, 0.9]),
    }


def predict(ids):
    return client.post("/api/v1/interactions/predict", json={"drug_ids": ids})


def test_fixture_model_scores_and_bands(monkeypatch):
    monkeypatch.setattr(interactions, "serving_model", lambda: fixture_model(0.85))
    body = predict([WARFARIN, DAUNORUBICIN, CYANOCOBALAMIN]).json()
    [prediction] = body["predictions"]
    assert prediction["pair"] == [WARFARIN, DAUNORUBICIN]
    assert prediction["probability"] == 0.85 and prediction["confidence_band"] == "medium"
    assert body["confidence_bands"] == {"low": 0.5, "medium": 0.78, "high": 0.9}
    assert {tuple(p["pair"]) for p in body["pairs_not_scored"]} == {
        (CYANOCOBALAMIN, WARFARIN), (CYANOCOBALAMIN, DAUNORUBICIN)}


def test_fixture_model_below_threshold(monkeypatch):
    monkeypatch.setattr(interactions, "serving_model", lambda: fixture_model(0.3))
    body = predict([WARFARIN, DAUNORUBICIN]).json()
    assert body["predictions"] == [] and body["pairs_below_threshold"] == [[WARFARIN, DAUNORUBICIN]]


def test_missing_model_file_is_503_not_a_crash(monkeypatch):
    monkeypatch.setattr(settings, "MODEL_PATH", "ml/artifacts/no_such_model.npz")
    interactions.serving_model.cache_clear()
    try:
        response = predict([WARFARIN, DAUNORUBICIN])
    finally:
        interactions.serving_model.cache_clear()  # the next test loads the real file again
    assert response.status_code == 503 and response.json()["error"] == "model_unavailable"
    assert client.post("/api/v1/interactions/known", json={"drug_ids": [WARFARIN, DAUNORUBICIN]}).status_code == 200
